"""엔진 점검용 로컬 테스트 서버.

실행: .venv\\Scripts\\python demo\\server.py [--port 8765] [--no-browser]  →  http://127.0.0.1:8765
엔진은 Fusion 애드인(M2)과 같은 경로인 EngineProcess(별도 프로세스)로 실행한다.
"""

from __future__ import annotations

import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from demo.jobs import build_job, default_jobs_dir, list_jobs, parse_job, safe_job_name, write_job  # noqa: E402
from demo.presets import PRESETS  # noqa: E402
from nestengine.checker import check_result  # noqa: E402
from nestengine.cutpath import common_line_paths, summarize  # noqa: E402
from nestengine.io_json import NestInputError, validate_input  # noqa: E402
from nestengine.remnant import check_cut, cut_size, find_remnants  # noqa: E402
from nestengine.worker import SubprocessEngine  # noqa: E402
from nestlicense.license import default_manager  # noqa: E402

INDEX = Path(__file__).resolve().parent / "index.html"
SAMPLES = Path(__file__).resolve().parent / "samples"
SETTINGS_MAX_BYTES = 512 * 1024
MAX_RUNS = 10  # 비교용으로 보관하는 최근 결과 수
# 라이선스가 유효하지 않으면 막는 요청 (네스팅 실행, 결과 출력)
LICENSED_PATHS = ("/api/start", "/api/export/dxf", "/api/fusion/apply")


def default_settings_path() -> Path:
    """사용자 설정 파일 — 애드인 재설치·제거와 무관하게 남는 위치."""
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / "NestKit" / "settings.json"


def default_export_dir() -> Path:
    from demo.paths import nestkit_folder

    return nestkit_folder("NestKit 내보내기")


def load_settings(path: Path) -> dict:
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_settings(path: Path, settings: dict) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)  # 저장 도중 끊겨도 기존 파일이 깨지지 않게


def _mm(x: float) -> int:
    return int(x + 0.5)


def explain_errors(errors: list[str], data: dict | None) -> list[str]:
    """엔진 오류 코드를 쉬운 문장으로. too_big:<파트> → 크기·원판 크기·해결 방법."""
    parts = {p.get("id"): p for p in (data or {}).get("parts", [])}
    sheets = (data or {}).get("sheets", [])
    out = []
    for e in errors:
        if not str(e).startswith("too_big:"):
            out.append(e)
            continue
        pid = str(e)[len("too_big:"):]
        p = parts.get(pid)
        if not p or not p.get("outer") or not sheets:
            out.append(f"'{pid}' 파트가 원판보다 커서 들어가지 않습니다. 원판 크기나 파트 회전을 확인하세요.")
            continue
        xs = [x for x, _ in p["outer"]]
        ys = [y for _, y in p["outer"]]
        w, h = max(xs) - min(xs), max(ys) - min(ys)
        inner = [(s["width"] - 2 * s.get("margin", 0), s["height"] - 2 * s.get("margin", 0)) for s in sheets]
        sw, sh = max(inner, key=lambda t: t[0] * t[1])
        rots = p.get("rotations") or [0]
        rot_text = "자유 회전" if isinstance(rots, str) else ", ".join(f"{r:g}" for r in rots) + "도"
        msg = (f"'{pid}' 파트({_mm(w)}×{_mm(h)} mm)가 원판 안쪽({_mm(sw)}×{_mm(sh)} mm)에 "
               f"허용한 회전({rot_text})으로는 들어가지 않습니다.")
        if not isinstance(rots, str) and any(h <= W and w <= H for W, H in inner):
            msg += " 파트 표에서 이 파트의 회전을 '90도'(옆으로 눕힘)나 '90도 단위'로 바꾸면 들어갈 수 있습니다."
        else:
            msg += " 더 큰 원판을 추가하거나 파트를 나누세요."
        out.append(msg)
    return out


class App:
    """단일 작업 상태 관리. 모든 상태 변경은 lock 안에서."""

    def __init__(self, engine_factory=None, fusion=None, settings_path=None, export_dir=None,
                 license=None, jobs_dir=None) -> None:
        # engine_factory: () -> 엔진 객체 (start/poll/stop/is_alive/final_result)
        self.engine_factory = engine_factory or (lambda: SubprocessEngine())
        self.fusion = fusion  # Fusion 브리지 (애드인 안에서만), 없으면 None
        self.license = license  # 라이선스 관리자 (status() -> dict), None이면 제한 없음(테스트)
        self.settings_path = Path(settings_path) if settings_path else default_settings_path()
        self.export_dir = Path(export_dir) if export_dir else default_export_dir()
        self.jobs_dir = Path(jobs_dir) if jobs_dir else default_jobs_dir()
        self.opener = _open_folder  # 테스트에서 교체 (탐색기를 실제로 띄우지 않게)
        self.lock = threading.Lock()
        self.job = 0
        self.proc = None
        self.input: dict | None = None
        self.state = "idle"  # idle | running | stopping | done | error
        self.progress: dict | None = None  # 계산 단계 (진행 막대)
        self.result: dict | None = None
        self.check: list[str] | None = None
        self.remnants: list[dict] = []  # 원판별 남는 영역 (완료 후)
        self.cutpath: dict | None = None  # 공통선 절단 길이 요약 (공통선 모드일 때)
        self.runs: list[dict] = []      # 끝난 실행 기록 (최근 MAX_RUNS개) — 골라서 비교·적용
        self.run_id: int | None = None  # 지금 보이는(내보내기·적용에 쓰는) 기록
        self._next_run = 1
        self.errors: list[str] = []
        self.started: float | None = None
        self.finished: float | None = None

    # -- 라이선스 ----------------------------------------------------------
    def license_status(self) -> dict:
        if self.license is None:
            return {"enabled": False}
        try:
            return self.license.status()
        except Exception as e:  # noqa: BLE001 — 확인하지 못하면 막는다
            return {"enabled": True, "ok": False, "reason": "error",
                    "message": f"라이선스를 확인하지 못했습니다: {e}",
                    "issued": None, "expires": None, "days_left": None, "total_days": None}

    def license_register(self, raw: bytes) -> tuple[int, dict]:
        if self.license is None:
            return 404, {"errors": ["라이선스 기능이 꺼져 있습니다"]}
        import base64
        import binascii

        try:
            blob = base64.b64decode(json.loads(raw.decode("utf-8"))["data"], validate=True)
        except (UnicodeDecodeError, ValueError, KeyError, TypeError, binascii.Error):
            return 400, {"errors": ["활성화 파일을 읽지 못했습니다"]}
        try:
            return 200, self.license.register(blob)
        except Exception as e:  # noqa: BLE001
            return 500, {"errors": [f"활성화 파일을 등록하지 못했습니다: {e}"]}

    def license_block(self) -> tuple[int, dict] | None:
        st = self.license_status()
        if not st.get("enabled") or st.get("ok"):
            return None
        return 403, {"errors": [st.get("message") or "라이선스가 유효하지 않습니다."], "license": st}

    # -- 조회 --------------------------------------------------------------
    def status(self) -> dict:
        with self.lock:
            return self._status_locked()

    def _status_locked(self) -> dict:
        if self.started is None:
            elapsed = 0.0
        else:
            elapsed = (self.finished or time.monotonic()) - self.started
        return {
            "state": self.state,
            "result": self.result,
            "check": self.check,
            "errors": explain_errors(self.errors, self.input),
            "elapsed": round(elapsed, 2),
            "input": self.input,
            "remnants": self.remnants,
            "cutpath": self.cutpath,
            "runs": self._run_summaries(),
            "run_id": self.run_id,
            "progress": self.progress,
        }

    # -- 제어 --------------------------------------------------------------
    def start(self, data: dict) -> tuple[int, dict]:
        errors = validate_input(data)
        if errors:
            return 400, {"errors": errors}
        with self.lock:
            self._kill_locked()
            self.job += 1
            job = self.job
            self.input = data
            self.progress = None
            self.result, self.check, self.errors = None, None, []
            self.remnants, self.cutpath = [], None
            self.started, self.finished = time.monotonic(), None
            self.proc = self.engine_factory()
            self.proc.start(data)
            self.state = "running"
        threading.Thread(target=self._monitor, args=(job,), daemon=True).start()
        return 200, self.status()

    def stop(self) -> dict:
        with self.lock:
            if self.state != "running" or self.proc is None:
                return self._status_locked()
            self.state = "stopping"
            proc, job, data = self.proc, self.job, self.input
        try:
            final = proc.stop()
        except (NestInputError, RuntimeError) as e:
            self._fail(job, getattr(e, "errors", None) or [str(e)])
            return self.status()
        self._finish(job, data, final)
        return self.status()

    def shutdown(self) -> None:
        with self.lock:
            self._kill_locked()

    def reset(self) -> dict:
        """실행 중이면 멈추고 모든 실행 상태를 비운다 (작업 번호를 올려 감시 스레드를 무효화)."""
        with self.lock:
            self._kill_locked()
            self.job += 1
            self.proc = None
            self.input = None
            self.state = "idle"
            self.result, self.check, self.errors = None, None, []
            self.remnants, self.cutpath = [], None
            self.runs, self.run_id = [], None
            self.started, self.finished = None, None
            return self._status_locked()

    def _run_summaries(self) -> list[dict]:
        best = max((r["result"].get("used_utilization") or 0 for r in self.runs), default=None)
        out = []
        for r in self.runs:
            res, data = r["result"], r["input"]
            used = res.get("used_utilization") or 0
            out.append({
                "id": r["id"], "at": r["at"], "elapsed": r["elapsed"], "generation": res.get("generation"),
                "used_utilization": used, "utilization": res.get("utilization"),
                "sheets": len({(p["sheet_id"], p["sheet_index"]) for p in res.get("placements", [])}),
                "placed": len(res.get("placements", [])),
                "total": sum(int(p.get("quantity", 1)) for p in data.get("parts", [])),
                "unplaced": len(res.get("unplaced", [])),
                "violations": len(r["check"] or []),
                "best": best is not None and used == best,
            })
        return out

    def select_run(self, run_id: int) -> dict | None:
        """보관한 결과 하나를 지금 결과로 (미리보기·DXF·Fusion 적용). 실행 중이면 고를 수 없다."""
        with self.lock:
            if self.state in ("running", "stopping"):
                return None
            run = next((r for r in self.runs if r["id"] == run_id), None)
            if run is None:
                return None
            self.input, self.result, self.check = run["input"], run["result"], run["check"]
            self.remnants, self.run_id = run["remnants"], run["id"]
            self.cutpath = run.get("cutpath")
            self.state, self.errors = "done", []
            return self._status_locked()

    def load_run(self, data: dict, result: dict) -> tuple[int, dict]:
        """작업 파일에서 불러온 결과를 새 결과 기록으로 (검사·남는 영역은 다시 계산)."""
        errors = validate_input(data)
        if errors:
            return 400, {"errors": ["저장된 결과의 입력이 올바르지 않습니다", *errors[:5]]}
        try:
            check = check_result(data, result)
        except Exception as e:  # noqa: BLE001 — 손상된 결과
            return 400, {"errors": [f"저장된 결과를 검사하지 못했습니다: {e}"]}
        try:
            remnants = find_remnants(data, result)
        except Exception:  # noqa: BLE001
            remnants = []
        cutpath = _cutpath_summary(data, result)
        with self.lock:
            if self.state in ("running", "stopping"):
                return 409, {"errors": ["실행 중에는 결과를 불러올 수 없습니다. 중지한 뒤 다시 시도하세요."]}
            self.job += 1  # 이전 실행의 감시 스레드가 이 결과를 덮어쓰지 않게
            self.input, self.result, self.check, self.remnants = data, result, check, remnants
            self.cutpath = cutpath
            run = {"id": self._next_run, "at": time.strftime("%H:%M:%S"), "elapsed": 0.0,
                   "input": data, "result": result, "check": check, "remnants": remnants, "cutpath": cutpath}
            self._next_run += 1
            self.runs = (self.runs + [run])[-MAX_RUNS:]
            self.run_id = run["id"]
            self.state, self.errors = "done", []
            self.started = self.finished = None
            return 200, self._status_locked()

    def finished_run(self) -> tuple[dict, dict] | None:
        """완료된 실행의 (입력, 결과). 없으면 None."""
        with self.lock:
            if self.state != "done" or self.input is None or self.result is None:
                return None
            return self.input, self.result

    # -- 내부 --------------------------------------------------------------
    def _kill_locked(self) -> None:
        if self.proc is not None and self.proc.is_alive():
            try:
                self.proc.stop()
            except Exception:  # noqa: BLE001 — 정리 단계: 어떤 오류든 무시
                pass

    def _monitor(self, job: int) -> None:
        while True:
            with self.lock:
                if job != self.job or self.state != "running":
                    return
                proc = self.proc
                try:
                    update = proc.poll()
                except NestInputError as e:
                    self.state, self.errors = "error", e.errors
                    self.finished = time.monotonic()
                    return
                self.progress = getattr(proc, "stage", None)
                if update is not None:
                    self.result = update
                final = proc.final_result
                dead = not proc.is_alive()
                data = self.input
            if final is not None:
                self._finish(job, data, final)
                return
            if dead:
                time.sleep(0.2)
                with self.lock:
                    if job != self.job or self.state != "running":
                        return
                    try:
                        proc.poll()
                    except NestInputError as e:
                        self.state, self.errors = "error", e.errors
                        self.finished = time.monotonic()
                        return
                    final = proc.final_result
                if final is None:
                    self._fail(job, ["엔진 프로세스가 결과 없이 종료되었습니다"])
                else:
                    self._finish(job, data, final)
                return
            time.sleep(0.1)

    def remnant_cuts(self, raw_cuts) -> tuple[list[dict] | None, str | None]:
        """화면에서 정한 절단선 [{sheet_id, sheet_index, side, cut_at}] 확인 → (절단선 목록, 오류)."""
        if not raw_cuts:
            return [], None
        if not isinstance(raw_cuts, list):
            return None, "remnant_cuts 는 목록이어야 합니다"
        with self.lock:
            entries = {(e["sheet_id"], e["sheet_index"]): e for e in self.remnants}
        cuts = []
        for c in raw_cuts:
            try:
                key = (str(c["sheet_id"]), int(c["sheet_index"]))
                side, cut_at = str(c["side"]), float(c["cut_at"])
            except (KeyError, TypeError, ValueError):
                return None, "절단선 형식이 올바르지 않습니다"
            entry = entries.get(key)
            if entry is None:
                return None, f"{key[0]}-{key[1] + 1}: 사용하지 않은 원판입니다"
            problem = check_cut(entry, side, cut_at)
            if problem:
                return None, f"{key[0]}-{key[1] + 1}: {problem}"
            w, h = cut_size(entry["sheet_width"], entry["sheet_height"], side, cut_at)
            cuts.append({"sheet_id": key[0], "sheet_index": key[1], "side": side, "cut_at": cut_at,
                         "width": w, "height": h})
        return cuts, None

    def _finish(self, job: int, data: dict, final: dict) -> None:
        check = check_result(data, final)  # 무거울 수 있어 lock 밖에서 실행
        try:
            remnants = find_remnants(data, final)
        except Exception:  # noqa: BLE001 — 잔재 계산 실패가 결과를 막지 않게
            remnants = []
        cutpath = _cutpath_summary(data, final)
        with self.lock:
            if job != self.job:
                return
            self.result, self.check = final, check
            self.remnants = remnants
            self.cutpath = cutpath
            elapsed = round(time.monotonic() - self.started, 1) if self.started else 0.0
            run = {"id": self._next_run, "at": time.strftime("%H:%M:%S"), "elapsed": elapsed,
                   "input": data, "result": final, "check": check, "remnants": remnants, "cutpath": cutpath}
            self._next_run += 1
            self.runs = (self.runs + [run])[-MAX_RUNS:]
            self.run_id = run["id"]
            self.state = "done"
            self.finished = time.monotonic()

    def _fail(self, job: int, errors: list[str]) -> None:
        with self.lock:
            if job != self.job:
                return
            self.state, self.errors = "error", errors
            self.finished = time.monotonic()


def _cutpath_summary(data: dict, result: dict) -> dict | None:
    """공통선 모드면 절단 길이 요약 (실패해도 결과는 막지 않는다)."""
    if not (data.get("config") or {}).get("common_line"):
        return None
    try:
        return summarize(common_line_paths(data, result))
    except Exception:  # noqa: BLE001
        return None


def _open_folder(path: Path) -> None:
    if sys.platform == "win32":
        os.startfile(str(path))  # noqa: S606 — 내보내기 폴더만 (호출부에서 검사)
    else:
        import subprocess

        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(path)])


def _export_dxf(app: "App", raw: bytes = b"{}") -> tuple[int, dict]:
    from datetime import datetime

    from nestexport import export_sheets

    run = app.finished_run()
    if run is None:
        return 400, {"errors": ["내보낼 결과가 없습니다. 네스팅을 끝까지 실행하거나 중지한 뒤 내보내세요."]}
    try:
        req = json.loads(raw.decode("utf-8") or "{}")
    except (UnicodeDecodeError, json.JSONDecodeError):
        req = {}
    cuts, problem = app.remnant_cuts(req.get("remnant_cuts") if isinstance(req, dict) else None)
    if problem:
        return 400, {"errors": [problem]}
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    folder = app.export_dir / stamp
    n = 2
    while folder.exists():
        folder = app.export_dir / f"{stamp}_{n}"
        n += 1
    try:
        files = export_sheets(run[0], run[1], folder, cuts=cuts)
    except (OSError, ValueError) as e:
        return 500, {"errors": [f"DXF를 저장하지 못했습니다: {e}"]}
    return 200, {"folder": str(folder), "files": [f.name for f in files]}


def _open_export_folder(app: "App", raw: bytes) -> tuple[int, dict]:
    try:
        target = Path(json.loads(raw.decode("utf-8"))["path"]).resolve()
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, OSError):
        return 400, {"errors": ["요청 형식 오류"]}
    roots = [app.export_dir.resolve(), app.jobs_dir.resolve()]
    if not any(target == root or root in target.parents for root in roots):
        return 400, {"errors": ["내보내기·작업 폴더만 열 수 있습니다"]}
    if target == app.jobs_dir.resolve():
        target.mkdir(parents=True, exist_ok=True)  # 아직 저장한 작업이 없어도 열리게
    if not target.is_dir():
        return 404, {"errors": ["폴더가 없습니다"]}
    app.opener(target)
    return 200, {"ok": True}


def _fill_sheet_thickness(data: dict, result: dict, fallback: float) -> tuple[dict, str | None]:
    """적용에 쓸 입력 사본 — 결과에 쓰인 원판마다 두께를 채운다. 못 채우면 (사본, 오류 문구)."""
    import copy

    data = copy.deepcopy(data)
    parts = {p["id"]: p for p in data["parts"]}
    body_t: dict[str, float] = {}
    for pl in result.get("placements", []):
        t = ((parts.get(pl["part_id"]) or {}).get("source") or {}).get("thickness_mm")
        if t:
            body_t[pl["sheet_id"]] = max(body_t.get(pl["sheet_id"], 0.0), float(t))
    used = {pl["sheet_id"] for pl in result.get("placements", [])}
    missing = []
    for sh in data["sheets"]:
        if sh["id"] not in used or (sh.get("thickness") or 0) > 0:
            continue
        t = body_t.get(sh["id"]) or (fallback if fallback > 0 else 0)
        if t > 0:
            sh["thickness"] = t
        else:
            missing.append(sh["id"])
    if missing:
        return data, "두께를 모르는 원판이 있습니다: " + ", ".join(sorted(missing)) + " — 원판 표의 두께 칸을 입력하세요"
    return data, None


def _json_body(raw: bytes) -> dict:
    try:
        req = json.loads(raw.decode("utf-8") or "{}")
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {}
    return req if isinstance(req, dict) else {}


def _job_save(app: "App", raw: bytes) -> tuple[int, dict]:
    """POST /api/job/save — {name, model, ui, overwrite?, with_result?} → {name, path, folder}."""
    req = _json_body(raw)
    name = safe_job_name(req.get("name"))
    if name is None:
        return 400, {"errors": ["작업 이름을 입력하세요"]}
    model = req.get("model")
    if not isinstance(model, dict) or not isinstance(model.get("parts"), list):
        return 400, {"errors": ["저장할 파트·원판 정보가 없습니다"]}
    ui = req.get("ui") if isinstance(req.get("ui"), dict) else {}
    run = app.finished_run() if req.get("with_result", True) else None
    doc = build_job(name, model, ui, run)
    try:
        path = write_job(app.jobs_dir, name, doc, overwrite=bool(req.get("overwrite")))
    except FileExistsError:
        return 409, {"exists": True, "name": name, "errors": [f"'{name}' 작업이 이미 있습니다"]}
    except OSError as e:
        return 500, {"errors": [f"작업을 저장하지 못했습니다: {e}"]}
    return 200, {"name": name, "path": str(path), "folder": str(app.jobs_dir), "with_result": run is not None}


def _job_load(app: "App", raw: bytes) -> tuple[int, dict]:
    """POST /api/job/load — {name} (작업 폴더) 또는 {filename, data(base64)} → {model, ui, status?}."""
    import base64
    import binascii

    req = _json_body(raw)
    if req.get("data") is not None:
        try:
            text = base64.b64decode(req["data"], validate=True).decode("utf-8-sig")
        except (binascii.Error, ValueError, TypeError):
            return 400, {"errors": ["작업 파일을 읽지 못했습니다"]}
        name = safe_job_name(req.get("filename")) or "작업"
    else:
        name = safe_job_name(req.get("name"))
        if name is None:
            return 400, {"errors": ["불러올 작업을 고르세요"]}
        try:
            text = (app.jobs_dir / (name + ".nestkit")).read_text(encoding="utf-8-sig")
        except FileNotFoundError:
            return 404, {"errors": [f"'{name}' 작업이 없습니다"]}
        except OSError as e:
            return 500, {"errors": [f"작업을 읽지 못했습니다: {e}"]}
    try:
        model, ui, run = parse_job(text)
    except ValueError as e:
        return 400, {"errors": [str(e)]}
    body = {"name": name, "model": model, "ui": ui, "status": None, "warnings": []}
    if run is not None:
        code, st = app.load_run(*run)
        if code == 200:
            body["status"] = st
        else:
            body["warnings"] = ["저장된 결과는 불러오지 못했습니다 (파트·원판은 불러왔습니다)", *st["errors"]]
    return 200, body


def _call_bridge(fn, *args) -> tuple[int, dict]:
    """Fusion 브리지 호출 — 예외는 사용자에게 보여줄 오류로 변환한다."""
    import logging

    try:
        return 200, fn(*args)
    except Exception as e:  # noqa: BLE001 — Fusion API 예외 종류가 다양함
        logging.getLogger("nestkit").exception("Fusion 작업 실패")
        return 500, {"errors": [str(e) or e.__class__.__name__]}


def _import(raw: bytes) -> tuple[int, dict]:
    """POST /api/import — {filename, data(base64), unit?, tolerance?} → {parts, warnings}."""
    import base64
    import binascii

    from nestimport import NestImportError, import_file

    try:
        req = json.loads(raw.decode("utf-8"))
        content = base64.b64decode(req["data"], validate=True)
        filename = str(req["filename"])
    except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, binascii.Error) as e:
        return 400, {"errors": [f"요청 형식 오류: {e}"]}
    try:
        res = import_file(
            filename, content,
            unit=str(req.get("unit", "auto")),
            tolerance=float(req.get("tolerance", 0.1)),
        )
    except NestImportError as e:
        return 400, {"errors": [str(e)]}
    return 200, {"parts": res.parts, "warnings": res.warnings}


def _handler_for(app: App):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):  # 콘솔 소음 억제
            pass

        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, obj: dict) -> None:
            self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                       "application/json; charset=utf-8")

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                self._send(200, INDEX.read_bytes(), "text/html; charset=utf-8")
            elif self.path == "/api/presets":
                self._json(200, {"presets": [{"name": k, "input": v} for k, v in PRESETS.items()]})
            elif self.path == "/api/status":
                self._json(200, app.status())
            elif self.path == "/api/license":
                self._json(200, app.license_status())
            elif self.path == "/api/fusion":
                if app.fusion is None:
                    self._json(200, {"available": False})
                else:
                    code, body = _call_bridge(app.fusion.info)
                    self._json(code, {"available": True, **body} if code == 200 else body)
            elif self.path == "/api/settings":
                self._json(200, {"settings": load_settings(app.settings_path)})
            elif self.path == "/api/jobs":
                self._json(200, {"folder": str(app.jobs_dir), "jobs": list_jobs(app.jobs_dir)})
            elif self.path == "/api/samples":
                names = sorted(p.name for p in SAMPLES.glob("*") if p.suffix.lower() in (".dxf", ".svg"))
                self._json(200, {"samples": names})
            elif self.path.startswith("/samples/"):
                from urllib.parse import unquote

                target = (SAMPLES / unquote(self.path[len("/samples/"):])).resolve()
                if target.parent == SAMPLES.resolve() and target.is_file():
                    self._send(200, target.read_bytes(), "application/octet-stream")
                else:
                    self._json(404, {"errors": ["not found"]})
            else:
                self._json(404, {"errors": ["not found"]})

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            if self.path in LICENSED_PATHS:
                blocked = app.license_block()
                if blocked:
                    self._json(*blocked)
                    return
            if self.path == "/api/start":
                try:
                    data = json.loads(raw.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError) as e:
                    self._json(400, {"errors": [f"JSON 형식 오류: {e}"]})
                    return
                code, body = app.start(data)
                self._json(code, body)
            elif self.path == "/api/stop":
                self._json(200, app.stop())
            elif self.path == "/api/reset":
                self._json(200, app.reset())
            elif self.path == "/api/settings":
                try:
                    settings = json.loads(raw.decode("utf-8")).get("settings")
                except (UnicodeDecodeError, json.JSONDecodeError, AttributeError):
                    settings = None
                if not isinstance(settings, dict) or len(raw) > SETTINGS_MAX_BYTES:
                    self._json(400, {"errors": ["설정은 객체(JSON)여야 하고 512KB 이하여야 합니다"]})
                    return
                try:
                    save_settings(app.settings_path, settings)
                except OSError as e:
                    self._json(500, {"errors": [f"설정을 저장하지 못했습니다: {e}"]})
                    return
                self._json(200, {"ok": True})
            elif self.path == "/api/runs/select":
                try:
                    rid = int(json.loads(raw.decode("utf-8"))["id"])
                except (UnicodeDecodeError, json.JSONDecodeError, KeyError, TypeError, ValueError):
                    self._json(400, {"errors": ["요청 형식 오류"]})
                    return
                st = app.select_run(rid)
                if st is None:
                    self._json(404, {"errors": ["그 결과를 찾지 못했습니다 (실행 중에는 고를 수 없습니다)"]})
                else:
                    self._json(200, st)
            elif self.path == "/api/license/register":
                self._json(*app.license_register(raw))
            elif self.path == "/api/import":
                code, body = _import(raw)
                self._json(code, body)
            elif self.path == "/api/export/dxf":
                self._json(*_export_dxf(app, raw))
            elif self.path == "/api/job/save":
                self._json(*_job_save(app, raw))
            elif self.path == "/api/job/load":
                self._json(*_job_load(app, raw))
            elif self.path == "/api/open-folder":
                self._json(*_open_export_folder(app, raw))
            elif self.path.startswith("/api/fusion/"):
                if app.fusion is None:
                    self._json(404, {"errors": ["Fusion 안에서 실행 중이 아닙니다"]})
                elif self.path == "/api/fusion/selection":
                    self._json(*_call_bridge(app.fusion.selection_parts))
                elif self.path == "/api/fusion/undo":
                    self._json(*_call_bridge(app.fusion.undo_apply))
                elif self.path == "/api/fusion/select":
                    try:
                        req = json.loads(raw.decode("utf-8") or "{}")
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        req = None
                    source = req.get("source") if isinstance(req, dict) else ""
                    if source is not None and not isinstance(source, dict):
                        self._json(400, {"errors": ["source는 파트의 원본 정보(객체) 또는 null이어야 합니다"]})
                        return
                    self._json(*_call_bridge(app.fusion.select, source))
                elif self.path == "/api/fusion/apply":
                    run = app.finished_run()
                    if run is None:
                        self._json(400, {"errors": ["적용할 결과가 없습니다. 네스팅을 끝까지 실행하거나 중지한 뒤 적용하세요."]})
                        return
                    try:
                        req = json.loads(raw.decode("utf-8") or "{}")
                        thickness = float(req.get("thickness", 0))
                    except (ValueError, TypeError, AttributeError, UnicodeDecodeError, json.JSONDecodeError):
                        req, thickness = {}, 0.0
                    # 원판 두께: 원판 표의 두께 → 없으면 그 원판에 놓인 Fusion 바디의 두께 → 없으면 요청의 두께
                    data, problem = _fill_sheet_thickness(run[0], run[1], thickness)
                    if problem:
                        self._json(400, {"errors": [problem]})
                        return
                    thickness = max(float(s["thickness"]) for s in data["sheets"] if s.get("thickness"))
                    cuts, problem = app.remnant_cuts(req.get("remnant_cuts"))
                    if problem:
                        self._json(400, {"errors": [problem]})
                        return
                    try:
                        engrave_h = float(req.get("engrave_height", 10))
                    except (TypeError, ValueError):
                        engrave_h = -1.0
                    if not 1 <= engrave_h <= 100:
                        self._json(400, {"errors": ["파트 번호 글자 높이는 1~100 mm 여야 합니다"]})
                        return
                    options = {"cam_setup": bool(req.get("cam_setup", False)),
                               "z_origin": str(req.get("z_origin", "top")),
                               "cam_type": str(req.get("cam_type", "milling")),
                               "remnant_cuts": cuts,
                               "engrave": {"enabled": bool(req.get("engrave", False)), "height_mm": engrave_h}}
                    if options["z_origin"] not in ("top", "bottom"):
                        self._json(400, {"errors": ["스톡 원점은 원판 윗면(top) 또는 아랫면(bottom)이어야 합니다"]})
                        return
                    if options["cam_type"] not in ("milling", "jet"):
                        self._json(400, {"errors": ["장비 종류는 밀링(milling) 또는 레이저(jet)여야 합니다"]})
                        return
                    self._json(*_call_bridge(app.fusion.apply, data, run[1], thickness, options))
                else:
                    self._json(404, {"errors": ["not found"]})
            else:
                self._json(404, {"errors": ["not found"]})

    return Handler


class _ExclusiveServer(ThreadingHTTPServer):
    # HTTPServer 기본값(SO_REUSEADDR)은 Windows에서 '사용 중인 포트에 중복 바인드'를 허용해
    # 서버가 조용히 두 개 뜬다. 포트를 독점하도록 끈다.
    allow_reuse_address = False

    def server_bind(self):
        import socket

        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):  # Windows
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def make_server(
    host: str = "127.0.0.1", port: int = 8765, engine_factory=None, fusion=None,
    settings_path=None, export_dir=None, license=None, jobs_dir=None,
) -> ThreadingHTTPServer:
    app = App(engine_factory=engine_factory, fusion=fusion,
              settings_path=settings_path, export_dir=export_dir, license=license, jobs_dir=jobs_dir)
    if license is not None:  # PC 정보 읽기(1~2초)를 미리 해 둔다 — 패널이 뜰 때 기다리지 않게
        threading.Thread(target=app.license_status, name="NestKitLicense", daemon=True).start()
    server = _ExclusiveServer((host, port), _handler_for(app))
    server.daemon_threads = True
    server.app = app  # type: ignore[attr-defined]
    return server


def main() -> None:
    import webbrowser

    port = 8765
    if "--port" in sys.argv:
        port = int(sys.argv[sys.argv.index("--port") + 1])
    dirs = {}
    if "--sandbox" in sys.argv:  # 점검용: 설정·내보내기·작업 파일을 이 폴더에 (사용자 설정을 건드리지 않게)
        box = Path(sys.argv[sys.argv.index("--sandbox") + 1]).resolve()
        dirs = {"settings_path": box / "settings.json", "export_dir": box / "내보내기", "jobs_dir": box / "작업"}
        print(f"점검 모드: 설정·내보내기·작업 = {box}")
    server = None
    for candidate in range(port, port + 10):  # 사용 중이면 다음 빈 포트로
        try:
            server = make_server(port=candidate, license=default_manager(), **dirs)
            break
        except OSError:
            print(f"포트 {candidate}이(가) 사용 중이라 다음 포트를 시도합니다")
    if server is None:
        print(f"포트 {port}~{port + 9}가 모두 사용 중입니다. --port 로 다른 포트를 지정하세요.")
        return
    url = f"http://127.0.0.1:{server.server_address[1]}"
    print(f"네스팅 엔진 테스트 페이지: {url}  (종료: Ctrl+C)")
    if "--no-browser" not in sys.argv:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.app.shutdown()  # type: ignore[attr-defined]
        server.server_close()


if __name__ == "__main__":
    main()

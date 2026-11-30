"""작업 파일(.nestkit) — 파트·원판·설정과 결과를 파일 하나로 저장했다가 다시 불러온다 (B2).

형식(JSON, UTF-8):
  {"format": "nestkit-job", "version": 1, "name": "...", "saved": "YYYY-MM-DD HH:MM",
   "model": {parts, sheets, config},          # 편집 중이던 입력
   "ui": {thickness, unit, cam, engrave, cuts},  # 화면 옵션
   "run": {"input": {...}, "result": {...}} | null}   # 고른 결과 (있으면)
"""

from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

FORMAT = "nestkit-job"
VERSION = 1
SUFFIX = ".nestkit"
MAX_NAME = 80
_BAD = re.compile(r'[\/:*?"<>|\x00-\x1f]')


def default_jobs_dir() -> Path:
    from demo.paths import documents_dir

    return documents_dir() / "NestKit 작업"


def safe_job_name(name) -> str | None:
    """파일 이름으로 쓸 수 있는 작업 이름 (못 쓰는 글자는 _, 앞뒤 공백·점 제거). 비면 None."""
    if not isinstance(name, str):
        return None
    name = _BAD.sub("_", name).strip().strip(".").strip()
    if name.lower().endswith(SUFFIX):
        name = name[: -len(SUFFIX)].strip()
    return name[:MAX_NAME] or None


def build_job(name: str, model: dict, ui: dict | None, run: tuple[dict, dict] | None) -> dict:
    return {
        "format": FORMAT, "version": VERSION, "name": name,
        "saved": time.strftime("%Y-%m-%d %H:%M"),
        "model": model, "ui": ui or {},
        "run": {"input": run[0], "result": run[1]} if run else None,
    }


def write_job(folder: Path, name: str, doc: dict, overwrite: bool = False) -> Path:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / (name + SUFFIX)
    if path.exists() and not overwrite:
        raise FileExistsError(path)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)
    return path


def list_jobs(folder: Path) -> list[dict]:
    """저장된 작업 (최근 것 먼저)."""
    folder = Path(folder)
    if not folder.is_dir():
        return []
    out = []
    for p in folder.glob("*" + SUFFIX):
        try:
            mtime = p.stat().st_mtime
        except OSError:
            continue
        out.append({"name": p.stem, "saved": time.strftime("%Y-%m-%d %H:%M", time.localtime(mtime)), "_t": mtime})
    out.sort(key=lambda j: j["_t"], reverse=True)
    for j in out:
        del j["_t"]
    return out


def parse_job(text: str) -> tuple[dict, dict, tuple[dict, dict] | None]:
    """작업 파일 → (model, ui, run). 형식이 틀리면 ValueError(사용자에게 보일 문구)."""
    try:
        doc = json.loads(text)
    except (ValueError, TypeError):
        raise ValueError("작업 파일을 읽지 못했습니다 (JSON 형식이 아닙니다)") from None
    if not isinstance(doc, dict) or doc.get("format") != FORMAT:
        raise ValueError("NestKit 작업 파일(.nestkit)이 아닙니다")
    if not isinstance(doc.get("version"), int) or doc["version"] > VERSION:
        raise ValueError("더 새 버전의 NestKit에서 저장한 작업입니다 — NestKit을 업데이트하세요")
    model = doc.get("model")
    if not isinstance(model, dict):
        raise ValueError("작업 파일에 파트·원판 정보가 없습니다")
    for key in ("parts", "sheets"):
        if not isinstance(model.get(key, []), list):
            raise ValueError(f"작업 파일의 {key} 형식이 잘못됐습니다")
    if not isinstance(model.get("config", {}), dict):
        raise ValueError("작업 파일의 config 형식이 잘못됐습니다")
    ui = doc.get("ui") if isinstance(doc.get("ui"), dict) else {}
    run = doc.get("run")
    if run is not None:
        if not (isinstance(run, dict) and isinstance(run.get("input"), dict) and isinstance(run.get("result"), dict)
                and isinstance(run["result"].get("placements"), list)):
            raise ValueError("작업 파일의 결과 형식이 잘못됐습니다")
        run = (run["input"], run["result"])
    return model, ui, run

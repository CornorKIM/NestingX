"""NestKit 라이선스 관리 사이트 — 회사 서버에서 돌리고, 밖에서는 Tailscale Funnel 주소로 접속.

실행:  .venv\\Scripts\\python -m nestadmin.web --data "<문서>\\NestKit 라이선스 관리"
계정:  .venv\\Scripts\\python -m nestadmin.web --set-password <아이디>
잠금 풀기: .venv\\Scripts\\python -m nestadmin.web --unlock <아이디>

127.0.0.1 에만 열린다. 발급·저장은 tkinter 프로그램과 같은 service/store/share 를 그대로 쓴다.
서명 키는 메모리에만 두고 어떤 응답에도 넣지 않는다.
"""

from __future__ import annotations

import argparse
import base64
import getpass
import json
import re
import subprocess
import sys
import tempfile
import threading
from datetime import date, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from nestadmin import service, share  # noqa: E402
from nestadmin.store import AdminDB  # noqa: E402
from nestadmin.webauth import Sessions, Users  # noqa: E402
from nestadmin.webdata import AccessLog, DataLock, daily_backup, require_db  # noqa: E402

PAGE = Path(__file__).resolve().parent / "web.html"
COOKIE = "nk_admin"
USERS_FILE = "web_users.json"
UNLOCK_FILE = "web_unlock.txt"
LOG_FILE = "web_access.log"
MAX_BODY = 2 * 1024 * 1024
COMPANY_FIELDS = ("name", "contact", "phone", "email", "autodesk_account", "fusion_start", "fusion_end", "memo")


class ApiError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def request_unlock(data_dir: Path, user: str) -> None:
    """서버 cmd에서 잠금 풀기 요청 — 실행 중인 사이트가 다음 로그인 때 읽고 지운다."""
    with open(Path(data_dir) / UNLOCK_FILE, "a", encoding="utf-8") as f:
        f.write(user.strip() + "\n")


def _git_version() -> dict:
    try:
        out = subprocess.run(["git", "-C", str(ROOT), "log", "-1", "--format=%h %cs"], capture_output=True,
                             text=True, timeout=5).stdout.split()
        return {"commit": out[0], "date": out[1]} if len(out) == 2 else {}
    except (OSError, subprocess.SubprocessError):
        return {}


class App:
    def __init__(self, data_dir: Path, secret: bytes | None, share_dir: Path | None = None,
                 version: dict | None = None, version_file: Path | None = None) -> None:
        self.data_dir = Path(data_dir)
        self.db = AdminDB(require_db(self.data_dir), check_same_thread=False)
        self.secret = secret
        self.lock = threading.RLock()
        self.users = Users(self.data_dir / USERS_FILE)
        self.sessions = Sessions()
        self.log = AccessLog(self.data_dir / LOG_FILE)
        saved = self.db.get_setting("share_dir")
        self.share_dir = Path(saved) if saved else Path(share_dir) if share_dir else share.default_share_dir()
        self.version = version if version is not None else _git_version()
        self.version_file = Path(version_file) if version_file else None

    def close(self) -> None:
        self.db.close()

    # ------------------------------------------------------------ 공통
    def apply_unlocks(self) -> None:
        p = self.data_dir / UNLOCK_FILE
        if not p.exists():
            return
        try:
            names = p.read_text(encoding="utf-8").split()
            p.unlink()
        except OSError:
            return
        for name in names:
            self.users.unlock(name)
            self.log.write(name, "잠금 풀기 (서버)")

    def before_write(self) -> None:
        daily_backup(self.db.path, date.today())

    def after_change(self) -> str | None:
        """공유 엑셀 자동 저장 — 실패해도 변경은 성공. 경고 문구를 돌려준다."""
        if self.db.get_setting("share_auto", "1") != "1":
            return None
        try:
            share.export_sheet(self.db, self.share_dir, data_dir=self.data_dir)
            return None
        except (share.ShareError, OSError) as e:
            return f"공유 엑셀을 저장하지 못했습니다: {e}"
        except Exception as e:  # noqa: BLE001 — 저장은 이미 끝났으므로 어떤 오류든 경고로만
            self.log.write("-", "공유 엑셀 오류", f"{type(e).__name__}: {e}")
            return "공유 엑셀을 저장하지 못했습니다 (내용에 엑셀이 받지 않는 글자가 있을 수 있습니다)"

    def update_info(self) -> dict | None:
        if not self.version_file:
            return None
        try:
            return json.loads(self.version_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def issued_dir(self) -> Path:
        return self.data_dir / service.ISSUED_DIR


def _company_fields(body: dict) -> dict:
    return {k: body[k] for k in COMPANY_FIELDS if k in body}


def _int(text: str) -> int:
    return int(text)


def make_handler(app: App):
    class Handler(BaseHTTPRequestHandler):
        server_version = "NestKitAdmin"
        sys_version = ""

        def log_message(self, *args) -> None:  # 요청마다 콘솔에 찍지 않는다
            pass

        # -------------------------------------------------------- 응답
        def _headers(self, status: int, ctype: str, length: int, extra: dict | None = None) -> None:
            self.send_response(status)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(length))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "same-origin")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.end_headers()

        def _json(self, status: int, obj, extra: dict | None = None) -> None:
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self._headers(status, "application/json; charset=utf-8", len(raw), extra)
            self.wfile.write(raw)

        def _file(self, raw: bytes, ctype: str, name: str) -> None:
            fallback = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("_") or "download"
            disp = f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{quote(name)}"
            self._headers(200, ctype, len(raw), {"Content-Disposition": disp})
            self.wfile.write(raw)

        # -------------------------------------------------------- 요청
        def _token(self) -> str | None:
            for part in (self.headers.get("Cookie") or "").split(";"):
                k, _, v = part.strip().partition("=")
                if k == COOKIE:
                    return v
            return None

        def _user(self) -> str:
            user = app.sessions.get(self._token())
            if user is None:
                raise ApiError(401, "로그인이 필요합니다")
            return user

        def _same_origin(self) -> bool:
            host = self.headers.get("Host", "")
            src = self.headers.get("Origin") or self.headers.get("Referer")
            return bool(src) and bool(host) and urlparse(src).netloc == host

        def _body(self) -> dict:
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_BODY:
                raise ApiError(413, "보낸 내용이 너무 큽니다")
            raw = self.rfile.read(n) if n else b""
            if not raw:
                return {}
            try:
                body = json.loads(raw)
            except ValueError:
                raise ApiError(400, "요청 형식이 올바르지 않습니다") from None
            if not isinstance(body, dict):
                raise ApiError(400, "요청 형식이 올바르지 않습니다")
            return body

        def do_GET(self) -> None:  # noqa: N802
            self._dispatch("GET")

        def do_POST(self) -> None:  # noqa: N802
            self._dispatch("POST")

        def _dispatch(self, method: str) -> None:
            url = urlparse(self.path)
            path, query = url.path, parse_qs(url.query)
            try:
                if method == "GET" and path in ("/", "/index.html"):
                    if not PAGE.is_file():
                        raise ApiError(404, "화면 파일이 없습니다")
                    raw = PAGE.read_bytes()
                    self._headers(200, "text/html; charset=utf-8", len(raw))
                    self.wfile.write(raw)
                    return
                if method == "POST":
                    if not self._same_origin():
                        raise ApiError(403, "다른 사이트에서 보낸 요청은 받지 않습니다")
                    body = self._body()
                    if path == "/api/login":
                        return self._login(body)
                    user = self._user()
                    return self._post(user, path, body)
                user = self._user()
                return self._get(user, path, query)
            except ApiError as e:
                self._json(e.status, {"error": str(e)})
            except (ValueError, KeyError) as e:
                self._json(400, {"error": str(e).strip("'\"")})
            except Exception as e:  # noqa: BLE001 — 사이트가 멈추지 않게
                app.log.write("-", "서버 오류", f"{type(e).__name__}: {e}")
                self._json(500, {"error": "서버에서 문제가 생겼습니다. 다시 시도하세요."})

        # -------------------------------------------------------- 로그인
        def _login(self, body: dict) -> None:
            app.apply_unlocks()
            user = str(body.get("user", "")).strip()
            result = app.users.check(user, str(body.get("password", "")))
            if result == "locked":
                app.log.write(user, "로그인 거부 (잠김)")
                raise ApiError(403, "로그인 실패가 많아 15분 동안 잠겼습니다. 급하면 서버에서 잠금을 푸세요.")
            if result != "ok":
                app.log.write(user, "로그인 실패")
                raise ApiError(401, "아이디 또는 비밀번호가 틀렸습니다")
            token = app.sessions.create(user)
            app.log.write(user, "로그인")
            cookie = f"{COOKIE}={token}; HttpOnly; Secure; SameSite=Strict; Path=/"
            self._json(200, {"user": user}, {"Set-Cookie": cookie})

        # -------------------------------------------------------- GET
        def _get(self, user: str, path: str, query: dict) -> None:
            q = {k: v[0] for k, v in query.items()}
            if path == "/api/me":
                return self._json(200, {"user": user, "key_ok": app.secret is not None,
                                        "version": app.version, "update": app.update_info()})
            with app.lock:
                if path == "/api/companies":
                    return self._json(200, {"companies": app.db.list_companies(q.get("q", ""))})
                if m := re.fullmatch(r"/api/companies/(\d+)", path):
                    cid = _int(m[1])
                    c = app.db.get_company(cid)
                    if c is None:
                        raise ApiError(404, "업체를 찾지 못했습니다")
                    lic = [{k: v for k, v in r.items() if k != "file"} for r in app.db.list_licenses(cid)]
                    return self._json(200, {"company": c, "pcs": app.db.list_pcs(cid), "licenses": lic})
                if path == "/api/suggest-expiry":
                    current = None
                    if q.get("pc"):
                        pc = app.db.get_pc(_int(q["pc"]))
                        rows = app.db.list_pcs(pc["company_id"]) if pc else []
                        current = next((r["expires"] for r in rows if r["id"] == pc["id"]), None) if pc else None
                    exp = service.suggest_expiry(q.get("start", ""), current, _int(q.get("days", "365")),
                                                 continue_from_current=q.get("cont") == "1")
                    return self._json(200, {"expires": exp})
                if m := re.fullmatch(r"/api/licenses/(\d+)/file", path):
                    row = app.db.get_license(_int(m[1]))
                    issued = app.issued_dir().resolve()
                    p = Path(row["file"]).resolve() if row else None
                    if p is None or not p.is_relative_to(issued) or not p.is_file():
                        raise ApiError(404, "활성화 파일을 찾지 못했습니다")
                    return self._file(p.read_bytes(), "application/octet-stream", p.name)
                if path == "/api/export.xlsx":
                    buf = BytesIO()
                    share.build_workbook(app.db).save(buf)
                    return self._file(buf.getvalue(),
                                      "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                      share.FILE_NAME)
            raise ApiError(404, "없는 주소입니다")

        # -------------------------------------------------------- POST
        def _post(self, user: str, path: str, body: dict) -> None:
            if path == "/api/logout":
                tok = self._token()
                if tok:
                    app.sessions.drop(tok)
                app.log.write(user, "로그아웃")
                return self._json(200, {"ok": True},
                                  {"Set-Cookie": f"{COOKIE}=; HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=0"})
            with app.lock:
                app.before_write()
                result = self._change(user, path, body)
                warning = app.after_change()
            if warning:
                result["share_warning"] = warning
            self._json(200, result)

        def _change(self, user: str, path: str, body: dict) -> dict:
            db = app.db
            if path == "/api/companies":
                cid = db.add_company(**_company_fields(body))
                app.log.write(user, "업체 등록", str(body.get("name", "")))
                return {"id": cid}
            if m := re.fullmatch(r"/api/companies/(\d+)", path):
                cid = _int(m[1])
                if db.get_company(cid) is None:
                    raise ApiError(404, "업체를 찾지 못했습니다")
                db.update_company(cid, **_company_fields(body))
                app.log.write(user, "업체 수정", db.get_company(cid)["name"])
                return {"id": cid}
            if m := re.fullmatch(r"/api/companies/(\d+)/delete", path):
                c = db.get_company(_int(m[1]))
                if c is None:
                    raise ApiError(404, "업체를 찾지 못했습니다")
                db.delete_company(c["id"])
                app.log.write(user, "업체 삭제", c["name"])
                return {"ok": True}
            if m := re.fullmatch(r"/api/companies/(\d+)/pcs", path):
                c = db.get_company(_int(m[1]))
                if c is None:
                    raise ApiError(404, "업체를 찾지 못했습니다")
                try:
                    raw = base64.b64decode(str(body.get("data_b64", "")), validate=True)
                except ValueError:
                    raise ApiError(400, "PC_Info.txt 파일을 읽지 못했습니다") from None
                with tempfile.TemporaryDirectory() as tmp:
                    p = Path(tmp) / "PC_Info.txt"
                    p.write_bytes(raw)
                    pc_id, state = service.import_pc_info(db, c["id"], p)
                app.log.write(user, "PC 가져오기", f"{c['name']} {db.get_pc(pc_id)['computer']}")
                return {"pc_id": pc_id, "state": state}
            if m := re.fullmatch(r"/api/pcs/(\d+)/delete", path):
                pc = db.get_pc(_int(m[1]))
                if pc is None:
                    raise ApiError(404, "PC를 찾지 못했습니다")
                db.delete_pc(pc["id"])
                app.log.write(user, "PC 삭제", f"{pc['company']} {pc['computer']}")
                return {"ok": True}
            if m := re.fullmatch(r"/api/pcs/(\d+)/issue", path):
                if app.secret is None:
                    raise ApiError(400, "서버에 서명 키가 없습니다. 서버의 데이터 폴더에 서명 키를 넣고 사이트를 다시 켜세요.")
                pc_id = _int(m[1])
                out = service.issue_access(db, app.secret, pc_id, str(body.get("start", "")),
                                           str(body.get("expires", "")), app.issued_dir())
                row = db.con.execute("SELECT id FROM licenses WHERE file = ? ORDER BY id DESC LIMIT 1",
                                     (str(out),)).fetchone()
                pc = db.get_pc(pc_id)
                app.log.write(user, "발급", f"{pc['company']} {pc['computer']} {body.get('start')}~{body.get('expires')}")
                return {"license_row_id": row["id"], "file_name": out.name}
            if path == "/api/confirm":
                row = service.confirm_activation(db, str(body.get("code", "")))
                app.log.write(user, "활성화 확인", f"{row['company']} {row['computer']} {row['activated']}")
                return {k: row[k] for k in ("company", "computer", "starts", "expires", "activated")}
            raise ApiError(404, "없는 주소입니다")

    return Handler


def make_server(data_dir: Path, secret: bytes | None, port: int = 8800, share_dir: Path | None = None,
                version: dict | None = None, version_file: Path | None = None) -> ThreadingHTTPServer:
    app = App(data_dir, secret, share_dir=share_dir, version=version, version_file=version_file)
    srv = ThreadingHTTPServer(("127.0.0.1", port), make_handler(app))
    srv.daemon_threads = True
    srv.app = app
    return srv


def seconds_until(hhmm: str, now: datetime | None = None) -> float:
    """다음 hh:mm 까지 초 (지금과 같으면 내일)."""
    now = now or datetime.now()
    h, m = (int(x) for x in hhmm.split(":"))
    target = now.replace(hour=h, minute=m, second=0, microsecond=0)
    if target <= now:
        target += timedelta(days=1)
    return (target - now).total_seconds()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m nestadmin.web", description="NestKit 라이선스 관리 사이트")
    ap.add_argument("--data", type=Path, default=None, help="데이터 폴더 (licenses.db·서명 키가 있는 곳)")
    ap.add_argument("--port", type=int, default=8800)
    ap.add_argument("--share-dir", type=Path, default=None)
    ap.add_argument("--version-file", type=Path, default=None)
    ap.add_argument("--set-password", metavar="아이디")
    ap.add_argument("--unlock", metavar="아이디")
    ap.add_argument("--check", action="store_true", help="실행 준비만 확인하고 끝낸다")
    ap.add_argument("--restart-at", metavar="HH:MM", help="이 시각에 스스로 끝낸다 (서비스 스크립트가 업데이트 후 다시 켬)")
    a = ap.parse_args(argv)
    data = a.data or service.default_data_dir()
    try:
        require_db(data)
    except FileNotFoundError as e:
        print(f"[중지] {e}", file=sys.stderr)
        return 2
    if a.set_password:
        pw = getpass.getpass("새 비밀번호 (12자 이상): ")
        if pw != getpass.getpass("한 번 더: "):
            print("두 비밀번호가 다릅니다.", file=sys.stderr)
            return 1
        try:
            Users(data / USERS_FILE).set_password(a.set_password, pw)
        except ValueError as e:
            print(e, file=sys.stderr)
            return 1
        print(f"'{a.set_password}' 계정을 저장했습니다. 사이트가 켜져 있으면 바로 쓸 수 있습니다.")
        return 0
    if a.unlock:
        request_unlock(data, a.unlock)
        print(f"'{a.unlock}' 잠금 풀기를 요청했습니다. 다음 로그인부터 풀립니다.")
        return 0
    secret = None
    key = data / service.KEY_NAME
    try:
        secret = service.load_signing_key(key)
    except ValueError as e:
        print(f"[주의] 서명 키를 쓸 수 없어 발급이 막힙니다: {e}", file=sys.stderr)
    if not (data / USERS_FILE).exists():
        print("[주의] 관리자 계정이 없습니다. 먼저 --set-password <아이디> 로 만드세요.", file=sys.stderr)
    if a.check:
        return 0
    lock = DataLock(data)
    try:
        lock.acquire()
    except RuntimeError as e:
        print(f"[중지] {e}", file=sys.stderr)
        return 3
    srv = make_server(data, secret, a.port, share_dir=a.share_dir, version_file=a.version_file)
    print(f"NestKit 라이선스 관리 사이트: http://127.0.0.1:{srv.server_address[1]}  (끄려면 Ctrl+C)")
    if a.restart_at:
        timer = threading.Timer(seconds_until(a.restart_at), srv.shutdown)
        timer.daemon = True
        timer.start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
        srv.app.close()
        lock.release()
    return 0


if __name__ == "__main__":
    sys.exit(main())

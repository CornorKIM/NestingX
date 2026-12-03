"""라이선스 관리 사이트 — 서버·API (실제 서버를 띄워 HTTP로)."""

import base64
import http.client
import json
import sqlite3
import sys
import threading
from datetime import date, datetime
from io import BytesIO
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from nestadmin import web, webauth  # noqa: E402
from nestadmin.store import AdminDB  # noqa: E402
from nestlicense import activation, ed25519  # noqa: E402
from nestlicense.license import FileStore, LicenseManager  # noqa: E402
from nestlicense.pcinfo import pc_code  # noqa: E402

SECRET = bytes(range(32))
PUBLIC = ed25519.public_key(SECRET)
PC_A = {"guid": "a" * 12, "uuid": "b" * 12, "serial": "c" * 12, "cpu": "d" * 12}
PW = "correct-horse-42"


@pytest.fixture(autouse=True)
def fast_hash(monkeypatch):
    monkeypatch.setattr(webauth, "ITERATIONS", 1000)


class Client:
    def __init__(self, port):
        self.port = port
        self.cookie = None
        self.bodies: list[bytes] = []

    def req(self, method, path, body=None, origin="same", headers=None):
        con = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        h = {"Host": f"127.0.0.1:{self.port}"}
        if origin == "same":
            h["Origin"] = f"http://127.0.0.1:{self.port}"
        elif origin:
            h["Origin"] = origin
        if self.cookie:
            h["Cookie"] = self.cookie
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            h["Content-Type"] = "application/json"
        h.update(headers or {})
        con.request(method, path, body=data, headers=h)
        r = con.getresponse()
        raw = r.read()
        self.bodies.append(raw)
        for k, v in r.getheaders():
            if k.lower() == "set-cookie":
                self.last_set_cookie = v
                self.cookie = v.split(";", 1)[0]
        con.close()
        return r.status, raw, dict(r.getheaders())

    def json(self, method, path, body=None, **kw):
        status, raw, _ = self.req(method, path, body, **kw)
        return status, (json.loads(raw) if raw else None)

    def login(self, user="ghkim", pw=PW):
        return self.json("POST", "/api/login", {"user": user, "password": pw})


@pytest.fixture()
def site(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    AdminDB(data / "licenses.db").close()
    webauth.Users(data / "web_users.json").set_password("ghkim", PW)
    srv = web.make_server(data, SECRET, port=0, share_dir=tmp_path / "share")
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield srv, Client(srv.server_address[1]), data
    srv.shutdown()
    srv.server_close()
    srv.app.close()


def _pc_info_b64(pc, name):
    text = f"아래 라이선스 요청 코드를 판매처에 보내 주세요.\n\n{pc_code(pc)} : {name}\n"
    return base64.b64encode(text.encode("utf-8-sig")).decode()


def _company(c, name="한빛산업"):
    s, j = c.json("POST", "/api/companies", {"name": name, "contact": "김대리", "fusion_end": "2026-12-31"})
    assert s == 200, j
    return j["id"]


def _pc(c, cid, pc=PC_A, name="GH_LAPTOP"):
    s, j = c.json("POST", f"/api/companies/{cid}/pcs", {"data_b64": _pc_info_b64(pc, name)})
    assert s == 200, j
    return j["pc_id"]


def test_requires_login(site):
    _, c, data = site
    db = AdminDB(data / "licenses.db")
    db.add_company(name="비밀업체")
    db.close()
    for method, path in (("GET", "/api/companies"), ("GET", "/api/companies/1"), ("GET", "/api/me"),
                         ("POST", "/api/companies"), ("POST", "/api/pcs/1/issue"), ("GET", "/api/export.xlsx"),
                         ("GET", "/api/licenses/1/file"), ("POST", "/api/confirm")):
        status, raw, _ = c.req(method, path, {} if method == "POST" else None)
        assert status == 401, path
        assert "비밀업체".encode() not in raw


def test_login_logout_and_cookie_flags(site):
    _, c, _ = site
    assert c.login(pw="wrong-password-x")[0] == 401
    s, j = c.login()
    assert s == 200 and j["user"] == "ghkim"
    flags = c.last_set_cookie.lower()
    assert "httponly" in flags and "secure" in flags and "samesite=strict" in flags
    s, me = c.json("GET", "/api/me")
    assert s == 200 and me["user"] == "ghkim" and me["key_ok"] is True
    assert c.json("POST", "/api/logout", {})[0] == 200
    assert c.json("GET", "/api/me")[0] == 401


def test_lockout_via_http(site):
    _, c, _ = site
    for _ in range(5):
        assert c.login(pw="wrong-password-x")[0] == 401
    s, j = c.login()
    assert s == 403 and "잠겼" in j["error"]


def test_unlock_by_file(site):
    _, c, data = site
    for _ in range(5):
        c.login(pw="wrong-password-x")
    assert c.login()[0] == 403
    web.request_unlock(data, "ghkim")
    assert c.login()[0] == 200


def test_post_with_foreign_origin_rejected(site):
    _, c, _ = site
    c.login()
    s, _ = c.json("POST", "/api/companies", {"name": "x"}, origin="https://evil.test")
    assert s == 403
    s, _ = c.json("POST", "/api/companies", {"name": "x"}, origin=None)  # Origin·Referer 둘 다 없음
    assert s == 403
    assert c.json("GET", "/api/companies")[1]["companies"] == []


def test_full_flow(site, tmp_path):
    _, c, data = site
    c.login()
    cid = _company(c)
    s, j = c.json("POST", f"/api/companies/{cid}", {"phone": "02-123-4567"})
    assert s == 200
    pc_id = _pc(c, cid)
    s, j = c.json("GET", f"/api/suggest-expiry?start=2026-12-03&days=365&pc={pc_id}&cont=1")
    assert j["expires"] == "2027-12-03"
    s, j = c.json("POST", f"/api/pcs/{pc_id}/issue", {"start": "2026-12-03", "expires": "2027-12-03"})
    assert s == 200, j
    row = j["license_row_id"]
    assert j["file_name"] == "PC_Access_한빛산업_GH_LAPTOP_20271203.nkey"
    status, blob, headers = c.req("GET", f"/api/licenses/{row}/file")
    assert status == 200 and "attachment" in headers["Content-Disposition"]
    buyer = tmp_path / "buyer"
    buyer.mkdir()
    m = LicenseManager(buyer / "license.json", [FileStore(buyer / "binding.dat")], pc_reader=lambda: dict(PC_A),
                       now=lambda: datetime(2026, 12, 3, 9), public_key=PUBLIC)
    st = m.register(blob)
    assert st["ok"] and st["company"] == "한빛산업" and st["expires"] == "2027-12-03"
    s, detail = c.json("GET", f"/api/companies/{cid}")
    assert detail["company"]["phone"] == "02-123-4567"
    assert detail["pcs"][0]["expires"] == "2027-12-03"
    assert len(detail["licenses"]) == 1 and "file" not in detail["licenses"][0]
    lic_id = AdminDB(data / "licenses.db").list_licenses(cid)[0]["license_id"]
    code = activation.confirm_code(lic_id, pc_code(PC_A), date(2026, 12, 4))
    s, j = c.json("POST", "/api/confirm", {"code": code})
    assert s == 200 and j["company"] == "한빛산업"
    s, detail = c.json("GET", f"/api/companies/{cid}")
    assert detail["licenses"][0]["activated"] == "2026-12-04"
    assert (data / "백업").is_dir()
    log = (data / "web_access.log").read_text(encoding="utf-8")
    assert "로그인" in log and "발급" in log
    # 지우기
    assert c.json("POST", f"/api/pcs/{pc_id}/delete", {})[0] == 200
    assert c.json("POST", f"/api/companies/{cid}/delete", {})[0] == 200
    assert c.json("GET", "/api/companies")[1]["companies"] == []


def test_errors_are_korean(site):
    _, c, _ = site
    c.login()
    cid = _company(c)
    s, j = c.json("POST", "/api/companies", {"name": "한빛산업"})
    assert s == 400 and "이미 등록된 업체명" in j["error"]
    s, j = c.json("POST", f"/api/companies/{cid}/pcs", {"data_b64": base64.b64encode(b"nothing").decode()})
    assert s == 400 and "요청 코드" in j["error"]
    pc_id = _pc(c, cid)
    s, j = c.json("POST", f"/api/pcs/{pc_id}/issue", {"start": "2026-12-03", "expires": "2026-11-01"})
    assert s == 400 and "만료일" in j["error"]
    s, j = c.json("POST", "/api/confirm", {"code": "abc"})
    assert s == 400 and "형식" in j["error"]
    assert c.json("GET", "/api/companies/9999")[0] == 404


def test_secret_never_in_responses(site):
    _, c, _ = site
    c.login()
    cid = _company(c)
    pc_id = _pc(c, cid)
    _, j = c.json("POST", f"/api/pcs/{pc_id}/issue", {"start": "2026-12-03", "expires": "2027-12-03"})
    c.req("GET", f"/api/licenses/{j['license_row_id']}/file")
    c.json("GET", f"/api/companies/{cid}")
    c.json("GET", "/api/me")
    c.req("GET", "/api/export.xlsx")
    c.req("GET", "/")
    secret_hex = SECRET.hex().encode()
    for body in c.bodies:
        assert secret_hex not in body.lower()


def test_no_key_blocks_issue(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    AdminDB(data / "licenses.db").close()
    webauth.Users(data / "web_users.json").set_password("ghkim", PW)
    srv = web.make_server(data, None, port=0, share_dir=tmp_path / "share")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        c = Client(srv.server_address[1])
        c.login()
        assert c.json("GET", "/api/me")[1]["key_ok"] is False
        cid = _company(c)
        pc_id = _pc(c, cid)
        s, j = c.json("POST", f"/api/pcs/{pc_id}/issue", {"start": "2026-12-03", "expires": "2027-12-03"})
        assert s == 400 and "서명 키" in j["error"]
    finally:
        srv.shutdown()
        srv.server_close()
        srv.app.close()


def test_download_outside_issued_rejected(site, tmp_path):
    _, c, data = site
    c.login()
    cid = _company(c)
    pc_id = _pc(c, cid)
    _, j = c.json("POST", f"/api/pcs/{pc_id}/issue", {"start": "2026-12-03", "expires": "2027-12-03"})
    outside = tmp_path / "outside.nkey"
    outside.write_bytes(b"x")
    con = sqlite3.connect(data / "licenses.db")
    con.execute("UPDATE licenses SET file = ?", (str(outside),))
    con.commit()
    con.close()
    assert c.req("GET", f"/api/licenses/{j['license_row_id']}/file")[0] == 404
    assert c.req("GET", "/api/licenses/9999/file")[0] == 404


def test_concurrent_issue(site):
    _, c, data = site
    c.login()
    cid = _company(c)
    pc_id = _pc(c, cid)
    results = []

    def one(i):
        cl = Client(c.port)
        cl.cookie = c.cookie
        results.append(cl.json("POST", f"/api/pcs/{pc_id}/issue",
                               {"start": "2026-12-03", "expires": f"2027-12-{i + 10:02d}"})[0])

    threads = [threading.Thread(target=one, args=(i,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results == [200] * 8
    assert len(AdminDB(data / "licenses.db").list_licenses(cid)) == 8


def test_share_failure_does_not_fail_issue(site, tmp_path):
    srv, c, data = site
    c.login()
    blocker = tmp_path / "not_a_folder"
    blocker.write_text("x")
    srv.app.share_dir = blocker
    cid = _company(c)
    pc_id = _pc(c, cid)
    s, j = c.json("POST", f"/api/pcs/{pc_id}/issue", {"start": "2026-12-03", "expires": "2027-12-03"})
    assert s == 200 and j.get("share_warning")


def test_share_saved_after_change(site, tmp_path):
    _, c, _ = site
    c.login()
    _company(c)
    assert (tmp_path / "share" / "NestKit_발급현황.xlsx").is_file()


def test_export_xlsx_opens(site):
    import openpyxl

    _, c, _ = site
    c.login()
    _company(c)
    status, raw, headers = c.req("GET", "/api/export.xlsx")
    assert status == 200 and "attachment" in headers["Content-Disposition"]
    wb = openpyxl.load_workbook(BytesIO(raw))
    assert wb.sheetnames


def test_main_refuses_missing_db(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    assert web.main(["--data", str(empty), "--port", "0", "--check"]) != 0
    assert not (empty / "licenses.db").exists()


def test_share_non_os_error_does_not_fail_issue(site, monkeypatch):
    """공유 엑셀이 OSError가 아닌 오류로 실패해도 발급은 성공 (검토 7)."""
    from nestadmin import share

    _, c, _ = site
    c.login()
    cid = _company(c)
    pc_id = _pc(c, cid)

    def boom(*a, **k):
        raise ValueError("IllegalCharacterError 흉내")

    monkeypatch.setattr(share, "export_sheet", boom)
    s, j = c.json("POST", f"/api/pcs/{pc_id}/issue", {"start": "2026-12-03", "expires": "2027-12-03"})
    assert s == 200 and j.get("share_warning") and j["license_row_id"]


def test_main_refuses_when_data_locked(tmp_path):
    """예전 관리 프로그램이 먼저 열려 있으면 사이트가 켜지지 않는다 (검토 8)."""
    from nestadmin.webdata import DataLock

    data = tmp_path / "data"
    data.mkdir()
    AdminDB(data / "licenses.db").close()
    lock = DataLock(data)
    lock.acquire()
    try:
        assert web.main(["--data", str(data), "--port", "0"]) == 3
    finally:
        lock.release()

"""기간제 + PC 귀속 라이선스 (nestlicense)."""

import json
import sys
import threading
import urllib.error
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nestlicense import ed25519  # noqa: E402
from nestlicense.license import FileStore, LicenseManager, issue  # noqa: E402
from nestlicense.pcinfo import hash_value, matches, parse_code, pc_code  # noqa: E402

SECRET = bytes(range(32))
PUBLIC = ed25519.public_key(SECRET)
PC_A = {"guid": "a" * 12, "uuid": "b" * 12, "serial": "c" * 12, "cpu": "d" * 12}
PC_B = {"guid": "1" * 12, "uuid": "2" * 12, "serial": "3" * 12, "cpu": "d" * 12}  # CPU 모델만 같음
NOW = datetime(2026, 11, 17, 10, 0, 0)


# ---------------- 서명 ----------------
def test_ed25519_rfc8032_vector():
    secret = bytes.fromhex("9d61b19deffd5a60ba844af492ec2cc44449c5697b326919703bac031cae7f60")
    public = bytes.fromhex("d75a980182b10ab7d54bfed3c964073a0ee172f3daa62325af021a68f707511a")
    sig = bytes.fromhex(
        "e5564300c360ac729086e2cc806e828a84877f1eb8e5d974d873e06522490155"
        "5fb8821590a33bacc61e39701cf9b46bd25bf5f0595bbe24655141438e7a100b")
    assert ed25519.public_key(secret) == public
    assert ed25519.sign(secret, b"") == sig
    assert ed25519.verify(public, b"", sig)
    assert not ed25519.verify(public, b"x", sig)


# ---------------- PC 정보 ----------------
def test_generic_values_are_treated_as_unreadable():
    assert hash_value("serial", "Default string") == ""
    assert hash_value("serial", " To be filled by O.E.M. ") == ""
    assert hash_value("uuid", "FFFFFFFF-FFFF-FFFF-FFFF-FFFFFFFFFFFF") == ""
    assert hash_value("uuid", "") == ""
    h = hash_value("guid", " AbC-123 ")
    assert len(h) == 12 and h == hash_value("guid", "abc-123")
    assert h != hash_value("uuid", "abc-123")  # 항목마다 다른 값


def test_pc_code_round_trip():
    info = {"guid": "a" * 12, "uuid": "", "serial": "c" * 12, "cpu": "d" * 12}
    code = pc_code(info)
    assert len(code) == 36 and " " not in code and "-" not in code  # 통짜 한 줄
    assert parse_code(code) == info
    assert parse_code("  " + code + "\n") == info
    assert parse_code("엉뚱한 값") is None
    typo = code[:10] + ("A" if code[10] != "A" else "B") + code[11:]
    assert parse_code(typo) is None                                   # 한 글자 틀리면 거부 (검사값)


def test_pc_match_rules():
    assert matches(PC_A, PC_A)
    assert not matches(PC_B, PC_A)                                   # 다른 PC (CPU 모델만 같음)
    assert matches({**PC_A, "guid": "9" * 12}, PC_A)                 # Windows 재설치
    assert matches({**PC_A, "uuid": "", "serial": "", "cpu": ""}, PC_A)  # 일부를 못 읽음
    assert not matches({**PC_A, "uuid": "9" * 12, "serial": "8" * 12}, PC_A)  # 메인보드 교체
    assert not matches({"guid": "", "uuid": "", "serial": "", "cpu": "d" * 12}, PC_A)  # CPU만으로는 부족


# ---------------- 라이선스 ----------------
class Clock:
    def __init__(self, now=NOW):
        self.now = now

    def __call__(self):
        return self.now


def _write(tmp_path, doc):
    path = tmp_path / "license.json"
    path.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return path


def _manager(tmp_path, doc=None, pc=PC_A, clock=None, stores=None):
    path = _write(tmp_path, doc) if doc is not None else tmp_path / "license.json"
    if stores is None:
        stores = [FileStore(tmp_path / "binding.dat"), FileStore(tmp_path / "second" / "binding.dat")]
    return LicenseManager(path, stores, pc_reader=lambda: dict(pc), now=clock or Clock(), public_key=PUBLIC)


def _doc(expires="2027-11-17", issued="2026-11-17", pc=None):
    return issue(SECRET, issued=issued, expires=expires, pc=pc)


def test_valid_license_reports_remaining_days(tmp_path):
    st = _manager(tmp_path, _doc()).status()
    assert st["ok"] and st["reason"] == "ok" and st["enabled"]
    assert st["expires"] == "2027-11-17" and st["days_left"] == 365 and st["total_days"] == 365


def test_last_day_is_still_usable_and_next_day_is_not(tmp_path):
    assert _manager(tmp_path, _doc(expires="2026-11-17")).status()["ok"]
    (tmp_path / "x").mkdir()
    st = _manager(tmp_path / "x", _doc(expires="2026-11-16", issued="2026-10-01")).status()
    assert not st["ok"] and st["reason"] == "expired" and st["days_left"] < 0
    assert "2026-11-16" in st["message"]


def test_missing_and_broken_license(tmp_path):
    assert _manager(tmp_path).status()["reason"] == "missing"
    (tmp_path / "license.json").write_text("{깨진 파일", encoding="utf-8")
    assert _manager(tmp_path).status()["reason"] == "invalid"


def test_edited_expiry_is_rejected(tmp_path):
    doc = _doc(expires="2026-12-01")
    doc["payload"]["expires"] = "2099-12-31"
    st = _manager(tmp_path, doc).status()
    assert not st["ok"] and st["reason"] == "invalid"


def test_first_run_binds_to_this_pc_and_other_pc_is_blocked(tmp_path):
    doc = _doc()
    assert _manager(tmp_path, doc, pc=PC_A).status()["ok"]          # 첫 실행 → 이 PC에 등록
    assert (tmp_path / "binding.dat").is_file()
    assert _manager(tmp_path, doc, pc=PC_A).status()["ok"]          # 같은 PC 재실행
    st = _manager(tmp_path, doc, pc=PC_B).status()                  # 폴더째 다른 PC로 복사
    assert not st["ok"] and st["reason"] == "pc_mismatch"


def test_binding_survives_deleting_one_copy(tmp_path):
    doc = _doc()
    assert _manager(tmp_path, doc, pc=PC_A).status()["ok"]
    (tmp_path / "binding.dat").unlink()                             # 한쪽 기록만 지움
    assert _manager(tmp_path, doc, pc=PC_B).status()["reason"] == "pc_mismatch"


def test_hand_edited_binding_is_ignored(tmp_path):
    doc = _doc()
    stores = [FileStore(tmp_path / "binding.dat")]
    assert _manager(tmp_path, doc, pc=PC_A, stores=stores).status()["ok"]
    p = tmp_path / "binding.dat"
    rec = json.loads(p.read_text(encoding="utf-8"))
    rec["pc"] = PC_B                                                 # 손으로 PC 정보를 바꿔 넣음
    p.write_text(json.dumps(rec), encoding="utf-8")
    # 변조된 기록은 버려지고 현재 PC로 새로 등록된다 — 변조 값이 그대로 쓰이지 않는지 확인
    assert _manager(tmp_path, doc, pc=PC_A, stores=stores).status()["ok"]
    assert json.loads(p.read_text(encoding="utf-8"))["pc"] == PC_A


def test_clock_rollback_is_blocked(tmp_path):
    doc = _doc(expires="2026-12-17")
    clock = Clock(NOW + timedelta(days=20))
    assert _manager(tmp_path, doc, clock=clock).status()["ok"]
    back = Clock(NOW + timedelta(days=5))                           # 날짜를 15일 되돌림
    st = _manager(tmp_path, doc, clock=back).status()
    assert not st["ok"] and st["reason"] == "clock"
    assert _manager(tmp_path, doc, clock=Clock(NOW + timedelta(days=20, hours=-3))).status()["ok"]  # 몇 시간 차이는 허용


def test_date_before_issue_is_blocked(tmp_path):
    st = _manager(tmp_path, _doc(), clock=Clock(datetime(2026, 11, 1))).status()
    assert st["reason"] == "not_started"


def test_license_issued_for_a_specific_pc(tmp_path):
    doc = _doc(pc=pc_code(PC_A))
    assert _manager(tmp_path, doc, pc=PC_A).status()["ok"]
    (tmp_path / "b").mkdir()
    st = _manager(tmp_path / "b", doc, pc=PC_B).status()            # 기록이 없는 새 PC여도 차단
    assert st["reason"] == "pc_mismatch"


def test_unreadable_pc_info_is_blocked(tmp_path):
    empty = {"guid": "", "uuid": "", "serial": "", "cpu": ""}
    assert _manager(tmp_path, _doc(), pc=empty).status()["reason"] == "pc_unreadable"


def test_status_follows_the_date_while_running(tmp_path):
    clock = Clock()
    m = _manager(tmp_path, _doc(expires="2026-11-18"), clock=clock)
    assert m.status()["days_left"] == 1
    clock.now = NOW + timedelta(days=2)                             # 켜 둔 채로 만료일이 지남
    assert m.status()["reason"] == "expired"


# ---------------- 서버 ----------------
class FakeLicense:
    def __init__(self, ok):
        self.ok = ok

    def status(self):
        if self.ok:
            return {"enabled": True, "ok": True, "reason": "ok", "message": "", "issued": "2026-11-17",
                    "expires": "2027-11-17", "days_left": 365, "total_days": 365}
        return {"enabled": True, "ok": False, "reason": "expired", "message": "사용 기간이 끝났습니다",
                "issued": "2026-01-01", "expires": "2026-11-16", "days_left": -1, "total_days": 319}


def _serve(license):
    from demo.server import make_server

    server = make_server(port=0, license=license)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


def _post(url):
    req = urllib.request.Request(url, data=b"{}", headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def _get(url):
    with urllib.request.urlopen(url, timeout=10) as r:
        return json.loads(r.read())


@pytest.mark.parametrize("path", ["/api/start", "/api/export/dxf", "/api/fusion/apply"])
def test_server_blocks_work_when_license_is_not_ok(path):
    server, base = _serve(FakeLicense(ok=False))
    try:
        code, body = _post(base + path)
        assert code == 403 and "사용 기간이 끝났습니다" in body["errors"][0]
        assert _get(base + "/api/license")["reason"] == "expired"
    finally:
        server.shutdown()
        server.app.shutdown()


def test_server_without_license_manager_is_unrestricted():
    server, base = _serve(None)
    try:
        assert _get(base + "/api/license") == {"enabled": False}
        assert _post(base + "/api/start")[0] == 400  # 라이선스가 아니라 입력 검증에서 걸린다
    finally:
        server.shutdown()
        server.app.shutdown()


def test_server_with_valid_license_passes_through():
    server, base = _serve(FakeLicense(ok=True))
    try:
        assert _get(base + "/api/license")["days_left"] == 365
        assert _post(base + "/api/start")[0] == 400
    finally:
        server.shutdown()
        server.app.shutdown()


# ---------------- PC 정보 추출 BAT ----------------
@pytest.mark.skipif(sys.platform != "win32", reason="Windows 전용")
def test_bat_writes_the_same_pc_code_as_the_program(tmp_path):
    import shutil
    import subprocess

    import os

    from nestlicense.pcinfo import read_pc_info
    from tools.license_tool import pc_request_from_file

    src = Path(__file__).resolve().parent.parent / "tools" / "PC_Info_Request.bat"
    bat = tmp_path / src.name
    shutil.copy2(src, bat)
    subprocess.run(["cmd", "/c", str(bat), "nopause"], cwd=tmp_path, timeout=120, check=True,
                   capture_output=True)
    txt = tmp_path / "PC_Info.txt"
    code, name = pc_request_from_file(txt)
    assert code == pc_code(read_pc_info())
    assert name == os.environ["COMPUTERNAME"]
    lines = [x for x in txt.read_text(encoding="utf-8-sig").splitlines() if x.strip()]
    assert len(lines) == 2 and lines[1] == f"{code} : {name}"  # 안내문 한 줄 + '코드 : 컴퓨터 이름'

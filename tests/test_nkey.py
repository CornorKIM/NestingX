""".nkey 활성화 파일과 NestKit 등록."""

import base64
import json
import sys
import threading
import urllib.request
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nestlicense import ed25519, nkey  # noqa: E402
from nestlicense.license import FileStore, LicenseManager, issue  # noqa: E402
from nestlicense.pcinfo import pc_code  # noqa: E402

SECRET = bytes(range(32))
PUBLIC = ed25519.public_key(SECRET)
PC_A = {"guid": "a" * 12, "uuid": "b" * 12, "serial": "c" * 12, "cpu": "d" * 12}
PC_B = {"guid": "1" * 12, "uuid": "2" * 12, "serial": "3" * 12, "cpu": "d" * 12}  # CPU 모델만 같음
NOW = datetime(2026, 11, 17, 10, 0, 0)


def _doc(pc=PC_A, issued="2026-11-17", expires="2027-11-17", company="한빛산업"):
    return issue(SECRET, issued=issued, expires=expires, pc=pc_code(pc), holder="GH_LAPTOP", company=company)


def _manager(folder: Path, pc=PC_A, now=NOW):
    folder.mkdir(parents=True, exist_ok=True)
    return LicenseManager(folder / "license.json", [FileStore(folder / "binding.dat")],
                          pc_reader=lambda: dict(pc), now=lambda: now, public_key=PUBLIC)


# ---------------- 파일 형식 ----------------
def test_pack_unpack_round_trip():
    doc = _doc()
    blob = nkey.pack(doc, PC_A)
    assert blob.startswith(nkey.MAGIC)
    assert b"2027-11-17" not in blob and "한빛산업".encode() not in blob   # 내용이 보이지 않음
    assert nkey.unpack(blob, PC_A) == doc


def test_other_pc_cannot_open_it():
    blob = nkey.pack(_doc(), PC_A)
    assert nkey.unpack(blob, PC_B) is None                                  # CPU 모델이 같아도 못 엶
    assert nkey.unpack(blob, {**PC_A, "guid": "9" * 12}) is not None        # Windows 재설치 PC는 열림
    assert nkey.unpack(b"garbage", PC_A) is None
    assert nkey.unpack(blob[:-5], PC_A) is None                             # 잘린 파일


def test_broken_file_is_rejected():
    blob = bytearray(nkey.pack(_doc(), PC_A))
    blob[-3] ^= 0x55
    assert nkey.unpack(bytes(blob), PC_A) is None                           # 한 바이트만 바뀌어도 거부


# ---------------- NestKit 쪽 ----------------
def test_register_activates_and_shows_company(tmp_path):
    m = _manager(tmp_path)
    assert m.status()["reason"] == "missing"
    st = m.register(nkey.pack(_doc(), PC_A))
    assert st["ok"] and st["company"] == "한빛산업" and st["days_left"] == 365
    assert (tmp_path / "license.nkey").is_file()
    assert _manager(tmp_path).status()["ok"]                               # 다시 켜도 유지


def test_register_replaces_old_license_json(tmp_path):
    old = issue(SECRET, issued="2026-11-01", expires="2026-11-20", pc=pc_code(PC_A))
    (tmp_path / "license.json").write_text(json.dumps(old), encoding="utf-8")
    m = _manager(tmp_path)
    assert m.status()["days_left"] == 3
    assert m.register(nkey.pack(_doc(), PC_A))["days_left"] == 365
    assert not (tmp_path / "license.json").exists()


def test_register_for_other_pc_keeps_current_license(tmp_path):
    m = _manager(tmp_path)
    m.register(nkey.pack(_doc(), PC_A))
    st = m.register(nkey.pack(_doc(pc=PC_B, expires="2030-01-01"), PC_B))   # 다른 PC용 파일
    assert not st["ok"] and st["reason"] == "pc_mismatch"
    assert m.status()["ok"] and m.status()["expires"] == "2027-11-17"       # 기존 라이선스는 그대로


def test_register_rejects_unsigned_file(tmp_path):
    forged = issue(bytes(32), issued="2026-11-17", expires="2099-12-31", pc=pc_code(PC_A))  # 다른 키로 서명
    st = _manager(tmp_path).register(nkey.pack(forged, PC_A))
    assert st["reason"] == "invalid" and not (tmp_path / "license.nkey").exists()


def test_copied_nkey_on_other_pc_is_blocked(tmp_path):
    _manager(tmp_path).register(nkey.pack(_doc(), PC_A))
    assert _manager(tmp_path, pc=PC_B).status()["reason"] == "pc_mismatch"


def test_double_click_inbox_is_applied_once(tmp_path):
    m = _manager(tmp_path)
    (tmp_path / "pending.nkey").write_bytes(nkey.pack(_doc(), PC_A))
    st = m.status()
    assert st["ok"] and "등록" in st["notice"]
    assert not (tmp_path / "pending.nkey").exists()
    assert not m.status().get("notice")                                     # 알림은 한 번만


def test_bad_inbox_file_does_not_break_current_license(tmp_path):
    m = _manager(tmp_path)
    m.register(nkey.pack(_doc(), PC_A))
    (tmp_path / "pending.nkey").write_bytes(nkey.pack(_doc(pc=PC_B), PC_B))
    st = m.status()
    assert st["ok"] and "이 PC용" in st["notice"]
    assert not (tmp_path / "pending.nkey").exists()


def test_future_start_date_is_not_started(tmp_path):
    m = _manager(tmp_path)
    st = m.register(nkey.pack(_doc(issued="2026-12-01", expires="2027-12-01"), PC_A))
    assert not st["ok"] and st["reason"] == "not_started" and "2026-12-01" in st["message"]
    later = _manager(tmp_path, now=datetime(2026, 12, 1, 9, 0))
    assert later.status()["ok"]


# ---------------- 서버 ----------------
def test_server_register_endpoint(tmp_path):
    from demo.server import make_server

    m = _manager(tmp_path)
    server = make_server(port=0, license=m)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        body = json.dumps({"data": base64.b64encode(nkey.pack(_doc(), PC_A)).decode()}).encode()
        req = urllib.request.Request(base + "/api/license/register", data=body,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as r:
            st = json.loads(r.read())
        assert st["ok"] and st["company"] == "한빛산업"
    finally:
        server.shutdown()
        server.app.shutdown()

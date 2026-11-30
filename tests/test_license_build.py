"""라이선스 발급 도구와 빌드 연결."""

import json
import sys
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402

from nestlicense import ed25519  # noqa: E402
from nestlicense.license import FileStore, LicenseManager  # noqa: E402
from nestlicense.pcinfo import pc_code  # noqa: E402
from tools.build_addin import build, install  # noqa: E402
from tools.license_tool import make_license, pc_request_from_file, write_access_file  # noqa: E402

SECRET = bytes(range(32))
PC = {"guid": "a" * 12, "uuid": "b" * 12, "serial": "c" * 12, "cpu": "d" * 12}
TODAY = date(2026, 11, 17)


def _status(folder: Path) -> dict:
    m = LicenseManager(folder / "license.json", [FileStore(folder / "binding.dat")],
                       pc_reader=lambda: dict(PC), now=lambda: datetime(2026, 11, 17, 9, 0),
                       public_key=ed25519.public_key(SECRET))
    return m.status()


def test_make_license_period():
    doc = make_license(days=30, secret=SECRET, today=TODAY)
    assert (doc["payload"]["issued"], doc["payload"]["expires"]) == ("2026-11-17", "2026-12-17")
    assert make_license(until="2027-01-31", secret=SECRET, today=TODAY)["payload"]["expires"] == "2027-01-31"
    assert make_license(secret=SECRET, today=TODAY)["payload"]["expires"] == "2027-11-17"  # 기본 365일


def _pc_info_txt(tmp_path, code, name="PC-01"):
    txt = tmp_path / "PC_Info.txt"
    txt.write_text(f"아래 라이선스 요청 코드를 판매처에 보내 주세요.\n\n{code} : {name}\n", encoding="utf-8-sig")
    return txt


def test_request_code_is_read_from_pc_info_txt(tmp_path):
    code = pc_code(PC)
    assert pc_request_from_file(_pc_info_txt(tmp_path, code)) == (code, "PC-01")
    assert make_license(days=10, pc=code, secret=SECRET, today=TODAY)["payload"]["pc"] == code
    with pytest.raises(RuntimeError):
        pc_request_from_file(_pc_info_txt(tmp_path, "코드가 아님"))
    unreadable = pc_code({"guid": "", "uuid": "", "serial": "", "cpu": "d" * 12})
    with pytest.raises(RuntimeError):                                  # PC 정보를 못 읽은 코드로는 발급하지 않는다
        pc_request_from_file(_pc_info_txt(tmp_path, unreadable))


@pytest.mark.skipif(sys.platform != "win32", reason="Windows 전용")
def test_double_clicking_nkey_registers_it(tmp_path):
    """설치 폴더의 register_license.cmd 가 .nkey 를 받아 두면 NestKit이 확인 후 등록한다."""
    import subprocess

    out = build(tmp_path / "NestKit", with_lib=False)
    assert (out / "register_license.cmd").is_file()
    doc = make_license(days=30, pc=pc_code(PC), holder="PC-01", company="한빛산업", secret=SECRET, today=TODAY)
    access = write_access_file(doc, PC, tmp_path / "받은 파일" / "PC_Access_한빛산업.nkey")
    assert _status(out)["reason"] == "missing"                          # 등록 전: 사용 불가
    r = subprocess.run(["cmd", "/c", str(out / "register_license.cmd"), str(access), "nopause"],
                       timeout=60, capture_output=True)
    assert r.returncode == 0 and (out / "pending.nkey").is_file()
    st = _status(out)
    assert st["ok"] and st["days_left"] == 30 and st["company"] == "한빛산업"   # 등록 후: 사용 가능
    assert (out / "license.nkey").is_file() and not (out / "pending.nkey").exists()


def test_access_file_on_another_pc_is_blocked(tmp_path):
    other = {"guid": "1" * 12, "uuid": "2" * 12, "serial": "3" * 12, "cpu": "4" * 12}
    doc = make_license(days=30, pc=pc_code(other), secret=SECRET, today=TODAY)
    (tmp_path / "license.json").write_text(json.dumps(doc), encoding="utf-8")
    assert _status(tmp_path)["reason"] == "pc_mismatch"


def test_build_ships_license_but_not_the_signing_key(tmp_path):
    doc = make_license(days=30, secret=SECRET, today=TODAY)
    out = build(tmp_path / "NestKit", with_lib=False, license_doc=doc)
    assert json.loads((out / "license.json").read_text(encoding="utf-8")) == doc
    assert (out / "app" / "nestlicense" / "license.py").is_file()
    assert (out / "app" / "nestlicense" / "keys.py").is_file()
    names = {p.name for p in out.rglob("*")}
    assert "nestkit_license.key" not in names and "license_tool.py" not in names
    st = _status(out)
    assert st["ok"] and st["days_left"] == 30


def test_build_without_license_has_no_license_file(tmp_path):
    out = build(tmp_path / "NestKit", with_lib=False)
    assert not (out / "license.json").exists()
    assert _status(out)["reason"] == "missing"  # 라이선스 없이는 실행이 막힌다


def test_update_install_keeps_period_and_pc_registration(tmp_path):
    addins = tmp_path / "AddIns"
    first = build(tmp_path / "d1" / "NestKit", with_lib=False,
                  license_doc=make_license(days=30, secret=SECRET, today=TODAY))
    dest = install(first, addins)
    assert _status(dest)["ok"] and (dest / "binding.dat").is_file()  # 첫 실행 → PC 등록
    before = (dest / "license.json").read_bytes(), (dest / "binding.dat").read_bytes()

    update = build(tmp_path / "d2" / "NestKit", with_lib=False)        # 코드만 갱신
    install(update, addins, keep_license=True)
    assert ((dest / "license.json").read_bytes(), (dest / "binding.dat").read_bytes()) == before

    renew = build(tmp_path / "d3" / "NestKit", with_lib=False,
                  license_doc=make_license(days=90, secret=SECRET, today=TODAY))
    install(renew, addins)                                             # 새 기간으로 교체
    assert _status(dest)["days_left"] == 90

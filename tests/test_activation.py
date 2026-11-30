"""활성화 확인 코드 — 고객이 등록하면 NestKit이 보여 주고, 판매자가 관리 프로그램에 넣어 확인."""

import sys
from datetime import date, datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nestadmin import service, share  # noqa: E402
from nestadmin.store import AdminDB  # noqa: E402
from nestlicense import activation, ed25519, nkey  # noqa: E402
from nestlicense.license import FileStore, LicenseManager  # noqa: E402
from nestlicense.pcinfo import pc_code  # noqa: E402

SECRET = bytes(range(32))
PUBLIC = ed25519.public_key(SECRET)
PC_A = {"guid": "a" * 12, "uuid": "b" * 12, "serial": "c" * 12, "cpu": "d" * 12}
PC_B = {"guid": "1" * 12, "uuid": "2" * 12, "serial": "3" * 12, "cpu": "4" * 12}


# ---------------- 코드 규칙 ----------------
def test_code_format_and_match():
    code = activation.confirm_code("lic-1", pc_code(PC_A), date(2026, 11, 18))
    assert len(code) == 16 and code.startswith("261118-") and code.count("-") == 2
    assert code == activation.confirm_code("lic-1", pc_code(PC_A), date(2026, 11, 18))   # 같은 입력 → 같은 코드
    assert code != activation.confirm_code("lic-2", pc_code(PC_A), date(2026, 11, 18))
    assert code != activation.confirm_code("lic-1", pc_code(PC_B), date(2026, 11, 18))
    assert activation.code_date(code) == date(2026, 11, 18)
    assert activation.normalize(" 261118 k7qf m2xa ") == "261118-K7QF-M2XA"           # 띄어쓰기·소문자 허용
    assert activation.code_date("엉뚱한 값") is None


# ---------------- NestKit 쪽 ----------------
def _manager(folder: Path, now=datetime(2026, 11, 18, 9, 0)):
    folder.mkdir(parents=True, exist_ok=True)
    return LicenseManager(folder / "license.json", [FileStore(folder / "binding.dat")],
                          pc_reader=lambda: dict(PC_A), now=lambda: now, public_key=PUBLIC)


def test_nestkit_shows_code_after_activation(tmp_path):
    from nestlicense.license import issue

    doc = issue(SECRET, issued="2026-11-18", expires="2027-11-18", pc=pc_code(PC_A), company="한빛산업")
    m = _manager(tmp_path)
    assert "confirm_code" not in m.status() or m.status()["confirm_code"] is None   # 등록 전에는 없음
    st = m.register(nkey.pack(doc, PC_A))
    expected = activation.confirm_code(doc["payload"]["id"], pc_code(PC_A), date(2026, 11, 18))
    assert st["ok"] and st["confirm_code"] == expected
    later = _manager(tmp_path, now=datetime(2026, 12, 5, 9, 0))                      # 다음 날 켜도 같은 코드
    assert later.status()["confirm_code"] == expected


# ---------------- 관리 프로그램 쪽 ----------------
@pytest.fixture()
def db(tmp_path):
    d = AdminDB(tmp_path / "data" / "licenses.db")
    yield d
    d.close()


def _issue(db, tmp_path, pc=PC_A, company="한빛산업", computer="HB-01"):
    cid = db.add_company(name=company)
    t = tmp_path / f"{computer}.txt"
    t.write_text(f"{pc_code(pc)} : {computer}\n", encoding="utf-8-sig")
    pc_id, _ = service.import_pc_info(db, cid, t)
    service.issue_access(db, SECRET, pc_id, "2026-11-18", "2027-11-18", tmp_path / "out")
    return cid, pc_id, db.list_licenses(cid)[0]


def test_admin_confirms_code(db, tmp_path):
    cid, pc_id, lic = _issue(db, tmp_path)
    assert db.list_pcs(cid)[0]["activated"] is None
    code = activation.confirm_code(lic["license_id"], pc_code(PC_A), date(2026, 11, 20))
    row = service.confirm_activation(db, code.lower().replace("-", " "))
    assert row["company"] == "한빛산업" and row["computer"] == "HB-01"
    assert db.list_pcs(cid)[0]["activated"] == "2026-11-20"
    assert db.list_licenses(cid)[0]["activated"] == "2026-11-20"
    assert service.confirm_activation(db, code)["company"] == "한빛산업"              # 다시 넣어도 괜찮음


def test_admin_rejects_wrong_code(db, tmp_path):
    _issue(db, tmp_path)
    with pytest.raises(ValueError, match="맞는 발급"):
        service.confirm_activation(db, "261120-AAAA-BBBB")
    with pytest.raises(ValueError, match="형식"):
        service.confirm_activation(db, "아무거나")


def test_code_of_other_company_goes_to_that_company(db, tmp_path):
    a, _, lic_a = _issue(db, tmp_path)
    b, _, lic_b = _issue(db, tmp_path, pc=PC_B, company="대성정밀", computer="DS-01")
    code_b = activation.confirm_code(lic_b["license_id"], pc_code(PC_B), date(2026, 11, 21))
    assert service.confirm_activation(db, code_b)["company"] == "대성정밀"
    assert db.list_pcs(a)[0]["activated"] is None and db.list_pcs(b)[0]["activated"] == "2026-11-21"


def test_shared_sheet_has_activation_column(db, tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    _, _, lic = _issue(db, tmp_path)
    service.confirm_activation(db, activation.confirm_code(lic["license_id"], pc_code(PC_A), date(2026, 11, 20)))
    wb = openpyxl.load_workbook(share.export_sheet(db, tmp_path / "share"))
    ws = wb["PC별 현황"]
    head = [c.value for c in ws[1]]
    col = head.index("활성화 확인")
    assert str(ws.cell(row=2, column=col + 1).value)[:10] == "2026-11-20"
    hist_head = [c.value for c in wb["발급 기록"][1]]
    assert "활성화 확인" in hist_head


def test_old_database_gets_new_column(tmp_path):
    import sqlite3

    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    con.executescript("""
        CREATE TABLE licenses (id INTEGER PRIMARY KEY, license_id TEXT NOT NULL, company_id INTEGER NOT NULL,
            pc_id INTEGER NOT NULL, starts TEXT NOT NULL, expires TEXT NOT NULL, file TEXT NOT NULL, created TEXT NOT NULL);
    """)
    con.close()
    d = AdminDB(path)                                                                   # 예전 DB도 열림
    cols = [r[1] for r in d.con.execute("PRAGMA table_info(licenses)")]
    assert "activated" in cols
    d.close()

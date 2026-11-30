"""NestKit 라이선스 관리 프로그램 — 저장소와 발급 (화면 제외)."""

import sys
from datetime import date, datetime
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nestadmin import service  # noqa: E402
from nestadmin.store import AdminDB  # noqa: E402
from nestlicense import ed25519  # noqa: E402
from nestlicense.license import FileStore, LicenseManager  # noqa: E402
from nestlicense.pcinfo import pc_code  # noqa: E402

SECRET = bytes(range(32))
PUBLIC = ed25519.public_key(SECRET)
PC_A = {"guid": "a" * 12, "uuid": "b" * 12, "serial": "c" * 12, "cpu": "d" * 12}
PC_B = {"guid": "1" * 12, "uuid": "2" * 12, "serial": "3" * 12, "cpu": "4" * 12}
TODAY = date(2026, 11, 17)


@pytest.fixture()
def db(tmp_path):
    d = AdminDB(tmp_path / "licenses.db")
    yield d
    d.close()


def _txt(tmp_path, pc, name, fname="PC_Info.txt"):
    p = tmp_path / fname
    p.write_text(f"아래 라이선스 요청 코드를 판매처에 보내 주세요.\n\n{pc_code(pc)} : {name}\n", encoding="utf-8-sig")
    return p


def _company(db, name="한빛산업", **kw):
    return db.add_company(name=name, phone="02-123-4567", contact="김대리", email="a@hanbit.test",
                          autodesk_account="cad@hanbit.test", fusion_start="2026-01-01",
                          fusion_end="2026-12-31", **kw)


# ---------------- 업체 ----------------
def test_company_crud(db):
    cid = _company(db)
    c = db.get_company(cid)
    assert c["name"] == "한빛산업" and c["phone"] == "02-123-4567" and c["fusion_end"] == "2026-12-31"
    db.update_company(cid, phone="031-000-0000", memo="2대 구매")
    assert db.get_company(cid)["phone"] == "031-000-0000"
    with pytest.raises(ValueError, match="이미 등록된 업체명"):
        _company(db)
    with pytest.raises(ValueError, match="업체명"):
        db.add_company(name="  ")
    with pytest.raises(ValueError, match="날짜"):
        db.add_company(name="다른업체", fusion_end="2026/12/31")
    assert [c["name"] for c in db.list_companies(search="한빛")] == ["한빛산업"]
    assert db.list_companies(search="없는") == []


def test_reopen_keeps_data(tmp_path):
    d = AdminDB(tmp_path / "x.db")
    _company(d)
    d.close()
    d2 = AdminDB(tmp_path / "x.db")
    assert [c["name"] for c in d2.list_companies()] == ["한빛산업"]
    d2.close()


# ---------------- PC_Info.txt 가져오기 ----------------
def test_import_pc_info(db, tmp_path):
    cid = _company(db)
    pc_id, state = service.import_pc_info(db, cid, _txt(tmp_path, PC_A, "GH_LAPTOP"))
    assert state == "new"
    pcs = db.list_pcs(cid)
    assert len(pcs) == 1 and pcs[0]["computer"] == "GH_LAPTOP" and pcs[0]["code"] == pc_code(PC_A)
    # 같은 PC를 다시 가져오면 갱신
    assert service.import_pc_info(db, cid, _txt(tmp_path, PC_A, "GH_LAPTOP2"))[1] == "updated"
    assert db.list_pcs(cid)[0]["computer"] == "GH_LAPTOP2"
    assert db.list_companies()[0]["pc_count"] == 1


def test_same_pc_cannot_belong_to_two_companies(db, tmp_path):
    a = _company(db)
    b = _company(db, name="대성정밀")
    service.import_pc_info(db, a, _txt(tmp_path, PC_A, "PC-1"))
    with pytest.raises(ValueError, match="한빛산업"):
        service.import_pc_info(db, b, _txt(tmp_path, PC_A, "PC-1"))


def test_bad_pc_info_file(db, tmp_path):
    cid = _company(db)
    bad = tmp_path / "bad.txt"
    bad.write_text("아무 내용\n", encoding="utf-8")
    with pytest.raises(ValueError, match="요청 코드"):
        service.import_pc_info(db, cid, bad)


# ---------------- 발급 ----------------
def _buyer_status(folder: Path, pc, now=datetime(2026, 11, 17, 9, 0)):
    folder.mkdir(parents=True, exist_ok=True)
    m = LicenseManager(folder / "license.json", [FileStore(folder / "binding.dat")],
                       pc_reader=lambda: dict(pc), now=lambda: now, public_key=PUBLIC)
    return m


def test_issue_access_file_and_record(db, tmp_path):
    cid = _company(db)
    pc_id, _ = service.import_pc_info(db, cid, _txt(tmp_path, PC_A, "GH_LAPTOP"))
    out = service.issue_access(db, SECRET, pc_id, start="2026-11-17", expires="2027-11-17",
                               out_root=tmp_path / "발급")
    assert out.name == "PC_Access_한빛산업_GH_LAPTOP_20271117.nkey"
    assert out.parent == tmp_path / "발급" / "한빛산업"
    # 구매자 PC에서 등록 → 업체명·기간이 그대로
    st = _buyer_status(tmp_path / "buyer", PC_A).register(out.read_bytes())
    assert st["ok"] and st["company"] == "한빛산업" and st["expires"] == "2027-11-17"
    # 다른 PC에서는 안 됨
    assert not _buyer_status(tmp_path / "other", PC_B).register(out.read_bytes())["ok"]
    # 기록
    pcs = db.list_pcs(cid)
    assert pcs[0]["expires"] == "2027-11-17" and pcs[0]["starts"] == "2026-11-17"
    hist = db.list_licenses(cid)
    assert len(hist) == 1 and hist[0]["computer"] == "GH_LAPTOP" and hist[0]["file"] == str(out)
    assert db.list_companies()[0]["nestkit_expires"] == "2027-11-17"


def test_renewal_record_shows_latest_period(db, tmp_path):
    cid = _company(db)
    pc_id, _ = service.import_pc_info(db, cid, _txt(tmp_path, PC_A, "PC-1"))
    service.issue_access(db, SECRET, pc_id, "2026-11-17", "2026-12-17", tmp_path / "o")
    service.issue_access(db, SECRET, pc_id, "2026-12-01", "2027-12-17", tmp_path / "o")
    assert db.list_pcs(cid)[0]["expires"] == "2027-12-17"
    assert len(db.list_licenses(cid)) == 2


def test_issue_rejects_bad_period(db, tmp_path):
    cid = _company(db)
    pc_id, _ = service.import_pc_info(db, cid, _txt(tmp_path, PC_A, "PC-1"))
    with pytest.raises(ValueError, match="만료일"):
        service.issue_access(db, SECRET, pc_id, "2026-11-17", "2026-11-01", tmp_path / "o")
    with pytest.raises(ValueError, match="날짜"):
        service.issue_access(db, SECRET, pc_id, "2026-11-17", "내년", tmp_path / "o")
    assert db.list_licenses(cid) == []


def test_unsafe_names_become_safe_file_names(db, tmp_path):
    cid = _company(db, name='A/B:C*산업')
    pc_id, _ = service.import_pc_info(db, cid, _txt(tmp_path, PC_A, "PC?1"))
    out = service.issue_access(db, SECRET, pc_id, "2026-11-17", "2027-11-17", tmp_path / "o")
    assert out.is_file() and out.name == "PC_Access_A_B_C_산업_PC_1_20271117.nkey"


def test_delete_company_removes_its_pcs(db, tmp_path):
    cid = _company(db)
    service.import_pc_info(db, cid, _txt(tmp_path, PC_A, "PC-1"))
    db.delete_company(cid)
    assert db.list_companies() == []
    other = _company(db, name="대성정밀")
    assert service.import_pc_info(db, other, _txt(tmp_path, PC_A, "PC-1"))[1] == "new"  # 이제 다른 업체에 등록 가능


# ---------------- 기간·키 ----------------
def test_suggest_expiry():
    assert service.suggest_expiry("2026-11-17", None, 365) == "2027-11-17"
    assert service.suggest_expiry("2026-11-17", "2026-12-31", 365, continue_from_current=True) == "2027-12-31"
    assert service.suggest_expiry("2026-11-17", "2026-01-31", 30, continue_from_current=True) == "2026-12-17"  # 이미 지난 기간은 무시


def test_days_left():
    assert service.days_left("2026-11-20", TODAY) == 3
    assert service.days_left(None, TODAY) is None


def test_signing_key_must_match_nestkit(tmp_path):
    from nestlicense.keys import PUBLIC_KEY_HEX

    wrong = tmp_path / "wrong.key"
    wrong.write_text(bytes(32).hex(), encoding="ascii")
    with pytest.raises(ValueError, match="맞지 않는"):
        service.load_signing_key(wrong, public_hex=PUBLIC_KEY_HEX)
    ok = tmp_path / "ok.key"
    ok.write_text(SECRET.hex() + "\n", encoding="ascii")
    assert service.load_signing_key(ok, public_hex=PUBLIC.hex()) == SECRET
    with pytest.raises(ValueError):
        service.load_signing_key(tmp_path / "없음.key", public_hex=PUBLIC.hex())

"""공유용 발급 현황 엑셀 (보기 전용 공유)."""

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

openpyxl = pytest.importorskip("openpyxl")

from nestadmin import service, share  # noqa: E402
from nestadmin.store import AdminDB  # noqa: E402
from nestlicense.pcinfo import pc_code  # noqa: E402

SECRET = bytes(range(32))
PC_A = {"guid": "a" * 12, "uuid": "b" * 12, "serial": "c" * 12, "cpu": "d" * 12}
PC_B = {"guid": "1" * 12, "uuid": "2" * 12, "serial": "3" * 12, "cpu": "4" * 12}


@pytest.fixture()
def db(tmp_path):
    d = AdminDB(tmp_path / "data" / "licenses.db")
    yield d
    d.close()


def _setup(db, tmp_path):
    a = db.add_company(name="한빛산업", phone="02-123-4567", email="a@hanbit.test", fusion_end="2027-02-28")
    db.add_company(name="대성정밀")                                      # PC 없는 업체
    t = tmp_path / "PC_Info.txt"
    t.write_text(f"{pc_code(PC_A)} : HB-01\n", encoding="utf-8-sig")
    pa, _ = service.import_pc_info(db, a, t)
    t.write_text(f"{pc_code(PC_B)} : HB-02\n", encoding="utf-8-sig")
    service.import_pc_info(db, a, t)                                    # 아직 발급 안 한 PC
    service.issue_access(db, SECRET, pa, "2026-11-01", "2026-12-01", tmp_path / "out")
    service.issue_access(db, SECRET, pa, "2026-11-17", "2027-11-17", tmp_path / "out")
    return a


def test_export_writes_status_and_history(db, tmp_path):
    _setup(db, tmp_path)
    out = share.export_sheet(db, tmp_path / "공유")
    assert out == tmp_path / "공유" / share.FILE_NAME
    wb = openpyxl.load_workbook(out)
    assert wb.sheetnames == ["PC별 현황", "발급 기록", "정보"]

    ws = wb["PC별 현황"]
    head = [c.value for c in ws[1]]
    assert head[:6] == ["업체명", "컴퓨터 이름", "시작일", "만료일", "남은 기간(일)", "상태"]
    rows = [[c.value for c in r] for r in ws.iter_rows(min_row=2)]
    assert [(r[0], r[1]) for r in rows] == [("대성정밀", None), ("한빛산업", "HB-01"), ("한빛산업", "HB-02")]
    hb01 = rows[1]
    assert str(hb01[2])[:10] == "2026-11-17" and str(hb01[3])[:10] == "2027-11-17"  # 최신 발급 기간
    assert str(hb01[4]).startswith("=") and "TODAY()" in hb01[4]                      # 여는 날 기준 계산
    assert "만료" in hb01[5] and "TODAY()" in hb01[5]
    assert ws.auto_filter.ref and ws.freeze_panes == "A2"

    hist = [[c.value for c in r] for r in wb["발급 기록"].iter_rows(min_row=2)]
    assert len(hist) == 2 and hist[0][1] == "한빛산업" and str(hist[0][4])[:10] == "2027-11-17"  # 최신 먼저


def test_contacts_and_secrets_are_not_shared(db, tmp_path):
    _setup(db, tmp_path)
    out = share.export_sheet(db, tmp_path / "공유")
    wb = openpyxl.load_workbook(out)
    text = " ".join(str(c.value) for ws in wb for row in ws.iter_rows() for c in row if c.value is not None)
    assert "02-123-4567" not in text and "a@hanbit.test" not in text
    assert pc_code(PC_A) not in text                                     # 요청 코드도 넣지 않음
    assert not list((tmp_path / "공유").glob("*.nkey"))


def test_refuses_folder_with_signing_key(db, tmp_path):
    folder = tmp_path / "data"
    (folder / service.KEY_NAME).write_text("00" * 32, encoding="ascii")
    with pytest.raises(share.ShareError, match="서명 키"):
        share.export_sheet(db, folder)
    with pytest.raises(share.ShareError, match="서명 키"):
        share.export_sheet(db, folder / "하위")                          # 키 폴더 안쪽도 금지


def test_file_open_elsewhere_gives_clear_error(db, tmp_path, monkeypatch):
    _setup(db, tmp_path)
    share.export_sheet(db, tmp_path / "공유")

    def locked(*a, **k):
        raise PermissionError("in use")

    monkeypatch.setattr(share.os, "replace", locked)
    with pytest.raises(share.ShareError, match="열려 있"):
        share.export_sheet(db, tmp_path / "공유")
    assert not list((tmp_path / "공유").glob("*.tmp"))                  # 임시 파일은 남기지 않음


def test_settings_are_remembered(tmp_path):
    d = AdminDB(tmp_path / "x.db")
    assert d.get_setting("share_dir", "기본") == "기본"
    d.set_setting("share_dir", "D:/공유")
    d.close()
    d2 = AdminDB(tmp_path / "x.db")
    assert d2.get_setting("share_dir") == "D:/공유"
    d2.close()


def test_default_share_dir_is_outside_data_dir():
    assert share.default_share_dir().name == "NestKit 발급 현황"
    assert share.default_share_dir() != service.default_data_dir()
    if os.environ.get("OneDrive"):
        assert share.default_share_dir().parent == Path(os.environ["OneDrive"])

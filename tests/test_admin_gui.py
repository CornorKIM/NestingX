"""관리 프로그램 화면 — 창을 띄우지 않고 기본 동작만 확인."""

import sys
from datetime import date
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nestlicense.pcinfo import pc_code  # noqa: E402

SECRET = bytes(range(32))
PC_A = {"guid": "a" * 12, "uuid": "b" * 12, "serial": "c" * 12, "cpu": "d" * 12}


@pytest.fixture(scope="module")
def root():
    tk = pytest.importorskip("tkinter")
    try:
        r = tk.Tk()  # Tk는 한 프로세스에서 한 번만 만든다 (다시 만들면 실패하는 환경이 있음)
    except tk.TclError:
        pytest.skip("화면 없음")
    r.withdraw()
    yield r
    r.destroy()


@pytest.fixture()
def app(root, tmp_path):
    from nestadmin.gui import App

    for w in root.winfo_children():
        w.destroy()
    a = App(root, data_dir=tmp_path / "data", secret=SECRET, share_dir=tmp_path / "share")
    yield a
    a.db.close()


def test_register_import_and_issue(app, tmp_path):
    cid = app.db.add_company(name="한빛산업", phone="02-123-4567", fusion_end="2027-03-31")
    app.refresh_companies(select=cid)
    app.on_company_select()
    assert app.companies.item(str(cid))["values"][0] == "한빛산업"

    txt = tmp_path / "PC_Info.txt"
    txt.write_text(f"안내\n\n{pc_code(PC_A)} : GH_LAPTOP\n", encoding="utf-8-sig")
    app.import_pc([str(txt)])
    assert len(app.pcs.get_children()) == 1 and app.selected_pc()["computer"] == "GH_LAPTOP"

    app.start.set("2026-11-17")
    app.cont.set(False)
    app.quick_period(365)
    assert app.expires.get() == "2027-11-17"
    out = app.issue()
    assert out is not None and out.is_file() and out.suffix == ".nkey"
    assert out.parent.parent == tmp_path / "data" / "발급"
    assert len(app.history.get_children()) == 1
    assert app.companies.item(str(cid))["values"][3] == "2027-11-17"  # NestKit 만료


def test_continue_from_current_period(app, tmp_path):
    cid = app.db.add_company(name="대성정밀")
    app.refresh_companies(select=cid)
    app.on_company_select()
    txt = tmp_path / "PC_Info.txt"
    txt.write_text(f"{pc_code(PC_A)} : PC-1\n", encoding="utf-8-sig")
    app.import_pc([str(txt)])
    today = date.today().isoformat()
    app.start.set(today)
    app.expires.set("2099-01-01")
    assert app.issue() is not None
    app.cont.set(True)
    app.quick_period(30)
    assert app.expires.get() == "2099-01-31"                           # 남은 기간에 이어서 30일


def test_shared_sheet_follows_changes(app, tmp_path, monkeypatch):
    openpyxl = pytest.importorskip("openpyxl")
    from nestadmin import share

    sheet = tmp_path / "share" / share.FILE_NAME
    assert sheet.is_file()                                              # 처음 실행 때 만들어 둠
    cid = app.db.add_company(name="한빛산업")
    app.refresh_companies(select=cid)
    app.on_company_select()
    txt = tmp_path / "PC_Info.txt"
    txt.write_text(f"{pc_code(PC_A)} : GH_LAPTOP\n", encoding="utf-8-sig")
    app.import_pc([str(txt)])
    app.start.set("2026-11-17")
    app.expires.set("2027-11-17")
    assert app.issue() is not None
    rows = [[c.value for c in r] for r in openpyxl.load_workbook(sheet)["PC별 현황"].iter_rows(min_row=2)]
    assert rows[0][:2] == ["한빛산업", "GH_LAPTOP"] and str(rows[0][3])[:10] == "2027-11-17"

    # 자동 저장을 끄면 바뀌어도 그대로
    app.share_auto.set(False)
    app._save_share_auto()
    before = sheet.stat().st_mtime_ns
    app.db.add_company(name="대성정밀")
    app.export_share()
    assert sheet.stat().st_mtime_ns == before
    assert app.db.get_setting("share_auto") == "0"

    # 서명 키 폴더로는 바꿀 수 없음
    shown = []
    monkeypatch.setattr("nestadmin.gui.messagebox.showerror", lambda *a, **k: shown.append(a))
    monkeypatch.setattr("nestadmin.gui.filedialog.askdirectory", lambda **k: str(app.data_dir))
    (app.data_dir / "nestkit_license.key").write_text("00" * 32, encoding="ascii")
    app.choose_share_dir()
    assert shown and app.share_dir == tmp_path / "share"


def test_confirm_code_from_customer_marks_pc(app, tmp_path, monkeypatch):
    """발급 → 고객 PC에서 등록 → NestKit이 보여 준 코드 → 관리 프로그램에 입력 → 활성화 표시."""
    from datetime import datetime

    from nestlicense import ed25519
    from nestlicense.license import FileStore, LicenseManager

    monkeypatch.setattr("nestadmin.gui.messagebox.showinfo", lambda *a, **k: None)
    cid = app.db.add_company(name="한빛산업")
    app.refresh_companies(select=cid)
    app.on_company_select()
    txt = tmp_path / "PC_Info.txt"
    txt.write_text(f"{pc_code(PC_A)} : GH_LAPTOP\n", encoding="utf-8-sig")
    app.import_pc([str(txt)])
    app.start.set("2026-11-18")
    app.expires.set("2027-11-18")
    out = app.issue()

    buyer = tmp_path / "buyer"
    buyer.mkdir()
    m = LicenseManager(buyer / "license.json", [FileStore(buyer / "binding.dat")], pc_reader=lambda: dict(PC_A),
                       now=lambda: datetime(2026, 11, 19, 10, 0), public_key=ed25519.public_key(SECRET))
    code = m.register(out.read_bytes())["confirm_code"]
    assert code.startswith("261119-")

    app.refresh_companies(select=app.db.add_company(name="다른업체"))   # 다른 업체를 보고 있어도
    row = app.enter_confirm_code(code)
    assert row["company"] == "한빛산업" and app.company_id == cid       # 그 업체로 이동
    assert app.pcs.item(app.pcs.get_children()[0])["values"][4] == "2026-11-19"
    assert app.history.item(app.history.get_children()[0])["values"][4] == "2026-11-19"

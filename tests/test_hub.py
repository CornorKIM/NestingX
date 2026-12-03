"""바탕 화면 'NestKit 관리' 모음 폴더와 고객용 배포 정리."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools import make_hub, release_customer  # noqa: E402


def test_sync_customer_folder_keeps_only_current(tmp_path):
    inst, cust = tmp_path / "installer", tmp_path / "구매자 전달"
    inst.mkdir()
    cust.mkdir()
    for v in ("0.1.1", "0.1.2"):
        (inst / f"NestKit_Setup_{v}.exe").write_bytes(b"x")
    (cust / "NestKit_Setup_0.1.1.exe").write_bytes(b"old")
    out = release_customer.sync_customer_folder("0.1.2", inst, cust)
    assert sorted(p.name for p in out.iterdir()) == ["NestKit_Setup_0.1.2.exe", "PC_Info_Request.bat"]
    assert [p.name for p in inst.iterdir()] == ["NestKit_Setup_0.1.2.exe"]


def test_hub_plan_covers_files_and_tasks():
    links, scripts = make_hub.plan()
    names = [n for n, *_ in links] + [n for n, _ in scripts]
    assert [n[:2] for n in sorted(names)] == [f"{i:02d}" for i in range(1, 17)]
    targets = {n[:2]: (t, a) for n, t, a, _ in links}
    assert targets["01"][1].strip('"').endswith("demo\\index.html")
    assert targets["05"][0].endswith("NestKit_License_Manager.exe")
    bodies = dict(scripts)
    assert any("build_addin.py --install" in b for b in bodies.values())
    assert any("release_customer.py" in b for b in bodies.values())
    assert all(b.startswith("@echo off\r\nchcp 65001") for b in bodies.values())

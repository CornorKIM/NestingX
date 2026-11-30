import json
import py_compile
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools.build_addin import ADDIN_ID, build, install  # noqa: E402


def test_build_layout_without_lib(tmp_path):
    out = build(tmp_path / "NestKit", with_lib=False)
    assert (out / "NestKit.py").is_file()
    manifest = json.loads((out / "NestKit.manifest").read_text(encoding="utf-8"))
    assert manifest["id"] == ADDIN_ID and manifest["type"] == "addin"
    for rel in ("app/nestengine/engine.py", "app/nestengine/worker.py", "app/nestimport/dxf.py",
                "app/nestfusion/bridge.py", "app/nestfusion/geom.py", "app/demo/index.html",
                "app/demo/server.py", "app/bench/partsets.py"):
        assert (out / rel).is_file(), rel
    assert not list(out.rglob("__pycache__"))
    assert not (out / "app" / "demo" / "samples").exists()  # 샘플 도면은 배포하지 않음
    assert not (out / "lib").exists()


def test_adsk_modules_compile(tmp_path):
    out = build(tmp_path / "NestKit", with_lib=False)
    for rel in ("NestKit.py", "app/nestfusion/addin.py", "app/nestfusion/bridge.py"):
        py_compile.compile(str(out / rel), doraise=True)


def test_rebuild_replaces_previous_build(tmp_path):
    out = build(tmp_path / "NestKit", with_lib=False)
    (out / "stale.txt").write_text("old")
    build(out, with_lib=False)
    assert not (out / "stale.txt").exists()


def test_refuses_to_clear_foreign_folder(tmp_path):
    foreign = tmp_path / "Other"
    foreign.mkdir()
    (foreign / "important.txt").write_text("keep")
    with pytest.raises(RuntimeError):
        build(foreign, with_lib=False)
    assert (foreign / "important.txt").exists()


def _fake_lib(out: Path, names=("pyclipper-1.4.0.dist-info", "numpy-2.5.4.dist-info")):
    for n in names:
        (out / "lib" / n).mkdir(parents=True)
    (out / "lib" / "pyclipper").mkdir()
    (out / "lib" / "pyclipper" / "_core.pyd").write_bytes(b"x")


def test_reinstall_keeps_unchanged_lib(tmp_path):
    """Fusion이 실행 중이면 lib의 .pyd가 잠겨 지울 수 없다 — 같은 라이브러리면 lib는 건드리지 않는다."""
    out = build(tmp_path / "dist" / "NestKit", with_lib=False)
    _fake_lib(out)
    addins = tmp_path / "AddIns"
    dest = install(out, addins)
    marker = dest / "lib" / "pyclipper" / "loaded_by_fusion.txt"
    marker.write_text("in use")
    (out / "app" / "demo" / "index.html").write_text("NEW", encoding="utf-8")
    install(out, addins)
    assert marker.exists()  # lib 보존
    assert (dest / "app" / "demo" / "index.html").read_text(encoding="utf-8") == "NEW"  # 코드 교체


def test_reinstall_replaces_changed_lib(tmp_path):
    out = build(tmp_path / "dist" / "NestKit", with_lib=False)
    _fake_lib(out)
    addins = tmp_path / "AddIns"
    dest = install(out, addins)
    (dest / "lib" / "stale.txt").write_text("old")
    shutil.rmtree(out / "lib" / "numpy-2.5.4.dist-info")
    (out / "lib" / "numpy-2.6.0.dist-info").mkdir()
    install(out, addins)
    assert not (dest / "lib" / "stale.txt").exists()
    assert (dest / "lib" / "numpy-2.6.0.dist-info").is_dir()


def test_reinstall_keeps_uninstaller_and_startup_setting(tmp_path):
    """설치 프로그램으로 깔린 NestKit을 개발용 설치로 갱신해도
    제거 프로그램(unins000.*)과 자동 시작 설정은 그대로 남아야 한다."""
    addins = tmp_path / "AddIns"
    first = build(tmp_path / "dist1" / "NestKit", with_lib=False, run_on_startup=True)
    dest = install(first, addins)
    (dest / "unins000.exe").write_bytes(b"MZ")
    (dest / "unins000.dat").write_bytes(b"data")

    dev = build(tmp_path / "dist2" / "NestKit", with_lib=False)  # 개발 빌드: runOnStartup false
    install(dev, addins)
    assert (dest / "unins000.exe").read_bytes() == b"MZ"
    assert (dest / "unins000.dat").exists()
    assert json.loads((dest / "NestKit.manifest").read_text(encoding="utf-8"))["runOnStartup"] is True


def test_install_copies_and_refuses_foreign(tmp_path):
    out = build(tmp_path / "dist" / "NestKit", with_lib=False)
    addins = tmp_path / "AddIns"
    dest = install(out, addins)
    assert (dest / "NestKit.manifest").is_file()
    install(out, addins)  # 우리 애드인 폴더는 덮어쓰기 허용

    other = addins / "NestKitOther"
    other.mkdir()
    (other / "NestKit.manifest").write_text('{"id": "someone-else"}', encoding="utf-8")
    with pytest.raises(RuntimeError):
        install(out, addins, name="NestKitOther")


def test_build_includes_toolbar_icons(tmp_path):
    out = build(tmp_path / "NestKit", with_lib=False)
    icons = out / "resources" / "NestKit"
    names = {p.name for p in icons.iterdir()}
    assert {"16x16.png", "32x32.png", "16x16@2x.png", "32x32@2x.png"} <= names
    assert (icons / "32x32.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_install_command_builds_run_on_startup(tmp_path, monkeypatch):
    """이 PC에 설치(--install)해도 고객 설치처럼 Fusion을 켜면 자동 시작."""
    import tools.build_addin as ba

    seen = {}
    monkeypatch.setattr(ba, "build", lambda **kw: seen.update(kw) or (tmp_path / "x"))
    monkeypatch.setattr(ba, "install", lambda out, keep_license: tmp_path / "dest")
    monkeypatch.setattr(ba, "register_nkey_association", lambda dest: None)
    monkeypatch.setattr(sys, "argv", ["build_addin", "--install", "--no-lib"])
    ba.main()
    assert seen["run_on_startup"] is True

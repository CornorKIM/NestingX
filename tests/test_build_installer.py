import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools.build_addin import build  # noqa: E402
from tools.build_installer import ISS, addin_version, iscc_command  # noqa: E402


def _manifest(out):
    return json.loads((out / "NestKit.manifest").read_text(encoding="utf-8"))


def test_installer_build_runs_on_startup(tmp_path):
    out = build(tmp_path / "NestKit", with_lib=False, run_on_startup=True)
    assert _manifest(out)["runOnStartup"] is True


def test_dev_build_does_not_run_on_startup(tmp_path):
    out = build(tmp_path / "NestKit", with_lib=False)
    assert _manifest(out)["runOnStartup"] is False


def test_version_comes_from_manifest():
    expected = json.loads((ROOT / "fusion_addin" / "NestKit.manifest").read_text(encoding="utf-8"))["version"]
    assert addin_version() == expected


def test_iscc_command_passes_defines(tmp_path):
    cmd = iscc_command(Path("C:/iscc/ISCC.exe"), "0.1.0", tmp_path / "src", tmp_path / "out")
    assert cmd[0] == str(Path("C:/iscc/ISCC.exe"))
    assert f"/DAppVersion=0.1.0" in cmd
    assert f"/DSourceDir={tmp_path / 'src'}" in cmd
    assert f"/O{tmp_path / 'out'}" in cmd
    assert cmd[-1] == str(ISS)


def test_iss_has_required_settings():
    text = ISS.read_text(encoding="utf-8")
    for needle in (
        "PrivilegesRequired=lowest",                       # 관리자 권한 없이 사용자 폴더에 설치
        "AppId={{",                                         # 업그레이드·제거를 위한 고정 ID
        r"API\AddIns\NestKit",                              # Fusion이 읽는 추가 기능 폴더
        "Languages\\Korean.isl",                            # 한국어 설치 화면
        "Fusion360.exe",                                    # 실행 중 감지 (파일 잠김 방지)
        "OutputBaseFilename=NestKit_Setup_{#AppVersion}",
    ):
        assert needle in text, needle

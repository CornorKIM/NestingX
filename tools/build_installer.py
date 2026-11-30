"""NestKit 설치 프로그램(NestKit_Setup_<버전>.exe) 빌드.

사용:
  .venv\\Scripts\\python tools\\build_installer.py
결과: dist\\installer\\NestKit_Setup_<버전>.exe

설치 프로그램에는 기본으로 라이선스가 들어가지 않는다 — 구매자가 활성화 파일(.nkey)로 등록한다
(tools\\license_tool.py 참고). 시험용으로 넣으려면 build_addin.py 와 같은 옵션을 준다:
  --license-days N / --license-until YYYY-MM-DD / --pc-file PC_Info.txt

준비물: Inno Setup 6 (winget install --id JRSoftware.InnoSetup --scope user)
버전은 fusion_addin\\NestKit.manifest 의 "version"을 따른다 — 배포 전에 올릴 것.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tools.build_addin import (  # noqa: E402
    ADDIN_SRC, add_license_args, build, describe_license, license_from_args)

ISS = ROOT / "installer" / "NestKit.iss"
STAGE = ROOT / "dist" / "installer_stage" / "NestKit"
OUT = ROOT / "dist" / "installer"


def addin_version() -> str:
    return json.loads((ADDIN_SRC / "NestKit.manifest").read_text(encoding="utf-8"))["version"]


def find_iscc() -> Path:
    candidates = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Inno Setup 6" / "ISCC.exe",
        Path(os.environ.get("ProgramFiles", "")) / "Inno Setup 6" / "ISCC.exe",
        Path(os.environ.get("ProgramFiles(x86)", "")) / "Inno Setup 6" / "ISCC.exe",
    ]
    found = shutil.which("ISCC")
    if found:
        candidates.insert(0, Path(found))
    for c in candidates:
        if c.is_file():
            return c
    raise RuntimeError("Inno Setup 6(ISCC.exe)을 찾지 못했습니다: winget install --id JRSoftware.InnoSetup --scope user")


def iscc_command(iscc: Path, version: str, source: Path, out: Path) -> list[str]:
    return [str(iscc), "/Q", f"/DAppVersion={version}", f"/DSourceDir={source}", f"/O{out}", str(ISS)]


def main() -> None:
    ap = argparse.ArgumentParser(description="NestKit 설치 프로그램 빌드")
    add_license_args(ap)
    doc = license_from_args(ap.parse_args())
    version = addin_version()
    src = build(STAGE, with_lib=True, run_on_startup=True, license_doc=doc)
    print("라이선스: " + describe_license(doc))
    OUT.mkdir(parents=True, exist_ok=True)
    subprocess.run(iscc_command(find_iscc(), version, src, OUT), check=True)
    exe = OUT / f"NestKit_Setup_{version}.exe"
    print(f"설치 프로그램: {exe} ({exe.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()

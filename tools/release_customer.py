"""고객용 배포 파일 만들기 — 설치 파일을 빌드하고 dist\\구매자 전달 폴더를 최신으로 맞춘다.

1. tools/build_installer.py 로 NestKit_Setup_<버전>.exe 빌드 (라이선스 없이)
2. dist\\installer 와 dist\\구매자 전달 의 예전 버전 설치 파일 삭제
3. dist\\구매자 전달 에 새 설치 파일 + PC_Info_Request.bat 복사
실행: .venv\\Scripts\\python tools\\release_customer.py
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INSTALLER_DIR = ROOT / "dist" / "installer"
CUSTOMER_DIR = ROOT / "dist" / "구매자 전달"


def version() -> str:
    return json.loads((ROOT / "fusion_addin" / "NestKit.manifest").read_text(encoding="utf-8"))["version"]


def sync_customer_folder(ver: str, installer_dir: Path = INSTALLER_DIR, customer_dir: Path = CUSTOMER_DIR) -> Path:
    """예전 버전 설치 파일을 지우고 새 설치 파일과 PC_Info_Request.bat 을 구매자 전달 폴더에 둔다."""
    setup = installer_dir / f"NestKit_Setup_{ver}.exe"
    if not setup.is_file():
        raise FileNotFoundError(setup)
    customer_dir.mkdir(parents=True, exist_ok=True)
    for folder in (installer_dir, customer_dir):
        for old in folder.glob("NestKit_Setup_*.exe"):
            if old.name != setup.name:
                old.unlink()
    shutil.copy2(setup, customer_dir / setup.name)
    shutil.copy2(ROOT / "tools" / "PC_Info_Request.bat", customer_dir / "PC_Info_Request.bat")
    return customer_dir


def main() -> None:
    ver = version()
    print(f"NestKit {ver} 고객용 설치 파일을 만듭니다…")
    subprocess.run([sys.executable, str(ROOT / "tools" / "build_installer.py")], check=True, cwd=ROOT)
    out = sync_customer_folder(ver)
    print(f"구매자 전달 폴더: {out}")
    for p in sorted(out.iterdir()):
        print("  ", p.name)


if __name__ == "__main__":
    main()

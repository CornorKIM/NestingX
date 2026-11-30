"""NestKit 라이선스 관리 프로그램(판매자용) exe 빌드.

사용:
  .venv\\Scripts\\python -X utf8 tools\\build_admin.py
결과: dist\\admin\\NestKit_License_Manager.exe  (Python 없는 PC에서도 실행)

서명 키(secrets\\nestkit_license.key)는 exe에 넣지 않는다 — exe가 밖으로 나가도 키 없이는 발급할 수 없다.
처음 실행할 때 [서명 키 불러오기]로 한 번 고르면 문서\\NestKit 라이선스 관리\\ 에 복사해 두고 계속 쓴다.
준비물: pip install pyinstaller
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAME = "NestKit_License_Manager"
OUT = ROOT / "dist" / "admin"
WORK = ROOT / "dist" / "admin_build"


def pyinstaller_command() -> list[str]:
    return [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed",
            "--name", NAME, "--distpath", str(OUT), "--workpath", str(WORK), "--specpath", str(WORK),
            "--paths", str(ROOT),
            # 필요한 것만: 관리 화면 + 라이선스 모듈 (네스팅 엔진·Fusion 코드는 넣지 않음)
            "--exclude-module", "nestengine", "--exclude-module", "nestfusion", "--exclude-module", "demo",
            "--exclude-module", "pyclipper", "--exclude-module", "ezdxf", "--exclude-module", "numpy",
            str(ROOT / "nestadmin" / "__main__.py")]


def main() -> None:
    subprocess.run(pyinstaller_command(), check=True, cwd=ROOT)
    exe = OUT / f"{NAME}.exe"
    print(f"관리 프로그램: {exe} ({exe.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()

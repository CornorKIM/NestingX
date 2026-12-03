"""관리 사이트를 서버가 켜질 때 자동으로 실행하도록 윈도우 작업 스케줄러에 등록.

사용 (서버에서, cmd를 '관리자 권한으로 실행'):
  cd C:\\NestKit-site
  .venv\\Scripts\\python tools\\install_admin_web_task.py --data "<문서>\\NestKit 라이선스 관리"

지금 윈도우 사용자 계정으로, 로그온하지 않아도 실행된다 (등록할 때 그 계정의 윈도우 비밀번호를 묻는다).
사이트는 매일 새벽 4시에 스스로 끝나고, admin_web_service.cmd 가 GitHub에서 새 코드를 받아 다시 켠다.
"""

from __future__ import annotations

import argparse
import getpass
import subprocess
import sys
from pathlib import Path

TASK_NAME = "NestKit 관리 사이트"
SITE_DIR = Path(__file__).resolve().parent.parent


def build_command(site_dir: Path, data_dir: Path, user: str) -> list[str]:
    tr = f'"{site_dir}\\tools\\admin_web_service.cmd" "{data_dir}"'
    return ["schtasks", "/Create", "/TN", TASK_NAME, "/TR", tr, "/SC", "ONSTART",
            "/RU", user, "/RP", "*", "/RL", "LIMITED", "/F"]


def main(argv: list[str] | None = None) -> int:
    sys.path.insert(0, str(SITE_DIR))
    from nestadmin import service

    ap = argparse.ArgumentParser(description="관리 사이트 자동 실행 등록")
    ap.add_argument("--data", type=Path, default=None)
    a = ap.parse_args(argv)
    data = (a.data or service.default_data_dir()).resolve()
    if not (data / service.DB_NAME).is_file():
        print(f"[중지] {data} 에 licenses.db가 없습니다. --data 폴더를 확인하세요.", file=sys.stderr)
        return 2
    cmd = build_command(SITE_DIR, data, getpass.getuser())
    print("등록합니다:", " ".join(cmd))
    r = subprocess.run(cmd)
    if r.returncode == 0:
        print(f"'{TASK_NAME}' 작업을 등록했습니다. 지금 바로 켜려면: schtasks /Run /TN \"{TASK_NAME}\"")
    return r.returncode


if __name__ == "__main__":
    sys.exit(main())

"""관리 사이트를 서버가 켜질 때 자동으로 실행하도록 윈도우 작업 스케줄러에 등록.

사용 (서버에서, cmd를 '관리자 권한으로 실행'):
  cd C:\\NestKit-site
  .venv\\Scripts\\python tools\\install_admin_web_task.py --data "<문서>\\NestKit 라이선스 관리"

지금 윈도우 사용자 계정으로, 로그온하지 않아도 실행된다 (등록할 때 그 계정의 윈도우 비밀번호를 묻는다).
작업은 시간 제한 없이 계속 돈다 (기본값 '3일 뒤 중지'를 끈다 — XML로 등록하는 이유).
사이트는 매일 새벽 4시에 스스로 끝나고, admin_web_service 가 GitHub에서 새 코드를 받아 다시 켠다.
"""

from __future__ import annotations

import argparse
import getpass
import subprocess
import sys
import tempfile
from pathlib import Path
from xml.sax.saxutils import escape

TASK_NAME = "NestKit 관리 사이트"
SITE_DIR = Path(__file__).resolve().parent.parent


def build_xml(site_dir: Path, data_dir: Path) -> str:
    command = escape(f"{site_dir}\\tools\\admin_web_service.cmd")
    arguments = escape(f'"{data_dir}"', {'"': "&quot;"})
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>NestKit 라이선스 관리 사이트 (업데이트 후 실행을 되풀이)</Description></RegistrationInfo>
  <Triggers><BootTrigger><Enabled>true</Enabled><Delay>PT1M</Delay></BootTrigger></Triggers>
  <Principals><Principal id="Author"><LogonType>Password</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <AllowHardTerminate>true</AllowHardTerminate>
    <StartWhenAvailable>true</StartWhenAvailable>
    <RunOnlyIfNetworkAvailable>false</RunOnlyIfNetworkAvailable>
    <IdleSettings><StopOnIdleEnd>false</StopOnIdleEnd><RestartOnIdle>false</RestartOnIdle></IdleSettings>
    <AllowStartOnDemand>true</AllowStartOnDemand>
    <Enabled>true</Enabled>
    <Hidden>false</Hidden>
    <RunOnlyIfIdle>false</RunOnlyIfIdle>
    <WakeToRun>false</WakeToRun>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <Priority>5</Priority>
    <RestartOnFailure><Interval>PT5M</Interval><Count>999</Count></RestartOnFailure>
  </Settings>
  <Actions Context="Author"><Exec><Command>{command}</Command><Arguments>{arguments}</Arguments>
    <WorkingDirectory>{escape(str(site_dir))}</WorkingDirectory></Exec></Actions>
</Task>
"""


def build_command(xml_path: Path, user: str) -> list[str]:
    return ["schtasks", "/Create", "/TN", TASK_NAME, "/XML", str(xml_path), "/RU", user, "/RP", "*", "/F"]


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
    with tempfile.TemporaryDirectory() as tmp:
        xml_path = Path(tmp) / "nestkit_admin_task.xml"
        xml_path.write_text(build_xml(SITE_DIR, data), encoding="utf-16")
        cmd = build_command(xml_path, getpass.getuser())
        print("등록합니다:", TASK_NAME, "→", data)
        r = subprocess.run(cmd)
    if r.returncode == 0:
        print(f"'{TASK_NAME}' 작업을 등록했습니다. 지금 바로 켜려면: schtasks /Run /TN \"{TASK_NAME}\"")
    return r.returncode


if __name__ == "__main__":
    sys.exit(main())

"""관리 사이트 — 서버 자동 실행 등록·매일 다시 시작 시각·업데이트 상태 파일."""

import json
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

import admin_web_status  # noqa: E402
import install_admin_web_task as task  # noqa: E402
from nestadmin import web  # noqa: E402


def test_task_command(tmp_path):
    xml_path = tmp_path / "task.xml"
    cmd = task.build_command(xml_path, "kim")
    assert cmd[:2] == ["schtasks", "/Create"]
    assert cmd[cmd.index("/TN") + 1] == "NestKit 관리 사이트"
    assert cmd[cmd.index("/XML") + 1] == str(xml_path)
    assert cmd[cmd.index("/RU") + 1] == "kim"  # SYSTEM 이 아닌 그 사용자 계정
    assert cmd[cmd.index("/RP") + 1] == "*"
    assert "/F" in cmd


def test_task_xml_runs_forever():
    """3일 뒤 끊기지 않고, 배터리·전원 조건 없이, 서버 켜질 때 (검토 1)."""
    xml = task.build_xml(Path(r"C:\NestKit-site"), Path(r"C:\Users\kim\Documents\NestKit 라이선스 관리"))
    assert "<ExecutionTimeLimit>PT0S</ExecutionTimeLimit>" in xml
    assert "<DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>" in xml
    assert "<StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>" in xml
    assert "<BootTrigger>" in xml and "<LogonType>Password</LogonType>" in xml
    assert r"<Command>C:\NestKit-site\tools\admin_web_service.cmd</Command>" in xml
    assert r"<Arguments>&quot;C:\Users\kim\Documents\NestKit 라이선스 관리&quot;</Arguments>" in xml


def test_seconds_until_restart():
    now = datetime(2026, 12, 3, 22, 0, 0)
    assert web.seconds_until("04:00", now) == 6 * 3600
    assert web.seconds_until("23:30", now) == 1.5 * 3600
    assert web.seconds_until("22:00", now) == 24 * 3600  # 지금과 같으면 내일


def test_update_status_file(tmp_path):
    p = tmp_path / "update.json"
    admin_web_status.write(p, ok=False, reason="테스트 실패 — 이전 버전으로 실행", commit="abc1234",
                           now=datetime(2026, 12, 4, 4, 0))
    j = json.loads(p.read_text(encoding="utf-8"))
    assert j == {"ok": False, "at": "2026-12-04 04:00", "commit": "abc1234", "reason": "테스트 실패 — 이전 버전으로 실행"}

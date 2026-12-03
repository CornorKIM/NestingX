"""관리 사이트 — 서버 자동 실행 등록 명령·매일 다시 시작 시각·업데이트 상태 파일."""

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


def test_task_command():
    cmd = task.build_command(Path(r"C:\NestKit-site"), Path(r"C:\Users\kim\Documents\NestKit 라이선스 관리"), "kim")
    assert cmd[:2] == ["schtasks", "/Create"]
    assert cmd[cmd.index("/TN") + 1] == "NestKit 관리 사이트"
    assert cmd[cmd.index("/SC") + 1] == "ONSTART"
    assert cmd[cmd.index("/RU") + 1] == "kim"  # SYSTEM 이 아닌 그 사용자 계정
    assert cmd[cmd.index("/RP") + 1] == "*"
    tr = cmd[cmd.index("/TR") + 1]
    assert r'"C:\NestKit-site\tools\admin_web_service.cmd"' in tr
    assert r'"C:\Users\kim\Documents\NestKit 라이선스 관리"' in tr
    assert "/F" in cmd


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

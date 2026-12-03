"""서버용 더블클릭 실행 파일 (tools\\server\\*.cmd) — 타이핑 없이 9단계를 진행한다."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FOLDER = ROOT / "tools" / "server"


def _scripts():
    return sorted(FOLDER.glob("*.cmd"))


def test_scripts_exist_in_order():
    names = [p.name[:1] for p in _scripts()]
    assert names == ["1", "2", "3", "4", "5", "6"]


def test_scripts_run_from_repo_root_with_utf8():
    for p in _scripts():
        text = p.read_text(encoding="utf-8")
        assert "chcp 65001" in text, p.name
        assert 'cd /d "%~dp0..\\.."' in text, p.name
        assert "--data" not in text, p.name  # 데이터 폴더는 프로그램이 문서\NestKit 에서 찾는다


def test_task_script_asks_for_admin_rights():
    task = next(p for p in _scripts() if p.name.startswith("3"))
    text = task.read_text(encoding="utf-8")
    assert "RunAs" in text and "install_admin_web_task.py" in text

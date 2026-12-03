"""관리 프로그램 exe 빌드 — 관리 프로그램이 쓰는 모듈을 빼고 묶으면 exe가 시작하지 못한다."""

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import build_admin  # noqa: E402


def _imported_top_modules() -> set[str]:
    names = set()
    for py in (ROOT / "nestadmin").glob("*.py"):
        for node in ast.walk(ast.parse(py.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                names.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                names.add(node.module.split(".")[0])
    return names


def test_excluded_modules_are_not_used_by_admin():
    cmd = build_admin.pyinstaller_command()
    excluded = {cmd[i + 1] for i, a in enumerate(cmd) if a == "--exclude-module"}
    assert excluded, "빼는 모듈 목록이 비어 있음"
    assert not (excluded & _imported_top_modules())

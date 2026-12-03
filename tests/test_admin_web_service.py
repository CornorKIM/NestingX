"""관리 사이트 업데이트 한 바퀴 (tools/admin_web_service.py) — git·pip·pytest 호출을 가짜로 바꿔 확인."""

import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import admin_web_service as svc  # noqa: E402


class FakeRun:
    def __init__(self, fail=()):
        self.fail = set(fail)
        self.calls = []

    def __call__(self, cmd, **kw):
        self.calls.append(cmd)
        key = next((k for k in ("rev-parse", "pull", "pytest", "reset", "pip") if k in cmd), "")
        rc = 1 if key in self.fail else 0
        return SimpleNamespace(returncode=rc, stdout="abc123\n" if key == "rev-parse" else "")


def _has(calls, word):
    return [c for c in calls if word in c]


def test_update_ok(tmp_path):
    run = FakeRun()
    ok, reason = svc.update_once(tmp_path, run=run)
    assert ok and _has(run.calls, "pull") and not _has(run.calls, "reset")


def test_tests_fail_rolls_back_to_old_commit(tmp_path):
    run = FakeRun(fail={"pytest"})
    ok, reason = svc.update_once(tmp_path, run=run)
    resets = _has(run.calls, "reset")
    assert not ok and resets and resets[0][-1] == "abc123" and "이전 버전" in reason


def test_no_old_commit_means_no_pull(tmp_path):
    run = FakeRun(fail={"rev-parse"})
    ok, reason = svc.update_once(tmp_path, run=run)
    assert not ok and not _has(run.calls, "pull") and not _has(run.calls, "reset")


def test_rollback_failure_is_reported(tmp_path):
    run = FakeRun(fail={"pytest", "reset"})
    ok, reason = svc.update_once(tmp_path, run=run)
    assert not ok and "되돌리지 못" in reason


def test_backoff_grows_and_resets():
    assert svc.next_wait(previous=0, ran_seconds=5) == 30
    assert svc.next_wait(previous=30, ran_seconds=5) == 60
    assert svc.next_wait(previous=480, ran_seconds=5) == 600
    assert svc.next_wait(previous=600, ran_seconds=3600) == 0  # 오래 잘 돌았으면 바로 다시


class HangingPull(FakeRun):
    def __call__(self, cmd, **kw):
        self.calls.append((cmd, kw))
        if "pull" in cmd:
            raise svc.subprocess.TimeoutExpired(cmd, kw.get("timeout"))
        return SimpleNamespace(returncode=0, stdout="abc123\n")


def test_pull_never_waits_for_login_forever(tmp_path):
    """화면 없이 도는 작업에서 GitHub 로그인 창을 기다리며 멈추지 않는다 — 지금 코드로 그냥 켠다."""
    run = HangingPull()
    ok, reason = svc.update_once(tmp_path, run=run)
    pull_kw = next(kw for cmd, kw in run.calls if "pull" in cmd)
    assert pull_kw.get("timeout") and pull_kw["env"].get("GIT_TERMINAL_PROMPT") == "0"
    assert pull_kw["env"].get("GCM_INTERACTIVE") == "never"
    assert not ok and "GitHub" in reason
    assert not [cmd for cmd, _ in run.calls if "pytest" in cmd]

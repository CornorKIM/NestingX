"""라이선스 관리 사이트 — 로그인·세션."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nestadmin.webauth import Sessions, Users  # noqa: E402

PW = "correct-horse-42"


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def test_set_and_check_password(tmp_path):
    users = Users(tmp_path / "web_users.json")
    users.set_password("ghkim", PW)
    assert users.check("ghkim", PW) == "ok"
    assert users.check("ghkim", "wrong-password-1") == "bad"
    text = (tmp_path / "web_users.json").read_text(encoding="utf-8")
    assert PW not in text
    # 다시 열어도 그대로
    assert Users(tmp_path / "web_users.json").check("ghkim", PW) == "ok"


def test_password_rules(tmp_path):
    users = Users(tmp_path / "web_users.json")
    with pytest.raises(ValueError, match="12자"):
        users.set_password("ghkim", "short-pw-11")
    for name in ("admin", "Administrator", "root", "nestkit"):
        with pytest.raises(ValueError, match="아이디"):
            users.set_password(name, PW)
    with pytest.raises(ValueError, match="아이디"):
        users.set_password("  ", PW)


def test_unknown_user_is_bad(tmp_path):
    users = Users(tmp_path / "web_users.json")
    assert users.check("nobody", PW) == "bad"


def test_lockout_after_five(tmp_path):
    clock = Clock()
    users = Users(tmp_path / "web_users.json", now=clock)
    users.set_password("ghkim", PW)
    for _ in range(4):
        assert users.check("ghkim", "nope-nope-nope") == "bad"
    assert users.check("ghkim", PW) == "ok"  # 성공하면 횟수 초기화
    for _ in range(5):
        users.check("ghkim", "nope-nope-nope")
    assert users.check("ghkim", PW) == "locked"
    clock.t += 15 * 60 - 1
    assert users.check("ghkim", PW) == "locked"
    clock.t += 2
    assert users.check("ghkim", PW) == "ok"


def test_unlock(tmp_path):
    users = Users(tmp_path / "web_users.json")
    users.set_password("ghkim", PW)
    for _ in range(5):
        users.check("ghkim", "nope-nope-nope")
    assert users.check("ghkim", PW) == "locked"
    users.unlock("ghkim")
    assert users.check("ghkim", PW) == "ok"


def test_session_expiry():
    clock = Clock()
    s = Sessions(now=clock)
    tok = s.create("ghkim")
    assert len(tok) >= 40 and s.get(tok) == "ghkim"
    clock.t += 7000
    assert s.get(tok) == "ghkim"  # 쓰면 연장
    clock.t += 7000
    assert s.get(tok) == "ghkim"
    clock.t += 7201
    assert s.get(tok) is None
    assert s.get(None) is None and s.get("가짜") is None
    tok2 = s.create("ghkim")
    s.drop(tok2)
    assert s.get(tok2) is None


def test_parallel_wrong_guesses_still_lock(tmp_path):
    """동시에 여러 번 틀려도 한 번씩 다 센다 (검토 5)."""
    import threading

    users = Users(tmp_path / "web_users.json")
    users.set_password("ghkim", PW)
    barrier = threading.Barrier(20)

    def guess():
        barrier.wait()
        users.check("ghkim", "nope-nope-nope")

    ts = [threading.Thread(target=guess) for _ in range(20)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert users.check("ghkim", PW) == "locked"


def test_unknown_users_not_remembered(tmp_path):
    """없는 아이디로 계속 두드려도 메모리가 늘지 않는다 (검토 6)."""
    users = Users(tmp_path / "web_users.json")
    for i in range(50):
        users.check(f"nobody{i}", "x" * 12)
    assert users._fails == {}

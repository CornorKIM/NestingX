"""NestKit 관리 사이트 서비스 — 업데이트 → 사이트 실행을 계속 되풀이 (작업 스케줄러가 서버 켜질 때 실행).

사용: admin_web_service.cmd "<데이터 폴더>"  (cmd는 이 파일을 부르기만 한다)

한 바퀴: 지금 커밋 기억 → git pull → pip → 관리 테스트 → 실패하면 기억한 커밋으로 되돌림 → update.json →
사이트 실행(매일 04:00에 스스로 끝남). 사이트가 금방 끝나면(오류) 30초부터 최대 10분까지 늘려 가며 쉬었다 다시.
파이썬은 시작할 때 이 파일을 다 읽어 두므로 git pull 이 이 파일을 바꿔도 지금 도는 중에는 안전하다.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent
PY = str(SITE / ".venv" / "Scripts" / "python.exe")
TESTS = ["tests/test_admin.py", "tests/test_admin_web.py", "tests/test_admin_webauth.py", "tests/test_admin_webdata.py"]
PIP = [PY, "-m", "pip", "install", "-q", "-e", ".[dev,import,admin]"]


def _log(log: Path | None, text: str) -> None:
    if log is not None:
        with open(log, "a", encoding="utf-8") as f:
            f.write(f"==== {datetime.now():%Y-%m-%d %H:%M:%S} {text}\n")


def _quiet_env() -> dict:
    """화면 없이 도는 작업 — git이 로그인 창·입력을 기다리며 멈추지 않게 한다."""
    env = dict(os.environ)
    env.update(GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never")
    return env


def _rc(run, cmd, timeout, **kw) -> int:
    """끝난 코드. 시간 안에 안 끝나면 실패(124)로 본다."""
    try:
        return run(cmd, timeout=timeout, **kw).returncode
    except subprocess.TimeoutExpired:
        return 124


def update_once(site: Path, run=subprocess.run, log: Path | None = None) -> tuple[bool, str]:
    """(성공, 화면에 보일 이유)."""
    kw = {"cwd": str(site), "capture_output": True, "text": True, "env": _quiet_env()}
    _log(log, "업데이트 확인 시작")
    r = run(["git", "rev-parse", "HEAD"], **kw)
    old = (r.stdout or "").strip()
    if r.returncode != 0 or not old:
        _log(log, "지금 커밋을 알 수 없어 업데이트를 건너뜀")
        return False, "지금 버전을 확인하지 못해 업데이트를 건너뛰었습니다 — 지금 코드로 실행 중"
    if _rc(run, ["git", "pull", "--ff-only"], 120, **kw) != 0:
        _log(log, "git pull 실패 (GitHub 로그인·인터넷 확인)")
        return False, "GitHub에서 새 코드를 받지 못했습니다 — 지금 코드로 실행 중"
    _rc(run, PIP, 900, **kw)
    if _rc(run, [PY, "-m", "pytest", *TESTS, "-q", "-p", "no:cacheprovider"], 900, **kw) == 0:
        _log(log, "업데이트·테스트 통과")
        return True, "최신 코드로 실행 중"
    _log(log, f"테스트 실패 → {old} 로 되돌림")
    if run(["git", "reset", "--hard", old], **kw).returncode != 0:
        return False, "새 코드가 테스트를 통과하지 못했는데 이전 버전으로 되돌리지 못했습니다 — 서버 확인 필요"
    _rc(run, PIP, 900, **kw)
    return False, "새 코드가 테스트를 통과하지 못해 이전 버전으로 실행 중입니다"


def next_wait(previous: float, ran_seconds: float) -> float:
    """사이트가 10분 넘게 잘 돌았으면 바로 다시, 금방 끝났으면 30초 → 두 배씩 → 최대 10분 쉼."""
    if ran_seconds >= 600:
        return 0
    return min(600, max(30, previous * 2))


def main(argv: list[str]) -> int:
    data = Path(argv[0])
    log = data / "web_update.log"
    sys.path.insert(0, str(SITE / "tools"))
    import admin_web_status

    wait = 0.0
    while True:
        ok, reason = update_once(SITE, log=log)
        commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=str(SITE), capture_output=True,
                                text=True).stdout.strip()
        admin_web_status.write(data / "update.json", ok, reason, commit)
        _log(log, "사이트 실행")
        started = time.monotonic()
        with open(log, "a", encoding="utf-8") as out:
            subprocess.run([PY, "-m", "nestadmin.web", "--data", str(data), "--version-file",
                            str(data / "update.json"), "--restart-at", "04:00"], cwd=str(SITE), stdout=out, stderr=out)
        wait = next_wait(wait, time.monotonic() - started)
        if wait:
            _log(log, f"사이트가 금방 끝나 {int(wait)}초 쉼")
            time.sleep(wait)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

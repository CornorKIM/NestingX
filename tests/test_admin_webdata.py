"""라이선스 관리 사이트 — 데이터 폴더 확인·잠금·백업·접속 기록."""

import sqlite3
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from nestadmin import webdata  # noqa: E402
from nestadmin.store import AdminDB  # noqa: E402


def _db(folder: Path) -> Path:
    AdminDB(folder / "licenses.db").close()
    return folder / "licenses.db"


def test_refuses_missing_db(tmp_path):
    with pytest.raises(FileNotFoundError, match="licenses.db"):
        webdata.require_db(tmp_path)
    assert not (tmp_path / "licenses.db").exists()
    p = _db(tmp_path)
    assert webdata.require_db(tmp_path) == p


HOLD = """
import sys, time
sys.path.insert(0, sys.argv[1])
from pathlib import Path
from nestadmin import webdata
lock = webdata.DataLock(Path(sys.argv[2]))
lock.acquire()
print("held", flush=True)
sys.stdin.readline()
"""


def test_lock_blocks_second_holder(tmp_path):
    assert not webdata.is_locked(tmp_path)
    proc = subprocess.Popen([sys.executable, "-c", HOLD, str(ROOT), str(tmp_path)],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    try:
        assert proc.stdout.readline().strip() == "held"
        assert webdata.is_locked(tmp_path)
        with pytest.raises(RuntimeError, match="실행 중"):
            webdata.DataLock(tmp_path).acquire()
    finally:
        proc.stdin.write("\n")
        proc.stdin.flush()
        proc.wait(10)
    assert not webdata.is_locked(tmp_path)
    lock = webdata.DataLock(tmp_path)
    lock.acquire()
    lock.release()


def test_daily_backup_once_and_keeps_30(tmp_path):
    db = _db(tmp_path)
    d0 = date(2026, 12, 3)
    first = webdata.daily_backup(db, d0)
    assert first == tmp_path / "백업" / "licenses_20261203.db"
    assert webdata.daily_backup(db, d0) is None  # 같은 날은 한 번만
    con = sqlite3.connect(first)
    assert con.execute("SELECT count(*) FROM companies").fetchone()[0] == 0
    con.close()
    for i in range(1, 31):
        webdata.daily_backup(db, d0 + timedelta(days=i))
    files = sorted(p.name for p in (tmp_path / "백업").iterdir())
    assert len(files) == 30 and files[0] == "licenses_20261204.db"


def test_access_log_line(tmp_path):
    log = webdata.AccessLog(tmp_path / "web_access.log")
    log.write("ghkim", "로그인")
    log.write("ghkim", "발급", "한빛산업 PC-1 ~2027-12-03")
    lines = (tmp_path / "web_access.log").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert lines[1].split("\t")[1:] == ["ghkim", "발급", "한빛산업 PC-1 ~2027-12-03"]

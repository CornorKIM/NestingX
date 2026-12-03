"""라이선스 관리 사이트 — 데이터 폴더 보호: DB 확인, 독점 잠금, 매일 백업, 접속 기록."""

from __future__ import annotations

import os
import sqlite3
import threading
from datetime import date, datetime
from pathlib import Path

DB_NAME = "licenses.db"
LOCK_NAME = "web.lock"
BACKUP_DIR = "백업"


def require_db(data_dir: Path) -> Path:
    """발급 기록이 이미 있는 폴더인지 — 없으면 새로 만들지 않고 멈춘다 (기록이 두 갈래로 나뉘지 않게)."""
    p = Path(data_dir) / DB_NAME
    if not p.is_file():
        raise FileNotFoundError(f"{p} 에 licenses.db가 없습니다. --data 폴더를 확인하세요")
    return p


def _try_lock(fh) -> bool:
    try:
        if os.name == "nt":
            import msvcrt

            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def _unlock(fh) -> None:
    try:
        if os.name == "nt":
            import msvcrt

            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    except OSError:
        pass


class DataLock:
    """데이터 폴더의 web.lock 을 독점 — 프로세스가 끝나면 운영체제가 풀어 준다."""

    def __init__(self, data_dir: Path) -> None:
        self.path = Path(data_dir) / LOCK_NAME
        self._fh = None

    def acquire(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fh = open(self.path, "a+b")
        if not _try_lock(fh):
            fh.close()
            raise RuntimeError("관리 사이트나 관리 프로그램이 이미 실행 중입니다 (이 데이터 폴더를 다른 프로그램이 쓰고 있습니다)")
        self._fh = fh

    def release(self) -> None:
        if self._fh is not None:
            _unlock(self._fh)
            self._fh.close()
            self._fh = None


def is_locked(data_dir: Path) -> bool:
    p = Path(data_dir) / LOCK_NAME
    if not p.exists():
        return False
    try:
        fh = open(p, "a+b")
    except OSError:
        return True
    try:
        if _try_lock(fh):
            _unlock(fh)
            return False
        return True
    finally:
        fh.close()


def daily_backup(db_path: Path, today: date, keep: int = 30) -> Path | None:
    """오늘 백업이 없으면 만든다. 최근 keep 개만 남긴다."""
    folder = Path(db_path).parent / BACKUP_DIR
    out = folder / f"licenses_{today:%Y%m%d}.db"
    if out.exists():
        return None
    folder.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(db_path)
    dst = sqlite3.connect(out)
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()
    old = sorted(folder.glob("licenses_*.db"))
    for p in old[:-keep]:
        p.unlink()
    return out


class AccessLog:
    """시각\\t아이디\\t동작\\t내용 — 비밀번호·키는 절대 넘기지 않는다."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._lock = threading.Lock()

    def write(self, user: str, action: str, detail: str = "") -> None:
        clean = [str(x).replace("\t", " ").replace("\n", " ") for x in (user, action, detail)]
        line = "\t".join([datetime.now().isoformat(timespec="seconds"), *clean]) + "\n"
        with self._lock, open(self.path, "a", encoding="utf-8") as f:
            f.write(line)

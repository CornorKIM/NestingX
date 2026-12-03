"""라이선스 관리 사이트 — 관리자 계정(비밀번호 해시)·로그인 잠금·세션."""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from pathlib import Path

ITERATIONS = 600_000
MIN_PASSWORD = 12
MAX_FAILS = 5
LOCK_S = 15 * 60
SESSION_TTL_S = 2 * 60 * 60
BANNED_NAMES = {"admin", "administrator", "root", "user", "test", "nestkit"}
# 비밀번호 해시는 무거워서(약 0.3초) 동시에 2개까지만 — 무작위 로그인 공격이 서버 CPU를 다 쓰지 못하게
_HASH_SLOTS = threading.BoundedSemaphore(2)


def _hash(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, ITERATIONS)


class Users:
    """web_users.json: {"users": {아이디: {"salt": hex, "hash": hex}}}. 잠금 상태는 메모리에만."""

    def __init__(self, path, now=time.monotonic) -> None:
        self.path = Path(path)
        self.now = now
        self._lock = threading.Lock()
        self._fails: dict[str, tuple[int, float]] = {}  # 아이디 → (연속 실패 수, 잠긴 시각)
        self._dummy_salt = secrets.token_bytes(16)

    def _load(self) -> dict:
        try:
            return json.loads(self.path.read_text(encoding="utf-8")).get("users", {})
        except FileNotFoundError:
            return {}

    def set_password(self, user: str, password: str) -> None:
        user = (user or "").strip()
        if not user or user.lower() in BANNED_NAMES:
            raise ValueError("이 아이디는 쓸 수 없습니다 (admin·root 같은 흔한 이름은 막혀 있습니다)")
        if len(password) < MIN_PASSWORD:
            raise ValueError(f"비밀번호는 {MIN_PASSWORD}자 이상이어야 합니다")
        salt = secrets.token_bytes(16)
        with self._lock:
            users = self._load()
            users[user] = {"salt": salt.hex(), "hash": _hash(password, salt).hex()}
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps({"users": users}, ensure_ascii=False, indent=1), encoding="utf-8")
            os.replace(tmp, self.path)

    def check(self, user: str, password: str) -> str:
        """"ok" | "bad" | "locked".

        시도는 해시 계산 **전에** 실패로 미리 센다 — 동시에 여러 번 틀려도 하나씩 다 세어진다.
        없는 아이디는 기억하지 않고(메모리가 늘지 않게), 해시 계산은 한 번에 HASH_SLOTS 개까지만.
        """
        user = (user or "").strip()
        with self._lock:
            rec = self._load().get(user)
            if rec is not None:
                fails, locked_at = self._fails.get(user, (0, 0.0))
                if fails >= MAX_FAILS:
                    if self.now() - locked_at < LOCK_S:
                        return "locked"
                    fails = 0
                self._fails[user] = (fails + 1, self.now())
        with _HASH_SLOTS:
            if rec is None:
                _hash(password, self._dummy_salt)  # 없는 아이디도 같은 시간이 걸리게
                return "bad"
            ok = hmac.compare_digest(_hash(password, bytes.fromhex(rec["salt"])), bytes.fromhex(rec["hash"]))
        if ok:
            with self._lock:
                self._fails.pop(user, None)
            return "ok"
        return "bad"

    def unlock(self, user: str) -> None:
        with self._lock:
            self._fails.pop((user or "").strip(), None)


class Sessions:
    """메모리 세션 — 마지막 사용 후 ttl_s가 지나면 만료."""

    def __init__(self, ttl_s: float = SESSION_TTL_S, now=time.monotonic) -> None:
        self.ttl_s = ttl_s
        self.now = now
        self._lock = threading.Lock()
        self._items: dict[str, tuple[str, float]] = {}

    def create(self, user: str) -> str:
        token = secrets.token_urlsafe(32)
        with self._lock:
            self._items[token] = (user, self.now())
        return token

    def get(self, token: str | None) -> str | None:
        if not token:
            return None
        with self._lock:
            item = self._items.get(token)
            if item is None:
                return None
            user, last = item
            if self.now() - last > self.ttl_s:
                del self._items[token]
                return None
            self._items[token] = (user, self.now())
            return user

    def drop(self, token: str) -> None:
        with self._lock:
            self._items.pop(token, None)

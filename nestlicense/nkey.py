""".nkey — PC 전용 라이선스 활성화 파일.

안쪽은 판매자가 서명한 라이선스(JSON)이고, 요청 코드를 만든 PC의 정보로 암호화한다.
  - 다른 PC에서는 열리지 않는다 (CPU ID는 같은 모델끼리 같아서 열쇠로 쓰지 않는다).
  - Windows 재설치처럼 일부만 바뀐 PC는 남은 항목으로 열린다.
  - 한 바이트라도 바뀌면 거부한다.
진짜 보호 장치는 서명(기간 변조 방지)과 PC 확인이다. 암호화는 내용을 감추고 다른 PC에서 쓸모없게 하는 정도.

구조: MAGIC | nonce(16) | 열쇠 수(1) | [항목 번호(1) + 감싼 키(32)]… | 암호문 | 검사값(16)
"""

from __future__ import annotations

import hashlib
import json
import os

MAGIC = b"NKEY1\n"
_WRAP_KEYS = ("guid", "uuid", "serial")


def _stream(key: bytes, nonce: bytes, n: int) -> bytes:
    out = bytearray()
    counter = 0
    while len(out) < n:
        out += hashlib.sha256(b"NestKit nkey stream|" + key + nonce + counter.to_bytes(8, "little")).digest()
        counter += 1
    return bytes(out[:n])


def _xor(a: bytes, b: bytes) -> bytes:
    return bytes(x ^ y for x, y in zip(a, b))


def _wrap_mask(field: str, value: str, nonce: bytes) -> bytes:
    return hashlib.sha256(b"NestKit nkey wrap|" + field.encode() + b"|" + bytes.fromhex(value) + nonce).digest()


def _check(key: bytes, plain: bytes) -> bytes:
    return hashlib.sha256(b"NestKit nkey check|" + key + plain).digest()[:16]


def pack(doc: dict, pc_info: dict, nonce: bytes | None = None, key: bytes | None = None) -> bytes:
    """서명된 라이선스 doc 를 pc_info(요청 코드를 풀어 얻은 항목별 값) PC 전용 파일로 만든다."""
    entries = [(i, k) for i, k in enumerate(_WRAP_KEYS) if pc_info.get(k)]
    if not entries:
        raise ValueError("PC 정보가 없는 요청 코드로는 활성화 파일을 만들 수 없습니다")
    nonce = nonce or os.urandom(16)
    key = key or os.urandom(32)
    plain = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    out = bytearray(MAGIC + nonce + bytes([len(entries)]))
    for i, k in entries:
        out += bytes([i]) + _xor(key, _wrap_mask(k, pc_info[k], nonce))
    out += _xor(plain, _stream(key, nonce, len(plain)))
    out += _check(key, plain)
    return bytes(out)


def unpack(blob: bytes, pc_info: dict) -> dict | None:
    """이 PC(pc_info)에서 열어 본다. 이 PC용이 아니거나 깨진 파일이면 None."""
    head = len(MAGIC) + 17
    if len(blob) < head + 16 or not blob.startswith(MAGIC):
        return None
    nonce = blob[len(MAGIC):len(MAGIC) + 16]
    count = blob[len(MAGIC) + 16]
    body_at = head + 33 * count
    if count == 0 or count > len(_WRAP_KEYS) or len(blob) < body_at + 16:
        return None
    cipher, check = blob[body_at:-16], blob[-16:]
    for n in range(count):
        at = head + 33 * n
        index, wrapped = blob[at], blob[at + 1:at + 33]
        if index >= len(_WRAP_KEYS):
            return None
        field = _WRAP_KEYS[index]
        if not pc_info.get(field):
            continue
        key = _xor(wrapped, _wrap_mask(field, pc_info[field], nonce))
        plain = _xor(cipher, _stream(key, nonce, len(cipher)))
        if _check(key, plain) != check:
            continue
        try:
            doc = json.loads(plain.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            return None
        return doc if isinstance(doc, dict) else None
    return None

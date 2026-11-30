"""활성화 확인 코드.

고객이 활성화 파일을 등록하면 NestKit이 이 코드를 보여 주고, 고객이 판매자에게 알려 주면
판매자가 관리 프로그램에 넣어 "어느 업체·PC가 언제 활성화했는지"를 기록한다 (인터넷 불필요).
코드 = 활성화 날짜(YYMMDD) + 라이선스 번호·요청 코드·날짜로 만든 8글자.
확인용 정보일 뿐 보안 장치는 아니다 (사용 가능 여부는 서명·PC 확인이 정한다).
"""

from __future__ import annotations

import hashlib
import re
from datetime import date

_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # 헷갈리는 I·O·0·1 제외


def confirm_code(license_id: str, pc_code: str, day: date) -> str:
    stamp = day.strftime("%y%m%d")
    digest = hashlib.sha256(f"NestKit activation|{license_id}|{pc_code}|{stamp}".encode("utf-8")).digest()
    n = int.from_bytes(digest[:5], "big")  # 40비트 → 8글자
    chars = []
    for _ in range(8):
        n, r = divmod(n, 32)
        chars.append(_ALPHABET[r])
    body = "".join(chars)
    return f"{stamp}-{body[:4]}-{body[4:]}"


def normalize(text: str) -> str:
    raw = re.sub(r"[\s\-]", "", str(text)).upper()
    return f"{raw[:6]}-{raw[6:10]}-{raw[10:]}" if len(raw) == 14 else raw


def code_date(code: str) -> date | None:
    c = normalize(code)
    if not re.fullmatch(r"\d{6}-[A-Z2-9]{4}-[A-Z2-9]{4}", c):
        return None
    try:
        return date(2000 + int(c[:2]), int(c[2:4]), int(c[4:6]))
    except ValueError:
        return None


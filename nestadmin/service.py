"""관리 프로그램의 동작: PC_Info.txt 가져오기, 활성화 파일 발급, 서명 키, 날짜 계산."""

from __future__ import annotations

import os
import re
from datetime import date, timedelta
from pathlib import Path

from nestlicense import activation, ed25519, nkey
from nestlicense.license import issue
from nestlicense.pcinfo import is_readable, parse_code

from .store import AdminDB, check_date

KEY_NAME = "nestkit_license.key"
DB_NAME = "licenses.db"
ISSUED_DIR = "발급"


# ---------------------------------------------------------------- 위치
def documents_dir() -> Path:
    """Windows '문서' 폴더 (OneDrive로 옮겨진 경우 포함) — 패널과 같은 함수."""
    from demo.paths import documents_dir as _documents_dir

    return _documents_dir()


def default_data_dir() -> Path:
    from demo.paths import nestkit_folder

    return nestkit_folder("NestKit 라이선스 관리")


# ---------------------------------------------------------------- 서명 키
def load_signing_key(path, public_hex: str | None = None) -> bytes:
    """서명 키를 읽고, NestKit에 들어 있는 공개 키와 짝이 맞는지 확인한다."""
    if public_hex is None:
        from nestlicense.keys import PUBLIC_KEY_HEX as public_hex
    try:
        secret = bytes.fromhex(Path(path).read_text(encoding="ascii").strip())
    except (OSError, ValueError, UnicodeDecodeError):
        raise ValueError(f"서명 키 파일을 읽지 못했습니다: {path}") from None
    if len(secret) != 32:
        raise ValueError(f"서명 키 파일 형식이 아닙니다: {path}")
    if ed25519.public_key(secret).hex() != public_hex:
        raise ValueError("NestKit과 맞지 않는 서명 키입니다. 이 키로 만든 활성화 파일은 NestKit이 받지 않습니다.")
    return secret


# ---------------------------------------------------------------- PC_Info.txt
def read_pc_info_txt(path) -> tuple[str, str]:
    """PC_Info_Request.bat 이 만든 PC_Info.txt 에서 (요청 코드, 컴퓨터 이름)."""
    try:
        text = Path(path).read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        text = Path(path).read_text(encoding="cp949", errors="replace")
    for line in text.splitlines():
        code, _, name = line.partition(":")
        info = parse_code(code)
        if info is None:
            continue
        if not is_readable(info):
            raise ValueError("PC 정보를 읽지 못한 요청 코드입니다. 그 PC에서 PC_Info_Request.bat 을 다시 실행해 달라고 하세요.")
        return code.strip(), name.strip()
    raise ValueError(f"라이선스 요청 코드를 찾지 못했습니다: {Path(path).name}")


def import_pc_info(db: AdminDB, company_id: int, path) -> tuple[int, str]:
    code, computer = read_pc_info_txt(path)
    return db.add_pc(company_id, code, computer)


# ---------------------------------------------------------------- 발급
def safe_name(text: str) -> str:
    out = re.sub(r'[\\/:*?"<>|\s]+', "_", str(text)).strip("._")
    return out[:60] or "이름없음"


def issue_access(db: AdminDB, secret: bytes, pc_id: int, start: str, expires: str, out_root) -> Path:
    """PC 전용 활성화 파일(.nkey)을 만들고 발급 기록을 남긴다. → <out_root>/<업체>/PC_Access_<업체>_<PC>_<만료일>.nkey"""
    start = check_date(start, "시작일")
    expires = check_date(expires, "만료일")
    if not start or not expires:
        raise ValueError("시작일과 만료일을 날짜로 입력하세요")
    if date.fromisoformat(expires) < date.fromisoformat(start):
        raise ValueError("만료일이 시작일보다 빠릅니다")
    pc = db.get_pc(pc_id)
    if pc is None:
        raise ValueError("PC를 찾지 못했습니다")
    info = parse_code(pc["code"])
    if info is None or not is_readable(info):
        raise ValueError("이 PC의 요청 코드가 올바르지 않습니다")
    doc = issue(secret, issued=start, expires=expires, pc=pc["code"], holder=pc["computer"] or None,
                company=pc["company"])
    folder = Path(out_root) / safe_name(pc["company"])
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"PC_Access_{safe_name(pc['company'])}_{safe_name(pc['computer'] or 'PC')}_{expires.replace('-', '')}.nkey"
    out.write_bytes(nkey.pack(doc, info))
    db.add_license(doc["payload"]["id"], pc["company_id"], pc_id, start, expires, str(out))
    return out


# ---------------------------------------------------------------- 활성화 확인
def confirm_activation(db: AdminDB, code: str) -> dict:
    """고객이 알려 준 활성화 확인 코드를 발급 기록과 맞춰 보고, 맞으면 활성화 날짜를 남긴다."""
    day = activation.code_date(code)
    if day is None:
        raise ValueError("활성화 확인 코드 형식이 아닙니다 (예: 261118-K7QF-M2XA)")
    norm = activation.normalize(code)
    for row in db.licenses_for_matching():
        if activation.confirm_code(row["license_id"], row["pc_code"], day) == norm:
            db.set_activated(row["id"], day.isoformat())
            row["activated"] = min(filter(None, (row["activated"], day.isoformat())))
            return row
    raise ValueError("이 코드와 맞는 발급 기록이 없습니다. 코드를 다시 확인하세요.")


# ---------------------------------------------------------------- 날짜
def suggest_expiry(start: str, current_expires: str | None, days: int, continue_from_current: bool = False) -> str:
    """빠른 기간 버튼: 시작일(또는 아직 남은 기존 만료일)부터 days 일."""
    base = date.fromisoformat(start)
    if continue_from_current and current_expires:
        cur = date.fromisoformat(current_expires)
        if cur > base:
            base = cur
    return (base + timedelta(days=days)).isoformat()


def days_left(expires: str | None, today: date | None = None) -> int | None:
    if not expires:
        return None
    return (date.fromisoformat(expires) - (today or date.today())).days

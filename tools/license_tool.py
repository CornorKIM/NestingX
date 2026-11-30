"""NestKit 라이선스 발급 도구 (판매자용 — 배포본에 들어가지 않는다).

판매 흐름
  1. 구매자에게 tools\\PC_Info_Request.bat 을 보낸다.
  2. 구매자가 NestKit을 쓸 PC에서 실행 → PC_Info.txt (라이선스 요청 코드 : 컴퓨터 이름)
  3. 판매자가 PC_Info.txt 로 PC_Access.nkey 를 만든다 (그 PC 전용, 사용 기간 포함):
       .venv\\Scripts\\python -X utf8 tools\\license_tool.py access --pc-file PC_Info.txt --days 365
       .venv\\Scripts\\python -X utf8 tools\\license_tool.py access --pc-file PC_Info.txt --until 2027-12-31 --out PC_Access.nkey
  4. 구매자가 PC_Access.nkey 를 더블클릭 → 설치된 NestKit에 라이선스 등록
  5. NestKit 사용. 기간 연장도 3~4를 다시 하면 된다.

그 밖에
  license_tool.py keygen
      서명 키를 만든다. 비밀 키: secrets\\nestkit_license.key (절대 배포·공유 금지, 따로 백업)
      공개 키: nestlicense\\keys.py (배포본에 들어감). 이미 있으면 덮어쓰지 않는다.
  license_tool.py issue --days 365 --out license.json [--pc-file PC_Info.txt]
      license.json 만 만든다. --pc-file 이 없으면 첫 실행한 PC에 자동 등록되는 라이선스(개발·시험용).
"""

from __future__ import annotations

import argparse
import json
import secrets
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from nestlicense import ed25519, nkey  # noqa: E402
from nestlicense.license import issue  # noqa: E402
from nestlicense.pcinfo import is_readable, parse_code  # noqa: E402

SECRET_PATH = ROOT / "secrets" / "nestkit_license.key"
KEYS_PY = ROOT / "nestlicense" / "keys.py"


def load_secret(path: Path = SECRET_PATH) -> bytes:
    try:
        return bytes.fromhex(Path(path).read_text(encoding="ascii").strip())
    except OSError as e:
        raise RuntimeError(f"서명 키가 없습니다: {path} — 먼저 'license_tool.py keygen'을 실행하세요") from e


def keygen(secret_path: Path = SECRET_PATH, keys_py: Path = KEYS_PY) -> str:
    if secret_path.exists():
        raise RuntimeError(f"이미 서명 키가 있습니다: {secret_path} (덮어쓰면 이전에 발급한 라이선스가 모두 무효가 됩니다)")
    secret = secrets.token_bytes(32)
    secret_path.parent.mkdir(parents=True, exist_ok=True)
    secret_path.write_text(secret.hex() + "\n", encoding="ascii")
    public = ed25519.public_key(secret).hex()
    keys_py.write_text(
        '"""라이선스 서명 검증용 공개 키 (tools/license_tool.py keygen 이 만든다)."""\n\n'
        f'PUBLIC_KEY_HEX = "{public}"\n', encoding="utf-8")
    return public


def pc_request_from_file(path: Path) -> tuple[str, str]:
    """PC_Info_Request.bat 이 만든 PC_Info.txt 에서 (요청 코드, 컴퓨터 이름)을 읽는다."""
    for line in Path(path).read_text(encoding="utf-8-sig").splitlines():
        code, _, name = line.partition(":")
        info = parse_code(code)
        if info is None:
            continue
        if not is_readable(info):
            raise RuntimeError(f"{path}: PC 정보를 읽지 못한 코드입니다. 그 PC에서 PC_Info_Request.bat 을 다시 실행해 보세요.")
        return code.strip(), name.strip()
    raise RuntimeError(f"{path} 에서 라이선스 요청 코드를 찾지 못했습니다")


def make_license(days: int | None = None, until: str | None = None, pc: str | None = None,
                 holder: str | None = None, secret: bytes | None = None, today: date | None = None,
                 company: str | None = None, start: str | None = None) -> dict:
    """start: 사용 시작일 (기본 오늘). days 는 시작일부터 센다."""
    begin = date.fromisoformat(start) if start else (today or date.today())
    if until:
        expires = date.fromisoformat(until)
    else:
        expires = begin + timedelta(days=365 if days is None else days)
    return issue(secret or load_secret(), issued=begin.isoformat(), expires=expires.isoformat(),
                 pc=pc, holder=holder, company=company)


def write_access_file(doc: dict, pc_info: dict, out: Path) -> Path:
    """그 PC 전용 활성화 파일(.nkey)을 만든다. 구매자는 더블클릭하거나 NestKit 패널에서 등록한다."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(nkey.pack(doc, pc_info))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="NestKit 라이선스 발급")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("keygen", help="서명 키 만들기")
    a = sub.add_parser("access", help="PC_Info.txt → PC_Access.nkey (구매자에게 보낼 활성화 파일)")
    a.add_argument("--pc-file", required=True, help="구매자가 보낸 PC_Info.txt")
    a.add_argument("--days", type=int, help="오늘부터 N일 (기본 365)")
    a.add_argument("--until", help="만료일 YYYY-MM-DD")
    a.add_argument("--company", help="업체명")
    a.add_argument("--out", default="PC_Access.nkey")
    p = sub.add_parser("issue", help="license.json 만 만들기")
    p.add_argument("--days", type=int)
    p.add_argument("--until")
    p.add_argument("--pc-file")
    p.add_argument("--out", required=True)
    args = ap.parse_args()
    if args.cmd == "keygen":
        print("공개 키:", keygen())
        print(f"비밀 키: {SECRET_PATH}  ← 배포·공유 금지, 따로 백업하세요")
        return
    pc, holder = pc_request_from_file(Path(args.pc_file)) if args.pc_file else (None, None)
    doc = make_license(days=args.days, until=args.until, pc=pc, holder=holder,
                       company=getattr(args, "company", None))
    pl = doc["payload"]
    if args.cmd == "access":
        write_access_file(doc, parse_code(pc), Path(args.out))
        print(f"발급: {args.out}  (대상 PC {holder or '-'}, {pl['issued']} ~ {pl['expires']})")
        return
    Path(args.out).write_text(json.dumps(doc, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"발급: {args.out}  ({pl['issued']} ~ {pl['expires']}, " +
          ("PC 지정" if pl["pc"] else "첫 실행 PC에 자동 등록") + ")")


if __name__ == "__main__":
    main()

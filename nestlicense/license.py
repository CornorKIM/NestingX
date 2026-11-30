"""기간제 + PC 귀속 라이선스.

license.nkey  판매자가 서명한 사용 기간(시작일~만료일)을 그 PC 전용으로 암호화한 활성화 파일 (nkey.py).
              구매자가 .nkey 를 더블클릭하면 pending.nkey 로 복사되고, 다음 검사 때 확인 후 license.nkey 가 된다.
license.json  예전 형식(PC_Access.bat 이 만든 것). license.nkey 가 없을 때만 읽는다.
등록 기록     첫 실행 때 이 PC의 정보를 자동으로 새겨 둔다(파일 + 레지스트리 두 곳).
              이후 실행에서 PC가 다르면 차단. 마지막 사용 시각도 적어 두어 날짜 되돌리기를 막는다.
license.json 의 pc 항목에 PC 코드가 들어 있으면(판매자가 특정 PC용으로 발급) 그 PC에서만 동작한다.

한계: 검사는 사용자 PC에서 돌기 때문에 코드를 고치면 우회할 수 있다. 일반적인 복사·공유를 막는 용도다.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import threading
import uuid
from datetime import date, datetime, timedelta
from pathlib import Path

from . import activation, ed25519, nkey
from .pcinfo import is_readable, matches, parse_code, read_pc_info

PRODUCT = "NestKit"
CLOCK_TOLERANCE = timedelta(hours=24)   # 이만큼까지는 시계가 뒤로 가도 봐준다 (시간대 변경 등)
SAVE_INTERVAL = timedelta(minutes=10)   # 마지막 사용 시각을 다시 적는 최소 간격
_REG_PATH = r"Software\NestKit\License"

MESSAGES = {
    "ok": "",
    "missing": "라이선스가 등록되지 않았습니다. 판매처에서 받은 활성화 파일(.nkey)을 실행하세요.",
    "invalid": "라이선스 파일이 올바르지 않습니다.",
    "pc_unreadable": "이 PC의 정보를 읽지 못해 라이선스를 확인할 수 없습니다.",
    "pc_mismatch": "이 PC용 라이선스가 아닙니다. 이 PC에서 PC_Info_Request를 실행해 새로 요청하세요.",
    "clock": "PC 날짜가 올바르지 않습니다. 날짜를 맞춘 뒤 다시 실행하세요.",
    "expired": "사용 기간이 끝났습니다 (만료일 {expires}).",
    "not_started": "사용 시작일({issued}) 전입니다.",
}


def _canonical(payload: dict) -> bytes:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def issue(secret: bytes, issued: str, expires: str, pc: str | None = None,
          holder: str | None = None, license_id: str | None = None, company: str | None = None) -> dict:
    """서명된 라이선스 문서를 만든다 (판매자 쪽).

    issued: 사용 시작일, expires: 만료일 (YYYY-MM-DD, 그날까지 사용 가능)
    holder: 컴퓨터 이름, company: 업체명 (NestKit 기간 바에 표시)
    """
    date.fromisoformat(issued)
    if date.fromisoformat(expires) < date.fromisoformat(issued):
        raise ValueError("만료일이 발급일보다 빠릅니다")
    if pc is not None and parse_code(pc) is None:
        raise ValueError("PC 코드 형식이 올바르지 않습니다")
    payload = {"v": 1, "product": PRODUCT, "id": license_id or uuid.uuid4().hex,
               "issued": issued, "expires": expires, "pc": pc, "holder": holder}
    if company:
        payload["company"] = company
    return {"payload": payload, "sig": ed25519.sign(secret, _canonical(payload)).hex()}


# ---------------------------------------------------------------- 등록 기록 저장소
class FileStore:
    def __init__(self, path) -> None:
        self.path = Path(path)

    def load(self, license_id: str) -> dict | None:
        try:
            rec = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return rec if isinstance(rec, dict) and rec.get("id") == license_id else None

    def save(self, license_id: str, record: dict) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(record), encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError:
            pass


class RegistryStore:
    """HKCU\\Software\\NestKit\\License — 값 이름이 라이선스 번호."""

    def load(self, license_id: str) -> dict | None:
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _REG_PATH) as k:
                rec = json.loads(winreg.QueryValueEx(k, license_id)[0])
        except (ImportError, OSError, ValueError, TypeError):
            return None
        return rec if isinstance(rec, dict) and rec.get("id") == license_id else None

    def save(self, license_id: str, record: dict) -> None:
        try:
            import winreg

            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, _REG_PATH) as k:
                winreg.SetValueEx(k, license_id, 0, winreg.REG_SZ, json.dumps(record))
        except (ImportError, OSError):
            pass


# ---------------------------------------------------------------- 검사
class LicenseManager:
    def __init__(self, license_path, stores, pc_reader=read_pc_info, now=datetime.now,
                 public_key: bytes | None = None, nkey_path=None, pending_path=None) -> None:
        if public_key is None:
            from .keys import PUBLIC_KEY_HEX

            public_key = bytes.fromhex(PUBLIC_KEY_HEX)
        self.license_path = Path(license_path)
        self.nkey_path = Path(nkey_path) if nkey_path else self.license_path.with_name("license.nkey")
        self.pending_path = Path(pending_path) if pending_path else self.license_path.with_name("pending.nkey")
        self._notice = ""
        self.stores = list(stores)
        self.pc_reader = pc_reader
        self.now = now
        self.public_key = public_key
        self._lock = threading.Lock()
        self._pc: dict | None = None
        self._verified: tuple[bytes, dict, str] | None = None  # (파일 원문, payload, sig)

    def status(self) -> dict:
        with self._lock:
            self._take_pending()
            out = self._evaluate()
            if self._notice:
                out["notice"], self._notice = self._notice, ""
            return out

    def register(self, blob: bytes) -> dict:
        """활성화 파일(.nkey)을 확인하고 등록한다. 이 PC용이 아니거나 위조면 기존 라이선스를 건드리지 않는다."""
        with self._lock:
            return self._register(blob)

    # -- 등록 --------------------------------------------------------------
    def _read_pc(self) -> dict:
        if self._pc is None or not is_readable(self._pc):
            self._pc = self.pc_reader()
        return self._pc

    def _register(self, blob: bytes) -> dict:
        pc = self._read_pc()
        if not is_readable(pc):
            return self._result("pc_unreadable")
        doc = nkey.unpack(blob, pc)
        if doc is None:
            return self._result("pc_mismatch")
        checked = self._verify_doc(doc)
        if isinstance(checked, str):
            return self._result(checked)
        payload, _ = checked
        if not payload.get("pc") or not matches(pc, parse_code(payload["pc"])):
            return self._result("pc_mismatch", payload)
        tmp = self.nkey_path.with_suffix(".tmp")
        tmp.write_bytes(blob)
        os.replace(tmp, self.nkey_path)
        try:
            self.license_path.unlink()  # 예전 형식은 정리
        except OSError:
            pass
        self._verified = None
        return self._evaluate()

    def _take_pending(self) -> None:
        """더블클릭으로 들어온 pending.nkey 를 한 번 처리하고 지운다."""
        try:
            blob = self.pending_path.read_bytes()
        except OSError:
            return
        st = self._register(blob)
        try:
            self.pending_path.unlink()
        except OSError:
            pass
        if st["ok"]:
            who = f"{st['company']} · " if st.get("company") else ""
            self._notice = (f"라이선스를 등록했습니다 ({who}{st['issued']} ~ {st['expires']}) · "
                            f"활성화 확인 코드 {st.get('confirm_code')} — 판매처에 알려 주세요")
        else:
            self._notice = "활성화 파일을 등록하지 못했습니다: " + st["message"]

    # -- 내부 --------------------------------------------------------------
    def _result(self, reason: str, payload: dict | None = None, today: date | None = None) -> dict:
        out = {"enabled": True, "ok": reason == "ok", "reason": reason, "company": None, "holder": None,
               "issued": None, "expires": None, "days_left": None, "total_days": None, "confirm_code": None}
        if payload:
            issued, expires = date.fromisoformat(payload["issued"]), date.fromisoformat(payload["expires"])
            out.update(issued=payload["issued"], expires=payload["expires"],
                       total_days=(expires - issued).days,
                       company=payload.get("company"), holder=payload.get("holder"))
            if today is not None:
                out["days_left"] = (expires - today).days
        out["message"] = MESSAGES[reason].format(expires=out["expires"], issued=out["issued"])
        return out

    def _load_license(self) -> tuple[dict, str] | str:
        try:
            raw = self.nkey_path.read_bytes()
            is_nkey = True
        except OSError:
            try:
                raw = self.license_path.read_bytes()
                is_nkey = False
            except OSError:
                return "missing"
        if self._verified and self._verified[0] == raw:
            return self._verified[1], self._verified[2]
        if is_nkey:
            pc = self._read_pc()
            if not is_readable(pc):
                return "pc_unreadable"
            doc = nkey.unpack(raw, pc)
            if doc is None:
                return "pc_mismatch"
        else:
            try:
                doc = json.loads(raw.decode("utf-8-sig"))
            except ValueError:
                return "invalid"
        checked = self._verify_doc(doc)
        if isinstance(checked, str):
            return checked
        self._verified = (raw, checked[0], checked[1])
        return checked

    def _verify_doc(self, doc) -> tuple[dict, str] | str:
        try:
            payload, sig = doc["payload"], doc["sig"]
            good = (payload["product"] == PRODUCT and isinstance(payload["id"], str)
                    and ed25519.verify(self.public_key, _canonical(payload), bytes.fromhex(sig)))
            date.fromisoformat(payload["issued"])
            date.fromisoformat(payload["expires"])
            if payload.get("pc") is not None and parse_code(payload["pc"]) is None:
                good = False
        except (ValueError, KeyError, TypeError, AttributeError):
            return "invalid"
        if not good:
            return "invalid"
        return payload, sig

    @staticmethod
    def _mac(sig: str, record: dict) -> str:
        key = hashlib.sha256(b"NestKit binding v1|" + sig.encode("ascii")).digest()
        body = {k: record.get(k) for k in ("id", "pc", "first", "last")}
        return hmac.new(key, _canonical(body), hashlib.sha256).hexdigest()

    def _load_records(self, license_id: str, sig: str) -> list[dict | None]:
        out: list[dict | None] = []
        for store in self.stores:
            rec = store.load(license_id)
            try:
                valid = (rec is not None and isinstance(rec.get("pc"), dict)
                         and hmac.compare_digest(str(rec.get("mac")), self._mac(sig, rec))
                         and datetime.fromisoformat(rec["first"]) and datetime.fromisoformat(rec["last"]))
            except (ValueError, KeyError, TypeError):
                valid = False
            out.append(rec if valid else None)
        return out

    def _evaluate(self) -> dict:
        loaded = self._load_license()
        if isinstance(loaded, str):
            return self._result(loaded)
        payload, sig = loaded
        now = self.now()
        today = now.date()

        pc = self._read_pc()
        if not is_readable(pc):
            return self._result("pc_unreadable", payload, today)

        records = self._load_records(payload["id"], sig)
        found = [r for r in records if r is not None]
        if found:
            record = {"id": payload["id"], "pc": found[0]["pc"],
                      "first": min(r["first"] for r in found), "last": max(r["last"] for r in found)}
            dirty = any(r is None for r in records)
        else:  # 첫 실행 — 이 PC를 새긴다
            stamp = now.isoformat(timespec="seconds")
            record = {"id": payload["id"], "pc": pc, "first": stamp, "last": stamp}
            dirty = True

        target = parse_code(payload["pc"]) if payload.get("pc") else record["pc"]
        if not matches(pc, target):
            return self._result("pc_mismatch", payload, today)

        last = datetime.fromisoformat(record["last"])
        issued = date.fromisoformat(payload["issued"])
        clock_ok = now >= last - CLOCK_TOLERANCE
        if clock_ok and now - last >= SAVE_INTERVAL:
            record["last"] = now.isoformat(timespec="seconds")
            dirty = True
        if dirty:
            record["mac"] = self._mac(sig, record)
            for store in self.stores:
                store.save(payload["id"], record)
        # 이 PC에서 처음 동작한 날로 만든 활성화 확인 코드 (고객이 판매자에게 알려 줌)
        code = activation.confirm_code(payload["id"], payload.get("pc") or "",
                                       datetime.fromisoformat(record["first"]).date())

        def done(reason: str) -> dict:
            out = self._result(reason, payload, today)
            out["confirm_code"] = code
            return out

        if not clock_ok:
            return done("clock")
        if today < issued:
            return done("not_started")
        if today > date.fromisoformat(payload["expires"]):
            return done("expired")
        return done("ok")


def app_root() -> Path:
    """license.json 을 두는 폴더: 설치본은 애드인 폴더(<애드인>/app/nestlicense), 개발 중에는 저장소 루트."""
    here = Path(__file__).resolve().parent.parent
    return here.parent if here.name == "app" else here


def default_manager(root=None) -> LicenseManager:
    root = Path(root) if root else app_root()
    return LicenseManager(root / "license.json", [FileStore(root / "binding.dat"), RegistryStore()])

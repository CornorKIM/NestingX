"""PC 고유 정보 → PC 코드. Windows 전용.

읽는 값 4가지: Windows 고유번호(MachineGuid), 메인보드 UUID, 메인보드 시리얼, CPU ID.
원문은 어디에도 남기지 않고 항목별 해시 앞 12자리만 쓴다. tools/PC_Info_Request.bat 과 같은 값을 낸다
(해시·코드 규칙을 바꾸면 그 파일도 같이 바꿀 것 — tests/test_license.py 가 둘을 비교한다).
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import os
import subprocess

KEYS = ("guid", "uuid", "serial", "cpu")
# CPU ID는 같은 모델이면 값이 같아서 가중치를 낮게 둔다.
WEIGHTS = {"guid": 2, "uuid": 2, "serial": 2, "cpu": 1}
CODE_VERSION = 1
_EMPTY = "0" * 12
# 제조사가 채우지 않은 자리표시 값 — 여러 PC에서 똑같이 나오므로 '못 읽음'으로 친다.
GENERIC = frozenset({
    "", "DEFAULT STRING", "TO BE FILLED BY O.E.M.", "NONE", "N/A", "NOT SPECIFIED", "NOT APPLICABLE",
    "SYSTEM SERIAL NUMBER", "BASE BOARD SERIAL NUMBER", "0",
    "FFFFFFFF-FFFF-FFFF-FFFF-FFFFFFFFFFFF", "00000000-0000-0000-0000-000000000000",
})


def hash_value(key: str, value: str | None) -> str:
    v = (value or "").strip().upper()
    if v in GENERIC:
        return ""
    return hashlib.sha256(f"NestKit|{key}|{v}".encode("utf-8")).hexdigest()[:12]


def pc_code(info: dict) -> str:
    """라이선스 요청 코드 (36자 한 줄). 안쪽: 버전 1바이트 + 항목 4개×6바이트 + 검사값 2바이트.

    항목을 따로 담는 이유: 하나로 뭉치면 Windows 재설치처럼 일부만 바뀌어도 전혀 다른 코드가 된다.
    """
    body = bytes([CODE_VERSION]) + b"".join(bytes.fromhex(info.get(k) or _EMPTY) for k in KEYS)
    return base64.b64encode(body + hashlib.sha256(body).digest()[:2]).decode("ascii")


def parse_code(code: str) -> dict | None:
    try:
        raw = base64.b64decode(str(code).strip(), validate=True)
    except (ValueError, binascii.Error):
        return None
    if len(raw) != 27 or raw[0] != CODE_VERSION or hashlib.sha256(raw[:25]).digest()[:2] != raw[25:]:
        return None
    out = {}
    for i, key in enumerate(KEYS):
        part = raw[1 + 6 * i: 7 + 6 * i].hex()
        out[key] = "" if part == _EMPTY else part
    return out


def is_readable(info: dict) -> bool:
    return any(info.get(k) for k in ("guid", "uuid", "serial"))


def matches(current: dict, target: dict) -> bool:
    """current(지금 PC)가 target(등록된 PC)과 같은 PC인가.

    양쪽 다 읽힌 항목만 비교한다. 일치 가중치가 불일치보다 커야 하고, CPU ID 하나만 맞는 것은 인정하지 않는다.
    → Windows 재설치(고유번호만 바뀜)는 통과, 메인보드 교체나 다른 PC는 차단.
    """
    same = diff = 0
    for key in KEYS:
        a, b = current.get(key) or "", target.get(key) or ""
        if not a or not b:
            continue
        if a == b:
            same += WEIGHTS[key]
        else:
            diff += WEIGHTS[key]
    return same >= 2 and same > diff


def _machine_guid() -> str:
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Cryptography",
                            0, winreg.KEY_READ | winreg.KEY_WOW64_64KEY) as k:
            return str(winreg.QueryValueEx(k, "MachineGuid")[0])
    except (ImportError, OSError):
        return ""


_PS_SCRIPT = (
    "$ErrorActionPreference='SilentlyContinue';"
    "'U='+(Get-CimInstance Win32_ComputerSystemProduct | Select-Object -First 1).UUID;"
    "'S='+(Get-CimInstance Win32_BaseBoard | Select-Object -First 1).SerialNumber;"
    "'C='+(Get-CimInstance Win32_Processor | Select-Object -First 1).ProcessorId"
)


def _hardware_ids() -> dict:
    exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                       "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    try:
        out = subprocess.run(
            [exe, "-NoProfile", "-NonInteractive", "-Command", _PS_SCRIPT],
            capture_output=True, text=True, timeout=40, stdin=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    found = {}
    for line in out.splitlines():
        tag, sep, value = line.partition("=")
        if sep and tag in ("U", "S", "C"):
            found[tag] = value
    return found


def read_pc_info() -> dict:
    """이 PC의 항목별 해시. 못 읽은 항목은 빈 문자열. PowerShell을 한 번 띄우므로 1~2초 걸린다."""
    hw = _hardware_ids()
    return {
        "guid": hash_value("guid", _machine_guid()),
        "uuid": hash_value("uuid", hw.get("U")),
        "serial": hash_value("serial", hw.get("S")),
        "cpu": hash_value("cpu", hw.get("C")),
    }

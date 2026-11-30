"""바탕 화면에 'NestKit 관리' 폴더 — NestKit 관련 파일·폴더 바로가기와 자주 하는 작업 실행 파일을 모은다.

바로가기와 실행 파일(.cmd)만 만든다 (서명 키 같은 파일 자체는 복사하지 않는다).
실행: .venv\\Scripts\\python tools\\make_hub.py   (다시 실행하면 새로 만든다)
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

HUB_NAME = "NestKit 관리"


def desktop_dir() -> Path:
    """탐색기의 바탕 화면 (OneDrive로 옮겨진 경우 포함)."""
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", "[Environment]::GetFolderPath('Desktop')"],
                             capture_output=True, text=True, timeout=30,
                             creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.strip()
        if out and Path(out).is_dir():
            return Path(out)
    except (OSError, subprocess.SubprocessError):
        pass
    return Path.home() / "Desktop"


def editor() -> str:
    """index.html 을 열 편집기: VS Code가 있으면 VS Code, 없으면 메모장."""
    code = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Microsoft VS Code" / "Code.exe"
    return str(code) if code.is_file() else "notepad.exe"


def plan() -> tuple[list[tuple], list[tuple]]:
    """(바로가기 [(이름, 대상, 인수, 설명)], 실행 파일 [(이름, 본문)])."""
    from demo.jobs import default_jobs_dir
    from demo.server import default_export_dir, default_settings_path
    from nestadmin.service import default_data_dir
    from nestadmin.share import FILE_NAME, default_share_dir

    addin = Path(os.environ.get("APPDATA", "")) / "Autodesk" / "Autodesk Fusion 360" / "API" / "AddIns" / "NestKit"
    py = ROOT / ".venv" / "Scripts" / "python.exe"
    links = [
        ("01 화면 고치기 (index.html)", editor(), f'"{ROOT / "demo" / "index.html"}"',
         "패널 화면의 원본 — 고친 뒤 '02 이 PC에 설치하기'"),
        ("04 구매자 전달 폴더", str(ROOT / "dist" / "구매자 전달"), "", "고객에게 보낼 설치 파일 + PC_Info_Request.bat"),
        ("05 라이선스 관리 프로그램", str(ROOT / "dist" / "admin" / "NestKit_License_Manager.exe"), "",
         "업체·PC 등록, 활성화 파일(.nkey) 발급"),
        ("06 라이선스 데이터·발급한 활성화 파일", str(default_data_dir()), "",
         "licenses.db, 서명 키, 발급\\<업체>\\*.nkey — 남에게 주지 말 것"),
        ("07 발급 현황 엑셀", str(default_share_dir() / FILE_NAME), "", "보기 전용 공유용 (자동 저장)"),
        ("08 PC_Info_Request.bat 원본 (메모장)", "notepad.exe", f'"{ROOT / "tools" / "PC_Info_Request.bat"}"',
         "고객 PC 정보 추출 파일의 원본"),
        ("09 설치된 NestKit (애드인 폴더)", str(addin), "", "Fusion이 읽는 설치본 — 직접 고치면 다음 설치 때 덮어씀"),
        ("10 NestKit 로그", "notepad.exe", f'"{addin / "nestkit.log"}"', "오류가 나면 마지막 부분을 확인"),
        ("11 작업 파일 폴더", str(default_jobs_dir()), "", "저장한 작업(.nestkit)"),
        ("12 DXF 내보내기 폴더", str(default_export_dir()), "", "원판별 DXF"),
        ("13 사용자 설정 폴더", str(default_settings_path().parent), "", "settings.json (원판·가공 값 기억)"),
        ("14 문서 (명세·개요·보고서)", str(ROOT / "docs"), "", "기능 명세, 개요, 작업 보고"),
        ("15 소스 폴더 (전체)", str(ROOT), "", "프로그램 원본 전체"),
    ]
    head = f'@echo off\r\nchcp 65001 >nul\r\ncd /d "{ROOT}"\r\n'
    scripts = [
        ("02 이 PC에 설치하기 (수정 반영).cmd",
         head + f'"{py}" tools\\build_addin.py --install\r\n'
         "echo.\r\necho Fusion에서 NestKit 중지 후 실행, 또는 Fusion을 다시 켜면 반영됩니다.\r\npause\r\n"),
        ("03 고객용 배포 파일 만들기.cmd",
         head + f'"{py}" tools\\release_customer.py\r\n'
         'if not errorlevel 1 explorer "dist\\구매자 전달"\r\npause\r\n'),
        ("16 라이선스 관리 프로그램 다시 만들기.cmd",
         head + f'"{py}" -X utf8 tools\\build_admin.py\r\npause\r\n'),
    ]
    return links, scripts


GUIDE = """NestKit 관리 — 바로가기 모음
(이 폴더는 tools\\make_hub.py 로 다시 만들 수 있습니다)

[자주 하는 일]
01  화면 문구·모양 고치기 — 원본 index.html 을 엽니다.
02  고친 내용을 이 PC의 Fusion에 설치합니다. (Fusion에서 NestKit 중지→실행 또는 Fusion 재시작)
03  고객용 설치 파일을 새로 만들고 '구매자 전달' 폴더를 최신으로 맞춥니다 (예전 버전은 지움).

[판매·라이선스]
04  구매자 전달 폴더 — 고객에게 보낼 NestKit_Setup_<버전>.exe + PC_Info_Request.bat
05  라이선스 관리 프로그램 — 고객이 보낸 PC_Info.txt 를 가져와 활성화 파일(.nkey) 발급
06  라이선스 데이터 — 발급 기록 DB, 서명 키, 발급한 .nkey 파일 (서명 키는 절대 남에게 주지 마세요)
07  발급 현황 엑셀 — 팀원에게 보기 전용으로 공유하는 파일
08  PC_Info_Request.bat 원본

[확인·문제 해결]
09  설치된 NestKit 폴더 (여기를 직접 고치면 다음 설치 때 덮어써집니다 — 01을 고치세요)
10  NestKit 로그
11  작업 파일 / 12 DXF 내보내기 / 13 사용자 설정
14  문서 / 15 소스 폴더 전체
16  라이선스 관리 프로그램 다시 만들기
"""


def _ps_quote(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def make(hub: Path | None = None) -> Path:
    hub = hub or desktop_dir() / HUB_NAME
    hub.mkdir(parents=True, exist_ok=True)
    for old in hub.glob("*"):
        if old.suffix.lower() in (".lnk", ".cmd") or old.name == "안내.txt":
            old.unlink()
    links, scripts = plan()
    for name, body in scripts:
        (hub / name).write_bytes(body.encode("utf-8"))
    (hub / "안내.txt").write_text(GUIDE.replace("\n", "\r\n"), encoding="utf-8-sig")
    for _, target, _, _ in links:  # 아직 없는 작업·내보내기 폴더는 만들어 둔다
        t = Path(target)
        if not t.suffix and not t.exists() and "NestKit" in t.name:
            t.mkdir(parents=True, exist_ok=True)
    lines = ["$sh = New-Object -ComObject WScript.Shell"]
    for name, target, args, desc in links:
        lines += [f"$l = $sh.CreateShortcut({_ps_quote(str(hub / (name + '.lnk')))})",
                  f"$l.TargetPath = {_ps_quote(target)}",
                  f"$l.Arguments = {_ps_quote(args)}",
                  f"$l.Description = {_ps_quote(desc)}",
                  f"$l.WorkingDirectory = {_ps_quote(str(ROOT))}",
                  "$l.Save()"]
    with tempfile.TemporaryDirectory() as tmp:
        ps1 = Path(tmp) / "hub.ps1"
        ps1.write_text("\r\n".join(lines), encoding="utf-8-sig")  # PowerShell 5.1은 BOM이 있어야 한글을 읽는다
        subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps1)],
                       check=True, capture_output=True, timeout=60,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return hub


if __name__ == "__main__":
    out = make()
    print("만듦:", out)
    for p in sorted(out.iterdir()):
        print("  ", p.name)

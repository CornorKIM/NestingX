"""NestKit Fusion 애드인 빌드·설치.

사용:
  .venv\\Scripts\\python tools\\build_addin.py            → dist\\NestKit 생성 (라이브러리 포함)
  .venv\\Scripts\\python tools\\build_addin.py --install  → 생성 후 Fusion AddIns 폴더로 복사

사용 기간(라이선스): 기본으로는 빌드에 넣지 않는다. 구매자가 활성화 파일(.nkey)로 등록한다
(tools\\license_tool.py 참고). --install 은 이미 설치된 라이선스(기간·PC 등록)를 그대로 둔다.
아래 옵션을 주면 license.json 을 빌드에 함께 넣는다 (개발·시험용). 서명 키는 secrets\\nestkit_license.key.
  --license-days N     오늘부터 N일
  --license-until 날짜 만료일 (YYYY-MM-DD, 그날까지 사용 가능)
  --pc-file 파일       PC_Info_Request.bat 이 만든 PC_Info.txt — 그 PC 전용으로 발급

라이브러리(lib)는 Fusion 내장 Python(3.14, Windows x64)용 바이너리 휠로 받는다.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist" / "NestKit"
ADDIN_SRC = ROOT / "fusion_addin"
PACKAGES = ("nestengine", "nestimport", "nestexport", "nestfusion", "nestlicense", "demo", "bench")
LICENSE_FILES = ("license.nkey", "license.json", "binding.dat", "pending.nkey")  # 사용 기간 파일과 PC 등록 기록
LIBS = ("pyclipper", "ezdxf", "svgelements")
FUSION_PYTHON = "3.14"
FUSION_PLATFORM = "win_amd64"
ADDIN_ID = json.loads((ADDIN_SRC / "NestKit.manifest").read_text(encoding="utf-8"))["id"]


def _is_ours(folder: Path) -> bool:
    manifest = folder / "NestKit.manifest"
    if not manifest.is_file():
        return False
    try:
        return json.loads(manifest.read_text(encoding="utf-8")).get("id") == ADDIN_ID
    except (OSError, json.JSONDecodeError):
        return False


def _clear(folder: Path) -> None:
    """우리 빌드 폴더이거나 빈 폴더만 지운다."""
    if not folder.exists():
        return
    if not (_is_ours(folder) or not any(folder.iterdir())):
        raise RuntimeError(f"{folder} 는 NestKit 빌드 폴더가 아니라서 지우지 않습니다")
    shutil.rmtree(folder)


def add_license_args(ap: argparse.ArgumentParser) -> None:
    ap.add_argument("--license-days", type=int, help="라이선스를 빌드에 넣기: 오늘부터 N일")
    ap.add_argument("--license-until", help="라이선스를 빌드에 넣기: 만료일 YYYY-MM-DD")
    ap.add_argument("--pc-file", help="라이선스를 빌드에 넣기: 그 PC 전용 (PC_Info.txt)")


def license_requested(args) -> bool:
    return args.license_days is not None or bool(args.license_until) or bool(args.pc_file)


def license_from_args(args) -> dict | None:
    """옵션이 있으면 서명된 라이선스, 없으면 None (구매자가 활성화 파일 .nkey 로 등록)."""
    if not license_requested(args):
        return None
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from tools.license_tool import make_license, pc_request_from_file

    pc, holder = pc_request_from_file(Path(args.pc_file)) if args.pc_file else (None, None)
    return make_license(days=args.license_days, until=args.license_until, pc=pc, holder=holder)


def describe_license(doc: dict | None) -> str:
    if doc is None:
        return "넣지 않음 — 활성화 파일(.nkey)로 등록"
    pl = doc["payload"]
    return f"{pl['issued']} ~ {pl['expires']}, " + ("지정된 PC 전용" if pl["pc"] else "첫 실행 PC에 자동 등록")


def build(out: Path = DIST, with_lib: bool = True, run_on_startup: bool = False,
          license_doc: dict | None = None) -> Path:
    """run_on_startup=True: Fusion을 켤 때 NestKit이 자동 시작 (배포용 설치 프로그램 빌드).

    license_doc: 서명된 라이선스(tools/license_tool.make_license). 없으면 license.json 없이 만든다
    (그 상태로는 실행이 막히므로, 설치된 라이선스를 유지하는 갱신 설치에서만 쓴다).
    """
    out = Path(out)
    _clear(out)
    out.mkdir(parents=True)
    shutil.copy2(ADDIN_SRC / "NestKit.py", out / "NestKit.py")
    shutil.copy2(ADDIN_SRC / "register_license.cmd", out / "register_license.cmd")  # .nkey 더블클릭 등록
    if (ADDIN_SRC / "resources").is_dir():  # 툴바 아이콘
        shutil.copytree(ADDIN_SRC / "resources", out / "resources")
    manifest = json.loads((ADDIN_SRC / "NestKit.manifest").read_text(encoding="utf-8"))
    manifest["runOnStartup"] = run_on_startup
    (out / "NestKit.manifest").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "results.md", "samples")  # 샘플 도면은 개발용
    for pkg in PACKAGES:
        shutil.copytree(ROOT / pkg, out / "app" / pkg, ignore=ignore)
    if with_lib:
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "--quiet", "--disable-pip-version-check",
             "--target", str(out / "lib"), "--only-binary=:all:", "--implementation", "cp",
             "--python-version", FUSION_PYTHON, "--platform", FUSION_PLATFORM, *LIBS],
            check=True,
        )
        for cache in (out / "lib").rglob("__pycache__"):
            shutil.rmtree(cache, ignore_errors=True)
    if license_doc is not None:
        (out / "license.json").write_text(json.dumps(license_doc, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "BUILD_INFO.txt").write_text(
        f"built {datetime.now():%Y-%m-%d %H:%M}\nfusion python {FUSION_PYTHON} {FUSION_PLATFORM}\n"
        f"lib {'included' if with_lib else 'NOT included'}\n", encoding="utf-8")
    return out


def default_addins_dir() -> Path:
    return Path(os.environ["APPDATA"]) / "Autodesk" / "Autodesk Fusion 360" / "API" / "AddIns"


def _lib_signature(lib: Path) -> set[str]:
    return {p.name for p in lib.glob("*.dist-info")} if lib.is_dir() else set()


def install(built: Path, addins_dir: Path | None = None, name: str = "NestKit",
            keep_license: bool = False) -> Path:
    """설치. 이미 설치돼 있고 라이브러리 구성이 같으면 lib는 그대로 두고 코드만 바꾼다.

    Fusion이 NestKit을 실행 중이면 lib 안의 .pyd(pyclipper, numpy 등)가 잠겨 지울 수 없기 때문.
    로그(nestkit.log)도 보존한다. keep_license=True 면 설치된 사용 기간·PC 등록도 그대로 둔다.
    """
    built = Path(built)
    addins_dir = Path(addins_dir or default_addins_dir())
    dest = addins_dir / name
    if not dest.exists():
        addins_dir.mkdir(parents=True, exist_ok=True)
        shutil.copytree(built, dest)
        return dest
    if not _is_ours(dest):
        raise RuntimeError(f"{dest} 에 다른 애드인이 있어 덮어쓰지 않습니다")

    # 설치 프로그램으로 켠 자동 시작을 개발용 갱신이 끄지 않게 기억해 둔다.
    old_startup = json.loads((dest / "NestKit.manifest").read_text(encoding="utf-8")).get("runOnStartup")
    keep = {"nestkit.log"}
    if keep_license:
        keep.update(LICENSE_FILES)
    # 설치 프로그램의 제거 도구(unins000.exe/.dat)는 지우면 "앱 제거"가 깨진다.
    keep.update(p.name for p in dest.glob("unins*"))
    if (built / "lib").is_dir() and _lib_signature(dest / "lib") == _lib_signature(built / "lib"):
        keep.add("lib")
    try:
        for child in dest.iterdir():
            if child.name in keep:
                continue
            shutil.rmtree(child) if child.is_dir() else child.unlink()
        for child in built.iterdir():
            if child.name in keep:
                continue
            target = dest / child.name
            shutil.copytree(child, target) if child.is_dir() else shutil.copy2(child, target)
    except PermissionError as e:
        raise RuntimeError(
            "파일이 사용 중이라 설치하지 못했습니다. Fusion에서 NestKit을 중지하거나 "
            f"Fusion을 종료한 뒤 다시 설치하세요. ({e.filename})") from e
    if old_startup:  # 켜져 있던 자동 시작은 끄지 않는다 (새 빌드가 켜면 그대로 켜짐)
        manifest_path = dest / "NestKit.manifest"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["runOnStartup"] = True
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return dest


def register_nkey_association(dest: Path) -> None:
    """.nkey 더블클릭 → register_license.cmd (설치 프로그램 [Registry] 와 같은 내용, 개발 설치용)."""
    import winreg

    cmd = f'"{Path(dest) / "register_license.cmd"}" "%1"'
    for sub, value in ((r"Software\Classes\.nkey", "NestKit.License"),
                       (r"Software\Classes\NestKit.License", "NestKit 라이선스 활성화 파일"),
                       (r"Software\Classes\NestKit.License\shell\open\command", cmd)):
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, sub) as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, value)


def main() -> None:
    ap = argparse.ArgumentParser(description="NestKit Fusion 애드인 빌드")
    ap.add_argument("--install", action="store_true", help="Fusion AddIns 폴더로 복사")
    ap.add_argument("--no-lib", action="store_true", help="라이브러리 내려받기 생략")
    add_license_args(ap)
    args = ap.parse_args()
    doc = license_from_args(args)
    keep = doc is None  # 옵션이 없으면 설치된 라이선스(기간·PC 등록)를 건드리지 않는다
    # 이 PC에 바로 설치할 때도 고객 설치와 같이 Fusion을 켜면 자동 시작
    out = build(with_lib=not args.no_lib, license_doc=doc, run_on_startup=args.install)
    print(f"빌드 완료: {out}")
    print("라이선스: " + describe_license(doc))
    if args.install:
        dest = install(out, keep_license=keep)
        print(f"설치 완료: {dest}")
        register_nkey_association(dest)
        print(".nkey 파일 더블클릭 → NestKit 라이선스 등록 연결 완료")
        print("Fusion을 다시 켜면 자동 시작 — 디자인 > 솔리드 탭의 'NestKit' 버튼 (유틸리티 탭에도 있음)")
        print("지금 켜져 있는 Fusion에서는: 유틸리티 탭 > 추가 기능(Shift+S) > NestKit > 중지 → 실행")


if __name__ == "__main__":
    main()

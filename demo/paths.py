"""Windows 폴더 위치 — '문서'(OneDrive로 옮겨진 경우 포함)."""

from __future__ import annotations

import os
from pathlib import Path


def documents_dir() -> Path:
    """탐색기의 '문서' 폴더 (SHGetKnownFolderPath). OneDrive로 옮겨졌으면 그 위치."""
    if os.name == "nt":
        try:
            import ctypes
            from ctypes import wintypes

            class GUID(ctypes.Structure):
                _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD),
                            ("d", ctypes.c_ubyte * 8)]

            fid = GUID(0xFDD39AD0, 0x238F, 0x46AF, (ctypes.c_ubyte * 8)(0xAD, 0xB4, 0x6C, 0x85, 0x48, 0x03, 0x69, 0xC7))
            out = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(fid), 0, None, ctypes.byref(out)) == 0:
                path = Path(out.value)
                ctypes.windll.ole32.CoTaskMemFree(out)
                if path.is_dir():
                    return path
        except (OSError, AttributeError):
            pass
    docs = Path.home() / "Documents"
    return docs if docs.is_dir() else Path.home()


HOME_NAME = "NestKit"


def nestkit_folder(name: str) -> Path:
    """문서\\NestKit\\<name>. 예전처럼 문서 바로 아래에만 있으면 그 폴더를 그대로 쓴다."""
    docs = documents_dir()
    new, old = docs / HOME_NAME / name, docs / name
    return old if old.is_dir() and not new.exists() else new

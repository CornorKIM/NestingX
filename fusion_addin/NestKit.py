"""NestKit — Fusion 애드인 진입점. 실제 동작은 app/nestfusion/addin.py."""

import os
import sys
import traceback

import adsk.core

_DIR = os.path.dirname(os.path.abspath(__file__))
_OUR_PACKAGES = ("nestengine", "nestimport", "nestexport", "nestfusion", "demo", "bench")

for _p in (os.path.join(_DIR, "app"), os.path.join(_DIR, "lib")):
    if _p not in sys.path:
        sys.path.insert(0, _p)


def run(context):
    try:
        from nestfusion import addin

        addin.start(_DIR)
    except Exception:  # noqa: BLE001
        adsk.core.Application.get().userInterface.messageBox(
            "NestKit을 시작하지 못했습니다:\n\n" + traceback.format_exc())


def stop(context):
    try:
        from nestfusion import addin

        addin.stop()
    except Exception:  # noqa: BLE001
        adsk.core.Application.get().userInterface.messageBox(
            "NestKit 종료 중 오류:\n\n" + traceback.format_exc())
    finally:
        # 다시 실행할 때 새 코드를 읽도록 우리 모듈을 비운다 (Fusion 재시작 불필요)
        for name in list(sys.modules):
            if name.split(".")[0] in _OUR_PACKAGES:
                del sys.modules[name]

"""Fusion 애드인 수명주기 — 버튼·팔레트·로컬 서버·엔진 경로 설정. Fusion 안에서만 import."""

from __future__ import annotations

import logging
import os
import sys
import threading
import time

import adsk.core

from demo.server import make_server
from nestlicense.license import default_manager
from nestengine.worker import SubprocessEngine

from .bridge import FusionBridge, MainThreadRunner

CMD_ID = "NestKit_OpenPalette"
PALETTE_ID = "NestKit_Palette"
PALETTE_W, PALETTE_H = 1150, 780
PANEL_ID = "SolidScriptsAddinsPanel"   # 유틸리티 탭 > 추가 기능
# 디자인 작업공간 솔리드 탭에 'NestKit' 패널 — 유틸리티 탭에 들어가지 않고 한 번에 열기
WORKSPACE_ID = "FusionSolidEnvironment"
TAB_ID = "SolidTab"
OWN_PANEL_ID = "NestKit_Panel"
BASE_PORT = 8765

log = logging.getLogger("nestkit")
_state: dict = {}


def find_fusion_python() -> str:
    """엔진 작업 프로세스를 띄울 Fusion 내장 python 실행 파일."""
    candidates = [
        os.path.join(sys.prefix, "python.exe"),
        os.path.join(sys.prefix, "bin", "python3"),
        os.path.join(os.path.dirname(sys.executable), "Python", "python.exe"),
    ]
    if os.path.basename(sys.executable).lower().startswith("python"):
        candidates.insert(0, sys.executable)
    for c in candidates:
        if os.path.isfile(c):
            return c
    raise RuntimeError("Fusion 내장 Python 실행 파일을 찾지 못했습니다: " + ", ".join(candidates))


def _setup_logging(addin_dir: str) -> None:
    if any(getattr(h, "_nestkit", False) for h in log.handlers):
        return
    h = logging.FileHandler(os.path.join(addin_dir, "nestkit.log"), encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    h._nestkit = True  # type: ignore[attr-defined]
    log.addHandler(h)
    log.setLevel(logging.INFO)


def start(addin_dir: str) -> None:
    _setup_logging(addin_dir)
    app = adsk.core.Application.get()
    ui = app.userInterface

    python_exe = find_fusion_python()
    paths = [os.path.join(addin_dir, "app"), os.path.join(addin_dir, "lib")]
    license = default_manager(addin_dir)  # <애드인>/license.json + 등록 기록
    runner = MainThreadRunner(app)
    bridge = FusionBridge(app, runner)

    server = None
    for port in range(BASE_PORT, BASE_PORT + 10):
        try:
            server = make_server(port=port, fusion=bridge, license=license,
                                 engine_factory=lambda: SubprocessEngine(python_exe=python_exe, extra_paths=paths))
            break
        except OSError:
            continue
    if server is None:
        raise RuntimeError(f"포트 {BASE_PORT}~{BASE_PORT + 9}가 모두 사용 중입니다")
    thread = threading.Thread(target=server.serve_forever, name="NestKitServer", daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    log.info("시작: %s (엔진 python=%s)", url, python_exe)

    old = ui.commandDefinitions.itemById(CMD_ID)
    if old:
        old.deleteMe()
    icons = os.path.join(addin_dir, "resources", "NestKit")
    if os.path.isdir(icons):
        cmd_def = ui.commandDefinitions.addButtonDefinition(
            CMD_ID, "NestKit 네스팅", "트루셰이프 네스팅 패널을 엽니다", icons)
    else:
        cmd_def = ui.commandDefinitions.addButtonDefinition(
            CMD_ID, "NestKit 네스팅", "트루셰이프 네스팅 패널을 엽니다")
    on_created = _CommandCreated(url)
    cmd_def.commandCreated.add(on_created)
    panel = ui.allToolbarPanels.itemById(PANEL_ID)
    ctrl = panel.controls.itemById(CMD_ID) if panel else None
    if panel and not ctrl:
        ctrl = panel.controls.addCommand(cmd_def)
        ctrl.isPromoted = True
    try:  # 솔리드 탭의 NestKit 패널 (없는 버전·작업공간이면 유틸리티 탭 버튼만)
        tab = ui.workspaces.itemById(WORKSPACE_ID).toolbarTabs.itemById(TAB_ID)
        own = tab.toolbarPanels.itemById(OWN_PANEL_ID) or tab.toolbarPanels.add(OWN_PANEL_ID, "NestKit")
        if not own.controls.itemById(CMD_ID):
            c = own.controls.addCommand(cmd_def)
            c.isPromoted = True
            c.isPromotedByDefault = True
    except Exception:  # noqa: BLE001
        log.exception("솔리드 탭 버튼을 만들지 못함")

    _state.update(app=app, server=server, runner=runner, cmd_def=cmd_def,
                  handlers=[on_created], url=url)
    try:  # 숨긴 패널 창을 미리 — 처음 버튼을 눌렀을 때 화면이 까맣게 깜빡이지 않게
        if ui.palettes.itemById(PALETTE_ID) is None:
            _create_palette(url, False)
    except Exception:  # noqa: BLE001 — 실패하면 버튼을 누를 때 만든다
        log.exception("패널 창을 미리 만들지 못함")


def _create_palette(url: str, visible: bool):
    """패널(웹 화면) 창을 만든다. 처음 만들 때 내장 브라우저의 그래픽 초기화로 화면이 잠깐 까맣게
    될 수 있어, Fusion을 켤 때 숨긴 채로 미리 만들어 두고 버튼은 보이기만 한다."""
    ui = adsk.core.Application.get().userInterface
    t0 = time.monotonic()
    pal = ui.palettes.add(PALETTE_ID, "NestKit 네스팅", url, visible, True, True, PALETTE_W, PALETTE_H)
    pal.dockingState = adsk.core.PaletteDockingStates.PaletteDockStateFloating
    _state["palette_shown"] = visible
    log.info("패널 창 생성 (%s, %.2fs)", "보임" if visible else "숨김", time.monotonic() - t0)
    return pal


def show_palette(url: str) -> None:
    ui = adsk.core.Application.get().userInterface
    pal = ui.palettes.itemById(PALETTE_ID)
    if pal is None:
        pal = _create_palette(url, True)
    first = not _state.get("palette_shown")
    pal.isVisible = True
    if first:
        # 숨긴 채 미리 만든 패널은 크기를 받지 못해 화면 영역이 아주 작게 남는다 (창 크기를 바꾸면 풀림).
        # 처음 보일 때 크기를 다시 정하고 화면을 새 크기로 한 번 다시 불러온다.
        _state["palette_shown"] = True
        log.info("패널 처음 보이기 (크기 %sx%s)", pal.width, pal.height)
        try:
            pal.width, pal.height = PALETTE_W, PALETTE_H
            pal.htmlFileURL = url
        except Exception:  # noqa: BLE001 — 실패해도 패널은 열려 있음 (창 크기를 바꾸면 보임)
            log.exception("패널 크기를 다시 정하지 못함")
    log.info("패널 열기")


def stop() -> None:
    app = adsk.core.Application.get()
    ui = app.userInterface
    pal = ui.palettes.itemById(PALETTE_ID)
    if pal:
        pal.deleteMe()
    panel = ui.allToolbarPanels.itemById(PANEL_ID)
    if panel:
        ctrl = panel.controls.itemById(CMD_ID)
        if ctrl:
            ctrl.deleteMe()
    try:
        own = ui.allToolbarPanels.itemById(OWN_PANEL_ID)
        if own:
            own.deleteMe()
    except Exception:  # noqa: BLE001
        log.exception("솔리드 탭 패널을 지우지 못함")
    cmd_def = ui.commandDefinitions.itemById(CMD_ID)
    if cmd_def:
        cmd_def.deleteMe()
    server = _state.get("server")
    if server:
        server.shutdown()
        server.app.shutdown()  # 실행 중인 엔진 프로세스 종료
        server.server_close()
    runner = _state.get("runner")
    if runner:
        runner.close()
    log.info("종료")
    _state.clear()


class _CommandCreated(adsk.core.CommandCreatedEventHandler):
    def __init__(self, url: str) -> None:
        super().__init__()
        self.url = url
        self.exec_handlers: list = []

    def notify(self, args):
        try:
            cmd = args.command  # 입력이 없는 명령은 대화상자 없이 바로 실행된다
            h = _CommandExecute(self.url)
            cmd.execute.add(h)
            self.exec_handlers.append(h)
        except Exception:  # noqa: BLE001
            log.exception("명령 생성 실패")


class _CommandExecute(adsk.core.CommandEventHandler):
    def __init__(self, url: str) -> None:
        super().__init__()
        self.url = url

    def notify(self, args):
        try:
            show_palette(self.url)
        except Exception:  # noqa: BLE001
            log.exception("팔레트 열기 실패")
            adsk.core.Application.get().userInterface.messageBox("NestKit 팔레트를 열지 못했습니다. nestkit.log를 확인하세요.")

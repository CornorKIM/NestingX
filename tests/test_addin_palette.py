"""패널(팔레트) 창 — 가짜 adsk로 열기 동작만 확인 (Fusion 없이)."""

import importlib
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

URL = "http://127.0.0.1:8765/"


class FakePalette:
    """Fusion처럼: 숨긴 채 만든 패널은 크기를 받지 못한다(작은 기본 크기)."""

    def __init__(self, url, visible, width, height):
        self.isVisible = visible
        self.width, self.height = (width, height) if visible else (100, 25)
        self.dockingState = None
        self.loads = [url]
        self._url = url

    @property
    def htmlFileURL(self):
        return self._url

    @htmlFileURL.setter
    def htmlFileURL(self, url):
        self._url = url
        self.loads.append(url)


class FakePalettes:
    def __init__(self):
        self.items = {}

    def add(self, pid, name, url, visible, close_btn, resizable, width, height):
        pal = FakePalette(url, visible, width, height)
        self.items[pid] = pal
        return pal

    def itemById(self, pid):
        return self.items.get(pid)


@pytest.fixture()
def addin(monkeypatch):
    palettes = FakePalettes()
    app = types.SimpleNamespace(userInterface=types.SimpleNamespace(palettes=palettes))
    adsk = types.ModuleType("adsk")
    core = types.ModuleType("adsk.core")
    core.Application = types.SimpleNamespace(get=lambda: app)
    core.PaletteDockingStates = types.SimpleNamespace(PaletteDockStateFloating="floating")
    for name in ("CustomEventHandler", "CommandCreatedEventHandler", "CommandEventHandler"):
        setattr(core, name, type(name, (), {"__init__": lambda self: None}))
    fusion, cam = types.ModuleType("adsk.fusion"), types.ModuleType("adsk.cam")
    adsk.core, adsk.fusion, adsk.cam = core, fusion, cam
    for k, v in {"adsk": adsk, "adsk.core": core, "adsk.fusion": fusion, "adsk.cam": cam}.items():
        monkeypatch.setitem(sys.modules, k, v)
    for m in ("nestfusion.addin", "nestfusion.bridge"):
        sys.modules.pop(m, None)
    mod = importlib.import_module("nestfusion.addin")
    mod._state.clear()
    yield mod, palettes
    mod._state.clear()
    for m in ("nestfusion.addin", "nestfusion.bridge"):
        sys.modules.pop(m, None)


def test_first_show_of_hidden_palette_gets_full_size_and_reloads(addin):
    mod, palettes = addin
    mod._create_palette(URL, False)  # Fusion을 켤 때 숨긴 채 미리 만든 패널
    mod.show_palette(URL)
    pal = palettes.itemById(mod.PALETTE_ID)
    assert pal.isVisible
    assert (pal.width, pal.height) == (1150, 780)
    assert pal.loads == [URL, URL]  # 새 크기로 화면을 한 번 다시 불러옴


def test_later_shows_do_not_reload_the_page(addin):
    mod, palettes = addin
    mod._create_palette(URL, False)
    mod.show_palette(URL)
    pal = palettes.itemById(mod.PALETTE_ID)
    pal.isVisible = False  # 사용자가 패널을 닫음 — 작업 중이던 화면은 그대로 남아야 함
    mod.show_palette(URL)
    assert pal.isVisible and pal.loads == [URL, URL]


def test_palette_created_on_click_is_not_reloaded(addin):
    mod, palettes = addin
    mod.show_palette(URL)  # 미리 만들지 못해 버튼을 누를 때 만든 경우
    pal = palettes.itemById(mod.PALETTE_ID)
    assert pal.isVisible and (pal.width, pal.height) == (1150, 780)
    assert pal.loads == [URL]

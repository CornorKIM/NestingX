import io
import math

import ezdxf
import pytest

from nestengine.geometry import bbox, signed_area
from nestengine.io_json import validate_input
from nestimport import NestImportError, import_file


def _dxf_bytes(build, insunits=4) -> bytes:
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = insunits
    build(doc, doc.modelspace())
    s = io.StringIO()
    doc.write(s)
    return s.getvalue().encode("utf-8")


def _area(ring):
    return abs(signed_area([tuple(p) for p in ring]))


def _bbox(ring):
    return bbox([tuple(p) for p in ring])


# ---------------------------------------------------------------- DXF


def test_dxf_lines_rect_with_circle_hole():
    def build(doc, msp):
        pts = [(10, 20), (110, 20), (110, 70), (10, 70)]
        for a, b in zip(pts, pts[1:] + pts[:1]):
            msp.add_line(a, b)
        msp.add_circle((60, 45), 10)

    res = import_file("plate.dxf", _dxf_bytes(build))
    assert len(res.parts) == 1
    part = res.parts[0]
    assert part["id"] == "plate"
    assert _bbox(part["outer"]) == pytest.approx((0, 0, 100, 50), abs=1e-6)
    assert len(part["holes"]) == 1
    assert _area(part["holes"][0]) == pytest.approx(math.pi * 100, rel=0.01)


def test_dxf_two_separate_parts():
    def build(doc, msp):
        msp.add_lwpolyline([(0, 0), (50, 0), (50, 30), (0, 30)], close=True)
        msp.add_lwpolyline([(100, 0), (140, 0), (140, 40), (100, 40)], close=True)

    res = import_file("plate.dxf", _dxf_bytes(build))
    assert sorted(p["id"] for p in res.parts) == ["plate-1", "plate-2"]


def test_dxf_bulge_lwpolyline():
    # 20x20 정사각형의 윗변을 반원(bulge=1)으로: 면적 = 400 + π·10²/2
    def build(doc, msp):
        msp.add_lwpolyline(
            [(0, 0, 0), (20, 0, 0), (20, 20, 1), (0, 20, 0)], format="xyb", close=True
        )

    res = import_file("arch.dxf", _dxf_bytes(build))
    assert len(res.parts) == 1
    assert _area(res.parts[0]["outer"]) == pytest.approx(400 + math.pi * 50, rel=0.01)


def test_dxf_inch_units():
    def build(doc, msp):
        msp.add_lwpolyline([(0, 0), (2, 0), (2, 1), (0, 1)], close=True)

    res = import_file("inch.dxf", _dxf_bytes(build, insunits=1))
    assert _bbox(res.parts[0]["outer"]) == pytest.approx((0, 0, 50.8, 25.4), abs=1e-6)


def test_dxf_unit_override():
    def build(doc, msp):
        msp.add_lwpolyline([(0, 0), (2, 0), (2, 1), (0, 1)], close=True)

    res = import_file("x.dxf", _dxf_bytes(build, insunits=1), unit="mm")
    assert _bbox(res.parts[0]["outer"]) == pytest.approx((0, 0, 2, 1), abs=1e-6)


def test_dxf_island_becomes_separate_part():
    def build(doc, msp):
        msp.add_lwpolyline([(0, 0), (100, 0), (100, 100), (0, 100)], close=True)
        msp.add_lwpolyline([(10, 10), (90, 10), (90, 90), (10, 90)], close=True)
        msp.add_lwpolyline([(30, 30), (70, 30), (70, 70), (30, 70)], close=True)

    res = import_file("frame.dxf", _dxf_bytes(build))
    assert len(res.parts) == 2
    frame = max(res.parts, key=lambda p: _area(p["outer"]))
    island = min(res.parts, key=lambda p: _area(p["outer"]))
    assert len(frame["holes"]) == 1 and island["holes"] == []
    assert _bbox(island["outer"]) == pytest.approx((0, 0, 40, 40), abs=1e-6)


def test_dxf_open_contour_warned():
    def build(doc, msp):
        msp.add_line((0, 0), (10, 0))
        msp.add_line((10, 0), (10, 10))
        msp.add_line((10, 10), (0, 10))

    res = import_file("open.dxf", _dxf_bytes(build))
    assert res.parts == []
    assert any("열린" in w for w in res.warnings)


def test_dxf_insert_block_exploded():
    def build(doc, msp):
        blk = doc.blocks.new("TAB")
        blk.add_lwpolyline([(0, 0), (30, 0), (30, 10), (0, 10)], close=True)
        msp.add_blockref("TAB", (0, 0))
        msp.add_blockref("TAB", (100, 0), dxfattribs={"rotation": 90})

    res = import_file("tabs.dxf", _dxf_bytes(build))
    assert len(res.parts) == 2
    sizes = sorted(_bbox(p["outer"])[2:] for p in res.parts)
    assert sizes[0] == pytest.approx((10, 30), abs=1e-6)
    assert sizes[1] == pytest.approx((30, 10), abs=1e-6)


def test_dxf_ignored_entities_reported():
    def build(doc, msp):
        msp.add_lwpolyline([(0, 0), (50, 0), (50, 30), (0, 30)], close=True)
        msp.add_text("LABEL")

    res = import_file("t.dxf", _dxf_bytes(build))
    assert len(res.parts) == 1
    assert any("TEXT" in w for w in res.warnings)


# ---------------------------------------------------------------- SVG

SVG_MM = b"""<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="50mm" viewBox="0 0 100 50">
  <path d="M0 0 H100 V50 H0 Z"/>
  <circle cx="50" cy="25" r="10"/>
</svg>"""


def test_svg_rect_with_circle_hole_mm():
    res = import_file("panel.svg", SVG_MM)
    assert len(res.parts) == 1
    part = res.parts[0]
    assert _bbox(part["outer"]) == pytest.approx((0, 0, 100, 50), abs=1e-3)
    assert len(part["holes"]) == 1
    assert _area(part["holes"][0]) == pytest.approx(math.pi * 100, rel=0.01)


def test_svg_px_default_96dpi():
    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><rect x="0" y="0" width="96" height="48"/></svg>'
    res = import_file("px.svg", svg)
    assert _bbox(res.parts[0]["outer"]) == pytest.approx((0, 0, 25.4, 12.7), abs=1e-3)


def test_svg_mm_override():
    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><rect x="0" y="0" width="96" height="48"/></svg>'
    res = import_file("px.svg", svg, unit="mm")
    assert _bbox(res.parts[0]["outer"]) == pytest.approx((0, 0, 96, 48), abs=1e-3)


def test_svg_transform_applied():
    svg = b"""<svg xmlns="http://www.w3.org/2000/svg" width="200mm" height="200mm" viewBox="0 0 200 200">
      <g transform="rotate(90)"><rect x="0" y="-10" width="40" height="10"/></g></svg>"""
    res = import_file("rot.svg", svg)
    assert _bbox(res.parts[0]["outer"])[2:] == pytest.approx((10, 40), abs=1e-3)


def test_self_intersecting_dropped_with_warning():
    svg = b'<svg xmlns="http://www.w3.org/2000/svg"><polygon points="0,0 40,40 40,0 0,40"/></svg>'
    res = import_file("bow.svg", svg, unit="mm")
    assert res.parts == []
    assert res.warnings


# ---------------------------------------------------------------- 공통


def test_imported_parts_pass_engine_validation():
    res = import_file("panel.svg", SVG_MM)
    data = {
        "parts": res.parts,
        "sheets": [{"id": "s", "width": 500, "height": 500}],
        "config": {"tool_diameter": 6},
    }
    assert validate_input(data) == []
    assert res.parts[0]["quantity"] == 1 and res.parts[0]["rotations"] == [0, 90, 180, 270]


def test_unsupported_extension():
    with pytest.raises(NestImportError):
        import_file("a.step", b"x")


def test_unreadable_dxf():
    with pytest.raises(NestImportError):
        import_file("bad.dxf", b"\x00\x01garbage")

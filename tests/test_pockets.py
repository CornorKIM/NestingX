"""속 형상: 관통 구멍 / 포켓(깊이) 구분."""

import io
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nestengine.io_json import validate_input  # noqa: E402
from nestimport import import_file  # noqa: E402
from nestimport.contours import build_parts, classify_layer  # noqa: E402


@pytest.mark.parametrize("name,expected", [
    ("POCKET_5", ("pocket", 5.0)), ("포켓 3.5", ("pocket", 3.5)), ("깊이2,5mm", ("pocket", 2.5)),
    ("Depth-10", ("pocket", 10.0)), ("5mm", ("pocket", 5.0)), ("pocket", ("pocket", None)),
    ("CUT", ("cut", None)), ("관통", ("cut", None)), ("THRU_HOLE", ("cut", None)),
    ("0", None), ("Layer1", None), (None, None),
])
def test_classify_layer(name, expected):
    assert classify_layer(name) == expected


def _sq(x, y, s):
    return [(x, y), (x + s, y), (x + s, y + s), (x, y + s)]


def test_layers_decide_hole_or_pocket_and_counterbore():
    loops = [_sq(0, 0, 200), _sq(20, 20, 40), _sq(100, 100, 60), _sq(120, 120, 20), _sq(30, 30, 10)]
    layers = ["0", "CUT", "POCKET_5", "0", "0"]
    warnings = []
    parts = build_parts(loops, "판", warnings, layers)
    # 관통 구멍 안의 10mm 사각형은 섬 = 독립 파트, 포켓 안의 20mm 사각형은 카운터보어 관통 구멍
    assert [p["id"] for p in parts] == ["판-1", "판-2"]
    main = parts[0]
    assert len(main["holes"]) == 2 and main["hole_layers"] == ["CUT", "0"]
    (pk,) = main["pockets"]
    assert pk["depth"] == 5.0 and pk["layer"] == "POCKET_5"
    assert min(q[0] for q in pk["ring"]) == 100
    assert any("포켓 1개" in w for w in warnings)


def test_pocket_layer_without_depth_stays_through():
    warnings = []
    (p,) = build_parts([_sq(0, 0, 100), _sq(10, 10, 20)], "x", warnings, ["0", "POCKET"])
    assert len(p["holes"]) == 1 and "pockets" not in p
    assert any("깊이 숫자가 없어" in w for w in warnings)


def test_no_layers_behaves_as_before():
    (a, b) = build_parts([_sq(0, 0, 100), _sq(10, 10, 50), _sq(20, 20, 10)], "x", [])
    assert len(a["holes"]) == 1 and "pockets" not in a and "hole_layers" not in a and b["id"] == "x-2"


def test_validate_pockets():
    base = {"sheets": [{"id": "s", "width": 1000, "height": 1000}], "config": {"tool_diameter": 6}}
    ok = {"id": "p", "outer": _sq(0, 0, 100), "pockets": [{"ring": _sq(10, 10, 20), "depth": 3}]}
    assert validate_input({**base, "parts": [ok]}) == []
    bad_depth = {**ok, "pockets": [{"ring": _sq(10, 10, 20), "depth": 0}]}
    assert any("깊이" in e for e in validate_input({**base, "parts": [bad_depth]}))
    outside = {**ok, "pockets": [{"ring": _sq(90, 90, 20), "depth": 3}]}
    assert any("외곽 내부" in e for e in validate_input({**base, "parts": [outside]}))


def test_dxf_import_reads_layers():
    import ezdxf

    doc = ezdxf.new()
    doc.header["$INSUNITS"] = 4
    msp = doc.modelspace()
    msp.add_lwpolyline(_sq(0, 0, 100), close=True, dxfattribs={"layer": "OUTLINE"})
    msp.add_circle((30, 30), 10, dxfattribs={"layer": "POCKET_4"})
    msp.add_circle((70, 70), 5, dxfattribs={"layer": "DRILL"})
    buf = io.StringIO()
    doc.write(buf)
    res = import_file("판.dxf", buf.getvalue().encode())
    (p,) = res.parts
    assert len(p["holes"]) == 1 and p["hole_layers"] == ["DRILL"]
    assert p["pockets"][0]["depth"] == 4.0 and p["pockets"][0]["layer"] == "POCKET_4"


def test_dxf_export_puts_pockets_on_depth_layer_and_reimports(tmp_path):
    import ezdxf

    from nestexport import export_sheets

    part = {"id": "P", "outer": _sq(0, 0, 100), "holes": [_sq(70, 70, 10)],
            "pockets": [{"ring": _sq(10, 10, 30), "depth": 2.5}]}
    data = {"parts": [part], "sheets": [{"id": "S", "width": 500, "height": 500}], "config": {"tool_diameter": 6}}
    res = {"placements": [{"part_id": "P", "instance": 0, "sheet_id": "S", "sheet_index": 0,
                           "x": 0, "y": 0, "rotation": 0}]}
    (f,) = export_sheets(data, res, tmp_path)
    layers = [e.dxf.layer for e in ezdxf.readfile(f).modelspace()]
    assert layers.count("POCKET_2.5MM") == 1 and layers.count("CUT") == 2
    # 내보낸 DXF를 다시 가져오면 같은 파트·포켓으로 (원판 테두리 SHEET 등 보조 레이어는 건너뜀)
    (back,) = import_file("x.dxf", f.read_bytes()).parts
    assert back["pockets"][0]["depth"] == 2.5 and len(back["holes"]) == 1


def test_label_avoids_pockets():
    from nestengine.labels import place_label
    from nestexport.dxf import inner_rings

    part = {"outer": _sq(0, 0, 100), "holes": [], "pockets": [{"ring": _sq(10, 10, 80), "depth": 3}]}
    free = place_label(part["outer"], [], 0, 0, 0, "A")
    avoided = place_label(part["outer"], inner_rings(part), 0, 0, 0, "A")
    assert free["height"] == 10 and (avoided is None or avoided["height"] < 10)

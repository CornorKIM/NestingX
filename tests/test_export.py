import ezdxf
import pytest

from nestexport import export_sheets


def _sq(s):
    return [[0, 0], [s, 0], [s, s], [0, s]]


DATA = {
    "parts": [
        {"id": "판", "outer": _sq(40), "holes": [[[10, 10], [10, 30], [30, 30], [30, 10]]],
         "quantity": 2, "rotations": [0]},
        {"id": "막대", "outer": [[0, 0], [20, 0], [20, 80], [0, 80]], "quantity": 1, "rotations": [0, 90]},
    ],
    "sheets": [{"id": "합판/18T", "width": 300, "height": 200, "count": 2, "margin": 5}],
    "config": {"tool_diameter": 6},
}
RESULT = {
    "generation": 1, "utilization": 0.1, "used_utilization": 0.3, "unplaced": [],
    "placements": [
        {"part_id": "판", "instance": 0, "sheet_id": "합판/18T", "sheet_index": 0, "x": 10, "y": 10, "rotation": 0},
        {"part_id": "막대", "instance": 0, "sheet_id": "합판/18T", "sheet_index": 0, "x": 200, "y": 10, "rotation": 90},
        {"part_id": "판", "instance": 1, "sheet_id": "합판/18T", "sheet_index": 1, "x": 10, "y": 10, "rotation": 0},
    ],
}


def _bbox(e):
    pts = [(p[0], p[1]) for p in e.get_points("xy")]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def test_one_file_per_sheet_with_safe_names(tmp_path):
    files = export_sheets(DATA, RESULT, tmp_path)
    assert len(files) == 2
    assert all(f.parent == tmp_path and f.suffix == ".dxf" for f in files)
    assert all("/" not in f.name and "\\" not in f.name for f in files)


def test_sheet_contents_layers_and_geometry(tmp_path):
    first = export_sheets(DATA, RESULT, tmp_path)[0]
    doc = ezdxf.readfile(first)
    assert doc.header["$INSUNITS"] == 4  # mm
    msp = doc.modelspace()
    sheet = [e for e in msp.query("LWPOLYLINE") if e.dxf.layer == "SHEET"]
    cut = [e for e in msp.query("LWPOLYLINE") if e.dxf.layer == "CUT"]
    labels = [e for e in msp.query("TEXT") if e.dxf.layer == "LABEL"]
    assert len(sheet) == 1 and _bbox(sheet[0]) == pytest.approx((0, 0, 300, 200))
    assert len(cut) == 3  # 판 외곽 + 판 구멍 + 막대 외곽
    assert all(e.closed for e in cut)
    boxes = sorted(_bbox(e) for e in cut)
    assert pytest.approx((10, 10, 50, 50)) in boxes
    assert pytest.approx((20, 20, 40, 40)) in boxes        # 구멍
    assert pytest.approx((120, 10, 200, 30)) in boxes      # 90° 회전 후 이동
    assert sorted(t.dxf.text for t in labels) == ["막대#0", "판#0"]


def test_requires_placements(tmp_path):
    with pytest.raises(ValueError):
        export_sheets(DATA, {**RESULT, "placements": []}, tmp_path)

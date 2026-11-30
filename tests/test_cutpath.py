"""C2 공통선 절단 — 겹치는 공구 중심 경로 합치기."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nestengine.checker import check_result  # noqa: E402
from nestengine.cutpath import common_line_paths, merge_collinear, summarize  # noqa: E402
from nestengine.engine import nest  # noqa: E402
from nestengine.io_json import parse_input, validate_input  # noqa: E402

R = [[0, 0], [100, 0], [100, 50], [0, 50]]
SHORT = [[0, 0], [100, 0], [100, 30], [0, 30]]


def _data(parts, common=True, extra=10):
    return {"parts": parts, "sheets": [{"id": "S", "width": 1000, "height": 500, "count": 1}],
            "config": {"tool_diameter": 6, "extra_gap": extra, "time_limit_s": 1, "common_line": common}}


def _pl(pid, x, y, inst=0, rot=0):
    return {"part_id": pid, "instance": inst, "sheet_id": "S", "sheet_index": 0, "x": x, "y": y, "rotation": rot}


def test_common_line_gap_is_one_tool():
    _, _, c = parse_input(_data([{"id": "A", "outer": R}]))
    assert c.common_line and c.effective_gap == 6          # 추가 간격 10은 무시
    _, _, c = parse_input(_data([{"id": "A", "outer": R}], common=False))
    assert not c.common_line and c.effective_gap == 16
    assert validate_input({**_data([{"id": "A", "outer": R}]), "config": {"tool_diameter": 6, "common_line": "yes"}})


def test_merge_overlapping_collinear_segments():
    segs = [((0, 0), (10, 0)), ((5, 0), (20, 0)), ((30, 0), (40, 0)), ((20, 0), (25, 0)), ((0, 1), (10, 1))]
    merged = sorted(merge_collinear(segs))
    assert merged == [((0, 0), (25, 0)), ((0, 1), (10, 1)), ((30, 0), (40, 0))]
    # 방향이 반대여도 같은 직선
    assert merge_collinear([((0, 0), (0, 10)), ((0, 15), (0, 5))]) == [((0, 0), (0, 15))]


def test_two_touching_rectangles_share_one_cut():
    data = _data([{"id": "A", "outer": R}])
    res = {"placements": [_pl("A", 0, 0), _pl("A", 106, 0, inst=1)]}
    (p,) = common_line_paths(data, res)
    assert p["before"] == pytest.approx(2 * (2 * 106 + 2 * 56))
    assert p["after"] == pytest.approx(p["before"] - 56)          # 가운데 x=103 세로선 한 번만
    assert len(p["lines"]) == 5                                    # 아래·위 가로선은 하나로 이어짐
    assert [[103.0, -3.0, 103.0, 53.0]] == [ln for ln in p["lines"] if ln[0] == ln[2] == 103.0]


def test_partial_overlap_and_holes_are_kept():
    hole = [[40, 10], [60, 10], [60, 40], [40, 40]]
    data = _data([{"id": "A", "outer": R, "holes": [hole]}, {"id": "B", "outer": SHORT}])
    res = {"placements": [_pl("A", 0, 0), _pl("B", 106, 0)]}
    (p,) = common_line_paths(data, res)
    hole_len = 2 * (14 + 24)                                       # 구멍 20x30 → 공구 경로 14x24
    a_len, b_len = 2 * (106 + 56), 2 * (106 + 36)
    assert p["before"] == pytest.approx(a_len + b_len + hole_len)
    assert p["after"] == pytest.approx(p["before"] - 36)
    assert len(p["holes"]) == 1
    s = summarize([p])
    assert s["saved_pct"] > 0 and s["sheets"][0]["after_m"] == pytest.approx(p["after"] / 1000, abs=0.01)


def test_engine_places_parts_one_tool_apart_and_saves_cutting():
    data = _data([{"id": "A", "outer": R, "quantity": 6, "rotations": [0]}])
    data["config"]["time_limit_s"] = 2
    result = nest(data)
    assert check_result(data, result) == [] and not result["unplaced"]
    (p,) = common_line_paths(data, result)
    assert p["after"] < p["before"] * 0.85                         # 맞닿은 변이 많다


def test_server_reports_cut_length_and_dxf_has_common_layer(tmp_path):
    import ezdxf

    from demo.server import App
    from nestexport import export_sheets

    data = _data([{"id": "A", "outer": R}])
    res = {"generation": 1, "utilization": 0.02, "used_utilization": 0.5, "unplaced": [],
           "placements": [_pl("A", 0, 0), _pl("A", 106, 0, inst=1)]}
    app = App(engine_factory=lambda: None)
    code, st = app.load_run(data, res)
    assert code == 200 and st["cutpath"]["saved_pct"] == pytest.approx(56 / 648 * 100, abs=0.1)
    plain = _data([{"id": "A", "outer": R}], common=False)
    plain_res = {**res, "placements": [_pl("A", 0, 0), _pl("A", 116, 0, inst=1)]}
    assert app.load_run(plain, plain_res)[1]["cutpath"] is None
    assert app.select_run(1)["cutpath"] is not None

    (f,) = export_sheets(data, res, tmp_path)
    lines = [e for e in ezdxf.readfile(f).modelspace() if e.dxf.layer == "COMMON_CUT"]
    assert len(lines) == 5
    (g,) = export_sheets(plain, plain_res, tmp_path / "plain")
    assert "COMMON_CUT" not in [ly.dxf.name for ly in ezdxf.readfile(g).layers]

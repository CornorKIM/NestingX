"""B1 잔재 원판 — 배치 후 남는 사각형 조각 계산."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nestengine.remnant import find_remnants  # noqa: E402

RECT = [[0, 0], [200, 0], [200, 100], [0, 100]]


def _data(sheets=None, tool=6.0, qty=2):
    return {
        "parts": [{"id": "P", "outer": RECT, "quantity": qty, "rotations": [0, 90]}],
        "sheets": sheets or [{"id": "S", "width": 1000, "height": 500, "count": 2, "margin": 10, "thickness": 15}],
        "config": {"tool_diameter": tool, "extra_gap": 0, "time_limit_s": 1},
    }


def _pl(x, y, rot=0, inst=0, sheet="S", idx=0):
    return {"part_id": "P", "instance": inst, "sheet_id": sheet, "sheet_index": idx, "x": x, "y": y, "rotation": rot}


def test_right_strip_when_parts_are_on_the_left():
    # 세로로 쌓인 두 파트 → 오른쪽이 크게 남음
    result = {"placements": [_pl(10, 10), _pl(10, 116, inst=1)], "unplaced": []}
    rems = find_remnants(_data(), result, min_size=100)
    assert len(rems) == 1
    r = rems[0]
    assert (r["sheet_id"], r["sheet_index"], r["side"]) == ("S", 0, "right")
    assert r["cut_at"] == 216                      # 파트 오른쪽 끝 210 + 공구·간격 6
    assert (r["width"], r["height"]) == (784, 500)
    assert r["thickness"] == 15 and r["margin"] == 10


def test_top_strip_when_parts_are_along_the_bottom():
    result = {"placements": [_pl(10, 10), _pl(216, 10, inst=1)], "unplaced": []}
    r = find_remnants(_data(), result, min_size=100)[0]
    assert r["side"] == "top" and r["cut_at"] == 116 and (r["width"], r["height"]) == (1000, 384)


def test_rotated_part_bounds():
    # 90° 회전: 외곽 (0,0)-(200,100) → (-100,0)-(0,200), x=110 으로 옮기면 10~110
    result = {"placements": [_pl(110, 10, rot=90)], "unplaced": []}
    r = find_remnants(_data(qty=1), result, min_size=100)[0]
    assert r["side"] == "right" and r["cut_at"] == 116 and r["width"] == 884


def test_small_leftover_is_shown_but_not_suggested():
    result = {"placements": [_pl(10, 10), _pl(10, 116, inst=1)], "unplaced": []}
    r = find_remnants(_data(), result, min_size=800)[0]
    assert r["side"] is None and r["cut_at"] is None                  # 추천 없음
    assert r["options"]["right"] == {"cut_at": 216, "width": 784, "height": 500}  # 크기는 보여 줌
    assert r["options"]["top"] == {"cut_at": 222, "width": 1000, "height": 278}


def test_user_cut_position_is_checked():
    from nestengine.remnant import check_cut, cut_size

    result = {"placements": [_pl(10, 10), _pl(10, 116, inst=1)], "unplaced": []}
    r = find_remnants(_data(), result, min_size=100)[0]
    assert check_cut(r, "right", 216) is None and check_cut(r, "right", 500) is None
    assert "가깝" in check_cut(r, "right", 200)                         # 파트를 자르는 위치
    assert "밖" in check_cut(r, "right", 1000)
    assert "방향" in check_cut(r, "left", 300)
    assert cut_size(1000, 500, "right", 500) == (500, 500)
    assert cut_size(1000, 500, "top", 300) == (1000, 200)


def test_each_used_sheet_and_unused_sheets_skipped():
    result = {"placements": [_pl(10, 10), _pl(10, 10, inst=1, idx=1)], "unplaced": []}
    rems = find_remnants(_data(), result, min_size=100)
    assert [(r["sheet_id"], r["sheet_index"]) for r in rems] == [("S", 0), ("S", 1)]


def test_sizes_are_whole_millimetres_rounded_down():
    result = {"placements": [_pl(10.4, 10), _pl(10.4, 116, inst=1)], "unplaced": []}
    r = find_remnants(_data(), result, min_size=100)[0]
    assert r["cut_at"] == 217 and r["width"] == 783    # 216.4 → 자르는 위치는 올림, 잔재는 내림


def test_server_reports_remnants_when_done():
    from demo.server import App

    data = _data()
    final = {"generation": 1, "utilization": 0.1, "used_utilization": 0.1,
             "placements": [_pl(10, 10), _pl(10, 116, inst=1)], "unplaced": []}
    app = App(engine_factory=lambda: None)
    app._finish(app.job, data, final)
    st = app.status()
    assert st["state"] == "done" and st["remnants"][0]["side"] == "right"
    app.reset()
    assert app.status()["remnants"] == []


def _done_app():
    from demo.server import App

    app = App(engine_factory=lambda: None)
    final = {"generation": 1, "utilization": 0.1, "used_utilization": 0.1,
             "placements": [_pl(10, 10), _pl(10, 116, inst=1)], "unplaced": []}
    app.input = _data()
    app._finish(app.job, app.input, final)
    return app, final


def test_server_checks_user_cuts():
    app, _ = _done_app()
    cuts, problem = app.remnant_cuts([{"sheet_id": "S", "sheet_index": 0, "side": "right", "cut_at": 300}])
    assert problem is None and cuts[0]["width"] == 700 and cuts[0]["height"] == 500
    assert "가깝" in app.remnant_cuts([{"sheet_id": "S", "sheet_index": 0, "side": "right", "cut_at": 100}])[1]
    assert "사용하지 않은" in app.remnant_cuts([{"sheet_id": "S", "sheet_index": 5, "side": "top", "cut_at": 300}])[1]
    assert app.remnant_cuts(None) == ([], None)


def test_dxf_has_remnant_cut_line(tmp_path):
    import ezdxf

    from nestexport import export_sheets

    app, final = _done_app()
    cuts, _ = app.remnant_cuts([{"sheet_id": "S", "sheet_index": 0, "side": "right", "cut_at": 300}])
    files = export_sheets(_data(), final, tmp_path, cuts=cuts)
    msp = ezdxf.readfile(files[0]).modelspace()
    lines = [e for e in msp.query("LINE") if e.dxf.layer == "REMNANT"]
    assert len(lines) == 1 and lines[0].dxf.start[0] == 300 and lines[0].dxf.end[1] == 500
    texts = [e.dxf.text for e in msp.query("TEXT") if e.dxf.layer == "REMNANT"]
    assert texts == ["잔재 700 x 500"]
    # 절단을 정하지 않으면 REMNANT 레이어 없음
    plain = export_sheets(_data(), final, tmp_path / "plain")
    assert not [e for e in ezdxf.readfile(plain[0]).modelspace() if e.dxf.layer == "REMNANT"]

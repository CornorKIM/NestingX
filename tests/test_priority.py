"""B3 파트 우선순위 — 높은 파트가 먼저(앞쪽 원판에) 놓이고, 공간이 모자라면 낮은 파트가 빠진다."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nestengine.checker import check_result  # noqa: E402
from nestengine.engine import nest  # noqa: E402
from nestengine.io_json import validate_input  # noqa: E402


def sq(n):
    return [[0, 0], [n, 0], [n, n], [0, n]]


def _data(parts, sheets, t=2):
    return {"parts": parts, "sheets": sheets,
            "config": {"tool_diameter": 6, "extra_gap": 0, "time_limit_s": t, "seed": 1}}


def test_high_priority_part_wins_the_only_space():
    parts = [{"id": "BIG", "outer": sq(280), "quantity": 1, "priority": 3},
             {"id": "SMALL", "outer": sq(200), "quantity": 1, "priority": 1}]
    data = _data(parts, [{"id": "S", "width": 300, "height": 300, "count": 1}])
    res = nest(data)
    assert [p["part_id"] for p in res["placements"]] == ["SMALL"]
    assert [u["part_id"] for u in res["unplaced"]] == ["BIG"]
    assert check_result(data, res) == []


def test_without_priority_bigger_part_is_kept():
    parts = [{"id": "BIG", "outer": sq(280), "quantity": 1},
             {"id": "SMALL", "outer": sq(200), "quantity": 1}]
    res = nest(_data(parts, [{"id": "S", "width": 300, "height": 300, "count": 1}]))
    assert [p["part_id"] for p in res["placements"]] == ["BIG"]


def test_high_priority_goes_to_first_sheet():
    parts = [{"id": "LOW", "outer": sq(250), "quantity": 1, "priority": 3},
             {"id": "HIGH", "outer": sq(100), "quantity": 1, "priority": 1}]
    data = _data(parts, [{"id": "S", "width": 300, "height": 300, "count": 2}])
    res = nest(data)
    where = {p["part_id"]: p["sheet_index"] for p in res["placements"]}
    assert where == {"HIGH": 0, "LOW": 1}
    assert check_result(data, res) == []


def test_priority_validation():
    base = {"sheets": [{"id": "S", "width": 300, "height": 300}], "config": {"tool_diameter": 6}}
    ok = {**base, "parts": [{"id": "A", "outer": sq(10), "priority": 1}]}
    assert validate_input(ok) == []
    for bad in (0, 4, "높음", 1.5):
        errs = validate_input({**base, "parts": [{"id": "A", "outer": sq(10), "priority": bad}]})
        assert any("priority" in e for e in errs), bad

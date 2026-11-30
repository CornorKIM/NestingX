"""두께·재료 그룹 분리 — 그룹이 다른 파트는 같은 원판에 절대 섞이지 않는다."""

import copy

import pytest

from nestengine.checker import check_result
from nestengine.engine import nest
from nestengine.io_json import NestInputError, validate_input


def _sq(s):
    return [[0, 0], [s, 0], [s, s], [0, s]]


DATA = {
    "parts": [
        {"id": "a18", "outer": _sq(40), "quantity": 3, "rotations": [0, 90], "group": "18mm"},
        {"id": "b9", "outer": _sq(30), "quantity": 3, "rotations": [0, 90], "group": "9mm"},
    ],
    "sheets": [
        {"id": "합판18", "width": 300, "height": 200, "count": 1, "margin": 5, "group": "18mm"},
        {"id": "합판9", "width": 300, "height": 200, "count": 1, "margin": 5, "group": "9mm"},
    ],
    "config": {"tool_diameter": 6.0, "time_limit_s": 2, "seed": 1},
}


def test_groups_never_share_a_sheet():
    data = copy.deepcopy(DATA)
    result = nest(data)
    assert result["unplaced"] == []
    assert check_result(data, result) == []
    sheet_of = {p["part_id"]: set() for p in result["placements"]}
    for p in result["placements"]:
        sheet_of[p["part_id"]].add(p["sheet_id"])
    assert sheet_of["a18"] == {"합판18"}
    assert sheet_of["b9"] == {"합판9"}


def test_group_without_sheet_is_rejected():
    data = copy.deepcopy(DATA)
    data["sheets"] = [data["sheets"][0]]  # 9mm 원판 없음
    errors = validate_input(data)
    assert any("9mm" in e for e in errors)
    with pytest.raises(NestInputError):
        nest(data)


def test_checker_flags_part_on_other_groups_sheet():
    data = copy.deepcopy(DATA)
    bad = {
        "generation": 0, "utilization": 0,
        "placements": [{"part_id": "a18", "instance": i, "sheet_id": "합판9", "sheet_index": 0,
                        "x": 10 + 50 * i, "y": 10, "rotation": 0} for i in range(3)]
                      + [{"part_id": "b9", "instance": i, "sheet_id": "합판9", "sheet_index": 0,
                          "x": 10 + 50 * i, "y": 120, "rotation": 0} for i in range(3)],
        "unplaced": [],
    }
    assert any(v.startswith("group:") for v in check_result(data, bad))


def test_without_groups_behaves_as_before():
    data = copy.deepcopy(DATA)
    for p in data["parts"]:
        del p["group"]
    data["sheets"] = [{"id": "s", "width": 300, "height": 200, "count": 1, "margin": 5}]
    result = nest(data)
    assert result["unplaced"] == [] and check_result(data, result) == []

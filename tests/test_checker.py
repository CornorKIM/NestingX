import copy

from nestengine.checker import check_result

BASE = {
    "parts": [
        {"id": "a", "outer": [[0, 0], [40, 0], [40, 40], [0, 40]], "quantity": 2, "rotations": [0]},
    ],
    "sheets": [{"id": "s1", "width": 100, "height": 100, "count": 1, "margin": 0}],
    "config": {"tool_diameter": 6.0, "extra_gap": 0.0},
}


def _result(placements):
    return {"generation": 1, "utilization": 0.5, "placements": placements, "unplaced": []}


def _pl(part_id, instance, x, y, rotation=0.0, sheet_index=0, sheet_id="s1"):
    return {
        "part_id": part_id, "instance": instance, "sheet_id": sheet_id,
        "sheet_index": sheet_index, "x": x, "y": y, "rotation": rotation,
    }


def test_clean_result_passes():
    r = _result([_pl("a", 0, 0, 0), _pl("a", 1, 50, 0)])
    assert check_result(copy.deepcopy(BASE), r) == []


def test_overlap_detected():
    r = _result([_pl("a", 0, 0, 0), _pl("a", 1, 30, 0)])
    assert any(v.startswith("overlap:") for v in check_result(copy.deepcopy(BASE), r))


def test_gap_violation_detected():
    r = _result([_pl("a", 0, 0, 0), _pl("a", 1, 42, 0)])
    assert any(v.startswith("gap:") for v in check_result(copy.deepcopy(BASE), r))


def test_out_of_sheet_detected():
    r = _result([_pl("a", 0, 80, 0)])
    assert any(v.startswith("out_of_sheet:") for v in check_result(copy.deepcopy(BASE), r))


def test_margin_violation_detected():
    data = copy.deepcopy(BASE)
    data["sheets"][0]["margin"] = 10
    r = _result([_pl("a", 0, 2, 2)])
    assert any(v.startswith("out_of_sheet:") for v in check_result(data, r))


HOLE_DATA = {
    "parts": [
        {
            "id": "host",
            "outer": [[0, 0], [100, 0], [100, 100], [0, 100]],
            "holes": [[[25, 25], [25, 75], [75, 75], [75, 25]]],
            "quantity": 1,
            "rotations": [0],
        },
        {"id": "small", "outer": [[0, 0], [20, 0], [20, 20], [0, 20]], "quantity": 1, "rotations": [0]},
    ],
    "sheets": [{"id": "s1", "width": 120, "height": 120, "count": 1, "margin": 0}],
    "config": {"tool_diameter": 4.0, "extra_gap": 0.0},
}


def test_hole_part_ok_and_violation():
    ok = _result([_pl("host", 0, 0, 0), _pl("small", 0, 40, 40)])
    assert check_result(copy.deepcopy(HOLE_DATA), ok) == []
    bad = _result([_pl("host", 0, 0, 0), _pl("small", 0, 15, 40)])  # 구멍 경계 걸침
    assert any(v.startswith("hole:") for v in check_result(copy.deepcopy(HOLE_DATA), bad))


def test_checker_distinguishes_sheet_types():
    """다른 시트 종류의 같은 index는 다른 시트다 — 겹침 오탐 금지."""
    data = copy.deepcopy(BASE)
    data["sheets"] = [
        {"id": "s1", "width": 100, "height": 100, "count": 1, "margin": 0},
        {"id": "s2", "width": 100, "height": 100, "count": 1, "margin": 0},
    ]
    r = _result([_pl("a", 0, 0, 0, sheet_id="s1"), _pl("a", 1, 0, 0, sheet_id="s2")])
    assert check_result(data, r) == []


def test_checker_rejects_forbidden_rotation():
    r = _result([_pl("a", 0, 0, 0, rotation=90.0)])  # rotations=[0]
    assert any(v.startswith("rotation:") for v in check_result(copy.deepcopy(BASE), r))


def test_checker_rejects_bad_instance_and_sheet_index():
    r = _result([_pl("a", 5, 0, 0)])  # quantity=2 → instance 5 불가
    assert any(v.startswith("instance:") for v in check_result(copy.deepcopy(BASE), r))
    r2 = _result([_pl("a", 0, 0, 0, sheet_index=7)])  # count=1 → index 7 불가
    assert any(v.startswith("sheet_index:") for v in check_result(copy.deepcopy(BASE), r2))


def test_checker_rejects_duplicate_placement():
    r = _result([_pl("a", 0, 0, 0), _pl("a", 0, 50, 0)])
    assert any(v.startswith("duplicate:") for v in check_result(copy.deepcopy(BASE), r))


def test_checker_counts_match_quantity():
    r = _result([_pl("a", 0, 0, 0)])  # quantity 2인데 배치 1 + unplaced 0
    assert any(v.startswith("count:") for v in check_result(copy.deepcopy(BASE), r))


def test_double_nesting_is_not_a_hole_violation():
    """구멍 안 파트(mid)의 구멍 안에 또 파트(small) — 이중 중첩은 정상 배치다.
    host의 '외곽 전체'가 mid의 구멍을 덮는다고 hole 위반으로 보면 안 된다."""
    data = {
        "parts": [
            {"id": "host", "outer": [[0, 0], [100, 0], [100, 100], [0, 100]],
             "holes": [[[20, 20], [20, 80], [80, 80], [80, 20]]], "quantity": 1, "rotations": [0]},
            {"id": "mid", "outer": [[0, 0], [40, 0], [40, 40], [0, 40]],
             "holes": [[[10, 10], [10, 30], [30, 30], [30, 10]]], "quantity": 1, "rotations": [0]},
            {"id": "small", "outer": [[0, 0], [10, 0], [10, 10], [0, 10]],
             "quantity": 1, "rotations": [0]},
        ],
        "sheets": [{"id": "s1", "width": 100, "height": 100, "count": 1, "margin": 0}],
        "config": {"tool_diameter": 2.0, "extra_gap": 0.0},
    }
    res = _result([_pl("host", 0, 0, 0), _pl("mid", 0, 30, 30), _pl("small", 0, 45, 45)])
    assert check_result(data, res) == []


def test_hole_containment_tolerates_quantization():
    """많은 꼭짓점의 비정수 좌표 파트: float 면적과 clipper 면적의
    양자화 차이(~0.01mm²)가 hole 위반으로 오탐되면 안 된다."""
    import math

    r = 15.8534
    cx, cy = 50.0017, 49.9983  # 구멍 중앙 부근 (비정수 좌표 유지)
    disc = [
        [cx + r * math.cos(2 * math.pi * k / 16), cy + r * math.sin(2 * math.pi * k / 16)]
        for k in range(16)
    ]
    data = {
        "parts": [
            {
                "id": "host",
                "outer": [[0, 0], [100, 0], [100, 100], [0, 100]],
                "holes": [[[25, 25], [25, 75], [75, 75], [75, 25]]],
                "quantity": 1,
                "rotations": [0],
            },
            {"id": "disc", "outer": disc, "quantity": 1, "rotations": [0]},
        ],
        "sheets": [{"id": "s1", "width": 700, "height": 700, "count": 1, "margin": 0}],
        "config": {"tool_diameter": 6.0, "extra_gap": 0.0},
    }
    res = _result([_pl("host", 0, 500.4183, 30.5273), _pl("disc", 0, 500.4183, 30.5273)])
    assert check_result(data, res) == []


def test_rotation_applied():
    data = {
        "parts": [{"id": "t", "outer": [[0, 0], [20, 0], [20, 80], [0, 80]], "quantity": 1, "rotations": [0, 90]}],
        "sheets": [{"id": "s1", "width": 80, "height": 30, "count": 1, "margin": 0}],
        "config": {"tool_diameter": 0.0, "extra_gap": 0.0},
    }
    r = _result([_pl("t", 0, 80, 5, rotation=90)])
    assert check_result(data, r) == []

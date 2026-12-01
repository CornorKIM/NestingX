import copy

import pytest

from nestengine.geometry import signed_area
from nestengine.io_json import NestInputError, parse_input, result_to_dict, validate_input
from nestengine.model import NestResult, Placement, Unplaced

VALID = {
    "parts": [
        {
            "id": "p1",
            "outer": [[0, 0], [100, 0], [100, 50], [0, 50]],
            "holes": [[[20, 10], [20, 40], [50, 40], [50, 10]]],
            "quantity": 4,
            "rotations": [0, 90, 180, 270],
        }
    ],
    "sheets": [{"id": "s1", "width": 2440, "height": 1220, "count": 5, "margin": 10}],
    "config": {"tool_diameter": 6.0, "extra_gap": 2.0, "curve_tolerance": 0.1, "time_limit_s": 60},
}


def _valid():
    return copy.deepcopy(VALID)


def test_valid_input_parses():
    assert validate_input(_valid()) == []
    parts, sheets, config = parse_input(_valid())
    assert len(parts) == 1 and len(sheets) == 1
    assert parts[0].quantity == 4 and sheets[0].count == 5
    assert config.effective_gap == 8.0
    # 기본값
    data = _valid()
    data["config"] = {"tool_diameter": 6.0}
    _, _, cfg = parse_input(data)
    assert cfg.extra_gap == 0.0 and cfg.time_limit_s == 60.0


def test_missing_parts():
    assert any("parts" in e for e in validate_input({}))


def test_quantity_zero():
    data = _valid()
    data["parts"][0]["quantity"] = 0
    assert any("p1" in e for e in validate_input(data))


def test_sheet_nonpositive():
    data = _valid()
    data["sheets"][0]["width"] = 0
    assert validate_input(data)


def test_rotations_empty():
    data = _valid()
    data["parts"][0]["rotations"] = []
    assert validate_input(data)


def test_validate_zero_area():
    data = _valid()
    data["parts"][0]["outer"] = [[0, 0], [10, 0], [20, 0]]
    assert validate_input(data)


def test_validate_self_intersection():
    data = _valid()
    data["parts"][0]["outer"] = [[0, 0], [4, 4], [4, 0], [0, 4]]
    assert validate_input(data)


def test_outer_normalized_ccw():
    data = _valid()
    data["parts"][0]["outer"] = [[0, 0], [0, 50], [100, 50], [100, 0]]  # CW 입력
    parts, _, _ = parse_input(data)
    assert signed_area(parts[0].outer) > 0
    assert all(signed_area(h) < 0 for h in parts[0].holes)


def test_duplicate_part_ids_rejected():
    data = _valid()
    data["parts"].append(dict(data["parts"][0]))  # 같은 id "p1" 중복
    errs = validate_input(data)
    assert any("p1" in e and "중복" in e for e in errs)


def test_hole_outside_outer_rejected():
    data = _valid()
    # 외곽 100x50 밖으로 걸치는 구멍
    data["parts"][0]["holes"] = [[[80, 10], [80, 40], [120, 40], [120, 10]]]
    assert validate_input(data)


def test_overlapping_holes_rejected():
    data = _valid()
    data["parts"][0]["holes"] = [
        [[10, 10], [10, 40], [40, 40], [40, 10]],
        [[30, 10], [30, 40], [60, 40], [60, 10]],
    ]
    assert validate_input(data)


def test_invalid_raises_with_errors():
    with pytest.raises(NestInputError) as exc:
        parse_input({})
    assert exc.value.errors


def test_result_roundtrip():
    r = NestResult(
        generation=12,
        utilization=0.78,
        placements=[Placement("p1", 0, "s1", 0, 120.5, 44.2, 90.0)],
        unplaced=[Unplaced("p9", 2, "no_space")],
    )
    r.used_utilization = 0.91
    d = result_to_dict(r)
    assert d["generation"] == 12 and d["utilization"] == 0.78
    assert d["used_utilization"] == 0.91
    assert d["placements"][0] == {
        "part_id": "p1", "instance": 0, "sheet_id": "s1",
        "sheet_index": 0, "x": 120.5, "y": 44.2, "rotation": 90.0,
    }
    assert d["unplaced"][0] == {"part_id": "p9", "instance": 2, "reason": "no_space"}


def test_self_intersection_check_is_fast_and_same_as_brute_force():
    """곡선 많은 DXF(외곽 1277점 등)에서 입력 검사만 2.7초 — 모든 변 쌍 비교를 겹치는 쌍만 비교로. 판정은 그대로."""
    import math
    import random
    import time

    from nestengine.io_json import _segments_intersect, _self_intersects

    def brute(ring):
        n = len(ring)
        for i in range(n):
            for j in range(i + 1, n):
                if (j + 1) % n == i or (i + 1) % n == j:
                    continue
                if _segments_intersect(ring[i], ring[(i + 1) % n], ring[j], ring[(j + 1) % n]):
                    return True
        return False

    rng = random.Random(3)
    for _ in range(300):
        n = rng.randint(4, 14)
        ring = [(rng.uniform(0, 100), rng.uniform(0, 100)) for _ in range(n)]
        assert _self_intersects(ring) == brute(ring)
    wavy = [((100 + 2 * math.sin(40 * t)) * math.cos(t), (100 + 2 * math.sin(40 * t)) * math.sin(t))
            for t in (2 * math.pi * k / 3000 for k in range(3000))]  # 곡선 많은 실제 파트 같은 3000점 외곽
    t0 = time.monotonic()
    assert _self_intersects(wavy) is False
    assert time.monotonic() - t0 < 0.3

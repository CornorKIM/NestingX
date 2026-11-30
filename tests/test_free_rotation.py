"""회전 '최적(자유 회전)' — 모양에서 후보 각을 만들어 배치."""

import math

from nestengine.checker import check_result
from nestengine.engine import nest
from nestengine.io_json import parse_input, validate_input
from nestengine.rotation_candidates import free_rotations


def _tilted_rect(w, h, deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    pts = [(0, 0), (w, 0), (w, h), (0, h)]
    rot = [(x * c - y * s, x * s + y * c) for x, y in pts]
    mx, my = min(p[0] for p in rot), min(p[1] for p in rot)
    return [[x - mx, y - my] for x, y in rot]


def test_upright_angle_is_an_auto_candidate():
    """30° 기운 긴 막대 → 똑바로 세우는 각(-30° = 330° 또는 그 +90°k)이 첫 배치 후보에 들어간다."""
    auto, every = free_rotations(_tilted_rect(300, 40, 30))
    # 첫 배치는 '똑바로 세운 방향' 기준 4방향만 — 파트 쌍의 상대각이 4가지로 묶여 미리 계산이 가능하다
    assert len(auto) == 4
    assert all(min(abs((a - 330.0) % 90.0), 90.0 - abs((a - 330.0) % 90.0)) < 0.2 for a in auto)
    assert set(every) == set(auto)  # 세밀한 각은 쓰지 않는다 (GA가 멈춤)
    assert all(0 <= a < 360 for a in every)


def test_free_input_is_valid_and_expands():
    data = {"parts": [{"id": "bar", "outer": _tilted_rect(300, 40, 30), "quantity": 2, "rotations": "free"}],
            "sheets": [{"id": "s", "width": 400, "height": 400, "count": 1, "margin": 0}],
            "config": {"tool_diameter": 4, "time_limit_s": 1}}
    assert validate_input(data) == []
    parts, _, _ = parse_input(data)
    assert len(parts[0].rotations) == 4 and parts[0].auto_rotations == parts[0].rotations


def test_free_rotation_fits_more_than_fixed_angles():
    """30° 기운 300×40 막대 8개: 똑바로 세우면 400×400 한 장에 들어가지만, 0/90/180/270만으로는 못 들어간다."""
    base = {"sheets": [{"id": "s", "width": 400, "height": 400, "count": 1, "margin": 0}],
            "config": {"tool_diameter": 2, "time_limit_s": 3, "seed": 1}}
    bar = _tilted_rect(300, 40, 30)
    fixed = dict(base, parts=[{"id": "bar", "outer": bar, "quantity": 8, "rotations": [0, 90, 180, 270]}])
    free = dict(base, parts=[{"id": "bar", "outer": bar, "quantity": 8, "rotations": "free"}])
    r_fixed, r_free = nest(fixed), nest(free)
    assert check_result(free, r_free) == []
    assert len(r_free["placements"]) > len(r_fixed["placements"])
    assert len(r_free["placements"]) == 8

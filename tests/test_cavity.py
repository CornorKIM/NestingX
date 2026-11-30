"""오목한 곳 끼워 넣기 — 입구가 좁아 밀어 넣을 수는 없지만 안에 놓을 수 있는 공간 (NFP의 진짜 구멍)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nestengine.checker import check_result  # noqa: E402
from nestengine.engine import nest  # noqa: E402
from nestengine.geometry import signed_area  # noqa: E402
from nestengine.nfp import nfp  # noqa: E402
from nestengine.offset import inflate  # noqa: E402

# 입구가 좁은 ㄷ자 (100 x 100, 안쪽 공간 60 x 60, 입구 폭 10)
C_NARROW = [(0, 0), (100, 0), (100, 100), (55, 100), (55, 80), (80, 80), (80, 20), (20, 20), (20, 80),
            (45, 80), (45, 100), (0, 100)]
SQUARE = [(0, 0), (40, 0), (40, 40), (0, 40)]


def _grow(r, d=3.0):
    return max(inflate([r], d), key=lambda q: abs(signed_area(q)))


def test_nfp_keeps_real_cavity_hole():
    rings = nfp(_grow(C_NARROW), _grow(SQUARE))
    holes = [r for r in rings if signed_area(r) < 0]
    assert len(holes) == 1                                  # 안쪽 공간에 놓을 수 있는 자리


def test_nfp_of_convex_shapes_has_no_hole():
    rings = nfp(_grow(SQUARE), _grow(SQUARE))
    assert all(signed_area(r) > 0 for r in rings)          # 가짜 구멍은 메운다


def test_small_part_goes_into_narrow_cavity():
    data = {"parts": [{"id": "C", "outer": [list(p) for p in C_NARROW], "rotations": [0]},
                      {"id": "Q", "outer": [list(p) for p in SQUARE], "rotations": [0]}],
            "sheets": [{"id": "S", "width": 110, "height": 110, "count": 1, "margin": 0}],
            "config": {"tool_diameter": 6, "time_limit_s": 2, "seed": 1}}
    r = nest(data)
    assert check_result(data, r) == []
    assert not r["unplaced"]                                 # 원판에 ㄷ자만 들어가는데 사각형도 안쪽에

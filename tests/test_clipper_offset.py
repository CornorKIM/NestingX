from pytest import approx

from nestengine.clipper_util import area_of, difference, union
from nestengine.geometry import bbox
from nestengine.model import Part
from nestengine.offset import inflate, prepare_part

A = [(0.0, 0.0), (4.0, 0.0), (4.0, 4.0), (0.0, 4.0)]
B = [(2.0, 0.0), (6.0, 0.0), (6.0, 4.0), (2.0, 4.0)]


def test_union_area():
    assert abs(area_of(union([A, B])) - 24.0) < 1e-6


def test_difference_hole():
    outer = [(0, 0), (10, 0), (10, 10), (0, 10)]
    inner = [(3, 3), (7, 3), (7, 7), (3, 7)]
    assert abs(area_of(difference([outer], [inner])) - 84.0) < 1e-6


def test_inflate_grow():
    assert bbox(inflate([A], 1.0)[0]) == approx((-1, -1, 5, 5))


def test_inflate_shrink():
    assert abs(area_of(inflate([A], -1.0)) - 4.0) < 1e-6


def test_prepare_part():
    p = Part(
        id="p",
        outer=[(0, 0), (10, 0), (10, 10), (0, 10)],
        holes=([(2, 2), (2, 8), (8, 8), (8, 2)],),
    )
    pp = prepare_part(p, 1.0)
    assert bbox(pp.comp_outer) == approx((-1, -1, 11, 11))
    assert bbox(pp.comp_holes[0]) == approx((3, 3, 7, 7))
    assert pp.area == 100.0


def test_prepare_part_hole_vanishes():
    p = Part(
        id="p",
        outer=[(0, 0), (10, 0), (10, 10), (0, 10)],
        holes=([(4, 4), (4, 5), (5, 5), (5, 4)],),
    )
    pp = prepare_part(p, 1.0)
    assert pp.comp_holes == ()


def _circle(r, n, cx=0.0, cy=0.0):
    import math
    return [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def test_coarse_outer_reduces_curved_convex_outline():
    """곡선이 많은 볼록 외곽(글자·원)은 볼록 껍질 자체가 점이 많다 — 실사용 525점 → NFP가 수 분.
    계산용 외곽은 목표 점 수 안팎으로 줄고, 원래 외곽을 빠짐없이 감싸며, 최대 단계(2mm) 남짓만 커진다."""
    from nestengine.clipper_util import difference
    from nestengine.geometry import ensure_ccw, signed_area
    from nestengine.offset import SIMPLIFY_TARGET, _coarse_outer

    ring = ensure_ccw(_circle(200, 1000))
    coarse = _coarse_outer(ring)
    assert len(coarse) <= 60  # 1000점 → 목표(SIMPLIFY_TARGET) 안팎
    outside = difference([ring], [coarse])
    assert sum(abs(signed_area(r)) for r in outside) < 1.0  # 원래 외곽이 거의 전부 안에
    assert abs(signed_area(coarse)) - abs(signed_area(ring)) < 2 * 3.1416 * 200 * 2.2  # 둘레 × 최대 단계(2mm) 남짓


def test_coarse_outer_keeps_long_straight_edges_exact():
    """곧은 바깥 변은 정확히 그대로 — 딱 맞는 배치(593mm × 4 = 2440mm 같은)를 놓치지 않게."""
    from nestengine.geometry import ensure_ccw
    from nestengine.offset import _coarse_outer

    arc = [(593 + 30 * __import__("math").sin(__import__("math").pi * i / 400), 300 * i / 400) for i in range(401)]
    ring = ensure_ccw([(0, 0)] + arc + [(0, 300)])  # 왼쪽 곧은 변 + 오른쪽 물결
    coarse = _coarse_outer(ring)
    xs = [p[0] for p in coarse]
    assert min(xs) >= -1e-6  # 왼쪽 곧은 변(x=0)은 밀려나지 않음


def test_prepare_part_coarsens_curved_hole_inside_real_hole():
    """곡선 구멍(실사용 283점)은 '구멍 안에 넣기' 계산이 수 분 — 계산용 구멍은 점을 줄이되 실제 구멍 안쪽에만."""
    from nestengine.clipper_util import difference
    from nestengine.geometry import signed_area
    from nestengine.offset import SIMPLIFY_TARGET

    hole = _circle(100, 600, 200, 200)
    part = Part(id="ring", outer=[(0, 0), (400, 0), (400, 400), (0, 400)], holes=[hole])
    prep = prepare_part(part, 3.0)
    assert len(prep.comp_holes) == 1
    ch = prep.comp_holes[0]
    assert len(ch) <= 60  # 616점 → 목표(SIMPLIFY_TARGET) 안팎
    exact = inflate([hole], -3.0)[0]  # 줄이지 않은 계산용 구멍
    assert sum(abs(signed_area(r)) for r in difference([ch], [exact])) < 1e-3  # 실제보다 바깥으로 나가지 않음
    assert abs(signed_area(exact)) - abs(signed_area(ch)) < 2 * 3.1416 * 100 * 2.2  # 최대 단계(2mm) 남짓만 작아짐

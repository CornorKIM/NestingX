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

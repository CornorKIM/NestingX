from nestengine.geometry import (
    bbox,
    ensure_ccw,
    point_in_ring,
    rotate_deg,
    signed_area,
    simplify,
    translate,
)

SQ = [(0.0, 0.0), (4.0, 0.0), (4.0, 3.0), (0.0, 3.0)]


def test_signed_area_ccw_positive():
    assert signed_area(SQ) == 12.0


def test_signed_area_cw_negative():
    assert signed_area(list(reversed(SQ))) == -12.0


def test_ensure_ccw():
    assert signed_area(ensure_ccw(list(reversed(SQ)))) > 0


def test_bbox():
    assert bbox(SQ) == (0.0, 0.0, 4.0, 3.0)


def test_translate():
    assert translate(SQ, 1, 2)[2] == (5.0, 5.0)


def test_rotate_90():
    ((x, y),) = rotate_deg([(1.0, 0.0)], 90.0)
    assert abs(x) < 1e-9 and abs(y - 1) < 1e-9


def test_simplify_collinear():
    ring = [(0, 0), (2, 0), (4, 0), (4, 4), (0, 4)]
    assert simplify(ring, 0.01) == [(0, 0), (4, 0), (4, 4), (0, 4)]


def test_point_in_ring():
    assert point_in_ring((2, 1.5), SQ) and not point_in_ring((5, 1), SQ)
    assert point_in_ring((4, 1.5), SQ)  # 경계 포함

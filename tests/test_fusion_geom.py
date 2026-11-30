import math

import pytest

from nestengine.geometry import rotate_deg, translate
from nestfusion.geom import apply_matrix, face_frame, project_loop, placement_matrix, to_local


def _det3(a, b, c):
    return (a[0] * (b[1] * c[2] - b[2] * c[1])
            - a[1] * (b[0] * c[2] - b[2] * c[0])
            + a[2] * (b[0] * c[1] - b[1] * c[0]))


def test_frame_is_right_handed_orthonormal():
    f = face_frame((1, 2, 3), (0, 0, 2), (3, 0.5, 0))  # 정규화 안 된 입력, u가 n과 직교 아님 아님
    for vec in (f.u, f.v, f.n):
        assert math.isclose(sum(c * c for c in vec), 1.0, rel_tol=1e-9)
    assert abs(sum(a * b for a, b in zip(f.u, f.n))) < 1e-9
    assert _det3(f.u, f.v, f.n) == pytest.approx(1.0)


def test_top_face_projection_matches_xy_in_mm():
    f = face_frame((0, 0, 1), (0, 0, 1), (1, 0, 0))  # cm 단위
    pts = project_loop(f, [(0, 0, 1), (10, 0, 1), (10, 5, 1)])
    assert pts == [pytest.approx((0, 0)), pytest.approx((100, 0)), pytest.approx((100, 50))]


def test_bottom_face_is_seen_from_below():
    # 아래 면(법선 -Z)에서 본 모양: x는 그대로, y는 뒤집힘 (아래에서 올려다본 실제 모양)
    f = face_frame((0, 0, 0), (0, 0, -1), (1, 0, 0))
    (x, y), = project_loop(f, [(1, 2, 0)])
    assert (x, y) == pytest.approx((10, -20))


def _check_consistency(frame, face_pts_cm, interior_pt_cm, rot, x, y, offset):
    loop2d = project_loop(frame, face_pts_cm)
    minx = min(p[0] for p in loop2d)
    miny = min(p[1] for p in loop2d)
    local = translate(loop2d, -minx, -miny)
    expected = translate(rotate_deg(local, rot), x + offset, y)  # 엔진 배치 규약 (mm)
    m = placement_matrix(frame, minx, miny, rot, x, y, offset)
    for p, (ex, ey) in zip(face_pts_cm, expected):
        qx, qy, qz = apply_matrix(m, p)
        assert (qx * 10, qy * 10, qz * 10) == pytest.approx((ex, ey, 0), abs=1e-6)
    assert apply_matrix(m, interior_pt_cm)[2] < 0  # 바디는 기준면 아래(z<0)
    rows = [m[0:3], m[4:7], m[8:11]]
    assert _det3(*rows) == pytest.approx(1.0)  # 거울상 없음


def test_placement_matrix_top_face():
    f = face_frame((0, 0, 1.8), (0, 0, 1), (1, 0, 0))
    face = [(2, 3, 1.8), (12, 3, 1.8), (12, 8, 1.8), (2, 8, 1.8)]
    _check_consistency(f, face, (5, 5, 0.9), rot=90, x=120.0, y=15.0, offset=650.0)


def test_placement_matrix_tilted_face():
    n = (1, 1, 1)
    f = face_frame((1, 1, 1), n, (1, -1, 0))
    o = f.o
    face = [tuple(o[i] + 3 * f.u[i] + 2 * f.v[i] for i in range(3)),
            tuple(o[i] - 1 * f.u[i] + 4 * f.v[i] for i in range(3)),
            tuple(o[i] + 0.5 * f.u[i] - 2 * f.v[i] for i in range(3))]
    interior = tuple(o[i] - 0.5 * f.n[i] for i in range(3))
    _check_consistency(f, face, interior, rot=30, x=7.5, y=42.0, offset=0.0)


def test_to_local_depth_along_normal():
    f = face_frame((0, 0, 0), (0, 0, 1), (1, 0, 0))
    assert to_local(f, (0, 0, -1.8))[2] == pytest.approx(-1.8)


# ---------------- 스케치 프로파일 (D3)
def test_chain_segments_joins_reversed_pieces():
    from nestfusion.geom import chain_segments

    segs = [[(0, 0), (10, 0)], [(10, 10), (10, 0)], [(10, 10), (0, 10)], [(0, 0), (0, 10)]]
    ring = chain_segments(segs)
    assert len(ring) == 4 and ring[0] == (0, 0) and set(ring) == {(0, 0), (10, 0), (10, 10), (0, 10)}


def test_chain_segments_single_closed_curve_and_errors():
    import pytest

    from nestfusion.geom import chain_segments

    circle = [(1, 0), (0, 1), (-1, 0), (0, -1), (1, 0)]
    assert len(chain_segments([circle])) == 4
    with pytest.raises(ValueError):
        chain_segments([[(0, 0), (1, 0)], [(5, 5), (6, 6)]])


def test_drop_filled_holes():
    from nestfusion.geom import drop_filled_holes

    frame = {"name": "테", "outer": [(0, 0), (100, 0), (100, 100), (0, 100)],
             "holes": [[(30, 30), (70, 30), (70, 70), (30, 70)]]}
    disk = {"name": "구멍 채움", "outer": [(30, 30), (70, 30), (70, 70), (30, 70)], "holes": []}
    other = {"name": "다른 파트", "outer": [(200, 0), (240, 0), (240, 40), (200, 40)], "holes": []}
    assert [i["name"] for i in drop_filled_holes([frame, disk, other])] == ["테", "다른 파트"]

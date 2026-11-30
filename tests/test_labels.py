"""C3 파트 번호 각인 — 글자 위치(재료 안쪽)와 크기 계산."""

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nestengine.geometry import point_in_ring  # noqa: E402
from nestengine.labels import label_text, place_label  # noqa: E402


def rect(w, h, x0=0, y0=0):
    return [[x0, y0], [x0 + w, y0], [x0 + w, y0 + h], [x0, y0 + h]]


def test_label_text():
    assert label_text("브래킷", 0, 1) == "브래킷"
    assert label_text("브래킷", 2, 5) == "브래킷-3"
    assert label_text("it's", 0, 1) == "it’s"           # Fusion 문자식의 따옴표와 겹치지 않게


def test_label_sits_in_material_not_in_the_hole():
    # 가운데 큰 구멍이 있는 사각 테 → 글자는 구멍이 아닌 테 위에
    outer = rect(200, 200)
    hole = rect(140, 140, 30, 30)
    lab = place_label(outer, [hole], 0, 0, 0, "A-1", max_height=10)
    assert lab is not None
    pt = (lab["cx"], lab["cy"])
    assert point_in_ring(pt, outer) and not point_in_ring(pt, hole)
    # 글자 상자의 네 모서리가 모두 재료(테 폭 30) 안
    hw, hh = lab["width"] / 2, lab["height"] / 2
    for sx in (-1, 1):
        for sy in (-1, 1):
            c = (lab["cx"] + sx * hw, lab["cy"] + sy * hh)
            assert point_in_ring(c, outer) and not point_in_ring(c, hole)


def test_label_follows_rotation_and_position():
    outer = rect(300, 40)
    lab = place_label(outer, [], 90, 500, 100, "P", max_height=10)
    # 90° 회전 후 (−40..0, 0..300) → +500,+100 → x 460..500, y 100..400
    assert 460 < lab["cx"] < 500 and 100 < lab["cy"] < 400
    assert math.isclose(lab["cx"], 480, abs_tol=3)


def test_height_is_capped_and_small_parts_skipped():
    big = place_label(rect(500, 500), [], 0, 0, 0, "BIG", max_height=10)
    assert math.isclose(big["height"], 10)
    tiny = place_label(rect(4, 4), [], 0, 0, 0, "VERY-LONG-NAME-12", max_height=10, min_height=2)
    assert tiny is None                                      # 들어갈 자리가 없으면 건너뜀


def test_long_text_gets_smaller():
    a = place_label(rect(120, 30), [], 0, 0, 0, "A", max_height=20)
    b = place_label(rect(120, 30), [], 0, 0, 0, "ABCDEFGHIJKL", max_height=20)
    assert b["height"] < a["height"] and b["width"] <= 120

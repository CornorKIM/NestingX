"""CAM 셋업 원점 계산·선택 로직 (adsk 무의존)."""

import pytest

from nestfusion.camsetup import (
    choice_candidates,
    find_product,
    first_accepted,
    order_box_point_candidates,
    pick_stock_point_mode,
    set_choice,
    sheet_origin_cm,
    stock_point_candidates,
    unquote,
    wcs_matches,
)


def test_choice_candidates_uses_both_lists_values_first():
    # getChoices()가 (이름, 값)을 어느 순서로 주든 둘 다 후보로 쓴다
    assert choice_candidates(["Model orientation", "Select Z axis"], ["model", "axesZX"]) == \
        ["model", "axesZX", "Model orientation", "Select Z axis"]
    assert choice_candidates(["a", "b"], ["b", "c"]) == ["b", "c", "a"]  # 중복 제거


def test_first_accepted_skips_values_fusion_rejects():
    accepted = []

    def setter(v):
        if v != "stockPoint":
            raise RuntimeError("3 : Invalid enumeration value.")
        accepted.append(v)

    assert first_accepted(["Stock box point", "stockPoint", "x"], setter) == "stockPoint"
    assert accepted == ["stockPoint"]
    assert first_accepted(["Stock box point"], setter) is None


def test_stock_point_candidates_keep_all_matches():
    vals = ["modelOrigin", "Stock box point", "stockPoint", "modelPoint"]
    assert stock_point_candidates(vals) == ["Stock box point", "stockPoint"]


class _Products:
    """Fusion Products 대역: 없는 제품을 찾으면 None이 아니라 예외를 낸다 (실제 동작, nestkit.log 확인)."""

    def __init__(self, have):
        self.have = have

    def itemByProductType(self, product_type):
        if product_type in self.have:
            return self.have[product_type]
        raise RuntimeError("3 : failed to find product")


def test_find_product_returns_none_when_fusion_raises():
    assert find_product(_Products({}), "CAMProductType") is None


def test_find_product_returns_existing_product():
    cam = object()
    assert find_product(_Products({"CAMProductType": cam}), "CAMProductType") is cam


def test_origin_top_is_sheet_corner_on_top_face():
    # 두 번째 원판: X 오프셋 2490mm, 두께 18mm, Z0 = 윗면
    assert sheet_origin_cm(2490.0, 18.0, "top") == pytest.approx((249.0, 0.0, 0.0))


def test_origin_bottom_is_sheet_corner_on_bottom_face():
    assert sheet_origin_cm(0.0, 18.0, "bottom") == pytest.approx((0.0, 0.0, -1.8))


def test_origin_rejects_unknown_z_mode():
    with pytest.raises(ValueError):
        sheet_origin_cm(0.0, 18.0, "middle")


def test_pick_stock_point_mode_from_runtime_choices():
    values = ["modelOrigin", "selectedPoint", "stockPoint", "modelPoint", "fromArrange"]
    assert pick_stock_point_mode(values) == "stockPoint"
    assert pick_stock_point_mode(["origin", "stock box point", "model box point"]) == "stock box point"
    assert pick_stock_point_mode(["modelOrigin", "modelPoint"]) is None


def test_box_point_candidates_prefer_requested_face_and_keep_all():
    values = ["center", "bottom center", "top center", "top 1", "bottom 1", "front"]
    top = order_box_point_candidates(values, "top")
    assert set(top) == set(values) and top[0].startswith("top")
    assert top.index("top center") > top.index("top 1")  # 중심보다 모서리 후보 먼저
    bottom = order_box_point_candidates(values, "bottom")
    assert bottom[0].startswith("bottom")


def test_box_point_candidates_put_preferred_first():
    values = ["top 1", "top 2", "top 3"]
    assert order_box_point_candidates(values, "top", preferred="top 3")[0] == "top 3"


def test_wcs_matches_origin_and_axes():
    target = (249.0, 0.0, 0.0)
    assert wcs_matches((249.0, 0.0, 0.0), (1, 0, 0), (0, 1, 0), target)
    assert not wcs_matches((249.0, 122.0, 0.0), (1, 0, 0), (0, 1, 0), target)   # 다른 모서리
    assert not wcs_matches((249.0, 0.0, 0.0), (0, 1, 0), (-1, 0, 0), target)    # 축이 돌아감


# ---- 실제 Fusion 로그(2026-11-16)로 확인된 형태 ----
def test_runtime_values_come_quoted_and_are_unquoted():
    names = ["모형 원점", "스톡 상자 점"]
    values = ["'modelOrigin'", "'stockPoint'"]
    assert unquote("'bottom 1'") == "bottom 1" and unquote("top 1") == "top 1"
    cands = choice_candidates(names, values)
    assert cands == ["modelOrigin", "stockPoint", "모형 원점", "스톡 상자 점"]
    assert pick_stock_point_mode(cands) == "stockPoint"


class _Param:
    def __init__(self):
        self.expression = None


class _CV:
    def __init__(self, accept):
        self.accept, self._v = accept, None

    @property
    def value(self):
        return self._v

    @value.setter
    def value(self, v):
        if not self.accept:
            raise RuntimeError("3 : Invalid enumeration value.")
        self._v = v


def test_set_choice_uses_value_then_expression():
    p, cv = _Param(), _CV(accept=True)
    set_choice(p, cv, "bottom 1")
    assert cv.value == "bottom 1" and p.expression is None
    p, cv = _Param(), _CV(accept=False)
    set_choice(p, cv, "bottom 1")
    assert p.expression == "'bottom 1'"


def test_wcs_in_document_mm_also_matches():
    # 원판 두께 15mm, 아랫면 모서리 목표 (0, 0, -1.5)cm — Fusion이 mm로 (0, 0, -15) 를 돌려줘도 맞음
    assert wcs_matches((0.0, 0.0, -15.0), (1, 0, 0), (0, 1, 0), (0.0, 0.0, -1.5))
    assert wcs_matches((0.0, 0.0, -1.5), (1, 0, 0), (0, 1, 0), (0.0, 0.0, -1.5))
    assert not wcs_matches((610.0, 1220.0, 0.0), (1, 0, 0), (0, 1, 0), (0.0, 0.0, -1.5))   # 윗면 중심
    assert not wcs_matches((0.0, 0.0, 0.0), (1, 0, 0), (0, 1, 0), (0.0, 0.0, -1.5))        # 윗면 모서리


def test_box_point_order_with_runtime_values():
    vals = choice_candidates([], ["'top center'", "'top 1'", "'center'", "'bottom center'", "'bottom 1'", "'bottom side 1'"])
    order = order_box_point_candidates(vals, "bottom")
    assert order[0] == "bottom 1" and order.index("bottom center") > order.index("bottom side 1")

"""A2·D1 — 적용 결과 추적·되돌리기 규칙 (adsk 무의존)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nestfusion.results import delete_rank, is_single_component_error, latest_group, new_apply_id  # noqa: E402


def test_apply_ids_sort_by_time():
    a = new_apply_id(9, now=1_800_000_000)
    b = new_apply_id(10, now=1_800_000_000)
    c = new_apply_id(0, now=1_800_000_001)
    assert sorted([c, b, a]) == [a, b, c]


def test_latest_group_picks_newest():
    last, ents, others = latest_group([("2026-1", "a"), ("2026-2", "b"), ("2026-2", "c"), ("2026-0", "d")])
    assert last == "2026-2" and ents == ["b", "c"] and others == 2
    assert latest_group([]) == (None, [], 0)


def test_delete_order():
    types = ["adsk::fusion::Sketch", "adsk::fusion::BRepBody", "adsk::fusion::ExtrudeFeature",
             "adsk::fusion::Occurrence", "adsk::fusion::BaseFeature"]
    assert sorted(types, key=delete_rank) == ["adsk::fusion::Occurrence", "adsk::fusion::ExtrudeFeature",
                                              "adsk::fusion::BaseFeature", "adsk::fusion::BRepBody",
                                              "adsk::fusion::Sketch"]


def test_part_document_error_is_recognized():
    assert is_single_component_error(RuntimeError(
        "3 : Failed to create component: 부품 디자인 문서는 하나의 구성요소만 포함할 수 있습니다."))
    assert is_single_component_error(RuntimeError("Part design documents can contain only one component"))
    assert not is_single_component_error(RuntimeError("3 : something else"))

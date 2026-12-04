"""컴포넌트(그룹)를 골랐을 때 하위 구성요소 안의 바디까지 모두 찾는다 (Fusion 없이, 가짜 객체로)."""

from types import SimpleNamespace as NS

from nestfusion.assembly import occurrence_bodies, part_name


def body(name, visible=True):
    return NS(name=name, isVisible=visible)


def occ(name, bodies=(), children=(), visible=True, comp_name=None):
    return NS(name=name, isVisible=visible, bRepBodies=list(bodies), childOccurrences=list(children),
              component=NS(name=comp_name or name.split(":")[0]))


def test_group_of_components_gives_all_child_bodies():
    a, b = body("본체1"), body("본체1")
    group = occ("bottom plate:1", children=[occ("구성요소164:1", [a]), occ("구성요소165:1", [b])])
    assert occurrence_bodies(group) == [a, b]


def test_nested_groups_and_own_bodies():
    own, deep = body("판"), body("깊은 판")
    group = occ("g:1", [own], [occ("h:1", children=[occ("k:1", [deep])])])
    assert occurrence_bodies(group) == [own, deep]


def test_hidden_bodies_and_components_are_skipped():
    shown, hidden, in_hidden = body("a"), body("b", visible=False), body("c")
    group = occ("g:1", [shown, hidden], [occ("x:1", [in_hidden], visible=False)])
    assert occurrence_bodies(group) == [shown]


def test_part_name_uses_component_when_body_name_is_generic():
    c = NS(name="구성요소158", bRepBodies=[body("본체1")])
    assert part_name("본체1", c) == "구성요소158"


def test_part_name_keeps_body_name_when_component_has_several_bodies():
    c = NS(name="ball", bRepBodies=[body("본체1"), body("본체2")])
    assert part_name("본체2", c) == "ball 본체2"


def test_part_name_without_component():
    assert part_name("옆판", None) == "옆판"

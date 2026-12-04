"""어셈블리(컴포넌트 묶음)에서 바디 모으기·파트 이름 짓기 — adsk 없이 속성만 쓴다 (테스트 가능)."""

from __future__ import annotations

GENERIC_PREFIXES = ("본체", "Body", "body")


def occurrence_bodies(occ) -> list:
    """이 컴포넌트와 그 아래 모든 하위 컴포넌트의 보이는 바디 (숨긴 컴포넌트·바디는 뺀다)."""
    if not getattr(occ, "isVisible", True):
        return []
    found = [b for b in occ.bRepBodies if getattr(b, "isVisible", True)]
    for child in occ.childOccurrences:
        found.extend(occurrence_bodies(child))
    return found


def part_name(body_name: str, component) -> str:
    """'본체1'처럼 이름이 의미 없으면 컴포넌트 이름을 쓴다. 컴포넌트에 바디가 여럿이면 둘을 붙인다."""
    if component is None:
        return body_name
    comp = component.name
    if sum(1 for _ in component.bRepBodies) > 1:
        return f"{comp} {body_name}"
    if body_name.startswith(GENERIC_PREFIXES):
        return comp
    return body_name

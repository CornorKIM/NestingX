"""Fusion에 적용한 결과의 추적·되돌리기 규칙 — adsk 무의존 (단위 테스트 대상).

적용할 때 만든 것(결과 컴포넌트, 또는 부품 디자인 문서라면 루트에 만든 바디·스케치·피처)에
속성(attribute) ATTR_GROUP/ATTR_APPLY = 적용 번호 를 붙여 두고, 되돌릴 때 가장 최근 번호의 것을 지운다.
속성은 문서에 저장되므로 Fusion을 껐다 켜도 되돌릴 수 있다.
"""

from __future__ import annotations

import time

ATTR_GROUP = "NestKit"
ATTR_APPLY = "apply"
SETUPS_PREFIX = "setups-"

# 지우는 순서: 컴포넌트 → 피처(돌출·기본 피처) → 바디 → 스케치 (피처가 먼저 사라져야 스케치를 지워도 오류가 없다)
_RANK = (("Occurrence", 0), ("Feature", 1), ("BRepBody", 2), ("Sketch", 3))


def new_apply_id(counter: int, now: float | None = None) -> str:
    """시간순으로 정렬되는 적용 번호 (예: 20261118-153012-0003)."""
    t = time.localtime(time.time() if now is None else now)
    return time.strftime("%Y%m%d-%H%M%S", t) + f"-{counter:04d}"


def delete_rank(object_type: str) -> int:
    for key, rank in _RANK:
        if key in object_type:
            return rank
    return 9


def latest_group(pairs) -> tuple[str | None, list, int]:
    """[(적용 번호, 개체)] → (가장 최근 번호, 그 개체들, 그 밖의 적용 수)."""
    groups: dict[str, list] = {}
    for apply_id, ent in pairs:
        groups.setdefault(apply_id, []).append(ent)
    if not groups:
        return None, [], 0
    last = max(groups)
    return last, groups[last], len(groups) - 1


def is_single_component_error(err: Exception) -> bool:
    """부품 디자인 문서에 컴포넌트를 추가하려다 난 오류인지 (한국어·영어 메시지)."""
    msg = str(err)
    return "하나의 구성요소" in msg or "only one component" in msg.lower() or "part design" in msg.lower()

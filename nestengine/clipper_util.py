"""pyclipper 래퍼 — mm float ↔ 정수 스케일 변환과 불리언/민코프스키 연산."""

from __future__ import annotations

import pyclipper

from .geometry import signed_area
from .model import Ring

SCALE = 1000  # 0.001mm 정밀도


def to_clip(ring: Ring) -> list[tuple[int, int]]:
    return [(round(x * SCALE), round(y * SCALE)) for x, y in ring]


def from_clip(path) -> Ring:
    return [(x / SCALE, y / SCALE) for x, y in path]


def _execute(subject: list[Ring], clip: list[Ring], clip_type: int) -> list[Ring]:
    pc = pyclipper.Pyclipper()
    if subject:
        pc.AddPaths([to_clip(r) for r in subject], pyclipper.PT_SUBJECT, True)
    if clip:
        pc.AddPaths([to_clip(r) for r in clip], pyclipper.PT_CLIP, True)
    solution = pc.Execute(clip_type, pyclipper.PFT_NONZERO, pyclipper.PFT_NONZERO)
    return [from_clip(p) for p in solution]


def union(rings: list[Ring]) -> list[Ring]:
    return _execute(rings, [], pyclipper.CT_UNION)


def difference(subject: list[Ring], clip: list[Ring]) -> list[Ring]:
    return _execute(subject, clip, pyclipper.CT_DIFFERENCE)


def intersection(a: list[Ring], b: list[Ring]) -> list[Ring]:
    return _execute(a, b, pyclipper.CT_INTERSECTION)


def minkowski_sum(pattern: Ring, path: Ring) -> list[Ring]:
    solution = pyclipper.MinkowskiSum(to_clip(pattern), to_clip(path), True)
    return [from_clip(p) for p in solution]


def area_of(rings: list[Ring]) -> float:
    """signed 면적 합 — 구멍(CW) 링은 음수로 기여."""
    return sum(signed_area(r) for r in rings)


def clip_polylines(rings: list[Ring], clip: list[Ring], clip_type: int) -> list[Ring]:
    """닫힌 링들의 '경계'를 열린 폴리라인으로 취급해 clip 영역과 불리언.

    반환되는 열린 폴리라인의 끝점들은 경계 교점 — 배치 후보점으로 쓴다.
    """
    if not rings:
        return []
    try:
        pc = pyclipper.Pyclipper()
        for r in rings:
            pc.AddPath(to_clip(list(r) + [r[0]]), pyclipper.PT_SUBJECT, False)
        if clip:
            pc.AddPaths([to_clip(r) for r in clip], pyclipper.PT_CLIP, True)
        tree = pc.Execute2(clip_type, pyclipper.PFT_NONZERO, pyclipper.PFT_NONZERO)
    except pyclipper.ClipperException:
        # 퇴화(면적 0) clip 경로 등 — 후보 보강을 생략할 뿐 정확성에는 영향 없음
        return []
    return [from_clip(p) for p in pyclipper.OpenPathsFromPolyTree(tree)]


def point_state(pt: tuple[float, float], rings: list[Ring]) -> int:
    """점의 영역 상태 (정수 좌표로 정확 판정).

    반환: 1 = 영역 내부(strict), 0 = 어떤 링의 경계 위, -1 = 외부.
    링 방향 규약: 외곽 CCW(+), 구멍 CW(−) — nonzero winding.
    """
    ptc = (round(pt[0] * SCALE), round(pt[1] * SCALE))
    winding = 0
    on_boundary = False
    for ring in rings:
        r = pyclipper.PointInPolygon(ptc, to_clip(ring))
        if r == -1:  # on this ring's boundary
            on_boundary = True
        elif r == 1:
            winding += 1 if signed_area(ring) > 0 else -1
    if winding > 0:
        return 1  # 어떤 링이 strict하게 포함 → 경계 접촉 여부와 무관하게 내부
    return 0 if on_boundary else -1

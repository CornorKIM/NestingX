"""가공 여유 오프셋 — 배치 계산용 팽창/수축 형상 준비."""

from __future__ import annotations

from dataclasses import dataclass

import pyclipper

from .clipper_util import SCALE, from_clip, intersection, to_clip
from .geometry import ensure_ccw, ensure_cw, signed_area, simplify
from .model import Part, Ring


def inflate(rings: list[Ring], delta: float) -> list[Ring]:
    """닫힌 폴리곤 오프셋. delta>0 팽창, delta<0 수축. JT_MITER."""
    po = pyclipper.PyclipperOffset()
    po.AddPaths([to_clip(r) for r in rings], pyclipper.JT_MITER, pyclipper.ET_CLOSEDPOLYGON)
    solution = po.Execute(delta * SCALE)
    return [from_clip(p) for p in solution]


@dataclass
class PreparedPart:
    part: Part
    comp_outer: Ring          # 외곽을 half_gap 팽창한 계산용 형상 (CCW)
    comp_holes: tuple[Ring, ...]  # 구멍을 half_gap 수축한 계산용 형상 (CCW), 소멸 시 제외
    area: float               # 원본 외곽 면적 (양수)


# 꼭짓점이 많은 외곽(물결·곡선)은 NFP 계산이 꼭짓점 수의 제곱으로 느려진다 (286개 → 한 번에 10초).
# 계산용 외곽만 바깥쪽으로 단순화한다: RDP로 줄인 뒤 같은 폭만큼 팽창 → 원래 외곽을 반드시 감싼다
# (겹침 없음, 파트 사이가 최대 2×폭 더 벌어질 뿐). 실제 출력 형상은 원본 그대로.
SIMPLIFY_MIN_VERTICES = 48
SIMPLIFY_STEPS = (0.5, 1.0)    # mm — 이 순서로 시도
SIMPLIFY_TARGET = 120          # 이 꼭짓점 수 이하가 되면 멈춤


def convex_hull(ring: Ring) -> Ring:
    """볼록 껍질 (CCW, monotone chain)."""
    pts = sorted(set(ring))
    if len(pts) < 3:
        return list(pts)

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lo: list = []
    up: list = []
    for p in pts:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], p) <= 0:
            lo.pop()
        lo.append(p)
    for p in reversed(pts):
        while len(up) >= 2 and cross(up[-2], up[-1], p) <= 0:
            up.pop()
        up.append(p)
    return lo[:-1] + up[:-1]


def _coarse_outer(ring: Ring) -> Ring:
    """꼭짓점을 줄인, 원래 외곽을 감싸는 계산용 외곽.

    줄인 뒤 eps만큼 팽창하면 원래 외곽을 감싸지만 곧은 바깥 변까지 eps 밀려나 딱 맞는 배치를 놓친다
    (593mm 파트 4개가 2440mm에 못 들어감). 원래 외곽의 볼록 껍질로 다시 잘라 껍질 위의 곧은 변은
    정확히 되돌린다 — 외곽 ⊆ 팽창 ∩ 껍질 이므로 여전히 감싼다.
    """
    if len(ring) <= SIMPLIFY_MIN_VERTICES:
        return ring
    hull = ensure_ccw(convex_hull(ring))
    best = ring
    for eps in SIMPLIFY_STEPS:
        s = simplify(ring, eps)
        if len(s) < 3:
            break
        grown = inflate([ensure_ccw(s)], eps)
        if not grown:
            break
        clipped = intersection([ensure_ccw(max(grown, key=lambda r: abs(signed_area(r))))], [hull])
        if not clipped:
            break
        best = ensure_ccw(max(clipped, key=lambda r: abs(signed_area(r))))
        if len(best) <= SIMPLIFY_TARGET:
            break
    return best if len(best) < len(ring) else ring


def prepare_part(part: Part, half_gap: float) -> PreparedPart:
    outer_ccw = ensure_ccw(list(part.outer))
    inflated = inflate([outer_ccw], half_gap) if half_gap != 0 else [outer_ccw]
    comp_outer = max(inflated, key=lambda r: abs(signed_area(r)))
    comp_outer = _coarse_outer(ensure_ccw(comp_outer))

    comp_holes: list[Ring] = []
    for hole in part.holes:
        shrunk = inflate([ensure_ccw(list(hole))], -half_gap) if half_gap != 0 else [ensure_ccw(list(hole))]
        for r in shrunk:
            if abs(signed_area(r)) > 0:
                comp_holes.append(ensure_ccw(r))

    return PreparedPart(
        part=part,
        comp_outer=comp_outer,
        comp_holes=tuple(comp_holes),
        area=abs(signed_area(outer_ccw)),
    )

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
    shape: str = ""           # 같은 모양끼리 같은 값 — NFP 캐시 열쇠 (engine.assign_shape_ids)


# 꼭짓점이 많은 외곽(물결·곡선)은 NFP 계산이 꼭짓점 수의 제곱으로 느려진다 (286개 → 한 번에 10초).
# 계산용 외곽만 바깥쪽으로 단순화한다: RDP로 줄인 뒤 같은 폭만큼 팽창 → 원래 외곽을 반드시 감싼다
# (겹침 없음, 파트 사이가 최대 2×폭 더 벌어질 뿐). 실제 출력 형상은 원본 그대로.
SIMPLIFY_MIN_VERTICES = 48
SIMPLIFY_STEPS = (0.5, 1.0, 1.5, 2.0)  # mm — 이 순서로 시도 (최대 2mm 여유)
SIMPLIFY_TARGET = 40           # 이 꼭짓점 수 이하가 되면 멈춤 (120 → 40: 무제-1444 첫 배치 15→7.5초, GA 3→7바퀴)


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


def _coarse_hull(hull: Ring, max_height: float, target: int) -> Ring:
    """볼록 다각형의 점을 줄이되 바깥으로만 넓힌다 (원래 다각형을 빠짐없이 감쌈).

    곡선 부분의 짧은 변을 하나 지우고 양옆 변을 늘려 만나게 한다 — 늘어나는 삼각형 높이가 가장 작은 것부터,
    max_height를 넘지 않을 때까지. 양옆 변은 제 직선 위에 그대로 있으므로 긴 곧은 변은 정확히 남는다.
    """
    h = list(hull)
    while len(h) > max(target, 3):
        n = len(h)
        best = None  # (높이, i, 교점)
        for i in range(n):
            a, b, c, d = h[i - 1], h[i], h[(i + 1) % n], h[(i + 2) % n]
            r = (b[0] - a[0], b[1] - a[1])
            s = (d[0] - c[0], d[1] - c[1])
            den = r[0] * s[1] - r[1] * s[0]
            if den <= 1e-12:  # 평행이거나 바깥에서 만나지 않음 (두 번 꺾어 180° 이상)
                continue
            t = ((c[0] - a[0]) * s[1] - (c[1] - a[1]) * s[0]) / den
            p = (a[0] + t * r[0], a[1] + t * r[1])
            ex, ey = c[0] - b[0], c[1] - b[1]
            length = (ex * ex + ey * ey) ** 0.5 or 1e-12
            height = abs(ex * (p[1] - b[1]) - ey * (p[0] - b[0])) / length
            if best is None or height < best[0]:
                best = (height, i, p)
        if best is None or best[0] > max_height:
            break
        _, i, p = best
        j = (i + 1) % n
        if j == 0:  # 마지막 변: 맨 앞 점과 맨 뒤 점을 교점 하나로
            h = [p] + h[1:n - 1]
        else:
            h = h[:i] + [p] + h[j + 1:]
    return h


def _coarse_outer(ring: Ring, steps=None, target=None, min_vertices=None) -> Ring:
    """꼭짓점을 줄인, 원래 외곽을 감싸는 계산용 외곽.

    줄인 뒤 eps만큼 팽창하면 원래 외곽을 감싸지만 곧은 바깥 변까지 eps 밀려나 딱 맞는 배치를 놓친다
    (593mm 파트 4개가 2440mm에 못 들어감). 원래 외곽의 볼록 껍질로 다시 잘라 껍질 위의 곧은 변은
    정확히 되돌린다 — 외곽 ⊆ 팽창 ∩ 껍질 이므로 여전히 감싼다.
    """
    if len(ring) <= (min_vertices or SIMPLIFY_MIN_VERTICES):
        return ring
    hull = ensure_ccw(convex_hull(ring))
    best = ring
    steps = steps or SIMPLIFY_STEPS
    target = target or SIMPLIFY_TARGET
    for eps in steps:
        s = simplify(ring, eps)
        if len(s) < 3:
            break
        grown = inflate([ensure_ccw(s)], eps)
        if not grown:
            break
        # 곡선이 많은 외곽은 볼록 껍질도 점이 수백 개 — 껍질도 eps 안에서 바깥으로 줄여서 자른다
        coarse_hull = ensure_ccw(_coarse_hull(hull, eps, target // 2))
        clipped = intersection([ensure_ccw(max(grown, key=lambda r: abs(signed_area(r))))], [coarse_hull])
        if not clipped:
            break
        best = ensure_ccw(max(clipped, key=lambda r: abs(signed_area(r))))
        if len(best) <= target:
            break
    return best if len(best) < len(ring) else ring


def _coarse_hole(ring: Ring, steps=None, target=None, min_vertices=None) -> Ring:
    """꼭짓점을 줄인, 원래 구멍 안쪽에만 있는 계산용 구멍 (구멍 안에 넣은 파트가 실제 구멍을 벗어나지 않게).

    줄인 다각형은 원래와 eps 안에서 어긋나므로 eps만큼 수축하면 원래 구멍 안에 든다. 원래와 교집합을 한 번 더 해
    수치 오차로 삐져나온 부분도 없앤다. 곡선 구멍(283점)은 '구멍 안 배치' 계산이 수 분 걸렸다.
    """
    if len(ring) <= (min_vertices or SIMPLIFY_MIN_VERTICES):
        return ring
    best = ring
    steps = steps or SIMPLIFY_STEPS
    target = target or SIMPLIFY_TARGET
    for eps in steps:
        s = simplify(ring, eps)
        if len(s) < 3:
            break
        shrunk = inflate([ensure_ccw(s)], -eps)
        if not shrunk:
            break
        inner = intersection([ensure_ccw(max(shrunk, key=lambda r: abs(signed_area(r))))], [ring])
        if not inner:
            break
        best = ensure_ccw(max(inner, key=lambda r: abs(signed_area(r))))
        if len(best) <= target:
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
                comp_holes.append(_coarse_hole(ensure_ccw(r)))

    return PreparedPart(
        part=part,
        comp_outer=comp_outer,
        comp_holes=tuple(comp_holes),
        area=abs(signed_area(outer_ccw)),
    )

"""회전 '최적(자유 회전)' — 파트 모양에서 그 파트에 가장 잘 맞는 각도를 찾는다.

0.1° 단위로 모든 각을 시험하는 것은 계산량 때문에 불가하다. 파트마다 최소 외접 사각형이 똑바로 서는 각 θ
(예: 330°, 37.4°)를 찾아 θ + 90°k 네 방향을 쓴다 — 기울어진 모양(이탤릭 글자 등)을 세워 촘촘하게 놓는다.
15° 간격 같은 세밀한 각까지 GA가 시험하게 했더니 각도마다 새 NFP 계산이 필요해 GA가 거의 돌지 못했다
(무제-1444.dxf: 120초에 1세대). 네 방향만 쓰면 NFP를 미리 계산해 나눠 쓸 수 있어 GA가 순서를 충분히 시험한다.
"""
from __future__ import annotations

import math

from .geometry import rotate_deg
from .model import Ring



def _hull(points: Ring) -> Ring:
    pts = sorted(set((float(x), float(y)) for x, y in points))
    if len(pts) <= 2:
        return pts

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower: list = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    upper: list = []
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def _norm(a: float) -> float:
    a = round(a % 360.0, 1)
    return 0.0 if a >= 360.0 else a


def _quad(base: float) -> list[float]:
    return [_norm(base + 90.0 * k) for k in range(4)]


def free_rotations(outer: Ring) -> tuple[tuple[float, ...], tuple[float, ...]]:
    """(첫 배치 후보, 전체 후보) — 둘 다 세운 방향 θ + 90°k 네 개. 각도는 0 이상 360 미만, 0.1° 단위."""
    hull = _hull(outer)
    edges = []
    for i in range(len(hull)):
        (x0, y0), (x1, y1) = hull[i - 1], hull[i]
        length = math.hypot(x1 - x0, y1 - y0)
        if length > 1e-9:
            # 이 변을 수평으로 눕히는 회전각
            edges.append((length, -math.degrees(math.atan2(y1 - y0, x1 - x0))))

    upright = 0.0
    best_area = None
    for _, ang in edges:
        r = rotate_deg(hull, ang)
        xs, ys = [p[0] for p in r], [p[1] for p in r]
        area = (max(xs) - min(xs)) * (max(ys) - min(ys))
        if best_area is None or area < best_area - 1e-9:
            best_area, upright = area, ang

    auto: list[float] = []
    for a in _quad(upright):
        if a not in auto:
            auto.append(a)
    return tuple(auto), tuple(auto)

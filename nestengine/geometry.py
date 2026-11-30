"""순수 기하 연산 — pyclipper 무의존. 링은 점 리스트, 닫는 점 중복 없음."""

from __future__ import annotations

import math

from .model import Point, Ring


def signed_area(ring: Ring) -> float:
    """Shoelace. CCW 양수."""
    total = 0.0
    n = len(ring)
    for i in range(n):
        x1, y1 = ring[i]
        x2, y2 = ring[(i + 1) % n]
        total += x1 * y2 - x2 * y1
    return total / 2.0


def ensure_ccw(ring: Ring) -> Ring:
    return list(ring) if signed_area(ring) >= 0 else list(reversed(ring))


def ensure_cw(ring: Ring) -> Ring:
    return list(ring) if signed_area(ring) <= 0 else list(reversed(ring))


def bbox(ring: Ring) -> tuple[float, float, float, float]:
    xs = [p[0] for p in ring]
    ys = [p[1] for p in ring]
    return (min(xs), min(ys), max(xs), max(ys))


def translate(ring: Ring, dx: float, dy: float) -> Ring:
    return [(x + dx, y + dy) for x, y in ring]


def rotate_deg(ring: Ring, angle: float) -> Ring:
    """원점 (0,0) 기준 반시계 회전."""
    rad = math.radians(angle)
    c, s = math.cos(rad), math.sin(rad)
    return [(x * c - y * s, x * s + y * c) for x, y in ring]


def _perp_distance(pt: Point, a: Point, b: Point) -> float:
    ax, ay = a
    bx, by = b
    px, py = pt
    dx, dy = bx - ax, by - ay
    length = math.hypot(dx, dy)
    if length == 0.0:
        return math.hypot(px - ax, py - ay)
    return abs(dx * (ay - py) - dy * (ax - px)) / length


def _rdp(points: list[Point], tol: float) -> list[Point]:
    if len(points) < 3:
        return list(points)
    max_d = -1.0
    index = 0
    for i in range(1, len(points) - 1):
        d = _perp_distance(points[i], points[0], points[-1])
        if d > max_d:
            max_d = d
            index = i
    if max_d <= tol:
        return [points[0], points[-1]]
    left = _rdp(points[: index + 1], tol)
    right = _rdp(points[index:], tol)
    return left[:-1] + right


def simplify(ring: Ring, tol: float) -> Ring:
    """RDP 단순화. 닫힌 링 유지 (첫 점을 끝에 붙여 처리 후 제거)."""
    if len(ring) < 4:
        return list(ring)
    closed = list(ring) + [ring[0]]
    out = _rdp(closed, tol)
    if len(out) > 1 and out[0] == out[-1]:
        out = out[:-1]
    return out


def _on_segment(pt: Point, a: Point, b: Point, eps: float = 1e-9) -> bool:
    px, py = pt
    ax, ay = a
    bx, by = b
    cross = (bx - ax) * (py - ay) - (by - ay) * (px - ax)
    if abs(cross) > eps * max(1.0, abs(bx - ax), abs(by - ay)):
        return False
    return min(ax, bx) - eps <= px <= max(ax, bx) + eps and min(ay, by) - eps <= py <= max(ay, by) + eps


def point_in_ring(pt: Point, ring: Ring) -> bool:
    """Ray casting. 경계 위의 점은 True."""
    n = len(ring)
    for i in range(n):
        if _on_segment(pt, ring[i], ring[(i + 1) % n]):
            return True
    x, y = pt
    inside = False
    for i in range(n):
        x1, y1 = ring[i]
        x2, y2 = ring[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            x_cross = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if x < x_cross:
                inside = not inside
    return inside

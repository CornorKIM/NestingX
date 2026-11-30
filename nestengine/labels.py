"""파트 번호 각인·라벨 — 배치된 파트 위 글자 위치와 크기.

재료 안쪽(외곽 안, 구멍 밖)에서 경계와 가장 먼 점(근사)을 찾아 글자 상자의 중심으로 쓰고,
그 거리 안에 상자가 들어가도록 글자 높이를 정한다 (max_height 이하, min_height 미만이면 생략).
글자 폭은 높이 × (영문·숫자 0.62, 그 밖 1.0) 로 어림한다.
"""

from __future__ import annotations

import math

from .geometry import bbox, point_in_ring, rotate_deg, translate


def label_text(part_id: str, instance: int, quantity: int) -> str:
    text = str(part_id) if quantity <= 1 else f"{part_id}-{instance + 1}"
    return text.replace("'", "’")


def _text_width(text: str, height: float) -> float:
    return sum(0.62 if ord(ch) < 128 else 1.0 for ch in text) * height


def _seg_dist(p, a, b) -> float:
    ax, ay = a
    bx, by = b
    px, py = p
    dx, dy = bx - ax, by - ay
    L = dx * dx + dy * dy
    t = 0.0 if L == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _clearance(pt, rings) -> float:
    best = math.inf
    for ring in rings:
        n = len(ring)
        for i in range(n):
            d = _seg_dist(pt, ring[i], ring[(i + 1) % n])
            if d < best:
                best = d
    return best


def _inside(pt, outer, holes) -> bool:
    return point_in_ring(pt, outer) and not any(point_in_ring(pt, h) for h in holes)


def label_spot(outer, holes) -> tuple[float, float, float] | None:
    """재료 안쪽에서 경계와 가장 먼 점 (x, y, 거리). 격자 탐색 후 주변을 두 번 더 촘촘히."""
    rings = [outer, *holes]
    x0, y0, x1, y1 = bbox(outer)
    best = None
    cx, cy, half_w, half_h = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
    mid = (cx, cy)
    tol = 1e-3 * max(half_w, half_h, 1e-9)

    def to_mid(p):
        return math.hypot(p[0] - mid[0], p[1] - mid[1])

    for steps in (16, 8, 8):
        for i in range(steps + 1):
            for j in range(steps + 1):
                p = (cx - half_w + 2 * half_w * i / steps, cy - half_h + 2 * half_h * j / steps)
                if not _inside(p, outer, holes):
                    continue
                d = _clearance(p, rings)
                # 거리가 같으면(긴 사각형의 가운데 줄 등) 파트 가운데에 가까운 점 — 글자가 가운데 오게
                if best is None or d > best[2] + tol or (d > best[2] - tol and to_mid(p) < to_mid(best)):
                    best = (p[0], p[1], d)
        if best is None:
            return None
        cx, cy = best[0], best[1]
        half_w, half_h = half_w / steps * 2, half_h / steps * 2
    return best


def place_label(outer, holes, rotation: float, x: float, y: float, text: str,
                max_height: float = 10.0, min_height: float = 2.0) -> dict | None:
    """배치된 파트(회전·이동 후) 위 글자 상자 {cx, cy, height, width}. 들어갈 자리가 없으면 None."""
    ring = [tuple(p) for p in translate(rotate_deg([tuple(p) for p in outer], rotation), x, y)]
    hs = [[tuple(p) for p in translate(rotate_deg([tuple(q) for q in h], rotation), x, y)] for h in holes]
    spot = label_spot(ring, hs)
    if spot is None:
        return None
    px, py, d = spot
    unit_w = _text_width(text, 1.0)
    # 상자(폭 unit_w·h, 높이 h)의 반대각선이 거리 d 안에 들어가게
    h = 0.95 * d / math.hypot(unit_w / 2, 0.5)
    h = min(h, max_height)
    if h < min_height:
        return None
    return {"cx": px, "cy": py, "height": h, "width": unit_w * h}

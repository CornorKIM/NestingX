"""공통선 절단 (C2) — 맞닿은 파트의 겹치는 공구 중심 경로를 한 번만 자르도록 합친다.

공통선 모드(config.common_line)에서는 파트 사이 간격이 공구 지름 하나라서, 나란히 붙은 두 파트의
바깥 공구 중심 경로(외곽을 공구 반지름만큼 바깥으로 오프셋)가 같은 선 위에서 겹친다.
모든 경로를 선분으로 쪼갠 뒤 같은 직선 위의 선분끼리 구간을 합치면 겹친 부분이 한 번만 남는다.
구멍은 파트마다 따로 자르므로 합치지 않는다(경로만 함께 돌려준다).
"""

from __future__ import annotations

import math

from .geometry import ensure_ccw, rotate_deg, signed_area, translate
from .offset import inflate

ANG_TOL = 1e-6     # 같은 방향으로 볼 각도 차 (rad)
OFF_TOL = 0.01     # 같은 직선으로 볼 거리 차 (mm)
GAP_TOL = 0.01     # 이어 붙일 구간 틈 (mm)


def _placed(ring, rotation, x, y):
    pts = [tuple(p) for p in ring]
    return translate(rotate_deg(pts, rotation), x, y) if rotation else translate(pts, x, y)


def tool_center_paths(part: dict, pl: dict, radius: float) -> tuple[list, list]:
    """배치된 파트의 (바깥 공구 경로, 구멍 공구 경로들). 공구가 못 들어가는 작은 구멍은 빠진다."""
    outer = ensure_ccw(_placed(part["outer"], pl["rotation"], pl["x"], pl["y"]))
    outs = inflate([outer], radius) if radius > 0 else [outer]
    out = max(outs, key=lambda r: abs(signed_area(r)))
    holes = []
    for h in part.get("holes") or []:
        ring = ensure_ccw(_placed(h, pl["rotation"], pl["x"], pl["y"]))
        for r in (inflate([ring], -radius) if radius > 0 else [ring]):
            if abs(signed_area(r)) > 1e-9:
                holes.append(r)
    return out, holes


def _ring_segments(ring):
    n = len(ring)
    return [(ring[i], ring[(i + 1) % n]) for i in range(n)]


def _length(seg) -> float:
    (x0, y0), (x1, y1) = seg
    return math.hypot(x1 - x0, y1 - y0)


def merge_collinear(segments) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """같은 직선 위에서 겹치거나 맞닿은 선분을 하나로 합친다 (겹친 부분은 한 번만)."""
    keyed = []
    for (a, b) in segments:
        L = _length((a, b))
        if L < 1e-9:
            continue
        dx, dy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        theta = math.atan2(dy, dx) % math.pi            # 방향을 0 ~ π 로
        if theta > math.pi - ANG_TOL:
            theta -= math.pi
        keyed.append((theta, a, b))
    keyed.sort(key=lambda k: k[0])

    out = []
    i = 0
    while i < len(keyed):
        j = i
        while j + 1 < len(keyed) and keyed[j + 1][0] - keyed[i][0] <= ANG_TOL:
            j += 1
        theta = keyed[i][0]
        d = (math.cos(theta), math.sin(theta))
        nrm = (-d[1], d[0])
        lines = []  # (c, t0, t1)
        for _, a, b in keyed[i:j + 1]:
            c = nrm[0] * a[0] + nrm[1] * a[1]
            t0, t1 = d[0] * a[0] + d[1] * a[1], d[0] * b[0] + d[1] * b[1]
            lines.append((c, min(t0, t1), max(t0, t1)))
        lines.sort()
        k = 0
        while k < len(lines):  # 같은 직선(c가 가까운 것)끼리
            m = k
            while m + 1 < len(lines) and lines[m + 1][0] - lines[k][0] <= OFF_TOL:
                m += 1
            c = sum(ln[0] for ln in lines[k:m + 1]) / (m + 1 - k)
            spans = sorted((ln[1], ln[2]) for ln in lines[k:m + 1])
            s0, s1 = spans[0]
            for t0, t1 in spans[1:]:
                if t0 <= s1 + GAP_TOL:
                    s1 = max(s1, t1)
                else:
                    out.append((s0, s1, c, d, nrm))
                    s0, s1 = t0, t1
            out.append((s0, s1, c, d, nrm))
            k = m + 1
        i = j + 1

    def pt(t, c, d, nrm):
        return (round(nrm[0] * c + d[0] * t, 6), round(nrm[1] * c + d[1] * t, 6))

    return [(pt(s0, c, d, nrm), pt(s1, c, d, nrm)) for s0, s1, c, d, nrm in out]


def common_line_paths(data: dict, result: dict) -> list[dict]:
    """원판마다 {sheet_id, sheet_index, lines: [[x0,y0,x1,y1]], holes: [링], before, after} (mm).

    before = 파트마다 따로 자를 때의 절단 길이, after = 겹친 선을 한 번만 자를 때.
    """
    radius = float(data["config"]["tool_diameter"]) / 2.0
    parts = {p["id"]: p for p in data["parts"]}
    by_sheet: dict[tuple[str, int], list] = {}
    for pl in result.get("placements") or []:
        by_sheet.setdefault((pl["sheet_id"], pl["sheet_index"]), []).append(pl)
    out = []
    for (sid, sidx), pls in by_sheet.items():
        segs, holes = [], []
        for pl in pls:
            ring, hs = tool_center_paths(parts[pl["part_id"]], pl, radius)
            segs.extend(_ring_segments(ring))
            holes.extend(hs)
        hole_len = sum(_length(s) for h in holes for s in _ring_segments(h))
        merged = merge_collinear(segs)
        before = sum(_length(s) for s in segs) + hole_len
        after = sum(_length(s) for s in merged) + hole_len
        out.append({"sheet_id": sid, "sheet_index": sidx,
                    "lines": [[a[0], a[1], b[0], b[1]] for a, b in merged],
                    "holes": [[list(p) for p in h] for h in holes],
                    "before": round(before, 1), "after": round(after, 1)})
    return out


def summarize(paths: list[dict]) -> dict:
    """화면용 요약: 원판별·전체 절단 길이 (m)."""
    before = sum(p["before"] for p in paths)
    after = sum(p["after"] for p in paths)
    return {"before_m": round(before / 1000, 2), "after_m": round(after / 1000, 2),
            "saved_pct": round((1 - after / before) * 100, 1) if before > 0 else 0.0,
            "sheets": [{"sheet_id": p["sheet_id"], "sheet_index": p["sheet_index"],
                        "before_m": round(p["before"] / 1000, 2), "after_m": round(p["after"] / 1000, 2)}
                       for p in paths]}

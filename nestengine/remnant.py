"""잔재(남는 영역) — 배치가 끝난 원판에서 남는 사각형 영역과 절단선을 계산한다.

배치는 왼쪽 아래부터 채우므로 오른쪽 또는 위쪽 띠가 남는다. 파트 외곽의 가장 바깥 + 가공 간격
(공구 지름 + 추가 간격) 위치가 가장 안쪽으로 자를 수 있는 곳(min_cut)이다.
원판마다 두 방향(오른쪽 띠·위쪽 띠)의 크기를 모두 돌려주고, min_size 이상인 것 중 넓은 쪽을 추천한다.
크기는 mm 정수 (자르는 위치는 올림, 잔재는 내림).
"""

from __future__ import annotations

import math

from .geometry import rotate_deg, translate
from .io_json import parse_input

SIDES = ("right", "top")


def cut_size(sheet_w: float, sheet_h: float, side: str, cut_at: float) -> tuple[int, int]:
    """절단 위치에서 잘랐을 때 남는 사각형 (폭, 높이). right: 왼쪽에서 cut_at, top: 아래에서 cut_at."""
    if side == "right":
        return math.floor(sheet_w - cut_at + 1e-6), math.floor(sheet_h + 1e-6)
    if side == "top":
        return math.floor(sheet_w + 1e-6), math.floor(sheet_h - cut_at + 1e-6)
    raise ValueError(f"side: {side}")


def check_cut(entry: dict, side: str, cut_at: float) -> str | None:
    """사용자가 정한 절단선이 파트를 자르지 않는지. 문제가 있으면 이유 문자열."""
    if side not in SIDES:
        return "절단 방향은 오른쪽(right) 또는 위쪽(top)이어야 합니다"
    limit = entry["sheet_width"] if side == "right" else entry["sheet_height"]
    if cut_at < entry["min_cut"][side] - 1e-6:
        return f"절단 위치가 파트에 너무 가깝습니다 (최소 {entry['min_cut'][side]}mm)"
    if cut_at >= limit:
        return f"절단 위치가 원판 밖입니다 (원판 {'폭' if side == 'right' else '높이'} {limit:g}mm)"
    return None


def find_remnants(data: dict, result: dict, min_size: float = 100.0) -> list[dict]:
    parts, sheets, config = parse_input(data)
    outer = {p.id: p.outer for p in parts}
    sheet_by_id = {s.id: s for s in sheets}
    raw_by_id = {str(s.get("id")): s for s in data.get("sheets", []) if isinstance(s, dict)}
    gap = config.effective_gap

    extent: dict[tuple[str, int], list[float]] = {}  # (원판, 번호) → [max_x, max_y]
    for pl in result.get("placements", []):
        ring = outer.get(pl["part_id"])
        if ring is None or pl["sheet_id"] not in sheet_by_id:
            continue
        pts = translate(rotate_deg(ring, pl["rotation"]), pl["x"], pl["y"])
        key = (pl["sheet_id"], pl["sheet_index"])
        mx, my = max(p[0] for p in pts), max(p[1] for p in pts)
        cur = extent.setdefault(key, [mx, my])
        cur[0], cur[1] = max(cur[0], mx), max(cur[1], my)

    out = []
    for (sid, idx) in sorted(extent, key=lambda k: (k[0], k[1])):
        sheet = sheet_by_id[sid]
        max_x, max_y = extent[(sid, idx)]
        min_cut = {"right": math.ceil(max_x + gap - 1e-6), "top": math.ceil(max_y + gap - 1e-6)}
        options = {}
        for side in SIDES:
            w, h = cut_size(sheet.width, sheet.height, side, min_cut[side])
            options[side] = {"cut_at": min_cut[side], "width": max(0, w), "height": max(0, h)}
        good = [s for s in SIDES if min(options[s]["width"], options[s]["height"]) >= min_size]
        best = max(good, key=lambda s: options[s]["width"] * options[s]["height"]) if good else None
        raw = raw_by_id.get(sid, {})
        entry = {
            "sheet_id": sid, "sheet_index": idx, "sheet_width": sheet.width, "sheet_height": sheet.height,
            "min_cut": min_cut, "options": options, "side": best,
            "cut_at": options[best]["cut_at"] if best else None,
            "width": options[best]["width"] if best else None,
            "height": options[best]["height"] if best else None,
            "thickness": raw.get("thickness"), "margin": sheet.margin, "group": sheet.group,
        }
        out.append(entry)
    return out

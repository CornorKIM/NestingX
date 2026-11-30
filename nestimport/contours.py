"""선 조각 → 닫힌 윤곽 → 파트(외곽+구멍+포켓) 조립. 파일 형식과 무관."""

from __future__ import annotations

import math
import re

from nestengine.geometry import bbox, point_in_ring, signed_area, simplify
from nestengine.io_json import validate_input

from .model import Point, Polyline

JOIN_TOL = 0.05        # mm — 끝점 이음 허용오차
DEFAULT_ROTATIONS = [0, 90, 180, 270]

# 레이어 이름 → 가공 종류. 포켓 낱말 + 숫자 = 포켓 깊이(mm), 관통 낱말 = 관통.
_POCKET_WORDS = ("POCKET", "포켓", "DEPTH", "깊이", "PKT")
_CUT_WORDS = ("THRU", "THROUGH", "관통", "CUT", "절단", "OUTLINE", "외곽", "PROFILE")
_NUMBER = re.compile(r"(\d+(?:[.,]\d+)?)")
_MM_ONLY = re.compile(r"^\s*(\d+(?:[.,]\d+)?)\s*MM\s*$")


def classify_layer(name) -> tuple[str, float | None] | None:
    """레이어(또는 SVG id) 이름 → ("pocket", 깊이) | ("pocket", None: 깊이 없음) | ("cut", None) | None(모름).

    예: POCKET_5, 포켓 3.5, 깊이5mm, D=2 (DEPTH), 5MM → 포켓 / CUT, 관통, THRU → 관통
    """
    if not name:
        return None
    up = str(name).upper()
    m = _MM_ONLY.match(up)
    if m:
        return "pocket", float(m.group(1).replace(",", "."))
    if any(w in up for w in _POCKET_WORDS):
        m = _NUMBER.search(up)
        depth = float(m.group(1).replace(",", ".")) if m else None
        return ("pocket", depth) if depth and depth > 0 else ("pocket", None)
    if any(w in up for w in _CUT_WORDS):
        return "cut", None
    return None


def _dist(a: Point, b: Point) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _clean(pts: list[Point], eps: float = 1e-6) -> list[Point]:
    out: list[Point] = []
    for p in pts:
        if not out or _dist(out[-1], p) > eps:
            out.append(p)
    if len(out) > 1 and _dist(out[0], out[-1]) <= eps:
        out.pop()
    return out


def chain_with_layers(polylines: list, join_tol: float = JOIN_TOL) -> tuple[list[list[Point]], list, int]:
    """닫힌 것은 그대로, 열린 조각은 끝점끼리 이어 닫힌 윤곽을 만든다.

    polylines 항목: (점 목록, 닫힘) 또는 (점 목록, 닫힘, 레이어). 이어 붙인 윤곽의 레이어는 첫 조각의 것.
    반환: (닫힌 윤곽 목록, 윤곽별 레이어, 끝내 닫히지 않은 사슬 수)
    """
    loops: list[list[Point]] = []
    layers: list = []
    opens: list[tuple[list[Point], object]] = []
    for item in polylines:
        pts, closed = item[0], item[1]
        layer = item[2] if len(item) > 2 else None
        pts = [(float(x), float(y)) for x, y in pts]
        if len(pts) < 2:
            continue
        if closed or (len(pts) > 2 and _dist(pts[0], pts[-1]) <= join_tol):
            loops.append(_clean(pts))
            layers.append(layer)
        else:
            opens.append((pts, layer))

    used = [False] * len(opens)
    open_count = 0
    for i in range(len(opens)):
        if used[i]:
            continue
        used[i] = True
        cur = list(opens[i][0])
        while not (len(cur) > 2 and _dist(cur[0], cur[-1]) <= join_tol):
            extended = False
            for j in range(len(opens)):
                if used[j]:
                    continue
                seg = opens[j][0]
                if _dist(seg[0], cur[-1]) <= join_tol:
                    cur.extend(seg[1:])
                elif _dist(seg[-1], cur[-1]) <= join_tol:
                    cur.extend(list(reversed(seg))[1:])
                elif _dist(seg[-1], cur[0]) <= join_tol:
                    cur[:0] = seg[:-1]
                elif _dist(seg[0], cur[0]) <= join_tol:
                    cur[:0] = list(reversed(seg))[:-1]
                else:
                    continue
                used[j] = True
                extended = True
                break
            if not extended:
                break
        if len(cur) > 2 and _dist(cur[0], cur[-1]) <= join_tol:
            loops.append(_clean(cur))
            layers.append(opens[i][1])
        else:
            open_count += 1
    return loops, layers, open_count


def chain(polylines: list[Polyline], join_tol: float = JOIN_TOL) -> tuple[list[list[Point]], int]:
    """(닫힌 윤곽 목록, 닫히지 않은 사슬 수) — 레이어가 필요 없을 때."""
    loops, _layers, open_count = chain_with_layers(polylines, join_tol)
    return loops, open_count


def _round(ring: list[Point], dx: float, dy: float) -> list[list[float]]:
    return [[round(x - dx, 4), round(y - dy, 4)] for x, y in ring]


def build_parts(loops: list[list[Point]], name: str, warnings: list[str], layers: list | None = None) -> list[dict]:
    """포함 관계로 역할을 정한다.

    - 맨 바깥 윤곽 = 파트 외곽
    - 파트 바로 안 = 관통 구멍, 또는 레이어가 포켓이면 포켓(깊이)
    - 포켓 안 = 레이어가 포켓이면 더 깊은 포켓, 아니면 관통 구멍 (카운터보어 등) — 같은 파트에 속함
    - 관통 구멍 안의 '섬' = 독립 파트 (Deepnest와 같은 규칙)
    """
    items = [(simplify(r, 0.001), (layers[k] if layers else None)) for k, r in enumerate(loops)
             if len(r) >= 3 and abs(signed_area(r)) > 1e-6]
    items.sort(key=lambda it: abs(signed_area(it[0])), reverse=True)

    # 중복 윤곽(같은 선이 두 번 그려진 경우) 제거
    unique: list[list[Point]] = []
    ulayers: list = []
    dupes = 0
    for r, layer in items:
        a, b = abs(signed_area(r)), bbox(r)
        if any(
            abs(abs(signed_area(u)) - a) <= 1e-6 * max(1.0, a)
            and all(abs(p - q) <= 1e-4 for p, q in zip(bbox(u), b))
            for u in unique
        ):
            dupes += 1
            continue
        unique.append(r)
        ulayers.append(layer)
    if dupes:
        warnings.append(f"중복된 윤곽 {dupes}개를 하나로 합쳤습니다")

    n = len(unique)
    areas = [abs(signed_area(r)) for r in unique]
    parent = [-1] * n
    for i in range(n):
        rep = unique[i][0]
        best = -1
        for j in range(i):  # 앞쪽이 더 큰 윤곽
            if areas[j] > areas[i] and point_in_ring(rep, unique[j]):
                if best == -1 or areas[j] < areas[best]:
                    best = j
        parent[i] = best

    # 역할: part / hole / pocket, owner = 속한 파트(외곽) 번호
    role = [""] * n
    owner = [-1] * n
    depth_of: dict[int, float] = {}
    no_depth: set[str] = set()
    for i in range(n):  # 큰 것부터 — 부모가 먼저 정해진다
        p = parent[i]
        cls = classify_layer(ulayers[i])
        if p < 0 or role[p] == "hole":
            role[i], owner[i] = "part", i
            continue
        owner[i] = owner[p] if role[p] == "pocket" else p
        if cls and cls[0] == "pocket" and cls[1]:
            role[i], depth_of[i] = "pocket", cls[1]
        else:
            if cls and cls[0] == "pocket":
                no_depth.add(str(ulayers[i]))
            role[i] = "hole"
    if no_depth:
        warnings.append("포켓 레이어로 보이지만 깊이 숫자가 없어 관통으로 두었습니다: " + ", ".join(sorted(no_depth)))

    outers = [i for i in range(n) if role[i] == "part"]
    parts: list[dict] = []
    multi = len(outers) > 1
    for k, oi in enumerate(outers, start=1):
        pid = f"{name}-{k}" if multi else name
        minx, miny, _, _ = bbox(unique[oi])
        holes = [i for i in range(n) if role[i] == "hole" and owner[i] == oi]
        pockets = [i for i in range(n) if role[i] == "pocket" and owner[i] == oi]
        part = {
            "id": pid,
            "outer": _round(unique[oi], minx, miny),
            "holes": [_round(unique[h], minx, miny) for h in holes],
            "quantity": 1,
            "rotations": list(DEFAULT_ROTATIONS),
        }
        if any(ulayers[h] for h in holes):
            part["hole_layers"] = [ulayers[h] for h in holes]
        if pockets:
            part["pockets"] = [{"ring": _round(unique[q], minx, miny), "depth": depth_of[q], "layer": ulayers[q]}
                               for q in pockets]
        errors = validate_input(
            {"parts": [part], "sheets": [{"id": "s", "width": 1e9, "height": 1e9}],
             "config": {"tool_diameter": 0}}
        )
        if errors:
            warnings.append(f"{pid}: 형상이 올바르지 않아 제외했습니다 ({'; '.join(errors)})")
            continue
        parts.append(part)
    if any("pockets" in p for p in parts):
        n_pk = sum(len(p.get("pockets", [])) for p in parts)
        warnings.append(f"레이어 이름으로 포켓 {n_pk}개를 찾았습니다 — 파트 목록의 '속 형상'에서 확인·변경하세요")
    return parts

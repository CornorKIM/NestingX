"""JSON 데이터 계약 (명세서 §6) — 검증·파싱·직렬화의 단일 지점."""

from __future__ import annotations

from dataclasses import asdict

from .clipper_util import area_of, difference, intersection
from .geometry import ensure_ccw, ensure_cw, signed_area
from .model import Config, NestResult, Part, Point, Ring, Sheet


class NestInputError(ValueError):
    def __init__(self, errors: list[str]):
        super().__init__("; ".join(errors))
        self.errors = errors


def _as_ring(raw) -> Ring | None:
    try:
        ring = [(float(p[0]), float(p[1])) for p in raw]
    except (TypeError, ValueError, IndexError):
        return None
    return ring if len(ring) >= 3 else None


def _segments_intersect(a: Point, b: Point, c: Point, d: Point) -> bool:
    """열린 선분 교차 (끝점 공유는 교차로 보지 않음)."""

    def orient(p, q, r):
        v = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
        if abs(v) < 1e-12:
            return 0
        return 1 if v > 0 else -1

    o1, o2 = orient(a, b, c), orient(a, b, d)
    o3, o4 = orient(c, d, a), orient(c, d, b)
    return o1 != o2 and o3 != o4 and 0 not in (o1, o2, o3, o4)


def _self_intersects(ring: Ring) -> bool:
    """인접하지 않은 두 변이 교차하는가. 변을 x 시작점으로 정렬해 x 범위가 겹치는 쌍만 비교한다
    (모든 쌍 비교는 곡선 많은 외곽 1277점에서 2.7초 — 판정은 같다)."""
    n = len(ring)
    segs = []
    for i in range(n):
        a, b = ring[i], ring[(i + 1) % n]
        segs.append((min(a[0], b[0]), max(a[0], b[0]), min(a[1], b[1]), max(a[1], b[1]), i))
    segs.sort()
    for k, (x0, x1, y0, y1, i) in enumerate(segs):
        a, b = ring[i], ring[(i + 1) % n]
        for m in range(k + 1, n):
            u0, u1, v0, v1, j = segs[m]
            if u0 > x1:
                break  # 이후 변은 모두 오른쪽 — 겹칠 수 없음
            if v0 > y1 or v1 < y0:
                continue
            if (j + 1) % n == i or (i + 1) % n == j:
                continue  # 인접 변 제외
            if _segments_intersect(a, b, ring[j], ring[(j + 1) % n]):
                return True
    return False


def _validate_ring(ring_raw, label: str, errors: list[str]) -> Ring | None:
    ring = _as_ring(ring_raw)
    if ring is None:
        errors.append(f"{label}: 유효한 폴리곤이 아닙니다 (점 3개 이상 필요)")
        return None
    if abs(signed_area(ring)) < 1e-9:
        errors.append(f"{label}: 면적이 0입니다")
        return None
    if _self_intersects(ring):
        errors.append(f"{label}: 윤곽이 자기 자신과 교차합니다")
        return None
    return ring


def validate_input(data: dict) -> list[str]:
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["입력이 객체(dict)가 아닙니다"]

    parts = data.get("parts")
    if not isinstance(parts, list) or not parts:
        errors.append("parts: 파트 목록이 비어 있습니다")
    else:
        seen_ids: set[str] = set()
        for i, p in enumerate(parts):
            pid = p.get("id", f"#{i}") if isinstance(p, dict) else f"#{i}"
            if not isinstance(p, dict):
                errors.append(f"parts[{pid}]: 객체가 아닙니다")
                continue
            if "id" in p:
                if str(p["id"]) in seen_ids:
                    errors.append(f"parts: 중복 id '{p['id']}'")
                seen_ids.add(str(p["id"]))
            outer = _validate_ring(p.get("outer"), f"parts[{pid}].outer", errors)
            valid_holes: list[Ring] = []
            for h, hole in enumerate(p.get("holes", []) or []):
                hr = _validate_ring(hole, f"parts[{pid}].holes[{h}]", errors)
                if hr is not None:
                    valid_holes.append(ensure_ccw(hr))
            if outer is not None:
                outer_ccw = ensure_ccw(outer)
                for h, hr in enumerate(valid_holes):
                    if area_of(difference([hr], [outer_ccw])) > 1e-6:
                        errors.append(f"parts[{pid}].holes[{h}]: 구멍이 외곽 내부에 있지 않습니다")
                for a in range(len(valid_holes)):
                    for b in range(a + 1, len(valid_holes)):
                        if area_of(intersection([valid_holes[a]], [valid_holes[b]])) > 1e-6:
                            errors.append(f"parts[{pid}]: 구멍 {a}와 {b}가 서로 겹칩니다")
            # 포켓: 재료가 남는 속 형상 (배치에는 쓰지 않고 출력에만) — {ring, depth(mm), layer?}
            pockets = p.get("pockets", []) or []
            if not isinstance(pockets, list):
                errors.append(f"parts[{pid}].pockets: 목록이어야 합니다")
                pockets = []
            for k, pk in enumerate(pockets):
                if not isinstance(pk, dict):
                    errors.append(f"parts[{pid}].pockets[{k}]: 객체가 아닙니다")
                    continue
                d = pk.get("depth")
                if not isinstance(d, (int, float)) or isinstance(d, bool) or d <= 0:
                    errors.append(f"parts[{pid}].pockets[{k}]: 포켓 깊이(depth)는 0보다 큰 숫자여야 합니다")
                pr_ = _validate_ring(pk.get("ring"), f"parts[{pid}].pockets[{k}]", errors)
                if pr_ is not None and outer is not None and area_of(difference([ensure_ccw(pr_)], [ensure_ccw(outer)])) > 1e-6:
                    errors.append(f"parts[{pid}].pockets[{k}]: 포켓이 외곽 내부에 있지 않습니다")
            q = p.get("quantity", 1)
            if not isinstance(q, int) or q < 1 or q > 999:
                errors.append(f"parts[{pid}]: quantity는 1~999 정수여야 합니다")
            rots = p.get("rotations", [0.0])
            if rots != "free" and (not isinstance(rots, list) or not rots):
                errors.append(f"parts[{pid}]: rotations가 비어 있습니다 (각도 목록 또는 \"free\")")
            pr = p.get("priority", 2)
            if not isinstance(pr, int) or isinstance(pr, bool) or pr not in (1, 2, 3):
                errors.append(f"parts[{pid}]: priority는 1(높음)·2(보통)·3(낮음) 중 하나여야 합니다")

    sheets = data.get("sheets")
    if not isinstance(sheets, list) or not sheets:
        errors.append("sheets: 시트 목록이 비어 있습니다")
    else:
        for i, s in enumerate(sheets):
            sid = s.get("id", f"#{i}") if isinstance(s, dict) else f"#{i}"
            if not isinstance(s, dict):
                errors.append(f"sheets[{sid}]: 객체가 아닙니다")
                continue
            for key in ("width", "height"):
                v = s.get(key)
                if not isinstance(v, (int, float)) or v <= 0:
                    errors.append(f"sheets[{sid}]: {key}는 양수여야 합니다")
            cnt = s.get("count", 1)
            if not isinstance(cnt, int) or isinstance(cnt, bool) or cnt < 0:
                errors.append(f"sheets[{sid}]: count는 0(필요한 만큼) 이상 정수여야 합니다")
            if not isinstance(s.get("margin", 0.0), (int, float)) or s.get("margin", 0.0) < 0:
                errors.append(f"sheets[{sid}]: margin은 0 이상이어야 합니다")

    # 그룹: 파트는 group이 같은 원판에만 놓인다 (group 없음끼리도 같은 것으로 본다)
    if isinstance(parts, list) and isinstance(sheets, list):
        for item, kind in [(p, "parts") for p in parts] + [(s, "sheets") for s in sheets]:
            if isinstance(item, dict) and item.get("group") is not None and not isinstance(item["group"], str):
                errors.append(f"{kind}[{item.get('id')}]: group은 문자열이어야 합니다")
        sheet_groups = {s.get("group") for s in sheets if isinstance(s, dict)}
        for g in sorted({p.get("group") for p in parts if isinstance(p, dict)}, key=lambda v: str(v)):
            if g not in sheet_groups:
                errors.append(f"group: '{g}' 그룹 파트를 놓을 원판이 없습니다")

    config = data.get("config")
    if not isinstance(config, dict):
        errors.append("config: 설정 객체가 없습니다")
    else:
        td = config.get("tool_diameter")
        if not isinstance(td, (int, float)) or td < 0:
            errors.append("config: tool_diameter는 0 이상 숫자여야 합니다")
        for key in ("extra_gap", "curve_tolerance", "time_limit_s"):
            v = config.get(key)
            if v is not None and (not isinstance(v, (int, float)) or v < 0):
                errors.append(f"config: {key}는 0 이상 숫자여야 합니다")
        if "common_line" in config and not isinstance(config["common_line"], bool):
            errors.append("config: common_line은 true 또는 false여야 합니다")

    return errors


def parse_input(data: dict) -> tuple[list[Part], list[Sheet], Config]:
    errors = validate_input(data)
    if errors:
        raise NestInputError(errors)

    def rotations_of(p, outer):
        """(rotations, auto_rotations) — "free"면 모양에서 후보 각을 만든다 (결정적: 체커도 같은 목록)."""
        if p.get("rotations") == "free":
            from .rotation_candidates import free_rotations
            auto, every = free_rotations(outer)
            return every, auto
        return tuple(float(r) for r in p.get("rotations", [0.0])), None

    parts = []
    for p in data["parts"]:
        outer = ensure_ccw(_as_ring(p["outer"]))
        rots, auto = rotations_of(p, outer)
        parts.append(Part(
            id=str(p["id"]),
            outer=outer,
            holes=tuple(ensure_cw(_as_ring(h)) for h in (p.get("holes") or [])),
            quantity=p.get("quantity", 1),
            rotations=rots,
            group=p.get("group"),
            priority=p.get("priority", 2),
            auto_rotations=auto,
        ))
    sheets = [
        Sheet(
            id=str(s["id"]),
            width=float(s["width"]),
            height=float(s["height"]),
            # 0 = 필요한 만큼: 파트 하나에 원판 하나를 써도 모자라지 않을 만큼 전개
            count=s.get("count", 1) or sum(p.quantity for p in parts),
            margin=float(s.get("margin", 0.0)),
            group=s.get("group"),
        )
        for s in data["sheets"]
    ]
    c = data["config"]
    config = Config(
        tool_diameter=float(c["tool_diameter"]),
        extra_gap=float(c.get("extra_gap", 0.0)),
        curve_tolerance=float(c.get("curve_tolerance", 0.1)),
        time_limit_s=float(c.get("time_limit_s", 60.0)),
        population=int(c.get("population", 30)),
        mutation_rate=float(c.get("mutation_rate", 0.1)),
        seed=c.get("seed"),
        common_line=bool(c.get("common_line", False)),
    )
    return parts, sheets, config


def result_to_dict(r: NestResult) -> dict:
    return {
        "generation": r.generation,
        "utilization": r.utilization,
        "used_utilization": r.used_utilization,
        "placements": [asdict(p) for p in r.placements],
        "unplaced": [asdict(u) for u in r.unplaced],
    }

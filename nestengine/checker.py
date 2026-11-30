"""배치 결과 성질 검증 — nfp/placement와 독립적인 기하 재검증.

검사 항목:
1. out_of_sheet: 파트가 시트 margin 사각형 내부에 있는가
2. overlap:     파트 재료 영역(외곽 − 구멍)끼리 겹치는가
3. gap:         파트 간 거리 ≥ effective_gap − 0.01mm 인가
4. hole:        구멍에 걸친 파트가 구멍 안에 완전히 들어가 있는가
"""

from __future__ import annotations

from .clipper_util import area_of, difference, intersection
from .geometry import ensure_ccw, rotate_deg, translate
from .io_json import parse_input
from .model import Ring
from .offset import inflate

TOL = 0.01          # mm — 간격 허용오차
AREA_TOL = 1e-3     # mm² — 교차 면적 판정 하한


def _transform(ring: Ring, rotation: float, x: float, y: float) -> Ring:
    return translate(rotate_deg(ring, rotation), x, y)


def check_result(data: dict, result: dict) -> list[str]:
    parts, sheets, config = parse_input(data)
    part_by_id = {p.id: p for p in parts}
    violations: list[str] = []

    # 시트 전개: sheet_index → Sheet (결과의 sheet_id 기준)
    sheet_by_id = {s.id: s for s in sheets}

    # 결과 형식 검증: 수량 대조
    total_quantity = sum(p.quantity for p in parts)
    n_result = len(result.get("placements", [])) + len(result.get("unplaced", []))
    if n_result != total_quantity:
        violations.append(f"count:배치+미배치 {n_result} != 전체 수량 {total_quantity}")

    seen_instances: set[tuple[str, int]] = set()
    placed = []  # (label, sheet_key, rings[material], outer_t, holes_t)
    for pl in result.get("placements", []):
        pid, inst = pl["part_id"], pl["instance"]
        label = f"{pid}#{inst}"
        part = part_by_id.get(pid)
        if part is None:
            violations.append(f"unknown:{label}")
            continue
        sheet = sheet_by_id.get(pl["sheet_id"])
        if sheet is None:
            violations.append(f"unknown_sheet:{label}")
            continue

        # 결과 형식 검증 (리뷰 I3)
        if (pid, inst) in seen_instances:
            violations.append(f"duplicate:{label}")
        seen_instances.add((pid, inst))
        if not isinstance(inst, int) or inst < 0 or inst >= part.quantity:
            violations.append(f"instance:{label}")
        if not any(abs(pl["rotation"] - r) < 1e-9 for r in part.rotations):
            violations.append(f"rotation:{label}")
        if part.group != sheet.group:
            violations.append(f"group:{label}")
        if not isinstance(pl["sheet_index"], int) or pl["sheet_index"] < 0 or pl["sheet_index"] >= sheet.count:
            violations.append(f"sheet_index:{label}")

        outer_t = _transform(part.outer, pl["rotation"], pl["x"], pl["y"])
        holes_t = [_transform(h, pl["rotation"], pl["x"], pl["y"]) for h in part.holes]

        # 1. 시트(margin 포함) 내부 — bbox 비교
        xs = [p[0] for p in outer_t]
        ys = [p[1] for p in outer_t]
        m = sheet.margin
        if (
            min(xs) < m - TOL
            or min(ys) < m - TOL
            or max(xs) > sheet.width - m + TOL
            or max(ys) > sheet.height - m + TOL
        ):
            violations.append(f"out_of_sheet:{label}")

        placed.append(
            (label, (pl["sheet_id"], pl["sheet_index"]), [outer_t] + holes_t, outer_t, holes_t)
        )

    half = max(0.0, (config.effective_gap - TOL) / 2.0)

    for i in range(len(placed)):
        la, sa, rings_a, outer_a, holes_a = placed[i]
        for j in range(i + 1, len(placed)):
            lb, sb, rings_b, outer_b, holes_b = placed[j]
            if sa != sb:
                continue

            # 4. 구멍 관련: B가 A의 구멍과 겹치면 완전 포함이어야 함 (대칭 검사)
            hole_pair = False
            hole_violated = False
            # 상대 파트는 '재료 영역'(외곽 − 자기 구멍)으로 비교한다. 외곽 전체로 비교하면
            # 이중 중첩(구멍 안 파트의 구멍 안 파트)을 위반으로 오탐한다.
            for holes, other_material, lo in ((holes_a, rings_b, lb), (holes_b, rings_a, la)):
                for hole in holes:
                    hole_ccw = ensure_ccw(hole)
                    inside = area_of(intersection(other_material, [hole_ccw]))
                    if inside > AREA_TOL:
                        hole_pair = True
                        # 삐져나온 면적은 clipper difference로 직접 계산
                        # (float 면적과의 양자화 오차 오탐 방지)
                        outside_area = area_of(difference(other_material, [hole_ccw]))
                        if outside_area > AREA_TOL:  # 구멍 밖으로 삐져나감
                            violations.append(f"hole:{lo}")
                            hole_violated = True
            if hole_violated:
                continue

            # 2. 재료 영역 겹침
            if not hole_pair and area_of(intersection(rings_a, rings_b)) > AREA_TOL:
                violations.append(f"overlap:{la}~{lb}")
                continue

            # 3. 간격 — 팽창 형상 교차
            if half > 0:
                infl_a = inflate(rings_a, half)
                infl_b = inflate(rings_b, half)
                if area_of(intersection(infl_a, infl_b)) > AREA_TOL:
                    violations.append(f"gap:{la}~{lb}")

    return violations

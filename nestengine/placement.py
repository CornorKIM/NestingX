"""배치 — 복수 시트 + 구멍 안 배치.

후보 위치 = 허용 영역(IFP)의 꼭짓점 + 차단(NFP) 링의 꼭짓점 + 경계 교점 중
영역 안(경계 포함)이고 어떤 NFP의 내부(strict)도 아닌 점.
맞닿는 배치(면적 0 접촉)를 허용하기 위해 clipper difference 대신
정확한 점 분류(point_state)를 사용한다.

후보 선택 기준
- 원판 평면: 지금까지 놓인 파트 + 이 파트의 묶음 bbox가 가장 작은 점 (점수 = 폭×2 + 높이,
  Deepnest 방식). 좌하단 기준은 "낮을수록 좋다"라 파트를 바닥에 나란히 늘어놓아
  ㄴ·ㄷ자 같은 형상의 맞물림을 막았다 (docs/HANDOFF.md §7.1 실험).
- 구멍 안: 좌하단.

회전: 유전자(GA)가 정한 회전만 먼저 시도하고, 어디에도 안 들어갈 때만 다른 허용 회전으로
대체한다. 배치가 회전을 탐욕적으로 고르면 GA가 회전 조합을 탐색하지 못한다.

우선순위: 배치된 파트의 구멍 영역 → 시트 평면(면적 오름차순 전개 순서).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pyclipper

from .clipper_util import SCALE, clip_polylines, point_state, to_clip, union
from .geometry import bbox, rotate_deg, signed_area, translate
from .model import Config, Placement, Ring, Sheet, Unplaced
from .nfp import NfpCache, ifp_rect, ifp_ring, nfp
from .offset import PreparedPart


@dataclass
class PlacementOutcome:
    placements: list[Placement]
    unplaced: list[Unplaced]
    utilization: float   # Σ파트 원본면적 / Σ사용된 시트 전체면적
    fitness: tuple       # (미배치 수, 미배치 면적, 사용 원판 면적 합, 마지막 원판의 파트 면적, (마지막 원판 사용 폭, 높이))
    # 실사용 수율: 마지막 원판은 사용 폭까지만 소모로 본다 (오른쪽 잔재는 재사용 가능)
    used_utilization: float = 0.0


@dataclass
class _Placed:
    prep: PreparedPart
    rotation: float
    x: float
    y: float
    sheet_slot: int                      # 전개된 시트 슬롯 index
    children: dict[int, list["_Placed"]] = field(default_factory=dict)  # hole_idx → 내부 파트


def _rotated_comp(prep: PreparedPart, rot: float) -> Ring:
    return rotate_deg(prep.comp_outer, rot) if rot else list(prep.comp_outer)


class _FastRegion:
    """정수 경로와 bbox를 한 번만 만들어 두고 점 상태를 반복 판정 (성능 최적화).

    링이 많으면(차단 NFP) 균일 격자에 bbox를 등록해 점 근처의 링만 판정한다.
    모든 링이 바깥 링(양의 면적)이면 하나라도 strict 내부일 때 바로 1을 돌려준다.
    """

    GRID_MIN = 6

    def __init__(self, rings: list[Ring]):
        self.items = []
        for r in rings:
            path = to_clip(r)
            if not path:
                continue
            xs = [p[0] for p in path]
            ys = [p[1] for p in path]
            sign = 1 if signed_area(r) > 0 else -1
            self.items.append((min(xs), min(ys), max(xs), max(ys), path, sign))
        self.all_outer = all(it[5] > 0 for it in self.items)
        self.grid = None
        if len(self.items) >= self.GRID_MIN:
            gx0 = min(it[0] for it in self.items)
            gy0 = min(it[1] for it in self.items)
            gx1 = max(it[2] for it in self.items)
            gy1 = max(it[3] for it in self.items)
            n = max(1, int(len(self.items) ** 0.5 * 1.5))
            cw = (gx1 - gx0) // n + 1
            ch = (gy1 - gy0) // n + 1
            cells: dict[tuple[int, int], list] = {}
            for it in self.items:
                for i in range((it[0] - gx0) // cw, (it[2] - gx0) // cw + 1):
                    for j in range((it[1] - gy0) // ch, (it[3] - gy0) // ch + 1):
                        cells.setdefault((i, j), []).append(it)
            self.grid = (gx0, gy0, gx1, gy1, cw, ch, cells)

    def state(self, pt: tuple[float, float]) -> int:
        """1 = strict 내부, 0 = 경계 위, -1 = 외부 (point_state와 동일 규약)."""
        x, y = round(pt[0] * SCALE), round(pt[1] * SCALE)
        items = self.items
        if self.grid is not None:
            gx0, gy0, gx1, gy1, cw, ch, cells = self.grid
            if x < gx0 or x > gx1 or y < gy0 or y > gy1:
                return -1
            items = cells.get(((x - gx0) // cw, (y - gy0) // ch), ())
        winding = 0
        on_boundary = False
        all_outer = self.all_outer
        for x0, y0, x1, y1, path, sign in items:
            if x < x0 or x > x1 or y < y0 or y > y1:
                continue  # bbox 밖이면 이 링의 외부 — 비싼 판정 생략
            r = pyclipper.PointInPolygon((x, y), path)
            if r == -1:
                on_boundary = True
            elif r == 1:
                if all_outer:
                    return 1
                winding += sign
        if winding > 0:
            return 1
        return 0 if on_boundary else -1


def _bottom_left(pt: tuple[float, float]) -> tuple:
    return (pt[1], pt[0])


NUDGES = (0.001, 0.002, 0.004)   # mm — 교점을 옮겨 볼 거리 (clipper 격자 1~4칸)
NUDGE_DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1))

# 원판 평면: 오른쪽 끝 차이가 이 안이면 더 낮은 자리를 고른다 (새 열을 바닥부터 시작하게).
X_SLACK_FRAC = 0.04     # 파트 폭에 대한 비율
X_SLACK_MAX = 10.0      # mm


def _prefer(a: tuple, b: tuple, tol: float) -> bool:
    """원판 평면 점수 a가 b보다 좋은가 — (오른쪽 끝, 위쪽 끝, 바닥, x). 오른쪽 끝이 tol 안이면 위·바닥 먼저."""
    if abs(a[0] - b[0]) <= tol:
        return (a[1], a[2], a[0], a[3]) < (b[1], b[2], b[0], b[3])
    return a[0] < b[0]


def _best_candidate(
    region: list[Ring], blocked: list[Ring], bound: tuple | None = None, key=_bottom_left, tol: float = 0.0
) -> tuple[float, float] | None:
    """허용 영역(region) 안이면서 blocked의 strict 내부가 아닌 점 중 key가 가장 작은 점.

    bound가 주어지면 key가 그보다 작은 점만 찾는다(없으면 None).
    후보 = 영역 꼭짓점 + NFP 꼭짓점 + 경계 교점. 꼭짓점만으로는 NFP×IFP 엣지 교점을
    놓쳐 연속 직사각형 배치가 실패하므로, 경계 폴리라인 클리핑의 끝점(=교점)을 더한다.
    key는 싸게 계산되므로 전부 매기고 정렬한 뒤, 비싼 유효성 판정은 앞에서부터 하다가
    첫 유효점에서 멈춘다.
    """
    raw: list[tuple[float, float]] = [pt for ring in region for pt in ring]
    inter: set = set()   # 경계 교점 — 0.001mm 격자로 반올림돼 경계 안쪽으로 판정될 수 있다
    if blocked:
        raw.extend(pt for ring in blocked for pt in ring)
        u = union(blocked)
        for pl in clip_polylines(region, u, pyclipper.CT_DIFFERENCE):
            raw.extend(pl)
            inter.update(pl)
        for pl in clip_polylines(u, region, pyclipper.CT_INTERSECTION):
            raw.extend(pl)
            inter.update(pl)
    scored = sorted((key(pt), pt) for pt in raw)

    fr_region = _FastRegion(region)
    fr_blocked = _FastRegion(blocked)

    def ok(pt) -> bool:
        return not (fr_region.state(pt) == -1 or fr_blocked.state(pt) == 1)

    def valid(pt):
        """유효하면 그 점, 교점이 반올림 때문에 막힌 안쪽이면 바로 옆의 빈 점, 아니면 None.

        비스듬한 변끼리 바짝 붙는 자리는 교점으로만 나오는데, 반올림으로 0.001mm 안쪽에 떨어지면
        버려져 맞물림을 놓쳤다 (v0.1.18까지). 옮긴 점은 실제로 비어 있는 자리라 겹침은 없다.
        """
        if ok(pt):
            return pt
        if pt not in inter:
            return None
        for d in NUDGES:
            for ux, uy in NUDGE_DIRS:
                q = (pt[0] + ux * d, pt[1] + uy * d)
                if ok(q):
                    return q
        return None

    if tol <= 0:
        for k, pt in scored:
            if bound is not None and k >= bound:
                return None
            q = valid(pt)
            if q is not None:
                return q
        return None

    # 허용 폭(tol) 비교: 오른쪽 끝이 가장 작은 유효점을 찾고, 그보다 tol 안쪽의 후보 중 위·바닥이 낮은 유효점
    limit = bound[0] + tol if bound is not None else float("inf")
    first = None
    end = 0
    for end, (k, pt) in enumerate(scored):
        if k[0] > limit:
            return None
        if valid(pt) is not None:
            first = k
            break
    if first is None:
        return None
    window = []
    for k, pt in scored[end:]:
        if k[0] > first[0] + tol:
            break
        window.append((k, pt))
    window.sort(key=lambda kp: (kp[0][1], kp[0][2], kp[0][0], kp[0][3]))
    for k, pt in window:
        q = valid(pt)
        if q is not None:
            if bound is not None and not _prefer(k, bound, tol):
                return None
            return q
    return None


def _rotation_tiers(prep: PreparedPart, gene_rot: float | None) -> list[list[float]]:
    """[유전자 회전], [나머지 허용 회전] — 앞 단계에서 자리를 찾으면 뒤 단계는 시도하지 않는다.

    gene_rot = None('자동'): 허용 회전을 모두 겨뤄 가장 좋은 자리를 고른다 — 같은 파트를 180° 돌려
    벽돌처럼 맞물리게 하는 데 쓴다 (첫 배치와 GA의 한 선택지).
    """
    allowed = auto_rotations_of(prep.part)
    if gene_rot is None:
        return [allowed]
    if gene_rot in prep.part.rotations:
        rest = [r for r in allowed if r != gene_rot]
        return [[gene_rot], rest] if rest else [[gene_rot]]
    return [allowed]


AUTO_ROTATION_LIMIT = 8  # 허용 회전이 이보다 많으면 '자동'은 4방향만 겨룬다


def auto_rotations_of(part) -> list[float]:
    """'자동' 회전 후보 — 자유 회전 파트는 모양에서 고른 첫 배치 후보, 아니면 _auto_rotations."""
    if getattr(part, "auto_rotations", None):
        return list(part.auto_rotations)
    return _auto_rotations(list(part.rotations))


def _auto_rotations(allowed: list[float]) -> list[float]:
    """'자동' 회전 후보. 회전이 촘촘하면(5° 간격 72가지 등) 0·90·180·270°에 가장 가까운 허용 각 4개만 —
    모두 겨루면 첫 배치가 15분 넘게 걸렸다. 세밀한 각은 GA가 유전자로 골라 시험한다."""
    if len(allowed) <= AUTO_ROTATION_LIMIT:
        return allowed
    picked: list[float] = []
    for target in (0.0, 90.0, 180.0, 270.0):
        best = min(allowed, key=lambda r: min(abs(r - target) % 360, 360 - abs(r - target) % 360))
        if best not in picked:
            picked.append(best)
    return picked


def _bundle_key(slot_box, comp_box):
    """원판 평면 후보 점수 — 좌하단에서 시작해 위로 한 열을 채우고 오른쪽으로 (오른쪽 잔재 최대).

    놓인 파트 묶음 bbox ∪ 이 파트 bbox 의 (오른쪽 끝, 위쪽 끝) 이 작을수록, 같으면 낮고 왼쪽인 자리.
    오른쪽 끝을 먼저 보므로 위로 공간이 남아 있으면 열을 넓히지 않는다. (0.1mm 단위로 비교)
    """
    cx0, cy0, cx1, cy1 = comp_box

    def key(pt):
        px, py = pt
        x1, y1 = px + cx1, py + cy1
        if slot_box is not None:
            x1, y1 = max(x1, slot_box[2]), max(y1, slot_box[3])
        return (round(x1, 1), round(y1, 1), round(py, 1), px)

    return key


def _nfp_blocked(
    others: list[_Placed], prep: PreparedPart, rot: float, comp_rot: Ring, cache: NfpCache
) -> list[Ring]:
    blocked: list[Ring] = []
    for q in others:
        # NFP(회전 r의 A, 회전 r의 B) = NFP(A, B)를 r만큼 돌린 것 → 상대 회전이 같으면 한 번만 계산한다.
        rel = round((rot - q.rotation) % 360.0, 6)
        base = cache.get(("nfp", q.prep.shape or q.prep.part.id, prep.shape or prep.part.id, rel),
                         lambda q=q, rel=rel: nfp(list(q.prep.comp_outer), _rotated_comp(prep, rel)))
        if q.rotation % 360.0:
            rings = cache.get(("nfp-rot", q.prep.shape or q.prep.part.id, prep.shape or prep.part.id, rel, q.rotation),
                              lambda b=base, r=q.rotation: [rotate_deg(ring, r) for ring in b])
        else:
            rings = base
        blocked.extend(translate(r, q.x, q.y) for r in rings)
    return blocked


def place_all(
    preps: list[PreparedPart],
    order: list[int],
    rotations: list[float],
    sheets: list[Sheet],
    config: Config,
    cache: NfpCache,
    should_stop=None,
    on_placed=None,
) -> PlacementOutcome:
    """on_placed(done, total): 인스턴스 하나를 다룰 때마다 (진행 표시용)."""
    # 인스턴스 번호 (preps 인덱스 순서, 파트별 0부터)
    counters: dict[str, int] = {}
    instance_of: list[int] = []
    for prep in preps:
        n = counters.get(prep.part.id, 0)
        instance_of.append(n)
        counters[prep.part.id] = n + 1

    # 시트 전개: 면적 오름차순, count만큼. slot = 전개 순서 index
    expanded: list[tuple[Sheet, int]] = []  # (sheet, sheet_index within type)
    for sheet in sorted(sheets, key=lambda s: s.width * s.height):
        for i in range(sheet.count):
            expanded.append((sheet, i))

    floor_by_slot: dict[int, list[_Placed]] = {slot: [] for slot in range(len(expanded))}
    box_by_slot: dict[int, tuple | None] = {slot: None for slot in range(len(expanded))}
    all_placed: list[_Placed] = []
    placements: list[Placement] = []
    unplaced: list[Unplaced] = []
    unplaced_area = 0.0

    for done, idx in enumerate(order):
        if on_placed is not None:
            on_placed(done, len(order))
        prep = preps[idx]
        if should_stop is not None and should_stop():
            # 중지: 남은 인스턴스는 미배치로 기록하고 즉시 부분 결과 반환 (FR-3.6)
            unplaced.append(Unplaced(prep.part.id, instance_of[idx], "stopped"))
            unplaced_area += prep.area
            continue
        chosen = None  # (kind, ...)

        tiers = _rotation_tiers(prep, rotations[idx])

        # 1) 구멍 영역 우선 (좌하단 기준)
        best_hole = None  # ((y, x), rot, px, py, host)
        for tier in tiers:
            for rot in tier:
                comp_rot = _rotated_comp(prep, rot)
                mx0, my0, mx1, my1 = bbox(comp_rot)
                for host in all_placed:
                    if host.prep.part.group != prep.part.group:
                        continue  # 다른 두께·재료 파트의 구멍에는 넣지 않는다
                    for hi, hole in enumerate(host.prep.comp_holes):
                        hole_rot = rotate_deg(hole, host.rotation) if host.rotation else list(hole)
                        # 필요조건: 평행이동만으로 구멍 안에 들어가려면 bbox도 들어가야 한다.
                        # 이 검사로 볼트 구멍 같은 작은 구멍의 비싼 ifp_ring 계산을 건너뛴다.
                        hx0, hy0, hx1, hy1 = bbox(hole_rot)
                        if mx1 - mx0 > hx1 - hx0 + 1e-9 or my1 - my0 > hy1 - hy0 + 1e-9:
                            continue
                        region_key = ("ifph", host.prep.shape or host.prep.part.id, host.rotation, hi,
                                      prep.shape or prep.part.id, rot)
                        region_local = cache.get(
                            region_key, lambda h=hole_rot, m=comp_rot: ifp_ring(h, m)
                        )
                        if not region_local:
                            continue
                        region = [translate(r, host.x, host.y) for r in region_local]
                        siblings = host.children.get(hi, [])
                        blocked = _nfp_blocked(siblings, prep, rot, comp_rot, cache)
                        pt = _best_candidate(region, blocked, best_hole[0] if best_hole else None)
                        if pt is not None:
                            best_hole = ((pt[1], pt[0]), rot, pt[0], pt[1], (host, hi))
            if best_hole is not None:
                break
        if best_hole is not None:
            _, rot, px, py, (host, hi) = best_hole
            node = _Placed(prep, rot, px, py, host.sheet_slot)
            host.children.setdefault(hi, []).append(node)
            all_placed.append(node)
            sheet, sheet_index = expanded[host.sheet_slot]
            placements.append(Placement(prep.part.id, instance_of[idx], sheet.id, sheet_index, px, py, rot))
            continue

        # 2) 시트 평면 — 전개 순서대로 첫 번째 들어가는 시트 (묶음 최소 기준)
        for slot, (sheet, sheet_index) in enumerate(expanded):
            if sheet.group != prep.part.group:
                continue  # 두께·재료 그룹이 다른 원판에는 놓지 않는다
            best = None  # (key, rot, px, py, comp_box)
            for tier in tiers:
                for rot in tier:
                    comp_rot = _rotated_comp(prep, rot)
                    ifp = ifp_rect(sheet.width, sheet.height, sheet.margin, comp_rot)
                    if ifp is None:
                        continue
                    comp_box = bbox(comp_rot)
                    key = _bundle_key(box_by_slot[slot], comp_box)
                    blocked = _nfp_blocked(floor_by_slot[slot], prep, rot, comp_rot, cache)
                    tol = min(X_SLACK_MAX, X_SLACK_FRAC * (comp_box[2] - comp_box[0]))
                    pt = _best_candidate([ifp], blocked, best[0] if best else None, key=key, tol=tol)
                    if pt is not None:
                        best = (key(pt), rot, pt[0], pt[1], comp_box)
                if best is not None:
                    break
            if best is not None:
                _, rot, px, py, (cx0, cy0, cx1, cy1) = best
                sb = box_by_slot[slot]
                part_box = (px + cx0, py + cy0, px + cx1, py + cy1)
                box_by_slot[slot] = part_box if sb is None else (
                    min(sb[0], part_box[0]), min(sb[1], part_box[1]),
                    max(sb[2], part_box[2]), max(sb[3], part_box[3]))
                node = _Placed(prep, rot, px, py, slot)
                floor_by_slot[slot].append(node)
                all_placed.append(node)
                placements.append(Placement(prep.part.id, instance_of[idx], sheet.id, sheet_index, px, py, rot))
                chosen = slot
                break
        if chosen is None:
            unplaced.append(Unplaced(prep.part.id, instance_of[idx], "no_space"))
            unplaced_area += prep.area

    return summarize(expanded, all_placed, placements, unplaced, unplaced_area)


def summarize(expanded, all_placed: list[_Placed], placements: list[Placement], unplaced: list[Unplaced],
              unplaced_area: float) -> PlacementOutcome:
    """배치 결과의 평가값 — 탐욕 배치(place_all)와 열 무늬 배치(pattern)가 같은 기준을 쓴다."""
    box_by_slot: dict[int, tuple] = {}
    for node in all_placed:
        cx0, cy0, cx1, cy1 = bbox(_rotated_comp(node.prep, node.rotation))
        b = (node.x + cx0, node.y + cy0, node.x + cx1, node.y + cy1)
        sb = box_by_slot.get(node.sheet_slot)
        box_by_slot[node.sheet_slot] = b if sb is None else (
            min(sb[0], b[0]), min(sb[1], b[1]), max(sb[2], b[2]), max(sb[3], b[3]))
    # 평가값
    used_slots = sorted({p.sheet_slot for p in all_placed})
    placed_area = sum(p.prep.area for p in all_placed)
    if used_slots:
        used_area = sum(expanded[s][0].width * expanded[s][0].height for s in used_slots)
        last_box = box_by_slot.get(used_slots[-1])
        # 마지막 원판은 왼쪽 아래부터 채우므로 원판 원점 기준 폭·높이로 점수를 매긴다
        # (배치 기준과 같은 폭×2 + 높이 — 오른쪽 잔재를 넓게 남길수록 좋다).
        # (사용 폭, 사용 높이) — 배치 기준과 같은 순서: 오른쪽 잔재를 넓게 남길수록 좋다
        last_score = (round(last_box[2], 1), round(last_box[3], 1)) if last_box else (0.0, 0.0)
        utilization = placed_area / used_area
        # 엔진 우선순위: ① 원판 한 장에 최대한 많이 — 원판 장수, 그다음 마지막 원판에 남는 양이 적을수록
        # (앞 원판을 꽉 채움) ③ 잔재 — 마지막 원판의 사용 폭·높이. (② 규칙적 배열은 engine에서 무늬 배치 선호로)
        last_load = round(sum(p.prep.area for p in all_placed if p.sheet_slot == used_slots[-1]), 1)
        fitness = (len(unplaced), unplaced_area, used_area, last_load, last_score)
        last_sheet = expanded[used_slots[-1]][0]
        last_full = last_sheet.width * last_sheet.height
        consumed = used_area - last_full
        if last_box is not None:
            consumed += last_sheet.height * min(last_sheet.width, max(0.0, last_box[2]))
        used_utilization = placed_area / consumed if consumed > 0 else 0.0
    else:
        utilization = 0.0
        used_utilization = 0.0
        fitness = (len(unplaced), unplaced_area, 0.0, 0.0, (0.0, 0.0))

    return PlacementOutcome(placements, unplaced, utilization, fitness, used_utilization)

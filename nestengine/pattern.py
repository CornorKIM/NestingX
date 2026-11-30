"""열 무늬 배치 — 같은 파트가 여러 개일 때 한 열을 무늬로 쌓고 그 열을 오른쪽으로 반복한다.

1. 원판 높이만큼 한 열을 아래에서 위로 쌓는다. 놓을 때마다 허용 회전을 모두 겨뤄 가장 낮게 들어가는
   자리를 고르므로 ㄱ·ㄴ(0°·180°)처럼 번갈아 맞물린다. 열 폭(파트 폭의 1~2.5배)을 여러 가지로 시험한다.
2. 그 열을 오른쪽으로 옮겨도 겹치지 않는 가장 가까운 간격(열끼리 맞물림 포함)을 NFP로 구한다.
3. 열 무늬를 원판마다 왼쪽부터 반복하고, 수량이 모자라면 마지막 열은 아래부터 채운다
   → 오른쪽 잔재는 원판 길이 그대로, 마지막 열 위쪽에도 잔재가 남는다.
4. 열 폭 후보마다 전체 배치를 만들어 엔진과 같은 평가값으로 가장 좋은 것을 고른다.
"""

from __future__ import annotations

from .geometry import bbox, signed_area, translate
from .model import Config, Placement, Sheet, Unplaced
from .nfp import NfpCache, ifp_rect
from .offset import PreparedPart
from .placement import PlacementOutcome, _best_candidate, _nfp_blocked, _Placed, _rotated_comp, summarize

WIDTH_FACTORS = (1.0, 1.15, 1.3, 1.5, 1.75, 2.0, 2.5)
ZIGZAG_SPAN = 0.35           # 엇갈림 폭 후보: 파트 폭의 ±35%
ZIGZAG_STEPS = 9             # 한쪽 방향 후보 수
MAX_SHIFT_CHECK = 3          # 열 k와 k+1..k+3이 겹치지 않는지 확인
SAFETY = 0.01                # mm — 열 간격 여유 (검사기 허용오차 안)


def _expand(sheets: list[Sheet]) -> list[tuple[Sheet, int]]:
    out = []
    for sheet in sorted(sheets, key=lambda s: s.width * s.height):
        for i in range(sheet.count):
            out.append((sheet, i))
    return out


def build_column(prep: PreparedPart, sheet: Sheet, width: float, cache: NfpCache) -> list[_Placed]:
    """폭 width의 왼쪽 띠 안에서 아래부터 위로 쌓은 한 열 (가장 낮은 위쪽 끝 → 왼쪽 순)."""
    m = sheet.margin
    placed: list[_Placed] = []
    while True:
        best = None
        for rot in (prep.part.auto_rotations or prep.part.rotations):
            comp = _rotated_comp(prep, rot)
            cb = bbox(comp)
            ifp = ifp_rect(sheet.width, sheet.height, m, comp)
            if ifp is None:
                continue
            rx0 = max(ifp[0][0], m - cb[0])
            rx1 = min(ifp[1][0], m + width - cb[2])
            if rx1 < rx0 - 1e-9:
                continue
            rx1 = max(rx1, rx0)
            region = [(rx0, ifp[0][1]), (rx1, ifp[0][1]), (rx1, ifp[2][1]), (rx0, ifp[2][1])]
            blocked = _nfp_blocked(placed, prep, rot, comp, cache)

            def key(pt, cb=cb):
                return (round(pt[1] + cb[3], 1), round(pt[0] + cb[2], 1), pt[0])

            pt = _best_candidate([region], blocked, best[0] if best else None, key=key)
            if pt is not None:
                best = (key(pt), rot, pt)
        if best is None:
            return placed
        _, rot, (x, y) = best
        placed.append(_Placed(prep, rot, x, y, 0))


def zigzag_column(prep: PreparedPart, sheet: Sheet, rots: tuple, dx: float, cache: NfpCache) -> list[_Placed]:
    """회전을 rots 순서로 번갈아, 홀수 번째를 dx만큼 옆으로 비켜 아래에서 위로 쌓은 한 열.

    비켜 놓으면 비스듬한 변을 따라 더 깊이 내려앉아 한 열에 더 들어갈 수 있다 (열은 그만큼 넓어짐).
    파트마다 x를 고정하고 그 수직선에서 가장 낮은 빈 자리에 놓는다.
    """
    m = sheet.margin
    left = m + max(0.0, -dx)
    placed: list[_Placed] = []
    k = 0
    while True:
        r = rots[k % len(rots)]
        comp = _rotated_comp(prep, r)
        cb = bbox(comp)
        x = left - cb[0] + (dx if k % 2 else 0.0)
        ifp = ifp_rect(sheet.width, sheet.height, m, comp)
        if ifp is None or x < ifp[0][0] - 1e-9 or x > ifp[1][0] + 1e-9:
            return placed
        region = [(x, ifp[0][1]), (x + 0.001, ifp[0][1]), (x + 0.001, ifp[2][1]), (x, ifp[2][1])]
        blocked = _nfp_blocked(placed, prep, r, comp, cache)
        pt = _best_candidate([region], blocked, None, key=lambda p: (p[1], p[0]))
        if pt is None:
            return placed
        placed.append(_Placed(prep, r, pt[0], pt[1], 0))
        k += 1


def _inside_intervals(ring, y: float) -> list[tuple[float, float]]:
    """수평선 y가 링 내부를 지나는 x 구간들 (열린 구간)."""
    xs = []
    n = len(ring)
    for i in range(n):
        (x0, y0), (x1, y1) = ring[i], ring[(i + 1) % n]
        if (y0 <= y < y1) or (y1 <= y < y0):
            xs.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
    xs.sort()
    return [(xs[i], xs[i + 1]) for i in range(0, len(xs) - 1, 2)]


def column_pitch(column: list[_Placed], cache: NfpCache) -> float | None:
    """열을 오른쪽으로 dx 옮겨 겹치지 않는 가장 작은 dx (dx·2dx·3dx 모두 확인)."""
    forbidden: list[tuple[float, float]] = []
    for a in column:
        for b in column:
            rings = _nfp_blocked([a], b.prep, b.rotation, _rotated_comp(b.prep, b.rotation), cache)
            for ring in rings:
                if signed_area(ring) <= 0:
                    continue  # NFP 구멍은 막힌 것으로 (보수적)
                for lo, hi in _inside_intervals(ring, b.y):
                    forbidden.append((lo - b.x, hi - b.x))
    if not forbidden:
        return None

    def free(dx: float) -> bool:
        return all(not (lo + 1e-7 < dx < hi - 1e-7) for lo, hi in forbidden)

    for dx in sorted({hi for _, hi in forbidden if hi > 0}):
        if all(free(dx * k) for k in range(1, MAX_SHIFT_CHECK + 1)):
            return dx + SAFETY
    return None


def pattern_layout(preps: list[PreparedPart], sheets: list[Sheet], config: Config,
                   cache: NfpCache) -> PlacementOutcome | None:
    """같은 파트들만 있을 때의 열 무늬 배치. 해당하지 않거나 만들 수 없으면 None."""
    if len(preps) < 2 or len({p.part.id for p in preps}) != 1:
        return None
    prep = preps[0]
    expanded = [(s, i) for s, i in _expand(sheets) if s.group == prep.part.group]
    if not expanded:
        return None
    widest = max(bbox(_rotated_comp(prep, r))[2] - bbox(_rotated_comp(prep, r))[0]
                 for r in (prep.part.auto_rotations or prep.part.rotations))

    # 원판 종류마다 열 폭 후보별 무늬 (열, 간격, 열의 오른쪽 끝)
    patterns: dict[tuple, list] = {}
    for sheet, _ in expanded:
        dims = (sheet.width, sheet.height, sheet.margin)
        if dims in patterns:
            continue
        cands = []
        usable = sheet.width - 2 * sheet.margin

        def add(col):
            if not col:
                return
            x1 = max(bbox(translate(_rotated_comp(prep, p.rotation), p.x, p.y))[2] for p in col)
            key = tuple((p.rotation, round(p.x, 3), round(p.y, 3)) for p in col)
            if all(c[3] != key for c in cands):
                cands.append((col, column_pitch(col, cache), x1, key))

        for f in WIDTH_FACTORS:
            w = min(widest * f + 0.01, usable)
            add(build_column(prep, sheet, w, cache))
            if w >= usable:
                break
        # 지그재그 열: 회전 순서 × 엇갈림 폭
        cand = prep.part.auto_rotations or prep.part.rotations  # 자유 회전은 세운 방향 4개만 (24×24 조합은 너무 느림)
        rot_orders = {(a, b) for a in cand for b in cand}
        step = widest * ZIGZAG_SPAN / ZIGZAG_STEPS
        for rots in sorted(rot_orders):
            for i in range(-ZIGZAG_STEPS, ZIGZAG_STEPS + 1):
                if i == 0 and rots[0] == rots[1]:
                    continue  # 엇갈림 없는 같은 방향 쌓기는 위에서 이미 나온다
                add(zigzag_column(prep, sheet, rots, i * step, cache))
        patterns[dims] = cands
    types = {}
    for dims, cands in patterns.items():
        types[dims] = _pick_types(cands, cache)
    if not any(types.values()):
        return None

    planners: dict[tuple, _Planner] = {}
    all_placed: list[_Placed] = []
    placements: list[Placement] = []
    remaining = len(preps)
    for slot, (sheet, sheet_index) in enumerate(expanded):
        if remaining == 0:
            break
        dims = (sheet.width, sheet.height, sheet.margin)
        if not types.get(dims):
            continue
        planner = planners.setdefault(dims, _Planner(types[dims], sheet, cache))
        seq, xs, take = planner.plan(remaining)
        if not seq:
            continue
        for t, x0, k in zip(seq, xs, take):
            for p in planner.types[t].col[:k]:
                node = _Placed(prep, p.rotation, p.x + x0, p.y, slot)
                all_placed.append(node)
                placements.append(Placement(prep.part.id, len(preps) - remaining, sheet.id, sheet_index,
                                            node.x, node.y, node.rotation))
                remaining -= 1
    unplaced = [Unplaced(prep.part.id, len(preps) - remaining + i, "no_space") for i in range(remaining)]
    return summarize(expanded, all_placed, placements, unplaced, remaining * prep.area)


# ---------------------------------------------------------------------------
# 열 종류 조합 (원판마다 가장 많이 들어가는 열 순서)
# ---------------------------------------------------------------------------

MAX_TYPES = 8        # 조합에 쓰는 열 종류 수 (밀도 상위 + 개수 상위)


class _ColType:
    def __init__(self, col: list[_Placed], x1: float):
        self.col = col
        self.n = len(col)
        self.x1 = x1                                    # 왼쪽 여유에 붙여 만든 열의 오른쪽 끝
        self.tops = []                                  # 앞에서 k개까지의 (오른쪽 끝, 위쪽 끝)
        r = t = float("-inf")
        for p in col:
            b = bbox(translate(_rotated_comp(p.prep, p.rotation), p.x, p.y))
            r, t = max(r, b[2]), max(t, b[3])
            self.tops.append((r, t))


def _forbidden(a: list[_Placed], b: list[_Placed], cache: NfpCache) -> list[tuple[float, float]]:
    """열 b를 열 a에 대해 dx만큼 옮길 때 겹치는 dx 구간들 (열린 구간)."""
    out = []
    for pa in a:
        for pb in b:
            rings = _nfp_blocked([pa], pb.prep, pb.rotation, _rotated_comp(pb.prep, pb.rotation), cache)
            for ring in rings:
                if signed_area(ring) <= 0:
                    continue  # NFP 구멍(오목한 공간)은 열 간격 계산에서 막힌 것으로 본다 (보수적)
                for lo, hi in _inside_intervals(ring, pb.y):
                    out.append((lo - pb.x, hi - pb.x))
    return out


def _pick_types(cands: list, cache: NfpCache) -> list[_ColType]:
    """후보 열 중 조합에 쓸 것: 같은 열을 반복할 때의 밀도(개수 ÷ 간격) 상위 + 한 열 개수 상위."""
    items = []
    for col, pitch, x1, _ in cands:
        width = pitch or (x1 - min(bbox(translate(_rotated_comp(p.prep, p.rotation), p.x, p.y))[0] for p in col))
        items.append((len(col) / max(width, 1e-6), len(col), x1, col))
    chosen = []

    def take(it):
        if len(chosen) < MAX_TYPES and all(it[3] is not c[3] for c in chosen):
            chosen.append(it)

    # 한 열 개수마다 가장 좁은 열·가장 밀도 높은 열 (개수 많은 것부터) → 나머지는 밀도 순
    for n in sorted({it[1] for it in items}, reverse=True):
        same = [it for it in items if it[1] == n]
        take(min(same, key=lambda it: (it[2], -it[0])))
        take(max(same, key=lambda it: (it[0], -it[2])))
    for it in sorted(items, key=lambda it: (-it[0], it[2])):
        take(it)
    return [_ColType(it[3], it[2]) for it in chosen]


def _switches(seq: list[int]) -> int:
    """열 종류가 바뀌는 횟수 — 적을수록 규칙적."""
    return sum(1 for i in range(1, len(seq)) if seq[i] != seq[i - 1])


class _Planner:
    """한 종류 원판의 열 순서 고르기 — 왼쪽부터 열을 놓고, 앞의 열(최대 3개)과 겹치지 않는 가장 가까운 x."""

    def __init__(self, types: list[_ColType], sheet: Sheet, cache: NfpCache):
        self.types = types
        self.limit = sheet.width - sheet.margin + 1e-6
        self.cache = cache
        self.F: dict[tuple[int, int], list] = {}
        self.full = None

    def _f(self, i: int, j: int) -> list:
        if (i, j) not in self.F:
            self.F[(i, j)] = _forbidden(self.types[i].col, self.types[j].col, self.cache)
        return self.F[(i, j)]

    def _place(self, seq: list[int], xs: list[float], t: int) -> float | None:
        if not seq:
            x = 0.0
        else:
            cons = [(xs[j], self._f(seq[j], t)) for j in range(max(0, len(seq) - MAX_SHIFT_CHECK), len(seq))]
            cands = sorted({xs[-1]} | {xj + hi for xj, iv in cons for _, hi in iv if xj + hi > xs[-1]})
            x = None
            for c in cands:
                c += SAFETY
                if all(not (xj + lo + 1e-7 < c < xj + hi - 1e-7) for xj, iv in cons for lo, hi in iv):
                    x = c
                    break
            if x is None:
                return None
        return x if x + self.types[t].x1 <= self.limit else None

    def _search(self, need: int | None):
        """열 순서 = 열 종류 a를 k번 + 열 종류 b를 끝까지 (열 종류 최대 2가지 — 규칙적 배열).

        need=None: 가장 많이 들어가는 순서 (같으면 종류 바뀜 적음 → 사용 폭 작음).
        need=n: n개를 다 넣는 순서 중 종류 바뀜 적음 → 사용 폭·높이 작음 (잔재 큼).
        """
        best = None
        T = range(len(self.types))
        for a in T:
            for b in T:
                for k in range(0, 64):
                    if a == b and k:
                        break                     # 한 종류만이면 k는 의미 없음
                    seq: list[int] = []
                    xs: list[float] = []
                    count = 0
                    done = False
                    while True:
                        t = a if len(seq) < k else b
                        x = self._place(seq, xs, t)
                        if x is None:
                            break
                        ct = self.types[t]
                        if need is not None and count + ct.n >= need:
                            right, top = ct.tops[need - count - 1]
                            key = (_switches(seq + [t]), round(x + right, 1), round(top, 1))
                            if best is None or key < best[0]:
                                take = [self.types[s].n for s in seq] + [need - count]
                                best = (key, seq + [t], xs + [x], take)
                            done = True
                            break
                        seq.append(t)
                        xs.append(x)
                        count += ct.n
                    if need is None and seq:
                        key = (-count, _switches(seq), round(xs[-1] + self.types[seq[-1]].x1, 1))
                        if best is None or key < best[0]:
                            best = (key, list(seq), list(xs), [self.types[t].n for t in seq])
                    if len(seq) < k and not done:
                        break                     # a만으로도 k열이 안 들어감 → 더 큰 k는 소용없음
        return best

    def plan(self, remaining: int):
        """(열 종류 순서, 열 x 이동량, 열마다 넣을 개수)."""
        if self.full is None:
            self.full = self._search(None)
        if self.full is None:
            return [], [], []
        if remaining > sum(self.full[3]):
            return self.full[1], self.full[2], self.full[3]
        last = self._search(remaining)
        res = last or self.full
        return res[1], res[2], res[3]

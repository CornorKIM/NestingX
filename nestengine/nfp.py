"""NFP(No-Fit Polygon) / IFP(Inner-Fit Polygon) 계산 + 캐시.

규약: moving 폴리곤의 '로컬 원점 (0,0)'이 배치 기준점이다.
- nfp(fixed, moving): moving 원점이 오면 fixed와 겹치는 위치 영역 (팽창 형상 기준)
- ifp_*: moving이 컨테이너에 완전히 들어가는 원점 위치 영역
"""

from __future__ import annotations

from typing import Callable

from .clipper_util import difference, minkowski_sum, union
from .geometry import bbox, ensure_ccw, signed_area, translate
from .model import Ring


def _reflect(ring: Ring) -> Ring:
    return [(-x, -y) for x, y in ring]


def nfp(fixed: Ring, moving: Ring) -> list[Ring]:
    """fixed ⊕ (−moving). 결과 링은 |면적| 내림차순 (첫 링이 외곽, 음의 면적 = 구멍).

    clipper MinkowskiSum은 비볼록 쌍에서 내부가 비어 있는 띠(가짜 구멍)를 남길 수 있다.
    구멍마다 그 안의 한 점에 moving을 실제로 놓아 보고, fixed와 겹치지 않으면 진짜 구멍
    (입구가 좁아 밀어 넣을 수는 없지만 그 안에 놓을 수 있는 오목한 공간)으로 남기고,
    겹치면 가짜로 보고 메운다 (v0.1.24~, 그 전에는 구멍을 모두 메웠다).
    """
    raw = union(minkowski_sum(ensure_ccw(fixed), _reflect(moving)))
    outers = [r for r in raw if signed_area(r) > 0]
    holes = [r for r in raw if signed_area(r) < 0 and _is_real_hole(r, fixed, moving)]
    rings = _close(outers + holes)
    rings.sort(key=lambda r: abs(signed_area(r)), reverse=True)
    return rings


def _is_real_hole(hole: Ring, fixed: Ring, moving: Ring) -> bool:
    """구멍 안에서 경계와 가장 먼 점에 moving을 놓았을 때 fixed와 겹치지 않으면 진짜 구멍."""
    from .clipper_util import area_of, intersection
    from .geometry import point_in_ring

    ring = ensure_ccw(list(hole))
    p = _centroid(ring)
    if p is None or not point_in_ring(p, ring):  # 오목한 구멍이면 경계와 가장 먼 점 (느리므로 이때만)
        from .labels import label_spot

        spot = label_spot(ring, [])
        if spot is None or spot[2] < 1e-3:
            return False
        p = (spot[0], spot[1])
    placed = translate(ensure_ccw(list(moving)), p[0], p[1])
    return area_of(intersection([ensure_ccw(list(fixed))], [placed])) <= 1e-6


def _centroid(ring: Ring):
    a = cx = cy = 0.0
    n = len(ring)
    for i in range(n):
        (x0, y0), (x1, y1) = ring[i], ring[(i + 1) % n]
        c = x0 * y1 - x1 * y0
        a += c
        cx += (x0 + x1) * c
        cy += (y0 + y1) * c
    if abs(a) < 1e-12:
        return None
    return (cx / (3 * a), cy / (3 * a))


CLOSE_EPS = 0.01  # mm


def _close(rings: list[Ring]) -> list[Ring]:
    """닫힘 연산(팽창 후 수축)으로 폭 0에 가까운 실금·틈을 메운다.

    Minkowski 합이 경계가 안쪽으로 파고든 폭 0의 실금을 남기면 그 위의 점이 '경계 = 놓아도 됨'으로
    판정돼 파트가 겹쳤다 (원판 두 개 107mm² 겹침). 결과는 원래 NFP를 감싸므로 겹침 쪽으로 안전하다.
    """
    from .offset import inflate

    grown = inflate(rings, CLOSE_EPS)
    closed = inflate(grown, -CLOSE_EPS)   # 구멍(음의 면적)도 함께 — 2×EPS보다 좁은 구멍은 사라진다
    return closed if any(signed_area(r) > 0 for r in closed) else rings


def ifp_rect(width: float, height: float, inset: float, moving: Ring) -> Ring | None:
    """사각 시트 내부 원점 허용 영역 (해석적). 퇴화(점/선) 허용, 불가능하면 None."""
    minx, miny, maxx, maxy = bbox(moving)
    x0, x1 = inset - minx, width - inset - maxx
    y0, y1 = inset - miny, height - inset - maxy
    if x1 - x0 < -1e-9 or y1 - y0 < -1e-9:
        return None
    x1, y1 = max(x1, x0), max(y1, y0)
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def _edge_sweep(pattern: Ring, ring: Ring) -> list[Ring]:
    """pattern을 ring의 경계를 따라 스윕한 영역 조각들.

    각 ring 꼭짓점의 pattern 복사 + (ring 엣지 × pattern 엣지) 쿼드.
    clipper MinkowskiSum의 '빈 내부 띠' 문제를 피하는 완전한 팽창 구성.
    쿼드가 자기교차(나비)여도 NONZERO union이 양쪽 삼각형을 채운다.
    """
    pieces: list[Ring] = []
    n = len(ring)
    m = len(pattern)
    for i in range(n):
        q1 = ring[i]
        q2 = ring[(i + 1) % n]
        pieces.append(ensure_ccw(translate(pattern, q1[0], q1[1])))
        for j in range(m):
            p1 = pattern[j]
            p2 = pattern[(j + 1) % m]
            # 선분⊕선분 = 평행사변형(네 점의 볼록껍질).
            # 꼭짓점 순서에 따른 자기교차를 피하기 위해 네 삼각형으로 덮는다.
            a = (p1[0] + q1[0], p1[1] + q1[1])
            b = (p2[0] + q1[0], p2[1] + q1[1])
            c = (p2[0] + q2[0], p2[1] + q2[1])
            d = (p1[0] + q2[0], p1[1] + q2[1])
            for tri in ([a, b, c], [a, c, d], [a, b, d], [b, c, d]):
                if abs(signed_area(tri)) > 1e-12:
                    pieces.append(ensure_ccw(tri))
    return pieces


def ifp_ring(container: Ring, moving: Ring) -> list[Ring]:
    """임의 폴리곤 컨테이너(예: 구멍) 내부 원점 허용 영역.

    erosion = complement(dilate(complement)): 프레임에서 컨테이너를 뺀 '바깥' 영역을
    −moving으로 팽창시킨 차단 영역을 프레임에서 빼면 허용 영역이 남는다.
    """
    mb = bbox(moving)
    m0 = translate(moving, -mb[0], -mb[1])  # 원점을 bbox 최소 모서리로 정규화
    refl = _reflect(m0)

    cb = bbox(container)
    span = max(mb[2] - mb[0], mb[3] - mb[1]) + 10.0
    frame = [
        (cb[0] - span, cb[1] - span),
        (cb[2] + span, cb[1] - span),
        (cb[2] + span, cb[3] + span),
        (cb[0] - span, cb[3] + span),
    ]

    outside = difference([frame], [ensure_ccw(container)])
    blocked: list[Ring] = list(outside)
    for ring in outside:
        blocked.extend(_edge_sweep(refl, ring))
    # 민코프스키 항등식 A⊕B = (∂A⊕B) ∪ (A+b₀), b₀∈B(연결).
    # 경계 스윕이 놓치는 '내부 통째 포함' 위치를 refl의 재료 꼭짓점 평행이동 사본으로 보강.
    b0 = refl[0]
    for ring in outside:
        blocked.append([(x + b0[0], y + b0[1]) for x, y in ring])
    allowed = difference([frame], union(blocked))

    # 정규화 복원: 원래 moving 원점 기준 좌표로
    return [translate(r, -mb[0], -mb[1]) for r in allowed]


class NfpCache:
    def __init__(self) -> None:
        self._store: dict[tuple, list[Ring]] = {}
        self.hits = 0
        self.misses = 0

    def put(self, key: tuple, value: list[Ring]) -> None:
        self._store[key] = value

    def get(self, key: tuple, compute: Callable[[], list[Ring]]) -> list[Ring]:
        if key in self._store:
            self.hits += 1
        else:
            self.misses += 1
            self._store[key] = compute()
        return self._store[key]

"""Fusion 연동 좌표 수학 — adsk 무의존 (단위 테스트 대상).

단위: Fusion 내부 길이는 cm, 엔진은 mm.
면 좌표계: 원점 o, u(면 위 x축), v = n × u, n(바깥 법선). 바깥에서 면을 본 모양 그대로(거울상 아님).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

Vec = tuple[float, float, float]
CM_TO_MM = 10.0


def _sub(a, b) -> Vec:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a, b) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b) -> Vec:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _unit(a) -> Vec:
    n = math.sqrt(_dot(a, a))
    if n == 0:
        raise ValueError("길이가 0인 벡터")
    return (a[0] / n, a[1] / n, a[2] / n)


@dataclass(frozen=True)
class Frame:
    o: Vec
    u: Vec
    v: Vec
    n: Vec

    def to_dict(self) -> dict:
        return {"o": list(self.o), "u": list(self.u), "v": list(self.v), "n": list(self.n)}

    @staticmethod
    def from_dict(d: dict) -> "Frame":
        return Frame(tuple(d["o"]), tuple(d["u"]), tuple(d["v"]), tuple(d["n"]))


def face_frame(origin, normal, u_dir) -> Frame:
    """정규직교 오른손 좌표계. u는 n에 직교하도록 보정한다."""
    n = _unit(normal)
    u = _sub(u_dir, tuple(_dot(u_dir, n) * c for c in n))
    if _dot(u, u) < 1e-18:  # u_dir이 법선과 평행 → 임의의 직교 벡터
        u = _cross(n, (1.0, 0.0, 0.0)) if abs(n[0]) < 0.9 else _cross(n, (0.0, 1.0, 0.0))
    u = _unit(u)
    v = _cross(n, u)
    return Frame(tuple(origin), u, v, n)


def to_local(frame: Frame, p) -> Vec:
    """월드(cm) → 면 좌표(cm): (u 성분, v 성분, 법선 깊이)."""
    d = _sub(p, frame.o)
    return (_dot(d, frame.u), _dot(d, frame.v), _dot(d, frame.n))


def project_loop(frame: Frame, pts_cm) -> list[tuple[float, float]]:
    """면 위 3D 점들(cm) → 2D(mm)."""
    out = []
    for p in pts_cm:
        x, y, _ = to_local(frame, p)
        out.append((x * CM_TO_MM, y * CM_TO_MM))
    return out


def _matmul(a: list[float], b: list[float]) -> list[float]:
    return [sum(a[r * 4 + k] * b[k * 4 + c] for k in range(4)) for r in range(4) for c in range(4)]


def placement_matrix(
    frame: Frame, minx_mm: float, miny_mm: float,
    rotation_deg: float, x_mm: float, y_mm: float, sheet_offset_x_mm: float = 0.0,
) -> list[float]:
    """원본 바디(월드, cm) → 네스팅 결과 위치(cm)의 4x4 행렬, 행 우선 16개 값.

    엔진 규약과 동일: 파트 로컬(외곽 bbox 최소점 = 원점)을 원점 기준 반시계 회전 후 (x, y) 이동.
    기준면은 z=0, 바디는 z<0 쪽에 놓인다. 원판들은 +X 방향으로 sheet_offset만큼 떨어져 있다.
    """
    u, v, n, o = frame.u, frame.v, frame.n, frame.o
    to_face = [
        u[0], u[1], u[2], -_dot(u, o),
        v[0], v[1], v[2], -_dot(v, o),
        n[0], n[1], n[2], -_dot(n, o),
        0, 0, 0, 1,
    ]
    shift = [1, 0, 0, -minx_mm / CM_TO_MM, 0, 1, 0, -miny_mm / CM_TO_MM, 0, 0, 1, 0, 0, 0, 0, 1]
    r = math.radians(rotation_deg)
    c, s = math.cos(r), math.sin(r)
    rot = [c, -s, 0, 0, s, c, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1]
    move = [1, 0, 0, (x_mm + sheet_offset_x_mm) / CM_TO_MM, 0, 1, 0, y_mm / CM_TO_MM, 0, 0, 1, 0, 0, 0, 0, 1]
    return _matmul(move, _matmul(rot, _matmul(shift, to_face)))


def apply_matrix(m: list[float], p) -> Vec:
    return tuple(m[r * 4] * p[0] + m[r * 4 + 1] * p[1] + m[r * 4 + 2] * p[2] + m[r * 4 + 3] for r in range(3))


# ---------------------------------------------------------------- 스케치 프로파일 (D3)
def chain_segments(segs, tol: float = 1e-3) -> list[tuple[float, float]]:
    """곡선 조각들(점 목록, mm)을 끝점끼리 이어 닫힌 윤곽 하나로. 방향이 뒤집힌 조각은 뒤집어 잇는다."""
    pending = [list(s) for s in segs if len(s) >= 2]
    if not pending:
        raise ValueError("윤곽 곡선이 없습니다")

    def same(a, b):
        return abs(a[0] - b[0]) <= tol and abs(a[1] - b[1]) <= tol

    ring = pending.pop(0)
    while pending:
        end = ring[-1]
        for i, seg in enumerate(pending):
            if same(seg[0], end):
                ring.extend(seg[1:])
                break
            if same(seg[-1], end):
                ring.extend(list(reversed(seg))[1:])
                break
        else:
            raise ValueError("윤곽 곡선이 이어지지 않습니다")
        pending.pop(i)
    if len(ring) > 1 and same(ring[0], ring[-1]):
        ring.pop()
    if len(ring) < 3:
        raise ValueError("닫힌 윤곽이 아닙니다")
    return [(float(x), float(y)) for x, y in ring]


def _ring_box(ring):
    xs, ys = [p[0] for p in ring], [p[1] for p in ring]
    return min(xs), min(ys), max(xs), max(ys)


def _ring_area(ring) -> float:
    n = len(ring)
    return abs(sum(ring[i][0] * ring[(i + 1) % n][1] - ring[(i + 1) % n][0] * ring[i][1] for i in range(n))) / 2


def drop_filled_holes(items: list[dict], tol: float = 0.05) -> list[dict]:
    """스케치 전체를 골랐을 때: 다른 프로파일의 구멍을 채우는 영역(예: 사각 테 안의 원판)은 빼고 남긴다.

    items: [{"outer": ring, "holes": [ring, ...], ...}] (mm)
    """
    keep = []
    for i, it in enumerate(items):
        box, area = _ring_box(it["outer"]), _ring_area(it["outer"])
        filled = False
        for j, other in enumerate(items):
            if i == j:
                continue
            for h in other.get("holes") or []:
                hb = _ring_box(h)
                if all(abs(a - b) <= tol for a, b in zip(box, hb)) and abs(_ring_area(h) - area) <= 0.01 * max(area, 1e-9):
                    filled = True
                    break
            if filled:
                break
        if not filled:
            keep.append(it)
    return keep

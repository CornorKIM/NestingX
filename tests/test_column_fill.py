"""배치 규칙 (v0.1.17): 좌하단→좌상단 열 채움, 자동 회전 맞물림, 복잡한 윤곽 단순화."""

import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nestengine.checker import check_result  # noqa: E402
from nestengine.engine import nest  # noqa: E402
from nestengine.geometry import point_in_ring, signed_area  # noqa: E402
from nestengine.model import Part  # noqa: E402
from nestengine.nfp import nfp  # noqa: E402
from nestengine.offset import inflate, prepare_part  # noqa: E402


def wavy_part(n_wave=10, amp=8.0, pts=16):
    """평행사변형 250 x 593, 긴 두 변이 물결 (꼭짓점 300여 개)."""
    def wave(a, b):
        (x0, y0), (x1, y1) = a, b
        L = math.hypot(x1 - x0, y1 - y0)
        nx, ny = (y1 - y0) / L, -(x1 - x0) / L
        n = n_wave * pts
        return [(x0 + (x1 - x0) * k / n + nx * amp * math.sin(2 * math.pi * n_wave * k / n),
                 y0 + (y1 - y0) * k / n + ny * amp * math.sin(2 * math.pi * n_wave * k / n)) for k in range(n)]
    A, B, C, D, E, F = (0, 0), (150, 0), (250, 150), (250, 593), (100, 593), (0, 443)
    ring = [A, B, C] + wave(C, D)[1:] + [D, E, F] + wave(F, A)[1:]
    mx, my = min(p[0] for p in ring), min(p[1] for p in ring)
    return [[round(x - mx, 3), round(y - my, 3)] for x, y in ring]


def test_coarse_outline_contains_original_and_keeps_straight_edges():
    part = Part(id="w", outer=[tuple(p) for p in wavy_part()])
    prep = prepare_part(part, 8.0)
    exact = max(inflate([list(part.outer)], 8.0), key=lambda r: abs(signed_area(r)))
    assert len(prep.comp_outer) <= 130 < len(exact)
    assert all(point_in_ring(p, prep.comp_outer) for p in exact[::3])          # 원래 외곽을 감싼다
    ys = [p[1] for p in prep.comp_outer]
    assert max(ys) - min(ys) == max(p[1] for p in exact) - min(p[1] for p in exact)   # 위아래 곧은 변 정확
    t = time.perf_counter()
    nfp(prep.comp_outer, [(-x, -y) for x, y in prep.comp_outer])
    assert time.perf_counter() - t < 3.0                                         # 단순화 전 10초 이상


def test_wavy_parts_fill_columns_bottom_up_and_leave_right_remnant():
    data = {"parts": [{"id": "본체", "outer": wavy_part(), "quantity": 20, "rotations": [0, 180]}],
            "sheets": [{"id": "원판", "width": 1220, "height": 2440, "count": 0, "margin": 0}],
            "config": {"tool_diameter": 6, "extra_gap": 10, "time_limit_s": 8, "seed": 1}}
    r = nest(data)
    assert check_result(data, r) == [] and not r["unplaced"]
    first = [p for p in r["placements"] if p["sheet_index"] == 0]
    second = [p for p in r["placements"] if p["sheet_index"] == 1]
    assert len(first) == 16 and len(second) == 4                     # 한 열에 4개씩 4열
    assert max(p["x"] for p in second) < 30                          # 둘째 원판은 왼쪽 한 열만 → 오른쪽 잔재
    assert min(p["y"] for p in second) < 30                          # 좌하단에서 시작

"""테스트 페이지 프리셋 — nest() 입력 스키마 그대로."""

from __future__ import annotations

import math

from bench.partsets import make_set


def _rect(w: float, h: float) -> list[list[float]]:
    return [[0, 0], [w, 0], [w, h], [0, h]]


def _disc(r: float, n: int = 24) -> list[list[float]]:
    return [
        [r + r * math.cos(2 * math.pi * k / n), r + r * math.sin(2 * math.pi * k / n)]
        for k in range(n)
    ]


def _bench(n: int, time_limit: int) -> dict:
    data = make_set(n, seed=1)
    data["config"]["time_limit_s"] = time_limit
    return data


def _rects() -> dict:
    return {
        "parts": [
            {"id": "판넬A", "outer": _rect(200, 100), "quantity": 4, "rotations": [0, 90]},
            {"id": "판넬B", "outer": _rect(100, 100), "quantity": 4, "rotations": [0, 90]},
            {"id": "띠", "outer": _rect(300, 40), "quantity": 3, "rotations": [0, 90]},
        ],
        "sheets": [{"id": "합판", "width": 610, "height": 410, "count": 2, "margin": 5}],
        "config": {"tool_diameter": 6.0, "extra_gap": 0.0, "time_limit_s": 15, "seed": 1},
    }


def _holes() -> dict:
    frame_hole = [[40, 40], [40, 160], [160, 160], [160, 40]]
    ring_hole = [[30 + 30 * math.cos(2 * math.pi * k / 24), 30 + 30 * math.sin(2 * math.pi * k / 24)]
                 for k in range(24)]
    ring_hole = [[x + 20, y + 20] for x, y in ring_hole]
    return {
        "parts": [
            {"id": "액자틀", "outer": _rect(200, 200), "holes": [frame_hole],
             "quantity": 2, "rotations": [0, 90]},
            {"id": "링", "outer": _disc(50), "holes": [ring_hole],
             "quantity": 2, "rotations": [0]},
            {"id": "작은사각", "outer": _rect(45, 30), "quantity": 8, "rotations": [0, 90]},
            {"id": "작은원", "outer": _disc(12), "quantity": 6, "rotations": [0]},
        ],
        "sheets": [{"id": "아크릴", "width": 600, "height": 300, "count": 2, "margin": 5}],
        "config": {"tool_diameter": 4.0, "extra_gap": 0.0, "time_limit_s": 20, "seed": 1},
    }


def _interlock(shape: list[list[float]], n: int) -> dict:
    return {
        "parts": [{"id": "파트", "outer": shape, "quantity": n, "rotations": [0, 90, 180, 270]}],
        "sheets": [{"id": "원판", "width": 1000, "height": 300, "count": 1, "margin": 5}],
        "config": {"tool_diameter": 6.0, "extra_gap": 0.0, "time_limit_s": 15, "seed": 1},
    }


L_SHAPE = [[0, 0], [60, 0], [60, 12], [12, 12], [12, 80], [0, 80]]
C_SHAPE = [[0, 0], [60, 0], [60, 15], [15, 15], [15, 75], [60, 75], [60, 90], [0, 90]]

PRESETS: dict[str, dict] = {
    "ㄴ자 맞물림 (16개)": _interlock(L_SHAPE, 16),
    "ㄷ자 맞물림 (8개)": _interlock(C_SHAPE, 8),
    "직사각형 연속 배치": _rects(),
    "구멍 안 배치": _holes(),
    "벤치마크 10개": _bench(10, 20),
    "벤치마크 30개": _bench(30, 40),
    "벤치마크 50개": _bench(50, 60),
}

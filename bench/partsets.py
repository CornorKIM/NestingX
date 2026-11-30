"""벤치마크용 대표 파트셋 생성 — nest() 입력 스키마 그대로 반환.

구성 비율(인스턴스 기준 근사): 사각형 40%, L자형 20%, 16각형 원판 20%,
구멍 있는 사각형 20%. 시트 2종, 공구 지름 6mm.
"""

from __future__ import annotations

import math
import random


def _rect(w: float, h: float) -> list[list[float]]:
    return [[0, 0], [w, 0], [w, h], [0, h]]


def _l_shape(w: float, h: float, t: float) -> list[list[float]]:
    return [[0, 0], [w, 0], [w, t], [t, t], [t, h], [0, h]]


def _disc16(r: float) -> list[list[float]]:
    return [
        [r + r * math.cos(2 * math.pi * k / 16), r + r * math.sin(2 * math.pi * k / 16)]
        for k in range(16)
    ]


def _holed_square(s: float) -> tuple[list[list[float]], list[list[list[float]]]]:
    q = s / 4
    hole = [[q, q], [q, 3 * q], [3 * q, 3 * q], [3 * q, q]]  # CW(내부) 방향은 파서가 정규화
    return _rect(s, s), [hole]


def make_set(n_instances: int, seed: int = 0) -> dict:
    rng = random.Random(seed)
    parts: list[dict] = []
    total = 0
    i = 0
    kinds = ["rect", "rect", "l", "disc", "holed"]  # 40/20/20/20
    while total < n_instances:
        kind = kinds[i % len(kinds)]
        qty = min(rng.randint(1, 3), n_instances - total)
        if kind == "rect":
            w, h = rng.uniform(30, 120), rng.uniform(30, 90)
            outer, holes = _rect(w, h), []
        elif kind == "l":
            w, h = rng.uniform(50, 120), rng.uniform(50, 120)
            outer, holes = _l_shape(w, h, rng.uniform(15, min(w, h) / 2)), []
        elif kind == "disc":
            outer, holes = _disc16(rng.uniform(15, 45)), []
        else:
            outer, holes = _holed_square(rng.uniform(60, 110))
        parts.append(
            {
                "id": f"{kind}{i}",
                "outer": outer,
                "holes": holes,
                "quantity": qty,
                "rotations": [0, 90, 180, 270],
            }
        )
        total += qty
        i += 1

    return {
        "parts": parts,
        "sheets": [
            {"id": "small", "width": 600, "height": 400, "count": 2, "margin": 5},
            {"id": "big", "width": 1200, "height": 600, "count": 3, "margin": 5},
        ],
        "config": {
            "tool_diameter": 6.0,
            "extra_gap": 0.0,
            "time_limit_s": 60,
            "seed": seed,
        },
    }

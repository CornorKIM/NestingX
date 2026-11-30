"""NestKit 툴바 아이콘 (16·32·64 px PNG) — 외부 라이브러리 없이 그린다.

원판(연한 사각형) 위에 맞물린 파트 세 개(파랑·하늘·주황)와 잔재 절단선(빨간 점선).
실행: .venv\\Scripts\\python tools\\make_icons.py  → fusion_addin/resources/NestKit/
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "fusion_addin" / "resources" / "NestKit"

SHEET = (233, 238, 244, 255)
EDGE = (90, 102, 116, 255)
BLUE = (10, 111, 194, 255)
SKY = (110, 170, 230, 255)
ORANGE = (234, 140, 40, 255)
RED = (210, 60, 40, 255)


def _png(w: int, h: int, px) -> bytes:
    raw = b"".join(b"\x00" + bytes(c for x in range(w) for c in px(x, y)) for y in range(h))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def _inside(poly, x, y) -> bool:
    c = False
    for i in range(len(poly)):
        (x0, y0), (x1, y1) = poly[i], poly[i - 1]
        if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / (y1 - y0) + x0:
            c = not c
    return c


def draw(n: int) -> bytes:
    s = n / 32.0
    sheet = (2 * s, 3 * s, 30 * s, 29 * s)
    # 0~32 좌표의 파트 (y 아래로)
    parts = [
        ([(4, 5), (12, 5), (16, 27), (4, 27)], BLUE),        # 왼쪽 사다리꼴
        ([(13, 5), (21, 5), (21, 27), (17, 27)], SKY),       # 180° 맞물림
        ([(23, 14), (28, 14), (28, 27), (23, 27)], ORANGE),  # 작은 파트
    ]
    cut_x = 22.0 * s

    def px(x, y):
        cx, cy = x + 0.5, y + 0.5
        u, v = cx / s, cy / s
        for poly, col in parts:
            if _inside(poly, u, v):
                return col
        x0, y0, x1, y1 = sheet
        on_edge = (abs(cx - x0) < 0.75 * max(1, s) or abs(cx - x1) < 0.75 * max(1, s)) and y0 <= cy <= y1 \
            or (abs(cy - y0) < 0.75 * max(1, s) or abs(cy - y1) < 0.75 * max(1, s)) and x0 <= cx <= x1
        if on_edge:
            return EDGE
        if x0 < cx < x1 and y0 < cy < y1:
            if abs(cx - cut_x) < 0.6 * max(1, s) and int(cy / (3 * s)) % 2 == 0 and v < 13.5:
                return RED
            return SHEET
        return (0, 0, 0, 0)

    return _png(n, n, px)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for n, name in ((16, "16x16.png"), (32, "32x32.png"), (32, "16x16@2x.png"), (64, "32x32@2x.png")):
        (OUT / name).write_bytes(draw(n))
    print("아이콘:", OUT)


if __name__ == "__main__":
    main()

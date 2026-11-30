"""SVG → 폴리라인 (svgelements). 변환(transform)을 적용하고 y축을 뒤집어 CAD 좌표로."""

from __future__ import annotations

import io
import math

from .model import UNIT_FACTORS, NestImportError, Polyline

PX_TO_MM = 25.4 / 96.0  # svgelements는 단위를 96dpi 픽셀로 환산한다


def _layer_of(el) -> str | None:
    """SVG에는 레이어가 없어 id(예: pocket_5) → 선 색(예: #ff0000) 순으로 구분 이름을 쓴다."""
    eid = getattr(el, "id", None)
    if eid:
        from .contours import classify_layer

        if classify_layer(eid):
            return str(eid)
    stroke = getattr(el, "stroke", None)
    try:
        if stroke is not None and stroke.value is not None:
            return f"색 {stroke.hex}"
    except Exception:  # noqa: BLE001
        pass
    return None


def read_svg(data: bytes, unit: str, tolerance: float) -> tuple[list[Polyline], list[str]]:
    from svgelements import SVG, Close, Line, Move, Path, Shape

    try:
        svg = SVG.parse(io.BytesIO(data), reify=True, ppi=96.0)
    except Exception as e:  # noqa: BLE001 — 파서 내부 예외 종류가 다양함
        raise NestImportError(f"SVG를 읽을 수 없습니다: {e}") from e

    factor = PX_TO_MM if unit == "auto" else UNIT_FACTORS[unit]
    step = max(0.2, math.sqrt(8 * 5.0 * tolerance))  # 반경 5mm에서 처짐 ≈ tolerance

    polylines: list[Polyline] = []
    for el in svg.elements():
        if not isinstance(el, Shape):
            continue
        path = abs(Path(el))  # transform 적용된 사본
        layer = _layer_of(el)
        for sub in path.as_subpaths():
            pts: list[tuple[float, float]] = []
            closed = False
            for seg in sub:
                if isinstance(seg, Move):
                    if seg.end is not None:
                        pts = [(seg.end.x, seg.end.y)]
                elif isinstance(seg, Close):
                    closed = True
                elif isinstance(seg, Line):
                    pts.append((seg.end.x, seg.end.y))
                else:  # 곡선: 길이에 비례해 샘플링
                    try:
                        length_mm = seg.length(error=1e-3) * factor
                    except Exception:  # noqa: BLE001
                        length_mm = 50.0
                    n = min(400, max(8, math.ceil(length_mm / step)))
                    for k in range(1, n + 1):
                        q = seg.point(k / n)
                        pts.append((q.x, q.y))
            if len(pts) >= 2:
                polylines.append(([(x * factor, -y * factor) for x, y in pts], closed, layer))
    return polylines, []

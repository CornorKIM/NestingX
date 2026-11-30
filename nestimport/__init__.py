"""nestimport — DXF/SVG 도면을 네스팅 파트(외곽+구멍)로 변환. Fusion 무의존."""

from __future__ import annotations

from pathlib import PurePath

from .contours import build_parts, chain_with_layers
from .model import UNITS, ImportResult, NestImportError

__all__ = ["UNITS", "ImportResult", "NestImportError", "import_file"]


def import_file(filename: str, data: bytes, unit: str = "auto", tolerance: float = 0.1) -> ImportResult:
    """파일 내용을 파트 목록으로 변환한다.

    unit: "auto"(DXF는 $INSUNITS, SVG는 96dpi 환산) | "mm" | "cm" | "inch"
    tolerance: 곡선 근사 허용오차 (mm)
    """
    if unit not in UNITS:
        raise NestImportError(f"알 수 없는 단위: {unit}")
    path = PurePath(filename)
    ext = path.suffix.lower()
    if ext == ".dxf":
        from .dxf import read_dxf

        polylines, warnings = read_dxf(data, unit, tolerance)
    elif ext == ".svg":
        from .svg import read_svg

        polylines, warnings = read_svg(data, unit, tolerance)
    else:
        raise NestImportError(f"지원하지 않는 형식입니다: {ext or '(확장자 없음)'} — DXF 또는 SVG만 가능")

    loops, layers, open_count = chain_with_layers(polylines)
    if open_count:
        warnings.append(f"닫히지 않은(열린) 윤곽 {open_count}개를 제외했습니다")
    parts = build_parts(loops, path.stem or "part", warnings, layers)
    if not parts and not warnings:
        warnings.append("닫힌 윤곽을 찾지 못했습니다")
    return ImportResult(parts, warnings)

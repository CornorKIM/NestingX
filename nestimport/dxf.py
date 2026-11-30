"""DXF → 폴리라인 (ezdxf). 블록 참조(INSERT)는 변환을 적용해 펼친다."""

from __future__ import annotations

import io
from collections import Counter

from .model import UNIT_FACTORS, NestImportError, Polyline

# $INSUNITS 코드 → mm 배율 (0 = 단위 없음)
_INSUNITS = {1: 25.4, 2: 304.8, 4: 1.0, 5: 10.0, 6: 1000.0}
# NestKit DXF 내보내기의 보조 레이어 — 다시 가져올 때 파트 윤곽이 아니다
_AUX_LAYERS = {"SHEET", "REMNANT", "COMMON_CUT", "LABEL"}
_SUPPORTED = {"LINE", "ARC", "CIRCLE", "ELLIPSE", "SPLINE", "LWPOLYLINE", "POLYLINE"}


def read_dxf(data: bytes, unit: str, tolerance: float) -> tuple[list[Polyline], list[str]]:
    from ezdxf import disassemble, recover
    from ezdxf import path as ezpath
    from ezdxf.lldxf.const import DXFError

    warnings: list[str] = []
    if b"SECTION" not in data[:4096] and b"AutoCAD Binary DXF" not in data[:32]:
        raise NestImportError("DXF 파일이 아닙니다 (SECTION 헤더 없음)")
    try:
        doc, _auditor = recover.read(io.BytesIO(data))
    except (OSError, DXFError, UnicodeDecodeError) as e:
        raise NestImportError(f"DXF를 읽을 수 없습니다: {e}") from e

    if unit == "auto":
        code = doc.header.get("$INSUNITS", 0)
        scale = _INSUNITS.get(code)
        if scale is None:
            scale = 1.0
            warnings.append("도면에 단위 정보가 없어 mm로 가정했습니다")
    else:
        scale = UNIT_FACTORS[unit]

    ignored: Counter[str] = Counter()
    polylines: list[Polyline] = []
    aux = 0
    for e in disassemble.recursive_decompose(doc.modelspace()):
        kind = e.dxftype()
        if str(e.dxf.get("layer", "")).upper() in _AUX_LAYERS:
            aux += 1
            continue
        if kind not in _SUPPORTED:
            ignored[kind] += 1
            continue
        try:
            p = ezpath.make_path(e)
            pts = [(v.x * scale, v.y * scale) for v in p.flattening(distance=tolerance / scale)]
        except Exception:  # noqa: BLE001 — 3D 메시 POLYLINE 등 평면화 불가 엔티티
            ignored[kind] += 1
            continue
        if len(pts) >= 2:
            polylines.append((pts, bool(p.is_closed), str(e.dxf.get("layer", "") or "") or None))

    if aux:
        warnings.append("NestKit 내보내기의 원판 테두리·보조선(SHEET·REMNANT·COMMON_CUT·LABEL 레이어)은 건너뛰었습니다")
    if ignored:
        detail = ", ".join(f"{k} {v}" for k, v in sorted(ignored.items()))
        warnings.append(f"윤곽이 아닌 요소는 무시했습니다: {detail}")
    return polylines, warnings

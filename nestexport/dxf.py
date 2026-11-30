"""원판별 DXF 내보내기 (ezdxf, mm).

레이어
- SHEET: 원판 외곽 (참고용)
- CUT:   파트 외곽과 구멍 — 닫힌 폴리라인. 곡선은 가져올 때의 허용오차(기본 0.1mm)로 근사된 상태다.
- LABEL: 파트 이름#번호 텍스트 — 레이저·CAM에서 끄고 쓰면 된다.
- REMNANT: 남는 영역 절단선과 잔재 크기 (화면에서 절단을 정한 원판만)
"""

from __future__ import annotations

import math
import re
from pathlib import Path

from nestengine.labels import place_label

_UNSAFE = re.compile(r'[\\/:*?"<>|\s]+')


def _place(ring, rotation: float, x: float, y: float) -> list[tuple[float, float]]:
    r = math.radians(rotation)
    c, s = math.cos(r), math.sin(r)
    return [(px * c - py * s + x, px * s + py * c + y) for px, py in ring]


def pocket_layer(depth: float) -> str:
    """포켓 레이어 이름 — 다시 가져올 때 같은 깊이로 인식된다 (예: POCKET_5MM, POCKET_2.5MM)."""
    return f"POCKET_{float(depth):g}MM"


def inner_rings(part: dict) -> list:
    """글자를 피해야 하는 속 형상: 관통 구멍 + 포켓."""
    return list(part.get("holes") or []) + [pk["ring"] for pk in part.get("pockets") or []]


def _safe(name: str) -> str:
    return _UNSAFE.sub("_", name).strip("_") or "sheet"


def export_sheets(data: dict, result: dict, out_dir: Path, cuts: list[dict] | None = None) -> list[Path]:
    """원판(종류·번호)마다 DXF 1개. 반환: 만든 파일 경로 목록(원판 사용 순서).

    cuts: [{sheet_id, sheet_index, side: right|top, cut_at, width, height}] — 잔재 절단선
    """
    import ezdxf
    from ezdxf.enums import TextEntityAlignment

    placements = result.get("placements") or []
    if not placements:
        raise ValueError("내보낼 배치 결과가 없습니다")
    parts = {p["id"]: p for p in data["parts"]}
    sheets = {s["id"]: s for s in data["sheets"]}

    keys: list[tuple[str, int]] = []
    for pl in placements:
        k = (pl["sheet_id"], pl["sheet_index"])
        if k not in keys:
            keys.append(k)

    cut_of = {(c["sheet_id"], c["sheet_index"]): c for c in (cuts or [])}
    common_of = {}
    if (data.get("config") or {}).get("common_line"):  # 공통선 절단 경로 (공구 중심, 겹친 선은 한 번)
        from nestengine.cutpath import common_line_paths

        common_of = {(p["sheet_id"], p["sheet_index"]): p for p in common_line_paths(data, result)}
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    files: list[Path] = []
    for n, (sid, sidx) in enumerate(keys, start=1):
        sheet = sheets[sid]
        doc = ezdxf.new("R2010")
        doc.header["$INSUNITS"] = 4  # mm
        doc.layers.add("SHEET", color=8)
        doc.layers.add("CUT", color=1)
        doc.layers.add("LABEL", color=3)
        msp = doc.modelspace()
        w, h = float(sheet["width"]), float(sheet["height"])
        msp.add_lwpolyline([(0, 0), (w, 0), (w, h), (0, h)], close=True, dxfattribs={"layer": "SHEET"})

        for pl in placements:
            if (pl["sheet_id"], pl["sheet_index"]) != (sid, sidx):
                continue
            part = parts[pl["part_id"]]
            outer = _place(part["outer"], pl["rotation"], pl["x"], pl["y"])
            msp.add_lwpolyline(outer, close=True, dxfattribs={"layer": "CUT"})
            for hole in part.get("holes") or []:
                msp.add_lwpolyline(_place(hole, pl["rotation"], pl["x"], pl["y"]), close=True,
                                   dxfattribs={"layer": "CUT"})
            for pk in part.get("pockets") or []:  # 포켓: 깊이별 레이어 (관통하지 않음)
                layer = pocket_layer(pk["depth"])
                if layer not in doc.layers:
                    doc.layers.add(layer, color=4)
                msp.add_lwpolyline(_place(pk["ring"], pl["rotation"], pl["x"], pl["y"]), close=True,
                                   dxfattribs={"layer": layer})
            name = f"{pl['part_id']}#{pl['instance']}"
            lab = place_label(part["outer"], inner_rings(part), pl["rotation"], pl["x"], pl["y"], name,
                              max_height=6.0, min_height=1.0)
            if lab is not None:  # 재료 안쪽(구멍 밖)에 들어가는 크기로
                pos, size = (lab["cx"], lab["cy"]), lab["height"]
            else:
                xs, ys = [p[0] for p in outer], [p[1] for p in outer]
                pos = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
                size = max(1.0, min(6.0, (max(ys) - min(ys)) * 0.15, (max(xs) - min(xs)) * 0.15))
            text = msp.add_text(name, height=size, dxfattribs={"layer": "LABEL"})
            text.set_placement(pos, align=TextEntityAlignment.MIDDLE_CENTER)

        common = common_of.get((sid, sidx))
        if common:
            doc.layers.add("COMMON_CUT", color=6)
            for x0, y0, x1, y1 in common["lines"]:
                msp.add_line((x0, y0), (x1, y1), dxfattribs={"layer": "COMMON_CUT"})
            for ring in common["holes"]:
                msp.add_lwpolyline([tuple(p) for p in ring], close=True, dxfattribs={"layer": "COMMON_CUT"})

        cut = cut_of.get((sid, sidx))
        if cut:
            doc.layers.add("REMNANT", color=5)
            c = float(cut["cut_at"])
            line = [(c, 0), (c, h)] if cut["side"] == "right" else [(0, c), (w, c)]
            msp.add_line(*line, dxfattribs={"layer": "REMNANT"})
            cx, cy = ((c + w) / 2, h / 2) if cut["side"] == "right" else (w / 2, (c + h) / 2)
            label = msp.add_text(f"잔재 {cut['width']} x {cut['height']}", height=max(5.0, min(w, h) * 0.02),
                                 dxfattribs={"layer": "REMNANT"})
            label.set_placement((cx, cy), align=TextEntityAlignment.MIDDLE_CENTER)

        path = out_dir / f"{n:02d}_{_safe(sid)}_{sidx + 1}.dxf"
        doc.saveas(path)
        files.append(path)
    return files

"""맞물림(interlocking) 완료 기준 — docs/HANDOFF.md §7.1.

발주자 원칙: 겹치지 않으면서(체커 통과) 낭비를 최소화한다.
v0.1.17부터 목표는 좌하단→좌상단 열 채움으로 오른쪽 잔재를 가장 넓게 남기는 것.
"""

from nestengine.checker import check_result
from nestengine.engine import nest
from nestengine.geometry import bbox, rotate_deg, translate
from nestengine.model import Config, Part, Sheet
from nestengine.nfp import NfpCache
from nestengine.offset import prepare_part
from nestengine.placement import place_all

C_SHAPE = [(0, 0), (60, 0), (60, 15), (15, 15), (15, 75), (60, 75), (60, 90), (0, 90)]
L_SHAPE = [(0, 0), (60, 0), (60, 12), (12, 12), (12, 80), (0, 80)]
CFG = Config(tool_diameter=6.0)
HALF = CFG.effective_gap / 2


def _data(shape, n, rotations, sheet_w, sheet_h, time_limit=10):
    return {
        "parts": [{"id": "p", "outer": [list(q) for q in shape], "quantity": n, "rotations": rotations}],
        "sheets": [{"id": "s", "width": sheet_w, "height": sheet_h, "count": 1, "margin": 5}],
        "config": {"tool_diameter": 6.0, "time_limit_s": time_limit, "seed": 1},
    }


def test_rotation_gene_is_respected():
    """유전자가 정한 회전으로 들어갈 수 있으면 그 회전을 쓴다 (배치가 덮어쓰지 않는다)."""
    part = Part(id="c", outer=C_SHAPE, rotations=(0.0, 90.0, 180.0, 270.0))
    prep = prepare_part(part, HALF)
    out = place_all([prep], [0], [180.0], [Sheet(id="s", width=600, height=300, margin=5)], CFG, NfpCache())
    assert out.placements[0].rotation == 180.0


def test_c_shapes_fill_left_column_with_auto_rotation():
    """ㄷ자 4개, 회전 '자동' → 왼쪽 열을 아래에서 위로 채우고 맞물려, 사용 폭(오른쪽 끝)이
    예전 0°/180° 짝 맞물림 배치와 같은 92mm 이하 — 오른쪽 잔재가 가장 넓다."""
    parts = [Part(id=f"c{i}", outer=C_SHAPE, rotations=(0.0, 90.0, 180.0, 270.0)) for i in range(4)]
    preps = [prepare_part(p, HALF) for p in parts]
    sheet = Sheet(id="s", width=600, height=300, margin=5)
    out = place_all(preps, [0, 1, 2, 3], [None] * 4, [sheet], CFG, NfpCache())
    assert out.unplaced == []
    boxes = [bbox(translate(rotate_deg(p.comp_outer, pl.rotation), pl.x, pl.y)) for p, pl in zip(preps, out.placements)]
    assert max(b[2] for b in boxes) <= 92 + 1
    first_col = sorted((round(pl.y), round(pl.x)) for pl in out.placements if round(pl.x) == 8)
    assert len(first_col) >= 3 and first_col[0] == (8, 8)       # 좌하단에서 시작해 위로


def test_l_shapes_leave_widest_right_remnant_with_ga():
    """ㄴ자 8개를 엔진(GA)으로 → 왼쪽 열부터 채워 사용 폭 ≤ 100mm, 실사용 수율 ≥ 32%
    (예전 묶음 최소 배치: 폭 109mm · 실사용 28.2%)."""
    data = _data(L_SHAPE, 8, [0, 90, 180, 270], 600, 400, time_limit=10)
    result = nest(data)
    assert check_result(data, result) == []
    assert result["unplaced"] == []
    comp = prepare_part(Part(id="p", outer=L_SHAPE), HALF).comp_outer
    x1 = max(bbox(translate(rotate_deg(comp, p["rotation"]), p["x"], p["y"]))[2] for p in result["placements"])
    assert x1 <= 100, f"사용 폭 {x1:.1f}"
    assert result["used_utilization"] >= 0.32

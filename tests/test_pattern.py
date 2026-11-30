"""열 무늬 배치 — 같은 파트를 한 열로 쌓고 그 열을 반복 (v0.1.18)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from nestengine.checker import check_result  # noqa: E402
from nestengine.engine import _prefer_pattern, nest  # noqa: E402
from nestengine.io_json import parse_input, result_to_dict  # noqa: E402
from nestengine.model import NestResult as _NR  # noqa: E402
from nestengine.nfp import NfpCache  # noqa: E402
from nestengine.offset import prepare_part  # noqa: E402
from nestengine.pattern import _inside_intervals, pattern_layout  # noqa: E402
from nestengine.placement import PlacementOutcome  # noqa: E402

# 한쪽으로 기운 육각형 250 x 593 — 같은 방향으로 위로 쌓으면 맞물린다
SKEW = [[0, 0], [170, 0], [250, 120], [250, 593], [80, 593], [0, 473]]
# 직각 사다리꼴 — 180° 돌려 위에 얹으면 맞물린다 (ㄱ·ㄴ)
WEDGE = [[0, 0], [200, 0], [200, 300], [0, 200]]


def _data(outer, qty, w=1220, h=2440):
    return {"parts": [{"id": "P", "outer": outer, "quantity": qty, "rotations": [0, 180]}],
            "sheets": [{"id": "S", "width": w, "height": h, "count": 0, "margin": 0}],
            "config": {"tool_diameter": 6, "extra_gap": 10, "time_limit_s": 4, "seed": 1}}


def _layout(data):
    parts, sheets, config = parse_input(data)
    preps = [prepare_part(parts[0], config.effective_gap / 2)] * parts[0].quantity
    out = pattern_layout(preps, sheets, config, NfpCache())
    return result_to_dict(_NR(0, out.utilization, out.placements, out.unplaced, out.used_utilization))


def test_inside_intervals():
    sq = [(0, 0), (10, 0), (10, 10), (0, 10)]
    assert _inside_intervals(sq, 5) == [(0, 10)]
    assert _inside_intervals(sq, 20) == []


def test_columns_repeat_and_last_column_fills_from_bottom():
    data = _data(SKEW, 15)
    r = _layout(data)
    assert check_result(data, r) == [] and not r["unplaced"]
    xs = sorted({round(p["x"]) for p in r["placements"]})
    assert len(xs) == 4                                               # 4열
    cols = [[p for p in r["placements"] if round(p["x"]) == x] for x in xs]
    assert [len(c) for c in cols] == [4, 4, 4, 3]                      # 마지막 열은 3개 → 위쪽 잔재
    pitch = {round(xs[i + 1] - xs[i], 2) for i in range(3)}
    assert len(pitch) == 1                                            # 같은 간격으로 반복
    assert min(p["y"] for p in cols[3]) == min(p["y"] for p in cols[0])   # 마지막 열도 바닥부터


def test_alternating_rotation_inside_column():
    """직각 사다리꼴: 열 안에서 0°·180°를 섞어 맞물리고, 그 무늬가 같은 간격으로 반복된다."""
    data = _data(WEDGE, 6, w=1000, h=1000)
    r = _layout(data)
    assert check_result(data, r) == []
    assert {p["rotation"] for p in r["placements"]} == {0.0, 180.0}
    unit = sorted((round(p["y"], 1), p["rotation"]) for p in r["placements"] if p["x"] < 220)
    nxt = sorted((round(p["y"], 1), p["rotation"]) for p in r["placements"] if p["x"] >= 220)
    assert unit == nxt                                                 # 같은 무늬 반복


def test_mixed_parts_are_not_patterned():
    data = _data(SKEW, 3)
    data["parts"].append({"id": "Q", "outer": WEDGE, "quantity": 2, "rotations": [0]})
    parts, sheets, config = parse_input(data)
    preps = [prepare_part(p, config.effective_gap / 2) for p in parts for _ in range(p.quantity)]
    assert pattern_layout(preps, sheets, config, NfpCache()) is None


def test_prefer_pattern_rule():
    """우선순위 ① 원판 한 장에 최대한 많이 → ② 규칙적 배열 → ③ 잔재."""
    def o(sheets_area, last_load, x1):
        return PlacementOutcome([], [], 0.5, (0, 0.0, sheets_area, last_load, (x1, 2000.0)), 0.5)
    assert _prefer_pattern(o(100, 50, 1100), o(100, 50, 990))          # ①이 같으면 잔재가 덜 남아도 무늬
    assert _prefer_pattern(o(100, 40, 1100), o(100, 50, 990))          # 마지막 원판에 덜 남음(앞 원판이 더 참)
    assert not _prefer_pattern(o(100, 60, 500), o(100, 50, 990))       # 앞 원판을 덜 채우면 아님
    assert not _prefer_pattern(o(200, 10, 500), o(100, 50, 990))       # 원판이 더 많으면 아님
    assert not _prefer_pattern(None, o(100, 50, 990))


def test_engine_uses_pattern_for_identical_parts():
    data = _data(SKEW, 15)
    r = nest(data)
    assert check_result(data, r) == [] and not r["unplaced"]
    assert len({p["sheet_index"] for p in r["placements"]}) == 1


# 실제 파트(본체6)와 같은 모양: 왼쪽 짧은 직선 변 310, 오른쪽 긴 변 593, 위아래 비스듬 — 250 x 593
SIDE_TRAP = [[0, 141.5], [250, 0], [250, 593], [0, 451.5]]


def test_slanted_edges_interlock_tightly_in_one_column():
    """비스듬한 변끼리 바짝 붙는 자리(경계 교점)를 반올림 때문에 버리지 않는다 → ㄱ·ㄴ 번갈아 한 열."""
    data = _data(SIDE_TRAP, 22)
    data["sheets"][0]["margin"] = 10
    parts, sheets, config = parse_input(data)
    prep = prepare_part(parts[0], config.effective_gap / 2)
    from nestengine.pattern import build_column
    col = build_column(prep, sheets[0], 273.1, NfpCache())
    assert [p.rotation for p in col] == [0.0, 180.0, 0.0, 180.0]
    ys = sorted(p.y for p in col if p.rotation == 0.0)
    assert ys[1] - ys[0] < 960                                       # 같은 방향끼리 쌓으면 614 간격 → 맞물려 948

    r = nest(data)
    assert check_result(data, r) == [] and not r["unplaced"]
    per = [sum(1 for p in r["placements"] if p["sheet_index"] == i) for i in (0, 1)]
    assert per[0] >= 18 and sum(per) == 22                          # 지그재그 열(5개)을 섞어 한 장에 18개 이상 (예전 16)


def test_one_sheet_job_stays_regular_and_leaves_top_remnant():
    """한 장에 다 들어가면 ② 규칙적 배열 ③ 잔재: 4개씩 4열, 위쪽 잔재."""
    data = _data(SIDE_TRAP, 16)
    data["sheets"][0]["margin"] = 10
    r = nest(data)
    assert check_result(data, r) == [] and len({p["sheet_index"] for p in r["placements"]}) == 1
    xs = sorted({round(p["x"]) for p in r["placements"]})
    cols = [sum(1 for p in r["placements"] if round(p["x"]) == x) for x in xs]
    assert sorted(cols) == [2] * 8 or sorted(cols) == [4] * 4         # 열마다 0°·180° 두 줄씩 x가 다름
    assert max(p["y"] for p in r["placements"]) < 2100                # 위쪽에 잔재

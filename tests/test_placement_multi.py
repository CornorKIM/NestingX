from nestengine.checker import check_result
from nestengine.model import Config, Part, Sheet
from nestengine.nfp import NfpCache
from nestengine.offset import prepare_part
from nestengine.placement import place_all


def _square(size):
    return [(0.0, 0.0), (size, 0.0), (size, size), (0.0, size)]


def _data(parts, sheets, config):
    return {
        "parts": [
            {
                "id": p.id,
                "outer": [list(pt) for pt in p.outer],
                "holes": [[list(pt) for pt in h] for h in p.holes],
                "quantity": p.quantity,
                "rotations": list(p.rotations),
            }
            for p in parts
        ],
        "sheets": [
            {"id": s.id, "width": s.width, "height": s.height, "count": s.count, "margin": s.margin}
            for s in sheets
        ],
        "config": {"tool_diameter": config.tool_diameter, "extra_gap": config.extra_gap},
    }


def _run(part_defs, sheets, config):
    preps = []
    parts = []
    for part, n in part_defs:
        parts.append(part)
        prep = prepare_part(part, config.effective_gap / 2.0)
        preps.extend([prep] * n)
    outcome = place_all(
        preps, list(range(len(preps))), [p.part.rotations[0] for p in preps],
        sheets, config, NfpCache(),
    )
    return outcome, _data(parts, sheets, config)


def _check(outcome, data):
    return check_result(
        data,
        {"generation": 0, "utilization": 0,
         "placements": [vars(p) for p in outcome.placements],
         "unplaced": [vars(u) for u in outcome.unplaced]},
    )


def test_overflow_to_second_sheet():
    part = Part(id="a", outer=_square(60), quantity=3, rotations=(0.0,))
    cfg = Config(tool_diameter=0.0)
    outcome, data = _run([(part, 3)], [Sheet(id="s1", width=100, height=100, count=2)], cfg)
    assert len(outcome.placements) == 2 and len(outcome.unplaced) == 1
    assert sorted(p.sheet_index for p in outcome.placements) == [0, 1]
    assert _check(outcome, data) == []


def test_small_sheet_preferred():
    part = Part(id="a", outer=_square(50), quantity=1, rotations=(0.0,))
    cfg = Config(tool_diameter=0.0)
    sheets = [Sheet(id="big", width=200, height=200), Sheet(id="small", width=60, height=60)]
    outcome, data = _run([(part, 1)], sheets, cfg)
    assert outcome.placements[0].sheet_id == "small"
    assert _check(outcome, data) == []


def test_hole_nesting():
    host = Part(
        id="host",
        outer=_square(100),
        holes=([(25.0, 25.0), (25.0, 75.0), (75.0, 75.0), (75.0, 25.0)],),
        quantity=1,
        rotations=(0.0,),
    )
    small = Part(id="small", outer=_square(20), quantity=1, rotations=(0.0,))
    cfg = Config(tool_diameter=4.0)
    outcome, data = _run([(host, 1), (small, 1)], [Sheet(id="s1", width=120, height=120)], cfg)
    assert len(outcome.placements) == 2 and outcome.unplaced == []
    host_pl = next(p for p in outcome.placements if p.part_id == "host")
    small_pl = next(p for p in outcome.placements if p.part_id == "small")
    # 작은 파트 bbox가 구멍 bbox 내부
    hx0, hy0 = host_pl.x + 25, host_pl.y + 25
    hx1, hy1 = host_pl.x + 75, host_pl.y + 75
    assert hx0 < small_pl.x and small_pl.x + 20 < hx1
    assert hy0 < small_pl.y and small_pl.y + 20 < hy1
    assert _check(outcome, data) == []


def test_hole_too_small_skips_ifp_ring(monkeypatch):
    """구멍보다 bbox가 큰 파트는 구멍 영역 계산(비쌈)을 아예 하지 않는다.
    볼트 구멍이 많은 실제 도면에서 배치 1회가 수십 초 걸리던 원인."""
    import nestengine.placement as placement

    calls = {"n": 0}
    real = placement.ifp_ring

    def counting(*a, **k):
        calls["n"] += 1
        return real(*a, **k)

    monkeypatch.setattr(placement, "ifp_ring", counting)
    host = Part(
        id="host", outer=_square(100),
        holes=([(45.0, 45.0), (45.0, 55.0), (55.0, 55.0), (55.0, 45.0)],),  # 10x10 볼트 구멍
        quantity=1, rotations=(0.0, 90.0),
    )
    big = Part(id="big", outer=_square(40), quantity=3, rotations=(0.0, 90.0))
    cfg = Config(tool_diameter=2.0)
    outcome, data = _run([(host, 1), (big, 3)], [Sheet(id="s1", width=300, height=300)], cfg)
    assert outcome.unplaced == []
    assert calls["n"] == 0
    assert _check(outcome, data) == []


def test_quantity_instances_no_overlap():
    part = Part(id="a", outer=_square(30), quantity=3, rotations=(0.0,))
    cfg = Config(tool_diameter=6.0)
    outcome, data = _run([(part, 3)], [Sheet(id="s1", width=100, height=100)], cfg)
    assert len(outcome.placements) == 3 and outcome.unplaced == []
    assert _check(outcome, data) == []


def test_unplaced_when_stock_exhausted():
    part = Part(id="a", outer=_square(60), quantity=3, rotations=(0.0,))
    cfg = Config(tool_diameter=0.0)
    outcome, _ = _run([(part, 3)], [Sheet(id="s1", width=100, height=100, count=1)], cfg)
    assert len(outcome.placements) == 1
    assert all(u.reason == "no_space" for u in outcome.unplaced) and len(outcome.unplaced) == 2

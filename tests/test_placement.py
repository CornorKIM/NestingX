from pytest import approx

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


def _run(part_defs, sheet, config):
    """part_defs: (Part, 인스턴스 수) 목록 — 전개해 place_all 호출."""
    preps = []
    parts = []
    for part, n in part_defs:
        parts.append(part)
        prep = prepare_part(part, config.effective_gap / 2.0)
        preps.extend([prep] * n)
    cache = NfpCache()
    order = list(range(len(preps)))
    rotations = [p.part.rotations[0] for p in preps]
    outcome = place_all(preps, order, rotations, [sheet], config, cache)
    return outcome, _data(parts, [sheet], config)


def test_four_squares_fill_sheet():
    part = Part(id="a", outer=_square(50), quantity=4, rotations=(0.0,))
    cfg = Config(tool_diameter=0.0)
    outcome, data = _run([(part, 4)], Sheet(id="s1", width=100, height=100), cfg)
    assert len(outcome.placements) == 4 and outcome.unplaced == []
    assert outcome.utilization == approx(1.0, abs=1e-3)
    assert check_result(data, {"generation": 0, "utilization": 0, "placements": [vars(p) for p in outcome.placements], "unplaced": []}) == []


def test_bottom_left_first():
    part = Part(id="a", outer=_square(40), quantity=1, rotations=(0.0,))
    cfg = Config(tool_diameter=0.0)
    outcome, _ = _run([(part, 1)], Sheet(id="s1", width=100, height=100, margin=10), cfg)
    p = outcome.placements[0]
    assert (p.x, p.y) == approx((10.0, 10.0))


def test_no_space_unplaced():
    part = Part(id="a", outer=_square(60), quantity=3, rotations=(0.0,))
    cfg = Config(tool_diameter=0.0)
    outcome, _ = _run([(part, 3)], Sheet(id="s1", width=100, height=100), cfg)
    assert len(outcome.placements) == 1
    assert len(outcome.unplaced) == 2
    assert all(u.reason == "no_space" for u in outcome.unplaced)


def test_rotation_places_tall_part():
    part = Part(id="t", outer=[(0, 0), (20, 0), (20, 80), (0, 80)], quantity=1, rotations=(0.0, 90.0))
    cfg = Config(tool_diameter=0.0)
    outcome, data = _run([(part, 1)], Sheet(id="s1", width=100, height=30), cfg)
    assert len(outcome.placements) == 1
    assert outcome.placements[0].rotation == 90.0
    assert check_result(data, {"generation": 0, "utilization": 0, "placements": [vars(p) for p in outcome.placements], "unplaced": []}) == []


def test_rotation_forbidden_unplaced():
    part = Part(id="t", outer=[(0, 0), (20, 0), (20, 80), (0, 80)], quantity=1, rotations=(0.0,))
    cfg = Config(tool_diameter=0.0)
    outcome, _ = _run([(part, 1)], Sheet(id="s1", width=100, height=30), cfg)
    assert outcome.placements == [] and len(outcome.unplaced) == 1


def test_strip_exact_fit_three_rects():
    """NFP 엣지와 IFP 엣지의 교점 후보 — 직사각형 연속 배치 (리뷰 C1)."""
    part = Part(id="r", outer=[(0, 0), (100, 0), (100, 50), (0, 50)], quantity=3, rotations=(0.0,))
    cfg = Config(tool_diameter=0.0)
    outcome, data = _run([(part, 3)], Sheet(id="s1", width=300, height=50), cfg)
    assert outcome.unplaced == []
    assert len(outcome.placements) == 3
    assert check_result(data, {"generation": 0, "utilization": 0, "placements": [vars(p) for p in outcome.placements], "unplaced": []}) == []


def test_fitness_prefers_placing_larger_part():
    """미배치 '면적'이 2순위 기준 — 큰 파트를 빼는 해가 유리해지면 안 됨 (리뷰 I6)."""
    from nestengine.nfp import NfpCache as _C

    big = Part(id="big", outer=_square(90), quantity=1, rotations=(0.0,))
    small = Part(id="small", outer=_square(20), quantity=1, rotations=(0.0,))
    cfg = Config(tool_diameter=0.0)
    sheet = Sheet(id="s1", width=100, height=100)
    preps = [prepare_part(big, 0.0), prepare_part(small, 0.0)]
    # big 먼저: small 미배치 (면적 400) / small 먼저: big 미배치 (면적 8100)
    o1 = place_all(preps, [0, 1], [0.0, 0.0], [sheet], cfg, _C())
    o2 = place_all(preps, [1, 0], [0.0, 0.0], [sheet], cfg, _C())
    assert len(o1.unplaced) == 1 and len(o2.unplaced) == 1
    assert o1.fitness < o2.fitness


def test_used_utilization_excludes_right_offcut():
    """실사용 수율: 마지막 원판의 오른쪽 남는 부분(재사용 가능한 잔재)은 낭비로 세지 않는다."""
    part = Part(id="a", outer=_square(50), quantity=1, rotations=(0.0,))
    cfg = Config(tool_diameter=0.0)
    outcome, _ = _run([(part, 1)], Sheet(id="s1", width=200, height=100), cfg)
    assert outcome.utilization == approx(2500 / 20000)          # 원판 전체 기준
    assert outcome.used_utilization == approx(2500 / (100 * 50))  # 사용 폭 50mm까지만


def test_gap_respected():
    part = Part(id="a", outer=_square(40), quantity=2, rotations=(0.0,))
    cfg = Config(tool_diameter=6.0)
    outcome, data = _run([(part, 2)], Sheet(id="s1", width=100, height=100), cfg)
    assert len(outcome.placements) == 2
    assert check_result(data, {"generation": 0, "utilization": 0, "placements": [vars(p) for p in outcome.placements], "unplaced": []}) == []


def test_auto_rotation_uses_four_directions_when_many_allowed():
    """회전이 촘촘하면(5° 간격 72가지) '자동'은 0·90·180·270°만 — 첫 배치가 15분 넘게 걸리던 문제."""
    from nestengine.model import Part
    from nestengine.offset import prepare_part
    from nestengine.placement import _rotation_tiers

    many = Part(id="m", outer=[(0, 0), (10, 0), (10, 5), (0, 5)], rotations=[float(a) for a in range(0, 360, 5)])
    prep = prepare_part(many, 1.0)
    assert _rotation_tiers(prep, None) == [[0.0, 90.0, 180.0, 270.0]]
    assert _rotation_tiers(prep, 35.0) == [[35.0], [0.0, 90.0, 180.0, 270.0]]  # GA가 고른 세밀한 각은 그대로
    odd = Part(id="o", outer=many.outer, rotations=[float(a) for a in range(3, 360, 7)])  # 0·90… 이 없음
    assert _rotation_tiers(prepare_part(odd, 1.0), None) == [[3.0, 87.0, 178.0, 269.0]]  # 가장 가까운 각
    few = Part(id="f", outer=many.outer, rotations=[0.0, 45.0, 90.0, 135.0, 180.0])
    assert _rotation_tiers(prepare_part(few, 1.0), None) == [[0.0, 45.0, 90.0, 135.0, 180.0]]  # 8개 이하는 그대로

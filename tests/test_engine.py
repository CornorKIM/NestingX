import threading
import time

import pytest

from nestengine.checker import check_result
from nestengine.engine import EngineProcess, nest
from nestengine.io_json import NestInputError

DATA = {
    "parts": [
        {"id": f"p{i}", "outer": [[0, 0], [s, 0], [s, s], [0, s]], "quantity": q, "rotations": [0, 90]}
        for i, (s, q) in enumerate([(45, 2), (40, 2), (35, 2), (30, 1), (25, 2), (20, 1)])
    ],
    "sheets": [{"id": "s1", "width": 200, "height": 200, "count": 2, "margin": 0}],
    "config": {"tool_diameter": 6.0, "extra_gap": 0.0, "time_limit_s": 10, "seed": 5, "population": 10},
}


def _copy():
    import copy

    return copy.deepcopy(DATA)


def test_nest_end_to_end():
    data = _copy()
    result = nest(data)
    assert result["unplaced"] == []
    assert result["utilization"] > 0
    assert check_result(data, result) == []


def test_invalid_input_raises():
    with pytest.raises(NestInputError) as exc:
        nest({})
    assert exc.value.errors


def test_too_big_part_rejected():
    data = _copy()
    data["parts"][0]["outer"] = [[0, 0], [300, 0], [300, 300], [0, 300]]
    data["sheets"] = [{"id": "s1", "width": 100, "height": 100, "count": 1}]
    with pytest.raises(NestInputError) as exc:
        nest(data)
    assert any(e.startswith("too_big:") for e in exc.value.errors)


def test_time_limit_respected():
    data = _copy()
    data["config"]["time_limit_s"] = 2
    t0 = time.monotonic()
    nest(data)
    assert time.monotonic() - t0 < 4


def test_progress_cb_schema():
    data = _copy()
    data["config"]["time_limit_s"] = 2
    seen = []
    nest(data, progress_cb=seen.append)
    assert seen
    for d in seen:
        assert {"generation", "utilization", "placements", "unplaced"} <= set(d)


def test_stop_returns_best_within_2s():
    data = _copy()
    stop = threading.Event()
    threading.Timer(0.5, stop.set).start()
    t0 = time.monotonic()
    result = nest(data, should_stop=stop.is_set)
    elapsed_after_stop = time.monotonic() - t0 - 0.5
    assert elapsed_after_stop <= 2.0
    assert check_result(data, result) == []


def test_stop_latency_large_quantity():
    """대량(200 인스턴스) 기준선 계산 중에도 중지는 2초 내 반환 (리뷰 I1)."""
    data = {
        "parts": [
            {"id": f"q{i}", "outer": [[0, 0], [30 + i, 0], [30 + i, 25], [0, 25]],
             "quantity": 20, "rotations": [0, 90]}
            for i in range(10)
        ],
        "sheets": [{"id": "s1", "width": 1000, "height": 500, "count": 5, "margin": 0}],
        "config": {"tool_diameter": 4.0, "time_limit_s": 60, "seed": 2},
    }
    stop = threading.Event()
    threading.Timer(0.5, stop.set).start()
    t0 = time.monotonic()
    result = nest(data, should_stop=stop.is_set)
    elapsed_after_stop = time.monotonic() - t0 - 0.5
    assert elapsed_after_stop <= 2.0
    assert check_result(data, result) == []


def test_engine_process_roundtrip():
    proc = EngineProcess()
    proc.start(_copy())
    progress = None
    deadline = time.monotonic() + 15
    while progress is None and time.monotonic() < deadline:
        progress = proc.poll()
        if progress is None:
            time.sleep(0.05)
    assert progress is not None
    t0 = time.monotonic()
    final = proc.stop()
    assert time.monotonic() - t0 <= 2.0
    assert check_result(_copy(), final) == []
    assert not proc.is_alive()


def test_stage_cb_reports_prepare_place_optimize():
    data = _copy()
    data["config"]["time_limit_s"] = 2
    seen = []
    nest(data, stage_cb=seen.append)
    by = {}
    for ev in seen:
        by.setdefault(ev["stage"], []).append(ev)
    assert by["prepare"][-1]["done"] == by["prepare"][-1]["total"] == len(data["parts"])
    n_instances = sum(p["quantity"] for p in data["parts"])
    assert by["place"][-1]["done"] == by["place"][-1]["total"] == n_instances
    assert by.get("optimize")


def test_baseline_finishes_even_if_time_limit_is_tiny():
    """배열 시간이 첫 배치보다 짧아도 시간 때문에 미배치가 생기지 않는다 (실사용: 25개 'stopped')."""
    data = {
        "parts": [{"id": f"q{i}", "outer": [[0, 0], [30 + i, 0], [30 + i, 25], [0, 25]],
                   "quantity": 6, "rotations": [0, 90, 180, 270]} for i in range(10)],
        "sheets": [{"id": "s1", "width": 1000, "height": 500, "count": 5, "margin": 0}],
        "config": {"tool_diameter": 4.0, "time_limit_s": 0.01, "seed": 2},
    }
    result = nest(data)
    assert result["unplaced"] == []
    assert check_result(data, result) == []


def test_identical_copies_share_nfp_cache():
    """DXF에서 같은 모양 여러 개가 이름만 다른 파트로 들어오면(실사용 27개 중 같은 모양 17종) NFP를 모양마다 한 번만."""
    from nestengine.engine import assign_shape_ids
    from nestengine.io_json import parse_input
    from nestengine.offset import prepare_part

    sq = [[0, 0], [40, 0], [40, 30], [0, 30]]
    noisy = [[x + 0.003, y - 0.004] for x, y in sq]          # 같은 모양 (DXF 반올림 차이)
    shifted = sq[2:] + sq[:2]                                  # 같은 모양, 시작점만 다름
    other = [[0, 0], [41, 0], [41, 30], [0, 30]]               # 1mm 다른 모양
    data = {"parts": [{"id": n, "outer": o, "quantity": 1, "rotations": [0]} for n, o in
                      (("a", sq), ("b", noisy), ("c", shifted), ("d", other))],
            "sheets": [{"id": "s", "width": 500, "height": 500, "count": 1, "margin": 0}],
            "config": {"tool_diameter": 6, "time_limit_s": 1}}
    parts, _, config = parse_input(data)
    preps = [prepare_part(p, config.effective_gap / 2) for p in parts]
    assign_shape_ids(preps)
    ids = [pr.shape for pr in preps]
    assert ids[0] == ids[1] == ids[2] and ids[3] != ids[0]


def test_precompute_covers_every_nfp_the_baseline_needs():
    """미리 계산한 NFP만으로 첫 배치가 끝난다 (배치 중 새 NFP 계산 없음)."""
    from nestengine.engine import _precompute_nfps, assign_shape_ids
    from nestengine.io_json import parse_input
    from nestengine.nfp import NfpCache
    from nestengine.offset import prepare_part
    from nestengine.placement import place_all

    data = _copy()
    parts, sheets, config = parse_input(data)
    preps = {p.id: prepare_part(p, config.effective_gap / 2) for p in parts}
    assign_shape_ids(list(preps.values()))
    instances = [preps[p.id] for p in parts for _ in range(p.quantity)]
    instances.sort(key=lambda pr: -pr.area)
    cache = NfpCache()
    done = []
    n = _precompute_nfps(list(preps.values()), cache, pool=None, on_progress=lambda d, t: done.append((d, t)))
    assert n > 0 and done[-1] == (n, n)
    before = set(cache._store)
    place_all(instances, list(range(len(instances))), [None] * len(instances), sheets, config, cache)
    assert not [k for k in set(cache._store) - before if k[0] == "nfp"]


def test_parallel_run_precomputes_and_optimizes(monkeypatch):
    monkeypatch.setenv("NESTKIT_WORKERS", "2")
    data = _copy()
    data["config"]["time_limit_s"] = 6
    seen = []
    result = nest(data, stage_cb=seen.append)
    stages = {ev["stage"] for ev in seen}
    assert "precompute" in stages
    assert result["generation"] >= 1  # 미리 계산한 NFP를 나눠 써서 GA가 실제로 돈다
    assert check_result(data, result) == []


def test_quick_first_result_comes_before_precise_layout():
    """거친 모양으로 먼저 배치한 결과가 정밀한 첫 배치보다 먼저 온다 — 화면에 1~2초 안에 결과가 보이게."""
    data = _copy()
    data["config"]["time_limit_s"] = 2
    events = []
    nest(data, progress_cb=lambda r: events.append(("result", r)), stage_cb=lambda s: events.append(("stage", s)))
    first_result = next(i for i, (k, _) in enumerate(events) if k == "result")
    first_place = next(i for i, (k, s) in enumerate(events) if k == "stage" and s["stage"] == "place")
    assert first_result < first_place
    quick = events[first_result][1]
    assert quick["unplaced"] == [] and check_result(data, quick) == []


def test_stop_during_precise_layout_keeps_quick_result():
    data = _copy()
    stopped = {"v": False}

    def stage(ev):
        if ev["stage"] == "place":
            stopped["v"] = True  # 정밀 배치가 시작되자마자 중지

    result = nest(data, should_stop=lambda: stopped["v"], stage_cb=stage)
    assert result["unplaced"] == []  # 거친 결과로 모두 배치된 채 끝남
    assert check_result(data, result) == []

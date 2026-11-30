import copy
import sys
import time

import pytest

from nestengine.checker import check_result
from nestengine.io_json import NestInputError
from nestengine.worker import SubprocessEngine

DATA = {
    "parts": [
        {"id": f"p{i}", "outer": [[0, 0], [s, 0], [s, s], [0, s]], "quantity": q, "rotations": [0, 90]}
        for i, (s, q) in enumerate([(45, 2), (40, 2), (35, 2), (30, 1)])
    ],
    "sheets": [{"id": "s1", "width": 200, "height": 200, "count": 2, "margin": 0}],
    "config": {"tool_diameter": 6.0, "time_limit_s": 30, "seed": 5, "population": 10},
}


def _wait_progress(eng, timeout=20):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        upd = eng.poll()
        if upd is not None:
            return upd
        time.sleep(0.05)
    return None


def test_progress_then_stop_returns_checked_result():
    eng = SubprocessEngine(python_exe=sys.executable)
    eng.start(copy.deepcopy(DATA))
    assert _wait_progress(eng) is not None
    t0 = time.monotonic()
    final = eng.stop()
    assert time.monotonic() - t0 <= 2.5
    assert check_result(copy.deepcopy(DATA), final) == []
    assert not eng.is_alive()


def test_runs_to_completion_by_time_limit():
    data = copy.deepcopy(DATA)
    data["config"]["time_limit_s"] = 1
    eng = SubprocessEngine(python_exe=sys.executable)
    eng.start(data)
    deadline = time.monotonic() + 20
    while eng.final_result is None and time.monotonic() < deadline:
        eng.poll()
        time.sleep(0.05)
    assert eng.final_result is not None
    assert check_result(data, eng.final_result) == []


def test_input_error_is_raised_from_poll():
    data = copy.deepcopy(DATA)
    data["parts"][0]["outer"] = [[0, 0], [900, 0], [900, 900], [0, 900]]  # too_big
    eng = SubprocessEngine(python_exe=sys.executable)
    eng.start(data)
    deadline = time.monotonic() + 20
    with pytest.raises(NestInputError) as exc:
        while time.monotonic() < deadline:
            eng.poll()
            time.sleep(0.05)
    assert any("too_big" in e for e in exc.value.errors)


def test_crashed_worker_reports_error():
    eng = SubprocessEngine(python_exe=sys.executable, module="nestengine.no_such_module")
    eng.start(copy.deepcopy(DATA))
    deadline = time.monotonic() + 20
    with pytest.raises(NestInputError) as exc:
        while time.monotonic() < deadline:
            eng.poll()
            time.sleep(0.05)
    assert any("엔진" in e for e in exc.value.errors)


def test_worker_engine_uses_parallel_pool_and_stops(monkeypatch):
    """작업 프로세스 안에서도 동시 평가 풀이 뜬다 (stdin 대기 때문에 CreateProcess가 멈추지 않음)."""
    import time

    from bench.partsets import make_set
    from nestengine.worker import SubprocessEngine

    monkeypatch.setenv("NESTKIT_WORKERS", "4")
    data = make_set(50, seed=1)   # 차례로 평가하면 한 세대에 약 8초 — 15초 안에 3세대는 동시 평가로만
    data["config"].update(time_limit_s=60, seed=1)
    eng = SubprocessEngine()
    eng.start(data)
    t0, gen = time.monotonic(), 0
    while time.monotonic() - t0 < 15 and gen < 3:
        r = eng.poll()
        if r:
            gen = max(gen, r["generation"])
        time.sleep(0.1)
    result = eng.stop()
    assert gen >= 3 and result["generation"] >= 3


def test_worker_reports_stage():
    data = copy.deepcopy(DATA)
    data["config"]["time_limit_s"] = 1
    eng = SubprocessEngine(python_exe=sys.executable)
    eng.start(data)
    deadline = time.monotonic() + 20
    while eng.final_result is None and time.monotonic() < deadline:
        eng.poll()
        time.sleep(0.05)
    assert eng.stage is not None and eng.stage["stage"] in {"place", "optimize"}

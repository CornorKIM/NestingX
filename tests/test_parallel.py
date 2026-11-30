"""A3 — 파트가 많을 때 GA 개체를 여러 프로세스에서 동시에 평가."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bench.partsets import make_set  # noqa: E402
from nestengine import engine  # noqa: E402
from nestengine.checker import check_result  # noqa: E402


def test_worker_count(monkeypatch):
    monkeypatch.delenv("NESTKIT_WORKERS", raising=False)
    monkeypatch.setattr(engine.os, "cpu_count", lambda: 16)
    assert engine.worker_count(5, 30) == 0                   # 적으면 차례로
    assert engine.worker_count(50, 30) == engine.MAX_WORKERS
    assert engine.worker_count(50, 4) == 4                   # 개체 수보다 많이 띄우지 않음
    monkeypatch.setattr(engine.os, "cpu_count", lambda: 3)
    assert engine.worker_count(50, 30) == 0                  # 코어가 적으면 차례로 (두 개는 남김)
    monkeypatch.setenv("NESTKIT_WORKERS", "3")
    assert engine.worker_count(5, 30) == 3
    monkeypatch.setenv("NESTKIT_WORKERS", "0")
    assert engine.worker_count(100, 30) == 0


def test_parallel_nest_is_valid_and_runs_generations(monkeypatch):
    monkeypatch.setenv("NESTKIT_WORKERS", "2")
    data = make_set(20, seed=3)
    data["config"].update(time_limit_s=6, seed=1)
    gens = []
    result = engine.nest(data, progress_cb=lambda d: gens.append(d["generation"]))
    assert check_result(data, result) == []
    assert result["generation"] >= 1 and gens[0] == 0
    assert not result["unplaced"]


def test_parallel_stop_returns_quickly(monkeypatch):
    import threading
    import time

    monkeypatch.setenv("NESTKIT_WORKERS", "2")
    data = make_set(30, seed=1)
    data["config"].update(time_limit_s=60)
    stop = threading.Event()
    threading.Timer(1.5, stop.set).start()
    t0 = time.monotonic()
    result = engine.nest(data, should_stop=stop.is_set)
    assert time.monotonic() - t0 < 6
    assert check_result(data, result) == []

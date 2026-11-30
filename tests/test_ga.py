from nestengine.ga import run_ga
from nestengine.model import Config
from nestengine.placement import PlacementOutcome


def _fake_evaluate_factory(record=None):
    """결정적 가짜 평가: order가 정렬에 가까울수록 좋은 fitness."""

    def evaluate(order, rotations):
        if record is not None:
            record.append((list(order), list(rotations)))
        score = sum(abs(pos - val) for pos, val in enumerate(order))
        return PlacementOutcome([], [], 0.0, (0, float(score), 0.0))

    return evaluate


def _stop_after(n):
    state = {"gen": 0}

    def on_generation(gen, best):
        state["gen"] = gen

    def should_stop():
        return state["gen"] >= n

    return on_generation, should_stop


def test_deterministic_with_seed():
    cfg = Config(tool_diameter=0.0, seed=42, population=10)
    results = []
    for _ in range(2):
        on_gen, stop = _stop_after(5)
        gens, best = run_ga(6, [(0.0,)] * 6, _fake_evaluate_factory(), cfg,
                            on_generation=on_gen, should_stop=stop)
        results.append((gens, best.fitness))
    assert results[0] == results[1]


def test_fitness_never_worsens():
    cfg = Config(tool_diameter=0.0, seed=1, population=10)
    history = []

    def on_gen(gen, best):
        history.append(best.fitness)

    _, stop = _stop_after(0)
    state = {"n": 0}

    def should_stop():
        state["n"] += 1
        return state["n"] > 10

    run_ga(6, [(0.0,)] * 6, _fake_evaluate_factory(), cfg,
           on_generation=on_gen, should_stop=should_stop)
    assert history == sorted(history, reverse=True) or all(
        history[i] >= history[i + 1] for i in range(len(history) - 1)
    )


def test_ga_respects_allowed_rotations():
    cfg = Config(tool_diameter=0.0, seed=7, population=8, mutation_rate=0.5)
    record = []
    on_gen, stop = _stop_after(5)
    run_ga(3, [(0.0,), (0.0, 90.0), (0.0, 90.0, 180.0)], _fake_evaluate_factory(record), cfg,
           on_generation=on_gen, should_stop=stop)
    for order, rotations in record:
        # rotations는 인스턴스 인덱스 기준 — 인스턴스 0의 회전은 항상 0
        assert rotations[0] == 0.0
        assert rotations[1] in (0.0, 90.0)
        assert rotations[2] in (0.0, 90.0, 180.0)


def test_should_stop_halts():
    cfg = Config(tool_diameter=0.0, seed=3, population=6)
    on_gen, stop = _stop_after(3)
    gens, _ = run_ga(4, [(0.0,)] * 4, _fake_evaluate_factory(), cfg,
                     on_generation=on_gen, should_stop=stop)
    assert gens <= 3


def test_on_generation_called():
    cfg = Config(tool_diameter=0.0, seed=3, population=6)
    seen = []

    def on_gen(gen, best):
        seen.append(gen)

    state = {"n": 0}

    def should_stop():
        state["n"] += 1
        return state["n"] > 4

    run_ga(4, [(0.0,)] * 4, _fake_evaluate_factory(), cfg,
           on_generation=on_gen, should_stop=should_stop)
    assert seen == list(range(1, len(seen) + 1)) and seen

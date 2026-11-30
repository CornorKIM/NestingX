"""유전 알고리즘 — 파트 순서·회전각 최적화.

유전자 = (order 순열, 인스턴스별 회전각). fitness는 PlacementOutcome.fitness
튜플 비교(작을수록 좋음). 초기 개체군의 첫 개체는 항등 순열(호출자가
면적 내림차순으로 전개 목록을 정렬해 두는 것이 전제).
"""

from __future__ import annotations

import random
import time
from dataclasses import dataclass
from typing import Callable

from .model import Config
from .placement import PlacementOutcome


@dataclass
class _Individual:
    order: list[int]
    rotations: list[float]
    outcome: PlacementOutcome | None = None


def _ox_crossover(rng: random.Random, a: list[int], b: list[int]) -> list[int]:
    """순서 교차(OX)."""
    n = len(a)
    if n < 2:
        return list(a)
    i, j = sorted(rng.sample(range(n), 2))
    child: list[int | None] = [None] * n
    child[i : j + 1] = a[i : j + 1]
    used = set(a[i : j + 1])
    fill = [v for v in b if v not in used]
    k = 0
    for pos in range(n):
        if child[pos] is None:
            child[pos] = fill[k]
            k += 1
    return child  # type: ignore[return-value]


def run_ga(
    n_instances: int,
    allowed_rotations: list[tuple[float, ...]],
    evaluate: Callable[[list[int], list[float]], PlacementOutcome],
    config: Config,
    on_generation: Callable[[int, PlacementOutcome], None] | None = None,
    should_stop: Callable[[], bool] | None = None,
    deadline: float | None = None,
    evaluate_batch: Callable[[list[tuple[list[int], list[float]]]], list[PlacementOutcome]] | None = None,
) -> tuple[int, PlacementOutcome]:
    """evaluate_batch가 있으면 한 세대의 새 개체를 한꺼번에 넘긴다 (여러 프로세스에서 동시 평가)."""
    rng = random.Random(config.seed)
    pop_size = max(4, config.population)

    def random_rotations() -> list[float]:
        return [rng.choice(allowed_rotations[i]) for i in range(n_instances)]

    def default_rotations() -> list:
        # '자동'(None)이 선택지에 있으면 첫 개체는 자동 회전 — 기준선(탐욕 배치)과 같은 출발점
        return [None if None in allowed_rotations[i] else allowed_rotations[i][0] for i in range(n_instances)]

    # 초기 개체군: 항등 순열(면적 내림차순 전제) + 랜덤
    population: list[_Individual] = [
        _Individual(list(range(n_instances)), default_rotations())
    ]
    while len(population) < pop_size:
        order = list(range(n_instances))
        rng.shuffle(order)
        population.append(_Individual(order, random_rotations()))

    best: _Individual | None = None
    generation = 0

    def stopped() -> bool:
        if should_stop is not None and should_stop():
            return True
        if deadline is not None and time.monotonic() >= deadline:
            return True
        return False

    while not stopped():
        generation += 1
        pending = [ind for ind in population if ind.outcome is None]
        if evaluate_batch is not None and len(pending) > 1:
            for ind, out in zip(pending, evaluate_batch([(ind.order, ind.rotations) for ind in pending])):
                ind.outcome = out
        else:
            for ind in pending:
                ind.outcome = evaluate(ind.order, ind.rotations)
        population.sort(key=lambda ind: ind.outcome.fitness)  # type: ignore[union-attr]
        if best is None or population[0].outcome.fitness < best.outcome.fitness:  # type: ignore[union-attr]
            best = population[0]
        if on_generation is not None:
            assert best.outcome is not None
            on_generation(generation, best.outcome)

        # 다음 세대: 엘리트 2 + 토너먼트 선택 자식
        next_pop: list[_Individual] = population[:2]
        while len(next_pop) < pop_size:
            def pick() -> _Individual:
                cands = rng.sample(population, min(3, len(population)))
                return min(cands, key=lambda ind: ind.outcome.fitness)  # type: ignore[union-attr]

            p1, p2 = pick(), pick()
            order = _ox_crossover(rng, p1.order, p2.order)
            rotations = [
                (p1.rotations[i] if rng.random() < 0.5 else p2.rotations[i])
                for i in range(n_instances)
            ]
            if rng.random() < config.mutation_rate and n_instances >= 2:
                i, j = rng.sample(range(n_instances), 2)
                order[i], order[j] = order[j], order[i]
            if rng.random() < config.mutation_rate and n_instances >= 1:
                i = rng.randrange(n_instances)
                rotations[i] = rng.choice(allowed_rotations[i])
            next_pop.append(_Individual(order, rotations))
        population = next_pop

    if best is None:
        # 한 세대도 돌지 못하고 중지 → 첫 개체라도 평가해 반환
        first = population[0]
        first.outcome = evaluate(first.order, first.rotations)
        best = first
    assert best.outcome is not None
    return generation, best.outcome

"""엔진 전역 데이터 모델 — JSON 데이터 계약(명세서 §6)의 파이썬 표현."""

from __future__ import annotations

from dataclasses import dataclass, field

Point = tuple[float, float]
Ring = list[Point]


@dataclass(frozen=True)
class Part:
    id: str
    outer: Ring
    holes: tuple[Ring, ...] = ()
    quantity: int = 1
    rotations: tuple[float, ...] = (0.0,)
    group: str | None = None  # 두께·재료 그룹 — 같은 group의 원판에만 놓인다
    priority: int = 2         # 1 높음 · 2 보통 · 3 낮음 — 높은 파트를 먼저(앞쪽 원판에) 놓는다
    auto_rotations: tuple[float, ...] | None = None  # '최적(자유 회전)': 첫 배치가 겨룰 각 (rotations는 전체 후보)


@dataclass(frozen=True)
class Sheet:
    id: str
    width: float
    height: float
    count: int = 1
    margin: float = 0.0
    group: str | None = None  # 이 원판을 쓸 수 있는 파트 그룹 (None = 그룹 없는 파트용)


@dataclass(frozen=True)
class Config:
    tool_diameter: float
    extra_gap: float = 0.0
    curve_tolerance: float = 0.1
    time_limit_s: float = 60.0
    population: int = 30
    mutation_rate: float = 0.1
    seed: int | None = None
    common_line: bool = False  # 공통선 절단: 파트 사이 = 공구 지름 하나 (추가 간격 무시, 맞닿은 변은 한 번 자름)

    @property
    def effective_gap(self) -> float:
        return self.tool_diameter if self.common_line else self.tool_diameter + self.extra_gap


@dataclass
class Placement:
    part_id: str
    instance: int
    sheet_id: str
    sheet_index: int
    x: float
    y: float
    rotation: float


@dataclass
class Unplaced:
    part_id: str
    instance: int
    reason: str


@dataclass
class NestResult:
    generation: int
    utilization: float
    placements: list[Placement] = field(default_factory=list)
    unplaced: list[Unplaced] = field(default_factory=list)
    used_utilization: float = 0.0  # 마지막 원판은 사용 폭까지만 소모로 본 수율

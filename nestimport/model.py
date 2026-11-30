"""가져오기 결과 모델."""

from __future__ import annotations

from dataclasses import dataclass, field

Point = tuple[float, float]
Polyline = tuple  # (점 목록, 닫힘 여부[, 레이어 이름])

UNIT_FACTORS = {"mm": 1.0, "cm": 10.0, "inch": 25.4}
UNITS = ("auto", *UNIT_FACTORS)


class NestImportError(ValueError):
    """파일을 읽을 수 없거나 지원하지 않는 형식."""


@dataclass
class ImportResult:
    parts: list[dict] = field(default_factory=list)   # nest() 입력 스키마의 parts 항목
    warnings: list[str] = field(default_factory=list)

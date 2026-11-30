import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bench.partsets import make_set  # noqa: E402
from nestengine.checker import check_result  # noqa: E402
from nestengine.engine import nest  # noqa: E402
from nestengine.io_json import validate_input  # noqa: E402


def test_make_set_valid():
    assert validate_input(make_set(10)) == []
    assert validate_input(make_set(50, seed=1)) == []


@pytest.mark.slow
def test_benchmark_50_meets_targets():
    data = make_set(50, seed=1)
    t0 = time.monotonic()
    result = nest(data)  # time_limit_s 기본 60
    assert time.monotonic() - t0 < 75
    assert check_result(data, result) == []
    assert result["utilization"] >= 0.5
    # 묶음 최소 배치 도입 전 52.2% → 도입 후 65.8%(20초). 회귀 방지선.
    assert result["used_utilization"] >= 0.60

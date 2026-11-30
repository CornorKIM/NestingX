"""벤치마크 실행: .venv\\Scripts\\python bench\\run_bench.py

n ∈ {10, 30, 50} 파트셋을 네스팅해 수율/시간/세대를 기록하고
bench/results.md를 갱신한다.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from bench.partsets import make_set  # noqa: E402
from nestengine.checker import check_result  # noqa: E402
from nestengine.engine import nest  # noqa: E402


def main() -> None:
    rows = []
    for n in (10, 30, 50):
        data = make_set(n, seed=1)
        t0 = time.monotonic()
        result = nest(data)
        elapsed = time.monotonic() - t0
        violations = check_result(data, result)
        rows.append(
            {
                "n": n,
                "used": result.get("used_utilization", 0.0),
                "utilization": result["utilization"],
                "time_s": elapsed,
                "generation": result["generation"],
                "unplaced": len(result["unplaced"]),
                "check": "PASS" if not violations else f"FAIL({len(violations)})",
            }
        )
        print(
            f"n={n:3d}  실사용 수율={rows[-1]['used']*100:5.1f}%  원판 전체 수율={result['utilization']*100:5.1f}%  "
            f"시간={elapsed:6.1f}s  세대={result['generation']:3d}  "
            f"미배치={len(result['unplaced'])}  체커={rows[-1]['check']}"
        )

    out = Path(__file__).parent / "results.md"
    lines = [
        "# 벤치마크 결과",
        "",
        f"기록일: {time.strftime('%Y-%m-%d')} · 시드 1 · time_limit 60s",
        "",
        "| 파트 수 | 실사용 수율 % | 원판 전체 수율 % | 시간 s | 세대 | 미배치 | 체커 | Deepnest 수율 % (수동) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r['n']} | {r['used']*100:.1f} | {r['utilization']*100:.1f} | {r['time_s']:.1f} "
            f"| {r['generation']} | {r['unplaced']} | {r['check']} |  |"
        )
    lines.append("")
    lines.append("실사용 수율: 마지막 원판은 사용한 폭까지만 소모로 본다(오른쪽 잔재는 재사용 가능).")
    lines.append("원판 전체 수율: 사용한 원판의 전체 면적 기준 — 원판 장수가 같으면 배치가 촘촘해져도 변하지 않는다.")
    lines.append("")
    lines.append("Deepnest 비교는 동일 입력(DXF 변환)으로 수동 측정해 기입한다 (M4 베타 전).")
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"\n기록: {out}")


if __name__ == "__main__":
    main()

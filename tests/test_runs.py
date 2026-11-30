"""D2 결과 여러 개 비교 — 실행 결과를 보관하고 골라서 쓰기."""

import json
import sys
import threading
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from demo.server import MAX_RUNS, App, make_server  # noqa: E402

RECT = [[0, 0], [200, 0], [200, 100], [0, 100]]


def _data(qty=2):
    return {"parts": [{"id": "P", "outer": RECT, "quantity": qty}],
            "sheets": [{"id": "S", "width": 1000, "height": 500, "count": 2, "margin": 10}],
            "config": {"tool_diameter": 6, "extra_gap": 0, "time_limit_s": 1}}


def _final(used, n_sheets=1):
    pls = [{"part_id": "P", "instance": i, "sheet_id": "S", "sheet_index": i if n_sheets > 1 else 0,
            "x": 10, "y": 10 + (0 if n_sheets > 1 else 106 * i), "rotation": 0} for i in range(2)]
    return {"generation": 5, "utilization": used / 2, "used_utilization": used, "placements": pls, "unplaced": []}


def _finish(app, data, final):
    app.input = data
    app._finish(app.job, data, final)


def test_each_finished_run_is_kept_and_latest_is_selected():
    app = App(engine_factory=lambda: None)
    _finish(app, _data(), _final(0.60))
    _finish(app, _data(), _final(0.70, n_sheets=2))
    st = app.status()
    assert [r["id"] for r in st["runs"]] == [1, 2] and st["run_id"] == 2
    r1, r2 = st["runs"]
    assert r1["used_utilization"] == 0.60 and r1["sheets"] == 1 and r1["placed"] == 2 and r1["total"] == 2
    assert r2["sheets"] == 2 and r2["best"] and not r1["best"]          # 실사용 수율이 가장 높은 결과
    assert "placements" not in r1                                        # 목록에는 요약만


def test_selecting_a_run_switches_result_export_and_remnants():
    app = App(engine_factory=lambda: None)
    _finish(app, _data(), _final(0.60))
    _finish(app, _data(), _final(0.70, n_sheets=2))
    st = app.select_run(1)
    assert st["run_id"] == 1 and st["state"] == "done"
    assert st["result"]["used_utilization"] == 0.60
    assert app.finished_run()[1]["used_utilization"] == 0.60             # 내보내기·적용도 이 결과로
    assert [(r["sheet_id"], r["sheet_index"]) for r in st["remnants"]] == [("S", 0)]
    assert app.select_run(99) is None


def test_only_recent_runs_are_kept_and_reset_clears():
    app = App(engine_factory=lambda: None)
    for i in range(MAX_RUNS + 3):
        _finish(app, _data(), _final(0.5 + i * 0.01))
    ids = [r["id"] for r in app.status()["runs"]]
    assert len(ids) == MAX_RUNS and ids[-1] == MAX_RUNS + 3
    app.reset()
    assert app.status()["runs"] == [] and app.status()["run_id"] is None


def test_select_endpoint():
    server = make_server(port=0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        app = server.app
        _finish(app, _data(), _final(0.60))
        _finish(app, _data(), _final(0.70, n_sheets=2))
        req = urllib.request.Request(base + "/api/runs/select", data=json.dumps({"id": 1}).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=10) as r:
            assert json.loads(r.read())["run_id"] == 1
        bad = urllib.request.Request(base + "/api/runs/select", data=json.dumps({"id": 42}).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(bad, timeout=10)
            raise AssertionError("404 expected")
        except urllib.error.HTTPError as e:
            assert e.code == 404
    finally:
        server.shutdown()
        server.app.shutdown()

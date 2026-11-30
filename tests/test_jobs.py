"""B2 작업 저장·불러오기 (.nestkit)."""

import base64
import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from demo.jobs import build_job, list_jobs, parse_job, safe_job_name, write_job  # noqa: E402
from demo.server import App, make_server  # noqa: E402

RECT = [[0, 0], [200, 0], [200, 100], [0, 100]]
DATA = {"parts": [{"id": "P", "outer": RECT, "quantity": 2}],
        "sheets": [{"id": "S", "width": 1000, "height": 500, "count": 1, "margin": 10}],
        "config": {"tool_diameter": 6, "extra_gap": 0, "time_limit_s": 1}}
RESULT = {"generation": 3, "utilization": 0.08, "used_utilization": 0.5, "unplaced": [],
          "placements": [{"part_id": "P", "instance": i, "sheet_id": "S", "sheet_index": 0,
                          "x": 10, "y": 10 + 106 * i, "rotation": 0} for i in range(2)]}


def test_safe_job_name():
    assert safe_job_name("  브래킷 3월분.nestkit ") == "브래킷 3월분"
    assert safe_job_name('a/b:c*?"<>|') == "a_b_c______"
    assert safe_job_name("   ") is None and safe_job_name(None) is None
    assert len(safe_job_name("x" * 200)) == 80


def test_roundtrip_and_list(tmp_path):
    doc = build_job("작업1", DATA, {"thickness": 18}, (DATA, RESULT))
    path = write_job(tmp_path, "작업1", doc)
    with pytest.raises(FileExistsError):
        write_job(tmp_path, "작업1", doc)
    write_job(tmp_path, "작업1", doc, overwrite=True)
    model, ui, run = parse_job(path.read_text(encoding="utf-8"))
    assert model == DATA and ui == {"thickness": 18} and run == (DATA, RESULT)
    assert [j["name"] for j in list_jobs(tmp_path)] == ["작업1"]
    assert list_jobs(tmp_path / "없음") == []


@pytest.mark.parametrize("text,msg", [
    ("not json", "JSON"),
    ('{"format": "other"}', "작업 파일"),
    ('{"format": "nestkit-job", "version": 99, "model": {}}', "새 버전"),
    ('{"format": "nestkit-job", "version": 1}', "파트·원판"),
    ('{"format": "nestkit-job", "version": 1, "model": {"parts": []}, "run": {"input": {}}}', "결과 형식"),
])
def test_parse_rejects_bad_files(text, msg):
    with pytest.raises(ValueError, match=msg):
        parse_job(text)


def test_load_run_becomes_selected_result():
    app = App(engine_factory=lambda: None)
    code, st = app.load_run(DATA, RESULT)
    assert code == 200 and st["state"] == "done" and st["check"] == []
    assert st["run_id"] == 1 and app.finished_run() == (DATA, RESULT)
    assert st["remnants"] and st["runs"][0]["placed"] == 2
    code, body = app.load_run({"parts": []}, RESULT)
    assert code == 400


@pytest.fixture()
def server(tmp_path):
    srv = make_server(port=0, settings_path=tmp_path / "s.json", export_dir=tmp_path / "out",
                      jobs_dir=tmp_path / "작업")
    srv.app.opener = lambda p: None
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}", srv.app, tmp_path
    srv.shutdown()
    srv.app.shutdown()


def _post(url, payload):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_save_list_load_endpoints(server):
    base, app, tmp = server
    app.load_run(DATA, RESULT)
    ui = {"thickness": 18, "cuts": {"S#0": {"side": "right", "cut_at": 300}}}
    code, body = _post(base + "/api/job/save", {"name": "판넬", "model": DATA, "ui": ui})
    assert code == 200 and body["with_result"] and (tmp / "작업" / "판넬.nestkit").is_file()
    code, body = _post(base + "/api/job/save", {"name": "판넬", "model": DATA, "ui": ui})
    assert code == 409 and body["exists"]
    assert _post(base + "/api/job/save", {"name": "판넬", "model": DATA, "ui": ui, "overwrite": True})[0] == 200
    assert _post(base + "/api/job/save", {"name": " ", "model": DATA})[0] == 400

    with urllib.request.urlopen(base + "/api/jobs", timeout=10) as r:
        listing = json.loads(r.read())
    assert [j["name"] for j in listing["jobs"]] == ["판넬"]

    app.reset()
    code, body = _post(base + "/api/job/load", {"name": "판넬"})
    assert code == 200 and body["model"] == DATA and body["ui"] == ui
    assert body["status"]["state"] == "done" and body["status"]["result"]["placements"] == RESULT["placements"]
    assert _post(base + "/api/job/load", {"name": "없는 작업"})[0] == 404

    # 다른 위치의 파일 (파일 고르기)
    raw = (tmp / "작업" / "판넬.nestkit").read_bytes()
    code, body = _post(base + "/api/job/load", {"filename": "복사본.nestkit", "data": base64.b64encode(raw).decode()})
    assert code == 200 and body["name"] == "복사본" and len(body["status"]["runs"]) == 2
    code, body = _post(base + "/api/job/load", {"filename": "x.nestkit", "data": base64.b64encode(b"{}").decode()})
    assert code == 400

    assert _post(base + "/api/open-folder", {"path": str(tmp / "작업")})[0] == 200


def test_save_without_result_and_broken_result_still_loads_model(server):
    base, app, tmp = server
    code, body = _post(base + "/api/job/save", {"name": "빈", "model": DATA, "ui": {}})
    assert code == 200 and not body["with_result"]
    bad = build_job("깨진", DATA, {}, ({"parts": []}, RESULT))
    write_job(tmp / "작업", "깨진", bad)
    code, body = _post(base + "/api/job/load", {"name": "깨진"})
    assert code == 200 and body["status"] is None and body["model"] == DATA and body["warnings"]

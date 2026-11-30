import json
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from demo.presets import PRESETS  # noqa: E402
from demo.server import make_server  # noqa: E402
from nestengine.io_json import validate_input  # noqa: E402


@pytest.fixture()
def base_url():
    server = make_server(port=0)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()
    server.app.shutdown()


def _get(url):
    with urllib.request.urlopen(url, timeout=10) as r:
        return r.status, r.headers.get("Content-Type", ""), r.read()


def _post(url, payload=None):
    data = json.dumps(payload or {}).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


class FakeBridge:
    """Fusion 브리지 대역 — 서버 엔드포인트 계약만 검증한다."""

    def __init__(self):
        self.applied = None

    def info(self):
        return {"document": "테스트문서"}

    def selection_parts(self):
        return {"parts": [{"id": "Body1", "outer": [[0, 0], [100, 0], [100, 50], [0, 50]],
                           "holes": [], "quantity": 1, "rotations": [0, 90, 180, 270],
                           "source": {"kind": "fusion", "key": "k1", "thickness_mm": 18.0}}],
                "warnings": []}

    def apply(self, data, result, thickness_mm, options=None):
        self.applied = (data, result, thickness_mm)
        self.options = options
        return {"message": "적용 완료"}

    def undo_apply(self):
        if not self.applied:
            raise ValueError("되돌릴 NestKit 적용 결과가 없습니다")
        self.applied = None
        return {"message": "마지막 적용 결과를 지웠습니다 (항목 1개)", "remaining": 0}

    def select(self, source):
        self.selected = source
        return {"selected": 1 if source else 0}


@pytest.fixture()
def fusion_url():
    bridge = FakeBridge()
    server = make_server(port=0, fusion=bridge)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{server.server_address[1]}", bridge
    server.shutdown()
    server.app.shutdown()


def test_fusion_unavailable_in_browser_mode(base_url):
    _, _, body = _get(base_url + "/api/fusion")
    assert json.loads(body)["available"] is False
    status, _ = _post(base_url + "/api/fusion/selection")
    assert status == 404


def test_fusion_selection(fusion_url):
    url, _ = fusion_url
    info = json.loads(_get(url + "/api/fusion")[2])
    assert info == {"available": True, "document": "테스트문서"}
    status, body = _post(url + "/api/fusion/selection")
    assert status == 200 and body["parts"][0]["id"] == "Body1"


def test_fusion_select_passes_source(fusion_url):
    url, bridge = fusion_url
    status, body = _post(url + "/api/fusion/select", {"source": {"kind": "fusion", "key": "k1"}})
    assert status == 200 and body == {"selected": 1}
    assert bridge.selected == {"kind": "fusion", "key": "k1"}
    status, body = _post(url + "/api/fusion/select", {"source": None})
    assert status == 200 and body == {"selected": 0} and bridge.selected is None


def test_fusion_select_rejects_bad_body(fusion_url):
    url, _ = fusion_url
    assert _post(url + "/api/fusion/select", {"source": "x"})[0] == 400
    assert _post(url + "/api/fusion/select", [1])[0] == 400


def test_fusion_select_unavailable_in_browser_mode(base_url):
    assert _post(base_url + "/api/fusion/select", {"source": None})[0] == 404


def test_fusion_undo(fusion_url):
    url, bridge = fusion_url
    status, body = _post(url + "/api/fusion/undo")
    assert status == 500 and "되돌릴" in body["errors"][0]
    bridge.applied = ("d", "r", 18)
    status, body = _post(url + "/api/fusion/undo")
    assert status == 200 and body["remaining"] == 0 and bridge.applied is None


def test_fusion_apply_requires_finished_result(fusion_url):
    url, bridge = fusion_url
    status, body = _post(url + "/api/fusion/apply", {"thickness": 18})
    assert status == 400 and body["errors"]
    assert bridge.applied is None


def test_fusion_apply_after_run(fusion_url):
    url, bridge = fusion_url
    data = json.loads(json.dumps(PRESETS["직사각형 연속 배치"]))
    data["config"]["time_limit_s"] = 1
    _post(url + "/api/start", data)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if json.loads(_get(url + "/api/status")[2])["state"] == "done":
            break
        time.sleep(0.2)
    status, body = _post(url + "/api/fusion/apply", {"thickness": 12.5})
    assert status == 200 and body["message"] == "적용 완료"
    applied_input, applied_result, thickness = bridge.applied
    assert applied_input["parts"][0]["id"] == data["parts"][0]["id"]
    assert applied_result["placements"] and thickness == 12.5


def _finish_quick_run(url, sheet_thickness=None):
    data = json.loads(json.dumps(PRESETS["직사각형 연속 배치"]))
    data["config"]["time_limit_s"] = 1
    if sheet_thickness:
        for s in data["sheets"]:
            s["thickness"] = sheet_thickness
    _post(url + "/api/start", data)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if json.loads(_get(url + "/api/status")[2])["state"] == "done":
            return
        time.sleep(0.2)


def test_fusion_apply_passes_cam_setup_options(fusion_url):
    url, bridge = fusion_url
    _finish_quick_run(url)
    status, _ = _post(url + "/api/fusion/apply",
                      {"thickness": 18, "cam_setup": True, "z_origin": "bottom", "cam_type": "jet"})
    assert status == 200
    assert bridge.options == {"cam_setup": True, "z_origin": "bottom", "cam_type": "jet", "remnant_cuts": [],
                              "engrave": {"enabled": False, "height_mm": 10.0}}


def test_fusion_apply_defaults_and_rejects_bad_options(fusion_url):
    url, bridge = fusion_url
    _finish_quick_run(url)
    _post(url + "/api/fusion/apply", {"thickness": 18})
    assert bridge.options == {"cam_setup": False, "z_origin": "top", "cam_type": "milling", "remnant_cuts": [],
                              "engrave": {"enabled": False, "height_mm": 10.0}}
    status, body = _post(url + "/api/fusion/apply", {"thickness": 18, "cam_setup": True, "z_origin": "middle"})
    assert status == 400 and body["errors"]
    status, body = _post(url + "/api/fusion/apply", {"thickness": 18, "cam_setup": True, "cam_type": "drill"})
    assert status == 400 and body["errors"]


def test_fusion_apply_engrave_option(fusion_url):
    url, bridge = fusion_url
    _finish_quick_run(url)
    status, _ = _post(url + "/api/fusion/apply", {"thickness": 18, "engrave": True, "engrave_height": 8})
    assert status == 200 and bridge.options["engrave"] == {"enabled": True, "height_mm": 8.0}
    status, body = _post(url + "/api/fusion/apply", {"thickness": 18, "engrave": True, "engrave_height": 0})
    assert status == 400 and "글자 높이" in body["errors"][0]


def test_fusion_apply_uses_sheet_table_thickness(fusion_url):
    """원판 표에 두께를 넣었으면 '기본 원판 두께' 칸이 비어 있어도 적용된다 (사용자 보고 버그)."""
    url, bridge = fusion_url
    _finish_quick_run(url, sheet_thickness=15)
    status, body = _post(url + "/api/fusion/apply", {"thickness": 0, "cam_setup": False})
    assert status == 200, body
    assert bridge.applied[2] == 15


def test_fusion_apply_still_requires_some_thickness(fusion_url):
    url, bridge = fusion_url
    _finish_quick_run(url)  # 원판 두께 없음
    status, body = _post(url + "/api/fusion/apply", {"thickness": 0})
    assert status == 400 and "두께" in body["errors"][0]
    assert bridge.applied is None


def test_fusion_bridge_error_reported(fusion_url):
    url, bridge = fusion_url

    def boom():
        raise RuntimeError("선택된 바디가 없습니다")

    bridge.selection_parts = boom
    status, body = _post(url + "/api/fusion/selection")
    assert status == 500 and "선택된 바디가 없습니다" in body["errors"][0]


@pytest.fixture()
def settings_url(tmp_path):
    path = tmp_path / "NestKit" / "settings.json"
    server = make_server(port=0, settings_path=path)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{server.server_address[1]}", path
    server.shutdown()
    server.app.shutdown()


def test_settings_empty_when_missing(settings_url):
    url, _ = settings_url
    assert json.loads(_get(url + "/api/settings")[2]) == {"settings": {}}


def test_settings_roundtrip(settings_url):
    url, path = settings_url
    saved = {"config": {"tool_diameter": 8, "extra_gap": 1}, "sheets": [{"width": 2440, "height": 1220}],
             "library": [{"name": "합판 18T", "width": 2440, "height": 1220, "thickness": 18}]}
    status, _ = _post(url + "/api/settings", {"settings": saved})
    assert status == 200 and path.is_file()
    assert json.loads(_get(url + "/api/settings")[2]) == {"settings": saved}


def test_settings_corrupt_file_ignored(settings_url):
    url, path = settings_url
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{ 깨진 파일", encoding="utf-8")
    assert json.loads(_get(url + "/api/settings")[2]) == {"settings": {}}


def test_settings_rejects_non_object(settings_url):
    url, path = settings_url
    status, body = _post(url + "/api/settings", {"settings": [1, 2]})
    assert status == 400 and body["errors"]
    assert not path.exists()


@pytest.fixture()
def export_url(tmp_path):
    server = make_server(port=0, settings_path=tmp_path / "s.json", export_dir=tmp_path / "내보내기")
    opened = []
    server.app.opener = opened.append  # 실제 탐색기를 띄우지 않는다
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{server.server_address[1]}", tmp_path / "내보내기", opened
    server.shutdown()
    server.app.shutdown()


def test_export_requires_finished_run(export_url):
    url, _, _ = export_url
    status, body = _post(url + "/api/export/dxf")
    assert status == 400 and body["errors"]


def test_export_writes_dxf_and_opens_only_export_folders(export_url):
    url, root, opened = export_url
    data = json.loads(json.dumps(PRESETS["직사각형 연속 배치"]))
    data["config"]["time_limit_s"] = 1
    _post(url + "/api/start", data)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if json.loads(_get(url + "/api/status")[2])["state"] == "done":
            break
        time.sleep(0.2)
    status, body = _post(url + "/api/export/dxf")
    assert status == 200
    folder = Path(body["folder"])
    assert folder.parent == root and body["files"]
    assert all((folder / f).is_file() for f in body["files"])

    status, _ = _post(url + "/api/open-folder", {"path": str(folder)})
    assert status == 200 and opened == [folder]
    status, _ = _post(url + "/api/open-folder", {"path": "C:\\Windows"})
    assert status == 400 and len(opened) == 1  # 내보내기 폴더 밖은 열지 않는다


def test_second_server_on_same_port_fails():
    """같은 포트에 서버가 조용히 두 개 뜨면 안 된다 (Windows SO_REUSEADDR 함정)."""
    first = make_server(port=0)
    try:
        with pytest.raises(OSError):
            make_server(port=first.server_address[1])
    finally:
        first.server_close()


def test_presets_are_valid_inputs():
    assert PRESETS
    for name, data in PRESETS.items():
        assert validate_input(data) == [], name


def test_index_served(base_url):
    status, ctype, body = _get(base_url + "/")
    assert status == 200 and "text/html" in ctype
    assert b"<canvas" in body


def test_presets_endpoint(base_url):
    status, _, body = _get(base_url + "/api/presets")
    data = json.loads(body)
    assert status == 200
    assert set(PRESETS) == {p["name"] for p in data["presets"]}


def test_invalid_input_rejected_with_errors(base_url):
    status, body = _post(base_url + "/api/start", {"parts": []})
    assert status == 400 and body["errors"]


def test_run_to_completion_with_check(base_url):
    data = json.loads(json.dumps(PRESETS["직사각형 연속 배치"]))
    data["config"]["time_limit_s"] = 2
    status, body = _post(base_url + "/api/start", data)
    assert status == 200 and body["state"] == "running"
    deadline = time.monotonic() + 30
    st = {}
    while time.monotonic() < deadline:
        st = json.loads(_get(base_url + "/api/status")[2])
        if st["state"] in ("done", "error"):
            break
        time.sleep(0.2)
    assert st["state"] == "done", st
    assert st["check"] == []
    assert st["result"]["placements"]


def test_import_svg(base_url):
    import base64

    svg = (b'<svg xmlns="http://www.w3.org/2000/svg" width="100mm" height="50mm" viewBox="0 0 100 50">'
           b'<rect width="100" height="50"/><circle cx="50" cy="25" r="10"/></svg>')
    status, body = _post(base_url + "/api/import", {
        "filename": "panel.svg", "data": base64.b64encode(svg).decode(), "unit": "auto",
    })
    assert status == 200
    assert [p["id"] for p in body["parts"]] == ["panel"]
    assert len(body["parts"][0]["holes"]) == 1
    assert body["warnings"] == []


def test_import_rejects_unsupported(base_url):
    import base64

    status, body = _post(base_url + "/api/import", {
        "filename": "model.step", "data": base64.b64encode(b"x").decode(),
    })
    assert status == 400 and body["errors"]


def test_samples_listed_and_served(base_url):
    _, _, body = _get(base_url + "/api/samples")
    names = json.loads(body)["samples"]
    assert "bracket.dxf" in names and "gear_plate.svg" in names
    status, _, content = _get(base_url + "/samples/gear_plate.svg")
    assert status == 200 and b"<svg" in content


def test_samples_path_traversal_blocked(base_url):
    try:
        status = _get(base_url + "/samples/..%2Fserver.py")[0]
    except urllib.error.HTTPError as e:
        status = e.code
    assert status == 404


def test_reset_clears_finished_run(base_url):
    data = json.loads(json.dumps(PRESETS["직사각형 연속 배치"]))
    data["config"]["time_limit_s"] = 1
    _post(base_url + "/api/start", data)
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if json.loads(_get(base_url + "/api/status")[2])["state"] == "done":
            break
        time.sleep(0.2)
    status, body = _post(base_url + "/api/reset")
    assert status == 200
    assert body["state"] == "idle" and body["result"] is None and body["input"] is None
    st = json.loads(_get(base_url + "/api/status")[2])
    assert st["state"] == "idle" and st["check"] is None


def test_reset_stops_running_engine(base_url):
    data = json.loads(json.dumps(PRESETS["벤치마크 30개"]))
    data["config"]["time_limit_s"] = 60
    _post(base_url + "/api/start", data)
    time.sleep(0.5)
    t0 = time.monotonic()
    status, body = _post(base_url + "/api/reset")
    assert status == 200 and body["state"] == "idle"
    assert time.monotonic() - t0 <= 6
    time.sleep(0.5)  # 감시 스레드가 끝난 실행 결과로 상태를 되살리지 않아야 한다
    assert json.loads(_get(base_url + "/api/status")[2])["state"] == "idle"


def test_stop_finalizes(base_url):
    data = json.loads(json.dumps(PRESETS["벤치마크 30개"]))
    data["config"]["time_limit_s"] = 60
    _post(base_url + "/api/start", data)
    time.sleep(1.0)
    t0 = time.monotonic()
    status, body = _post(base_url + "/api/stop")
    assert status == 200
    assert time.monotonic() - t0 <= 6
    assert body["state"] == "done"
    assert body["check"] == []


def test_fill_sheet_thickness_uses_body_thickness():
    from demo.server import _fill_sheet_thickness

    data = {"parts": [{"id": "A", "outer": [[0, 0], [10, 0], [10, 10]], "source": {"kind": "fusion", "thickness_mm": 12}},
                      {"id": "B", "outer": [[0, 0], [10, 0], [10, 10]]}],
            "sheets": [{"id": "S1", "width": 100, "height": 100}, {"id": "S2", "width": 100, "height": 100},
                       {"id": "S3", "width": 100, "height": 100, "thickness": 9}, {"id": "S4", "width": 100, "height": 100}]}
    res = {"placements": [{"part_id": "A", "sheet_id": "S1"}, {"part_id": "B", "sheet_id": "S2"},
                          {"part_id": "B", "sheet_id": "S3"}]}
    out, problem = _fill_sheet_thickness(data, res, 0)
    assert problem and "S2" in problem and "S1" not in problem
    out, problem = _fill_sheet_thickness(data, res, 15)
    assert problem is None
    assert [s.get("thickness") for s in out["sheets"]] == [12, 15, 9, None]   # 쓰지 않은 S4는 그대로
    assert "thickness" not in data["sheets"][0]                                # 원본은 그대로


def test_sheet_count_zero_means_as_many_as_needed():
    from nestengine.io_json import parse_input, validate_input

    data = {"parts": [{"id": "A", "outer": [[0, 0], [10, 0], [10, 10]], "quantity": 7}],
            "sheets": [{"id": "S", "width": 100, "height": 100, "count": 0}], "config": {"tool_diameter": 1}}
    assert validate_input(data) == []
    _, sheets, _ = parse_input(data)
    assert sheets[0].count == 7
    data["sheets"][0]["count"] = -1
    assert validate_input(data)


def test_status_has_progress(base_url):
    data = json.loads(json.dumps(PRESETS["직사각형 연속 배치"]))
    data["config"]["time_limit_s"] = 1
    _post(base_url + "/api/start", data)
    seen, deadline = [], time.monotonic() + 30
    while time.monotonic() < deadline:
        st = json.loads(_get(base_url + "/api/status")[2])
        seen.append(st.get("progress"))
        if st["state"] == "done":
            break
        time.sleep(0.1)
    assert any(isinstance(p, dict) and "stage" in p for p in seen)
    # 새 실행을 시작하면 이전 진행 정보는 지운다
    _post(base_url + "/api/start", data)
    assert json.loads(_get(base_url + "/api/status")[2])["progress"] is None

# 파트 클릭 강조 · 확대/축소 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 파트 미리보기·결과 화면에서 파트를 클릭하면 화면과 Fusion에서 그 파트를 강조하고, 두 화면을 휠·끌기로 확대·축소·이동할 수 있게 한다.

**Architecture:** 화면(`demo/index.html`)에 캔버스 보기 상태(배율·이동)와 선택 상태를 하나씩 두고 `draw()`/`drawPreview()`가 공통으로 쓴다. Fusion 표시는 서버 `POST /api/fusion/select` → `FusionBridge.select(source)`(메인 스레드)로 원본 바디를 `ui.activeSelections`에 넣는다.

**Tech Stack:** 순수 JS + Canvas 2D (빌드 도구 없음), Python 3.11+ `http.server`, Fusion API (`adsk`).

**Spec:** `docs/superpowers/specs/2026-11-30-part-highlight-zoom-design.md`

## Global Constraints

- 화면 문구·주석은 한국어.
- `nestengine`은 `adsk`를 import하지 않는다. Fusion API는 `MainThreadRunner.call()`로만.
- 브라우저 테스트 페이지(브리지 없음)에서도 화면 강조·확대는 똑같이 동작하고, Fusion 선택 요청은 보내지 않는다.
- Fusion 카메라는 움직이지 않는다.
- 버전 `fusion_addin/NestKit.manifest` → `0.1.25`.

## Review Focus

1. 확대한 상태에서 클릭 — 클릭 판정이 화면 좌표가 아니라 보기 변환을 거친 좌표로 맞아야 한다 (확대 2배·이동 후 파트 가운데 클릭 → 그 파트 선택).
2. 구멍 안에 놓인 작은 파트 클릭 — 바깥 큰 파트가 아니라 작은 파트가 선택돼야 한다 (구멍은 큰 파트에 속하지 않음: 외곽 안 && 모든 구멍 밖).
3. 끌기(이동)를 마친 마우스 놓기가 클릭으로 처리돼 선택이 바뀌면 안 된다 (4px 이상 움직였으면 클릭 무시).
4. 파트 삭제·불러오기·새 결과로 선택 대상이 사라짐 — 선택이 조용히 풀려야 하고 오류가 나면 안 된다.
5. Fusion 쪽 원본 바디가 삭제됨 — `select`가 예외 없이 `{"selected": 0}`를 돌려주고 화면은 "Fusion에서 원본을 찾지 못했습니다" 안내.

---

### Task 1: 서버·브리지 — Fusion에서 원본 선택

**Files:**
- Modify: `demo/server.py` (POST `/api/fusion/*` 분기, `/api/fusion/undo` 옆)
- Modify: `nestfusion/bridge.py` (`FusionBridge`)
- Test: `tests/test_demo_server.py` (`FakeBridge`에 `select` 추가)

**Interfaces:**
- Produces: `POST /api/fusion/select` 요청 `{"source": {...} | null}` → 200 `{"selected": int}`. 본문이 JSON 객체가 아니거나 `source`가 객체·null이 아니면 400. 브리지 없으면 404(기존 규칙).
- Produces: `FusionBridge.select(source: dict | None) -> dict` — 선택을 비우고, `source`가 있으면 찾은 엔티티를 추가. `kind == "fusion"`이면 `_resolve(source)`, `kind == "sketch"`면 루트 컴포넌트 전체(`design.allComponents`)에서 `source["sketch"]` 이름의 스케치 첫 번째. 못 찾으면 `{"selected": 0}`.

- [ ] **Step 1: 실패하는 테스트**

```python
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
```

`FakeBridge.select(source)`: `self.selected = source; return {"selected": 1 if source else 0}`.

- [ ] **Step 2:** `.venv\Scripts\python -m pytest tests/test_demo_server.py -k select -q` → 3 FAIL (404/없는 경로).
- [ ] **Step 3:** 서버 분기 구현(JSON 파싱 실패·형식 오류 400, `_call_bridge(app.fusion.select, source)`), `FusionBridge.select`/`_select` 구현 (`ui = self.app.userInterface; ui.activeSelections.clear(); ui.activeSelections.add(ent)`; 예외는 잡지 말고 `_call_bridge`가 500으로).
- [ ] **Step 4:** 같은 명령 → PASS, 그리고 `tests/test_no_fusion_import.py` PASS.
- [ ] **Step 5:** 커밋 `feat(fusion): 파트 원본을 Fusion에서 선택하는 /api/fusion/select`

### Task 2: 화면 — 확대·축소·이동

**Files:**
- Modify: `demo/index.html` (CSS `.canvas-wrap`, 캔버스 영역 HTML 341–344행 근처, `draw()`, `drawPreview()`, 탭/결과 갱신)

**Interfaces:**
- Produces: `let view = {k: 1, dx: 0, dy: 0}` — 맞춤 보기 위에 덧씌우는 변환. 화면점 = `k * 맞춤점 + (dx, dy)`.
- Produces: `function resetView()` (view 초기화 + `draw()`), `function toScreen([x, y]) -> [x, y]`(맞춤 좌표 → 화면), `function fromScreen([x, y]) -> [x, y]`(역변환).
- `draw()`/`drawPreview()`는 지금 계산하는 맞춤 좌표(`tx`) 뒤에 `toScreen`을 적용. 라벨 표시 조건 `scale * 20 > 14`는 `scale * view.k * 20 > 14`로.

- [ ] **Step 1:** 캔버스 오른쪽 아래에 `＋` `−` `맞춤` 버튼(`#zoom-in`, `#zoom-out`, `#zoom-fit`, 작은 반투명 막대).
- [ ] **Step 2:** 휠 — 마우스 위치 고정 확대, 한 칸 ×1.2, 배율 범위 1–40 (1보다 작게 줄이지 않음). `＋`/`−`는 캔버스 가운데 기준 같은 비율. `맞춤`·더블클릭 → `resetView()`.
- [ ] **Step 3:** 끌기 — `mousedown`→`mousemove`로 `dx, dy` 이동, 커서 `grab`/`grabbing`. 움직인 거리 4px 이상이면 이어지는 click을 무시하는 플래그(Task 3이 사용: `let dragMoved = false`).
- [ ] **Step 4:** 탭 바꿈(`renderTabs` 버튼 onclick), 결과 기록 선택, 새 실행 시작 시 `resetView()`. 창 크기 바뀜은 view 유지.
- [ ] **Step 5:** 브라우저 확인 — `demo\run.bat` 또는 미리보기 서버, 샘플 DXF 추가 → 미리보기·결과 탭에서 휠/끌기/더블클릭/버튼, 확대 시 작은 파트 라벨 표시. 콘솔 오류 없음.
- [ ] **Step 6:** 커밋 `feat(화면): 미리보기·결과 확대·축소·이동`

### Task 3: 화면 — 파트 클릭 강조 + Fusion 선택

**Files:**
- Modify: `demo/index.html` (`drawPreview()`의 `previewHits`, `draw()`, `renderParts()`, 캔버스 아래 정보 줄, 키 이벤트)

**Interfaces:**
- Consumes: Task 2 `fromScreen`, `dragMoved`; Task 1 `POST /api/fusion/select`.
- Produces: `let picked = null` — `{part: 파트 id, instance: 번호|null}`. 미리보기에서는 `instance: null`.
- Produces: `function pickAt(x, y) -> {part, instance}|null` — 화면 좌표. 미리보기는 `previewHits`(이제 화면 좌표 다각형 `rings` 포함), 결과는 현재 원판 배치를 변환한 다각형. 판정: 외곽 안 && 모든 구멍 밖(짝홀 규칙). 여럿이면 넓이 가장 작은 것.
- Produces: `function setPicked(p)` — `picked` 갱신, `renderParts()`, 정보 줄 갱신, `draw()`, Fusion이면 선택 요청.

- [ ] **Step 1:** 그리기 — `picked`가 있으면 해당 파트(결과에서는 같은 `part_id` 모든 인스턴스) 굵은 테두리(`--accent`, 3px), 클릭한 인스턴스는 더 진하게; 나머지 채우기 `globalAlpha 0.35`.
- [ ] **Step 2:** 정보 줄 `#pick-info`(캔버스 아래, 비면 숨김):
  - 미리보기: `Body1 · 100 × 50 mm · 관통 구멍 2 · 수량 3`
  - 결과: `Body1#2 · 100 × 50 mm · 위치 x 120.0, y 35.0 mm · 회전 180° · 원판 S1-1 · 같은 파트 3개`
  - Fusion 파트면 끝에 ` · Fusion에서 선택됨`, 못 찾으면 ` · Fusion에서 원본을 찾지 못했습니다`.
- [ ] **Step 3:** 파트 표 — `picked.part`와 같은 id의 줄에 `class="picked"`(연한 강조 배경), 그 줄 이름 칸 클릭으로도 `setPicked({part, instance: null})`.
- [ ] **Step 4:** 클릭(`dragMoved`면 무시) → `pickAt` → `setPicked`. 빈 곳 클릭·Esc → `setPicked(null)`. 파트가 사라지거나(`renderParts` 때 id 없음) 결과가 바뀌어 인스턴스가 없으면 `picked = null`.
- [ ] **Step 5:** Fusion 선택 — `fusionMode`(기존 감지값, `detectFusion()`)일 때만 `POST /api/fusion/select` `{source: part.source ?? null}`, 해제 시 `{source: null}`. DXF/SVG 파트(`source` 없음 또는 kind가 fusion/sketch 아님)는 `{source: null}`. 실패는 정보 줄 안내만, 배너 없음.
- [ ] **Step 6:** 브라우저 확인 — 미리보기·결과에서 클릭/빈 곳/Esc, 확대 후 클릭, 끌기 뒤 선택 유지, 구멍 안 작은 파트 클릭(샘플 `bracket.dxf` + 작은 사각형), 파트 삭제 후 오류 없음.
- [ ] **Step 7:** 커밋 `feat(화면): 파트 클릭 강조, Fusion 원본 선택`

### Task 4: 마무리 — 버전·문서·설치

**Files:**
- Modify: `fusion_addin/NestKit.manifest` (`version` → `0.1.25`), `README.md` (제목 버전, "결과 확인"에 한 줄: 파트 클릭 강조·Fusion 선택, 휠 확대·끌기 이동)

- [ ] **Step 1:** 버전·README 수정.
- [ ] **Step 2:** `.venv\Scripts\python -m pytest -q` → 전부 PASS.
- [ ] **Step 3:** `.venv\Scripts\python tools\build_addin.py --install` → 사용자에게 Fusion 수동 확인 요청: 루트 바디·컴포넌트 안 바디 클릭 시 Fusion 선택.
- [ ] **Step 4:** 커밋 `feat: 파트 클릭 강조·확대/축소 (v0.1.25)`, `main`에 반영 후 `git push`.

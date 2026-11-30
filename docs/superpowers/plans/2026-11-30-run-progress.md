# 계산 진행 막대 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 계산 단계·진행률을 엔진에서 화면까지 전달해 진행 막대로 보이고, 첫 배치는 시간 제한과 무관하게 끝까지 마친다.

**Architecture:** `nest(..., stage_cb)`가 단계 사전을 내고, 작업 프로세스가 `stage` 줄로 부모에 보낸다. `SubprocessEngine.stage`에 마지막 단계를 두고, 서버 `_monitor`가 `self.progress`로 옮겨 `/api/status`에 싣는다. 화면은 `status.progress`로 막대를 그린다.

**Tech Stack:** Python 3.11+ (엔진·서버), 순수 JS (화면).

**Spec:** `docs/superpowers/specs/2026-11-30-run-progress-design.md`

## Global Constraints

- 화면 문구·주석은 한국어. `nestengine`은 `adsk` import 금지. 모든 배치 결과는 `check_result` 통과.
- 단계 사전 모양: `{"stage": "prepare"|"place"|"optimize", "done": int, "total": int}` (optimize는 `done`=세대, `total`=0).
- 버전 `0.1.29`.

## Review Focus

1. [중지]는 첫 배치 중에도 2초 안에 반영 — 기존 `test_stop_latency_large_quantity` 유지.
2. 배열 시간이 아주 짧아도(0.01초) 모든 파트가 배치된다(공간이 있으면) — Task 1 테스트.
3. 오래된 작업 프로세스(stage 줄을 모름)·`EngineProcess`에도 서버가 깨지지 않음 — `getattr(proc, "stage", None)`.
4. 새 실행을 시작하면 이전 진행 정보가 남지 않는다 — Task 2 서버 테스트.
5. 진행 막대가 끝난 뒤(done/error/stopped) 사라진다 — 브라우저 확인.

---

### Task 1: 엔진 — 단계 알림, 첫 배치 끝까지

**Files:** Modify `nestengine/engine.py` (`nest`), `nestengine/placement.py` (`place_all`). Test `tests/test_engine.py`.

**Interfaces:** Produces `nest(data, progress_cb=None, should_stop=None, stage_cb=None)`; `place_all(..., should_stop=None, on_placed=None)` — `on_placed(done: int, total: int)` 인스턴스마다.

- [ ] Step 1: 실패하는 테스트
  - `test_stage_cb_reports_prepare_place_optimize`: DATA로 `nest(data, stage_cb=seen.append)` → `prepare` 마지막 `done == total == 파트 종류 수`, `place` 마지막 `done == total == 인스턴스 수`, `optimize`가 한 번 이상.
  - `test_baseline_finishes_even_if_time_limit_is_tiny`: DATA, `time_limit_s=0.01` → `unplaced == []`, `check_result == []`.
- [ ] Step 2: `pytest tests/test_engine.py -k "stage_cb or tiny" -q` → 2 FAIL.
- [ ] Step 3: 구현 — prepare 루프에서 `stage_cb`, 기준선 `place_all(..., should_stop=user_stop, on_placed=...)`, GA 시작 전 `optimize` 한 번 + 세대마다.
- [ ] Step 4: `pytest tests/test_engine.py -q` → 전부 PASS.
- [ ] Step 5: 커밋 `feat(엔진): 계산 단계 알림, 첫 배치는 시간 제한과 무관하게 끝까지`

### Task 2: 작업 프로세스·서버 — 진행 전달

**Files:** Modify `nestengine/worker.py`, `demo/server.py`. Test `tests/test_worker.py`, `tests/test_demo_server.py`.

**Interfaces:** Consumes Task 1 `stage_cb`. Produces `SubprocessEngine.stage: dict | None`; `/api/status` 키 `progress: dict | None` (실행 시작 때 None으로).

- [ ] Step 1: 실패하는 테스트
  - `test_worker_reports_stage`: `SubprocessEngine` 실행 후 끝날 때까지 `poll` → `eng.stage["stage"] in {"place","optimize"}`.
  - `test_status_has_progress`: 실행 시작 → 끝날 때까지 `/api/status` 중 한 번 이상 `progress`가 dict, 키 `stage`.
- [ ] Step 2: 두 테스트 FAIL 확인.
- [ ] Step 3: 구현 — 자식 `stage_cb=lambda d: emit({"type": "stage", **d})`, 부모 `_drain`에서 `self.stage` 갱신. 서버 `start`에서 `self.progress=None`, `_monitor`에서 `getattr(proc, "stage", None)`.
- [ ] Step 4: `pytest tests/test_worker.py tests/test_demo_server.py -q` PASS.
- [ ] Step 5: 커밋 `feat: 계산 진행 단계를 화면까지 전달`

### Task 3: 화면 — 진행 막대, 미배치 사유 한글

**Files:** Modify `demo/index.html`.

- [ ] Step 1: `#run-progress` (canvas-wrap 안) — 상태 `running`일 때만. 첫 결과 전 가운데 큰 상자, 뒤에는 아래 얇은 막대. 문구: `형상 준비 중 · 파트 n / N`, `첫 배치 중 · 파트 n / N`, `더 좋은 배치 찾는 중 · 남은 시간 약 s초`(경과/배열 시간, 넘으면 "마무리 중"). 회전 12가지 이상 파트가 있으면 안내 줄.
- [ ] Step 2: 미배치 사유 사전 `{no_space: "공간 부족", stopped: "중지해서 배치 안 함"}`.
- [ ] Step 3: 브라우저 확인 — 긴 작업(곡선 많은 파트·72 회전)으로 단계가 바뀌고 끝나면 사라짐, 콘솔 오류 없음.
- [ ] Step 4: 버전 0.1.29, README 한 줄, 전체 테스트, 커밋·설치(Fusion에서 NestKit 다시 실행)·push.

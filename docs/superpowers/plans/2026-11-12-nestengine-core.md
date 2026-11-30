# 네스팅 엔진 코어 (M1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fusion 무의존 순수 Python 네스팅 엔진(`nestengine` 패키지) — NFP + 유전 알고리즘으로 파트 ~50개를 60초 내 배치하고, 모든 결과가 기하 검증 체커를 통과한다.

**Architecture:** JSON 데이터 계약(명세서 §6)으로만 입출력하는 독립 패키지. geometry/offset → NFP(캐시) → 좌하단 휴리스틱 배치 → GA(순서·회전 최적화) → engine 오케스트레이션. 독립적인 성질 검증 체커가 모든 결과를 재검증한다.

**Tech Stack:** Python ≥3.11, pyclipper(폴리곤 불리언·오프셋·Minkowski), pytest.

**Spec:** `docs/superpowers/specs/2026-11-12-fusion-nesting-addin-design.md` (이 계획은 M1 = 엔진 층만. M2 Fusion 연동, M3 UI, M4 패키징은 별도 계획)

## Global Constraints

- Python ≥ 3.11. 런타임 의존성은 `pyclipper`뿐. dev 의존성은 `pytest`.
- `nestengine`는 `adsk` 등 Fusion 모듈을 절대 import하지 않는다.
- 단위는 전역 mm, float 좌표. clipper 연산은 `SCALE = 1000` (정밀도 0.001mm) 정수 변환.
- 링 방향: 외곽 CCW, 구멍 CW로 정규화. `signed_area`는 CCW 양수.
- 회전: 반시계 방향(deg), 파트 로컬 원점 `(0,0)` 기준. 배치 좌표 `(x, y)` = 파트 로컬 원점의 시트 좌표. 시트 원점은 좌하단.
- `effective_gap = tool_diameter + extra_gap`. 배치된 파트 원본 형상 간 최소 거리 ≥ `effective_gap` − 허용오차 0.01mm.
- 배치 계산은 외곽을 `effective_gap/2` 팽창, 구멍을 `effective_gap/2` 수축한 형상으로 수행. 시트 `margin`은 팽창 형상 기준으로 적용(보수적: 실제 파트-가장자리 거리 ≥ margin).
- 입출력 JSON 스키마는 명세서 §6이 유일한 계약이고 `io_json.py`가 단일 검증 지점이다.
- 모든 테스트 실행: `.venv\Scripts\python -m pytest -q` (Windows 기준; 커밋 전 전체 통과).

## Review Focus

명세가 암시하지만 기본 테스트가 놓치기 쉬운 실패 모드. 각 항목의 테스트를 소유 태스크에 추가했다:

1. 시트 가용 영역과 정확히 같은 크기의 파트 — IFP가 단일 점으로 퇴화해도 배치되어야 한다 → Task 5 `test_ifp_exact_fit`.
2. 회전 금지 파트(`rotations=[0]`)가 회전되어 배치되는 일이 없어야 한다 → Task 6 `test_rotation_forbidden_unplaced`, Task 8 `test_ga_respects_allowed_rotations`.
3. `quantity > 1` 복제 인스턴스끼리의 겹침·간격 위반 → Task 7 `test_quantity_instances_no_overlap`.
4. 자기교차·면적 0 폴리곤 입력은 배치 전에 명확한 오류로 거부 → Task 3 `test_validate_self_intersection`, `test_validate_zero_area`.
5. 중지 요청 후 2초 내 "현재까지의 최량 결과" 반환 (FR-3.6) → Task 9 `test_stop_returns_best_within_2s`.

## 파일 구조

```
pyproject.toml
nestengine/
  __init__.py      # 공개 API 재수출: nest, NestInputError
  model.py         # dataclass: Part, Sheet, Config, Placement, Unplaced, NestResult
  geometry.py      # 순수 기하 (pyclipper 무의존)
  clipper_util.py  # SCALE, 변환, union/difference/intersection/minkowski_sum
  offset.py        # inflate, PreparedPart, prepare_part
  io_json.py       # validate_input, parse_input, result_to_dict
  checker.py       # check_result — 독립 기하 재검증 (nfp/placement를 쓰지 않음)
  nfp.py           # nfp, ifp_rect, ifp_ring, NfpCache
  placement.py     # place_all — 좌하단 배치, 복수 시트, 구멍 안 배치
  ga.py            # run_ga
  engine.py        # nest 오케스트레이션, EngineProcess
tests/
  test_geometry.py test_clipper_offset.py test_io_json.py test_checker.py
  test_nfp.py test_placement.py test_placement_multi.py test_ga.py test_engine.py
  test_no_fusion_import.py
bench/
  partsets.py      # make_set(n, seed) → (parts, sheets, config)
  run_bench.py     # 수율/시간 표 출력 + bench/results.md 기록
```

---

### Task 1: 스캐폴딩 + model + geometry

**Files:**
- Create: `pyproject.toml`, `nestengine/__init__.py`, `nestengine/model.py`, `nestengine/geometry.py`
- Test: `tests/test_geometry.py`, `tests/test_no_fusion_import.py`

**Interfaces:**
- Produces (model.py — 이후 전 태스크가 사용):
  ```python
  Point = tuple[float, float]; Ring = list[Point]
  @dataclass(frozen=True) class Part:  id: str; outer: Ring; holes: tuple[Ring, ...] = ();
                                       quantity: int = 1; rotations: tuple[float, ...] = (0.0,)
  @dataclass(frozen=True) class Sheet: id: str; width: float; height: float; count: int = 1; margin: float = 0.0
  @dataclass(frozen=True) class Config: tool_diameter: float; extra_gap: float = 0.0;
      curve_tolerance: float = 0.1; time_limit_s: float = 60.0;
      population: int = 30; mutation_rate: float = 0.1; seed: int | None = None
      # property: effective_gap = tool_diameter + extra_gap
  @dataclass class Placement: part_id: str; instance: int; sheet_id: str; sheet_index: int;
                              x: float; y: float; rotation: float
  @dataclass class Unplaced:  part_id: str; instance: int; reason: str
  @dataclass class NestResult: generation: int; utilization: float;
                               placements: list[Placement]; unplaced: list[Unplaced]
  ```
- Produces (geometry.py):
  ```python
  signed_area(ring: Ring) -> float          # CCW 양수
  ensure_ccw(ring) -> Ring; ensure_cw(ring) -> Ring
  bbox(ring) -> tuple[float, float, float, float]   # (minx, miny, maxx, maxy)
  translate(ring, dx: float, dy: float) -> Ring
  rotate_deg(ring, angle: float) -> Ring    # 원점 기준 CCW
  simplify(ring, tol: float) -> Ring        # RDP, 닫힌 링 유지
  point_in_ring(pt: Point, ring: Ring) -> bool   # 경계 포함 True
  ```

- [ ] **Step 1: 프로젝트 스캐폴딩**

`pyproject.toml`: name `nestengine`, `requires-python = ">=3.11"`, `dependencies = ["pyclipper"]`, `[project.optional-dependencies] dev = ["pytest"]`. 생성 후:

```
py -3 -m venv .venv
.venv\Scripts\python -m pip install -e .[dev]
```

- [ ] **Step 2: 실패하는 테스트 작성** (`tests/test_geometry.py`)

```python
SQ = [(0.0,0.0),(4.0,0.0),(4.0,3.0),(0.0,3.0)]
def test_signed_area_ccw_positive(): assert signed_area(SQ) == 12.0
def test_signed_area_cw_negative():  assert signed_area(list(reversed(SQ))) == -12.0
def test_ensure_ccw():               assert signed_area(ensure_ccw(list(reversed(SQ)))) > 0
def test_bbox():                     assert bbox(SQ) == (0.0, 0.0, 4.0, 3.0)
def test_translate():                assert translate(SQ, 1, 2)[2] == (5.0, 5.0)
def test_rotate_90():
    (x, y), = rotate_deg([(1.0, 0.0)], 90.0); assert abs(x) < 1e-9 and abs(y-1) < 1e-9
def test_simplify_collinear():
    ring = [(0,0),(2,0),(4,0),(4,4),(0,4)]
    assert simplify(ring, 0.01) == [(0,0),(4,0),(4,4),(0,4)]
def test_point_in_ring():
    assert point_in_ring((2,1.5), SQ) and not point_in_ring((5,1), SQ)
    assert point_in_ring((4,1.5), SQ)   # 경계 포함
```

`tests/test_no_fusion_import.py`: `nestengine/` 전체 `.py` 소스를 읽어 `"import adsk"`/`"from adsk"` 문자열이 없음을 assert.

- [ ] **Step 3: 실패 확인** — `.venv\Scripts\python -m pytest -q` → ImportError로 FAIL
- [ ] **Step 4: `model.py`, `geometry.py` 구현** — 시그니처는 Interfaces대로. RDP와 ray-casting은 표준 구현.
- [ ] **Step 5: 통과 확인** — 전체 PASS
- [ ] **Step 6: Commit** — `feat(engine): 프로젝트 스캐폴딩 + model/geometry`

### Task 2: clipper_util + offset

**Files:**
- Create: `nestengine/clipper_util.py`, `nestengine/offset.py`
- Test: `tests/test_clipper_offset.py`

**Interfaces:**
- Consumes: `geometry.signed_area/ensure_ccw/bbox`, `model.Part`
- Produces:
  ```python
  # clipper_util.py
  SCALE = 1000
  to_clip(ring: Ring) -> list[tuple[int,int]]; from_clip(path) -> Ring
  union(rings: list[Ring]) -> list[Ring]
  difference(subject: list[Ring], clip: list[Ring]) -> list[Ring]
  intersection(a: list[Ring], b: list[Ring]) -> list[Ring]
  minkowski_sum(pattern: Ring, path: Ring) -> list[Ring]
  area_of(rings: list[Ring]) -> float        # signed 합 (구멍 음수)
  # offset.py
  inflate(rings: list[Ring], delta: float) -> list[Ring]   # delta<0 수축, JT_MITER
  @dataclass class PreparedPart:
      part: Part; comp_outer: Ring; comp_holes: tuple[Ring, ...]; area: float  # area = 원본 외곽 면적
  prepare_part(part: Part, half_gap: float) -> PreparedPart
  ```

- [ ] **Step 1: 실패하는 테스트 작성**

```python
A = [(0,0),(4,0),(4,4),(0,4)]; B = [(2,0),(6,0),(6,4),(2,4)]
def test_union_area():        assert abs(area_of(union([A, B])) - 24.0) < 1e-6
def test_difference_hole():   # 10x10 − 중앙 4x4 → 순면적 84
    outer = [(0,0),(10,0),(10,10),(0,10)]; inner = [(3,3),(7,3),(7,7),(3,7)]
    assert abs(area_of(difference([outer], [inner])) - 84.0) < 1e-6
def test_inflate_grow():      assert bbox(inflate([A], 1.0)[0]) == approx((-1,-1,5,5))
def test_inflate_shrink():    assert abs(area_of(inflate([A], -1.0)) - 4.0) < 1e-6
def test_prepare_part():      # 10x10 외곽 + 중앙 6x6 구멍, half_gap=1
    p = Part(id="p", outer=[(0,0),(10,0),(10,10),(0,10)], holes=([(2,2),(2,8),(8,8),(8,2)],))
    pp = prepare_part(p, 1.0)
    assert bbox(pp.comp_outer) == approx((-1,-1,11,11))
    assert bbox(pp.comp_holes[0]) == approx((3,3,7,7)) and pp.area == 100.0
def test_prepare_part_hole_vanishes():  # 1x1 구멍은 half_gap=1 수축으로 소멸 → comp_holes == ()
```

- [ ] **Step 2: 실패 확인** → FAIL
- [ ] **Step 3: 구현** — pyclipper `Pyclipper`(불리언), `PyclipperOffset`(JT_MITER, ET_CLOSEDPOLYGON). `prepare_part`는 팽창 결과 중 최대 면적 링을 `comp_outer`로 채택.
- [ ] **Step 4: 통과 확인** / **Step 5: Commit** — `feat(engine): clipper 래퍼 + 가공여유 오프셋`

### Task 3: io_json — 데이터 계약

**Files:**
- Create: `nestengine/io_json.py`
- Test: `tests/test_io_json.py`

**Interfaces:**
- Consumes: `model.*`, `geometry.signed_area`
- Produces:
  ```python
  class NestInputError(ValueError):   # .errors: list[str]
  validate_input(data: dict) -> list[str]        # 빈 리스트면 유효
  parse_input(data: dict) -> tuple[list[Part], list[Sheet], Config]  # 유효하지 않으면 NestInputError
  result_to_dict(r: NestResult) -> dict          # 명세서 §6 출력 스키마
  ```

- [ ] **Step 1: 실패하는 테스트 작성** — 명세서 §6 입력 예시를 `VALID` 픽스처로 두고:

```python
def test_valid_input_parses():        # parts/sheets/config 개수·기본값(extra_gap=0, time_limit_s=60) 확인
def test_missing_parts():             assert any("parts" in e for e in validate_input({}))
def test_quantity_zero():             # quantity 0 → 오류 문구에 part id 포함
def test_sheet_nonpositive():        # width 0 → 오류
def test_rotations_empty():           # rotations [] → 오류
def test_validate_zero_area():        # 면적 0 외곽 → 오류 (Review Focus 4)
def test_validate_self_intersection():# 나비넥타이 [(0,0),(4,4),(4,0),(0,4)] → 오류 (Review Focus 4)
def test_outer_normalized_ccw():      # CW로 넣어도 Part.outer는 CCW, holes는 CW
def test_result_roundtrip():          # result_to_dict 키: generation/utilization/placements/unplaced
```

- [ ] **Step 2: 실패 확인** / **Step 3: 구현** — 자기교차는 비인접 변 쌍 O(n²) 교차 검사.
- [ ] **Step 4: 통과 확인** / **Step 5: Commit** — `feat(engine): JSON 데이터 계약 검증·파싱`

### Task 4: checker — 성질 검증 체커

**Files:**
- Create: `nestengine/checker.py`
- Test: `tests/test_checker.py`

**Interfaces:**
- Consumes: `io_json.parse_input`, `clipper_util.intersection/area_of`, `offset.inflate`, `geometry.*`
- Produces: `check_result(data: dict, result: dict) -> list[str]` — 위반 없으면 `[]`. 위반 문자열은 `"overlap:"`, `"out_of_sheet:"`, `"gap:"`, `"hole:"` 접두사 + 관련 part_id/instance.
- 구현 제약: `nfp.py`/`placement.py`를 import하지 않는다(독립 재검증). 허용오차 0.01mm — 간격 검사는 각 파트 원본 외곽을 `(effective_gap − 0.01)/2` 팽창해 쌍별 `intersection` 면적 > 0이면 위반. 시트 검사는 margin 사각형 내부 포함. 구멍 안 파트는 원본 구멍 링 내부 포함 + 그 구멍 내 다른 파트와의 간격.

- [ ] **Step 1: 실패하는 테스트 작성** — 손으로 만든 결과 dict로:

```python
def test_clean_result_passes():       # 100x100 시트, 40x40 두 개를 (0,0),(50,0), gap 6 → []
def test_overlap_detected():          # 같은 두 파트를 (0,0),(30,0) → "overlap" 포함
def test_gap_violation_detected():    # (0,0),(42,0) gap 6 → "gap" 포함 (간격 2mm < 6mm)
def test_out_of_sheet_detected():     # x=80에 40x40 → "out_of_sheet"
def test_margin_violation_detected(): # margin 10, (2,2) 배치 → "out_of_sheet"
def test_hole_part_ok_and_violation():# 구멍 50x50 안 20x20 → []; 구멍 경계 걸침 → "hole"
def test_rotation_applied():          # 20x80 파트 rotation 90으로 시트 80x30에 배치 → [] (회전 반영 검증)
```

- [ ] **Step 2: 실패 확인** / **Step 3: 구현** / **Step 4: 통과 확인**
- [ ] **Step 5: Commit** — `feat(engine): 배치 결과 성질 검증 체커`

### Task 5: nfp — NFP/IFP + 캐시

**Files:**
- Create: `nestengine/nfp.py`
- Test: `tests/test_nfp.py`

**Interfaces:**
- Consumes: `clipper_util.minkowski_sum/union/difference/intersection`, `geometry.*`
- Produces:
  ```python
  nfp(fixed: Ring, moving: Ring) -> list[Ring]
  # moving 로컬 원점이 올 수 '없는' 영역의 경계. Minkowski: fixed ⊕ (−moving)
  ifp_rect(width: float, height: float, inset: float, moving: Ring) -> Ring | None
  # 원점 허용 사각형 [inset−minx, width−inset−maxx]×[inset−miny, height−inset−maxy]; 퇴화(점/선) 포함, 음수면 None
  ifp_ring(container: Ring, moving: Ring) -> list[Ring]   # moving이 container 내부에 완전히 들어가는 원점 영역
  class NfpCache:
      def get(self, key: tuple, compute: Callable[[], list[Ring]]) -> list[Ring]
      # key 예: ("nfp", a_id, a_rot, b_id, b_rot) / ("ifp", sheet_id, b_id, b_rot)
      hits: int; misses: int
  ```
- `ifp_ring` 구현 제안(한 줄): SVGNest의 inside-NFP 방식 — `minkowski`로 외곽 NFP를 구한 뒤 container 내부에 있는 링만 취하거나, erosion(여집합 팽창의 여집합)으로 계산. 테스트가 행동을 고정한다.

- [ ] **Step 1: 실패하는 테스트 작성**

```python
FIX = [(0,0),(4,0),(4,4),(0,4)]; MOV = [(0,0),(2,0),(2,2),(0,2)]
def test_nfp_squares_bbox():   assert bbox(nfp(FIX, MOV)[0]) == approx((-2,-2,4,4))
def test_nfp_touching_not_overlapping():
    # NFP 경계 꼭짓점 4곳에 moving을 놓으면 교차 면적 ≈ 0 (< 1e-3)
def test_ifp_rect_basic():     assert bbox(ifp_rect(100,100,0,MOV)) == approx((0,0,98,98))
def test_ifp_rect_with_inset():assert bbox(ifp_rect(100,100,10,MOV)) == approx((10,10,88,88))
def test_ifp_exact_fit():      # moving 100x100, 시트 100x100 → 단일 점 (0,0) 퇴화 링 반환, None 아님 (Review Focus 1)
def test_ifp_too_big_none():   assert ifp_rect(100,100,0,[(0,0),(101,0),(101,10),(0,10)]) is None
def test_ifp_ring_square():    # container 100각형 사각형, moving 20각 → 영역 bbox ≈ (0,0,80,80)
def test_cache_compute_once(): # 같은 key 두 번 get → compute 1회, hits==1
```

- [ ] **Step 2: 실패 확인** / **Step 3: 구현** / **Step 4: 통과 확인**
- [ ] **Step 5: Commit** — `feat(engine): NFP/IFP 계산 + 캐시`

### Task 6: placement — 단일 시트 좌하단 배치

**Files:**
- Create: `nestengine/placement.py`
- Test: `tests/test_placement.py`

**Interfaces:**
- Consumes: `offset.PreparedPart`, `nfp.*`, `clipper_util.*`, `model.*`
- Produces:
  ```python
  @dataclass class PlacementOutcome:
      placements: list[Placement]; unplaced: list[Unplaced]
      utilization: float             # Σ파트 원본면적 / Σ사용된 시트 전체면적
      fitness: tuple                 # (len(unplaced), 사용 시트 면적 합, 마지막 시트 사용 폭)
  place_all(preps: list[PreparedPart], order: list[int], rotations: list[float],
            sheets: list[Sheet], config: Config, cache: NfpCache) -> PlacementOutcome
  # preps[i]와 rotations[i]는 '인스턴스' 단위(quantity 전개 후). order는 preps 인덱스 순열.
  ```
- 배치 규칙: 각 인스턴스에 대해 후보 영역 = `ifp_rect(시트, 팽창외곽)` ∖ ⋃`nfp(이미 배치된 팽창외곽, 팽창외곽)`. 후보 폴리곤 꼭짓점 중 `(y, x)` 최소점 선택(좌하단). 이번 태스크는 시트 1장·구멍 배치 없음(다음 태스크).

- [ ] **Step 1: 실패하는 테스트 작성**

```python
def test_four_squares_fill_sheet():
    # 50x50 네 개, 시트 100x100, gap 0 → 전부 배치, utilization == approx(1.0), check_result == []
def test_bottom_left_first():         # 첫 파트는 (margin 보정 포함) 최소 (y,x) 위치
def test_no_space_unplaced():         # 60x60 세 개, 시트 100x100 → 1개만 배치, unplaced 2개 reason "no_space"
def test_rotation_places_tall_part(): # 시트 100x30, 파트 20x80, rotations (0,90) → rotation 90으로 배치
def test_rotation_forbidden_unplaced():# 같은 조건 rotations (0,) → unplaced (Review Focus 2)
def test_gap_respected():             # gap 6으로 두 개 배치 → check_result == []
```

- [ ] **Step 2: 실패 확인** / **Step 3: 구현** — 회전 선택은 허용 회전각별 후보 최저 `(y,x)` 비교로 최저점 채택.
- [ ] **Step 4: 통과 확인** / **Step 5: Commit** — `feat(engine): 좌하단 단일 시트 배치`

### Task 7: placement 확장 — 복수 시트 + 구멍 안 배치

**Files:**
- Modify: `nestengine/placement.py`
- Test: `tests/test_placement_multi.py`

**Interfaces:**
- Consumes/Produces: Task 6과 동일 시그니처 유지(동작 확장). 시트 전개: `sheets`의 각 종류를 `count`만큼 (면적 오름차순 → 작은 시트 우선) 순서로 연다. 구멍 배치: 배치된 각 파트의 `comp_holes`마다 후보 영역 = `ifp_ring(구멍, 팽창외곽)` ∖ 그 구멍 안 기배치 파트 NFP — 시트 평면 영역보다 구멍 영역을 우선 시도.

- [ ] **Step 1: 실패하는 테스트 작성**

```python
def test_overflow_to_second_sheet():  # 60x60 세 개, 100x100 count=2 → sheet_index 0,0 아님: 1개씩? → 배치 2개 시트에 나뉨, unplaced 1
def test_small_sheet_preferred():     # 50x50 한 개, 시트 [200x200, 60x60] → 60x60에 배치 (fitness 시트면적 최소)
def test_hole_nesting():              # 100x100+중앙 50x50 구멍 파트, 20x20 파트, 시트 120x120, gap 4
    # → 작은 파트 bbox가 구멍 bbox 내부, check_result == []
def test_quantity_instances_no_overlap():
    # 30x30 quantity=3 전개 인스턴스, gap 6 → 전부 배치되고 check_result == [] (Review Focus 3)
def test_unplaced_when_stock_exhausted():  # 시트 재고 1장에 과다 투입 → unplaced reason "no_space"
```

- [ ] **Step 2: 실패 확인** / **Step 3: 구현** / **Step 4: 통과 확인**
- [ ] **Step 5: Commit** — `feat(engine): 복수 시트 + 구멍 안 배치`

### Task 8: ga — 유전 알고리즘

**Files:**
- Create: `nestengine/ga.py`
- Test: `tests/test_ga.py`

**Interfaces:**
- Consumes: `placement.PlacementOutcome` (평가 함수를 통해 간접 사용)
- Produces:
  ```python
  run_ga(n_instances: int,
         allowed_rotations: list[tuple[float, ...]],   # 인스턴스별 허용 회전각
         evaluate: Callable[[list[int], list[float]], PlacementOutcome],
         config: Config,
         on_generation: Callable[[int, PlacementOutcome], None] | None = None,
         should_stop: Callable[[], bool] | None = None,
         deadline: float | None = None) -> tuple[int, PlacementOutcome]   # (세대 수, 최량)
  ```
- 설계: 유전자 = (order 순열, 인스턴스별 회전각). 초기 개체군 = 면적 내림차순 1개 + 랜덤. 선택 = 토너먼트(k=3), 교차 = 순서 교차(OX), 변이 = swap + 회전 재추출 (`mutation_rate`). 엘리트 2. fitness = `PlacementOutcome.fitness` 튜플 비교. `config.seed`로 `random.Random` 시드 고정.

- [ ] **Step 1: 실패하는 테스트 작성** — evaluate는 가짜(결정적) 함수로 placement 무의존 테스트:

```python
def test_deterministic_with_seed():     # 같은 seed 두 번 → 동일 최량 order/fitness
def test_fitness_never_worsens():       # on_generation으로 수집한 best fitness가 단조 비증가
def test_ga_respects_allowed_rotations():# allowed (0,)인 인스턴스의 회전각은 항상 0 (Review Focus 2)
def test_should_stop_halts():           # 3세대째 True 반환 → 세대 수 ≤ 3
def test_on_generation_called():        # 세대마다 호출, 세대번호 1부터 증가
```

- [ ] **Step 2: 실패 확인** / **Step 3: 구현** / **Step 4: 통과 확인**
- [ ] **Step 5: Commit** — `feat(engine): 유전 알고리즘 최적화 루프`

### Task 9: engine — 오케스트레이션 + 프로세스 분리

**Files:**
- Create: `nestengine/engine.py`; Modify: `nestengine/__init__.py` (`nest`, `NestInputError`, `EngineProcess` 재수출)
- Test: `tests/test_engine.py`

**Interfaces:**
- Consumes: 전 모듈
- Produces:
  ```python
  nest(data: dict, progress_cb: Callable[[dict], None] | None = None,
       should_stop: Callable[[], bool] | None = None) -> dict
  # 1) validate(실패 시 NestInputError)  2) 실행 전 검증: 모든 시트에 안 들어가는 파트 → NestInputError("too_big:<id>")
  # 3) quantity 전개 → prepare → GA (deadline = time_limit_s)  4) result_to_dict
  # progress_cb는 세대마다 출력 스키마 dict 수신
  class EngineProcess:           # multiprocessing(spawn) 래퍼 — M2에서 애드인이 사용
      def start(self, data: dict) -> None
      def poll(self) -> dict | None          # 새 진행 결과 또는 None
      def stop(self) -> dict                 # 중지 요청 → 최종(최량) 결과, ≤2s
      def is_alive(self) -> bool
  ```

- [ ] **Step 1: 실패하는 테스트 작성**

```python
def test_nest_end_to_end():        # 사각형 6종 quantity 혼합(인스턴스 ~10), 시트 1종, gap 6, time_limit 10
    # → check_result == [], utilization > 0, unplaced == []
def test_invalid_input_raises():   # 빈 dict → NestInputError, .errors 비어있지 않음
def test_too_big_part_rejected():  # 300x300 파트, 시트 100x100 → NestInputError "too_big" 포함
def test_time_limit_respected():   # time_limit_s=2 → 벽시계 4초 내 반환
def test_progress_cb_schema():     # 수신 dict에 generation/utilization/placements 키
def test_stop_returns_best_within_2s():  # 스레드로 0.5s 후 should_stop=True → 반환까지 ≤2s, 결과는 체커 통과 (Review Focus 5)
def test_engine_process_roundtrip():     # EngineProcess.start → poll로 진행 수신 → stop ≤2s, 최종 결과 체커 통과
```

- [ ] **Step 2: 실패 확인** / **Step 3: 구현** — GA 평가 함수에서 주기적으로 `should_stop`/deadline 확인(세대 경계 + placement 인스턴스 경계). Windows spawn 대응: 워커 최상위 함수로 정의.
- [ ] **Step 4: 통과 확인** / **Step 5: Commit** — `feat(engine): nest 오케스트레이션 + 프로세스 래퍼`

### Task 10: bench — 벤치마크와 성능 목표 검증

**Files:**
- Create: `bench/partsets.py`, `bench/run_bench.py`
- Test: `tests/test_bench.py` (slow 마커)

**Interfaces:**
- Produces:
  ```python
  # partsets.py
  make_set(n_instances: int, seed: int = 0) -> dict   # nest() 입력 스키마 그대로
  # 구성: 사각형 40%, L자형 20%, 16각형 원판 20%, 구멍 있는 사각형 20%; 시트 2종; gap 6
  # run_bench.py — 실행: .venv\Scripts\python bench\run_bench.py
  # n ∈ {10, 30, 50} 각각 nest() 실행 → 표(파트수/수율%/시간s/세대) stdout + bench/results.md 갱신
  ```

- [ ] **Step 1: 실패하는 테스트 작성**

```python
@pytest.mark.slow
def test_benchmark_50_meets_targets():
    data = make_set(50, seed=1); t0 = time.monotonic()
    result = nest(data)                      # time_limit_s 기본 60
    assert time.monotonic() - t0 < 75
    assert check_result(data, result) == []
    assert result["utilization"] >= 0.5      # 보수적 하한; 실측 후 상향
def test_make_set_valid():                   # make_set(10) → validate_input == []
```

- [ ] **Step 2: 실패 확인** / **Step 3: 구현** / **Step 4: 통과 확인** — slow 포함 전체 실행
- [ ] **Step 5: `bench/results.md` 생성** — 10/30/50 실측 기록. Deepnest 동일 입력 수율 비교는 수동 항목으로 표에 빈 칸 유지(M4 베타 전 수행).
- [ ] **Step 6: Commit** — `feat(engine): 벤치마크 + 성능 목표 검증`

---

## Self-Review 결과

- 명세 커버리지: FR-3 전 항목이 Task 3~10에 매핑됨 (FR-3.1→T5/T6/T8, 3.2→T2, 3.3→T7, 3.4→T7, 3.5→T8/T9, 3.6→T9, 3.7→T1/T9, 3.8→T6/T7). FR-1/2/4/5/6의 Fusion·UI 부분은 M2/M3 계획 소관.
- 타입 일관성: `PreparedPart`(T2) → T6/T7, `PlacementOutcome.fitness`(T6) → T8, `NfpCache.get(key, compute)`(T5) → T6/T7 사용 확인.
- Review Focus 5항목 모두 소유 태스크에 테스트 존재.

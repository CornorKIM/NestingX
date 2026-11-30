# NestKit 개발 인수인계 문서

작성일: 2026-11-13 · 갱신: 2026-11-30 (v0.1.27) · 대상: 이 프로젝트를 이어받는 외부 개발자

---

## 1. 한눈에 보기

**NestKit**은 Autodesk Fusion용 **트루셰이프(true-shape) 2D 네스팅 애드인**입니다. 판재(합판, 아크릴, 금속판 등)에 파트를 최대한 촘촘히 배치해 재료를 아끼는 것이 목적입니다. Fusion의 유료 확장(Manufacturing Extension, 연 $1,465)에 들어 있는 네스팅 기능을 대체하는 **판매용 제품**을 목표로 합니다.

| 항목 | 현재 상태 |
|---|---|
| 네스팅 엔진 (순수 Python) | 동작함. 정확성(겹침 없음) 검증됨. 맞물림 배치 적용(2026-11-13) — §7.1 |
| DXF / SVG 가져오기 | 동작함 |
| 파트별 회전·결 방향, 두께·재료 그룹 분리, 설정·저장된 원판 기억, 원판별 DXF 내보내기 | 동작함 (2026-11-16, v0.1.2) |
| 브라우저 테스트 페이지 | 동작함 |
| 화면: 확대·축소·이동, 파트 클릭 강조(+Fusion 원본 선택), 경계 끌기로 영역 크기 조절 | 동작함 (2026-11-30, v0.1.25~0.1.27) |
| Fusion 애드인 (Windows) | 동작함 — 발주자가 Fusion에서 실행 확인 |
| Windows 설치 프로그램 (`NestKit_Setup_<버전>.exe`) | 동작함 — 임시 폴더 설치·업데이트 차단·제거 검증 |
| Mac 지원, 코드 서명, 판매 기능 | 아직 없음 |

- 언어: Python 3.11+ (개발 venv는 3.12, **Fusion 내장 Python은 3.14**)
- 핵심 라이브러리: `pyclipper`(폴리곤 연산), `ezdxf`(DXF), `svgelements`(SVG)
- 원격 저장소: https://github.com/CornorKIM/NestingX (Private), 브랜치 `main`. 2026-11-30에 이전 기록을 v0.1.24 커밋 하나로 합침 (예전 전체 기록은 `OneDrive\Documents\NestKit_git_backup_2026-11-30\` 번들)
- 테스트 357개, 전부 통과 (`.venv\Scripts\python -m pytest`, 약 3분)

---

## 2. 빠른 시작 (Windows)

```bat
:: 1) 개발 환경 (Python 3.11 이상. 이 PC는 3.12 사용)
python -m venv .venv
.venv\Scripts\python -m pip install -e .[dev,import]

:: 2) 테스트 (빠른 것만 ~35초 / 전체 ~90초)
.venv\Scripts\python -m pytest -q -m "not slow"
.venv\Scripts\python -m pytest -q

:: 3) 브라우저 테스트 페이지 → http://127.0.0.1:8765 (사용 중이면 다음 빈 포트)
demo\run.bat

:: 4) 벤치마크 (10/30/50파트, 각 60초) → bench\results.md 갱신
.venv\Scripts\python bench\run_bench.py

:: 5) Fusion 애드인 빌드 + 설치 (AddIns 폴더로 복사, 개발용)
.venv\Scripts\python tools\build_addin.py --install

:: 6) 고객용 설치 프로그램 → dist\installer\NestKit_Setup_<버전>.exe (Inno Setup 6 필요)
.venv\Scripts\python tools\build_installer.py
```

Fusion에서 실행: **유틸리티** 탭 → **추가 기능**(Shift+S) → **추가 기능** 탭 → **NestKit** → 실행 → 유틸리티 탭의 **NestKit 네스팅** 버튼. 자세한 수동 테스트 절차는 [README.md](../README.md).

---

## 3. 저장소 구조

```
nestengine/        네스팅 엔진 — Fusion 무의존, 순수 Python + pyclipper
  model.py           데이터 클래스 (Part, Sheet, Config, Placement …)
  geometry.py        기본 기하 (면적, 회전, 단순화, 점-다각형 판정)
  clipper_util.py    pyclipper 래퍼 (mm ↔ 정수 SCALE=1000, 불리언, 민코프스키)
  offset.py          가공 여유 (외곽 팽창 / 구멍 수축)
  io_json.py         입출력 JSON 계약 — 검증·파싱의 단일 지점
  nfp.py             NFP / IFP 계산 + 캐시
  placement.py       배치 (후보점 생성, 복수 원판, 구멍 안 배치)  ← §7 개선 대상
  ga.py              유전 알고리즘 (순서·회전 최적화)
  engine.py          nest() 오케스트레이션, EngineProcess(multiprocessing, 레거시)
  worker.py          작업 프로세스 (표준입출력 JSON 줄) + SubprocessEngine  ← 실제 사용
  checker.py         결과 기하 재검증 (겹침·원판 이탈·간격·구멍·형식)
nestimport/        DXF/SVG → 파트 (Fusion 무의존)
nestfusion/        Fusion 연동
  geom.py            면 좌표계·배치 행렬 수학 (adsk 무의존, 테스트됨)
  bridge.py          Fusion API 호출 (adsk 필요, 자동 테스트 불가)
  addin.py           버튼·팔레트·로컬 서버 수명주기 (adsk 필요)
demo/              로컬 HTTP 서버 + 단일 HTML 화면 (브라우저·Fusion 팔레트 공용)
fusion_addin/      애드인 진입점 NestKit.py + manifest
tools/build_addin.py  dist/NestKit 빌드(cp314 win_amd64 휠 동봉) / 설치
tools/build_installer.py, installer/NestKit.iss  고객용 설치 프로그램 (Inno Setup 6)
bench/             벤치마크 파트셋·실행 스크립트·결과
tests/             pytest
docs/              명세서·개발리포트·설계 문서·이 문서
```

---

## 4. 아키텍처

### 4.1 실행 구조 (Fusion 안)

```
Fusion 프로세스 (내장 Python 3.14)
 ├ NestKit.py → nestfusion.addin.start()
 │   ├ 툴바 버튼 → 팔레트(웹뷰)가 http://127.0.0.1:<port>/ 를 연다
 │   ├ 로컬 HTTP 서버 스레드 (demo/server.py)
 │   └ MainThreadRunner: 서버 스레드의 Fusion 작업을 사용자 이벤트로 메인 스레드에서 실행
 └ 엔진 작업 프로세스: <Fusion>/Python/python.exe -m nestengine.worker
      (표준입출력 JSON 줄 프로토콜, 창 없이 실행)
```

브라우저 테스트 페이지는 같은 `demo/server.py`와 `demo/index.html`을 Fusion 브리지 없이 실행한 것입니다. **화면·서버·엔진 경로가 Fusion과 동일**하므로, Fusion API 부분을 뺀 모든 것을 브라우저에서 검증할 수 있습니다.

### 4.2 반드시 지켜야 할 설계 원칙

1. **`nestengine`은 `adsk`를 import하지 않는다.** (`tests/test_no_fusion_import.py`가 강제) 엔진은 나중에 C++로 교체할 수 있도록 JSON 계약으로만 소통합니다.
2. **Fusion API는 메인 스레드에서만 호출한다.** HTTP 핸들러 스레드에서 직접 부르면 Fusion이 튕길 수 있습니다. 반드시 `FusionBridge` → `MainThreadRunner.call()`을 거치세요.
3. **Fusion 안에서 `multiprocessing`을 쓰지 않는다.** spawn이 `sys.executable`(=Fusion360.exe)을 다시 띄울 수 있습니다. 엔진은 `SubprocessEngine`으로 내장 `python.exe`를 직접 실행합니다.
4. **모든 배치 결과는 `checker.check_result()`를 통과해야 한다.** 겹치거나 원판을 벗어난 배치는 실제 재료를 망칩니다. 새 배치 로직도 체커로 검증하세요.
5. **단위**: 엔진·화면은 mm, Fusion 내부는 cm. 변환은 `nestfusion`에서만.

### 4.3 엔진 입출력 계약 (`io_json.py`)

```jsonc
// 입력
{
  "parts":  [{ "id": "p1", "outer": [[x,y],...], "holes": [[[x,y],...]],
               "quantity": 4, "rotations": [0, 90, 180, 270],
               "source": { ... }   // 선택. 엔진은 무시 (Fusion 바디 참조 등)
  }],
  "sheets": [{ "id": "s1", "width": 2440, "height": 1220, "count": 5, "margin": 10 }],
  "config": { "tool_diameter": 6.0, "extra_gap": 0.0, "curve_tolerance": 0.1,
              "time_limit_s": 60, "population": 30, "mutation_rate": 0.1, "seed": 1 }
}
// 출력 (진행 중·최종 동일 형식)
{
  "generation": 12, "utilization": 0.78, "used_utilization": 0.86,
  "placements": [{ "part_id": "p1", "instance": 0, "sheet_id": "s1", "sheet_index": 0,
                   "x": 120.5, "y": 44.2, "rotation": 90 }],
  "unplaced":   [{ "part_id": "p9", "instance": 2, "reason": "no_space" }]
}
```

- 파트 id는 고유해야 함 (중복이면 입력 오류).
- 선택 필드 `group`(파트·원판): 파트는 group이 **같은** 원판에만 놓인다(없음끼리도 같음). 그룹마다 원판이 있어야 하며, 체커가 `group:` 위반을 검사한다. 화면은 Fusion 바디의 두께·재료가 둘 이상으로 갈리면 원판을 그룹마다 복사해 `원판id [18mm · 합판]`처럼 group을 붙인다(두께를 지정한 원판 우선, 없으면 두께를 비운 원판). 원판의 선택 필드 `thickness`(mm)는 Fusion 적용 시 Stock 두께로 쓰인다.
- `utilization`(원판 전체 수율) = 파트 면적 ÷ 사용한 원판 전체 면적. 원판 장수가 같으면 배치가 촘촘해져도 변하지 않는다.
- `used_utilization`(실사용 수율) = 파트 면적 ÷ (마지막 원판을 뺀 사용 원판 면적 + 마지막 원판 높이 × 사용 폭). 오른쪽 잔재를 낭비로 세지 않으므로 **배치 품질은 이 값으로 판단**한다.
- 좌표 규약: 원판 좌하단 원점, 파트 로컬 원점 기준 **반시계 회전 후 (x, y) 이동**.
- 가공 여유: `effective_gap = tool_diameter + extra_gap`. 계산은 외곽을 gap/2 팽창한 형상으로 하므로 **원판 가장자리 실제 거리 = margin + gap/2** (의도된 동작).

### 4.4 작업 프로세스 프로토콜 (`worker.py`)

- 부모 → 자식: 첫 줄 = 입력 JSON, 이후 `stop` 줄이면 중지. **stdin이 닫히면 자식도 중지**(고아 프로세스 방지).
- 자식 → 부모: `{"type":"progress"|"final","result":{...}}` 또는 `{"type":"error","errors":[...]}`
- C++ 엔진으로 교체할 때 이 프로토콜만 지키는 실행 파일이면 됩니다.

### 4.5 알고리즘 요약

1. 파트 외곽을 gap/2 팽창 → 인스턴스 전개(수량), 면적 내림차순 정렬.
2. **배치(`place_all`)**: 각 인스턴스마다 후보점 = 허용 영역(IFP) 꼭짓점 + 이미 놓인 파트와의 NFP 꼭짓점 + 경계 교점.
   - 원판 평면: **묶음 최소** — (놓인 파트 + 이 파트)의 bbox에서 `폭×2 + 높이`가 가장 작은 유효점. 원판 왼쪽부터 채워 오른쪽을 잔재로 남긴다.
   - 구멍 안: 좌하단(y 먼저, 다음 x). 구멍 영역을 원판 평면보다 먼저 시도.
   - 점수는 싸므로 전부 매겨 정렬하고, 비싼 유효성 판정은 앞에서부터 하다가 첫 유효점에서 멈춘다.
   - 회전: **유전자 회전만** 먼저 시도, 어디에도 안 들어가면 나머지 허용 회전으로 대체.
3. **GA**: 유전자 = (배치 순서, 회전각). 적합도 = (미배치 수, 미배치 면적, 사용 원판 면적, 마지막 원판 묶음 점수 `최대x×2 + 최대y`) — 사전순 비교, 작을수록 좋음.
4. 시간 제한 또는 중지 시 지금까지의 최량 결과 반환. 결과는 체커로 재검증.

---

## 5. 테스트 전략

| 종류 | 위치 | 비고 |
|---|---|---|
| 기하·NFP·배치 단위 테스트 | `tests/test_geometry.py` 외 | 손으로 검증 가능한 도형 |
| **성질 검증 체커** | `nestengine/checker.py` | 모든 배치 테스트가 `check_result(...) == []`를 단언 |
| 엔진·작업 프로세스 | `test_engine.py`, `test_worker.py` | 중지 ≤2초, 시간 제한, 오류 전달 |
| DXF/SVG 가져오기 | `test_import.py` | ezdxf로 도면을 만들어 검증 |
| 서버 API | `test_demo_server.py` | Fusion 브리지는 가짜 객체로 계약만 검증 |
| Fusion 좌표 수학 | `test_fusion_geom.py` | 복사된 바디가 엔진 배치 위치와 일치, 거울상 없음 |
| 빌드·설치 | `test_build_addin.py` | 폴더 구조, 남의 폴더 보호, lib 보존 재설치 |
| 벤치마크 (느림) | `test_bench.py` | 50파트 75초 내, 체커 통과, 수율 ≥ 50% |
| **Fusion 안 동작** | 수동 | `bridge.py`/`addin.py`는 자동 테스트 불가 → [README.md](../README.md) |

작업 규칙: **테스트 먼저(실패 확인) → 구현 → 통과 → 커밋.** 버그 수정도 재현 테스트부터 작성했습니다.

---

## 6. 현재 성능 수치

`bench/results.md` (시드 1, 시간 제한 60초, 맞물림 배치 적용 후):

| 파트 수 | 실사용 수율 | 원판 전체 수율 | 세대 | 미배치 | 체커 |
|---|---|---|---|---|---|
| 10 | 60.8% | 15.5% | 482 | 0 | 통과 |
| 30 | 67.5% | 55.6% | 67 | 0 | 통과 |
| 50 | 66.8% | 50.6% | 7 | 0 | 통과 |

적용 전 엔진의 실사용 수율(같은 입력, 20초): 16.9% / 57.9% / 52.2%. 원판 전체 수율은 원판 장수가 같아 변하지 않는다.

---

## 7. 다음 작업 (우선순위 순)

### 7.1 [완료 2026-11-13] 배치 규칙 개선 — 파트 맞물림(interlocking) 가능하게

> **결과**: 아래 제안 1·2·4·5를 구현했다. 완료 기준 테스트는 `tests/test_interlock.py` (ㄷ자 묶음 ≤ 20,358mm², ㄴ자 밀도 ≥ 40%, 유전자 회전 준수) — 모두 통과. 고정 위치 테스트는 수정 없이 그대로 통과했다. 실사용 수율 비교(같은 입력, 20초):
>
> | 입력 | 적용 전 | 적용 후 |
> |---|---|---|
> | ㄷ자 × 8 | 13.5% | 37.9% |
> | ㄴ자 × 16 | 8.2% | 38.5% |
> | 벤치마크 10 / 30 / 50 | 16.9 / 57.9 / 52.2% | 60.1 / 67.0 / 65.8% |
>
> 테스트 페이지에 "ㄴ자 맞물림 (16개)", "ㄷ자 맞물림 (8개)" 템플릿 추가. 제안 3(GA 초기 개체 회전 다양성)은 기존 랜덤 개체로 충분해 따로 하지 않았다.
>
> 이하 원래 진단·제안 기록.

> **발주자 요구 (최우선 원칙)**: 네스팅에서 위치 배치 자체보다 중요한 것은 **서로 겹치지 않으면서 낭비를 최소화(수율 최대화)하는 것**이다. ㄴ자 파트를 모두 같은 방향으로 늘어놓지 말고, 서로 180° 돌려 짝지어 맞물리게 해야 한다.

**증상** (발주자 보고): ㄷ자 파트 4개, ㄴ자 파트 8개가 모두 같은 방향으로 한 줄로 놓임. 서로 돌려 맞물리면 훨씬 촘촘해짐.

**진단 실험** — ㄷ자 파트(폭 60, 높이 90, 팔 두께 15mm), 공구 지름 6mm, 4개:

| 배치 기준 | 회전 | 묶음 크기 (공구 여유 포함) | 면적 |
|---|---|---|---|
| 현재: 좌하단 | 자유 | 264 × 96 | 25,344 mm² |
| 현재: 좌하단 | 0°/180°만 강제 | 264 × 96 | 25,344 mm² — **강제해도 안 맞물림** |
| Deepnest식 묶음 최소 | 자유 | 96 × 249 | 23,904 mm² |
| Deepnest식 묶음 최소 | 0°/180°만 | 87 × 234 | **20,358 mm² (−20%)** — 쌍으로 맞물림 |

(0°/90° 번갈아는 이 형상에서 오히려 나쁨 — 폭 329mm. 어느 각도가 좋은지는 형상마다 다르므로 고정 규칙이 아니라 탐색해야 함.)

ㄴ자 파트(밑변 60, 높이 80, 두께 12mm), 공구 지름 6mm, 8개 — 밀도 = 파트 면적 합 ÷ 묶음 bbox 면적:

| 배치 기준 | 회전 | 묶음 크기 | 밀도 |
|---|---|---|---|
| 현재: 좌하단 | 자유 | 528 × 86 | 27.1% |
| 현재: 좌하단 | 0°/180°만 강제 | 528 × 86 | 27.1% — 강제해도 변화 없음 |
| 묶음 최소 | 0°/180°만 | 156 × 244 | 32.3% |
| 묶음 최소 | 자유 | 120 × 254 | **40.3%** |

참고: 180°로 짝지어 직사각형을 만드는 이상적 배치(공구 여유 포함)의 밀도가 약 40.2%다. 묶음 최소 기준은 직사각형 짝 대신 ㄴ자를 대각선으로 겹쳐 쌓는 배치로 같은 밀도에 도달했다.

**원인 두 가지**

1. **배치 기준이 맞물림을 거부함.** 맞물리려면 한 파트가 팔 두께만큼 위에 놓여야 하는데, 좌하단 기준은 "낮을수록 좋다"라 항상 바닥에 나란히 놓습니다.
2. **회전을 배치가 탐욕적으로 덮어씀.** `placement.py`의 `_allowed_rotations()`가 GA 유전자의 회전을 "동률일 때 우선" 정도로만 쓰고 허용 회전 전부를 평가해 당장 가장 낮은 것을 고릅니다. 그래서 GA는 사실상 순서만 탐색하며, 회전 수만큼 평가 비용만 늘어납니다(곡선 파트 + 12회전에서 15초 안에 1세대도 못 끝냄).

**제안 구현**

1. `place_all`의 후보 선택 기준을 Deepnest식으로 교체: 후보마다 "이미 놓인 파트 + 이 파트"의 묶음 bbox를 구해 **`폭 × 2 + 높이`가 최소**인 점 선택(동률이면 x, y 작은 쪽). 원판 왼쪽부터 채워 오른쪽을 잔재로 남깁니다. 실험에서 쓴 기준 그대로입니다.
   - 주의: 현재 `_best_candidate()`는 (y, x) 정렬 후 첫 유효점에서 멈추는 최적화를 씁니다. 새 기준에서는 이 조기 종료가 성립하지 않으므로 유효 후보 전체를 평가해야 합니다. bbox 하한으로 가지치기하는 방법을 고려하세요.
2. 회전은 **유전자의 회전만** 시도하고, 그 회전으로 어디에도 안 들어갈 때만 다른 허용 회전으로 대체. 평가 비용이 회전 수 배만큼 줄어듭니다.
3. GA 초기 개체에 회전 다양성 확보(현재 첫 개체는 전부 첫 번째 허용 회전).
4. 고정 위치를 단언하는 테스트 몇 개(`test_bottom_left_first`, `test_rotation_places_tall_part` 등)는 새 기준에 맞게 수정. **체커 단언은 절대 완화하지 말 것.**
5. 완료 기준 (모두 **체커 통과 = 겹침 없음**이 전제):
   - ㄷ자 4개 시나리오 테스트 추가 — 묶음 면적 ≤ 20,358 mm² (현재 25,344).
   - ㄴ자 8개 시나리오 테스트 추가 — 밀도 ≥ 40% (현재 27.1%, 180° 짝 이상치 ≈ 40.2%).
   - 벤치마크 10/30/50 수율이 현재(15.5/55.6/50.6%)보다 높을 것.

실험에 쓴 프로토타입 기준식: 후보 위치마다 (지금까지 놓인 파트 + 이 파트)의 묶음 bbox를 구해 `점수 = 폭 × 2 + 높이`, 점수가 가장 작은 후보를 고른다(동률이면 x, y가 작은 쪽). 후보점 생성과 유효성 판정은 `placement.py`의 기존 로직을 그대로 썼다.

### 7.2 [P2] GA 평가 속도

- 50파트 기준 60초에 3세대. 7.1의 회전 고정으로 상당 부분 개선될 것으로 예상.
- 추가 후보: 평가 병렬화(작업 프로세스 여러 개), NFP 사전 계산 공유, 후보점 수 줄이기.
- 엔진 C++ 교체는 §4.4 프로토콜을 유지하면 화면·애드인 수정 없이 가능.

### 7.2-b [완료 2026-11-16] 현장 옵션

- 파트별 회전(자유 / 결 가로 0·180° / 결 세로 90·270° / 고정 / 45°) + 일괄 적용. 결 방향 기준은 원판의 긴 쪽(X).
- 두께·재료 그룹 분리 (엔진 `group` 제약, 위 §4.3).
- 설정 기억: `%APPDATA%\NestKit\settings.json` — 가공 값, 원판 목록, 기본 두께, 단위, 저장된 원판. [시작] 시 저장, 재설치·제거 후에도 유지. API `GET/POST /api/settings`.
- 원판별 DXF 내보내기: `nestexport` (SHEET/CUT/LABEL 레이어, mm). `문서\NestKit 내보내기\날짜시간\`에 저장, [폴더 열기]는 내보내기 폴더 안만 허용. API `POST /api/export/dxf`, `POST /api/open-folder`.
- 남은 옵션 후보: 결과 리포트(CSV/PDF), 뒤집기 허용, 잔재 원판, 배치 우선순위, 결과 여러 개 비교.

### 7.2-c [2026-11-16, v0.1.3] CAM 셋업 자동 생성

- [Fusion에 적용] 시 원판마다 셋업: `SetupInput.stockMode = SolidStock`, `stockSolids = [원판 바디]`, models = 그 원판의 파트 바디(어셈블리 문맥 프록시). 종류 Milling / Jet.
- 원점: CAM 선택형 파라미터의 **내부 값은 문서화돼 있지 않아** 하드코딩하지 않는다. `ChoiceParameterValue.getChoices()`로 실행 중 선택지를 받아, `wcs_origin_mode`는 "stock…point" 값을 고르고, `wcs_origin_boxPoint`는 선택지를 차례로 넣으며 `Setup.workCoordinateSystem`이 목표(원판 모서리, Z0 윗/아랫면, 축 = 모델 X·Y)와 일치하는 값을 채택(`nestfusion/camsetup.py`, 단위 테스트). 첫 원판에서 맞은 값을 다음 원판에 먼저 시도.
- CAM 제품이 없는 문서는 Manufacture 작업공간(`CAMEnvironment`)을 한 번 열어 만든 뒤 원래 작업공간으로 복귀.
- 셋업 생성 실패는 형상을 롤백하지 않고 경고만 한다. 원점 매칭 실패 시 `nestkit.log`에 목표·실제 WCS·선택지 기록.
- **Fusion 안에서 아직 미검증** — 첫 실행 결과 확인 필요.

### 7.3 [P3] 제품화

- 스케치 프로파일을 파트로 추가 (명세서 FR-1.2, 미구현)
- Mac 빌드 (`tools/build_addin.py`의 플랫폼·휠 추가, `find_fusion_python()`의 Mac 경로 확인)
- 결과 적용을 실행취소 한 번으로 묶기, 원본과 연결된 복사(현재는 독립 바디)
- 방식 A로 전환 검토: 로컬 서버 대신 팔레트가 HTML 파일을 직접 열고 Fusion 메시지 통로로 통신 — 포트 충돌·방화벽 문제 제거 (판매용에 유리)
- 라이선스·체험판, Autodesk App Store 등록
- 설치 프로그램 코드 서명 (현재 SmartScreen 경고). App Store 제출 시 Autodesk 표준 `ApplicationPlugins\*.bundle` 형식 검토 — 지금은 Fusion에서 동작이 확인된 `API\AddIns` 위치에 설치한다.
- `installer/NestKit.iss`의 `AppId`는 절대 바꾸지 말 것 (업그레이드·제거가 이 값으로 같은 앱을 찾음).

---

## 8. 알려진 제한·기술 부채

**기능 제한**
- Windows 전용. 애드인 크기 68.7MB (대부분 ezdxf가 요구하는 numpy).
- 결과 적용은 실행취소 한 번으로 안 되돌려짐 → "Nest Result" 컴포넌트 삭제.
- 원판 바디는 선택 불가로 생성됨 — CAM에서 스톡으로 지정할 때 불편할 수 있음 (발주자 요청 사항, Fusion 안 동작은 아직 미확인).
- 파트 클릭 → Fusion 원본 선택(`/api/fusion/select`): 루트 바디는 확인. **컴포넌트 안의 스케치**는 프록시가 아닌 원본 엔티티라 `activeSelections.add`가 거부할 수 있음 → 화면에 "Fusion에서 원본을 찾지 못했습니다". 같은 이름 스케치가 여럿이고 토큰이 없으면(예전 작업 파일) 일부러 고르지 않음.
- 화면 쪽 남은 작은 것(v0.1.25 리뷰 보류): 더블클릭 맞춤이 선택도 바꿈, 파트 삭제 시 Fusion 선택은 남음, Fusion 쪽 실패는 모두 "찾지 못했습니다"로 표시, 흐린 파트의 포켓·글자는 진하게, 큰 결과에서 끌기 때 매번 다시 그림.
- 패널은 Fusion을 켤 때 숨긴 채 미리 만든다(깜빡임 방지). 숨긴 패널은 크기를 못 받으므로 처음 보일 때 크기를 다시 정하고 화면을 한 번 다시 불러온다 (`addin.show_palette`, v0.1.26).

**알고리즘 부채** (최종 코드 리뷰에서 나온 보류 항목)
- 구멍에 **정확히 꼭 맞는** 파트는 구멍 안에 못 넣음 (면적 0 허용 영역이 clipper에서 소실).
- `nfp()`가 NFP의 구멍 링을 버림(보수적) → 완전히 둘러싸인 "열쇠-자물쇠" 위치를 놓침. 겹침은 절대 안 생김.
- 체커 면적 공차 0.001mm² — 모서리끼리 0.03mm 수준으로 파고드는 경우는 못 잡음. 거리 기반 판정 권장.
- 체커가 `inflate`·`rotate_deg`·`parse_input`을 엔진과 공유 → 그 함수들의 버그는 체커도 못 잡음.
- 자기교차 검출이 공선 겹침·꼭짓점 접촉을 놓침, O(n²) 순수 Python.
- `config`의 population·mutation_rate·seed 타입 검증 없음.
- GA 결정성은 고정 세대 수에서만 성립 (시간 제한 종료 시 실행마다 다를 수 있음).

**운영**
- `EngineProcess`(multiprocessing)는 레거시 — 테스트에만 남아 있고 실제 경로는 `SubprocessEngine`.
- 로컬 서버는 8765부터 빈 포트를 찾아 씀 (Windows 중복 바인드 방지를 위해 포트 독점).
- `build_addin.py --install`은 라이브러리 구성(dist-info 이름)이 바뀌면 `lib`까지 지우고 다시 넣는다. Fusion이 NestKit을 실행 중이면 잠긴 `.pyd`에서 멈추는데, 그 전에 지운 파일은 사라진 상태가 됨 → **라이브러리 버전이 바뀐 빌드는 NestKit 중지 후 설치**. 콘솔이 cp949면 `-X utf8`로 실행.

---

## 9. 주요 설계 결정 기록

| 결정 | 이유 | 틀렸을 때 비용 |
|---|---|---|
| 전부 Python (C++ 아님) | 목표 규모(~50파트)에 충분, 배포 단순 | 대규모 성능 부족 → 엔진만 교체 (§4.4) |
| 엔진을 JSON 계약 + 별도 프로세스로 분리 | UI 무정지, C++ 교체 대비 | — |
| 후보점 = 꼭짓점 + 경계 교점 + 정확한 점 분류 | clipper difference는 면적 0 접촉 위치를 소실 | 후보 누락 시 수율 저하 (정확성은 체커가 보장) |
| `nfp()`에서 NFP 구멍 제거 | clipper 민코프스키 합의 가짜 구멍 → 겹침 발생 방지 | 포켓 배치 기회 상실 |
| `ifp_ring`은 경계 스윕 + 평행이동 사본 | 구멍보다 큰 파트를 구멍 안으로 오허용하던 버그 수정 | — |
| 구멍 bbox 사전검사, 후보 정렬 후 조기 종료 | 볼트 구멍 많은 도면 배치 44.6초 → 6.2초 | — (묶음 기준에서도 점수로 정렬해 유지) |
| 원판 평면은 묶음 최소, 구멍 안은 좌하단 | 좌하단은 맞물림을 막음(§7.1 실험), 구멍 안은 좁아 좌하단으로 충분 | 큰 구멍 안 배치 품질 저하 가능 |
| 회전은 유전자 우선, 실패 시에만 대체 | 배치가 회전을 탐욕적으로 고르면 GA가 회전 조합을 탐색 못 함 | 시간이 매우 짧으면 회전이 덜 최적화될 수 있음 |
| 방식 B (애드인 안 로컬 서버) | 가장 빠른 구현, 화면·서버 재사용 (발주자 선택) | 포트·방화벽 문제 가능 → 방식 A 전환 |
| 원판 가장자리 = margin + gap/2 | 공구 반경만큼의 물리적 여유 | 꼭 맞는 파트가 too_big으로 거부됨 |

---

## 10. 참고 문서

- [기능명세서](superpowers/specs/2026-11-12-fusion-nesting-addin-design.md) — 요구사항 FR-1~6, 비기능 요구사항
- [개발리포트](2026-11-12-development-report.md) — 시장·가격 분석, 마일스톤, 리스크
- [M1 엔진 구현 계획](superpowers/plans/2026-11-12-nestengine-core.md)
- [테스트 페이지 설계](superpowers/specs/2026-11-13-engine-test-page-design.md)
- [Fusion 애드인 v1 설계](superpowers/specs/2026-11-13-fusion-addin-v1-design.md)
- [README (설치·테스트)](../README.md)

## 11. 작업 관례

- 커밋 메시지: `feat(engine): …`, `fix(checker): …`, `docs: …` 형식, 한국어 본문.
- 코드 주석·사용자 메시지는 한국어.
- Fusion 관련 문제는 `%APPDATA%\Autodesk\Autodesk Fusion 360\API\AddIns\NestKit\nestkit.log`로 진단.
- Fusion 실행 중에도 `build_addin.py --install` 가능 (라이브러리 구성이 같으면 lib 보존). 설치 후 추가 기능 창에서 NestKit **중지 → 실행**하면 새 코드 적용.

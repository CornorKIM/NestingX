# Fusion 애드인 첫 버전 (M2 v1) — 설계

작성일: 2026-11-13 · 방식: B(애드인 안에서 로컬 서버를 띄우고 팔레트가 그 주소를 연다)

## 의도

지금 상태의 엔진과 테스트 페이지를 **Fusion 안에서 실제로 써볼 수 있게** 한다. 파트 선택 → 네스팅 → Fusion에 결과 생성까지 한 바퀴가 도는 것이 목표.

- 목표: 툴바 버튼 → 팔레트(테스트 페이지 UI 재사용) / 선택한 바디를 파트로 추가 / DXF·SVG 업로드 / 네스팅 / [Fusion에 적용] → "Nest Result" 컴포넌트에 원판 Stock 바디 + 배치된 파트 생성
- 비목표(다음 단계): 스케치 프로파일 입력, Mac 빌드, 실행취소 한 번에 묶기, 아이콘·디자인 다듬기, App Store 패키징
- 반목표: Fusion이 멈추거나 튕기는 것. Fusion API를 백그라운드 스레드에서 호출하는 것.

## 접근법

| 방식 | 장단점 | 선택 |
|---|---|---|
| A. 팔레트가 로컬 HTML 파일 + Fusion 메시지 통로 | 포트 없음, 판매용에 적합, 화면 통신부 재작성 | ✗ |
| **B. 애드인이 로컬 서버 실행, 팔레트가 http 주소** | 가장 빠름, 테스트 페이지·서버 그대로 재사용 | ✅ (사용자 선택) |
| Fusion 기본 대화상자 | 실시간 미리보기 불가 | ✗ |

## 설계

### 실행 구조
```
Fusion 프로세스 (내장 Python 3.14)
 ├ 애드인 진입점 NestKit.py → nestfusion.addin
 │   ├ 툴바 버튼 → 팔레트 열기 (http://127.0.0.1:<port>/)
 │   ├ 로컬 서버 스레드 (demo.server, Fusion 브리지 연결)
 │   └ MainThreadRunner: 서버 스레드의 Fusion 작업을 사용자 이벤트로 메인 스레드에서 실행
 └ 엔진 작업 프로세스: Fusion 내장 python.exe -m nestengine.worker (표준입출력 JSON 줄)
```

### 엔진 작업 프로세스 (`nestengine/worker.py`, `SubprocessEngine`)
- multiprocessing 대신 `subprocess`로 지정한 python.exe 실행. Fusion 안에서 multiprocessing spawn은 Fusion.exe를 다시 띄울 위험이 있다.
- 프로토콜(줄 단위 JSON): 부모→자식 첫 줄 = 입력, 이후 `"stop"`. 자식→부모 `{"type":"progress"|"final"|"error", ...}`.
- `EngineProcess`와 같은 인터페이스(start/poll/stop/is_alive/final_result). 테스트 서버도 이것을 기본으로 써서 Fusion과 같은 경로를 매일 검증한다.
- 미래의 C++ 엔진도 같은 프로토콜의 실행 파일로 교체 가능.

### Fusion 연동 (`nestfusion/`)
- `geom.py` (Fusion 무의존 수학, 단위 테스트): 면 좌표계(원점, u, v=n×u, n), 3D→2D 투영, 배치 변환 행렬.
- 파트 추출: 선택한 바디(또는 컴포넌트의 바디, 또는 선택한 면)의 **가장 큰 평면**을 기준면으로, 외곽 루프=외곽, 나머지 루프=구멍. 곡선 모서리는 0.1mm 허용오차로 분할. 바깥 법선 쪽에서 본 모양(거울상 아님)으로 투영. 두께 = 법선 방향 깊이.
- 결과 적용: 루트에 "Nest Result" 컴포넌트 → 원판마다 Stock 상자(z = −두께~0, +X 방향으로 50mm 간격 나열) → Fusion 바디 파트는 원본 바디 복사본을 변환해 배치(기준면이 z=0, 바디는 아래로), DXF/SVG 파트는 인스턴스마다 스케치+돌출(원판 두께, 아래 방향). 실패 시 컴포넌트 삭제(롤백).
- 원본 바디 참조는 애드인 메모리에 키로 보관(파트 JSON의 `source.key`), 파트 JSON에는 좌표계·두께만 담는다.

### 화면
- Fusion 안에서만 "Fusion" 영역 표시: [선택한 바디 추가], 원판 두께(mm, 처음 추가한 바디 두께로 자동 채움), [Fusion에 적용](완료된 결과가 있을 때).

### 빌드·설치 (`tools/build_addin.py`)
- `dist/NestKit/`에 진입점·manifest·app(nestengine, nestimport, nestfusion, demo, bench)·lib(cp314 win_amd64 휠: pyclipper, ezdxf, numpy, fonttools, svgelements…)를 모은다. `--install`이면 Fusion AddIns 폴더로 복사.

## 검증 범위
- 자동 테스트: 엔진 작업 프로세스, 좌표 변환 수학, 서버의 Fusion 엔드포인트(가짜 브리지), 빌드 결과 구조.
- Fusion 안 동작(선택·추출·적용·팔레트)은 사용자가 Fusion에서 직접 확인 — Claude가 Fusion 화면을 조작할 수 없음. 오류는 애드인 폴더의 `nestkit.log`로 진단.

## 빌더 재량
원판 배열 간격(50mm), 바디 이름 규칙, 로그 형식.

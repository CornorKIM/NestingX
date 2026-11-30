# NestKit (v0.1.24)

Autodesk Fusion 안에서 판재 파트를 원판에 촘촘히 배치(트루셰이프 네스팅)하고, 결과를 Fusion 모델·CAM 셋업이나 DXF로 만들어 주는 추가 기능입니다.

| 항목 | 내용 |
|---|---|
| 대상 | CNC 라우터·레이저·플라즈마·워터젯으로 판재를 자르는 업체 |
| 환경 | Windows 10 이상 + Autodesk Fusion (Python 따로 설치 불필요, Mac 미지원) |
| 실행 | Fusion을 켜면 자동 시작 → 솔리드 탭 **NestKit** 버튼 또는 유틸리티 탭 **NestKit 네스팅** |
| 판매 | 기간제 · PC 1대 귀속 라이선스 (인터넷 없이 파일로 활성화) |

## 작업 흐름

1. **파트 넣기** — Fusion 바디·스케치 선택, 또는 DXF/SVG 올리기
2. **조건 정하기** — 원판, 공구 지름·간격, 회전, 수량, 우선순위
3. **[시작]** — 자동 배치, 진행 중 결과를 보며 언제든 [중지]
4. **확인** — 수율·원판별 배치·남는 영역, 최근 10개 결과 비교
5. **출력** — [Fusion에 적용](원판·파트·CAM 셋업) 또는 [DXF 내보내기]

## 주요 기능

**입력**
- Fusion 바디(두께·재료 자동 인식), 스케치 영역, DXF·SVG(단위 자동 인식, 끊어진 선 잇기, 블록 펼치기)
- 속 형상을 **관통 / 포켓(깊이 mm)** 으로 구분 — 레이어 이름(`POCKET_5`, `CUT` 등)으로 자동 인식, 형상마다 변경 가능

**배치 조건**
- 원판 여러 종류(폭·길이·수량·여유·두께, 수량 0 = 필요한 만큼), 저장된 원판, **잔재 원판 재사용**
- 파트별 회전(없음 / 90° / 180° / 직접 입력), 수량, 우선순위(높음·보통·낮음)
- 가공 여유(공구 지름 + 파트 간격), 배열 시간, **공통선 절단**(맞닿은 변 한 번만 자르기)

**네스팅** — 우선순위: ① 원판 한 장에 최대한 많이 ② 규칙적인 배열 ③ 최대한 많은 잔재
- 실제 외곽 형상으로 배치, 맞물림, 구멍 안 배치(포켓 안은 제외), **오목한 곳 끼워 넣기**
- 좌하단 → 위로 한 열을 채우고 오른쪽으로 — 오른쪽 잔재를 원판 길이 그대로 남김
- 열 무늬 배치(0°·180° 맞물림 반복), 지그재그 열, 벽돌 맞물림
- 배치 순서·회전 반복 탐색, 파트 8개 이상이면 여러 코어 동시 계산, 복잡한 윤곽 단순화로 빠르게
- 두께·재료가 다른 파트는 다른 원판에 따로, 결과마다 겹침·이탈·간격 위반 자동 검사

**출력**
- **Fusion에 적용**: "Nest Result"에 원판과 파트 생성, 포켓 잘라내기, 원판마다 CAM 셋업(밀링/레이저, 스톡 = 원판, 원점 = 윗면/아랫면 왼쪽 아래 모서리), 파트 번호 각인·잔재 절단선·공통선 절단 경로 스케치, [적용 되돌리기]
- **DXF 내보내기**: 원판마다 파일 1개 — SHEET · CUT · POCKET_<깊이>MM · LABEL · REMNANT · COMMON_CUT 레이어
- **작업 저장·불러오기**(`.nestkit`): 파트·원판·설정·결과를 파일 하나로

## 라이선스·판매

| 단계 | 누가 | 내용 |
|---|---|---|
| 1 | 판매자 → 구매자 | `NestKit_Setup_<버전>.exe` + `PC_Info_Request.bat` 전달 |
| 2 | 구매자 | 설치, `PC_Info_Request.bat` 실행 → `PC_Info.txt` 회신 |
| 3 | 판매자 | **NestKit 라이선스 관리**(exe)에서 업체·기간 지정 → `.nkey` 발급 |
| 4 | 구매자 | `.nkey` 더블클릭 → 사용 시작, 활성화 확인 코드를 판매자에게 알림 |

- `.nkey`는 판매자 서명 + 그 PC 정보로 암호화되어 다른 PC에서 열리지 않음. 만료·다른 PC면 시작·적용·내보내기 차단
- 관리 프로그램: 업체·PC·발급 기록, 활성화 확인, OneDrive 공유 엑셀 자동 저장
- 서명 키(`secrets\`, `문서\NestKit 라이선스 관리\nestkit_license.key`)는 저장소에 넣지 않음 — 유출되면 누구나 발급 가능

## 폴더 구조

| 폴더 | 내용 |
|---|---|
| `nestengine/` | 네스팅 엔진 (NFP, 배치, GA, 검사) |
| `nestimport/` · `nestexport/` | DXF/SVG 읽기 · DXF 쓰기 |
| `nestfusion/` · `fusion_addin/` | Fusion 연동, 애드인 진입점·아이콘 |
| `nestlicense/` · `nestadmin/` | 라이선스 검증 · 판매자용 관리 프로그램 |
| `demo/` | 화면(index.html)과 브라우저 테스트 서버 |
| `tools/` · `installer/` | 빌드·배포 스크립트, Inno Setup 설치 프로그램 |
| `tests/` · `bench/` | 자동 테스트, 벤치마크 |

## 개발·빌드

```
.venv\Scripts\python -m pytest                       # 테스트
.venv\Scripts\python tools\build_addin.py --install  # 이 PC에 개발용 설치
.venv\Scripts\python tools\build_installer.py        # 고객용 설치 프로그램 (Inno Setup 6 필요)
.venv\Scripts\python -X utf8 tools\build_admin.py    # 라이선스 관리 exe
```

- 설치 위치: `%APPDATA%\Autodesk\Autodesk Fusion 360\API\AddIns\NestKit`, 로그는 그 안의 `nestkit.log`
- 버전은 `fusion_addin\NestKit.manifest`의 `version`을 따름
- 코드를 고쳐 다시 설치했으면 Fusion 추가 기능 창에서 NestKit **중지 → 실행**
- Fusion 안 동작(`bridge.py`, `addin.py`)은 자동 테스트가 안 되므로 직접 확인: 바디 추가 → [시작] → [Fusion에 적용] → 비대칭 파트가 뒤집히지 않았는지

## 현재 제한

- Windows 전용, 코드 서명 없음(설치 시 SmartScreen 경고)
- 미러 배치, L자 잔재, 리드인·탭, 포켓 안 섬(보스), 결과 리포트(CSV/PDF) 미지원
- 구멍과 크기가 딱 맞는 파트는 구멍 안에 넣지 못함
- 라이선스 검사는 PC 안에서만 이루어짐 (서버 없음 — 만료 전 회수 불가)

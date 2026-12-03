# NestKit — Claude 작업 안내

Autodesk Fusion용 판재 네스팅 추가 기능. 소개·설치·기능은 [README.md](README.md), 구조·설계 결정·다음 작업은 [docs/HANDOFF.md](docs/HANDOFF.md).

## 여러 컴퓨터에서 작업 (개발 PC 여러 대 — 회사 서버는 실행 전용)

- **회사 서버에서는 개발하지 않는다** (2026-12-03 이전 완료). 서버는 관리 사이트만 돌린다. 개발은 Claude Code가 있는 PC에서 하고 push만 하면 서버가 04:00에 받아 간다.
- 개발 PC에는 서명 키·발급 기록이 필요 없다 (발급은 서버 사이트). 홍보 페이지 파일(`문서\NestKit\NestKit 홍보 페이지`)은 저장소 밖이라 그 PC에 USB로 옮겨야 한다.

- 저장소: https://github.com/CornorKIM/NestingX (Private, `main` 한 갈래)
- **작업 시작 전 `git pull`, 끝나면 커밋 후 `git push`.** 다른 컴퓨터의 Claude는 대화를 모르고 Git에 있는 것만 본다 — 중요한 결정·남은 일은 커밋 메시지나 `docs/HANDOFF.md`에 남긴다.
- 처음 받은 컴퓨터 준비: `py -3.11 -m venv .venv` → `.venv\Scripts\python -m pip install -e ".[dev,import,admin]"`
- 회사 서버 준비 순서(설치·USB 파일 위치·관리 프로그램): [docs/SERVER_SETUP.md](docs/SERVER_SETUP.md)
- 라이선스 발급은 회사 서버의 **관리 사이트**(`nestadmin/web.py`, Tailscale Funnel 주소)에서. 사이트 전용 폴더 `C:\NestKit-site`는 손대지 않는다 (매일 04:00 자동 `git pull`).

## 절대 올리지 않는 것 (`.gitignore`)

- `secrets\`, `nestkit_license.key` — 라이선스 **서명 키**. 유출되면 누구나 라이선스를 발급할 수 있다. 커밋·출력·외부 전송 금지.
- `license.json`, `binding.dat`, `*.nkey` — 그 PC 전용 라이선스·PC 정보
- `dist\`, `.venv\`, 캐시
- 서명 키와 발급 기록(`licenses.db`)은 `문서\NestKit\NestKit 라이선스 관리\`에 있고 USB로만 옮긴다. 발급은 한 곳에서만.
- **경로에 `OneDrive`가 들어 있어도 클라우드 동기화는 쓰지 않는다** — 그냥 로컬 폴더다. 다른 컴퓨터로 저절로 넘어가지 않으므로 "OneDrive로 공유"를 방법으로 제안하지 않는다. 컴퓨터 사이 이동은 코드 = GitHub, 그 밖의 파일 = USB.

## 반드시 지킬 설계 원칙

1. `nestengine`은 `adsk`를 import하지 않는다 (`tests/test_no_fusion_import.py`).
2. Fusion API는 메인 스레드에서만 — `FusionBridge` → `MainThreadRunner.call()`.
3. Fusion 안에서 `multiprocessing` 금지 — 엔진은 `SubprocessEngine`(내장 python.exe).
4. 모든 배치 결과는 `checker.check_result()`를 통과해야 한다.
5. 단위: 엔진·화면 mm, Fusion 내부 cm. 변환은 `nestfusion`에서만.

## 작업 방식

- 테스트 먼저(실패 확인) → 구현 → 통과 → 커밋. 버그는 재현 테스트부터.
- 테스트: `.venv\Scripts\python -m pytest` (전체 약 3분). Fusion 안 동작(`bridge.py`, `addin.py`)은 자동 테스트가 안 되므로 직접 확인.
- 화면 문구·코드 주석·커밋 본문은 **한국어**. 사용자에게는 쉬운 말로 설명.
- 커밋 메시지: `feat(엔진): …`, `fix: …`, `docs: …`. 사용자에게 보이는 변경이면 `fusion_addin\NestKit.manifest`의 `version`을 올리고 메시지 끝에 `(v0.1.xx)`.
- 개발용 설치: `.venv\Scripts\python tools\build_addin.py --install` → Fusion 추가 기능 창에서 NestKit 중지 → 실행.
- 문제 진단 로그: `%APPDATA%\Autodesk\Autodesk Fusion 360\API\AddIns\NestKit\nestkit.log`

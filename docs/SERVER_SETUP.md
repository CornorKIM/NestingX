# 회사 서버 준비 — 할 일 순서

회사 서버(Windows Pro)에서 NestKit 개발과 라이선스 발급을 이어서 하기 위한 준비입니다.
코드는 GitHub에서 받고, GitHub에 없는 파일(서명 키 등)은 USB `NestKit 서버로 옮길 파일`에 있습니다.
명령은 **cmd**에 한 줄씩 입력합니다.

## 1. 프로그램 설치 (처음 한 번)

```
winget install --id Git.Git -e
winget install --id Python.Python.3.11 -e
winget install --id JRSoftware.InnoSetup --scope user
```

- 세 개 모두 끝나면 **cmd 창을 닫고 새로 엽니다** (새 창이어야 명령이 인식됩니다).
- Inno Setup은 구매자용 설치 파일을 만들 때만 필요합니다.

## 2. 코드 받기 (GitHub)

```
git clone https://github.com/CornorKIM/NestingX.git C:\NestKit
```

- GitHub 로그인 창이 뜨면 CornorKIM 계정으로 직접 로그인합니다 (처음 한 번만).

## 3. 개발 환경 준비

```
cd C:\NestKit
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev,import,admin]"
```

- 잘 됐는지 확인: `.venv\Scripts\python -m pytest` → 전부 통과하면 정상 (약 3분)

## 4. USB 파일 넣기

USB `NestKit 서버로 옮길 파일` 안의 폴더를 아래 위치에 **폴더째** 복사합니다.

| USB 폴더 | 넣을 곳 |
|---|---|
| `NestKit 라이선스 관리` (서명 키·발급 기록) | 서버의 **문서** 폴더 |
| `NestKit 발급 현황` (엑셀) | 서버의 **OneDrive** 폴더 (없으면 **문서** 폴더) |
| `NestKit 작업`, `NestKit 내보내기` | 서버의 **문서** 폴더 |
| `NestKit 홍보 페이지` | 서버의 **문서** 폴더 |

- 프로그램은 탐색기의 '문서' 폴더를 찾아 씁니다. 문서 폴더 위치는 탐색기 왼쪽 '문서' → 우클릭 → 속성 → 위치 탭에서 볼 수 있습니다.

## 5. 라이선스 관리 프로그램 만들기

```
cd C:\NestKit
.venv\Scripts\python -X utf8 tools\build_admin.py
```

- 결과: `C:\NestKit\dist\admin\NestKit_License_Manager.exe`
- 실행해서 업체 목록·발급 기록이 이 PC와 똑같이 보이면 성공입니다.

## 6. 바탕 화면 'NestKit 관리' 폴더 만들기

```
cd C:\NestKit
.venv\Scripts\python -X utf8 tools\make_hub.py
```

- 바로가기(관리 프로그램, 발급 현황 엑셀, 구매자 전달 폴더 등)가 서버 경로에 맞게 새로 만들어집니다.

## 7. (선택) Fusion에서 NestKit 쓰기

서버에 Fusion이 있고 직접 시험해 볼 때만:

```
cd C:\NestKit
.venv\Scripts\python -X utf8 tools\build_addin.py --install
```

- Fusion → 유틸리티 → 추가 기능 → NestKit 실행
- 서버용 라이선스는 따로 발급해야 합니다 (`PC_Info_Request.bat`로 서버 PC 정보를 만든 뒤 관리 프로그램에서 발급).

## 8. (선택) 서버에서 Claude로 작업하기

- Claude 데스크톱 앱을 설치하고 `C:\NestKit` 폴더를 열면, Claude가 `CLAUDE.md`를 읽고 이어서 작업합니다.

## 9. 옮긴 뒤 지킬 것

- **발급은 서버에서만** 합니다. 원래 PC에서는 더 이상 발급하지 않습니다 (두 곳에서 하면 발급 기록이 갈라집니다).
- 작업 전 `git pull`, 작업 후 커밋하고 `git push`.
- USB에는 서명 키가 들어 있습니다. 옮긴 뒤에는 백업용으로 안전한 곳에 보관합니다.
- 경로에 OneDrive가 있어도 클라우드에 올라가지 않습니다. 서명 키·발급 기록은 가끔 USB에 따로 백업합니다.

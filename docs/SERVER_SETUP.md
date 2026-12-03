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
| `NestKit 라이선스 관리` (서명 키·발급 기록) | 서버의 **문서\NestKit** 폴더 |
| `NestKit 발급 현황` (엑셀) | 서버의 **문서\NestKit** 폴더 |
| `NestKit 작업`, `NestKit 내보내기` | 서버의 **문서\NestKit** 폴더 |
| `NestKit 홍보 페이지` | 서버의 **문서\NestKit** 폴더 |

- 문서 안에 `NestKit` 폴더를 만들고 그 안에 넣습니다. 프로그램은 '문서\NestKit' 폴더를 찾아 씁니다 (예전처럼 문서 바로 아래에 있어도 읽습니다). 문서 폴더 위치는 탐색기 왼쪽 '문서' → 우클릭 → 속성 → 위치 탭에서 볼 수 있습니다.

## 5. 라이선스 관리 프로그램 만들기

```
cd C:\NestKit
.venv\Scripts\python -X utf8 tools\build_admin.py
```

- 결과: `C:\NestKit\dist\admin\NestKit_License_Manager.exe`
- 실행해서 업체 목록·발급 기록이 이 PC와 똑같이 보이면 성공입니다.

## 6. 바탕 화면 'NestKit' 폴더 만들기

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

## 9. 라이선스 관리 사이트 (밖에서 브라우저로 발급)

서버에서 사이트를 24시간 돌리고, 어디서든 `https://<서버이름>.<tailnet>.ts.net` 주소로 로그인해서 발급합니다.
접속하는 PC·폰에는 아무것도 설치하지 않습니다.

**9-1. 사이트 전용 폴더** (개발용 `C:\NestKit`과 따로 — 자동 업데이트가 개발 중인 작업을 건드리지 않게)

```
git clone https://github.com/CornorKIM/NestingX.git C:\NestKit-site
cd C:\NestKit-site
py -3.11 -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev,import,admin]"
```

**9-2. 관리자 계정 만들기** (아이디는 admin·root 같은 흔한 이름 불가, 비밀번호 12자 이상)

```
.venv\Scripts\python -m nestadmin.web --data "%USERPROFILE%\Documents\NestKit\NestKit 라이선스 관리" --set-password 원하는아이디
```

- 문서 폴더가 다른 곳이면 `--data` 경로를 그 위치로 바꿉니다 (4번에서 서명 키·licenses.db를 넣은 폴더).
- 시험 실행: `.venv\Scripts\python -m nestadmin.web --data "…"` → 서버 브라우저에서 `http://127.0.0.1:8800` 로그인 확인 → Ctrl+C

**9-3. 서버가 켜질 때 자동 실행** (cmd를 **관리자 권한으로 실행**)

```
cd C:\NestKit-site
.venv\Scripts\python tools\install_admin_web_task.py --data "%USERPROFILE%\Documents\NestKit\NestKit 라이선스 관리"
schtasks /Run /TN "NestKit 관리 사이트"
```

- 등록할 때 이 윈도우 계정의 비밀번호를 묻습니다 (로그온하지 않아도 실행되게).
- 매일 새벽 4시에 GitHub에서 새 코드를 받아 테스트를 통과하면 새 코드로 다시 켭니다. 실패하면 이전 코드로 계속 돌고, 사이트 위쪽에 빨간 경고가 뜹니다. 기록: 데이터 폴더의 `web_update.log`.

**9-4. 밖에서 들어오는 주소 (Tailscale Funnel)**

```
winget install --id Tailscale.Tailscale -e
```

1. 작업 표시줄의 Tailscale 아이콘 → 로그인 (무료 계정)
2. cmd에서: `tailscale funnel --bg 8800`
3. 처음이면 Funnel을 켜는 링크가 나옵니다 → 열어서 허용
4. `tailscale funnel status` 에 나오는 `https://….ts.net` 주소가 사이트 주소입니다.
5. **휴대폰 데이터(와이파이 끔)** 로 그 주소를 열어 로그인되는지 확인합니다.

**9-5. 문제가 생기면**

- 비밀번호를 5번 틀려 잠겼을 때 (15분 뒤 자동으로 풀림, 바로 풀려면 서버 cmd에서):
  `C:\NestKit-site\.venv\Scripts\python -m nestadmin.web --data "…" --unlock 아이디`
- 사이트가 켜져 있는 동안 예전 관리 프로그램(exe)은 "관리 사이트가 실행 중입니다"를 띄우고 닫힙니다 — 발급은 사이트에서.
- 매일 발급 기록 백업: 데이터 폴더 `백업\` (30일치). 접속 기록: `web_access.log`.

## 10. 옮긴 뒤 지킬 것

- **발급은 서버에서만** 합니다 (9번 사이트로 밖에서도). 원래 PC에서는 더 이상 발급하지 않습니다 (두 곳에서 하면 발급 기록이 갈라집니다).
- 작업 전 `git pull`, 작업 후 커밋하고 `git push`.
- USB에는 서명 키가 들어 있습니다. 옮긴 뒤에는 백업용으로 안전한 곳에 보관합니다.
- 경로에 OneDrive가 있어도 클라우드에 올라가지 않습니다. 서명 키·발급 기록은 가끔 USB에 따로 백업합니다.

@echo off
rem NestKit 관리 사이트 — 업데이트 후 실행을 계속 되풀이 (작업 스케줄러가 서버 켜질 때 실행)
rem 사용: admin_web_service.cmd "<데이터 폴더>"
rem 사이트는 매일 04:00에 스스로 끝나고, 여기서 GitHub 새 코드를 받아 테스트를 통과하면 새 코드로 다시 켠다.
chcp 65001 >nul
setlocal
cd /d "%~dp0.."
set "DATA=%~1"
set "LOG=%DATA%\web_update.log"
set PYTHONUTF8=1

:loop
echo ==== %date% %time% 업데이트 시작 >> "%LOG%"
for /f %%c in ('git rev-parse HEAD') do set "OLD=%%c"
set "OK=1"
set "REASON=최신 코드로 실행 중"
git pull --ff-only >> "%LOG%" 2>&1
if errorlevel 1 (
  set "OK=0"
  set "REASON=GitHub에서 새 코드를 받지 못했습니다 — 지금 코드로 실행 중"
)
.venv\Scripts\python -m pip install -q -e ".[dev,import,admin]" >> "%LOG%" 2>&1
.venv\Scripts\python -m pytest tests/test_admin.py tests/test_admin_web.py tests/test_admin_webauth.py tests/test_admin_webdata.py -q >> "%LOG%" 2>&1
if errorlevel 1 (
  git reset --hard %OLD% >> "%LOG%" 2>&1
  .venv\Scripts\python -m pip install -q -e ".[dev,import,admin]" >> "%LOG%" 2>&1
  set "OK=0"
  set "REASON=새 코드가 테스트를 통과하지 못해 이전 버전으로 실행 중입니다"
)
.venv\Scripts\python tools\admin_web_status.py "%DATA%\update.json" %OK% %REASON%
echo ==== %date% %time% 사이트 실행 >> "%LOG%"
.venv\Scripts\python -m nestadmin.web --data "%DATA%" --version-file "%DATA%\update.json" --restart-at 04:00 >> "%LOG%" 2>&1
rem 바로 끝났으면(오류) 30초 쉬고 다시
timeout /t 30 /nobreak >nul
goto loop

@echo off
chcp 65001 >nul
net session >nul 2>&1
if errorlevel 1 (
  echo 관리자 권한으로 다시 엽니다... 'Yes'를 눌러 주세요.
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  goto :eof
)
cd /d "%~dp0..\.."
set PYTHONUTF8=1
echo [서버가 켜질 때 사이트 자동 실행 등록]
echo  - 지금 폴더: %CD%
if /i not "%CD%"=="C:\NestKit-site" (
  echo  ! 이 파일은 C:\NestKit-site\tools\server 에서 실행해야 합니다. 창을 닫고 그 폴더에서 다시 실행하세요.
  goto end
)
echo  - 2번 '사이트 시험 실행' 창이 열려 있으면 먼저 닫으세요.
echo  - 등록할 때 이 윈도우 계정의 로그인 비밀번호를 묻습니다 (입력해도 안 보이는 게 정상).
echo.
".venv\Scripts\python.exe" tools\install_admin_web_task.py
if errorlevel 1 goto fail
schtasks /Run /TN "NestKit 관리 사이트"
echo.
echo 사이트를 켜는 중입니다 (처음엔 업데이트 확인 때문에 1~2분 걸릴 수 있음). 30초 뒤 브라우저를 엽니다.
timeout /t 30 /nobreak >nul
start "" http://127.0.0.1:8800
echo 안 열리면 1~2분 뒤 새로고침(F5) 하세요.
goto end
:fail
echo.
echo 등록하지 못했습니다. 이 창을 사진으로 찍어 보내 주세요.
:end
echo.
pause

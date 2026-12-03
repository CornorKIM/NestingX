@echo off
chcp 65001 >nul
net session >nul 2>&1
if errorlevel 1 (
  echo 관리자 권한으로 다시 엽니다... 'Yes'를 눌러 주세요.
  powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
  goto :eof
)
cd /d "%~dp0..\.."
echo [자동 실행 사이트 다시 켜기]
schtasks /End /TN "NestKit 관리 사이트"
schtasks /Run /TN "NestKit 관리 사이트"
echo.
echo 1~2분 뒤 http://127.0.0.1:8800 을 새로고침해 보세요.
echo.
pause

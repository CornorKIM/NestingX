@echo off
chcp 65001 >nul
cd /d "%~dp0..\.."
set PYTHONUTF8=1
echo [로그인 잠금 풀기]
echo  - 비밀번호를 5번 틀리면 15분 동안 잠깁니다. 기다리지 않고 바로 풀 때 씁니다.
echo  - 비밀번호 자체가 기억나지 않으면 1번으로 새로 정하세요.
echo.
set "NKUSER="
set /p NKUSER=아이디 (예: ycgroup):
if "%NKUSER%"=="" goto end
".venv\Scripts\python.exe" -m nestadmin.web --unlock "%NKUSER%"
:end
echo.
pause

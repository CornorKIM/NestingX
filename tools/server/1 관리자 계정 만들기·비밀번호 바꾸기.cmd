@echo off
chcp 65001 >nul
cd /d "%~dp0..\.."
set PYTHONUTF8=1
echo [관리자 계정 만들기 / 비밀번호 바꾸기]
echo  - 같은 아이디로 다시 하면 비밀번호가 새로 바뀝니다.
echo  - 영문 입력 상태인지(한/영 키), Caps Lock 이 꺼져 있는지 먼저 확인하세요.
echo  - 비밀번호는 12자 이상. 입력해도 화면에 안 보이는 게 정상입니다.
echo.
set "NKUSER="
set /p NKUSER=아이디 (예: ycgroup):
if "%NKUSER%"=="" goto end
".venv\Scripts\python.exe" -m nestadmin.web --set-password "%NKUSER%"
:end
echo.
pause

@echo off
chcp 65001 >nul
cd /d "%~dp0..\.."
set PYTHONUTF8=1
echo [사이트 시험 실행]
echo  - 브라우저가 열리면 로그인해 보세요. 빈 화면이면 새로고침(F5).
echo  - 확인이 끝나면 이 창을 닫으세요 (3번 자동 실행 등록 전에 꼭 닫기).
echo.
start "" http://127.0.0.1:8800
".venv\Scripts\python.exe" -m nestadmin.web
echo.
pause

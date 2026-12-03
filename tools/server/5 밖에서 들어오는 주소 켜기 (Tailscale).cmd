@echo off
chcp 65001 >nul
cd /d "%~dp0..\.."
echo [밖에서 들어오는 주소 켜기 - Tailscale Funnel]
set "TS=C:\Program Files\Tailscale\tailscale.exe"
if not exist "%TS%" (
  echo Tailscale 이 없어서 설치합니다. 약관 확인 질문이 나오면 Y 를 누르세요.
  winget install --id Tailscale.Tailscale -e
  echo.
  echo 설치가 끝나면 작업 표시줄의 Tailscale 아이콘을 눌러 로그인한 뒤, 이 파일을 다시 실행하세요.
  goto end
)
"%TS%" funnel --bg 8800
echo.
echo  - 위에 링크가 나왔다면 브라우저로 열어 Funnel 을 허용한 뒤, 이 파일을 다시 실행하세요.
echo.
"%TS%" funnel status
echo.
echo  - 위의 https://....ts.net 주소가 사이트 주소입니다.
echo  - 휴대폰 와이파이를 끄고(데이터로) 그 주소를 열어, 로그인 + 업체 하나 저장까지 해 보세요.
:end
echo.
pause

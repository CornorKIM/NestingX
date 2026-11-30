@echo off
rem NestKit 라이선스 등록 - .nkey 파일을 더블클릭하면 이 파일이 실행됩니다.
rem 받은 파일을 pending.nkey 로 넣어 두면 NestKit이 확인한 뒤 등록합니다 (이 PC용이 아니면 등록하지 않음).
setlocal
chcp 65001 >nul
echo NestKit 라이선스 등록
echo.
if "%~1"=="" goto :nofile
copy /y "%~1" "%~dp0pending.nkey" >nul
if errorlevel 1 goto :fail
echo 활성화 파일을 받았습니다: %~nx1
echo.
echo Fusion에서 NestKit 패널을 열면 적용됩니다. 이미 열려 있으면 1분 안에 반영됩니다.
echo 패널 오른쪽 위 기간 바에서 사용 기간을 확인하세요.
set "NK_RC=0"
goto :done
:nofile
echo 판매처에서 받은 .nkey 파일을 더블클릭하세요.
set "NK_RC=2"
goto :done
:fail
echo 활성화 파일을 등록하지 못했습니다.
set "NK_RC=1"
:done
echo.
if /i not "%~2"=="nopause" pause
exit /b %NK_RC%

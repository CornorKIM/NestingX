@echo off
rem NestKit admin site service: runs tools\admin_web_service.py (update -> run site, repeat).
rem Keep this file tiny and ASCII-only: git pull may rewrite it while cmd.exe is reading it.
cd /d "%~dp0.."
set PYTHONUTF8=1
".venv\Scripts\python.exe" "tools\admin_web_service.py" %*

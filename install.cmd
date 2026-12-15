@echo off
setlocal
where python >nul 2>&1
if errorlevel 1 (
  echo Install Python 3.10+ and enable Add Python to PATH.
  pause
  exit /b 1
)
python "%~dp0install.py"
set "result=%errorlevel%"
pause
exit /b %result%

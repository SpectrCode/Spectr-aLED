@echo off
setlocal
set "ROOT=%~dp0.."
set "PY=%ROOT%\venv\Scripts\python.exe"
cd /d "%ROOT%\"
if not exist "%PY%" (
  echo venv python not found: %PY%
  pause
  exit /b 1
)
"%PY%" -m pytest tests\test_all.py -v %*
echo.
pause
endlocal

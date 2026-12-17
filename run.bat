@echo off
setlocal
cd /d "%~dp0"

set "PY="
where python >nul 2>nul && set "PY=python"
if not defined PY (
  where py >nul 2>nul && set "PY=py -3"
)
if not defined PY (
  echo [WinPrep] Python 3.10+ not found. Please install Python and add it to PATH.
  exit /b 1
)

rem ---- options ----
if /i "%~1"=="--test" (
  echo [WinPrep] Running unit tests ...
  %PY% -m unittest discover -s tests -v
  exit /b %errorlevel%
)

if /i "%~1"=="--smoke" set "WINPREP_SMOKE=1"
if /i "%~1"=="--debug" set "WINPREP_DEBUG=1"

rem ---- dependency check ----
%PY% -c "import webview" >nul 2>nul
if errorlevel 1 (
  echo [WinPrep] Installing pywebview ...
  %PY% -m pip install -r requirements.txt
  if errorlevel 1 (
    echo [WinPrep] Failed to install dependencies. Run: %PY% -m pip install -r requirements.txt
    exit /b 1
  )
)

echo [WinPrep] Starting GongYu WinPrep ...
%PY% app.py
if errorlevel 1 (
  echo [WinPrep] App exited with an error.
  exit /b 1
)
endlocal

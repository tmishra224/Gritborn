@echo off
rem Starts Gritborn. Double-click this file. The first time, it sets up everything it needs, in this folder only.
setlocal
cd /d "%~dp0"
set "HERE=.venv\Scripts\python.exe"
set "CHECK=import sys, importlib.util as u; sys.exit(not all(map(u.find_spec, ('numpy', 'pymunk', 'pygame'))))"

if exist "%HERE%" "%HERE%" -c "%CHECK%" >nul 2>nul && goto play

set "PY="
for %%P in ("py -3" "python") do if not defined PY %%~P -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul && set "PY=%%~P"
if not defined PY (
    echo Gritborn needs Python 3.11 or newer, and this computer does not seem to have it.
    echo Install it from https://www.python.org/downloads/ and then start this file again.
    pause
    exit /b 1
)
echo Setting up Gritborn. This happens only once and takes a minute or two.
if not exist "%HERE%" %PY% -m venv .venv
"%HERE%" -m pip install --quiet --disable-pip-version-check -e .
if errorlevel 1 (
    echo.
    echo The setup did not finish. Check the internet connection, then start this file again.
    pause
    exit /b 1
)

:play
"%HERE%" main.py %*
if errorlevel 1 pause

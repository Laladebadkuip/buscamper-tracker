@echo off
cd /d "%~dp0"
if exist .venv\Scripts\python.exe goto ready
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
%PY% -m venv .venv
if errorlevel 1 (
  echo Python is niet gevonden. Installeer het via https://www.python.org/downloads/ en vink "Add python.exe to PATH" aan.
  pause
  exit /b 1
)
:ready
.venv\Scripts\python.exe -m pip install --quiet --disable-pip-version-check -r requirements.txt
.venv\Scripts\python.exe server.py --open
pause

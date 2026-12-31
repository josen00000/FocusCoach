@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo FocusCam is not set up yet. Double-click setup.bat first.
  pause
  exit /b 1
)
".venv\Scripts\python.exe" -m focuscam %*
if errorlevel 1 pause

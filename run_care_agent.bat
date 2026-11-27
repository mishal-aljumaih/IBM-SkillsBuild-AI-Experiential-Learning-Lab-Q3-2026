@echo off
setlocal
cd /d "%~dp0"

if exist ".venv\Scripts\python.exe" (
    set "PY_EXE=.venv\Scripts\python.exe"
) else (
    set "PY_EXE=python"
)

echo Starting Eye ^& Body Care Agent (Stats ^& Chat Window)...
"%PY_EXE%" stats_window.py
if errorlevel 1 (
    echo.
    echo App exited with an error. Press any key to close...
    pause >nul
)

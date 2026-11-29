@echo off
setlocal
cd /d "%~dp0"

if exist ".venv\Scripts\pythonw.exe" (
    set "PYW_EXE=.venv\Scripts\pythonw.exe"
) else (
    set "PYW_EXE=pythonw"
)

echo Starting Eye ^& Body Care Agent sensor in the background...
start "" "%PYW_EXE%" core\activity_sensor.py %*
echo Background sensor started. You can close this window.

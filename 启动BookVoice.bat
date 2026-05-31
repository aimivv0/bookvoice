@echo off
cd /d "%~dp0"
title BookVoice

if not exist ".venv\Scripts\python.exe" (
    echo ERROR: .venv not found. Please run setup first.
    pause
    exit /b 1
)

echo Checking port 8000...
powershell -NoProfile -Command "Get-NetTCPConnection -LocalPort 8000 -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }"
ping -n 2 127.0.0.1 >nul

echo Starting BookVoice at http://127.0.0.1:8000
start "" cmd /c "ping -n 4 127.0.0.1 >nul && start http://127.0.0.1:8000"

.venv\Scripts\python.exe web.py --no-browser --once

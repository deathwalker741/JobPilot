@echo off
title JobPilot Web Portal (http://localhost:8000)
cd /d "%~dp0"

if not exist ".venv\Scripts\uvicorn.exe" (
    echo Virtual environment not found. Please run setup.bat first!
    pause
    exit /b 1
)

echo Starting JobPilot Web Portal on http://localhost:8000 ...
start "" "http://localhost:8000"
".venv\Scripts\uvicorn.exe" app.main:app --reload --port 8000
pause

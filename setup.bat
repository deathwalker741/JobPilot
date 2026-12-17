@echo off
title JobPilot — First-Time Setup
cd /d "%~dp0"

echo ============================================================
echo   JobPilot — Clean-Machine Installer ^& Setup Wizard
echo ============================================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo [1/3] Creating Python virtual environment...
    python -m venv .venv
    if errorlevel 1 (
        echo ERROR: Python 3.11+ was not found on PATH.
        echo Please install Python 3.11+ from https://www.python.org/downloads/
        pause
        exit /b 1
    )
)

echo [2/3] Installing dependencies...
".venv\Scripts\pip.exe" install -e ".[dev]"
".venv\Scripts\python.exe" -m playwright install chromium

echo.
echo [3/3] Launching interactive setup wizard...
".venv\Scripts\python.exe" scripts\setup_user.py

pause

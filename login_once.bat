@echo off
cd /d "%~dp0"
"%~dp0.venv\Scripts\python.exe" scripts\linkedin_run.py --wait-for-login --max-posts 15 --max-jobs 20
pause


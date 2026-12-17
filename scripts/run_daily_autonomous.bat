@echo off
cd /d "%~dp0.."
"%~dp0..\.venv\Scripts\python.exe" scripts\linkedin_run.py --max-posts 100 --max-jobs 200 --headless

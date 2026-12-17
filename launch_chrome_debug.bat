@echo off
title JobPilot Debug Chrome
set "PROFILE=%USERPROFILE%\JobPilotChrome"
echo Starting Chrome in Remote Debugging Mode on port 9222...
echo Profile path: %PROFILE%
start "" "C:\Program Files\Google\Chrome\Application\chrome.exe" ^
  --remote-debugging-port=9222 ^
  --remote-debugging-address=127.0.0.1 ^
  --user-data-dir="%PROFILE%" ^
  --no-first-run ^
  about:blank
echo Chrome started! You can keep this window open or close it.
timeout /t 3 >nul


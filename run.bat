@echo off
title BhashaDub AI (PRJ_226) - Video Dubbing Server
cd /d "%~dp0"

echo ======================================================================
echo           BHASHADUB AI (PRJ_226) - VIDEO DUBBING PLATFORM
echo ======================================================================
echo.

:: 1. Free port 5000 if an old instance is still running
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :5000 ^| findstr LISTENING 2^>nul') do taskkill /F /PID %%a >nul 2>&1

:: 2. Detect Python
set "PY=python"
if exist "C:\Users\sange\AppData\Local\Programs\Python\Python314\python.exe" (
    set "PY=C:\Users\sange\AppData\Local\Programs\Python\Python314\python.exe"
)

echo [1/2] Launching server on http://localhost:5000 ...
echo [2/2] Opening browser in 2 seconds...
echo.
echo ======================================================================
echo  * Server is ACTIVE! Keep this window open while using the website.
echo  * To stop the server: Press Ctrl+C or simply close this window.
echo ======================================================================
echo.

:: Open browser after a short delay
start "" powershell -Command "Start-Sleep -Seconds 2; Start-Process 'http://localhost:5000'"

:: Start the production WSGI server
"%PY%" wsgi.py

echo.
echo Server has stopped.
pause

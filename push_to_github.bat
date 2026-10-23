@echo off
setlocal enabledelayedexpansion
title BhashaDub AI - Push to GitHub
cd /d "C:\Users\sange\.gemini\antigravity\scratch\video-dubbing"

set "PATH=%PATH%;C:\Users\sange\AppData\Local\Microsoft\WinGet\Packages\Git.MinGit_Microsoft.Winget.Source_8wekyb3d8bbwe\cmd"

echo ======================================================================
echo            BHASHADUB AI - PUSH PROJECT TO GITHUB
echo ======================================================================
echo.

git remote get-url origin >nul 2>&1
if errorlevel 1 (
    set /p REPO_URL="Enter your GitHub Repository URL (e.g. https://github.com/username/repo.git): "
    git remote add origin !REPO_URL!
)

echo.
echo Staging and committing changes...
git add .
git commit -m "Update BhashaDub AI files" >nul 2>&1

echo Pushing to GitHub (branch: main)...
git push -u origin main

echo.
if errorlevel 1 (
    echo [ERROR] Push failed. Please check your GitHub URL or sign-in permissions.
) else (
    echo [SUCCESS] Project successfully pushed to GitHub!
)
echo.
pause

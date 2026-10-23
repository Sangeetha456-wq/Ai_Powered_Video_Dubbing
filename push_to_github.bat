@echo off
title BhashaDub AI - Push to GitHub
cd /d "C:\Users\sange\.gemini\antigravity\scratch\video-dubbing"

set "PATH=%PATH%;C:\Users\sange\AppData\Local\Microsoft\WinGet\Packages\Git.MinGit_Microsoft.Winget.Source_8wekyb3d8bbwe\cmd;C:\Users\sange\AppData\Local\Microsoft\WinGet\Packages\Git.MinGit_Microsoft.Winget.Source_8wekyb3d8bbwe\ucrt64\bin"

echo ======================================================================
echo            BHASHADUB AI - PUSH PROJECT TO GITHUB
echo ======================================================================
echo.
echo Target Repository: https://github.com/Sangeetha456-wq/Ai_Powered_Video_Dubbing.git
echo Branch:            main
echo.
echo If a GitHub sign-in prompt appears, click "Sign in with your browser".
echo.
echo Pushing to GitHub now...
echo.

git push -u origin main

echo.
if errorlevel 1 (
    echo ======================================================================
    echo  [INFO] If authentication was required:
    echo  1. Select "Sign in with your browser" or provide a GitHub Token.
    echo  2. Then run this file again to complete the push.
    echo ======================================================================
) else (
    echo ======================================================================
    echo  [SUCCESS] Your project has been successfully pushed to GitHub!
    echo  View it at: https://github.com/Sangeetha456-wq/Ai_Powered_Video_Dubbing
    echo ======================================================================
)
echo.
pause

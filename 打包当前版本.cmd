@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
set "OUT=%~dp0..\炉石脚本版本"
if not exist "%OUT%\" mkdir "%OUT%" || goto fail
set "REV="
for /f %%i in ('git rev-list --first-parent --count HEAD') do set "REV=%%i"
if not defined REV goto fail
git status --porcelain >nul || goto fail
for /f "delims=" %%i in ('git status --porcelain') do goto dirty
if %REV% LSS 10 set "REV=0%REV%"
set "FILE=%OUT%\炉石脚本-v%REV%.zip"
if exist "%FILE%" goto exists
git archive --format=zip --output="%FILE%" HEAD || goto fail
echo 已打包到 "%FILE%"
goto done
:exists
echo 此版本已打包，保留原文件 "%FILE%"
goto done
:dirty
echo 有未提交的更改，请先检查并提交后再打包。
git -c core.quotePath=false status --short
:fail
pause
exit /b 1
:done
pause
exit /b 0

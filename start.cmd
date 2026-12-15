@echo off
chcp 65001 >nul
echo [1/3] 正在检查 Python 环境...
cd /d "%~dp0"
set "PY=python"
python -c "import sys;sys.exit(sys.version_info<(3,10))" >nul 2>&1
if errorlevel 1 set "PY=py -3"
%PY% -c "import sys;sys.exit(sys.version_info<(3,10))" >nul 2>&1
if errorlevel 1 (
 echo Please install Python 3.10 or newer first.
 pause
 exit /b 1
)
if not exist ".venv\Scripts\python.exe" (
 echo 首次启动正在创建虚拟环境...
 %PY% -m venv .venv
 if errorlevel 1 goto fail
)
set "PY=.venv\Scripts\python.exe"
echo [2/3] 正在检查依赖...
%PY% -c "import PIL,numpy" >nul 2>&1
if errorlevel 1 (
 echo 正在下载并安装依赖，请等待...
 %PY% -u -m pip install Pillow numpy
 if errorlevel 1 goto fail
)
echo [3/3] 正在启动...
if /i "%~1"=="bg-play" (
 %PY% battlegrounds.py play
) else if /i "%~1"=="bg-background" (
 %PY% battlegrounds.py background
) else if /i "%~1"=="bg" (
 %PY% battlegrounds.py start
) else if /i "%~1"=="bg-auto" (
 %PY% battlegrounds.py auto
) else (
 %PY% menu.py
)
if errorlevel 1 goto fail
exit /b 0
:fail
echo Setup or launch failed. See details above.
pause
exit /b 1

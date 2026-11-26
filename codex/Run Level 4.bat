@echo off
setlocal
cd /d "%~dp0" || exit /b 1

if not exist ".venv\Scripts\python.exe" (
    echo Run Start Console.bat once to prepare the Python environment, then retry.
    pause
    exit /b 1
)

".venv\Scripts\python.exe" -B -m level4-face-management.run
if errorlevel 1 (
    pause
    exit /b 1
)
exit /b 0

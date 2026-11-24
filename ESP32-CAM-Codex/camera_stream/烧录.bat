@echo off
cd /d "%~dp0"

"C:\Espressif\tools\python\v6.1.1\venv\Scripts\python.exe" "%~dp0flash.py"

echo.
pause

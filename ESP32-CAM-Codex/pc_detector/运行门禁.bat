@echo off
cd /d "%~dp0"

set PY=C:\Users\Sulflower\AppData\Local\Programs\Python\Python313\python.exe

echo ============================================================
echo  Level 3 - Face access control (identify)
echo ============================================================
echo.
echo Board IP is shown in serial monitor as "WiFi connected, IP: xxx"
echo.
set /p BOARD="Board IP or URL (default http://172.20.10.3/): "
if "%BOARD%"=="" set BOARD=http://172.20.10.3/

echo.
echo Video window shows: AUTHORIZED / NO ACCESS / UNREGISTERED
echo Only AUTHORIZED opens the door.
echo Press q in the video window to quit.
"%PY%" access.py %BOARD%

echo.
pause

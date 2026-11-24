@echo off
cd /d "%~dp0"

set PY=C:\Users\Sulflower\AppData\Local\Programs\Python\Python313\python.exe

echo ============================================================
echo  ESP32-CAM Face Detection (Level 2)
echo ============================================================
echo.
echo Board IP is shown in serial monitor as:
echo   "WiFi connected, IP: 192.168.x.x"
echo.
echo Usage:
echo   python detect.py http://BOARD_IP/
echo.
echo Example:
echo   python detect.py http://192.168.43.100/
echo.
echo Press q in the video window to quit.
echo ============================================================
echo.

set /p BOARD="Enter board IP or full URL (default http://192.168.4.1/): "
if "%BOARD%"=="" set BOARD=http://192.168.4.1/

"%PY%" detect.py %BOARD%

pause

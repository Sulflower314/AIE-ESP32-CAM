@echo off
cd /d "%~dp0"

set PY=C:\Users\Sulflower\AppData\Local\Programs\Python\Python313\python.exe

echo ============================================================
echo  Level 3 - Enroll a user face
echo ============================================================
echo.
echo Board IP is shown in serial monitor as "WiFi connected, IP: xxx"
echo.
set /p BOARD="Board IP or URL (default http://172.20.10.3/): "
if "%BOARD%"=="" set BOARD=http://172.20.10.3/
set /p UID="User ID 0..7 (0 and 1 recommended): "
if "%UID%"=="" set UID=0
set /p PERM="Permission 1=allow 0=deny (default 1): "
if "%PERM%"=="" set PERM=1
set /p NAME="User name: "
if "%NAME%"=="" set NAME=User%UID%

echo.
echo Look at the camera. Collecting 8 samples...
echo Press q in the video window to abort.
"%PY%" enroll.py %BOARD% %UID% %PERM% "%NAME%"

echo.
pause

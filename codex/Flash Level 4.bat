@echo off
setlocal
cd /d "%~dp0" || exit /b 1

set "AIE_PYTHON=.venv\Scripts\python.exe"
set "AIE_FIRMWARE=level4-face-management\firmware\prebuilt\flasher_args.json"

if /i "%~1"=="--check" (
    "%AIE_PYTHON%" -B -m tools.flash --package "%AIE_FIRMWARE%" --check
    exit /b
)

if not exist "%AIE_PYTHON%" (
    echo Run Start Console.bat once to prepare the Python environment, then retry.
    pause
    exit /b 1
)

echo Level 4 face management firmware
echo For download mode, connect CH340 TXD to U0R in place of the right button.
echo Short IO0 to GND and power on or reset the ESP32-CAM.
echo.
"%AIE_PYTHON%" -B -m tools.flash --package "%AIE_FIRMWARE%" --manual-reset
if errorlevel 1 (
    echo.
    echo Flash failed. Check the message above and close any serial monitor before retrying.
    pause
    exit /b 1
)

echo.
echo Power off, remove the IO0 jumper and disconnect TXD from U0R.
echo Reconnect the right button to U0R, then power on.
pause
exit /b 0

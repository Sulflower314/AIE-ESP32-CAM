@echo off
setlocal
cd /d "%~dp0" || exit /b 1

if not exist ".venv\Scripts\python.exe" (
    echo Preparing the ESP32-CAM console. The first launch needs Internet access.
    py -3.13 -m venv .venv
    if errorlevel 1 goto :failed
)

".venv\Scripts\python.exe" -B -c "import cv2, numpy, PIL, PySide6.QtWidgets, serial, esptool, esp_idf_nvs_partition_gen, keyring.backends.Windows" >nul 2>&1
if errorlevel 1 (
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt
    if errorlevel 1 goto :failed
)

start "" ".venv\Scripts\pythonw.exe" -B -m tools.console
exit /b 0

:failed
echo Could not prepare the console. Install Python 3.13 and check the messages above.
pause
exit /b 1

@echo off
cd /d "%~dp0"

echo ============================================================
echo  Close all face-detection / enroll / access windows
echo ============================================================
echo.
echo This kills only python processes running:
echo   access.py / detect.py / enroll.py
echo Other programs are NOT touched.
echo.

powershell -NoProfile -Command "$p = Get-CimInstance Win32_Process | Where-Object { $_.Name -like 'python*' -and $_.CommandLine -match 'access\.py|detect\.py|enroll\.py' }; if ($p) { $p | ForEach-Object { Write-Host ('  Closing PID ' + $_.ProcessId + ': ' + $_.CommandLine); Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue } } else { Write-Host '  No detection scripts running.' }"

echo.
echo Done.
echo.
echo REMINDER: if a browser tab shows http://172.20.10.x/ video,
echo close that tab too - it also steals the single video stream.
echo.
pause

@echo off
cd /d "%~dp0"

set PY=C:\Users\Sulflower\AppData\Local\Programs\Python\Python313\python.exe

echo ============================================================
echo  Delete ALL enrolled faces
echo ============================================================
echo.
echo This erases every user in the local face store:
echo   %~dp0faces.json
echo.
echo The board keeps no face data, so nothing to clear there.
echo This cannot be undone - you will need to enroll again.
echo.
set /p CONFIRM="Type YES to continue: "
if /I not "%CONFIRM%"=="YES" (
    echo Cancelled. Nothing deleted.
    echo.
    pause
    exit /b
)

echo.
"%PY%" -c "import face_store; face_store.clear(); print('Done. Users left:', len(face_store.load()))"
echo.
pause

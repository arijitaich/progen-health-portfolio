@echo off
echo ========================================
echo   ProGen Health Adherence Platform
echo   Stopping All Services...
echo ========================================
echo.

REM Kill by window title
echo Closing service windows...
taskkill /F /FI "WINDOWTITLE eq Enrichment API - Port 8004*" >nul 2>&1
taskkill /F /FI "WINDOWTITLE eq Backend API - Port 8003*" >nul 2>&1
taskkill /F /FI "WINDOWTITLE eq Frontend - Port 5000*" >nul 2>&1

REM Kill by port (in case window titles don't match)
echo Releasing ports...

REM Kill process on port 8004
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :8004 ^| findstr LISTENING') do (
    echo   Stopping process on port 8004 (PID: %%a)
    taskkill /F /PID %%a >nul 2>&1
)

REM Kill process on port 8003
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :8003 ^| findstr LISTENING') do (
    echo   Stopping process on port 8003 (PID: %%a)
    taskkill /F /PID %%a >nul 2>&1
)

REM Kill process on port 5000
for /f "tokens=5" %%a in ('netstat -aon ^| findstr :5000 ^| findstr LISTENING') do (
    echo   Stopping process on port 5000 (PID: %%a)
    taskkill /F /PID %%a >nul 2>&1
)

echo.
echo ========================================
echo   All services stopped!
echo ========================================
echo.
pause

@echo off
setlocal enabledelayedexpansion

echo ========================================
echo   ProGen Health Adherence Platform
echo   Starting All Services...
echo ========================================
echo.

cd /d "%~dp0"

REM Check if venv exists
if not exist "venv\Scripts\activate.bat" (
    echo [ERROR] Virtual environment not found!
    echo Please run setup.bat first.
    pause
    exit /b 1
)

REM Create a cleanup script that will be called on exit
echo @echo off > "%TEMP%\progen_cleanup.bat"
echo taskkill /F /FI "WINDOWTITLE eq Enrichment API - Port 8004*" ^>nul 2^>^&1 >> "%TEMP%\progen_cleanup.bat"
echo taskkill /F /FI "WINDOWTITLE eq Backend API - Port 8003*" ^>nul 2^>^&1 >> "%TEMP%\progen_cleanup.bat"
echo taskkill /F /FI "WINDOWTITLE eq Frontend - Port 5000*" ^>nul 2^>^&1 >> "%TEMP%\progen_cleanup.bat"
echo REM Also kill by port in case window titles don't match >> "%TEMP%\progen_cleanup.bat"
echo for /f "tokens=5" %%%%a in ('netstat -aon ^| findstr :8004 ^| findstr LISTENING') do taskkill /F /PID %%%%a ^>nul 2^>^&1 >> "%TEMP%\progen_cleanup.bat"
echo for /f "tokens=5" %%%%a in ('netstat -aon ^| findstr :8003 ^| findstr LISTENING') do taskkill /F /PID %%%%a ^>nul 2^>^&1 >> "%TEMP%\progen_cleanup.bat"
echo for /f "tokens=5" %%%%a in ('netstat -aon ^| findstr :5000 ^| findstr LISTENING') do taskkill /F /PID %%%%a ^>nul 2^>^&1 >> "%TEMP%\progen_cleanup.bat"

REM Get the parent directory of the current script location
for %%i in ("%~dp0..") do set "REPO_ROOT=%%~fi"

echo [1/3] Starting Enrichment API (Port 8004)...
start "Enrichment API - Port 8004" cmd /k "cd /d "!REPO_ROOT!\services\enrichment_api" && "!REPO_ROOT!\.venv\Scripts\python.exe" -m uvicorn main:app --host 0.0.0.0 --port 8004"

REM Wait a moment for enrichment API to start
timeout /t 3 /nobreak > nul

echo [2/3] Starting Backend API (Port 8003)...
start "Backend API - Port 8003" cmd /k "cd /d "%~dp0backend" && call ..\venv\Scripts\activate.bat && python -m uvicorn main:app --host 0.0.0.0 --port 8003"

REM Wait a moment for backend to start
timeout /t 3 /nobreak > nul

echo [3/3] Starting Frontend (Port 5000)...
start "Frontend - Port 5000" cmd /k "cd /d "%~dp0frontend" && call ..\venv\Scripts\activate.bat && python -m flask run --host 0.0.0.0 --port 5000"

echo.
echo ========================================
echo   All services started!
echo ========================================
echo.
echo   Enrichment API: http://localhost:8004
echo   Backend API: http://localhost:8003
echo   Frontend: http://localhost:5000
echo ========================================"
echo   Backend API:    http://localhost:8003/docs
echo   Frontend:       http://localhost:5000
echo.
echo   Press ENTER to open the platform in browser...
echo   Press Ctrl+C or close this window to stop all services.
echo.
pause > nul

start http://localhost:5000

echo.
echo ========================================
echo   Platform is running. 
echo   Press any key to STOP all services...
echo ========================================
pause > nul

echo.
echo Stopping all services...
call "%TEMP%\progen_cleanup.bat"
echo All services stopped.
echo.

endlocal

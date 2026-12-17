@echo off
echo ========================================
echo ProGen Health Adherence Platform
echo Full Setup and Launch
echo ========================================

cd /d "%~dp0"

REM Create virtual environment if not exists
if not exist "venv" (
    echo Creating virtual environment...
    python -m venv venv
)

REM Activate virtual environment
call venv\Scripts\activate.bat

REM Install dependencies
echo Installing dependencies...
pip install -r requirements.txt

echo.
echo ========================================
echo Setup complete!
echo.
echo To start the platform:
echo   1. Run start_backend.bat (port 8003)
echo   2. Run start_frontend.bat (port 5000)
echo.
echo Then open http://localhost:5000 in your browser
echo ========================================
echo.

pause

@echo off
echo ========================================
echo ProGen Health Adherence Platform
echo Starting Frontend Server...
echo ========================================

cd /d "%~dp0frontend"

REM Activate virtual environment if exists
if exist "..\venv\Scripts\activate.bat" (
    call "..\venv\Scripts\activate.bat"
)

echo Starting Flask server on port 5000...
set FLASK_APP=app.py
set FLASK_ENV=development
python -m flask run --host 0.0.0.0 --port 5000

pause

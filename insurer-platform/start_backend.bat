@echo off
echo ========================================
echo ProGen Health Adherence Platform
echo Starting Backend Server...
echo ========================================

cd /d "%~dp0backend"

REM Activate virtual environment if exists
if exist "..\venv\Scripts\activate.bat" (
    call "..\venv\Scripts\activate.bat"
)

echo Starting FastAPI server on port 8003...
python -m uvicorn main:app --host 0.0.0.0 --port 8003 --reload

pause

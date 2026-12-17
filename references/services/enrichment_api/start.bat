@echo off
REM ProGen Healthcare AI - Patient Data Enrichment API
REM Startup script for Windows

echo ========================================
echo ProGen Patient Data Enrichment API
echo ========================================
echo.

REM Check if Python is installed
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo ERROR: Python is not installed or not in PATH
    echo Please install Python 3.8 or higher from https://www.python.org/
    pause
    exit /b 1
)

echo [1/4] Checking Python version...
python --version
echo.

REM Check if .env file exists
if not exist ".env" (
    echo WARNING: .env file not found!
    echo.
    echo Please create .env file with your Census API key:
    echo   1. Copy .env.example to .env
    echo   2. Add your Census API key from https://api.census.gov/data/key_signup.html
    echo.
    echo Example:
    echo   CENSUS_API_KEY=your_actual_key_here
    echo.
    pause
    exit /b 1
)

echo [2/4] Environment file found
echo.

REM Check if virtual environment exists
if not exist "venv\" (
    echo Creating virtual environment...
    python -m venv venv
    if %errorlevel% neq 0 (
        echo ERROR: Failed to create virtual environment
        pause
        exit /b 1
    )
    echo Virtual environment created!
    echo.
)

REM Activate virtual environment
echo [3/4] Activating virtual environment...
call venv\Scripts\activate.bat
if %errorlevel% neq 0 (
    echo ERROR: Failed to activate virtual environment
    pause
    exit /b 1
)
echo.

REM Install/upgrade dependencies
echo [4/4] Installing dependencies...
python -m pip install --upgrade pip
pip install -r requirements.txt
if %errorlevel% neq 0 (
    echo ERROR: Failed to install dependencies
    pause
    exit /b 1
)
echo.

echo ========================================
echo Starting API Server...
echo ========================================
echo.
echo API will be available at:
echo   - API Base:      http://localhost:8002
echo   - Interactive:   http://localhost:8002/docs
echo   - ReDoc:         http://localhost:8002/redoc
echo   - Health Check:  http://localhost:8002/health
echo.
echo Press Ctrl+C to stop the server
echo ========================================
echo.

REM Start the FastAPI server
python main.py

REM Deactivate virtual environment on exit
deactivate

@echo off
echo ================================================================
echo ProGen Health - Background Data Fetch Service
echo ================================================================
echo.
echo This will fetch 20 years of environmental data for all ZIP codes.
echo Data types: Climate, Air Pollution, Water Quality
echo.
echo Press Ctrl+C to cancel or any key to continue...
pause > nul

cd /d "%~dp0"
python orchestrator.py %*

echo.
echo ================================================================
echo Fetch complete! Check logs folder for detailed logs.
echo ================================================================
pause

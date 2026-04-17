@echo off
REM Filipino Reading Diagnostic System - Full Stack Startup
REM Run this script to start the application

echo.
echo ========================================
echo  Filipino Reading Diagnostic System
echo  Full Stack Application
echo ========================================
echo.

REM Check if virtual environment is activated
if not defined VIRTUAL_ENV (
    echo Activating virtual environment...
    call .venv\Scripts\activate.bat
)

REM Install dependencies
echo Installing dependencies...
pip install -q flask flask-cors pandas numpy

REM Start the Flask server
echo.
echo Starting Flask server...
echo.
echo ========================================
echo  Server running at http://localhost:5000
echo  Open in browser to access the app
echo ========================================
echo.

python app.py

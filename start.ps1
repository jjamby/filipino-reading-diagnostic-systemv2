# Filipino Reading Diagnostic System - Full Stack Startup
# Run this script to start the application

Write-Host ""
Write-Host "========================================"
Write-Host "  Filipino Reading Diagnostic System"
Write-Host "  Full Stack Application"
Write-Host "========================================"
Write-Host ""

# Activate virtual environment
Write-Host "Activating virtual environment..."
& .\.venv\Scripts\Activate.ps1

# Install dependencies
Write-Host "Installing dependencies..."
pip install -q flask flask-cors pandas numpy

# Start the Flask server
Write-Host ""
Write-Host "Starting Flask server..."
Write-Host ""
Write-Host "========================================"
Write-Host "  Server running at http://localhost:5000"
Write-Host "  Open in browser to access the app"
Write-Host "========================================"
Write-Host ""

python app.py

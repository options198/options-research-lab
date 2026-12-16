@echo off
cd /d "%~dp0"
where py >nul 2>nul || (echo Python launcher not found. & pause & exit /b 1)
py -c "import numpy,pandas,exchange_calendars,scipy,yfinance" >nul 2>nul
if errorlevel 1 (
  echo Installing missing Ameiva Python dependencies...
  py -m pip install -r requirements.txt
  if errorlevel 1 (echo Dependency installation failed. & pause & exit /b 1)
)
py -u start_ameiva.py
if errorlevel 1 pause

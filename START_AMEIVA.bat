@echo off
setlocal
pushd "%~dp0" || (echo Could not open the Ameiva installation folder. & pause & exit /b 1)
set "AMEIVA_ROOT=%CD%"

if not exist "%AMEIVA_ROOT%\requirements.txt" (
  echo ERROR: requirements.txt is missing from the Ameiva installation folder.
  echo Expected: "%AMEIVA_ROOT%\requirements.txt"
  echo.
  echo Make sure you extracted the COMPLETE GitHub ZIP, not just the launcher.
  echo START_AMEIVA.bat and requirements.txt must be in the same folder.
  echo.
  dir /b "%AMEIVA_ROOT%"
  popd
  pause
  exit /b 1
)

if not exist "%AMEIVA_ROOT%\start_ameiva.py" (
  echo ERROR: start_ameiva.py is missing from the Ameiva installation folder.
  echo Expected: "%AMEIVA_ROOT%\start_ameiva.py"
  popd
  pause
  exit /b 1
)

where py >nul 2>nul || (echo Python launcher not found. Install Python 3.11+ with the Python Launcher enabled. & popd & pause & exit /b 1)

py -c "import numpy,pandas,exchange_calendars,scipy,yfinance" >nul 2>nul
if errorlevel 1 (
  echo Installing missing Ameiva Python dependencies...
  py -m pip install -r "%AMEIVA_ROOT%\requirements.txt"
  if errorlevel 1 (echo Dependency installation failed. & popd & pause & exit /b 1)
)

py -c "import numpy,pandas,exchange_calendars,scipy,yfinance" >nul 2>nul
if errorlevel 1 (
  echo Dependency verification failed after installation.
  echo Review the pip error above, then send the full error message.
  popd
  pause
  exit /b 1
)

py -u "%AMEIVA_ROOT%\start_ameiva.py"
set "AMEIVA_EXIT=%ERRORLEVEL%"
popd
if not "%AMEIVA_EXIT%"=="0" pause
exit /b %AMEIVA_EXIT%

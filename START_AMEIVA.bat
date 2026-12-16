@echo off
setlocal
pushd "%~dp0" || (echo Could not open the Ameiva folder. & pause & exit /b 1)
set "AMEIVA_ROOT=%CD%"

REM Never attempt an anonymous GitHub download here: this repository is private.
REM If required files are absent, the user is probably running from ZIP preview.
if not exist "%AMEIVA_ROOT%\requirements.txt" (
  echo.
  echo Ameiva is still inside the ZIP preview or the download was not fully extracted.
  echo.
  echo FIX:
  echo 1. Close this window.
  echo 2. In File Explorer, right-click the downloaded Ameiva ZIP.
  echo 3. Choose "Extract All..." and finish extraction.
  echo 4. Open the newly extracted folder.
  echo 5. Run START_AMEIVA.bat from that folder.
  echo.
  echo These files must be together in the same folder:
  echo   START_AMEIVA.bat
  echo   requirements.txt
  echo   start_ameiva.py
  echo.
  echo Current folder: "%AMEIVA_ROOT%"
  echo.
  dir /b "%AMEIVA_ROOT%"
  popd
  pause
  exit /b 1
)

if not exist "%AMEIVA_ROOT%\start_ameiva.py" (
  echo ERROR: start_ameiva.py is missing from the extracted Ameiva folder.
  echo Re-download the complete ZIP and choose "Extract All...".
  popd
  pause
  exit /b 1
)

where py >nul 2>nul || (
  echo Python launcher not found. Install Python 3.11+ with the Python Launcher enabled.
  popd
  pause
  exit /b 1
)

py -c "import numpy,pandas,exchange_calendars,scipy,yfinance" >nul 2>nul
if errorlevel 1 (
  echo Installing missing Ameiva Python dependencies...
  py -m pip install -r "%AMEIVA_ROOT%\requirements.txt"
  if errorlevel 1 (
    echo Dependency installation failed. Review the pip error above.
    popd
    pause
    exit /b 1
  )
)

py -c "import numpy,pandas,exchange_calendars,scipy,yfinance" >nul 2>nul
if errorlevel 1 (
  echo Dependency verification failed after installation.
  echo Review the pip error above, then send the full error message.
  popd
  pause
  exit /b 1
)

echo Starting Ameiva Terminal...
py -u "%AMEIVA_ROOT%\start_ameiva.py"
set "AMEIVA_EXIT=%ERRORLEVEL%"
popd
if not "%AMEIVA_EXIT%"=="0" pause
exit /b %AMEIVA_EXIT%

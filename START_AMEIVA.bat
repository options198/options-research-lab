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

where py >nul 2>nul
if errorlevel 1 (
  echo ERROR: The Windows Python Launcher "py" was not found.
  echo Install Python 3.13.x 64-bit and include the Python Launcher.
  echo https://www.python.org/downloads/windows/
  popd
  pause
  exit /b 1
)

REM The pinned scientific packages support CPython 3.11-3.13.
REM Prefer 3.13 and never let the launcher silently select Python 3.14/3.15.
set "AMEIVA_PY="
py -3.13 -c "import struct,sys; sys.exit(0 if sys.version_info[:2] == (3,13) and struct.calcsize('P') == 8 else 1)" >nul 2>nul
if not errorlevel 1 set "AMEIVA_PY=py -3.13"

if not defined AMEIVA_PY (
  py -3.12 -c "import struct,sys; sys.exit(0 if sys.version_info[:2] == (3,12) and struct.calcsize('P') == 8 else 1)" >nul 2>nul
  if not errorlevel 1 set "AMEIVA_PY=py -3.12"
)

if not defined AMEIVA_PY (
  py -3.11 -c "import struct,sys; sys.exit(0 if sys.version_info[:2] == (3,11) and struct.calcsize('P') == 8 else 1)" >nul 2>nul
  if not errorlevel 1 set "AMEIVA_PY=py -3.11"
)

if not defined AMEIVA_PY (
  echo.
  echo ERROR: No compatible 64-bit Python installation was found.
  echo.
  echo Ameiva's pinned NumPy, pandas, and SciPy versions require CPython 3.11, 3.12, or 3.13.
  echo Your Python 3.15 installation is too new for this release's pinned packages.
  echo.
  echo Install Python 3.13.x for Windows, 64-bit, from:
  echo https://www.python.org/downloads/windows/
  echo Keep the Python Launcher enabled during installation.
  echo Then run START_AMEIVA.bat again. Python 3.15 can remain installed.
  echo.
  popd
  pause
  exit /b 1
)

echo Using compatible Python:
%AMEIVA_PY% --version

%AMEIVA_PY% -c "import numpy,pandas,exchange_calendars,scipy,yfinance" >nul 2>nul
if errorlevel 1 (
  echo Installing missing Ameiva Python dependencies...
  %AMEIVA_PY% -m pip install -r "%AMEIVA_ROOT%\requirements.txt"
  if errorlevel 1 (
    echo Dependency installation failed. Review the pip error above.
    popd
    pause
    exit /b 1
  )
)

%AMEIVA_PY% -c "import numpy,pandas,exchange_calendars,scipy,yfinance" >nul 2>nul
if errorlevel 1 (
  echo Dependency verification failed after installation.
  echo Review the pip error above, then send the full error message.
  popd
  pause
  exit /b 1
)

echo Starting Ameiva Terminal...
%AMEIVA_PY% -u "%AMEIVA_ROOT%\start_ameiva.py"
set "AMEIVA_EXIT=%ERRORLEVEL%"
popd
if not "%AMEIVA_EXIT%"=="0" pause
exit /b %AMEIVA_EXIT%

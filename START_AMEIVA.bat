@echo off
setlocal
pushd "%~dp0" || (echo Could not open the Ameiva folder. & pause & exit /b 1)
set "AMEIVA_ROOT=%CD%"

REM If Windows launched this file from ZIP preview, the other files are not present.
REM Bootstrap the complete repository into LocalAppData, then run the installed copy.
if not exist "%AMEIVA_ROOT%\requirements.txt" goto BOOTSTRAP
goto START_APP

:BOOTSTRAP
echo.
echo Ameiva is preparing the complete installation.
echo Downloading and extracting the full application into:
echo "%LOCALAPPDATA%\Ameiva"
echo This may take a minute. Please keep this window open.
echo.

where powershell >nul 2>nul
if errorlevel 1 (
  echo ERROR: Windows PowerShell was not found.
  popd
  pause
  exit /b 1
)

powershell -NoProfile -ExecutionPolicy Bypass -Command "& { $ErrorActionPreference='Stop'; $stage=$null; $zip=$null; try { $installRoot=Join-Path $env:LOCALAPPDATA 'Ameiva'; New-Item -ItemType Directory -Path $installRoot -Force | Out-Null; $token=[guid]::NewGuid().ToString('N'); $zip=Join-Path $env:TEMP ('ameiva-'+$token+'.zip'); $stage=Join-Path $installRoot ('stage-'+$token); Invoke-WebRequest -UseBasicParsing -Uri 'https://github.com/options198/options-research-lab/archive/refs/heads/main.zip' -OutFile $zip; Expand-Archive -LiteralPath $zip -DestinationPath $stage -Force; $source=Join-Path $stage 'options-research-lab-main'; foreach($name in @('requirements.txt','start_ameiva.py','START_AMEIVA.bat','noesis_workspace.py')) { if(-not (Test-Path -LiteralPath (Join-Path $source $name))) { throw ('The downloaded package is missing '+$name) } }; $releaseName='release-'+(Get-Date -Format 'yyyyMMdd-HHmmss')+'-'+$token.Substring(0,6); $target=Join-Path $installRoot $releaseName; Move-Item -LiteralPath $source -Destination $target; Remove-Item -LiteralPath $stage -Recurse -Force; Remove-Item -LiteralPath $zip -Force; $launcher=Join-Path $target 'START_AMEIVA.bat'; $cmdArgs='/c ""'+$launcher+'""'; Start-Process -FilePath $env:ComSpec -ArgumentList $cmdArgs -WorkingDirectory $target -WindowStyle Normal; Write-Host 'Complete Ameiva package installed. The app is opening in a new window.' } catch { Write-Host ('AMEIVA SETUP FAILED: '+$_.Exception.Message); if($stage -and (Test-Path -LiteralPath $stage)) { Remove-Item -LiteralPath $stage -Recurse -Force -ErrorAction SilentlyContinue }; if($zip -and (Test-Path -LiteralPath $zip)) { Remove-Item -LiteralPath $zip -Force -ErrorAction SilentlyContinue }; exit 1 } }"
if errorlevel 1 (
  echo.
  echo Automatic setup did not finish. Send a screenshot of this window.
  popd
  pause
  exit /b 1
)

popd
exit /b 0

:START_APP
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

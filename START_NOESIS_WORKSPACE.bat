@echo off
cd /d "%~dp0"
where py >nul 2>nul || (echo Python launcher not found & pause & exit /b 1)
start "NOESIS browser" cmd /c "timeout /t 3 /nobreak >nul & start http://127.0.0.1:8766/"
py -u noesis_workspace.py --port 8766 --collect-context
pause

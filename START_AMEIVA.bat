@echo off
cd /d "%~dp0"
where py >nul 2>nul || (echo Python launcher not found. & pause & exit /b 1)
py -u start_ameiva.py
if errorlevel 1 pause

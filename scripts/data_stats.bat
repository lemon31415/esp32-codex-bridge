@echo off
cd /d "%~dp0.."
"%LOCALAPPDATA%\Programs\Python\Python312\python.exe" scripts\show_stats.py
echo.
pause

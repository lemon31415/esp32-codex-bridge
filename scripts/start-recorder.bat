@echo off
chcp 65001 >nul
cd /d "%~dp0.."
start "" /b "%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe" "desktop_bridge\service\main.py"
echo ?????????????
echo ???: data\research.db
echo ????? scripts\stop-recorder.bat
ping -n 4 127.0.0.1 >nul

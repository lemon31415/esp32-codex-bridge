@echo off
chcp 65001 >nul
cd /d "%~dp0.."
if not exist "data\recorder.pid" (
  echo ?????????????
  pause
  exit /b 0
)
set /p PID=<data\recorder.pid
echo ?????? %PID% ...
taskkill /PID %PID% /F >nul 2>&1
del "data\recorder.pid" >nul 2>&1
echo ????
ping -n 3 127.0.0.1 >nul

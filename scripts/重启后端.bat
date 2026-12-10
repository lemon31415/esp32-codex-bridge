@echo off
chcp 65001 >nul
echo Stopping old shared backend on port 49880 ...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":49880" ^| findstr LISTENING') do (
  taskkill /PID %%a /F >nul 2>&1
  echo   stopped PID %%a
)
ping -n 3 127.0.0.1 >nul
echo.
echo Done. Now reopen Codex desktop.
echo The backend will restart with the new config (web search enabled).
echo.
pause

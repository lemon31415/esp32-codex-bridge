@echo off
chcp 65001 >nul
echo ============================================
echo  ESP32 bridge test 3b - write to existing thread
echo ============================================
"%LOCALAPPDATA%\Programs\Python\Python312\python.exe" "D:\CodexWorkspace\esp32-codex-bridge\run_write_test.py"
echo.
echo Result file: D:\CodexWorkspace\esp32-codex-bridge\bridge-test-result.json
echo Press any key to close this window.
pause >nul

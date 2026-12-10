@echo off
chcp 65001 >nul
cd /d "%~dp0.."

rem 已经运行就不再重复启动
netstat -ano | findstr ":8765" | findstr LISTENING >nul
if not errorlevel 1 (
  echo [提示] 桥接服务已经在运行，无需重复启动。
  ping -n 4 127.0.0.1 >nul
  exit /b
)

rem 注意：必须用 python.exe 而不是 pythonw.exe。
rem 实测 pythonw.exe 收不到板子的 UDP 广播（防火墙只放行了 python.exe）。
set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not exist "%PY%" set "PY=python"
echo 正在启动 ESP32 桥接服务（后台运行，无窗口）...
powershell -NoProfile -WindowStyle Hidden -Command "Start-Process -FilePath '%PY%' -ArgumentList 'desktop_bridge\service\esp32_server.py' -WorkingDirectory '%CD%' -WindowStyle Hidden"
ping -n 6 127.0.0.1 >nul
netstat -ano | findstr ":8765" | findstr LISTENING >nul
if errorlevel 1 (
  echo [失败] 服务未启动，请查看 data\esp32-server.log
) else (
  echo [成功] 服务已在 8765 端口运行，板子会在 10 秒内自动连上
)
ping -n 4 127.0.0.1 >nul

@echo off
chcp 65001 >nul
cd /d "%~dp0.."
start "" "%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe" "scripts\waveform_viewer.py"

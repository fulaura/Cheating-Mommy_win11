@echo off
cd /d "%~dp0"

if exist "%~dp0.venv\Scripts\python.exe" (
    "%~dp0.venv\Scripts\python.exe" "%~dp0rotate_image_device.py"
) else (
    python "%~dp0rotate_image_device.py"
)
pause


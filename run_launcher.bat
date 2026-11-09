@echo off
cd /d "%~dp0"

if exist "%~dp0.venv\Scripts\pythonw.exe" (
    start "" "%~dp0.venv\Scripts\pythonw.exe" "%~dp0launcher\main.py"
) else (
    start "" pythonw "%~dp0launcher\main.py"
)
exit /b 0

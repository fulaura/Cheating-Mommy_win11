@echo off
cd /d "%~dp0"

if exist "%~dp0.venv\Scripts\python.exe" (
    call "%~dp0.venv\Scripts\activate.bat"
    "%~dp0.venv\Scripts\python.exe" main.py %*
) else (
    echo [Warning] .venv not found, using system Python...
    python main.py %*
)

if errorlevel 1 (
    echo.
    echo Application exited with an error.
    pause
)

@echo off
title Mommy Tool - Device Server
cd /d "%~dp0"

if exist "%~dp0.venv\Scripts\python.exe" (
    call "%~dp0.venv\Scripts\activate.bat"
    "%~dp0.venv\Scripts\python.exe" mommy_tool.py %*
) else (
    echo [Warning] .venv not found, using system Python...
    python mommy_tool.py %*
)

if errorlevel 1 (
    echo.
    echo Mommy Tool exited with an error.
    pause
)


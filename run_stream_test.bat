@echo off
title Mommy Tool - Camera Alignment & Stream Studio
cd /d "%~dp0"

if exist "%~dp0.venv\Scripts\python.exe" (
    call "%~dp0.venv\Scripts\activate.bat"
    "%~dp0.venv\Scripts\python.exe" device\server_2.py %*
) else (
    echo [Warning] .venv not found, using system Python...
    python device\server_2.py %*
)

if errorlevel 1 (
    echo.
    echo Stream server exited with an error.
    pause
)


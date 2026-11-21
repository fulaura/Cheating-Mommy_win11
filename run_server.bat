@echo off
title Cheating Mommy - Universal AI Server
if exist "%~dp0.venv\Scripts\python.exe" (
    "%~dp0.venv\Scripts\python.exe" "%~dp0server\main.py" %*
) else (
    python "%~dp0server\main.py" %*
)
pause

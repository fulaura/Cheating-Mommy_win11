@echo off
setlocal EnableExtensions
cd /d "%~dp0"

set "WITH_BUILD=1"
set "WITH_SERVER=0"
set "WITH_TELEGRAM=0"
set "WITH_ALL=0"

:parse_args
if "%~1"=="" goto :args_done
if /i "%~1"=="--help" goto :usage
if /i "%~1"=="-h" goto :usage
if "%~1"=="/?" goto :usage
if /i "%~1"=="--minimal" (
    set "WITH_BUILD=0"
    shift
    goto :parse_args
)
if /i "%~1"=="--server" (
    set "WITH_SERVER=1"
    shift
    goto :parse_args
)
if /i "%~1"=="--telegram" (
    set "WITH_TELEGRAM=1"
    shift
    goto :parse_args
)
if /i "%~1"=="--all" (
    set "WITH_ALL=1"
    shift
    goto :parse_args
)
echo [Error] Unknown option: %~1
echo Run "%~nx0 --help" to see supported options.
exit /b 1

:args_done
echo ====================================================
echo   Cheating Mommy - Environment Setup (uv)
echo ====================================================
echo.

where uv >nul 2>nul
if errorlevel 1 (
    if exist "%USERPROFILE%\.local\bin\uv.exe" (
        set "PATH=%USERPROFILE%\.local\bin;%PATH%"
    ) else (
        echo [1/3] Installing uv Python package manager...
        powershell -NoProfile -ExecutionPolicy ByPass -Command "irm https://astral.sh/uv/install.ps1 | iex"
        if errorlevel 1 (
            echo [Error] Failed to install uv automatically.
            echo Install manually from https://docs.astral.sh/uv/getting-started/installation/
            exit /b 1
        )
        set "PATH=%USERPROFILE%\.local\bin;%PATH%"
    )
)

where uv >nul 2>nul
if errorlevel 1 (
    echo [Error] uv is still not available on PATH after installation.
    exit /b 1
)

for /f "delims=" %%V in ('uv --version') do echo [OK] Using %%V

set "EXTRA_ARGS="
if "%WITH_ALL%"=="1" (
    set "EXTRA_ARGS=--all-extras"
) else (
    if "%WITH_BUILD%"=="1" set "EXTRA_ARGS=%EXTRA_ARGS% --extra build"
    if "%WITH_SERVER%"=="1" set "EXTRA_ARGS=%EXTRA_ARGS% --extra server"
    if "%WITH_TELEGRAM%"=="1" set "EXTRA_ARGS=%EXTRA_ARGS% --extra telegram"
)

echo.
echo [2/3] Syncing .venv (Python 3.12%EXTRA_ARGS%)...
uv sync --python 3.12 %EXTRA_ARGS%
if errorlevel 1 (
    echo [Error] uv sync failed.
    exit /b 1
)

echo.
echo [3/3] Checking local configuration templates...
if not exist "defaults.py" (
    if exist "defaults.example.py" (
        copy /y "defaults.example.py" "defaults.py" >nul
        echo [Created] defaults.py from defaults.example.py
    )
) else (
    echo [Keep] defaults.py already exists
)

if not exist "dev_keys.json" (
    if exist "dev_keys.example.json" (
        copy /y "dev_keys.example.json" "dev_keys.json" >nul
        echo [Created] dev_keys.json from dev_keys.example.json
    )
) else (
    echo [Keep] dev_keys.json already exists
)

if "%WITH_TELEGRAM%"=="1" goto :check_tg_env
if "%WITH_ALL%"=="1" goto :check_tg_env
goto :setup_done

:check_tg_env
if not exist "telegram_server\.env" (
    if exist "telegram_server\.env.example" (
        copy /y "telegram_server\.env.example" "telegram_server\.env" >nul
        echo [Created] telegram_server\.env from telegram_server\.env.example
    )
) else (
    echo [Keep] telegram_server\.env already exists
)

:setup_done
echo.
echo ====================================================
echo   Setup Complete!
echo ====================================================
echo Next steps:
echo   - Launcher GUI : run_launcher.bat
echo   - Desktop App  : run_app.bat
echo   - Device Tool  : run_mommy_tool.bat
echo   - Build EXEs   : build.bat (requires C++ Build Tools + Inno Setup)
echo.
exit /b 0

:usage
echo Usage: %~nx0 [options]
echo.
echo Options:
echo   (default)    Install core runtime + build toolchain (Cython, PyInstaller)
echo   --minimal    Install core runtime dependencies only
echo   --server     Also install Cloud Run AI proxy server dependencies
echo   --telegram   Also install Telegram Bot ^& Mini App server dependencies
echo   --all        Install core + build + server + telegram dependencies
echo   --help, -h   Show this help message
exit /b 0

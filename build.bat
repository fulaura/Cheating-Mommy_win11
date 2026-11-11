@echo off

echo "Compiling tools..."
g++ -std=c++17 -O2 -static -static-libgcc -static-libstdc++ -o tools\update_credentials.exe tools\update_credentials.cpp
g++ -std=c++17 -O2 -static -static-libgcc -static-libstdc++ -o tools\crop_region.exe tools\crop_region.cpp
g++ -std=c++17 -O2 -static -static-libgcc -static-libstdc++ -o tools\hotkey_configuration.exe tools\hotkey_configuration.cpp -luser32
g++ -std=c++17 -O2 -static -static-libgcc -static-libstdc++ -o tools\fix_config.exe tools\fix_config.cpp

set "APP_NAME=Cheating Mommy"
set "APP_VERSION="

if exist "app.txt" (
    for /f "usebackq tokens=1,* delims==" %%A in ("app.txt") do (
        if /i "%%A"=="APP_NAME" set "APP_NAME=%%B"
        if /i "%%A"=="APP_VERSION" set "APP_VERSION=%%B"
    )
)

if not "%~1"=="" (
    set "APP_VERSION=%~1"
    (
        echo APP_NAME=%APP_NAME%
        echo APP_VERSION=%~1
    ) > app.txt
    echo [Version] Updated app.txt to version: %~1
)

if "%APP_VERSION%"=="" set "APP_VERSION=1.3.1"
echo [Build] Target: %APP_NAME% v%APP_VERSION%

(
    echo #define AppName "%APP_NAME%"
    echo #define AppVersion "%APP_VERSION%"
) > app_meta.iss

call "%~dp0.venv\Scripts\activate.bat"
call "%~dp0.venv\Scripts\python.exe" -m PyInstaller --onefile --noconsole --icon icon.ico --name "%APP_NAME%" --add-data "app.txt;." --clean main.py
call "%~dp0.venv\Scripts\python.exe" -m PyInstaller --onefile --console  --icon icon.ico --name "%APP_NAME%_console" --add-data "app.txt;." --clean main.py
call "%~dp0.venv\Scripts\python.exe" -m PyInstaller --onefile --console  --icon icon.ico --name "Mommy Tool" --add-data "app.txt;." --hidden-import "uvicorn.logging" --hidden-import "uvicorn.loops" --hidden-import "uvicorn.loops.auto" --hidden-import "uvicorn.protocols" --hidden-import "uvicorn.protocols.http" --hidden-import "uvicorn.protocols.http.auto" --hidden-import "uvicorn.lifespan" --hidden-import "uvicorn.lifespan.on" --clean mommy_tool.py
call "%~dp0.venv\Scripts\python.exe" -m PyInstaller --onefile --noconsole --icon launcher\launcher_icon.ico --name "%APP_NAME% Launcher" --add-data "launcher\web;launcher\web" --add-data "launcher\launcher_icon.ico;launcher" --add-data "app.txt;." --clean launcher\main.py
call "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" "installer.iss"


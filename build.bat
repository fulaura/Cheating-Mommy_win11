@echo off

echo "Compiling hardened tools..."
g++ -std=c++17 -O3 -s -fvisibility=hidden -fno-ident -ffunction-sections -fdata-sections -Wl,--gc-sections -Wl,--strip-all -static -static-libgcc -static-libstdc++ -o tools\update_credentials.exe tools\update_credentials.cpp -lcrypt32
if errorlevel 1 exit /b 1
g++ -std=c++17 -O3 -s -fvisibility=hidden -fno-ident -ffunction-sections -fdata-sections -Wl,--gc-sections -Wl,--strip-all -static -static-libgcc -static-libstdc++ -o tools\crop_region.exe tools\crop_region.cpp
if errorlevel 1 exit /b 1
g++ -std=c++17 -O3 -s -fvisibility=hidden -fno-ident -ffunction-sections -fdata-sections -Wl,--gc-sections -Wl,--strip-all -static -static-libgcc -static-libstdc++ -o tools\hotkey_configuration.exe tools\hotkey_configuration.cpp -luser32
if errorlevel 1 exit /b 1
g++ -std=c++17 -O3 -s -fvisibility=hidden -fno-ident -ffunction-sections -fdata-sections -Wl,--gc-sections -Wl,--strip-all -static -static-libgcc -static-libstdc++ -o tools\fix_config.exe tools\fix_config.cpp
if errorlevel 1 exit /b 1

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

if "%APP_VERSION%"=="" set "APP_VERSION=2.1.0"
echo [Build] Target: %APP_NAME% v%APP_VERSION%

(
    echo #define AppName "%APP_NAME%"
    echo #define AppVersion "%APP_VERSION%"
) > app_meta.iss

call "%~dp0.venv\Scripts\activate.bat"
call "%~dp0.venv\Scripts\python.exe" tools\build_protected.py --app-name "%APP_NAME%"
if errorlevel 1 exit /b 1
call "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" "installer.iss"
if errorlevel 1 exit /b 1


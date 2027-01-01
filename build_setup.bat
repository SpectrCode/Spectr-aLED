@echo off
rem Full build chain for the Spectr_aLED installer:
rem   1) all native DLLs via CMake (build_dlls_cmake.bat)
rem   2) Spectr_aLED.exe via PyInstaller (onedir: exe + dll libs in one folder)
rem   3) installer EXE via Inno Setup (max compression, folder install, uninstaller)
rem   4) SHA256SUMS.txt checksum next to each installer EXE
rem Output: dist\Spectr_aLED_Setup.exe + SHA256SUMS.txt

setlocal enabledelayedexpansion
set "SCRIPT_DIR=%~dp0"

cd /d "%SCRIPT_DIR%"

echo ========================================
echo Spectr_aLED full installer build
echo ========================================
echo.

rem ---- locate pyinstaller (venv first) ----
set "PYINSTALLER=%SCRIPT_DIR%venv\Scripts\pyinstaller.exe"
if not exist "%PYINSTALLER%" (
    where pyinstaller >nul 2>nul
    if errorlevel 1 (
        echo [ERROR] pyinstaller not found in venv or PATH.
        echo Activate the venv or install pyinstaller.
        pause
        exit /b 1
    )
    set "PYINSTALLER=pyinstaller"
)

rem ---- locate Inno Setup compiler ----
set "ISCC=C:\Program Files\Inno Setup 7\ISCC.exe"
if not exist "%ISCC%" set "ISCC=C:\Program Files\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" (
    echo [ERROR] Inno Setup compiler not found. Install Inno Setup 6 or 7.
    pause
    exit /b 1
)

echo [1/4] Building DLLs via CMake...
call "%SCRIPT_DIR%build_dlls_cmake.bat"
if errorlevel 1 (
    echo [ERROR] DLL build failed.
    pause
    exit /b 1
)
echo.

echo [2/4] Building app EXE via PyInstaller...
"%PYINSTALLER%" --clean --noconfirm "%SCRIPT_DIR%build\Spectr_aLED.spec"
if errorlevel 1 (
    echo [ERROR] PyInstaller build failed.
    pause
    exit /b 1
)
if not exist "%SCRIPT_DIR%dist\Spectr_aLed\Spectr_aLED.exe" (
    echo [ERROR] dist\Spectr_aLed\Spectr_aLED.exe not found after PyInstaller.
    pause
    exit /b 1
)
echo.

echo [3/4] Building installer via Inno Setup...
"%ISCC%" "%SCRIPT_DIR%build\installer.iss"
if errorlevel 1 (
    echo [ERROR] Installer build failed.
    pause
    exit /b 1
)

rem ---- duplicate the installer next to this script ----
set "COPIED=0"
copy /y "%SCRIPT_DIR%dist\Spectr_aLED_Setup.exe" "%SCRIPT_DIR%Spectr_aLED_Setup.exe" >nul
if errorlevel 1 (
    echo [WARN] Installer built, but the copy next to the script failed.
) else (
    set "COPIED=1"
    echo [OK] Installer copied to: %SCRIPT_DIR%Spectr_aLED_Setup.exe
)
echo.

echo [4/4] Writing SHA256SUMS.txt...
call :write_sha256sums "%SCRIPT_DIR%dist\Spectr_aLED_Setup.exe"
if "%COPIED%"=="1" call :write_sha256sums "%SCRIPT_DIR%Spectr_aLED_Setup.exe"

echo.
echo [OK] Installer created: %SCRIPT_DIR%dist\Spectr_aLED_Setup.exe
echo [OK] Checksums written to SHA256SUMS.txt next to the installer EXE
pause
endlocal
exit /b 0

rem ---- writes SHA256SUMS.txt (sha256sum format) into the folder of %~1 ----
:write_sha256sums
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='Stop'; $f=Get-Item -LiteralPath '%~1'; $h=(Get-FileHash -LiteralPath $f.FullName -Algorithm SHA256).Hash.ToLower(); Set-Content -LiteralPath (Join-Path $f.DirectoryName 'SHA256SUMS.txt') -Value ($h + '  ' + $f.Name) -Encoding ascii"
if errorlevel 1 (
    echo [WARN] Failed to create SHA256SUMS.txt for %~nx1
) else (
    echo [OK] SHA256SUMS.txt written next to %~nx1
)
goto :eof

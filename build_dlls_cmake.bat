@echo off
rem Build all DLLs via CMake: capture_bridge.dll, spectr_proc.dll.
rem Output goes to dll\ - the same folder the app loads them from,
rem like dll\build_*_dll.bat does.

setlocal enabledelayedexpansion
set "SCRIPT_DIR=%~dp0"

cd /d "%SCRIPT_DIR%"

where cmake >nul 2>nul
if errorlevel 1 (
    echo [ERROR] cmake not found in PATH. Install CMake.
    exit /b 1
)

rem vcvars64 is needed when cl.exe is not in PATH (e.g. Ninja generator).
rem For the Visual Studio generator CMake finds the compiler itself.
where cl >nul 2>nul
if not errorlevel 1 goto :have_cl

set "VCVARS="
if exist "C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat" set "VCVARS=C:\Program Files\Microsoft Visual Studio\2022\Community\VC\Auxiliary\Build\vcvars64.bat"
if not defined VCVARS if exist "C:\Program Files\Microsoft Visual Studio\2022\Professional\VC\Auxiliary\Build\vcvars64.bat" set "VCVARS=C:\Program Files\Microsoft Visual Studio\2022\Professional\VC\Auxiliary\Build\vcvars64.bat"
if not defined VCVARS if exist "C:\Program Files\Microsoft Visual Studio\2022\Enterprise\VC\Auxiliary\Build\vcvars64.bat" set "VCVARS=C:\Program Files\Microsoft Visual Studio\2022\Enterprise\VC\Auxiliary\Build\vcvars64.bat"
if not defined VCVARS if exist "C:\Program Files\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" set "VCVARS=C:\Program Files\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
if not defined VCVARS if exist "C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat" set "VCVARS=C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Auxiliary\Build\vcvars64.bat"
if not defined VCVARS if exist "C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools\VC\Auxiliary\Build\vcvars64.bat" set "VCVARS=C:\Program Files (x86)\Microsoft Visual Studio\18\BuildTools\VC\Auxiliary\Build\vcvars64.bat"

if not defined VCVARS (
    echo [ERROR] cl.exe not found and vcvars64.bat missing. Install VS Build Tools with the C++ workload.
    exit /b 1
)
call "!VCVARS!"
if errorlevel 1 (
    echo [ERROR] vcvars64.bat failed
    exit /b 1
)

:have_cl
set "BUILD_DIR=%SCRIPT_DIR%build\cmake-dll"

cmake -S "%SCRIPT_DIR%dll" -B "%BUILD_DIR%" -DCMAKE_BUILD_TYPE=Release
if errorlevel 1 (
    echo [ERROR] cmake configure failed
    exit /b 1
)

cmake --build "%BUILD_DIR%" --config Release
if errorlevel 1 (
    echo [ERROR] build failed
    exit /b 1
)

echo [OK] All DLLs built:
dir /b "%SCRIPT_DIR%dll\*.dll"
endlocal

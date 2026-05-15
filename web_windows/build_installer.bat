@echo off
setlocal
cd /d %~dp0

set APP_VERSION=%CLINOSTAT_APP_VERSION%
if "%APP_VERSION%"=="" set APP_VERSION=0.1.0

if not exist dist\ClinostatController\ClinostatController.exe (
  echo [INFO] PyInstaller output not found. Building app bundle first...
  call build_windows.bat
  if errorlevel 1 exit /b 1
)

set ISCC_BIN=
if exist "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe" set ISCC_BIN=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe
if exist "%ProgramFiles%\Inno Setup 6\ISCC.exe" set ISCC_BIN=%ProgramFiles%\Inno Setup 6\ISCC.exe
if "%ISCC_BIN%"=="" set ISCC_BIN=ISCC.exe

echo [INFO] Using Inno Setup compiler: %ISCC_BIN%
"%ISCC_BIN%" /DMyAppVersion=%APP_VERSION% /DMyDistDir=dist\ClinostatController installer\ClinostatController.iss
if errorlevel 1 exit /b 1

echo.
echo Installer build complete: installer_output\

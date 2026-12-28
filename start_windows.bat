@echo off
title Tov-Invoice
setlocal EnableDelayedExpansion

:: Ensure we are running inside the script directory
cd /d "%~dp0"

echo =========================================================================
echo                    TOV-INVOICE
echo =========================================================================
echo.

:: 1. Detect Python Runtime
if exist "runtime\python.exe" (
    echo [OK] Using bundled portable Windows runtime.
    set "PY_CMD=runtime\python.exe"
) else (
    where python >nul 2>nul
    if !errorlevel! equ 0 (
        echo [OK] Using system Python installation.
        set "PY_CMD=python"
    ) else (
        echo.
        echo [ERROR] No Python runtime found!
        echo Please keep the "runtime" folder in the same directory as this script.
        echo.
        pause
        exit /b 1
    )
)

:: 2. Check Database Files
if not exist "data\example.db" (
    echo [ERROR] Database file not found: data\example.db
    echo Please make sure example.db is located in the data folder.
    pause
    exit /b 1
)

echo.
echo Launching Tov-Invoice server...
echo -------------------------------------------------------------------------
echo   Local PC Access:     http://localhost:5000
echo -------------------------------------------------------------------------
echo.
echo (Keep this window open while using the application)
echo.

:: Launch the default web browser after 1 second delay
start "" cmd /c "timeout /t 1 /nobreak >nul & start http://localhost:5000"

:: Start the Python server
%PY_CMD% app.py

:: If the server exits, do not close the window immediately
if %errorlevel% neq 0 (
    echo.
    echo [NOTICE] Server process exited with code %errorlevel%.
    pause
)

@echo off
title Configure Windows Firewall for Tov-Invoice
echo =========================================================================
echo       Configuring Windows Firewall for Tov-Invoice (Port 5000)
echo =========================================================================
echo.

:: Check for Administrative rights
net session >nul 2>&1
if %errorLevel% neq 0 (
    echo [NOTICE] Requesting Administrator permissions...
    powershell -Command "Start-Process '%~f0' -Verb RunAs"
    exit /b
)

echo Adding inbound rule for port 5000...
netsh advfirewall firewall add rule name="Tov-Invoice System (Port 5000)" dir=in action=allow protocol=TCP localport=5000 profile=private,domain

echo.
if %errorlevel% equ 0 (
    echo [SUCCESS] Windows Firewall has been configured!
    echo Other devices on your local office network / Wi-Fi can now connect.
) else (
    echo [ERROR] Failed to add firewall rule. Please run this script as Administrator.
)

echo.
pause

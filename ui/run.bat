@echo off
cd /d "%~dp0"
if not exist "dist\win-unpacked\Agent Bridge.exe" (
    echo First launch: building app...
    call npm install
    call npm run dist:win
)
start "" "dist\win-unpacked\Agent Bridge.exe"

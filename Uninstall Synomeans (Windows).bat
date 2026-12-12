@echo off
rem Removes the Synomeans Windows app. See README.md.
if exist "%LOCALAPPDATA%\Synomeans\app\uninstall.ps1" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%LOCALAPPDATA%\Synomeans\app\uninstall.ps1"
) else (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0desktop\uninstall.ps1"
)
pause

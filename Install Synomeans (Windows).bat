@echo off
rem Installs the Synomeans Windows app for you (no admin rights needed). See README.md.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0desktop\install.ps1"
pause

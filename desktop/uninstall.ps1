# Removes Synomeans for the current Windows user.
#
#   Double-click "Uninstall Synomeans (Windows).bat" in the main folder, or run:
#   powershell -ExecutionPolicy Bypass -File desktop\uninstall.ps1
param(
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA "Synomeans"),
    [switch]$KeepSettings
)
$ErrorActionPreference = "Continue"
Write-Host ""
Write-Host "Removing Synomeans..." -ForegroundColor Cyan

# stop it if it's running (from this install, or from a copy run straight from the download)
Get-CimInstance Win32_Process -Filter "Name like 'python%'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -and $_.CommandLine -like "*Synomeans.pyw*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Milliseconds 500

# start with Windows
Remove-ItemProperty -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run" -Name "Synomeans" -ErrorAction SilentlyContinue

# shortcuts
foreach ($lnk in @(
    (Join-Path ([Environment]::GetFolderPath("Programs")) "Synomeans.lnk"),
    (Join-Path ([Environment]::GetFolderPath("Desktop")) "Synomeans.lnk"))) {
    Remove-Item -Force $lnk -ErrorAction SilentlyContinue
}

# the app and its Python environment
if (Test-Path $InstallDir) { Remove-Item -Recurse -Force $InstallDir -ErrorAction SilentlyContinue }

# settings, word history and saved AI keys
$data = Join-Path $env:APPDATA "Synomeans"
if ((Test-Path $data) -and -not $KeepSettings) {
    $answer = Read-Host "Also delete your settings, word history and saved AI keys? [y/N]"
    if ($answer -match '^[Yy]') { Remove-Item -Recurse -Force $data -ErrorAction SilentlyContinue }
}

Write-Host ""
Write-Host "Synomeans has been removed." -ForegroundColor Green
Write-Host ""

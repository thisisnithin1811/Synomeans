# Builds Synomeans for distribution:
# Output goes to %LOCALAPPDATA%\SynomeansBuild (kept out of OneDrive):
#   1. dist\Synomeans\Synomeans.exe      (PyInstaller, no Python needed on the user's PC)
#   2. dist\SynomeansSetup.exe           (Inno Setup installer, if Inno Setup 6 is installed)
#   3. signs both, if you pass -CertThumbprint (REQUIRED for Windows 11 Smart App Control,
#      and stops SmartScreen "unknown publisher" warnings)
#
#   powershell -ExecutionPolicy Bypass -File packaging\build.ps1 [-CertThumbprint <thumbprint>]
param([string]$CertThumbprint = "")
$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root
$out = Join-Path $env:LOCALAPPDATA "SynomeansBuild"
New-Item -ItemType Directory -Force $out | Out-Null

# a clean, isolated environment so only what Synomeans needs is bundled
$venv = Join-Path $out ".venv"
if (-not (Test-Path "$venv\Scripts\python.exe")) { python -m venv $venv }
$py = "$venv\Scripts\python.exe"
& $py -m pip install --quiet --upgrade pip
& $py -m pip install --quiet -r requirements.txt pyinstaller
# pre-generate the UI Automation COM wrappers so they ship inside the exe
& $py -c "import comtypes.client; comtypes.client.GetModule('UIAutomationCore.dll')"

& $py -m PyInstaller --noconfirm --clean --windowed --name Synomeans `
  --distpath "$out\dist" --workpath "$out\build" --specpath $out `
  --exclude-module tkinter `
  --icon "$root\synomeans\assets\icon.ico" `
  --add-data "$root\synomeans\assets;synomeans\assets" `
  --add-data "$root\synomeans\data;synomeans\data" `
  --collect-binaries onnxruntime `
  --add-data "$root\synomeans\ocr_helper.ps1;synomeans" `
  --collect-submodules comtypes.gen `
  --hidden-import comtypes.stream `
  "$root\Synomeans.pyw"

$sign = { param($file)
  if ($CertThumbprint) {
    signtool sign /sha1 $CertThumbprint /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 $file
  }
}
& $sign "$out\dist\Synomeans\Synomeans.exe"

$iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (Test-Path $iscc) {
  & $iscc "/DDistDir=$out\dist" "packaging\installer.iss"
  & $sign "$out\dist\SynomeansSetup.exe"
  Write-Host "Installer: $out\dist\SynomeansSetup.exe"
} else {
  Write-Host "Inno Setup 6 not found - skipped the installer. App folder: $out\dist\Synomeans"
}

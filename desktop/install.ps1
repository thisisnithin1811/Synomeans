# Installs Synomeans for the current Windows user (no admin rights needed).
#
#   Double-click "Install Synomeans (Windows).bat" in the main folder, or run:
#   powershell -ExecutionPolicy Bypass -File desktop\install.ps1
#
# What it does:
#   1. finds Python 3.11+ (offers to install Python 3.12 with winget if it's missing)
#   2. copies the app to %LOCALAPPDATA%\Synomeans\app
#   3. creates a private Python environment there and installs the libraries the app needs
#   4. adds Synomeans to the Start menu and the desktop, and starts it
# Run it again at any time to update to a newer download. Settings and history are kept.
param(
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA "Synomeans"),
    [switch]$NoShortcuts,
    [switch]$NoLaunch
)
$ErrorActionPreference = "Stop"
$src = $PSScriptRoot
$appDir = Join-Path $InstallDir "app"
$venv = Join-Path $InstallDir "venv"

function Say($text, $color = "Gray") { Write-Host $text -ForegroundColor $color }
function Fail($text) {
    Say ""
    Say $text "Red"
    Say ""
    exit 1
}

Say ""
Say "Installing Synomeans..." "Cyan"
Say ""

# Files downloaded as a ZIP are marked "from the internet"; unmark ours so Windows lets them run.
Get-ChildItem -Path (Split-Path $src -Parent) -Recurse -File -ErrorAction SilentlyContinue |
    Unblock-File -ErrorAction SilentlyContinue

# ---- 1. Python 3.11 or newer ---------------------------------------------------------------
function Test-Python($exe, [string[]]$pre = @()) {
    try {
        $v = & $exe @pre -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
        if ($LASTEXITCODE -eq 0 -and $v -match '^3\.(\d+)$' -and [int]$Matches[1] -ge 11) { return $true }
    } catch { }
    return $false
}

$py = $null; $pyArgs = @()
foreach ($ver in @("3.12", "3.13", "3.11", "3.14")) {
    if ((Get-Command py -ErrorAction SilentlyContinue) -and (Test-Python "py" @("-$ver"))) { $py = "py"; $pyArgs = @("-$ver"); break }
}
if (-not $py) {
    foreach ($cand in @(
        "python",
        (Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"),
        (Join-Path $env:LOCALAPPDATA "Programs\Python\Python313\python.exe"),
        (Join-Path $env:LOCALAPPDATA "Programs\Python\Python311\python.exe"))) {
        if (Test-Python $cand) { $py = $cand; break }
    }
}
if (-not $py) {
    Say "Synomeans needs Python 3.11 or newer, and it isn't installed yet." "Yellow"
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        $answer = Read-Host "Install Python 3.12 now (free, from python.org via winget)? [Y/n]"
        if ($answer -eq "" -or $answer -match '^[Yy]') {
            winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
            $cand = Join-Path $env:LOCALAPPDATA "Programs\Python\Python312\python.exe"
            if (Test-Python $cand) { $py = $cand }
        }
    }
    if (-not $py) {
        Start-Process "https://www.python.org/downloads/"
        Fail ("Please install Python from python.org (the page just opened), then run this installer again.`n" +
              "In the Python installer, tick 'Add python.exe to PATH'.")
    }
}
Say ("Using Python: " + ((& $py @pyArgs -c "import sys; print(sys.executable)") | Select-Object -First 1))

# ---- 2. copy the app -------------------------------------------------------------------------
# stop a running copy of an earlier install, so its files can be replaced
Get-CimInstance Win32_Process -Filter "Name like 'python%'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -and $_.CommandLine -like "*$appDir*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Milliseconds 500

New-Item -ItemType Directory -Force $InstallDir | Out-Null
if (Test-Path $appDir) { Remove-Item -Recurse -Force $appDir }
New-Item -ItemType Directory -Force $appDir | Out-Null
foreach ($item in @("Synomeans.pyw", "requirements.txt", "synomeans", "uninstall.ps1")) {
    Copy-Item -Recurse -Force (Join-Path $src $item) $appDir
}
Get-ChildItem -Path $appDir -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force
Say "Copied the app to $appDir"

# ---- 3. private Python environment + libraries -------------------------------------------------
$vpy = Join-Path $venv "Scripts\python.exe"
$vpyw = Join-Path $venv "Scripts\pythonw.exe"
if (-not (Test-Path $vpy)) {
    Say "Creating a private Python environment (one time)..."
    & $py @pyArgs -m venv $venv
    if ($LASTEXITCODE -ne 0) { Fail "Couldn't create the Python environment in $venv." }
}
Say "Installing the libraries Synomeans needs (the first time takes a few minutes)..."
# "python -m pip" rather than pip.exe: Windows Smart App Control can block pip.exe
& $vpy -m pip install --disable-pip-version-check --quiet --upgrade pip
& $vpy -m pip install --disable-pip-version-check --quiet -r (Join-Path $appDir "requirements.txt")
if ($LASTEXITCODE -ne 0) { Fail "Installing the libraries failed. Check your internet connection and run the installer again." }

& $vpy -c "import PySide6.QtWidgets, numpy, onnxruntime, comtypes, PIL" 2>$null
if ($LASTEXITCODE -ne 0) {
    Fail ("The libraries installed, but Windows wouldn't load one of them.`n" +
          "If Smart App Control is on, it may be blocking it: see 'Troubleshooting' in the README.")
}

# ---- 4. shortcuts and first start --------------------------------------------------------------
$pyw = Join-Path $appDir "Synomeans.pyw"
$icon = Join-Path $appDir "synomeans\assets\icon.ico"
if (-not $NoShortcuts) {
    $shell = New-Object -ComObject WScript.Shell
    $places = @(
        (Join-Path ([Environment]::GetFolderPath("Programs")) "Synomeans.lnk"),
        (Join-Path ([Environment]::GetFolderPath("Desktop")) "Synomeans.lnk"))
    foreach ($lnkPath in $places) {
        $lnk = $shell.CreateShortcut($lnkPath)
        $lnk.TargetPath = $vpyw
        $lnk.Arguments = '"' + $pyw + '"'
        $lnk.WorkingDirectory = $appDir
        $lnk.IconLocation = $icon
        $lnk.Description = "Meanings and synonyms for any word, in any app"
        $lnk.Save()
    }
    Say "Added Synomeans to the Start menu and the desktop."
}

Say ""
Say "Synomeans is installed." "Green"
Say "It lives in the system tray (bottom-right of the taskbar). Hold Alt and click any word to try it."
Say "To remove it later, run 'Uninstall Synomeans (Windows).bat'."
Say ""
if (-not $NoLaunch) { Start-Process -FilePath $vpyw -ArgumentList ('"' + $pyw + '"') -WorkingDirectory $appDir }

# FocusCam setup for Windows. Double-click setup.bat, or run:
#   powershell -ExecutionPolicy Bypass -File .\setup.ps1

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

function Find-Python {
    $candidates = @(
        @{ File = "py"; Args = @("-3.12") },
        @{ File = "py"; Args = @("-3.11") },
        @{ File = "python"; Args = @() },
        @{ File = "python3"; Args = @() }
    )
    foreach ($candidate in $candidates) {
        try {
            $versionText = & $candidate.File @($candidate.Args + @("-c", "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")) 2>$null
            if ($versionText -match "^3\.(11|12)$") {
                return $candidate
            }
        } catch {
            continue
        }
    }
    return $null
}

Write-Host "FocusCam setup"
Write-Host "This installs a local Python environment and downloads the camera models once."

$python = Find-Python
if (-not $python) {
    Write-Host "Python 3.11 or 3.12 was not found. Trying winget..."
    $winget = Get-Command winget -ErrorAction SilentlyContinue
    if (-not $winget) {
        Write-Host "Install Python 3.12 from https://www.python.org/downloads/windows/ and run setup again."
        Write-Host "On the installer, check 'Add python.exe to PATH'."
        exit 1
    }
    winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
    $env:Path = [System.Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [System.Environment]::GetEnvironmentVariable("Path", "User")
    $python = Find-Python
    if (-not $python) {
        Write-Host "Python installed, but this window cannot see it yet. Close this window and run setup.bat again."
        exit 1
    }
}

Write-Host "Using Python $($python.File) $($python.Args -join ' ')"
$venvPython = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
    & $python.File @($python.Args + @("-m", "venv", (Join-Path $Root ".venv")))
}

& $venvPython -m pip install --upgrade pip
& $venvPython -m pip install -r (Join-Path $Root "requirements.txt")
& $venvPython -m focuscam.download_models

if (-not (Test-Path (Join-Path $Root "config.json"))) {
    Copy-Item (Join-Path $Root "config.default.json") (Join-Path $Root "config.json")
    Write-Host "Wrote config.json with the default Jarvis, video, and clip folders."
}

$desktop = [Environment]::GetFolderPath("Desktop")
$shortcutPath = Join-Path $desktop "FocusCam.lnk"
$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = Join-Path $Root "run.bat"
$shortcut.WorkingDirectory = $Root
$shortcut.WindowStyle = 7
$shortcut.Description = "FocusCam background watcher"
$shortcut.Save()

$startup = [Environment]::GetFolderPath("Startup")
$startupShortcut = Join-Path $startup "FocusCam.lnk"
$startupLink = $shell.CreateShortcut($startupShortcut)
$startupLink.TargetPath = Join-Path $Root "run.bat"
$startupLink.WorkingDirectory = $Root
$startupLink.WindowStyle = 7
$startupLink.Description = "FocusCam background watcher"
$startupLink.Save()

Write-Host ""
Write-Host "Setup finished."
Write-Host "A FocusCam shortcut is on the desktop and in Startup."
Write-Host "FocusCam stays minimized and starts a session when Jarvis writes focus-active.json."
Write-Host "First check:  run.bat --self-test"
Write-Host "Then:         run.bat --demo"
Write-Host "Daily use:    leave FocusCam running, then start a session from the Jarvis home page."

#!/usr/bin/env pwsh
<#
.SYNOPSIS
    Build a standalone MeetIQ.exe using PyInstaller.

.DESCRIPTION
    Produces dist\MeetIQ\MeetIQ.exe — a self-contained Windows executable that
    bundles the launcher, Streamlit, and all Python dependencies.  No Python
    installation is required on the target machine.

    The resulting folder (dist\MeetIQ\) can be zipped and distributed, or you
    can create a shortcut to MeetIQ.exe and pin that to the taskbar.

    NOTE: The first build downloads and bundles ~500 MB of packages.
          Subsequent builds are faster because pip caches packages locally.

.PARAMETER Clean
    Remove dist\ and build\ before building.

.EXAMPLE
    .\build_windows.ps1
    .\build_windows.ps1 -Clean
#>

param(
    [switch]$Clean
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$ProjectRoot = $PSScriptRoot

if ($Clean) {
    Write-Host "Cleaning previous build artefacts..." -ForegroundColor Yellow
    Remove-Item -Recurse -Force "$ProjectRoot\dist", "$ProjectRoot\build" -ErrorAction SilentlyContinue
}

# Ensure build dependencies are installed
Write-Host "Checking build dependencies..." -ForegroundColor Cyan
pip install pyinstaller pystray Pillow -q

# Generate icon if missing
$IconPath = Join-Path $ProjectRoot "assets\icon.ico"
if (-not (Test-Path $IconPath)) {
    Write-Host "Generating icon..." -ForegroundColor Cyan
    python (Join-Path $ProjectRoot "scripts\make_icon.py")
}

# Run PyInstaller
Write-Host "Building MeetIQ.exe..." -ForegroundColor Cyan
pyinstaller `
    --name "MeetIQ" `
    --windowed `
    --onedir `
    --icon "$IconPath" `
    --add-data "assets;assets" `
    --add-data "config;config" `
    --add-data "src;src" `
    --collect-all streamlit `
    --collect-all pystray `
    --hidden-import "streamlit.web.cli" `
    --hidden-import "streamlit.runtime.scriptrunner" `
    --noconfirm `
    (Join-Path $ProjectRoot "src\launcher.py")

if ($LASTEXITCODE -eq 0) {
    $ExePath = Join-Path $ProjectRoot "dist\MeetIQ\MeetIQ.exe"
    Write-Host ""
    Write-Host "Build succeeded: $ExePath" -ForegroundColor Green
    Write-Host ""
    Write-Host "To pin to taskbar:" -ForegroundColor Cyan
    Write-Host "  1. Double-click dist\MeetIQ\MeetIQ.exe to launch."
    Write-Host "  2. Right-click the MeetIQ icon in the taskbar -> 'Pin to taskbar'."
} else {
    Write-Host "Build failed." -ForegroundColor Red
    exit 1
}

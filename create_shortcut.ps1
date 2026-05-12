#!/usr/bin/env pwsh
<#
.SYNOPSIS
    Create a MeetIQ desktop shortcut that can be pinned to the Windows taskbar.

.DESCRIPTION
    Creates a .lnk shortcut on the Desktop pointing to the MeetIQ launcher.
    pythonw.exe is used so no console window appears when the app starts.

    After running this script:
      1. A "MeetIQ" shortcut appears on your Desktop.
      2. Double-click it to launch MeetIQ and confirm it works.
      3. Right-click the MeetIQ icon in the taskbar -> "Pin to taskbar".

.EXAMPLE
    .\create_shortcut.ps1
#>

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$ProjectRoot = $PSScriptRoot
$IconPath    = Join-Path $ProjectRoot "assets\icon.ico"
$Launcher    = Join-Path $ProjectRoot "src\launcher.py"
$Desktop     = [Environment]::GetFolderPath("Desktop")
$Shortcut    = Join-Path $Desktop "MeetIQ.lnk"

# Locate pythonw.exe (same directory as the active python.exe)
$PythonExe = (Get-Command python.exe -ErrorAction Stop).Source
$PythonW   = Join-Path (Split-Path $PythonExe) "pythonw.exe"
if (-not (Test-Path $PythonW)) {
    # Fall back to python.exe if pythonw isn't available (e.g. some venvs)
    $PythonW = $PythonExe
    Write-Warning "pythonw.exe not found — using python.exe (a console window will briefly appear on launch)."
}

# Verify dependencies are installed
$missing = @()
python -c "import pystray" 2>$null; if ($LASTEXITCODE -ne 0) { $missing += "pystray" }
python -c "import PIL"     2>$null; if ($LASTEXITCODE -ne 0) { $missing += "Pillow" }
if ($missing.Count -gt 0) {
    Write-Host "Installing missing packages: $($missing -join ', ')..." -ForegroundColor Yellow
    pip install $missing -q
}

# Generate the icon if it doesn't exist yet
if (-not (Test-Path $IconPath)) {
    Write-Host "Generating icon..." -ForegroundColor Cyan
    python (Join-Path $ProjectRoot "scripts\make_icon.py")
}

# Create the shortcut
$WshShell          = New-Object -ComObject WScript.Shell
$Lnk               = $WshShell.CreateShortcut($Shortcut)
$Lnk.TargetPath    = $PythonW
$Lnk.Arguments     = "`"$Launcher`""
$Lnk.WorkingDirectory = $ProjectRoot
$Lnk.IconLocation  = "$IconPath,0"
$Lnk.Description   = "MeetIQ — Local Meeting Intelligence"
$Lnk.Save()

Write-Host ""
Write-Host "Shortcut created: $Shortcut" -ForegroundColor Green
Write-Host ""
Write-Host "Next steps:" -ForegroundColor Cyan
Write-Host "  1. Double-click the MeetIQ icon on your Desktop to launch the app."
Write-Host "  2. Once the MeetIQ icon appears in the taskbar, right-click it and"
Write-Host "     select 'Pin to taskbar'."

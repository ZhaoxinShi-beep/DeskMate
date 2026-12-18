<#
.SYNOPSIS
  Cleanly build lightweight standalone DeskMate.exe (~18 MB) with PyInstaller.
.DESCRIPTION
  Uses absolute --add-data paths, excludes heavy optional GUI/scientific packages,
  copies the output binary into core\bin\DeskMate.exe, and removes temporary build artifacts.
#>
param(
  [string]$PythonExe = ""
)

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Root = (Resolve-Path (Join-Path $ScriptDir "..")).Path

if (-not $PythonExe) {
  $candidates = @(
    (Join-Path $env:USERPROFILE "anaconda3\python.exe"),
    (Join-Path $env:USERPROFILE "miniconda3\python.exe"),
    "python"
  )
  foreach ($c in $candidates) {
    if ($c -eq "python" -or (Test-Path $c)) {
      $PythonExe = $c
      break
    }
  }
}

Write-Host "[DeskMate Build] Root:   $Root" -ForegroundColor Cyan
Write-Host "[DeskMate Build] Python: $PythonExe" -ForegroundColor Cyan

# The build only replaces this checkout's binary.
$TargetExe = Join-Path $Root "core\bin\DeskMate.exe"
try {
  Get-CimInstance Win32_Process -Filter "Name = 'DeskMate.exe'" -ErrorAction SilentlyContinue | ForEach-Object {
    $ep = if ($_.ExecutablePath) { $_.ExecutablePath.ToLowerInvariant() } else { "" }
    if ($ep -eq $TargetExe.ToLowerInvariant()) {
      Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
    }
  }
} catch {}
Start-Sleep -Milliseconds 400

$tempRoot = (Resolve-Path -LiteralPath $env:TEMP).Path
$BuildTmp = Join-Path $tempRoot ("deskmate_build_" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Force -Path $BuildTmp | Out-Null

try {
  $pyArgs = @(
    "-m", "PyInstaller",
    "--noconfirm", "--clean", "--onefile", "--windowed",
    "--name", "DeskMate",
    "--icon", "$Root\core\assets\avatar.ico",
    "--distpath", "$BuildTmp\dist",
    "--workpath", "$BuildTmp\work",
    "--specpath", "$BuildTmp\spec",
    "--paths", "$Root\core\server",
    "--add-data", "$Root\core\web;web",
    "--add-data", "$Root\core\assets;assets",
    "--add-data", "$Root\core\server;server",
    "--add-data", "$Root\core\bin\discover_hosts.py;bin",
    "--add-data", "$Root\core\bin\host_watcher.py;bin",
    "--add-data", "$Root\core\bin\chatgpt_desktop_driver.py;bin",
    "--hidden-import", "avatar_server",
    "--exclude-module", "numpy",
    "--exclude-module", "PIL",
    "--exclude-module", "pystray",
    "--exclude-module", "tkinter",
    "--exclude-module", "PyQt5",
    "--exclude-module", "PyQt6",
    "--exclude-module", "PySide2",
    "--exclude-module", "PySide6",
    "--exclude-module", "qtpy",
    "--exclude-module", "gi",
    "--exclude-module", "wx",
    "--exclude-module", "cefpython3",
    "--exclude-module", "matplotlib",
    "--exclude-module", "scipy",
    "--exclude-module", "pandas",
    "--exclude-module", "IPython",
    "--exclude-module", "jupyter",
    "$Root\core\desktop\avatar_desktop.py"
  )

  & $PythonExe @pyArgs
  if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller exited with code $LASTEXITCODE"
  }

  $BuiltExe = Join-Path $BuildTmp "dist\DeskMate.exe"
  if (-not (Test-Path $BuiltExe)) {
    throw "Expected output binary not found: $BuiltExe"
  }

  Copy-Item $BuiltExe $TargetExe -Force
  $sizeMB = [Math]::Round((Get-Item $TargetExe).Length / 1MB, 2)
  Write-Host "[DeskMate Build] Built successfully: $TargetExe ($sizeMB MB)" -ForegroundColor Green
}
finally {
  if (Test-Path $BuildTmp) {
    $resolved = (Resolve-Path -LiteralPath $BuildTmp).Path
    if ((Split-Path -Parent $resolved) -eq $tempRoot -and (Split-Path -Leaf $resolved) -match '^deskmate_build_[0-9a-f]{32}$') {
      Remove-Item -LiteralPath $resolved -Recurse -Force -ErrorAction SilentlyContinue
    }
  }
}

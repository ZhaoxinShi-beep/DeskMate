param(
  [switch]$PurgeConfig
)

$ErrorActionPreference = "Stop"
$DeskMateHome = if ($env:DESKMATE_HOME) { $env:DESKMATE_HOME } else { Join-Path $env:USERPROFILE ".deskmate" }
$RuntimeDir = Join-Path $DeskMateHome "runtime"

function Resolve-AntigravityPluginDir {
  $cfgDir = if ($env:ANTIGRAVITY_CONFIG_DIR) { $env:ANTIGRAVITY_CONFIG_DIR } elseif ($env:GEMINI_CONFIG_DIR) { $env:GEMINI_CONFIG_DIR } else { "" }
  if ($cfgDir) { return (Join-Path $cfgDir "plugins\deskmate") }
  $pathsFile = Join-Path $DeskMateHome "paths.json"
  if (Test-Path $pathsFile) {
    try {
      $pObj = [System.IO.File]::ReadAllText($pathsFile, [System.Text.Encoding]::UTF8).TrimStart([char]0xFEFF) | ConvertFrom-Json
      if ($pObj.antigravity -and $pObj.antigravity.pluginDir) { return [string]$pObj.antigravity.pluginDir }
    } catch {}
  }
  return (Join-Path $env:USERPROFILE ".gemini\config\plugins\deskmate")
}

function Stop-ProcessUnderPath([string]$RootPath) {
  if (-not $RootPath) { return }
  $norm = $RootPath.TrimEnd('\', '/').Replace('\', '/').ToLowerInvariant()
  try {
    Get-CimInstance Win32_Process -Filter "Name = 'DeskMate.exe'" -ErrorAction SilentlyContinue | ForEach-Object {
      $ep = if ($_.ExecutablePath) { $_.ExecutablePath.Replace('\', '/').ToLowerInvariant() } else { "" }
      if ($ep -eq $norm -or $ep.StartsWith("$norm/")) {
        Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
      }
    }
  } catch {}
  try {
    Get-CimInstance Win32_Process -Filter "Name LIKE 'python%'" -ErrorAction SilentlyContinue | Where-Object {
      if (($_.ProcessId -eq $PID) -or (-not $_.CommandLine)) { return $false }
      $cl = $_.CommandLine.Replace('\', '/').ToLowerInvariant()
      if ($cl -like '*sidecar_bridge.py*') { return $true }
      $isDm = ($cl -like '*host_watcher.py*') -or
        ($cl -like '*avatar_desktop.py*') -or
        ($cl -like '*avatar_server.py*') -or
        ($cl -like '*mcp_server.py*')
      return ($isDm -and $cl.Contains($norm))
    } | ForEach-Object {
      Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
    }
  } catch {}
}

$AgyPluginDir = Resolve-AntigravityPluginDir
$HasStandaloneRuntime = Test-Path (Join-Path $RuntimeDir "server\mcp_server.py")

Write-Host "[DeskMate] Uninstalling Antigravity plugin ($AgyPluginDir)..." -ForegroundColor Yellow

# 1. Stop Antigravity's DeskMate / sidecar / watcher processes
if (-not $env:DESKMATE_HOME) {
  if ($HasStandaloneRuntime) {
    Stop-ProcessUnderPath $AgyPluginDir
  } else {
    Get-Process -Name "DeskMate" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
    try {
      Get-CimInstance Win32_Process -Filter "Name LIKE 'python%'" -ErrorAction SilentlyContinue | Where-Object {
        ($_.ProcessId -ne $PID) -and $_.CommandLine -and (
          ($_.CommandLine -like '*host_watcher.py*') -or
          ($_.CommandLine -like '*sidecar_bridge.py*') -or
          ($_.CommandLine -like '*avatar_desktop.py*') -or
          ($_.CommandLine -like '*avatar_server.py*')
        )
      } | ForEach-Object {
        Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
      }
    } catch {}
  }
  Start-Sleep -Milliseconds 250
}

# 2. Remove Antigravity plugin directory
if (Test-Path $AgyPluginDir) {
  Get-ChildItem -Path $AgyPluginDir -Recurse -File -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue
  Remove-Item -Recurse -Force $AgyPluginDir -ErrorAction SilentlyContinue
  if (Test-Path $AgyPluginDir) {
    Write-Host "[DeskMate] Cleaned plugin files in $AgyPluginDir (empty folder handle held by Antigravity until restart)." -ForegroundColor Yellow
  } else {
    Write-Host "[DeskMate] Removed Antigravity plugin: $AgyPluginDir" -ForegroundColor Green
  }
} else {
  Write-Host "[DeskMate] Antigravity plugin not installed." -ForegroundColor DarkGray
}

# 3. Clean Antigravity bridge/sidecar & Antigravity-only state files inside ~/.deskmate
foreach ($fname in @("bridge.json", "sidecar.json", "session_boot.json", "stopped.json", "dismissed_sessions.json", "ephemeral_convs.json", "host.json")) {
  $fp = Join-Path $DeskMateHome $fname
  if (Test-Path $fp) {
    Remove-Item -Force $fp -ErrorAction SilentlyContinue
  }
}

# 4. Unregister Antigravity DeskMateHostWatcher
if (-not $env:DESKMATE_HOME) {
  try { Unregister-ScheduledTask -TaskName "DeskMateHostWatcher" -Confirm:$false -ErrorAction SilentlyContinue } catch {}
  try { Unregister-ScheduledTask -TaskName "DeskMateOnboarding" -Confirm:$false -ErrorAction SilentlyContinue } catch {}
  try { Remove-ItemProperty -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run" -Name "DeskMateHostWatcher" -ErrorAction SilentlyContinue } catch {}
}

if ($PurgeConfig) {
  if ($HasStandaloneRuntime) {
    Write-Host "[DeskMate] Skipped -PurgeConfig because ~/.deskmate/runtime is still in use by a separate DeskMate installation." -ForegroundColor Yellow
  } elseif (Test-Path $DeskMateHome) {
    Remove-Item -Recurse -Force $DeskMateHome -ErrorAction SilentlyContinue
    Write-Host "[DeskMate] Purged user config & packs directory: $DeskMateHome" -ForegroundColor Yellow
  }
}

Write-Host "[DeskMate] Antigravity plugin uninstalled cleanly!" -ForegroundColor Green

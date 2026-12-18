param(
  [switch]$NoLaunch
)

$ErrorActionPreference = "Stop"
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}
$AdapterDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$CoreDir = Resolve-Path (Join-Path $AdapterDir "..\..\core")
$DeskMateHome = if ($env:DESKMATE_HOME) { $env:DESKMATE_HOME } else { Join-Path $env:USERPROFILE ".deskmate" }
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)

function Resolve-WorkingPython {
  $candidates = @()
  $pyLauncher = Get-Command "py" -ErrorAction SilentlyContinue
  if ($pyLauncher) {
    try {
      $resolved = & $pyLauncher.Source -3 -c "import sys; print(sys.executable)" 2>$null
      if ($LASTEXITCODE -eq 0 -and $resolved -and (Test-Path $resolved) -and ($resolved -notmatch "WindowsApps")) {
        $candidates += $resolved.Trim()
      }
    } catch {}
  }
  foreach ($cmdName in @("python", "python3")) {
    $found = Get-Command $cmdName -All -ErrorAction SilentlyContinue
    if ($found) {
      foreach ($c in $found) {
        if ($c.Source -and ($c.Source -notmatch "WindowsApps")) { $candidates += $c.Source }
      }
    }
  }
  foreach ($regRoot in @("HKCU:\Software\Python\PythonCore", "HKLM:\Software\Python\PythonCore", "HKCU:\Software\Python\ContinuumAnalytics", "HKLM:\Software\Python\ContinuumAnalytics")) {
    if (Test-Path $regRoot) {
      foreach ($verKey in (Get-ChildItem $regRoot -ErrorAction SilentlyContinue)) {
        $ipKey = Join-Path $verKey.PSPath "InstallPath"
        if (Test-Path $ipKey) {
          $props = Get-ItemProperty $ipKey -ErrorAction SilentlyContinue
          if ($props.ExecutablePath -and (Test-Path $props.ExecutablePath)) { $candidates += $props.ExecutablePath }
          elseif ($props.'(default)' -and (Test-Path (Join-Path $props.'(default)' "python.exe"))) { $candidates += (Join-Path $props.'(default)' "python.exe") }
        }
      }
    }
  }
  foreach ($envDir in @($env:CONDA_PREFIX, $env:VIRTUAL_ENV)) {
    if ($envDir -and (Test-Path (Join-Path $envDir "python.exe"))) { $candidates += (Join-Path $envDir "python.exe") }
  }
  foreach ($extra in @(
    "$env:USERPROFILE\anaconda3\python.exe",
    "$env:USERPROFILE\miniconda3\python.exe",
    "$env:USERPROFILE\scoop\shims\python.exe"
  )) {
    if (Test-Path $extra) { $candidates += $extra }
  }
  foreach ($py in ($candidates | Select-Object -Unique)) {
    try {
      & $py -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" 2>$null
      if ($LASTEXITCODE -eq 0) { return $py }
    } catch {}
  }
  throw "[DeskMate] Python 3.8+ not found. Please install Python 3 from https://www.python.org/downloads/ and re-run."
}

function Write-TextAtomic([string]$Path, [string]$Text) {
  $dir = Split-Path -Parent $Path
  if ($dir -and -not (Test-Path $dir)) { New-Item -ItemType Directory -Force -Path $dir | Out-Null }
  $tmp = "$Path.$PID.tmp"
  try {
    [System.IO.File]::WriteAllText($tmp, $Text, $utf8NoBom)
    Move-Item -Path $tmp -Destination $Path -Force
  } finally {
    if (Test-Path $tmp) { Remove-Item -Force $tmp -ErrorAction SilentlyContinue }
  }
}

function Stop-RunningDeskMateForUpgrade([string]$InstallPath) {
  $norm = if ($InstallPath) { $InstallPath.TrimEnd('\', '/').Replace('\', '/').ToLowerInvariant() } else { "" }
  $hasStandaloneRuntime = Test-Path (Join-Path $DeskMateHome "runtime\server\mcp_server.py")
  $scopeStrict = [bool]($env:DESKMATE_HOME -or $hasStandaloneRuntime)
  # Stop host_watcher / sidecar_bridge / desktop Python helpers first so they cannot respawn DeskMate.exe during file copy!
  # When a separate ~/.deskmate/runtime installation coexists (e.g. DeskMate-Codex), strictly scope to this plugin dir!
  try {
    Get-CimInstance Win32_Process -Filter "Name LIKE 'python%'" -ErrorAction SilentlyContinue | Where-Object {
      if (($_.ProcessId -eq $PID) -or (-not $_.CommandLine)) { return $false }
      $cl = $_.CommandLine.Replace('\', '/').ToLowerInvariant()
      if (($cl -like '*sidecar_bridge.py*') -and (-not $env:DESKMATE_HOME)) { return $true }
      $isDm = ($cl -like '*host_watcher.py*') -or ($cl -like '*sidecar_bridge.py*') -or ($cl -like '*avatar_desktop.py*') -or ($cl -like '*avatar_server.py*') -or ($cl -like '*mcp_server.py*')
      if (-not $isDm) { return $false }
      if (-not $scopeStrict) { return $true }
      return ($norm -and $cl.Contains($norm))
    } | ForEach-Object {
      Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
    }
  } catch {}
  if (-not $scopeStrict) {
    Get-Process -Name "DeskMate", "DeskBuddy" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
  } elseif ($norm) {
    try {
      Get-CimInstance Win32_Process -Filter "Name = 'DeskMate.exe'" -ErrorAction SilentlyContinue | ForEach-Object {
        $ep = if ($_.ExecutablePath) { $_.ExecutablePath.Replace('\', '/').ToLowerInvariant() } else { "" }
        if ($ep -eq $norm -or $ep.StartsWith("$norm/")) {
          Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
        }
      }
    } catch {}
  }
}

function Patch-HookNode($Node, [string]$PyFwd) {
  if ($null -eq $Node) { return }
  if ($Node -is [System.Collections.IList]) {
    foreach ($item in $Node) { Patch-HookNode $item $PyFwd }
    return
  }
  if ($Node -is [PSCustomObject]) {
    foreach ($prop in $Node.PSObject.Properties) {
      if ($prop.Name -eq "command" -and ($prop.Value -is [string]) -and ($prop.Value -match "report_state\.py")) {
        $cmd = [string]$prop.Value
        if ($cmd -match '^(?:python3?|python\.exe)\s+(.+)$') {
          $prop.Value = '"' + $PyFwd + '" ' + $Matches[1]
        }
      } else {
        Patch-HookNode $prop.Value $PyFwd
      }
    }
  }
}

$PythonExe = Resolve-WorkingPython
$PythonFwd = $PythonExe -replace "\\", "/"

# Auto-discover Antigravity config/plugin root & desktop install location across ANY drive/folder!
$discoverJson = & $PythonExe -B (Join-Path $CoreDir "bin\discover_hosts.py") --init --platform antigravity
if ($LASTEXITCODE -ne 0) { throw "[DeskMate] Host auto-discovery failed!" }
$hostInfo = $discoverJson | ConvertFrom-Json
$TargetDir = if ($hostInfo.antigravity -and $hostInfo.antigravity.pluginDir) {
  $hostInfo.antigravity.pluginDir
} else {
  Join-Path $env:USERPROFILE ".gemini\config\plugins\deskmate"
}

Write-Host "[DeskMate] Installing Antigravity plugin to $TargetDir ..." -ForegroundColor Cyan
Write-Host "  - Python:          $PythonExe" -ForegroundColor DarkGray
if ($hostInfo.antigravity.appExe)         { Write-Host "  - Antigravity App: $($hostInfo.antigravity.appExe)" -ForegroundColor DarkGray }
if ($hostInfo.antigravity.agentapiBinary) { Write-Host "  - AgentAPI CLI:    $($hostInfo.antigravity.agentapiBinary)" -ForegroundColor DarkGray }

New-Item -ItemType Directory -Force -Path $DeskMateHome | Out-Null
$InstallLock = Join-Path $DeskMateHome ".installing"
$TaskRegistered = $false
$WatcherScript = Join-Path $TargetDir "bin\host_watcher.py"
$PythonW = Join-Path (Split-Path -Parent $PythonExe) "pythonw.exe"
$ExePath = Join-Path $TargetDir "bin\DeskMate.exe"

try {
  # Signal host_watcher.py to pause auto-spawning DeskMate.exe while we update binaries
  [System.IO.File]::WriteAllText($InstallLock, "pid=$PID`n", $utf8NoBom)
  Stop-RunningDeskMateForUpgrade $TargetDir
  Start-Sleep -Milliseconds 350
  New-Item -ItemType Directory -Force -Path $TargetDir | Out-Null

  # 1. Copy shared DeskMate core runtime (bin, server, desktop, web, assets)
  $TargetPets = Join-Path $TargetDir "web\pets"
  if (Test-Path $TargetPets) {
    Remove-Item -Recurse -Force $TargetPets -ErrorAction SilentlyContinue
  }
  $LegacyPetJs = Join-Path $TargetDir "web\js\petting-scene.js"
  if (Test-Path $LegacyPetJs) {
    Remove-Item -Force $LegacyPetJs -ErrorAction SilentlyContinue
  }
  $LegacyGenPy = Join-Path $TargetDir "bin\generate_cartoon.py"
  if (Test-Path $LegacyGenPy) {
    Remove-Item -Force $LegacyGenPy -ErrorAction SilentlyContinue
  }
  foreach ($sub in @("bin", "server", "desktop", "web", "assets")) {
    $src = Join-Path $CoreDir $sub
    if (Test-Path $src) {
      Copy-Item -Recurse -Force $src $TargetDir
    }
  }

  # 2. Copy Antigravity adapter manifests, hooks, MCP config, rules, skills & sidecars
  foreach ($item in @("plugin.json", "hooks.json", "mcp_config.json", "rules", "skills", "sidecars")) {
    $src = Join-Path $AdapterDir $item
    if (Test-Path $src) {
      Copy-Item -Recurse -Force $src $TargetDir
    }
  }

  # 2a. Auto-initialize installed mcp_config.json, hooks.json & sidecar.json with verified Python path (atomic UTF-8 no BOM)
  $mcpCfgPath = Join-Path $TargetDir "mcp_config.json"
  if (Test-Path $mcpCfgPath) {
    $mcpObj = [System.IO.File]::ReadAllText($mcpCfgPath, [System.Text.Encoding]::UTF8).TrimStart([char]0xFEFF) | ConvertFrom-Json
    if ($mcpObj.mcpServers -and $mcpObj.mcpServers.deskmate) {
      $mcpObj.mcpServers.deskmate.command = $PythonFwd
      Write-TextAtomic $mcpCfgPath (($mcpObj | ConvertTo-Json -Depth 10) + "`n")
    }
  }
  $hooksCfgPath = Join-Path $TargetDir "hooks.json"
  if (Test-Path $hooksCfgPath) {
    $hooksObj = [System.IO.File]::ReadAllText($hooksCfgPath, [System.Text.Encoding]::UTF8).TrimStart([char]0xFEFF) | ConvertFrom-Json
    Patch-HookNode $hooksObj $PythonFwd
    Write-TextAtomic $hooksCfgPath (($hooksObj | ConvertTo-Json -Depth 15) + "`n")
  }
  $sidecarCfgPath = Join-Path $TargetDir "sidecars\bridge\sidecar.json"
  if (Test-Path $sidecarCfgPath) {
    $scObj = [System.IO.File]::ReadAllText($sidecarCfgPath, [System.Text.Encoding]::UTF8).TrimStart([char]0xFEFF) | ConvertFrom-Json
    $scObj.command = $PythonFwd
    Write-TextAtomic $sidecarCfgPath (($scObj | ConvertTo-Json -Depth 10) + "`n")
  }

  # 2b. Purge any __pycache__ / *.pyc / *.log artifacts so installed plugin stays completely clean
  Get-ChildItem -Path $TargetDir -Recurse -Force -Include "__pycache__" -Directory -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
  Get-ChildItem -Path $TargetDir -Recurse -Force -Include "*.pyc", "*.pyo", "*.log", "*.tmp" -File -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue

  # 3. Persist live LS bridge credentials & hot-refresh running Antigravity MCP server when available
  if ($env:ANTIGRAVITY_LS_ADDRESS -and $env:ANTIGRAVITY_CSRF_TOKEN) {
    $bridgeObj = @{
      address   = $env:ANTIGRAVITY_LS_ADDRESS
      csrf      = $env:ANTIGRAVITY_CSRF_TOKEN
      projectId = if ($env:ANTIGRAVITY_PROJECT_ID) { $env:ANTIGRAVITY_PROJECT_ID } else { "" }
    }
    [System.IO.File]::WriteAllText((Join-Path $DeskMateHome "bridge.json"), ($bridgeObj | ConvertTo-Json), $utf8NoBom)
    $bootObj = @{
      lsAddress = $env:ANTIGRAVITY_LS_ADDRESS
      startedAt = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
    }
    [System.IO.File]::WriteAllText((Join-Path $DeskMateHome "session_boot.json"), ($bootObj | ConvertTo-Json), $utf8NoBom)

    try {
      Invoke-RestMethod -Uri "http://$($env:ANTIGRAVITY_LS_ADDRESS)/exa.language_server_pb.LanguageServerService/RefreshMcpServers" `
        -Method Post `
        -Headers @{ "Content-Type" = "application/json"; "x-codeium-csrf-token" = $env:ANTIGRAVITY_CSRF_TOKEN } `
        -Body '{"serverName": "deskmate_deskmate"}' `
        -TimeoutSec 3 | Out-Null
      Write-Host "[DeskMate] Refreshed running Antigravity MCP server (deskmate_deskmate)." -ForegroundColor Green
    } catch {}
  }
  $stoppedFile = Join-Path $DeskMateHome "stopped.json"
  if (Test-Path $stoppedFile) {
    Remove-Item -Force $stoppedFile -ErrorAction SilentlyContinue
  }

  # 4. Register persistent Host Auto-Wake & Auto-Exit Watcher via Windows Task Scheduler
  # (Runs under svchost.exe in interactive Session 1 -> survives closing Antigravity or PowerShell!)
  if (($env:DESKMATE_NO_AUTOSTART -ne "1") -and (-not $env:DESKMATE_HOME) -and (Test-Path $WatcherScript)) {
    if (Test-Path $PythonW) {
      $watchExec = $PythonW
      $watchArg = "`"$WatcherScript`""
    } elseif (Test-Path $ExePath) {
      $watchExec = $ExePath
      $watchArg = "--watch-host"
    } else {
      $watchExec = $PythonExe
      $watchArg = "`"$WatcherScript`""
    }
    try {
      $action = New-ScheduledTaskAction -Execute $watchExec -Argument $watchArg
      $trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
      $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew
      Register-ScheduledTask -TaskName "DeskMateHostWatcher" -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
      $TaskRegistered = $true
      Remove-ItemProperty -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run" -Name "DeskMateHostWatcher" -ErrorAction SilentlyContinue
      Remove-ItemProperty -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run" -Name "DeskBuddyHostWatcher" -ErrorAction SilentlyContinue
      try { Unregister-ScheduledTask -TaskName "DeskBuddyHostWatcher" -Confirm:$false -ErrorAction SilentlyContinue } catch {}
    } catch {
      try {
        Set-ItemProperty -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run" -Name "DeskMateHostWatcher" -Value "`"$watchExec`" $watchArg" -ErrorAction Stop
      } catch {}
    }
  }
} finally {
  if (Test-Path $InstallLock) {
    Remove-Item -Force $InstallLock -ErrorAction SilentlyContinue
  }
}

Write-Host "[DeskMate] Antigravity plugin installed & initialized cleanly (no manual config editing needed)!" -ForegroundColor Green
Write-Host "  - NEXT STEP (REQUIRED): Open Antigravity Customizations (customization://deskmate) and ENABLE 'DeskMate' to activate MCP tools & hooks!" -ForegroundColor Yellow

function Start-DeskMateOnboardingOnUserDesktop([string]$FilePath, [string]$ArgumentList, [string]$TaskName, [switch]$UseHiddenFallback) {
  if (($env:DESKMATE_NO_AUTOSTART -ne "1") -and (-not $env:DESKMATE_HOME)) {
    try {
      $action = New-ScheduledTaskAction -Execute $FilePath -Argument $ArgumentList
      $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew
      Register-ScheduledTask -TaskName $TaskName -Action $action -Settings $settings -Force | Out-Null
      try {
        Start-ScheduledTask -TaskName $TaskName -ErrorAction Stop
        Start-Sleep -Milliseconds 650
        return $true
      } finally {
        try { Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue } catch {}
      }
    } catch {}
  }
  if ($UseHiddenFallback) {
    Start-Process -FilePath $FilePath -ArgumentList $ArgumentList -WindowStyle Hidden
  } else {
    Start-Process -FilePath $FilePath -ArgumentList $ArgumentList
  }
  return $false
}

if (-not $NoLaunch) {
  if (Test-Path $ExePath) {
    Write-Host "[DeskMate] Launching DeskMate onboarding wizard..." -ForegroundColor Yellow
    $null = Start-DeskMateOnboardingOnUserDesktop -FilePath $ExePath -ArgumentList "--onboarding" -TaskName "DeskMateOnboarding"
  } else {
    $launchPy = Join-Path $TargetDir "desktop\avatar_desktop.py"
    $launchBin = if (Test-Path $PythonW) { $PythonW } else { $PythonExe }
    Write-Host "[DeskMate] Launching DeskMate desktop app via Python..." -ForegroundColor Yellow
    $null = Start-DeskMateOnboardingOnUserDesktop -FilePath $launchBin -ArgumentList "`"$launchPy`" --onboarding" -TaskName "DeskMateOnboarding" -UseHiddenFallback
  }
  if ($TaskRegistered) {
    try { Start-ScheduledTask -TaskName "DeskMateHostWatcher" -ErrorAction SilentlyContinue } catch {}
  } elseif (Test-Path $WatcherScript) {
    try {
      if (Test-Path $PythonW) {
        Start-Process -FilePath $PythonW -ArgumentList "`"$WatcherScript`"" -WindowStyle Hidden
      } elseif (Test-Path $ExePath) {
        Start-Process -FilePath $ExePath -ArgumentList "--watch-host" -WindowStyle Hidden
      }
    } catch {}
  }
}

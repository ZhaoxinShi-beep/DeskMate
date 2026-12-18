param(
  [switch]$NoLaunch,
  [switch]$NoHooks,
  [switch]$Verify
)

$ErrorActionPreference = "Stop"
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$CoreDir = Join-Path $RepoRoot "core"
$DeskMateHome = if ($env:DESKMATE_HOME) { $env:DESKMATE_HOME } else { Join-Path $env:USERPROFILE ".deskmate" }
$RuntimeDir = Join-Path $DeskMateHome "runtime"
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)

function Resolve-WorkingPython {
  $candidates = @()
  # 1. Windows Python Launcher (`py -3`) checks Registry across ALL drives (C:, D:, E:, ...)
  $pyLauncher = Get-Command "py" -ErrorAction SilentlyContinue
  if ($pyLauncher) {
    try {
      $resolved = & $pyLauncher.Source -3 -c "import sys; print(sys.executable)" 2>$null
      if ($LASTEXITCODE -eq 0 -and $resolved -and (Test-Path $resolved) -and ($resolved -notmatch "WindowsApps")) {
        $candidates += $resolved.Trim()
      }
    } catch {}
  }
  # 2. PATH lookups skipping broken Microsoft Store WindowsApps alias
  foreach ($cmdName in @("python", "python3")) {
    $found = Get-Command $cmdName -All -ErrorAction SilentlyContinue
    if ($found) {
      foreach ($c in $found) {
        if ($c.Source -and ($c.Source -notmatch "WindowsApps")) { $candidates += $c.Source }
      }
    }
  }
  # 3. Registry PythonCore & ContinuumAnalytics across ANY drive/location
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
  # 4. Conda / venv / LocalAppData fallbacks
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
  throw "[DeskMate-Codex] Python 3.8+ not found. Please install Python 3 from https://www.python.org/downloads/ and re-run."
}

function Stop-RunningCodexRuntimeForUpgrade([string]$InstallPath) {
  $norm = if ($InstallPath) { $InstallPath.TrimEnd('\', '/').ToLowerInvariant() } else { "" }
  # Stop ONLY processes belonging to ~/.deskmate/runtime or the official Codex DeskMate plugin cache
  # (NEVER touch Antigravity's ~/.gemini/ plugin processes or ChatGPT.exe itself!)
  try {
    Get-CimInstance Win32_Process -Filter "Name LIKE 'python%'" -ErrorAction SilentlyContinue | Where-Object {
      if (($_.ProcessId -eq $PID) -or (-not $_.CommandLine)) { return $false }
      $ch = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $env:USERPROFILE '.codex' }
      $roots = @((Join-Path $ch 'plugins\cache\deskmate-marketplace\deskmate'), (Join-Path $DeskMateHome 'codex-marketplace\plugins\deskmate'))
      return (Test-DeskMatePythonCommand $_.CommandLine $InstallPath $roots)
    } | ForEach-Object {
      Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
    }
  } catch {}
  if ($norm) {
    try {
      Get-CimInstance Win32_Process -Filter "Name = 'DeskMate.exe'" -ErrorAction SilentlyContinue | ForEach-Object {
        $ep = if ($_.ExecutablePath) { $_.ExecutablePath.ToLowerInvariant() } else { "" }
        if ($ep -eq $norm -or $ep.StartsWith("$norm\")) {
          Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
        }
      }
    } catch {}
  }
}

Write-Host "=====================================================" -ForegroundColor Cyan
Write-Host "  DeskMate for Codex / ChatGPT Desktop v3.4 Installer" -ForegroundColor Cyan
Write-Host "=====================================================" -ForegroundColor Cyan

. (Join-Path $PSScriptRoot 'scripts\runtime_files.ps1')
$PythonExe = Resolve-WorkingPython

Write-Host "[DeskMate-Codex] Installing runtime to $RuntimeDir ..." -ForegroundColor Cyan
New-Item -ItemType Directory -Force -Path $DeskMateHome | Out-Null
$InstallLock = Join-Path $DeskMateHome ".installing"
$WatcherScript = Join-Path $RuntimeDir "bin\host_watcher.py"
$PythonW = Join-Path (Split-Path -Parent $PythonExe) "pythonw.exe"
$ExePath = Join-Path $RuntimeDir "bin\DeskMate.exe"
$AutoStartRegistered = $false
$TaskRegistered = $false
$cfgInfo = $null
$CodexHome = ""

try {
  [System.IO.File]::WriteAllText($InstallLock, "pid=$PID`n", $utf8NoBom)
  Stop-RunningCodexRuntimeForUpgrade $RuntimeDir
  Start-Sleep -Milliseconds 350
  New-Item -ItemType Directory -Force -Path $RuntimeDir | Out-Null

  # Clean stale legacy assets before sync
  $TargetPets = Join-Path $RuntimeDir "web\pets"
  if (Test-Path $TargetPets) {
    Remove-Item -Recurse -Force $TargetPets -ErrorAction SilentlyContinue
  }
  $LegacyPetJs = Join-Path $RuntimeDir "web\js\petting-scene.js"
  if (Test-Path $LegacyPetJs) {
    Remove-Item -Force $LegacyPetJs -ErrorAction SilentlyContinue
  }
  foreach ($sub in @("bin", "server", "desktop", "web", "assets")) {
    $src = Join-Path $CoreDir $sub
    if (Test-Path $src) {
      Copy-Item -Recurse -Force $src $RuntimeDir
    }
  }
  Get-ChildItem -Path $RuntimeDir -Recurse -Force -Include "__pycache__" -Directory -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
  Get-ChildItem -Path $RuntimeDir -Recurse -Force -Include "*.pyc", "*.pyo", "*.log", "*.tmp" -File -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue

  Write-Host "[DeskMate-Codex] Auto-discovering ChatGPT Desktop / Codex paths & installing official plugin..." -ForegroundColor Cyan
  $cfgArgs = @(
    "-B",
    (Join-Path $RuntimeDir "bin\configure_codex.py"),
    "--runtime-dir", $RuntimeDir,
    "--repo-root", $RepoRoot,
    "--agents-md", (Join-Path $RepoRoot "AGENTS.md"),
    "--python", $PythonExe
  )
  if ($env:CODEX_HOME) { $cfgArgs += @("--codex-home", $env:CODEX_HOME) }
  if ($NoHooks) { $cfgArgs += "--no-hooks" }

  $cfgOut = & $PythonExe @cfgArgs
  if ($LASTEXITCODE -ne 0) { throw "[DeskMate-Codex] configure_codex.py failed!" }
  $cfgInfo = $cfgOut | ConvertFrom-Json
  $CodexHome = $cfgInfo.codexHome

  # Only sync loose skill if official ChatGPT Desktop plugin install was unavailable (otherwise plugin owns its skill)
  if (-not $cfgInfo.pluginInstalled) {
    $SkillTarget = Join-Path $CodexHome "skills\deskmate"
    New-Item -ItemType Directory -Force -Path $SkillTarget | Out-Null
    Copy-Item -Recurse -Force (Join-Path $RepoRoot "skills\deskmate\*") $SkillTarget
  }

  # Clear any old user-stopped marker so fresh install launches cleanly
  $stoppedFile = Join-Path $DeskMateHome "stopped_codex.json"
  if (Test-Path $stoppedFile) {
    Remove-Item -Force $stoppedFile -ErrorAction SilentlyContinue
  }

  # Register dedicated Codex Host Auto-Launch & Auto-Exit Watcher via Windows Task Scheduler
  # (Isolated task name DeskMateCodexHostWatcher so it never clashes with Antigravity's DeskMateHostWatcher!)
  if (($env:DESKMATE_NO_AUTOSTART -ne "1") -and (-not $env:DESKMATE_HOME) -and (Test-Path $WatcherScript)) {
    # Clean up any legacy pre-split DeskMateHostWatcher ONLY if it points into ~/.deskmate/runtime (never touch Antigravity!)
    try {
      $legacyTask = Get-ScheduledTask -TaskName "DeskMateHostWatcher" -ErrorAction SilentlyContinue
      if ($legacyTask -and $legacyTask.Actions) {
        $normRt = $RuntimeDir.TrimEnd('\', '/').ToLowerInvariant()
        $pointsToRuntime = $false
        foreach ($act in $legacyTask.Actions) {
          $combined = ("$($act.Execute) $($act.Arguments)").ToLowerInvariant()
          if ($combined.Contains($normRt)) { $pointsToRuntime = $true }
        }
        if ($pointsToRuntime) {
          try { Stop-ScheduledTask -TaskName "DeskMateHostWatcher" -ErrorAction SilentlyContinue } catch {}
          Unregister-ScheduledTask -TaskName "DeskMateHostWatcher" -Confirm:$false -ErrorAction SilentlyContinue
        }
      }
    } catch {}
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
      Register-ScheduledTask -TaskName "DeskMateCodexHostWatcher" -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
      $TaskRegistered = $true
      $AutoStartRegistered = $true
      Remove-ItemProperty -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run" -Name "DeskMateCodexHostWatcher" -ErrorAction SilentlyContinue
    } catch {
      try {
        Set-ItemProperty -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run" -Name "DeskMateCodexHostWatcher" -Value "`"$watchExec`" $watchArg" -ErrorAction Stop
        $AutoStartRegistered = $true
      } catch {}
    }
  }
} finally {
  if (Test-Path $InstallLock) {
    Remove-Item -Force $InstallLock -ErrorAction SilentlyContinue
  }
}

Write-Host "[DeskMate-Codex] Zero-config initialization complete!" -ForegroundColor Green
Write-Host "  - Python:          $($cfgInfo.python)" -ForegroundColor DarkGray
Write-Host "  - Codex Home:      $CodexHome" -ForegroundColor DarkGray
if ($cfgInfo.appExe)      { Write-Host "  - ChatGPT App:     $($cfgInfo.appExe)" -ForegroundColor DarkGray }
if ($cfgInfo.codexBinary) { Write-Host "  - Bundled Engine:  $($cfgInfo.codexBinary)" -ForegroundColor DarkGray }
if ($cfgInfo.pluginInstalled) {
  Write-Host "  - Official Plugin: Enabled ($($cfgInfo.pluginId) via $($cfgInfo.marketplaceRoot))" -ForegroundColor Green
} else {
  Write-Host "  - Official Plugin: Fallback standalone MCP mode ($(if ($cfgInfo.pluginError) { $cfgInfo.pluginError } else { 'plugin CLI unavailable' }))" -ForegroundColor Yellow
}
Write-Host "  - Lifecycle Hooks: $(if ($cfgInfo.hooksEnabled) { 'Enabled ([features].hooks = true + hooks.json)' } else { 'Disabled (-NoHooks)' })" -ForegroundColor DarkGray
if ($AutoStartRegistered) { Write-Host "  - Auto-Wake Watch: Enabled (Task Scheduler 'DeskMateCodexHostWatcher' — ChatGPT Desktop / Codex only)" -ForegroundColor DarkGray }
Write-Host "[DeskMate-Codex] All configs initialized (no manual editing needed). Restart ChatGPT Desktop / Codex to activate!" -ForegroundColor Green

function Start-DeskMateOnboardingOnUserDesktop([string]$FilePath, [string]$ArgumentList, [string]$TaskName, [switch]$UseHiddenFallback) {
  # Run via a one-shot no-trigger scheduled task so the onboarding window launches on the user's real interactive desktop
  # under svchost.exe and survives Codex/Agent terminal Job Object cleanup (exebox/sandbox runner termination).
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
    Write-Host "[DeskMate-Codex] Launching DeskMate onboarding wizard..." -ForegroundColor Yellow
    $null = Start-DeskMateOnboardingOnUserDesktop -FilePath $ExePath -ArgumentList "--onboarding" -TaskName "DeskMateCodexOnboarding"
  } else {
    $launchPy = Join-Path $RuntimeDir "desktop\avatar_desktop.py"
    $launchBin = if (Test-Path $PythonW) { $PythonW } else { $PythonExe }
    Write-Host "[DeskMate-Codex] Launching DeskMate desktop app via Python..." -ForegroundColor Yellow
    $null = Start-DeskMateOnboardingOnUserDesktop -FilePath $launchBin -ArgumentList "`"$launchPy`" --onboarding" -TaskName "DeskMateCodexOnboarding" -UseHiddenFallback
  }
  if ($TaskRegistered) {
    try { Start-ScheduledTask -TaskName "DeskMateCodexHostWatcher" -ErrorAction SilentlyContinue } catch {}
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

if ($Verify) {
  Write-Host ""
  Write-Host "[DeskMate-Codex] Running self-verification (doctor.py)..." -ForegroundColor Cyan
  & $PythonExe -B (Join-Path $CoreDir "bin\doctor.py")
  if ($LASTEXITCODE -ne 0) {
    throw "[DeskMate-Codex] Verification reported issues (see doctor output above)."
  }
}

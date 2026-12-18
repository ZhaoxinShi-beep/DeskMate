param(
  [ValidateSet("auto", "antigravity")]
  [string]$Platform = "antigravity",
  [switch]$NoLaunch,
  [switch]$Verify
)

$ErrorActionPreference = "Stop"
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$DeskMateHome = if ($env:DESKMATE_HOME) { $env:DESKMATE_HOME } else { Join-Path $env:USERPROFILE ".deskmate" }
$DoctorPy = Join-Path $Root "core\bin\doctor.py"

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

Write-Host "=====================================================" -ForegroundColor Cyan
Write-Host "   DeskMate (桌伴) v3.4 Antigravity Plugin Installer " -ForegroundColor Cyan
Write-Host "=====================================================" -ForegroundColor Cyan

$PythonExe = Resolve-WorkingPython
$script = Join-Path $Root "adapters\antigravity\install.ps1"
if (-not (Test-Path $script)) {
  throw "[DeskMate] Antigravity installer not found: $script"
}
& $script -NoLaunch

function Start-DeskMateOnboardingOnUserDesktop([string]$FilePath, [string]$ArgumentList, [string]$TaskName, [switch]$UseHiddenFallback) {
  # Run via a one-shot no-trigger scheduled task so the onboarding window launches on the user's real interactive desktop
  # under svchost.exe and survives AI Agent terminal Job Object cleanup.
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
  $agyDir = Join-Path $env:USERPROFILE ".gemini\config\plugins\deskmate"
  $pathsFile = Join-Path $DeskMateHome "paths.json"
  if (Test-Path $pathsFile) {
    try {
      $pObj = [System.IO.File]::ReadAllText($pathsFile, [System.Text.Encoding]::UTF8).TrimStart([char]0xFEFF) | ConvertFrom-Json
      if ($pObj.antigravity -and $pObj.antigravity.pluginDir) { $agyDir = [string]$pObj.antigravity.pluginDir }
    } catch {}
  }

  $launchExe = Join-Path $agyDir "bin\DeskMate.exe"
  $launchPy = Join-Path $agyDir "desktop\avatar_desktop.py"
  $pythonW = Join-Path (Split-Path -Parent $PythonExe) "pythonw.exe"
  if (Test-Path $launchExe) {
    Write-Host "[DeskMate] Launching DeskMate onboarding wizard..." -ForegroundColor Yellow
    $null = Start-DeskMateOnboardingOnUserDesktop -FilePath $launchExe -ArgumentList "--onboarding" -TaskName "DeskMateOnboarding"
  } elseif (Test-Path $launchPy) {
    $launchBin = if (Test-Path $pythonW) { $pythonW } else { $PythonExe }
    Write-Host "[DeskMate] Launching DeskMate desktop app via Python..." -ForegroundColor Yellow
    $null = Start-DeskMateOnboardingOnUserDesktop -FilePath $launchBin -ArgumentList "`"$launchPy`" --onboarding" -TaskName "DeskMateOnboarding" -UseHiddenFallback
  }

  if (($env:DESKMATE_NO_AUTOSTART -ne "1") -and (-not $env:DESKMATE_HOME)) {
    try {
      $task = Get-ScheduledTask -TaskName "DeskMateHostWatcher" -ErrorAction SilentlyContinue
      if ($task) {
        Start-ScheduledTask -TaskName "DeskMateHostWatcher" -ErrorAction SilentlyContinue
      }
    } catch {}
  }
}

if ($Verify) {
  Write-Host ""
  Write-Host "[DeskMate] Running self-verification (doctor.py)..." -ForegroundColor Cyan
  & $PythonExe -B $DoctorPy --platform antigravity
  if ($LASTEXITCODE -ne 0) {
    throw "[DeskMate] Verification reported issues (see doctor output above)."
  }
}

Write-Host ""
Write-Host "[DeskMate] Antigravity plugin installed — ready to use!" -ForegroundColor Green

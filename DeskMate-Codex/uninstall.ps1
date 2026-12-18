param(
  [switch]$PurgeConfig
)

$ErrorActionPreference = "Stop"
$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
$DeskMateHome = if ($env:DESKMATE_HOME) { $env:DESKMATE_HOME } else { Join-Path $env:USERPROFILE ".deskmate" }
$RuntimeDir = Join-Path $DeskMateHome "runtime"
. (Join-Path $PSScriptRoot 'scripts\runtime_files.ps1')

function Resolve-CodexHome {
  if ($env:CODEX_HOME) { return $env:CODEX_HOME }
  $pathsFile = Join-Path $DeskMateHome "paths.json"
  if (Test-Path $pathsFile) {
    try {
      $pObj = [System.IO.File]::ReadAllText($pathsFile, [System.Text.Encoding]::UTF8).TrimStart([char]0xFEFF) | ConvertFrom-Json
      if ($pObj.codex -and $pObj.codex.codexHome) { return [string]$pObj.codex.codexHome }
    } catch {}
  }
  return (Join-Path $env:USERPROFILE ".codex")
}

function Stop-ProcessUnderPath([string]$RootPath) {
  if (-not $RootPath) { return }
  $norm = $RootPath.TrimEnd('\', '/').ToLowerInvariant()
  try {
    Get-CimInstance Win32_Process -Filter "Name = 'DeskMate.exe'" -ErrorAction SilentlyContinue | ForEach-Object {
      $ep = if ($_.ExecutablePath) { $_.ExecutablePath.ToLowerInvariant() } else { "" }
      if ($ep -eq $norm -or $ep.StartsWith("$norm\")) {
        Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
      }
    }
  } catch {}
  try {
    Get-CimInstance Win32_Process -Filter "Name LIKE 'python%'" -ErrorAction SilentlyContinue | Where-Object {
      ($_.ProcessId -ne $PID) -and (Test-DeskMatePythonCommand $_.CommandLine $RootPath @(
        (Join-Path $CodexHome 'plugins\cache\deskmate-marketplace\deskmate'), (Join-Path $DeskMateHome 'codex-marketplace\plugins\deskmate')))
    } | ForEach-Object {
      Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
    }
  } catch {}
}

$CodexHome = Resolve-CodexHome

Write-Host "=======================================================" -ForegroundColor Yellow
Write-Host "  DeskMate for Codex / ChatGPT Desktop v3.4 Uninstaller" -ForegroundColor Yellow
Write-Host "=======================================================" -ForegroundColor Yellow
Write-Host "[DeskMate-Codex] Uninstalling from $CodexHome ..." -ForegroundColor Yellow

# 1. Uninstall official ChatGPT Desktop plugin & local marketplace (if registered)
$codexBin = ""
$pathsFile = Join-Path $DeskMateHome "paths.json"
if (Test-Path $pathsFile) {
  try {
    $pObj = [System.IO.File]::ReadAllText($pathsFile, [System.Text.Encoding]::UTF8).TrimStart([char]0xFEFF) | ConvertFrom-Json
    if ($pObj.codex -and $pObj.codex.codexBinary) { $codexBin = [string]$pObj.codex.codexBinary }
  } catch {}
}
if ($codexBin -and (Test-Path $codexBin)) {
  try {
    $prevCh = $env:CODEX_HOME
    $env:CODEX_HOME = $CodexHome
    & $codexBin plugin remove "deskmate@deskmate-marketplace" 2>$null | Out-Null
    & $codexBin plugin marketplace remove "deskmate-marketplace" 2>$null | Out-Null
    $env:CODEX_HOME = $prevCh
    Write-Host "[DeskMate-Codex] Unregistered official plugin deskmate@deskmate-marketplace" -ForegroundColor Green
  } catch {}
}
$pluginCacheDir = Join-Path $CodexHome "plugins\cache\deskmate-marketplace"
if (Test-Path $pluginCacheDir) {
  Remove-Item -Recurse -Force $pluginCacheDir -ErrorAction SilentlyContinue
}
$marketplaceDir = Join-Path $DeskMateHome "codex-marketplace"
if (Test-Path $marketplaceDir) {
  Remove-Item -Recurse -Force $marketplaceDir -ErrorAction SilentlyContinue
}

# 1b. Remove legacy loose Codex / ChatGPT Desktop skill
$skillDir = Join-Path $CodexHome "skills\deskmate"
if (Test-Path $skillDir) {
  Remove-Item -Recurse -Force $skillDir
  Write-Host "[DeskMate-Codex] Removed Codex skill: $skillDir" -ForegroundColor Green
}

# 2. Clean [mcp_servers.deskmate], [plugins."deskmate@deskmate-marketplace"] & [marketplaces.deskmate-marketplace] from config.toml
$tomlPath = Join-Path $CodexHome "config.toml"
if (Test-Path $tomlPath) {
  $raw = [System.IO.File]::ReadAllText($tomlPath, [System.Text.Encoding]::UTF8).TrimStart([char]0xFEFF)
  $cleaned = [regex]::Replace($raw, "(?ms)^\[mcp_servers\.deskmate\.env\].*?(?=^\[|\z)", "")
  $cleaned = [regex]::Replace($cleaned, "(?ms)^\[mcp_servers\.deskmate\].*?(?=^\[|\z)", "")
  $cleaned = [regex]::Replace($cleaned, '(?ms)^\[plugins\."deskmate@deskmate-marketplace"\].*?(?=^\[|\z)', "")
  $cleaned = [regex]::Replace($cleaned, "(?ms)^\[marketplaces\.deskmate-marketplace\].*?(?=^\[|\z)", "")
  $out = if ($cleaned.Trim()) { $cleaned.Trim() + "`n" } else { "" }
  Write-DeskMateAtomicText $tomlPath $out $utf8NoBom
  Write-Host "[DeskMate-Codex] Cleaned DeskMate entries from $tomlPath" -ForegroundColor Green
}

# 3. Remove ONLY DeskMate report_state.py entries from hooks.json (preserve other tools' hooks)
$hooksPath = Join-Path $CodexHome "hooks.json"
if (Test-Path $hooksPath) {
  try {
    $rawH = [System.IO.File]::ReadAllText($hooksPath, [System.Text.Encoding]::UTF8).TrimStart([char]0xFEFF)
    $parsed = $rawH | ConvertFrom-Json
    if ($parsed -and $parsed.hooks) {
      $newHooks = [ordered]@{}
      $hookTarget = (Join-Path $RuntimeDir "bin\report_state.py").Replace('\', '/')
      $changed = $false
      foreach ($prop in $parsed.hooks.PSObject.Properties) {
        $kept = @()
        foreach ($entry in @($prop.Value)) {
          if ($entry.hooks -is [array]) {
            $remaining = @()
            foreach ($h in $entry.hooks) {
              if ($h.command -match '^\s*(?:"[^"]+"|''[^'']+''|\S+)\s+(?:"([^"]+)"|''([^'']+)''|(\S+))\s+--hook\s*$') {
                $scriptArg = ([string]$Matches[1] + [string]$Matches[2] + [string]$Matches[3]).Replace('\', '/')
                if ($scriptArg.StartsWith('~/')) { $scriptArg = $env:USERPROFILE.Replace('\','/') + $scriptArg.Substring(1) }
                if ($scriptArg -eq $hookTarget -and (!$h.type -or $h.type -eq 'command')) { $changed = $true; continue }
              }
              $remaining += $h
            }
            if ($entry.hooks.Count -gt 0 -and $remaining.Count -eq 0) { continue }
            $entry.hooks = $remaining
          }
          $kept += $entry
        }
        if ($kept.Count -gt 0 -or @($prop.Value).Count -eq 0) { $newHooks[$prop.Name] = $kept }
      }
      $parsed.hooks = $newHooks
      if ($changed) { Write-DeskMateAtomicText $hooksPath (($parsed | ConvertTo-Json -Depth 100) + "`n") $utf8NoBom }
      Write-Host "[DeskMate-Codex] Cleaned DeskMate lifecycle hooks from $hooksPath" -ForegroundColor Green
    }
  } catch {}
}

# 4. Strip DeskMate rule block from $CODEX_HOME/AGENTS.md (preserve user's other instructions)
$agentsPath = Join-Path $CodexHome "AGENTS.md"
if (Test-Path $agentsPath) {
  try {
    $rawA = [System.IO.File]::ReadAllText($agentsPath, [System.Text.Encoding]::UTF8).TrimStart([char]0xFEFF)
    $managed = '(?ms)^<!-- deskmate-codex:begin -->\r?$.*?^<!-- deskmate-codex:end -->\r?$'
    $cleanedA = [regex]::Replace($rawA, $managed, "")
    $ruleFile = Join-Path $PSScriptRoot "AGENTS.md"
    if ($cleanedA -ceq $rawA -and (Test-Path -LiteralPath $ruleFile)) {
      $rule = [System.IO.File]::ReadAllText($ruleFile).Trim()
      $lines = ($rule -split '\r?\n') | ForEach-Object { [regex]::Escape($_) }
      $cleanedA = [regex]::Replace($rawA, ('(?m)^' + ($lines -join '\r?\n') + '\r?$'), "")
    }
    if ($cleanedA -cne $rawA) {
      Write-DeskMateAtomicText $agentsPath $cleanedA $utf8NoBom
      Write-Host "[DeskMate-Codex] Cleaned DeskMate section from $agentsPath" -ForegroundColor Green
    }
  } catch {}
}

# 5. Stop ONLY Codex runtime processes, unregister DeskMateCodexHostWatcher, and remove ~/.deskmate/runtime
Stop-ProcessUnderPath $RuntimeDir
Start-Sleep -Milliseconds 250
if (-not $env:DESKMATE_HOME) {
  try { Unregister-ScheduledTask -TaskName "DeskMateCodexHostWatcher" -Confirm:$false -ErrorAction SilentlyContinue } catch {}
  try { Unregister-ScheduledTask -TaskName "DeskMateCodexOnboarding" -Confirm:$false -ErrorAction SilentlyContinue } catch {}
  try { Remove-ItemProperty -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run" -Name "DeskMateCodexHostWatcher" -ErrorAction SilentlyContinue } catch {}
}
if (Test-Path $RuntimeDir) {
  Remove-Item -Recurse -Force $RuntimeDir -ErrorAction SilentlyContinue
  Write-Host "[DeskMate-Codex] Removed Codex runtime: $RuntimeDir" -ForegroundColor Green
}

# 6. Optional full config purge (safely skips ~/.deskmate if another DeskMate plugin dir still exists)
$otherPluginDir = Join-Path $env:USERPROFILE ".gemini\config\plugins\deskmate\plugin.json"
if ($PurgeConfig) {
  if ((-not $env:DESKMATE_HOME) -and (Test-Path $otherPluginDir)) {
    Write-Host "[DeskMate-Codex] Preserved $DeskMateHome (user packs/config) because another DeskMate plugin installation was detected." -ForegroundColor Yellow
  } elseif (Test-Path $DeskMateHome) {
    Remove-Item -Recurse -Force $DeskMateHome -ErrorAction SilentlyContinue
    Write-Host "[DeskMate-Codex] Purged user config & packs directory: $DeskMateHome" -ForegroundColor Yellow
  }
}

Write-Host "[DeskMate-Codex] Uninstalled cleanly!" -ForegroundColor Green

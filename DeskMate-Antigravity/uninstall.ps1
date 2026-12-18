param(
  [ValidateSet("all", "antigravity")]
  [string]$Platform = "antigravity",
  [switch]$PurgeConfig
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "=======================================================" -ForegroundColor Yellow
Write-Host "  DeskMate (桌伴) v3.4 Antigravity Plugin Uninstaller  " -ForegroundColor Yellow
Write-Host "=======================================================" -ForegroundColor Yellow

$script = Join-Path $Root "adapters\antigravity\uninstall.ps1"
if (-not (Test-Path $script)) {
  throw "[DeskMate] Antigravity uninstaller not found: $script"
}
$params = @{}
if ($PurgeConfig) { $params["PurgeConfig"] = $true }
& $script @params

Write-Host ""
Write-Host "[DeskMate] Uninstall completed cleanly!" -ForegroundColor Green

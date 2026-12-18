function Test-DeskMatePythonCommand([string]$CommandLine, [string]$RuntimeDir, [string[]]$PluginRoots) {
  # Match the interpreter's script argument, including paths containing spaces.
  if ($CommandLine -notmatch '^\s*(?:"[^"]+"|\S+)\s+(?:-(?:B|u|I)\s+)*(?:"([^"]+)"|([^\s"]+))(?:\s|$)') { return $false }
  $scriptPath = ([string]$Matches[1] + [string]$Matches[2]).Replace('/', '\')
  foreach ($rel in 'bin\host_watcher.py','desktop\avatar_desktop.py','server\avatar_server.py','server\mcp_server.py') {
    if ($scriptPath -eq (Join-Path $RuntimeDir $rel)) { return $true }
  }
  foreach ($root in $PluginRoots) {
    $prefix = $root.TrimEnd('\') + '\'
    if ($scriptPath.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase)) {
      $suffix = $scriptPath.Substring($prefix.Length)
      if ($suffix -match '^(?:[\w.-]+\\)?core\\server\\mcp_server\.py$' -and !$suffix.StartsWith('..\')) { return $true }
    }
  }
  return $false
}

function Write-DeskMateAtomicText([string]$Path, [string]$Text, [System.Text.Encoding]$Encoding) {
  $tmp = $Path + '.' + [guid]::NewGuid().ToString('N') + '.tmp'
  try {
    [System.IO.File]::WriteAllText($tmp, $Text, $Encoding)
    if ([System.IO.File]::Exists($Path)) { [System.IO.File]::Replace($tmp, $Path, [System.Management.Automation.Language.NullString]::Value) }
    else { [System.IO.File]::Move($tmp, $Path) }
  } finally {
    if ([System.IO.File]::Exists($tmp)) { [System.IO.File]::Delete($tmp) }
  }
}

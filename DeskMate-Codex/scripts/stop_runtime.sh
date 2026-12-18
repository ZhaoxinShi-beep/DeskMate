# Only a Python invocation with one of this install's entry scripts may match.
stop_deskmate_runtime() {
  local root_re pattern
  root_re=$(printf '%s' "$1" | sed 's/[][\\.^$*+?(){}|]/\\&/g')
  pattern="^([^[:space:]]*/)?python(w|[0-9.]+)?[[:space:]]+(-[BuI]+[[:space:]]+)*$root_re/(bin/host_watcher|desktop/avatar_desktop|server/(avatar_server|mcp_server))[.]py([[:space:]]|$)"
  pkill -u "$(id -u)" -f "$pattern" 2>/dev/null || true
}

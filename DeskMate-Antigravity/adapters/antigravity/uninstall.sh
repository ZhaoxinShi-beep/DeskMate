#!/usr/bin/env bash
set -euo pipefail

PURGE_CONFIG=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --purge-config) PURGE_CONFIG=1; shift ;;
    -h|--help)
      echo "Usage: ./adapters/antigravity/uninstall.sh [--purge-config]"
      exit 0
      ;;
    *)
      echo "[DeskMate] Unknown option: $1" >&2
      exit 1
      ;;
  esac
done

DESKMATE_HOME="${DESKMATE_HOME:-$HOME/.deskmate}"
RUNTIME_DIR="$DESKMATE_HOME/runtime"
PYTHON_BIN="$(command -v python3 || command -v python || true)"

resolve_agy_plugin_dir() {
  local cfg="${ANTIGRAVITY_CONFIG_DIR:-${GEMINI_CONFIG_DIR:-}}"
  if [[ -n "$cfg" ]]; then
    printf '%s' "$cfg/plugins/deskmate"
    return
  fi
  if [[ -n "$PYTHON_BIN" && -f "$DESKMATE_HOME/paths.json" ]]; then
    local discovered
    discovered="$("$PYTHON_BIN" -c 'import json,sys; d=json.load(open(sys.argv[1], encoding="utf-8-sig")); print((d.get("antigravity") or {}).get("pluginDir") or "")' "$DESKMATE_HOME/paths.json" 2>/dev/null || true)"
    if [[ -n "$discovered" ]]; then
      printf '%s' "$discovered"
      return
    fi
  fi
  printf '%s' "$HOME/.gemini/config/plugins/deskmate"
}

AGY_PLUGIN_DIR="$(resolve_agy_plugin_dir)"
HAS_STANDALONE_RUNTIME=0
[[ -f "$RUNTIME_DIR/server/mcp_server.py" ]] && HAS_STANDALONE_RUNTIME=1

echo "[DeskMate] Uninstalling Antigravity plugin ($AGY_PLUGIN_DIR)..."

# 1. Stop processes launched from Antigravity's plugin dir
if [[ "$DESKMATE_HOME" == "$HOME/.deskmate" ]]; then
  if [[ "$HAS_STANDALONE_RUNTIME" -eq 1 ]]; then
    pkill -f "$AGY_PLUGIN_DIR/desktop/avatar_desktop.py" 2>/dev/null || true
    pkill -f "$AGY_PLUGIN_DIR/server/avatar_server.py" 2>/dev/null || true
    pkill -f "$AGY_PLUGIN_DIR/bin/host_watcher.py" 2>/dev/null || true
    pkill -f "$AGY_PLUGIN_DIR/sidecars/bridge/sidecar_bridge.py" 2>/dev/null || true
  else
    pkill -f "avatar_desktop.py" 2>/dev/null || true
    pkill -f "avatar_server.py" 2>/dev/null || true
    pkill -f "host_watcher.py" 2>/dev/null || true
    pkill -f "sidecar_bridge.py" 2>/dev/null || true
  fi
fi

# 2. Remove Antigravity plugin directory & bridge state
rm -rf "$AGY_PLUGIN_DIR"
rm -f "$DESKMATE_HOME/bridge.json" "$DESKMATE_HOME/sidecar.json" "$DESKMATE_HOME/session_boot.json"
echo "[DeskMate] Cleaned Antigravity plugin ($AGY_PLUGIN_DIR)."

# 3. Clean Antigravity shortcuts & autostart watcher
if [[ "$DESKMATE_HOME" == "$HOME/.deskmate" ]]; then
  rm -f "$HOME/.config/autostart/deskmate-watcher.desktop" \
        "$HOME/.local/bin/deskmate" \
        "$HOME/.local/share/applications/deskmate.desktop"
fi

if [[ "$PURGE_CONFIG" -eq 1 ]]; then
  if [[ "$HAS_STANDALONE_RUNTIME" -eq 1 ]]; then
    echo "[DeskMate] Skipped --purge-config because ~/.deskmate/runtime is still in use by a separate DeskMate installation."
  else
    rm -rf "$DESKMATE_HOME"
    echo "[DeskMate] Purged user config & packs directory: $DESKMATE_HOME"
  fi
fi

echo "[DeskMate] Antigravity plugin uninstalled cleanly!"

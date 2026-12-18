#!/usr/bin/env bash
set -euo pipefail

PURGE_CONFIG=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --purge-config) PURGE_CONFIG=1; shift ;;
    -h|--help)
      echo "Usage: ./uninstall.sh [--purge-config]"
      exit 0
      ;;
    *)
      echo "[DeskMate-Codex] Unknown option: $1" >&2
      exit 1
      ;;
  esac
done

DESKMATE_HOME="${DESKMATE_HOME:-$HOME/.deskmate}"
RUNTIME_DIR="$DESKMATE_HOME/runtime"
PYTHON_BIN="$(command -v python3 || command -v python || true)"

resolve_codex_home() {
  if [[ -n "${CODEX_HOME:-}" ]]; then
    printf '%s' "$CODEX_HOME"
    return
  fi
  if [[ -n "$PYTHON_BIN" && -f "$DESKMATE_HOME/paths.json" ]]; then
    local discovered
    discovered="$("$PYTHON_BIN" -c 'import json,sys; d=json.load(open(sys.argv[1], encoding="utf-8-sig")); print((d.get("codex") or {}).get("codexHome") or "")' "$DESKMATE_HOME/paths.json" 2>/dev/null || true)"
    if [[ -n "$discovered" ]]; then
      printf '%s' "$discovered"
      return
    fi
  fi
  printf '%s' "$HOME/.codex"
}

CODEX_HOME_RESOLVED="$(resolve_codex_home)"

echo "================================================================"
echo "  DeskMate for Codex / ChatGPT Desktop v3.4 Uninstaller"
echo "================================================================"
echo "[DeskMate-Codex] Uninstalling from $CODEX_HOME_RESOLVED ..."

# 1. Uninstall official ChatGPT Desktop plugin & local marketplace + loose skill
CODEX_BIN=""
if [[ -n "$PYTHON_BIN" && -f "$DESKMATE_HOME/paths.json" ]]; then
  CODEX_BIN="$("$PYTHON_BIN" -c 'import json,sys; d=json.load(open(sys.argv[1], encoding="utf-8-sig")); print((d.get("codex") or {}).get("codexBinary") or "")' "$DESKMATE_HOME/paths.json" 2>/dev/null || true)"
fi
if [[ -n "$CODEX_BIN" && -x "$CODEX_BIN" ]]; then
  CODEX_HOME="$CODEX_HOME_RESOLVED" "$CODEX_BIN" plugin remove "deskmate@deskmate-marketplace" >/dev/null 2>&1 || true
  CODEX_HOME="$CODEX_HOME_RESOLVED" "$CODEX_BIN" plugin marketplace remove "deskmate-marketplace" >/dev/null 2>&1 || true
fi
rm -rf "$CODEX_HOME_RESOLVED/plugins/cache/deskmate-marketplace" "$DESKMATE_HOME/codex-marketplace" "$CODEX_HOME_RESOLVED/skills/deskmate"

# 2. Clean config.toml, hooks.json & AGENTS.md (UTF-8 no BOM)
if [[ -n "$PYTHON_BIN" ]]; then
  "$PYTHON_BIN" -B - "$CODEX_HOME_RESOLVED" "$RUNTIME_DIR" "$(dirname "${BASH_SOURCE[0]}")/core/bin" <<'PYEOF'
import json, re, sys
from pathlib import Path

codex_home = Path(sys.argv[1])
toml_path = codex_home / "config.toml"
if toml_path.is_file():
    raw = toml_path.read_text(encoding="utf-8-sig")
    cleaned = re.sub(r"(?ms)^\[mcp_servers\.deskmate\.env\].*?(?=^\[|\Z)", "", raw)
    cleaned = re.sub(r"(?ms)^\[mcp_servers\.deskmate\].*?(?=^\[|\Z)", "", cleaned)
    cleaned = re.sub(r'(?ms)^\[plugins\."deskmate@deskmate-marketplace"\].*?(?=^\[|\Z)', "", cleaned)
    cleaned = re.sub(r"(?ms)^\[marketplaces\.deskmate-marketplace\].*?(?=^\[|\Z)", "", cleaned)
    toml_path.write_text(cleaned.strip() + ("\n" if cleaned.strip() else ""), encoding="utf-8")

hooks_path = codex_home / "hooks.json"
if hooks_path.is_file():
    sys.path.insert(0, sys.argv[3])
    from configure_codex import _merge_hooks_json
    _merge_hooks_json(hooks_path, sys.executable, str(Path(sys.argv[2]).resolve() / "bin" / "report_state.py"), enabled=False)

sys.path.insert(0, sys.argv[3])
from configure_codex import _merge_agents_md
_merge_agents_md(codex_home / "AGENTS.md", Path(sys.argv[3]).resolve().parents[1] / "AGENTS.md", enabled=False)
PYEOF
fi
echo "[DeskMate-Codex] Cleaned config.toml, hooks.json, AGENTS.md & skill."

# 3. Stop ONLY Codex runtime processes & clean Codex shortcuts/runtime
. "$(dirname "${BASH_SOURCE[0]}")/scripts/stop_runtime.sh"
stop_deskmate_runtime "$RUNTIME_DIR"

if [[ "$DESKMATE_HOME" == "$HOME/.deskmate" ]]; then
  rm -f "$HOME/.config/autostart/deskmate-codex-watcher.desktop" \
        "$HOME/.local/bin/deskmate-codex" \
        "$HOME/.local/share/applications/deskmate-codex.desktop"
fi
rm -rf "$RUNTIME_DIR"
echo "[DeskMate-Codex] Removed Codex runtime & desktop shortcuts."

if [[ "$PURGE_CONFIG" -eq 1 ]]; then
  if [[ "$DESKMATE_HOME" == "$HOME/.deskmate" && -f "$HOME/.gemini/config/plugins/deskmate/plugin.json" ]]; then
    echo "[DeskMate-Codex] Preserved $DESKMATE_HOME (user packs/config) because another DeskMate plugin installation was detected."
  else
    rm -rf "$DESKMATE_HOME"
    echo "[DeskMate-Codex] Purged user config & packs directory: $DESKMATE_HOME"
  fi
fi

echo "[DeskMate-Codex] Uninstalled cleanly!"

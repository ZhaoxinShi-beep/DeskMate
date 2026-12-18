#!/usr/bin/env bash
set -euo pipefail

NO_LAUNCH=0
NO_HOOKS=0
VERIFY=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --no-launch) NO_LAUNCH=1; shift ;;
    --no-hooks)  NO_HOOKS=1; shift ;;
    --verify)    VERIFY=1; shift ;;
    -h|--help)
      cat <<'EOF'
DeskMate for Codex / ChatGPT Desktop v3.4 Installer (Linux / macOS)

Usage:
  bash ./install.sh [--no-launch] [--no-hooks] [--verify]

Options:
  --no-launch   Install & configure only; do not launch DeskMate onboarding window
  --no-hooks    Skip lifecycle hooks registration in $CODEX_HOME/hooks.json (pure MCP + Skill mode)
  --verify      Run doctor.py self-verification (config integrity + live MCP stdio handshake) after install
EOF
      exit 0
      ;;
    *)
      echo "[DeskMate-Codex] Unknown option: $1" >&2
      exit 1
      ;;
  esac
done

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CORE_DIR="$REPO_ROOT/core"
DESKMATE_HOME="${DESKMATE_HOME:-$HOME/.deskmate}"
RUNTIME_DIR="$DESKMATE_HOME/runtime"

# 1. Detect real Python 3 (>= 3.8) across venv, conda, PATH, pyenv, homebrew, /usr/local
PY_CANDIDATES=()
[[ -n "${VIRTUAL_ENV:-}" ]] && PY_CANDIDATES+=("$VIRTUAL_ENV/bin/python3")
[[ -n "${CONDA_PREFIX:-}" ]] && PY_CANDIDATES+=("$CONDA_PREFIX/bin/python3")
PY_CANDIDATES+=(
  "$(command -v python3 2>/dev/null || true)"
  "$(command -v python 2>/dev/null || true)"
  "$HOME/.pyenv/shims/python3"
  /usr/bin/python3
  /usr/local/bin/python3
  /opt/homebrew/bin/python3
  /opt/conda/bin/python3
)

PYTHON_BIN=""
for cand in "${PY_CANDIDATES[@]}"; do
  if [[ -n "$cand" && -x "$cand" ]]; then
    if "$cand" -c "import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)" >/dev/null 2>&1; then
      PYTHON_BIN="$cand"
      break
    fi
  fi
done

if [[ -z "$PYTHON_BIN" ]]; then
  echo "[DeskMate-Codex] Error: Python 3.8+ is required. Please install python3 first." >&2
  exit 1
fi

echo "================================================================"
echo "  DeskMate for Codex / ChatGPT Desktop v3.4 (Linux/macOS)"
echo "================================================================"
echo "[DeskMate-Codex] Installing runtime to $RUNTIME_DIR ..."
mkdir -p "$RUNTIME_DIR" "$DESKMATE_HOME"
INSTALL_LOCK="$DESKMATE_HOME/.installing"
cleanup_lock() {
  rm -f "$INSTALL_LOCK" 2>/dev/null || true
}
trap cleanup_lock EXIT
printf 'pid=%s\n' "$$" > "$INSTALL_LOCK"

# Stop ONLY processes belonging to $RUNTIME_DIR so unrelated installations are untouched
. "$REPO_ROOT/scripts/stop_runtime.sh"
stop_deskmate_runtime "$RUNTIME_DIR"
sleep 0.25

rm -rf "$RUNTIME_DIR/web/pets" "$RUNTIME_DIR/web/js/petting-scene.js"

for sub in bin server desktop web assets; do
  if [[ -d "$CORE_DIR/$sub" ]]; then
    mkdir -p "$RUNTIME_DIR/$sub"
    cp -Rf "$CORE_DIR/$sub/." "$RUNTIME_DIR/$sub/"
  fi
done

# Remove Windows-only binary & any cache artifacts on Linux/macOS
rm -f "$RUNTIME_DIR/bin/DeskMate.exe"
find "$RUNTIME_DIR" -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
find "$RUNTIME_DIR" -type f \( -name "*.pyc" -o -name "*.pyo" -o -name "*.log" -o -name "*.tmp" \) -delete 2>/dev/null || true

chmod +x "$RUNTIME_DIR/bin/report_state.py" \
         "$RUNTIME_DIR/bin/discover_hosts.py" \
         "$RUNTIME_DIR/bin/configure_codex.py" \
         "$RUNTIME_DIR/bin/host_watcher.py" \
         "$RUNTIME_DIR/bin/doctor.py" \
         "$RUNTIME_DIR/server/mcp_server.py" \
         "$RUNTIME_DIR/server/avatar_server.py" \
         "$RUNTIME_DIR/desktop/avatar_desktop.py" 2>/dev/null || true

# 2. Auto-discover ChatGPT Desktop / Codex paths & install official plugin + configs
echo "[DeskMate-Codex] Auto-discovering ChatGPT Desktop / Codex paths & installing official plugin..."
CFG_ARGS=(
  -B "$RUNTIME_DIR/bin/configure_codex.py"
  --runtime-dir "$RUNTIME_DIR"
  --repo-root "$REPO_ROOT"
  --agents-md "$REPO_ROOT/AGENTS.md"
  --python "$PYTHON_BIN"
)
[[ -n "${CODEX_HOME:-}" ]] && CFG_ARGS+=(--codex-home "$CODEX_HOME")
[[ "$NO_HOOKS" -eq 1 ]] && CFG_ARGS+=(--no-hooks)

CFG_JSON="$("$PYTHON_BIN" "${CFG_ARGS[@]}")"
CODEX_HOME_RESOLVED="$("$PYTHON_BIN" -c "import json,sys; print(json.loads(sys.argv[1])['codexHome'])" "$CFG_JSON")"
APP_EXE_RESOLVED="$("$PYTHON_BIN" -c "import json,sys; print(json.loads(sys.argv[1]).get('appExe') or '')" "$CFG_JSON")"
CODEX_BIN_RESOLVED="$("$PYTHON_BIN" -c "import json,sys; print(json.loads(sys.argv[1]).get('codexBinary') or '')" "$CFG_JSON")"
PLUGIN_INSTALLED="$("$PYTHON_BIN" -c "import json,sys; print('1' if json.loads(sys.argv[1]).get('pluginInstalled') else '0')" "$CFG_JSON")"
PLUGIN_ID_RESOLVED="$("$PYTHON_BIN" -c "import json,sys; print(json.loads(sys.argv[1]).get('pluginId') or '')" "$CFG_JSON")"

# 3. Sync loose skill only when official ChatGPT Desktop plugin install was unavailable
if [[ "$PLUGIN_INSTALLED" != "1" ]]; then
  SKILL_TARGET="$CODEX_HOME_RESOLVED/skills/deskmate"
  mkdir -p "$SKILL_TARGET"
  cp -Rf "$REPO_ROOT/skills/deskmate/." "$SKILL_TARGET/"
fi

# 4. Create convenient ~/.local/bin/deskmate-codex command & Linux .desktop shortcut (only for default DESKMATE_HOME)
if [[ "$DESKMATE_HOME" == "$HOME/.deskmate" && "${DESKMATE_NO_AUTOSTART:-0}" != "1" ]]; then
  LOCAL_BIN="$HOME/.local/bin"
  mkdir -p "$LOCAL_BIN"
  cat > "$LOCAL_BIN/deskmate-codex" <<EOF
#!/usr/bin/env bash
exec "$PYTHON_BIN" "$RUNTIME_DIR/desktop/avatar_desktop.py" "\$@"
EOF
  chmod +x "$LOCAL_BIN/deskmate-codex"

  if [[ "$(uname -s)" == "Linux" ]]; then
    APP_DIR="$HOME/.local/share/applications"
    mkdir -p "$APP_DIR"
    cat > "$APP_DIR/deskmate-codex.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=DeskMate · 桌伴 (Codex)
Comment=Floating AI Agent Desktop Companion for ChatGPT Desktop / Codex & Pet Snake Game
Exec="$PYTHON_BIN" "$RUNTIME_DIR/desktop/avatar_desktop.py"
Icon=$RUNTIME_DIR/assets/logo.png
Terminal=false
Categories=Utility;Development;
StartupWMClass=DeskMate
EOF

    AUTOSTART_DIR="$HOME/.config/autostart"
    mkdir -p "$AUTOSTART_DIR"
    cat > "$AUTOSTART_DIR/deskmate-codex-watcher.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=DeskMate Codex Host Auto-Wake Watcher
Comment=Automatically wakes DeskMate companion when ChatGPT Desktop / Codex launches
Exec="$PYTHON_BIN" -B "$RUNTIME_DIR/bin/host_watcher.py"
Terminal=false
Hidden=false
NoDisplay=true
X-GNOME-Autostart-enabled=true
EOF
  fi
fi

rm -f "$DESKMATE_HOME/stopped_codex.json"
cleanup_lock

echo "[DeskMate-Codex] Zero-config initialization complete!"
echo "  - Python:          $PYTHON_BIN"
echo "  - Codex Home:      $CODEX_HOME_RESOLVED"
[[ -n "$APP_EXE_RESOLVED" ]]   && echo "  - ChatGPT App:     $APP_EXE_RESOLVED"
[[ -n "$CODEX_BIN_RESOLVED" ]] && echo "  - Bundled Engine:  $CODEX_BIN_RESOLVED"
if [[ "$PLUGIN_INSTALLED" == "1" ]]; then
  echo "  - Official Plugin: Enabled ($PLUGIN_ID_RESOLVED)"
else
  echo "  - Official Plugin: Fallback standalone MCP mode"
fi
if [[ "$NO_HOOKS" -eq 1 ]]; then
  echo "  - Lifecycle Hooks: Disabled (--no-hooks)"
else
  echo "  - Lifecycle Hooks: Enabled ([features].hooks = true + $CODEX_HOME_RESOLVED/hooks.json)"
fi
if [[ "$DESKMATE_HOME" == "$HOME/.deskmate" && "${DESKMATE_NO_AUTOSTART:-0}" != "1" ]]; then
  echo "  - CLI Launcher:    $HOME/.local/bin/deskmate-codex"
  [[ "$(uname -s)" == "Linux" ]] && echo "  - Auto-Wake Watch: Enabled (~/.config/autostart/deskmate-codex-watcher.desktop)"
fi
echo "[DeskMate-Codex] All configs initialized (no manual editing needed). Restart ChatGPT Desktop / Codex to activate!"

if [[ "$(uname -s)" == "Linux" ]]; then
  if "$PYTHON_BIN" -c "import webview" >/dev/null 2>&1; then
    echo "[DeskMate-Codex] Desktop GUI engine: Native pywebview detected (frameless always-on-top)."
  elif command -v google-chrome >/dev/null 2>&1 || command -v chromium >/dev/null 2>&1 || command -v chromium-browser >/dev/null 2>&1 || command -v microsoft-edge >/dev/null 2>&1 || command -v brave-browser >/dev/null 2>&1; then
    echo "[DeskMate-Codex] Desktop GUI engine: Chromium --app floating window mode (zero extra Python deps!)."
  else
    echo "[DeskMate-Codex] Tip: Install chromium/chrome or 'pip install pywebview' for native floating window; browser fallback at http://127.0.0.1:17891/widget."
  fi
fi

if [[ "$NO_LAUNCH" -eq 0 ]]; then
  nohup "$PYTHON_BIN" -B "$RUNTIME_DIR/bin/host_watcher.py" </dev/null >/dev/null 2>&1 &
  if [[ -n "${DISPLAY:-}" || -n "${WAYLAND_DISPLAY:-}" || "$(uname -s)" == "Darwin" ]]; then
    echo "[DeskMate-Codex] Launching DeskMate onboarding wizard..."
    nohup "$PYTHON_BIN" "$RUNTIME_DIR/desktop/avatar_desktop.py" --onboarding </dev/null >/dev/null 2>&1 &
  else
    echo "[DeskMate-Codex] Headless shell detected (no DISPLAY/WAYLAND_DISPLAY); start later via 'deskmate-codex' or open http://127.0.0.1:17891/widget."
  fi
fi

if [[ "$VERIFY" -eq 1 ]]; then
  echo ""
  echo "[DeskMate-Codex] Running self-verification (doctor.py)..."
  "$PYTHON_BIN" -B "$CORE_DIR/bin/doctor.py"
fi

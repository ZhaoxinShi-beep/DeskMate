#!/usr/bin/env bash
set -euo pipefail

NO_LAUNCH=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --no-launch) NO_LAUNCH=1; shift ;;
    -h|--help)
      echo "Usage: ./adapters/antigravity/install.sh [--no-launch]"
      exit 0
      ;;
    *)
      echo "[DeskMate] Unknown option: $1" >&2
      exit 1
      ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
CORE_DIR="$REPO_ROOT/core"
DESKMATE_HOME="${DESKMATE_HOME:-$HOME/.deskmate}"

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
  echo "[DeskMate] Error: Python 3.8+ is required. Please install python3 first." >&2
  exit 1
fi

# Auto-discover Antigravity config/plugin dir & arbitrary desktop install paths!
DISCOVER_JSON="$("$PYTHON_BIN" -B "$CORE_DIR/bin/discover_hosts.py" --init --platform antigravity)"
TARGET_DIR="$("$PYTHON_BIN" -c "import json,sys; d=json.loads(sys.argv[1]); print((d.get('antigravity') or {}).get('pluginDir') or '')" "$DISCOVER_JSON")"
APP_EXE="$("$PYTHON_BIN" -c "import json,sys; d=json.loads(sys.argv[1]); print((d.get('antigravity') or {}).get('appExe') or '')" "$DISCOVER_JSON")"
AGENTAPI_BIN="$("$PYTHON_BIN" -c "import json,sys; d=json.loads(sys.argv[1]); print((d.get('antigravity') or {}).get('agentapiBinary') or '')" "$DISCOVER_JSON")"
[[ -z "$TARGET_DIR" ]] && TARGET_DIR="$HOME/.gemini/config/plugins/deskmate"

echo "[DeskMate] Installing Antigravity plugin to $TARGET_DIR ..."
echo "  - Python:          $PYTHON_BIN"
[[ -n "$APP_EXE" ]]      && echo "  - Antigravity App: $APP_EXE"
[[ -n "$AGENTAPI_BIN" ]] && echo "  - AgentAPI CLI:    $AGENTAPI_BIN"

mkdir -p "$TARGET_DIR" "$DESKMATE_HOME"
INSTALL_LOCK="$DESKMATE_HOME/.installing"
cleanup_lock() {
  rm -f "$INSTALL_LOCK" 2>/dev/null || true
}
trap cleanup_lock EXIT
printf 'pid=%s\n' "$$" > "$INSTALL_LOCK"

# Stop running desktop/hub/watcher/sidecar instances cleanly before updating files
# When a separate ~/.deskmate/runtime installation coexists, strictly scope stops to $TARGET_DIR!
HAS_STANDALONE_RUNTIME=0
[[ -f "$DESKMATE_HOME/runtime/server/mcp_server.py" ]] && HAS_STANDALONE_RUNTIME=1
if [[ "$DESKMATE_HOME" == "$HOME/.deskmate" && "$HAS_STANDALONE_RUNTIME" -eq 0 ]]; then
  pkill -f "host_watcher.py" 2>/dev/null || true
  pkill -f "sidecar_bridge.py" 2>/dev/null || true
  pkill -f "avatar_desktop.py" 2>/dev/null || true
  pkill -f "avatar_server.py" 2>/dev/null || true
else
  pkill -f "$TARGET_DIR/bin/host_watcher.py" 2>/dev/null || true
  pkill -f "$TARGET_DIR/sidecars/bridge/sidecar_bridge.py" 2>/dev/null || true
  pkill -f "$TARGET_DIR/desktop/avatar_desktop.py" 2>/dev/null || true
  pkill -f "$TARGET_DIR/server/avatar_server.py" 2>/dev/null || true
fi
sleep 0.25

rm -rf "$TARGET_DIR/web/pets" "$TARGET_DIR/web/js/petting-scene.js"

# 2. Copy shared DeskMate core runtime (exclude Windows .exe)
for sub in bin server desktop web assets; do
  if [[ -d "$CORE_DIR/$sub" ]]; then
    mkdir -p "$TARGET_DIR/$sub"
    cp -Rf "$CORE_DIR/$sub/." "$TARGET_DIR/$sub/"
  fi
done
rm -f "$TARGET_DIR/bin/DeskMate.exe" "$TARGET_DIR/bin/generate_cartoon.py"

# 3. Copy Antigravity adapter manifests, hooks, MCP config, rules, skills & sidecars
for item in plugin.json hooks.json mcp_config.json rules skills sidecars; do
  if [[ -e "$SCRIPT_DIR/$item" ]]; then
    cp -Rf "$SCRIPT_DIR/$item" "$TARGET_DIR/"
  fi
done

# 4. Purge any __pycache__ / *.pyc / *.log artifacts
find "$TARGET_DIR" -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
find "$TARGET_DIR" -type f \( -name "*.pyc" -o -name "*.pyo" -o -name "*.log" -o -name "*.tmp" \) -delete 2>/dev/null || true

chmod +x "$TARGET_DIR/bin/report_state.py" \
         "$TARGET_DIR/bin/discover_hosts.py" \
         "$TARGET_DIR/bin/host_watcher.py" \
         "$TARGET_DIR/bin/doctor.py" \
         "$TARGET_DIR/server/mcp_server.py" \
         "$TARGET_DIR/server/avatar_server.py" \
         "$TARGET_DIR/desktop/avatar_desktop.py" \
         "$TARGET_DIR/sidecars/bridge/sidecar_bridge.py" 2>/dev/null || true

# 5. Patch installed mcp_config.json, hooks.json & sidecar.json to use resolved python3 binary
#    AND persist live LS bridge credentials + hot-refresh running Antigravity MCP server
"$PYTHON_BIN" - "$TARGET_DIR" "$DESKMATE_HOME" "$PYTHON_BIN" <<'PYEOF'
import json
import os
import time
import sys
from pathlib import Path

target = Path(sys.argv[1])
db_home = Path(sys.argv[2])
py_bin = sys.argv[3]

def atomic_write(p: Path, text: str):
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f".{p.name}.{os.getpid()}.tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, p)
    finally:
        if tmp.exists():
            tmp.unlink(missing_ok=True)

mcp_path = target / "mcp_config.json"
if mcp_path.is_file():
    cfg = json.loads(mcp_path.read_text(encoding="utf-8-sig"))
    srv = (cfg.get("mcpServers") or {}).get("deskmate")
    if isinstance(srv, dict):
        srv["command"] = py_bin
        atomic_write(mcp_path, json.dumps(cfg, ensure_ascii=False, indent=2) + "\n")

hooks_path = target / "hooks.json"
if hooks_path.is_file():
    hcfg = json.loads(hooks_path.read_text(encoding="utf-8-sig"))
    def patch_node(obj):
        if isinstance(obj, list):
            for x in obj:
                patch_node(x)
        elif isinstance(obj, dict):
            cmd = obj.get("command")
            if isinstance(cmd, str) and "report_state.py" in cmd:
                if cmd.startswith("python "):
                    obj["command"] = f'"{py_bin}" ' + cmd[len("python "):]
                elif cmd.startswith("python3 "):
                    obj["command"] = f'"{py_bin}" ' + cmd[len("python3 "):]
            for v in obj.values():
                patch_node(v)
    patch_node(hcfg)
    atomic_write(hooks_path, json.dumps(hcfg, ensure_ascii=False, indent=2) + "\n")

sidecar_path = target / "sidecars" / "bridge" / "sidecar.json"
if sidecar_path.is_file():
    scfg = json.loads(sidecar_path.read_text(encoding="utf-8-sig"))
    scfg["command"] = py_bin
    atomic_write(sidecar_path, json.dumps(scfg, ensure_ascii=False, indent=2) + "\n")

ls_addr = os.environ.get("ANTIGRAVITY_LS_ADDRESS", "").strip()
ls_csrf = os.environ.get("ANTIGRAVITY_CSRF_TOKEN", "").strip()
if ls_addr and ls_csrf:
    atomic_write(
        db_home / "bridge.json",
        json.dumps({
            "address": ls_addr,
            "csrf": ls_csrf,
            "projectId": os.environ.get("ANTIGRAVITY_PROJECT_ID", ""),
        }, ensure_ascii=False, indent=2) + "\n",
    )
    atomic_write(
        db_home / "session_boot.json",
        json.dumps({"lsAddress": ls_addr, "startedAt": int(time.time())}, ensure_ascii=False, indent=2) + "\n",
    )
    try:
        import urllib.request
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        req = urllib.request.Request(
            f"http://{ls_addr}/exa.language_server_pb.LanguageServerService/RefreshMcpServers",
            data=json.dumps({"serverName": "deskmate_deskmate"}).encode("utf-8"),
            headers={"Content-Type": "application/json", "x-codeium-csrf-token": ls_csrf},
            method="POST",
        )
        with opener.open(req, timeout=3.0) as resp:
            resp.read()
    except Exception:
        pass
PYEOF

# 6. Create convenient ~/.local/bin/deskmate CLI command & Linux .desktop shortcut (only for default DESKMATE_HOME)
if [[ "$DESKMATE_HOME" == "$HOME/.deskmate" && "${DESKMATE_NO_AUTOSTART:-0}" != "1" ]]; then
  LOCAL_BIN="$HOME/.local/bin"
  mkdir -p "$LOCAL_BIN"
  cat > "$LOCAL_BIN/deskmate" <<EOF
#!/usr/bin/env bash
exec "$PYTHON_BIN" "$TARGET_DIR/desktop/avatar_desktop.py" "\$@"
EOF
  chmod +x "$LOCAL_BIN/deskmate"

  if [[ "$(uname -s)" == "Linux" ]]; then
    APP_DIR="$HOME/.local/share/applications"
    mkdir -p "$APP_DIR"
    cat > "$APP_DIR/deskmate.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=DeskMate · 桌伴
Comment=Floating AI Agent Desktop Companion & Original Pet Snake Game
Exec="$PYTHON_BIN" "$TARGET_DIR/desktop/avatar_desktop.py"
Icon=$TARGET_DIR/assets/logo.png
Terminal=false
Categories=Utility;Development;
StartupWMClass=DeskMate
EOF

    AUTOSTART_DIR="$HOME/.config/autostart"
    mkdir -p "$AUTOSTART_DIR"
    cat > "$AUTOSTART_DIR/deskmate-watcher.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=DeskMate Host Lifecycle Watcher
Comment=Auto-launches DeskMate with Antigravity and exits cleanly when Antigravity closes
Exec="$PYTHON_BIN" -B "$TARGET_DIR/bin/host_watcher.py"
Terminal=false
Hidden=false
NoDisplay=true
X-GNOME-Autostart-enabled=true
EOF
  fi
fi

rm -f "$DESKMATE_HOME/stopped.json"
cleanup_lock

echo "[DeskMate] Antigravity plugin installed & initialized cleanly (no manual config editing needed)!"
echo "  - NEXT STEP (REQUIRED): Open Antigravity Customizations (customization://deskmate) and ENABLE 'DeskMate' to activate MCP tools & hooks!"

if [[ "$(uname -s)" == "Linux" ]]; then
  if "$PYTHON_BIN" -c "import webview" >/dev/null 2>&1; then
    echo "[DeskMate] Desktop GUI engine: Native pywebview detected (frameless always-on-top)."
  elif command -v google-chrome >/dev/null 2>&1 || command -v chromium >/dev/null 2>&1 || command -v chromium-browser >/dev/null 2>&1 || command -v microsoft-edge >/dev/null 2>&1 || command -v brave-browser >/dev/null 2>&1; then
    echo "[DeskMate] Desktop GUI engine: Chromium --app floating window mode (zero extra Python deps!)."
  else
    echo "[DeskMate] Tip: Install chromium/chrome or 'pip install pywebview' for native floating window; browser fallback at http://127.0.0.1:17890/widget."
  fi
fi

if [[ "$NO_LAUNCH" -eq 0 ]]; then
  nohup "$PYTHON_BIN" -B "$TARGET_DIR/bin/host_watcher.py" </dev/null >/dev/null 2>&1 &
  if [[ -n "${DISPLAY:-}" || -n "${WAYLAND_DISPLAY:-}" || "$(uname -s)" == "Darwin" ]]; then
    echo "[DeskMate] Launching DeskMate onboarding wizard..."
    nohup "$PYTHON_BIN" "$TARGET_DIR/desktop/avatar_desktop.py" --onboarding </dev/null >/dev/null 2>&1 &
  else
    echo "[DeskMate] Headless shell detected (no DISPLAY/WAYLAND_DISPLAY); start later via 'deskmate' or open http://127.0.0.1:17890/widget."
  fi
fi

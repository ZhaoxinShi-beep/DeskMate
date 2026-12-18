#!/usr/bin/env bash
set -euo pipefail

PLATFORM="antigravity"
NO_LAUNCH=0
VERIFY=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --platform|-p)
      if [[ $# -lt 2 || -z "${2:-}" ]]; then
        echo "[DeskMate] Error: --platform requires a value (auto|antigravity)." >&2
        exit 1
      fi
      PLATFORM="$2"
      shift 2
      ;;
    --no-launch)
      NO_LAUNCH=1
      shift
      ;;
    --verify)
      VERIFY=1
      shift
      ;;
    -h|--help)
      cat <<'EOF'
DeskMate (桌伴) v3.4 Antigravity Installer (Linux / macOS)

Usage:
  bash ./install.sh [--platform auto|antigravity] [--no-launch] [--verify]

Options:
  --platform, -p   Target platform (default: antigravity)
  --no-launch      Install & configure only; do not launch DeskMate onboarding window
  --verify         Run doctor.py self-verification (config integrity + live MCP stdio handshake) after install
EOF
      exit 0
      ;;
    *)
      echo "[DeskMate] Unknown option: $1" >&2
      exit 1
      ;;
  esac
done

case "$PLATFORM" in
  auto|antigravity) ;;
  *)
    echo "[DeskMate] Invalid platform '$PLATFORM'. This repository is the Antigravity edition (use auto or antigravity)." >&2
    exit 1
    ;;
esac

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DESKMATE_HOME="${DESKMATE_HOME:-$HOME/.deskmate}"
DOCTOR_PY="$ROOT_DIR/core/bin/doctor.py"

# Resolve real Python 3.8+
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

echo "============================================================"
echo "  DeskMate (桌伴) v3.4 Antigravity Installer (Linux/macOS)"
echo "============================================================"

SCRIPT="$ROOT_DIR/adapters/antigravity/install.sh"
if [[ ! -f "$SCRIPT" ]]; then
  echo "[DeskMate] Error: Antigravity installer not found: $SCRIPT" >&2
  exit 1
fi
bash "$SCRIPT" --no-launch

if [[ "$NO_LAUNCH" -eq 0 ]]; then
  AGY_DIR="$("$PYTHON_BIN" -c 'import json,sys; from pathlib import Path; p=Path(sys.argv[1]); d=json.loads(p.read_text(encoding="utf-8-sig")) if p.is_file() else {}; print((d.get("antigravity") or {}).get("pluginDir") or "")' "$DESKMATE_HOME/paths.json" 2>/dev/null || true)"
  LAUNCH_ROOT="${AGY_DIR:-$HOME/.gemini/config/plugins/deskmate}"

  if [[ -f "$LAUNCH_ROOT/bin/host_watcher.py" ]]; then
    nohup "$PYTHON_BIN" -B "$LAUNCH_ROOT/bin/host_watcher.py" </dev/null >/dev/null 2>&1 &
  fi
  if [[ -f "$LAUNCH_ROOT/desktop/avatar_desktop.py" ]]; then
    if [[ -n "${DISPLAY:-}" || -n "${WAYLAND_DISPLAY:-}" || "$(uname -s)" == "Darwin" ]]; then
      echo "[DeskMate] Launching DeskMate onboarding wizard..."
      nohup "$PYTHON_BIN" "$LAUNCH_ROOT/desktop/avatar_desktop.py" --onboarding </dev/null >/dev/null 2>&1 &
    else
      echo "[DeskMate] Headless shell detected (no DISPLAY/WAYLAND_DISPLAY); start later via 'deskmate' or open http://127.0.0.1:17890/widget."
    fi
  fi
fi

if [[ "$VERIFY" -eq 1 ]]; then
  echo ""
  echo "[DeskMate] Running self-verification (doctor.py)..."
  "$PYTHON_BIN" -B "$DOCTOR_PY" --platform antigravity
fi

echo ""
echo "[DeskMate] Antigravity plugin installed — ready to use!"

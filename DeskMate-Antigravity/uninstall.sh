#!/usr/bin/env bash
set -euo pipefail

PLATFORM="antigravity"
PURGE_CONFIG=0

while [[ $# -gt 0 ]]; do
  case "$1" in
    --platform|-p)
      if [[ $# -lt 2 || -z "${2:-}" ]]; then
        echo "[DeskMate] Error: --platform requires a value (antigravity|all)." >&2
        exit 1
      fi
      PLATFORM="$2"
      shift 2
      ;;
    --purge-config)
      PURGE_CONFIG=1
      shift
      ;;
    -h|--help)
      echo "Usage: ./uninstall.sh [--platform antigravity|all] [--purge-config]"
      exit 0
      ;;
    *)
      echo "[DeskMate] Unknown option: $1" >&2
      exit 1
      ;;
  esac
done

case "$PLATFORM" in
  all|antigravity) ;;
  *)
    echo "[DeskMate] Invalid platform '$PLATFORM'. This repository is the Antigravity edition." >&2
    exit 1
    ;;
esac

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "=============================================================="
echo "  DeskMate (桌伴) v3.4 Antigravity Uninstaller (Linux/macOS)"
echo "=============================================================="

SCRIPT="$ROOT_DIR/adapters/antigravity/uninstall.sh"
if [[ ! -f "$SCRIPT" ]]; then
  echo "[DeskMate] Error: Antigravity uninstaller not found: $SCRIPT" >&2
  exit 1
fi
if [[ "$PURGE_CONFIG" -eq 1 ]]; then
  bash "$SCRIPT" --purge-config
else
  bash "$SCRIPT"
fi

echo ""
echo "[DeskMate] Uninstall completed cleanly!"

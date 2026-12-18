#!/usr/bin/env python3
"""
DeskMate Standalone Floating Desktop App (Cross-Platform: Windows & Linux/macOS)
Deadlock-free, Zero-FOUC, Single-Instance architecture:
- Windows: Native WebView2 via pywebview + WinForms tray + 32-bit per-pixel alpha Floating Launcher Orb
  (`--start-dock`) + Windows Named Mutex + exclusive HTTP socket.
- Linux / macOS:
  * Single-instance POSIX file lock (`fcntl.flock`) prevents duplicate cold-start races.
  * Tier 1: Native frameless always-on-top floating window via `pywebview` (GTK/WebKit2GTK or Qt)
    with `pywebview-drag-region` smooth dragging & taskbar minimize/restore.
  * Tier 2 (Zero GUI deps fallback): Native-feeling chromeless Chromium/Chrome/Edge/Brave `--app=`
    floating window backed by the live local DeskMate HTTP+SSE Hub.
  * Tier 3 (Headless / server / no Chromium): Local Hub + `xdg-open` browser fallback.
"""

import argparse
import base64
import ctypes
import hashlib
import json
import math
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.request
from urllib.parse import urlparse
import webbrowser
from collections import deque
from http.server import ThreadingHTTPServer
from pathlib import Path

IS_WIN = sys.platform == "win32"
IS_LINUX = sys.platform.startswith("linux")
IS_MAC = sys.platform == "darwin"

if IS_WIN:
    import ctypes.wintypes as wt
else:
    wt = None

# Resolve paths cleanly for both source execution and PyInstaller one-file bundle
if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
    BUNDLE_ROOT = Path(sys._MEIPASS)
    APP_DIR = Path(sys.executable).resolve().parent
else:
    BUNDLE_ROOT = Path(__file__).resolve().parent.parent
    APP_DIR = BUNDLE_ROOT

for extra in (BUNDLE_ROOT, BUNDLE_ROOT / "server"):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))

try:
    import webview
except Exception:
    webview = None

from avatar_server import AvatarStateHub, make_handler

SIZE_PRESETS = [
    ("小", 420, 254),
    ("中", 540, 326),
    ("大", 680, 410),
]

OPACITY_PRESETS = [1.0, 0.82, 0.62]

WM_NCLBUTTONDOWN = 0x00A1
HTCAPTION = 2
SW_HIDE = 0
SW_SHOWNOACTIVATE = 4
SW_SHOW = 5
SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040
HWND_TOPMOST = -1
HWND_NOTOPMOST = -2
GWL_EXSTYLE = -20
WS_EX_LAYERED = 0x00080000
WS_EX_TOOLWINDOW = 0x00000080
ULW_ALPHA = 0x00000002
ERROR_ALREADY_EXISTS = 183
SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79


def _deskmate_home():
    override = (os.environ.get("DESKMATE_HOME") or os.environ.get("AGENT_AVATAR_HOME") or "").strip()
    return Path(override).expanduser() if override else (Path.home() / ".deskmate")


STOPPED_MARKER_PATH = _deskmate_home() / "stopped.json"
BRIDGE_FILE_PATH = _deskmate_home() / "bridge.json"
SESSION_BOOT_PATH = _deskmate_home() / "session_boot.json"
ORB_CACHE_DIR = _deskmate_home() / "orb_cache"


def _atomic_write_text(path, text):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f".{p.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, p)
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except Exception:
            pass


def _atomic_write_bytes(path, raw):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(f".{p.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    try:
        tmp.write_bytes(raw)
        os.replace(tmp, p)
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except Exception:
            pass


class ExclusiveThreadingHTTPServer(ThreadingHTTPServer):
    """Disable SO_REUSEADDR on Windows so two processes can NEVER bind the same localhost port;
    on POSIX/Linux, fcntl.flock guarantees single-instance while SO_REUSEADDR prevents TIME_WAIT stalls."""
    allow_reuse_address = not IS_WIN


class BLENDFUNCTION(ctypes.Structure):
    _fields_ = [
        ("BlendOp", ctypes.c_byte),
        ("BlendFlags", ctypes.c_byte),
        ("SourceConstantAlpha", ctypes.c_byte),
        ("AlphaFormat", ctypes.c_byte),
    ]


_WIN32_USER32 = None
_WIN32_GDI32 = None
_WIN32_KERNEL32 = None


def _get_win32_kernel32():
    global _WIN32_KERNEL32
    if not IS_WIN:
        return None
    if _WIN32_KERNEL32 is not None:
        return _WIN32_KERNEL32
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.LPCWSTR]
    k32.CreateMutexW.restype = wt.HANDLE
    k32.OpenMutexW.argtypes = [wt.DWORD, wt.BOOL, wt.LPCWSTR]
    k32.OpenMutexW.restype = wt.HANDLE
    k32.CloseHandle.argtypes = [wt.HANDLE]
    k32.CloseHandle.restype = wt.BOOL
    _WIN32_KERNEL32 = k32
    return k32


def _setup_win32_gdi_sigs():
    global _WIN32_USER32, _WIN32_GDI32
    if not IS_WIN:
        return None, None
    if _WIN32_USER32 is not None and _WIN32_GDI32 is not None:
        return _WIN32_USER32, _WIN32_GDI32
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
    user32.UpdateLayeredWindow.argtypes = [
        wt.HWND, wt.HDC, ctypes.POINTER(wt.POINT), ctypes.POINTER(wt.SIZE),
        wt.HDC, ctypes.POINTER(wt.POINT), wt.COLORREF, ctypes.POINTER(BLENDFUNCTION), wt.DWORD,
    ]
    user32.UpdateLayeredWindow.restype = wt.BOOL
    user32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
    user32.GetWindowLongW.restype = wt.LONG
    user32.SetWindowLongW.argtypes = [wt.HWND, ctypes.c_int, wt.LONG]
    user32.SetWindowLongW.restype = wt.LONG
    user32.SetWindowPos.argtypes = [
        wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.UINT,
    ]
    user32.SetWindowPos.restype = wt.BOOL
    user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
    user32.ShowWindow.restype = wt.BOOL
    user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
    user32.PostMessageW.restype = wt.BOOL
    user32.SendMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
    user32.SendMessageW.restype = ctypes.c_ssize_t
    user32.ReleaseCapture.argtypes = []
    user32.ReleaseCapture.restype = wt.BOOL
    user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
    user32.GetAsyncKeyState.restype = ctypes.c_short
    user32.GetCursorPos.argtypes = [ctypes.POINTER(wt.POINT)]
    user32.GetCursorPos.restype = wt.BOOL
    user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
    user32.GetWindowRect.restype = wt.BOOL
    user32.SystemParametersInfoW.argtypes = [wt.UINT, wt.UINT, ctypes.c_void_p, wt.UINT]
    user32.SystemParametersInfoW.restype = wt.BOOL
    user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    user32.GetSystemMetrics.restype = ctypes.c_int
    user32.DestroyIcon.argtypes = [wt.HICON]
    user32.DestroyIcon.restype = wt.BOOL
    if hasattr(user32, "GetDpiForWindow"):
        user32.GetDpiForWindow.argtypes = [wt.HWND]
        user32.GetDpiForWindow.restype = wt.UINT
    if hasattr(user32, "GetDpiForSystem"):
        user32.GetDpiForSystem.argtypes = []
        user32.GetDpiForSystem.restype = wt.UINT
    gdi32.CreateCompatibleDC.argtypes = [wt.HDC]
    gdi32.CreateCompatibleDC.restype = wt.HDC
    gdi32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
    gdi32.SelectObject.restype = wt.HGDIOBJ
    gdi32.DeleteObject.argtypes = [wt.HGDIOBJ]
    gdi32.DeleteObject.restype = wt.BOOL
    gdi32.DeleteDC.argtypes = [wt.HDC]
    gdi32.DeleteDC.restype = wt.BOOL
    user32.GetDC.argtypes = [wt.HWND]
    user32.GetDC.restype = wt.HDC
    user32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
    user32.ReleaseDC.restype = ctypes.c_int
    _WIN32_USER32 = user32
    _WIN32_GDI32 = gdi32
    return user32, gdi32


def acquire_single_instance_mutex(port):
    """Acquire a per-port single-instance lock (Windows Named Mutex or POSIX fcntl.flock)."""
    if IS_WIN:
        try:
            kernel32 = _get_win32_kernel32()
            name = f"Local\\DeskMate_SingleInstance_{int(port)}"
            ctypes.set_last_error(0)
            handle = kernel32.CreateMutexW(None, False, name)
            err = ctypes.get_last_error()
            if not handle:
                return None, True
            if err == ERROR_ALREADY_EXISTS:
                kernel32.CloseHandle(handle)
                return None, False
            return handle, True
        except Exception:
            return None, True
    try:
        import fcntl
        lock_dir = _deskmate_home()
        lock_dir.mkdir(parents=True, exist_ok=True)
        lock_path = lock_dir / f"instance_{int(port)}.lock"
        fh = open(lock_path, "a+")
        try:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            fh.seek(0)
            fh.truncate()
            fh.write(str(os.getpid()))
            fh.flush()
            return fh, True
        except BlockingIOError:
            fh.close()
            return None, False
    except Exception:
        return None, True


def _read_current_bridge_csrf(hub_bridge=None):
    if isinstance(hub_bridge, dict) and hub_bridge.get("csrf"):
        return str(hub_bridge["csrf"])
    try:
        if BRIDGE_FILE_PATH.is_file():
            data = json.loads(BRIDGE_FILE_PATH.read_text(encoding="utf-8-sig"))
            if isinstance(data, dict) and data.get("csrf"):
                return str(data["csrf"])
    except Exception:
        pass
    return str(os.environ.get("ANTIGRAVITY_CSRF_TOKEN") or "")


def _read_current_ls_address(hub_bridge=None):
    if isinstance(hub_bridge, dict) and hub_bridge.get("address"):
        return str(hub_bridge["address"]).strip()
    env_addr = str(os.environ.get("ANTIGRAVITY_LS_ADDRESS") or "").strip()
    if env_addr:
        return env_addr
    # Pick whichever of session_boot.json or bridge.json was updated most recently!
    candidates = []
    for fp, key in ((SESSION_BOOT_PATH, "lsAddress"), (BRIDGE_FILE_PATH, "address")):
        try:
            if fp.is_file():
                data = json.loads(fp.read_text(encoding="utf-8-sig"))
                if isinstance(data, dict) and data.get(key):
                    candidates.append((fp.stat().st_mtime, str(data[key]).strip()))
        except Exception:
            pass
    if candidates:
        candidates.sort(key=lambda item: item[0], reverse=True)
        return candidates[0][1]
    return ""


def _load_host_watcher_module():
    try:
        import importlib.util

        candidates = [
            Path(__file__).resolve().parent.parent / "bin" / "host_watcher.py",
        ]
        if getattr(sys, "frozen", False):
            meipass = getattr(sys, "_MEIPASS", None)
            if meipass:
                candidates.append(Path(meipass) / "bin" / "host_watcher.py")
            candidates.append(Path(sys.executable).resolve().parent / "host_watcher.py")
        candidates.append(Path.home() / ".gemini" / "config" / "plugins" / "deskmate" / "bin" / "host_watcher.py")
        script = next((p for p in candidates if p.is_file()), None)
        if script:
            spec = importlib.util.spec_from_file_location("deskmate_host_watcher", str(script))
            if spec and spec.loader:
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                return mod
    except Exception:
        pass
    return None


def write_stopped_sentinel(hub_bridge=None):
    """Mark that the user explicitly terminated DeskMate; only a fresh Antigravity launch clears it."""
    try:
        STOPPED_MARKER_PATH.parent.mkdir(parents=True, exist_ok=True)
        agy_pids = []
        hw = _load_host_watcher_module()
        if hw and hasattr(hw, "list_host_pids"):
            try:
                pids = hw.list_host_pids()
                agy_pids = sorted(int(x) for x in (pids.get("antigravity") or []))
            except Exception:
                pass
        payload = {
            "stoppedByUser": True,
            "stoppedForLsAddress": _read_current_ls_address(hub_bridge=hub_bridge),
            "stoppedForAgyPids": agy_pids,
            "lsCsrf": _read_current_bridge_csrf(hub_bridge=hub_bridge),
            "stoppedAt": time.time(),
        }
        _atomic_write_text(STOPPED_MARKER_PATH, json.dumps(payload, ensure_ascii=False, indent=2))
    except Exception:
        pass


def clear_stopped_sentinel():
    try:
        if STOPPED_MARKER_PATH.is_file():
            STOPPED_MARKER_PATH.unlink()
    except Exception:
        pass


def get_work_area():
    """Return primary monitor work area in pixels (Windows Win32 API or Linux xrandr/fallback)."""
    if IS_WIN and wt is not None:
        try:
            u32, _ = _setup_win32_gdi_sigs()
            rect = wt.RECT()
            if u32 and u32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):
                return rect.left, rect.top, rect.right, rect.bottom
        except Exception:
            return 0, 0, 1920, 1040
    if IS_LINUX:
        try:
            xrandr = shutil.which("xrandr")
            if xrandr and os.environ.get("DISPLAY"):
                out = subprocess.check_output([xrandr, "--current"], timeout=1.2, stderr=subprocess.DEVNULL).decode("utf-8", errors="ignore")
                m = re.search(r"primary\s+(\d+)x(\d+)\+", out) or re.search(r"connected\s+(\d+)x(\d+)\+", out)
                if m:
                    return 0, 0, int(m.group(1)), max(600, int(m.group(2)) - 48)
        except Exception:
            pass
    return 0, 0, 1920, 1040


def _get_virtual_screen_bounds():
    """Return full multi-monitor virtual screen bounds on Windows (falls back to primary work area)."""
    if IS_WIN:
        try:
            u32, _ = _setup_win32_gdi_sigs()
            if u32:
                vx = int(u32.GetSystemMetrics(SM_XVIRTUALSCREEN))
                vy = int(u32.GetSystemMetrics(SM_YVIRTUALSCREEN))
                vw = int(u32.GetSystemMetrics(SM_CXVIRTUALSCREEN))
                vh = int(u32.GetSystemMetrics(SM_CYVIRTUALSCREEN))
                if vw >= 320 and vh >= 240:
                    return vx, vy, vx + vw, vy + vh
        except Exception:
            pass
    return get_work_area()


def get_window_dpi_scale(hwnd=0):
    try:
        user32, _ = _setup_win32_gdi_sigs()
        if user32 is None:
            return 1.0
        if hwnd and hasattr(user32, "GetDpiForWindow"):
            dpi = int(user32.GetDpiForWindow(hwnd))
            if dpi >= 96:
                return max(1.0, min(2.25, dpi / 96.0))
        if hasattr(user32, "GetDpiForSystem"):
            dpi = int(user32.GetDpiForSystem())
            if dpi >= 96:
                return max(1.0, min(2.25, dpi / 96.0))
    except Exception:
        pass
    return 1.0


def resolve_web_dir():
    for candidate in (BUNDLE_ROOT / "web", BUNDLE_ROOT, APP_DIR / "web", APP_DIR):
        if (candidate / "index.html").is_file():
            return candidate.resolve()
    return BUNDLE_ROOT


def resolve_icon_path():
    for candidate in (
        BUNDLE_ROOT / "assets" / "avatar.ico",
        BUNDLE_ROOT / "assets" / "logo.png",
        APP_DIR / "assets" / "avatar.ico",
        APP_DIR / "assets" / "logo.png",
    ):
        if candidate.is_file():
            return candidate
    return None


def resolve_logo_png_path():
    for candidate in (
        BUNDLE_ROOT / "assets" / "lab_leader_orb.png",
        APP_DIR / "assets" / "lab_leader_orb.png",
        BUNDLE_ROOT / "assets" / "logo.png",
        APP_DIR / "assets" / "logo.png",
        BUNDLE_ROOT / "web" / "reference.jpg",
    ):
        if candidate.is_file():
            return candidate
    return None


def notify_existing_instance(host, port, open_onboarding=False, start_dock=False):
    """If an instance is already listening on host:port, wake it (unless --start-dock) and return True."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"http://{host}:{port}/api/health", timeout=1.0) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            if data.get("ok"):
                if not start_dock:
                    try:
                        req = urllib.request.Request(
                            f"http://{host}:{port}/api/window/show",
                            data=b"{}",
                            headers={"Content-Type": "application/json"},
                            method="POST",
                        )
                        with opener.open(req, timeout=0.6) as _:
                            pass
                        if open_onboarding:
                            req2 = urllib.request.Request(
                                f"http://{host}:{port}/api/window/onboarding",
                                data=b"{}",
                                headers={"Content-Type": "application/json"},
                                method="POST",
                            )
                            with opener.open(req2, timeout=0.6) as _:
                                pass
                    except Exception:
                        pass
                return True
    except Exception:
        return False
    return False


# =============================================================================
# Native Per-Pixel Alpha Floating Desktop Launcher Orb (WinForms + UpdateLayeredWindow)
# =============================================================================

class FloatingLauncherOrb:
    """
    Sleek 32-bit per-pixel alpha circular DeskMate launcher button floating on the desktop:
    - Left-click: launches/reveals DeskMate main window and disappears immediately.
    - Left-drag: smoothly repositions anywhere on screen.
    - Right-click: native context menu with "启动 DeskMate", "直接进入萌宠贪吃蛇", and "结束 DeskMate 进程".
    - Status dot automatically mirrors live Antigravity/Agent work state.
    """

    def __init__(self, app):
        self.app = app
        self.form = None
        self.hwnd = None
        self.menu = None
        self.tooltip = None
        self.status_timer = None
        self._user32 = None
        self._gdi32 = None
        self._size = 76
        self._hovered = False
        self._last_state = "idle"
        self._pulse_phase = 0
        self._visible = False
        self._drag_active = False
        self._drag_moved = False
        self._drag_start_x = 0
        self._drag_start_y = 0
        self._drag_orig_x = 0
        self._drag_orig_y = 0
        self._pos_x = None
        self._pos_y = None
        self._logo_path = resolve_logo_png_path()
        self._avatar_sig = None
        self._avatar_mode = "image"
        self._avatar_bmp = None
        self._avatar_label = "DeskMate · 桌伴"
        self._orb_override_png = {}

    def set_override_png(self, key, raw_bytes):
        if not key or not raw_bytes or len(raw_bytes) > 4 * 1024 * 1024:
            return
        # Accept valid PNG, JPEG, or WebP headers only
        if not (
            raw_bytes.startswith(b"\x89PNG\r\n\x1a\n")
            or raw_bytes.startswith(b"\xff\xd8\xff")
            or (raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WEBP")
        ):
            return
        safe_key = re.sub(r"[^a-zA-Z0-9_:-]", "_", str(key))[:64]
        self._orb_override_png[str(key)] = raw_bytes
        try:
            fname = safe_key.replace(":", "_") + ".png"
            _atomic_write_bytes(ORB_CACHE_DIR / fname, raw_bytes)
        except Exception:
            pass
        self._avatar_sig = None
        if self._visible:
            self.app._run_on_ui(self._redraw_on_ui)

    def _read_data_url_bytes(self, val):
        if not isinstance(val, str) or not val.startswith("data:image/"):
            return None
        try:
            if "," not in val:
                return None
            header, b64 = val.split(",", 1)
            if ";base64" not in header.lower():
                return None
            return base64.b64decode(b64)
        except Exception:
            return None

    def _resolve_pack_asset_bytes(self, pid, ref):
        if not ref or not isinstance(ref, str):
            return None, ""
        if ref.startswith("data:image/"):
            raw = self._read_data_url_bytes(ref)
            if raw:
                return raw, hashlib.md5(raw).hexdigest()[:12]
            return None, ""
        pack_dir = Path(getattr(self.app.hub, "_packs_dir", _deskmate_home() / "packs")).resolve()
        p = None
        m = re.match(r"^/api/packs/([^/]+)/assets/(.+)$", ref)
        if m:
            safe_pid = Path(m.group(1)).name
            safe_file = Path(m.group(2)).name
            cand = (pack_dir / safe_pid / safe_file).resolve()
            if pack_dir in cand.parents:
                p = cand
        else:
            cand = Path(ref)
            if cand.is_file():
                p = cand
            else:
                safe_pid = Path(str(pid)).name
                safe_file = Path(ref).name
                cand2 = (pack_dir / safe_pid / safe_file).resolve()
                if pack_dir in cand2.parents:
                    p = cand2
        if p and p.is_file():
            try:
                st = p.stat()
                if st.st_size <= 16 * 1024 * 1024:
                    mt = int(st.st_mtime * 10)
                    return p.read_bytes(), f"{p}:{mt}"
            except Exception:
                pass
        return None, ""

    def _resolve_active_avatar_descriptor(self):
        """Return (sig, mode, raw_bytes, is_upper_body, display_label) for the active character or pet."""
        try:
            cfg = self.app.hub.get_config()
        except Exception:
            cfg = {}
        app_mode = str(cfg.get("appMode") or "work")
        char_id = str(cfg.get("character") or "lab-leader")
        snake_skin = str(cfg.get("snakeSkin") or "cat")
        state = str(self._last_state or "idle")

        # 1. Pet Snake Mode: use cached PNG headshot pushed from WebView2 (or persisted on disk)
        if app_mode == "snake":
            snake_key = f"snake:{snake_skin}"
            raw = self._orb_override_png.get(snake_key)
            if not raw:
                cache_fp = ORB_CACHE_DIR / f"snake_{snake_skin}.png"
                if cache_fp.is_file():
                    try:
                        raw = cache_fp.read_bytes()
                        self._orb_override_png[snake_key] = raw
                    except Exception:
                        raw = None
            if raw:
                h = hashlib.md5(raw).hexdigest()[:12]
                skin_names = {
                    "cat": "奶橘喵喵",
                    "dog": "柴柴汪汪",
                    "rabbit": "垂耳糯米兔",
                    "red_panda": "小熊猫团子",
                    "giant_panda": "滚滚大熊猫",
                }
                return ("snake", snake_skin, h), "image", raw, False, f"萌宠贪吃蛇 · {skin_names.get(snake_skin, snake_skin)}"

        # 2. Work Mode -> Built-in Retro Pixel Bot
        if char_id == "pixel-bot":
            expr_bucket = state if state in ("error", "waiting", "success", "sleeping", "thinking", "coding") else "normal"
            return ("pixel-bot", expr_bucket), "pixel-bot", None, False, "复古像素机"

        # 3. Work Mode -> Custom Character Pack (pack:<id>)
        if char_id.startswith("pack:"):
            pid = char_id[5:]
            pk = None
            try:
                packs = getattr(self.app.hub, "packs", None) or {}
                pk = packs.get(pid)
                if pk is None:
                    self.app.hub.list_packs(rescan=True)
                    pk = (getattr(self.app.hub, "packs", None) or {}).get(pid)
            except Exception:
                pk = None
            if isinstance(pk, dict) and isinstance(pk.get("avatar"), dict):
                av = pk["avatar"]
                label = str(pk.get("name") or pid)
                exprs = av.get("expressions") if isinstance(av.get("expressions"), dict) else {}
                poses = av.get("poses") if isinstance(av.get("poses"), dict) else {}
                img_ref = None
                if av.get("rigMode") == "pose_sheet" and poses:
                    order = (["happy", "idle", "working"] if state == "success"
                             else ["error", "idle", "working"] if state == "error"
                             else ["idle", "working", "happy"])
                    for k in order:
                        if poses.get(k):
                            img_ref = poses[k]
                            break
                    if not img_ref:
                        img_ref = next((v for v in poses.values() if v), None)
                if not img_ref and exprs:
                    if state == "success" and exprs.get("happy"):
                        img_ref = exprs["happy"]
                    elif state == "error" and exprs.get("error"):
                        img_ref = exprs["error"]
                    elif exprs.get(state):
                        img_ref = exprs[state]
                    else:
                        img_ref = exprs.get("default") or next((v for v in exprs.values() if v), None)
                if img_ref:
                    raw, tag = self._resolve_pack_asset_bytes(pid, img_ref)
                    if raw:
                        is_upper = (
                            str(av.get("bodyMode") or "") == "upper_body"
                            or str(av.get("rigMode") or "") in ("unified_chibi", "layered_2dof", "pose_sheet")
                        )
                        return ("pack", pid, tag, is_upper), "image", raw, is_upper, label

        # 4. Work Mode -> Direct Custom Uploaded Avatar (character == "custom")
        if char_id == "custom" and cfg.get("customAvatar"):
            cval = str(cfg.get("customAvatar"))
            raw = self._read_data_url_bytes(cval)
            tag = ""
            if raw:
                tag = hashlib.md5(raw).hexdigest()[:12]
            else:
                cp = Path(cval)
                if cp.is_file():
                    try:
                        raw = cp.read_bytes()
                        tag = f"{cp}:{int(cp.stat().st_mtime * 10)}"
                    except Exception:
                        raw = None
            if raw:
                return ("custom", tag), "image", raw, False, "自定义形象"

        # 5. Default -> Built-in Lab Leader portrait (assets/lab_leader_orb.png)
        if self._logo_path and self._logo_path.is_file():
            try:
                raw = self._logo_path.read_bytes()
                return ("lab-leader", str(self._logo_path)), "image", raw, False, "实验室老大"
            except Exception:
                pass
        return ("fallback",), "image", None, False, "DeskMate · 桌伴"

    def _build_headshot_bitmap_on_ui(self, Drawing, Drawing2D, raw_bytes, is_upper_body=False):
        """Decode image bytes in memory, smart-crop upper headshot for full/upper-body packs, and key outer white bg."""
        import System
        import System.IO as SysIO
        import System.Runtime.InteropServices as Interop

        ms = SysIO.MemoryStream(bytes(raw_bytes))
        src = None
        pargb_src = None
        out_bmp = None
        try:
            src = Drawing.Bitmap(ms)
            sw = int(src.Width)
            sh = int(src.Height)
            if sw < 2 or sh < 2:
                return None

            # Normalize to 32bppArgb so LockBits gives predictable BGRA byte layout
            pargb_src = Drawing.Bitmap(sw, sh, Drawing.Imaging.PixelFormat.Format32bppArgb)
            gs = Drawing.Graphics.FromImage(pargb_src)
            try:
                gs.DrawImage(src, 0, 0, sw, sh)
            finally:
                gs.Dispose()

            rect_all = Drawing.Rectangle(0, 0, sw, sh)
            bd = pargb_src.LockBits(rect_all, Drawing.Imaging.ImageLockMode.ReadOnly, Drawing.Imaging.PixelFormat.Format32bppArgb)
            try:
                stride = abs(int(bd.Stride))
                nbytes = stride * sh
                buf = System.Array.CreateInstance(System.Byte, nbytes)
                Interop.Marshal.Copy(bd.Scan0, buf, 0, nbytes)
                raw_bgra = bytes(buf)
            finally:
                pargb_src.UnlockBits(bd)

            def px_at(x, y):
                idx = y * stride + x * 4
                return raw_bgra[idx + 2], raw_bgra[idx + 1], raw_bgra[idx], raw_bgra[idx + 3]

            # Detect pure-white opaque corners (auto-cutout friendly packs)
            corners = [px_at(0, 0), px_at(sw - 1, 0), px_at(0, sh - 1), px_at(sw - 1, sh - 1)]
            is_white_bg = all(a > 200 and r >= 238 and g >= 238 and b >= 238 for (r, g, b, a) in corners)

            # Fast strided foreground bounding box scan
            step = max(2, min(sw, sh) // 96)
            min_x, min_y, max_x, max_y = sw, sh, -1, -1
            for y in range(0, sh, step):
                row_off = y * stride
                for x in range(0, sw, step):
                    i = row_off + x * 4
                    a = raw_bgra[i + 3]
                    if a <= 24:
                        continue
                    if is_white_bg and raw_bgra[i + 2] >= 238 and raw_bgra[i + 1] >= 238 and raw_bgra[i] >= 238:
                        continue
                    if x < min_x:
                        min_x = x
                    if x > max_x:
                        max_x = x
                    if y < min_y:
                        min_y = y
                    if y > max_y:
                        max_y = y

            if max_x <= min_x or max_y <= min_y:
                min_x, min_y, max_x, max_y = 0, 0, sw - 1, sh - 1

            cw = max_x - min_x + 1
            ch = max_y - min_y + 1

            if is_upper_body or (ch > cw * 1.12):
                # Focus square crop tightly onto the character's cute HEAD (upper ~58% of visible body)
                head_y_lim = min(sh - 1, int(min_y + ch * 0.56))
                hx0, hx1 = sw, -1
                for y in range(min_y, head_y_lim + 1, step):
                    row_off = y * stride
                    for x in range(min_x, max_x + 1, step):
                        i = row_off + x * 4
                        a = raw_bgra[i + 3]
                        if a <= 24:
                            continue
                        if is_white_bg and raw_bgra[i + 2] >= 238 and raw_bgra[i + 1] >= 238 and raw_bgra[i] >= 238:
                            continue
                        if x < hx0:
                            hx0 = x
                        if x > hx1:
                            hx1 = x
                if hx1 <= hx0:
                    hx0, hx1 = min_x, max_x
                head_cx = (hx0 + hx1) * 0.5
                head_w = max(16.0, float(hx1 - hx0))
                head_h = ch * 0.58
                side = min(float(min(sw, sh)), max(head_h * 1.06, head_w * 1.12))
                crop_x = max(0.0, min(float(sw) - side, head_cx - side * 0.5))
                crop_y = max(0.0, min(float(sh) - side, float(min_y) - side * 0.05))
            else:
                # Tight square crop for head-only or pet portrait images
                side = min(float(min(sw, sh)), max(float(cw), float(ch)) * 1.06)
                cx_m = (min_x + max_x) * 0.5
                cy_m = (min_y + max_y) * 0.5
                crop_x = max(0.0, min(float(sw) - side, cx_m - side * 0.5))
                crop_y = max(0.0, min(float(sh) - side, cy_m - side * 0.5))

            out_sz = 128
            out_bmp = Drawing.Bitmap(out_sz, out_sz, Drawing.Imaging.PixelFormat.Format32bppArgb)
            go = Drawing.Graphics.FromImage(out_bmp)
            try:
                go.SmoothingMode = Drawing2D.SmoothingMode.HighQuality
                go.InterpolationMode = Drawing2D.InterpolationMode.HighQualityBicubic
                go.PixelOffsetMode = Drawing2D.PixelOffsetMode.HighQuality
                go.Clear(Drawing.Color.FromArgb(0, 0, 0, 0))
                go.DrawImage(
                    pargb_src,
                    Drawing.RectangleF(0.0, 0.0, float(out_sz), float(out_sz)),
                    Drawing.RectangleF(float(crop_x), float(crop_y), float(side), float(side)),
                    Drawing.GraphicsUnit.Pixel,
                )
            finally:
                go.Dispose()

            # If source used pure solid white background, flood-fill outer white border on the 128x128 thumbnail
            # so the character head blends cleanly into the orb's warm frosted cream gradient!
            if is_white_bg:
                r_out = Drawing.Rectangle(0, 0, out_sz, out_sz)
                obd = out_bmp.LockBits(r_out, Drawing.Imaging.ImageLockMode.ReadWrite, Drawing.Imaging.PixelFormat.Format32bppArgb)
                try:
                    ostride = abs(int(obd.Stride))
                    obuf = System.Array.CreateInstance(System.Byte, ostride * out_sz)
                    Interop.Marshal.Copy(obd.Scan0, obuf, 0, ostride * out_sz)
                    arr = bytearray(obuf)
                    visited = bytearray(out_sz * out_sz)
                    q = deque()

                    def try_seed(px, py):
                        pos = py * out_sz + px
                        if visited[pos]:
                            return
                        idx = py * ostride + px * 4
                        if arr[idx + 3] > 20 and arr[idx + 2] >= 235 and arr[idx + 1] >= 235 and arr[idx] >= 235:
                            visited[pos] = 1
                            q.append((px, py))

                    for x in range(out_sz):
                        try_seed(x, 0)
                        try_seed(x, out_sz - 1)
                    for y in range(out_sz):
                        try_seed(0, y)
                        try_seed(out_sz - 1, y)

                    while q:
                        px, py = q.popleft()
                        idx = py * ostride + px * 4
                        arr[idx + 3] = 0
                        for nx, ny in ((px - 1, py), (px + 1, py), (px, py - 1), (px, py + 1)):
                            if 0 <= nx < out_sz and 0 <= ny < out_sz:
                                pos = ny * out_sz + nx
                                if not visited[pos]:
                                    nidx = ny * ostride + nx * 4
                                    if arr[nidx + 3] > 20 and arr[nidx + 2] >= 232 and arr[nidx + 1] >= 232 and arr[nidx] >= 232:
                                        visited[pos] = 1
                                        q.append((nx, ny))

                    new_arr = System.Array[System.Byte](bytes(arr))
                    Interop.Marshal.Copy(new_arr, 0, obd.Scan0, ostride * out_sz)
                finally:
                    out_bmp.UnlockBits(obd)

            return out_bmp
        except Exception:
            try:
                if out_bmp is not None:
                    out_bmp.Dispose()
            except Exception:
                pass
            return None
        finally:
            for obj in (pargb_src, src, ms):
                try:
                    if obj is not None:
                        obj.Dispose()
                except Exception:
                    pass

    def _ensure_avatar_cache_on_ui(self, Drawing, Drawing2D):
        sig, mode, raw_bytes, is_upper, label = self._resolve_active_avatar_descriptor()
        if sig == self._avatar_sig:
            return False
        self._avatar_sig = sig
        self._avatar_mode = mode
        self._avatar_label = label
        if self._avatar_bmp is not None:
            try:
                self._avatar_bmp.Dispose()
            except Exception:
                pass
            self._avatar_bmp = None
        if mode == "image" and raw_bytes:
            self._avatar_bmp = self._build_headshot_bitmap_on_ui(Drawing, Drawing2D, raw_bytes, is_upper_body=is_upper)
        try:
            if self.tooltip is not None and self.form is not None and not self.form.IsDisposed:
                self.tooltip.SetToolTip(self.form, f"DeskMate · {label}（点击展开 · 可拖动 · 右键菜单）")
        except Exception:
            pass
        return True

    def _draw_pixel_bot_head_on_ui(self, g, Drawing, Drawing2D, in_pad, in_d):
        """Draw crisp native GDI+ Retro Pixel Bot CRT head inside the orb clip matching scene.js."""
        cx = in_pad + in_d * 0.5
        cy = in_pad + in_d * 0.56
        u = in_d / 64.0
        st = self._last_state

        def add_round_rect(path, x, y, w, h, r):
            d = min(r * 2.0, w, h)
            path.AddArc(x, y, d, d, 180.0, 90.0)
            path.AddArc(x + w - d, y, d, d, 270.0, 90.0)
            path.AddArc(x + w - d, y + h - d, d, d, 0.0, 90.0)
            path.AddArc(x, y + h - d, d, d, 90.0, 90.0)
            path.CloseFigure()

        ink = Drawing.Color.FromArgb(255, 30, 41, 59)
        pen_ink = Drawing.Pen(ink, max(1.2, 2.0 * u))

        # Antenna stem + state-colored LED ball
        led_rgb = (239, 68, 68) if st == "error" else (34, 197, 94) if st == "success" else (56, 189, 248) if st == "coding" else (168, 85, 247) if st == "thinking" else (250, 204, 21)
        g.DrawLine(pen_ink, cx, cy - 17 * u, cx, cy - 26 * u)
        br_led = Drawing.SolidBrush(Drawing.Color.FromArgb(255, *led_rgb))
        g.FillEllipse(br_led, Drawing.RectangleF(cx - 3.6 * u, cy - 30 * u, 7.2 * u, 7.2 * u))
        g.DrawEllipse(pen_ink, Drawing.RectangleF(cx - 3.6 * u, cy - 30 * u, 7.2 * u, 7.2 * u))
        br_led.Dispose()

        # Side teal ear bolts
        br_ear = Drawing.SolidBrush(Drawing.Color.FromArgb(255, 13, 148, 136))
        for ex in (cx - 24.5 * u, cx + 19.5 * u):
            ep = Drawing2D.GraphicsPath()
            add_round_rect(ep, ex, cy - 4 * u, 5.0 * u, 11.0 * u, 2.2 * u)
            g.FillPath(br_ear, ep)
            g.DrawPath(pen_ink, ep)
            ep.Dispose()
        br_ear.Dispose()

        # Retro CRT chassis
        body_p = Drawing2D.GraphicsPath()
        add_round_rect(body_p, cx - 21 * u, cy - 17 * u, 42 * u, 36 * u, 8 * u)
        br_body = Drawing.SolidBrush(Drawing.Color.FromArgb(255, 226, 232, 240))
        g.FillPath(br_body, body_p)
        g.DrawPath(pen_ink, body_p)
        br_body.Dispose()
        body_p.Dispose()

        # Dark glossy CRT visor
        vis_p = Drawing2D.GraphicsPath()
        add_round_rect(vis_p, cx - 16 * u, cy - 12 * u, 32 * u, 26 * u, 5 * u)
        br_vis = Drawing.SolidBrush(Drawing.Color.FromArgb(255, 15, 23, 42))
        g.FillPath(br_vis, vis_p)
        g.DrawPath(pen_ink, vis_p)
        br_vis.Dispose()
        vis_p.Dispose()

        # Glowing LED eyes inside visor
        glow_rgb = (
            (248, 113, 113) if st == "error"
            else (251, 191, 36) if st == "waiting"
            else (74, 222, 128) if st == "success"
            else (192, 132, 252) if st == "thinking"
            else (56, 189, 248)
        )
        glow_col = Drawing.Color.FromArgb(255, *glow_rgb)
        br_eye = Drawing.SolidBrush(glow_col)
        pen_eye = Drawing.Pen(glow_col, max(1.4, 2.2 * u))
        pen_eye.StartCap = Drawing2D.LineCap.Round
        pen_eye.EndCap = Drawing2D.LineCap.Round

        if st == "error":
            for ex in (cx - 7 * u, cx + 7 * u):
                g.DrawLine(pen_eye, ex - 3 * u, cy - 3 * u, ex + 3 * u, cy + 3 * u)
                g.DrawLine(pen_eye, ex + 3 * u, cy - 3 * u, ex - 3 * u, cy + 3 * u)
        elif st == "waiting":
            # Glowing amber "?" alert emblem inside pixel visor
            f_q = Drawing.Font("Consolas", max(8.0, 12.5 * u), Drawing.FontStyle.Bold)
            sf = Drawing.StringFormat()
            sf.Alignment = Drawing.StringAlignment.Center
            sf.LineAlignment = Drawing.StringAlignment.Center
            g.DrawString("?", f_q, br_eye, Drawing.RectangleF(cx - 12 * u, cy - 10 * u, 24 * u, 20 * u), sf)
            sf.Dispose()
            f_q.Dispose()
        elif st == "sleeping":
            g.FillRectangle(br_eye, Drawing.RectangleF(cx - 11 * u, cy - 1 * u, 8 * u, 2.4 * u))
            g.FillRectangle(br_eye, Drawing.RectangleF(cx + 3 * u, cy - 1 * u, 8 * u, 2.4 * u))
        elif st == "success":
            for ex in (cx - 7 * u, cx + 7 * u):
                g.DrawArc(pen_eye, Drawing.RectangleF(ex - 3.6 * u, cy - 3 * u, 7.2 * u, 6 * u), 195.0, 150.0)
        else:
            for ex in (cx - 7 * u, cx + 7 * u):
                g.FillEllipse(br_eye, Drawing.RectangleF(ex - 3.2 * u, cy - 4.2 * u, 6.4 * u, 7.2 * u))
            # Cute little pixel smile
            g.DrawArc(pen_eye, Drawing.RectangleF(cx - 4.5 * u, cy + 3 * u, 9 * u, 5 * u), 15.0, 150.0)

        pen_eye.Dispose()
        br_eye.Dispose()
        pen_ink.Dispose()

    def create_on_ui(self):
        """Must be called on the WinForms UI thread."""
        if sys.platform != "win32" or self.form is not None:
            return
        try:
            import System.Drawing as Drawing
            import System.Windows.Forms as WinForms

            self._user32, self._gdi32 = _setup_win32_gdi_sigs()
            scale = get_window_dpi_scale(self.app.hwnd or 0)
            self._size = max(64, int(round(76 * scale)))

            left, top, right, bottom = get_work_area()
            margin_x = int(round(22 * scale))
            margin_y = int(round(26 * scale))
            self._pos_x = max(left + 8, right - self._size - margin_x)
            self._pos_y = max(top + 8, bottom - self._size - margin_y)

            form = WinForms.Form()
            form.Text = "DeskMate Launcher"
            form.FormBorderStyle = getattr(WinForms.FormBorderStyle, "None")
            form.ShowInTaskbar = False
            form.TopMost = True
            form.StartPosition = WinForms.FormStartPosition.Manual
            form.ClientSize = Drawing.Size(self._size, self._size)
            form.Location = Drawing.Point(self._pos_x, self._pos_y)
            form.Cursor = WinForms.Cursors.Hand
            form.CreateControl()

            hwnd = form.Handle.ToInt64()
            cur_ex = self._user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            self._user32.SetWindowLongW(hwnd, GWL_EXSTYLE, cur_ex | WS_EX_LAYERED | WS_EX_TOOLWINDOW)

            self.form = form
            self.hwnd = hwnd

            # Crisp hover tooltip
            tip = WinForms.ToolTip()
            tip.InitialDelay = 280
            tip.ReshowDelay = 120
            tip.SetToolTip(form, "点击启动 DeskMate · 桌伴（可拖动 · 右键结束进程）")
            self.tooltip = tip

            # Native right-click ContextMenuStrip
            menu = WinForms.ContextMenuStrip()

            def add_item(label, cb):
                it = WinForms.ToolStripMenuItem(label)
                it.Click += lambda s, e: cb()
                menu.Items.Add(it)
                return it

            add_item("🚀 启动 DeskMate · 桌伴", self.app.show_window)
            add_item("🐍 直接进入萌宠贪吃蛇", self.app.open_snake_mode)
            add_item("✨ 打开欢迎定制引导", self.app.open_onboarding)
            menu.Items.Add(WinForms.ToolStripSeparator())
            add_item("⛔ 结束 DeskMate 进程", lambda: self.app.quit(by_user=True))
            self.menu = menu

            # Mouse events (left-click launch, smooth drag, hover glow, right-click menu)
            def on_mouse_enter(s, e):
                self._hovered = True
                self._redraw_on_ui()

            def on_mouse_leave(s, e):
                self._hovered = False
                self._redraw_on_ui()

            def on_mouse_down(s, e):
                if e.Button == WinForms.MouseButtons.Left:
                    cur = WinForms.Cursor.Position
                    self._drag_active = True
                    self._drag_moved = False
                    self._drag_start_x = cur.X
                    self._drag_start_y = cur.Y
                    self._drag_orig_x = self._pos_x
                    self._drag_orig_y = self._pos_y
                elif e.Button == WinForms.MouseButtons.Right:
                    menu.Show(WinForms.Cursor.Position)

            def on_mouse_move(s, e):
                if not self._drag_active:
                    return
                if (WinForms.Control.MouseButtons & WinForms.MouseButtons.Left) != WinForms.MouseButtons.Left:
                    self._drag_active = False
                    self._drag_moved = False
                    return
                cur = WinForms.Cursor.Position
                dx = cur.X - self._drag_start_x
                dy = cur.Y - self._drag_start_y
                if not self._drag_moved and (abs(dx) > 5 or abs(dy) > 5):
                    self._drag_moved = True
                if self._drag_moved:
                    wa_l, wa_t, wa_r, wa_b = _get_virtual_screen_bounds()
                    nx = max(wa_l, min(wa_r - self._size, self._drag_orig_x + dx))
                    ny = max(wa_t, min(wa_b - self._size, self._drag_orig_y + dy))
                    self._pos_x = nx
                    self._pos_y = ny
                    self._user32.SetWindowPos(
                        hwnd, None, nx, ny, 0, 0, SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE
                    )

            def on_mouse_up(s, e):
                if e.Button == WinForms.MouseButtons.Left and self._drag_active:
                    was_drag = self._drag_moved
                    self._drag_active = False
                    self._drag_moved = False
                    if not was_drag:
                        self.app.show_window()

            form.MouseEnter += on_mouse_enter
            form.MouseLeave += on_mouse_leave
            form.MouseDown += on_mouse_down
            form.MouseMove += on_mouse_move
            form.MouseUp += on_mouse_up

            # Lightweight live status-dot sync timer while orb is visible
            timer = WinForms.Timer()
            timer.Interval = 700

            def on_tick(s, e):
                if not self._visible or self.form is None or self.form.IsDisposed:
                    return
                try:
                    st = str(self.app.hub.get_snapshot().get("state") or "idle")
                    # Also highlight waiting if ANY live session currently awaits user permission approval!
                    if st != "waiting":
                        try:
                            sessions_snap = self.app.hub.get_sessions_snapshot()
                            if any(
                                isinstance(sess, dict)
                                and sess.get("state") == "waiting"
                                and sess.get("status") != "completed"
                                for sess in (sessions_snap.get("sessions") or [])
                            ):
                                st = "waiting"
                        except Exception:
                            pass
                    sig = self._resolve_active_avatar_descriptor()[0]
                    if st == "waiting":
                        if timer.Interval != 260:
                            timer.Interval = 260
                        self._last_state = st
                        self._pulse_phase = (self._pulse_phase + 1) % 16
                        self._redraw_on_ui()
                    else:
                        if timer.Interval != 700:
                            timer.Interval = 700
                        if st != self._last_state or sig != self._avatar_sig:
                            self._last_state = st
                            self._pulse_phase = 0
                            self._redraw_on_ui()
                except Exception:
                    pass

            timer.Tick += on_tick
            timer.Start()
            self.status_timer = timer

            self._redraw_on_ui()
        except Exception:
            pass

    def _status_color(self, Drawing):
        st = self._last_state
        if st == "error":
            return Drawing.Color.FromArgb(255, 239, 68, 68)
        if st == "waiting":
            return Drawing.Color.FromArgb(255, 245, 158, 11)
        if st == "success":
            return Drawing.Color.FromArgb(255, 34, 197, 94)
        if st in ("coding", "running", "debugging", "reading", "searching", "thinking", "listening", "speaking"):
            return Drawing.Color.FromArgb(255, 14, 165, 233)
        return Drawing.Color.FromArgb(255, 16, 185, 129)

    def _redraw_on_ui(self):
        if self.form is None or self.form.IsDisposed or not self.hwnd or not self._user32:
            return
        bmp = None
        g = None
        screen_dc = 0
        mem_dc = 0
        hbitmap = 0
        old_bmp = 0
        try:
            import System.Drawing as Drawing
            import System.Drawing.Drawing2D as Drawing2D

            size = self._size
            sc = size / 76.0
            bmp = Drawing.Bitmap(size, size, Drawing.Imaging.PixelFormat.Format32bppPArgb)
            g = Drawing.Graphics.FromImage(bmp)
            g.SmoothingMode = Drawing2D.SmoothingMode.HighQuality
            g.InterpolationMode = Drawing2D.InterpolationMode.HighQualityBicubic
            g.PixelOffsetMode = Drawing2D.PixelOffsetMode.HighQuality
            g.Clear(Drawing.Color.FromArgb(0, 0, 0, 0))

            # Soft multi-ring ambient drop shadow (or warm breathing amber halo when waiting for approval!)
            is_waiting = self._last_state == "waiting"
            wait_pulse = (0.5 + 0.5 * math.sin(self._pulse_phase * math.pi / 8.0)) if is_waiting else 0.0
            if is_waiting:
                for pad_l, base_a in ((2.0, 52), (4.5, 92)):
                    p = pad_l * sc
                    a = max(18, min(210, int(round(base_a * (0.45 + 0.55 * wait_pulse)))))
                    halo_rect = Drawing.RectangleF(p, p, size - p * 2, size - p * 2)
                    br_wh = Drawing.SolidBrush(Drawing.Color.FromArgb(a, 245, 158, 11))
                    try:
                        g.FillEllipse(br_wh, halo_rect)
                    finally:
                        br_wh.Dispose()
            else:
                for pad_l, alpha in ((3.5, 18), (5.5, 30), (7.5, 44)):
                    p = pad_l * sc
                    sh_rect = Drawing.RectangleF(p, p + 2.8 * sc, size - p * 2, size - p * 2)
                    br_sh = Drawing.SolidBrush(Drawing.Color.FromArgb(alpha, 15, 23, 42))
                    try:
                        g.FillEllipse(br_sh, sh_rect)
                    finally:
                        br_sh.Dispose()

            # Warm frosted cream circular orb body
            orb_pad = 8.5 * sc
            orb_d = size - orb_pad * 2
            orb_rect = Drawing.RectangleF(orb_pad, orb_pad, orb_d, orb_d)
            path = Drawing2D.GraphicsPath()
            grad = None
            try:
                path.AddEllipse(orb_rect)
                grad = Drawing2D.PathGradientBrush(path)
                grad.CenterPoint = Drawing.PointF(size * 0.42, size * 0.36)
                if self._hovered:
                    grad.CenterColor = Drawing.Color.FromArgb(255, 255, 254, 250)
                    grad.SurroundColors = [Drawing.Color.FromArgb(255, 250, 236, 212)]
                else:
                    grad.CenterColor = Drawing.Color.FromArgb(255, 255, 252, 245)
                    grad.SurroundColors = [Drawing.Color.FromArgb(255, 240, 226, 204)]
                g.FillEllipse(grad, orb_rect)
            finally:
                if grad is not None:
                    grad.Dispose()
                path.Dispose()

            # Crisp amber-gold accent ring (illuminates softly on hover or pulses brightly when waiting!)
            ring_col = (
                Drawing.Color.FromArgb(255, 245, 158, 11)
                if (self._hovered or is_waiting)
                else Drawing.Color.FromArgb(232, 217, 119, 6)
            )
            ring_w = ((3.1 + 0.6 * wait_pulse) if is_waiting else (2.8 if self._hovered else 2.2)) * sc
            pen_ring = Drawing.Pen(ring_col, ring_w)
            try:
                g.DrawEllipse(
                    pen_ring,
                    Drawing.RectangleF(orb_pad + ring_w * 0.5, orb_pad + ring_w * 0.5, orb_d - ring_w, orb_d - ring_w),
                )
            finally:
                pen_ring.Dispose()

            # Active DeskMate character / custom pack / pet portrait clipped cleanly inside the orb
            self._ensure_avatar_cache_on_ui(Drawing, Drawing2D)
            in_pad = orb_pad + 4.8 * sc
            in_d = size - in_pad * 2
            clip_path = Drawing2D.GraphicsPath()
            try:
                clip_path.AddEllipse(Drawing.RectangleF(in_pad, in_pad, in_d, in_d))
                st_save = g.Save()
                try:
                    g.SetClip(clip_path)
                    if self._avatar_mode == "pixel-bot":
                        self._draw_pixel_bot_head_on_ui(g, Drawing, Drawing2D, in_pad, in_d)
                    elif self._avatar_bmp is not None:
                        g.DrawImage(self._avatar_bmp, Drawing.RectangleF(in_pad, in_pad, in_d, in_d))
                finally:
                    g.Restore(st_save)
            finally:
                clip_path.Dispose()

            # Subtle top specular glass reflection crescent
            spec_rect = Drawing.RectangleF(orb_pad + 9.5 * sc, orb_pad + 3.5 * sc, orb_d - 19 * sc, orb_d * 0.33)
            br_spec = Drawing2D.LinearGradientBrush(
                spec_rect,
                Drawing.Color.FromArgb(135 if self._hovered else 105, 255, 255, 255),
                Drawing.Color.FromArgb(0, 255, 255, 255),
                90.0,
            )
            try:
                g.FillEllipse(br_spec, spec_rect)
            finally:
                br_spec.Dispose()

            # Live AI status dot at bottom-right corner of the orb
            dot_d = (14.0 if is_waiting else 12.0) * sc
            dot_x = size - orb_pad - dot_d + 1.5 * sc
            dot_y = size - orb_pad - dot_d + 1.5 * sc
            halo = 2.2 * sc
            br_bg = Drawing.SolidBrush(Drawing.Color.FromArgb(255, 255, 252, 245))
            try:
                g.FillEllipse(br_bg, Drawing.RectangleF(dot_x - halo, dot_y - halo, dot_d + halo * 2, dot_d + halo * 2))
            finally:
                br_bg.Dispose()
            br_dot = Drawing.SolidBrush(self._status_color(Drawing))
            try:
                g.FillEllipse(br_dot, Drawing.RectangleF(dot_x, dot_y, dot_d, dot_d))
            finally:
                br_dot.Dispose()
            if is_waiting:
                # Crisp white exclamation mark inside amber badge
                br_w = Drawing.SolidBrush(Drawing.Color.FromArgb(255, 255, 255, 255))
                try:
                    g.FillRectangle(br_w, Drawing.RectangleF(dot_x + dot_d * 0.43, dot_y + dot_d * 0.20, dot_d * 0.14, dot_d * 0.38))
                    g.FillEllipse(br_w, Drawing.RectangleF(dot_x + dot_d * 0.42, dot_y + dot_d * 0.66, dot_d * 0.16, dot_d * 0.16))
                finally:
                    br_w.Dispose()

            g.Dispose()
            g = None

            # Push 32-bit premultiplied alpha bitmap to Win32 layered window
            screen_dc = self._user32.GetDC(0)
            mem_dc = self._gdi32.CreateCompatibleDC(screen_dc)
            hbitmap = bmp.GetHbitmap(Drawing.Color.FromArgb(0, 0, 0, 0)).ToInt64()
            old_bmp = self._gdi32.SelectObject(mem_dc, hbitmap)

            pt_dst = wt.POINT(self._pos_x, self._pos_y)
            sz = wt.SIZE(size, size)
            pt_src = wt.POINT(0, 0)
            blend = BLENDFUNCTION(0, 0, 255, 1)
            self._user32.UpdateLayeredWindow(
                self.hwnd,
                screen_dc,
                ctypes.byref(pt_dst),
                ctypes.byref(sz),
                mem_dc,
                ctypes.byref(pt_src),
                0,
                ctypes.byref(blend),
                ULW_ALPHA,
            )
        except Exception:
            pass
        finally:
            try:
                if mem_dc and old_bmp:
                    self._gdi32.SelectObject(mem_dc, old_bmp)
            except Exception:
                pass
            try:
                if hbitmap:
                    self._gdi32.DeleteObject(hbitmap)
            except Exception:
                pass
            try:
                if mem_dc:
                    self._gdi32.DeleteDC(mem_dc)
            except Exception:
                pass
            try:
                if screen_dc:
                    self._user32.ReleaseDC(0, screen_dc)
            except Exception:
                pass
            try:
                if g is not None:
                    g.Dispose()
            except Exception:
                pass
            try:
                if bmp is not None:
                    bmp.Dispose()
            except Exception:
                pass

    def show_on_ui(self):
        if self.form is None:
            self.create_on_ui()
        if self.form is not None and not self.form.IsDisposed:
            self._visible = True
            self._hovered = False
            self.form.TopMost = True
            self.form.Show()
            if self.hwnd and self._user32:
                self._user32.SetWindowPos(
                    self.hwnd,
                    wt.HWND(HWND_TOPMOST),
                    0, 0, 0, 0,
                    SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW,
                )
            self._redraw_on_ui()

    def hide_on_ui(self):
        self._visible = False
        self._drag_active = False
        self._drag_moved = False
        if self.form is not None and not self.form.IsDisposed:
            self.form.Hide()

    def dispose_on_ui(self):
        self._visible = False
        try:
            if self.status_timer is not None:
                self.status_timer.Stop()
                self.status_timer.Dispose()
        except Exception:
            pass
        try:
            if self.tooltip is not None:
                self.tooltip.Dispose()
        except Exception:
            pass
        try:
            if self.menu is not None:
                self.menu.Dispose()
        except Exception:
            pass
        try:
            if self._avatar_bmp is not None:
                self._avatar_bmp.Dispose()
                self._avatar_bmp = None
        except Exception:
            pass
        try:
            if self.form is not None and not self.form.IsDisposed:
                self.form.Hide()
                self.form.Close()
                self.form.Dispose()
        except Exception:
            pass


# =============================================================================
# Main Floating Desktop Application
# =============================================================================

class FloatingAvatarApp:
    def __init__(
        self,
        host="127.0.0.1",
        port=17890,
        size_idx=1,
        on_top=True,
        force_onboarding=False,
        start_dock=False,
    ):
        self.host = host
        self.port = port
        self.size_idx = max(0, min(len(SIZE_PRESETS) - 1, size_idx))
        self.on_top = on_top
        self.force_onboarding = force_onboarding
        self.start_dock = start_dock
        # On Linux/macOS there is no WinForms Floating Orb, so always keep window visible when launched
        self.visible = (not start_dock) if IS_WIN else True
        self.window = None
        self.form = None
        self.hwnd = None
        self.notify_icon = None
        self.launcher_orb = FloatingLauncherOrb(self)
        self.hub = AvatarStateHub()
        self.opacity = float(self.hub.get_config().get("opacity", 1.0))
        self.server = None
        self._mutex_handle = None
        self._browser_proc = None
        self._page_loaded = threading.Event()
        self._quitting = False
        self._stealth_hidden = False
        self._drop_bound = False
        self._drag_active = False
        self._drag_timer = None
        self._drag_start_cursor = (0, 0)
        self._drag_start_win = (0, 0)

    def _run_on_ui(self, fn):
        """Marshal any WinForms UI operation safely and non-blockingly onto the UI thread."""
        form = self.form
        if form is None:
            return
        try:
            from System import Action
            if form.IsDisposed:
                return
            if form.InvokeRequired:
                form.BeginInvoke(Action(fn))
            else:
                fn()
        except Exception:
            pass

    def _start_http_hub(self):
        web_root = resolve_web_dir()
        base_handler_cls = make_handler(self.hub, web_root)
        app_ref = self

        class DesktopHandler(base_handler_cls):
            def do_POST(self):
                req_path = urlparse(self.path).path
                if not self._check_request_origin(req_path, mutating=True):
                    self._send_json(403, {"ok": False, "error": "Forbidden host or origin"}, req_path)
                    return
                if req_path == "/api/window/show":
                    app_ref.show_window()
                    self._send_json(200, {"ok": True, "visible": True}, req_path)
                    return
                if req_path == "/api/window/hide":
                    app_ref.hide_window()
                    self._send_json(200, {"ok": True, "visible": False}, req_path)
                    return
                if req_path == "/api/window/toggle_top":
                    new_top = app_ref.toggle_on_top()
                    self._send_json(200, {"ok": True, "onTop": new_top}, req_path)
                    return
                if req_path == "/api/window/cycle_size":
                    info = app_ref.cycle_size()
                    self._send_json(200, {"ok": True, **info}, req_path)
                    return
                if req_path == "/api/window/opacity":
                    try:
                        body = self._read_json_body()
                    except Exception:
                        body = {}
                    if not isinstance(body, dict):
                        body = {}
                    if "opacity" in body and body["opacity"] is not None:
                        val = app_ref.set_opacity(body["opacity"])
                    else:
                        val = app_ref.cycle_opacity()
                    self._send_json(200, {"ok": True, "opacity": val}, req_path)
                    return
                if req_path == "/api/window/onboarding":
                    app_ref.open_onboarding()
                    self._send_json(200, {"ok": True}, req_path)
                    return
                if req_path == "/api/window/drag":
                    app_ref.begin_native_drag()
                    self._send_json(200, {"ok": True}, req_path)
                    return
                if req_path == "/api/window/drag_end":
                    app_ref.end_native_drag()
                    self._send_json(200, {"ok": True}, req_path)
                    return
                if req_path == "/api/window/orb_avatar":
                    try:
                        body = self._read_json_body()
                    except Exception:
                        body = {}
                    if not isinstance(body, dict):
                        body = {}
                    key = str(body.get("key") or "").strip()
                    durl = str(body.get("dataUrl") or "").strip()
                    if key and durl.startswith("data:image/") and "," in durl and len(durl) <= 6 * 1024 * 1024:
                        try:
                            raw = base64.b64decode(durl.split(",", 1)[1])
                            if raw:
                                app_ref.launcher_orb.set_override_png(key, raw)
                        except Exception:
                            pass
                    self._send_json(200, {"ok": True}, req_path)
                    return
                if req_path == "/api/window/quit":
                    try:
                        body = self._read_json_body()
                    except Exception:
                        body = {}
                    if not isinstance(body, dict):
                        body = {}
                    by_user = bool(body.get("byUser", True))
                    immediate = bool(body.get("immediate", not by_user))
                    if immediate or not by_user:
                        app_ref._stealth_hide_for_host_exit()
                    self._send_json(200, {"ok": True, "byUser": by_user}, req_path)
                    delay = 0.02 if (immediate or not by_user) else 0.06
                    threading.Timer(delay, lambda: app_ref.quit(by_user=by_user, immediate=immediate)).start()
                    return
                super().do_POST()
                if req_path in ("/api/config", "/api/packs", "/api/packs/install", "/api/packs/import", "/api/packs/delete"):
                    app_ref.refresh_orb_avatar()

        self.server = ExclusiveThreadingHTTPServer((self.host, self.port), DesktopHandler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def _corner_position_logical(self, width, height, scale=1.0):
        _, _, right, bottom = get_work_area()
        log_right = int(right / max(1.0, scale))
        log_bottom = int(bottom / max(1.0, scale))
        return max(16, log_right - width - 24), max(16, log_bottom - height - 24)

    def _stop_drag_on_ui(self):
        self._drag_active = False
        t = self._drag_timer
        if t is not None:
            try:
                t.Stop()
            except Exception:
                pass

    def end_native_drag(self):
        """Immediately stop any active Windows drag tracker."""
        self._drag_active = False
        if not IS_WIN:
            return
        self._run_on_ui(self._stop_drag_on_ui)

    def begin_native_drag(self):
        """Smooth hardware-verified Windows drag tracker (125Hz GetCursorPos + GetAsyncKeyState).
        Never uses cross-process WM_NCLBUTTONDOWN(HTCAPTION) which can stick after mouseup in Edge WebView2!"""
        if not IS_WIN:
            return

        def _do():
            if not self.hwnd or self.form is None or self.form.IsDisposed:
                return
            u32, _ = _setup_win32_gdi_sigs()
            if not u32:
                return
            # Check physical primary mouse button (handles swapped left-handed mouse via SM_SWAPBUTTON=23)
            primary_vk = 0x02 if u32.GetSystemMetrics(23) else 0x01
            if not (u32.GetAsyncKeyState(primary_vk) & 0x8000):
                self._stop_drag_on_ui()
                return
            pt = wt.POINT()
            rect = wt.RECT()
            if not u32.GetCursorPos(ctypes.byref(pt)) or not u32.GetWindowRect(self.hwnd, ctypes.byref(rect)):
                return
            self._drag_start_cursor = (pt.x, pt.y)
            self._drag_start_win = (rect.left, rect.top)
            self._drag_active = True
            if self._drag_timer is None:
                import System.Windows.Forms as WinForms
                timer = WinForms.Timer()
                timer.Interval = 8

                def _on_tick(s, e):
                    if not self._drag_active or not self.hwnd or self.form is None or self.form.IsDisposed:
                        self._stop_drag_on_ui()
                        return
                    u32_t, _ = _setup_win32_gdi_sigs()
                    if not u32_t:
                        self._stop_drag_on_ui()
                        return
                    p_vk = 0x02 if u32_t.GetSystemMetrics(23) else 0x01
                    if not (u32_t.GetAsyncKeyState(p_vk) & 0x8000):
                        self._stop_drag_on_ui()
                        return
                    cur_pt = wt.POINT()
                    if not u32_t.GetCursorPos(ctypes.byref(cur_pt)):
                        return
                    dx = cur_pt.x - self._drag_start_cursor[0]
                    dy = cur_pt.y - self._drag_start_cursor[1]
                    if dx == 0 and dy == 0:
                        return
                    nx = self._drag_start_win[0] + dx
                    ny = self._drag_start_win[1] + dy
                    vl, vt, vr, vb = _get_virtual_screen_bounds()
                    nx = max(vl - 120, min(vr - 80, nx))
                    ny = max(vt, min(vb - 60, ny))
                    u32_t.SetWindowPos(self.hwnd, None, nx, ny, 0, 0, SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)

                timer.Tick += _on_tick
                self._drag_timer = timer
            try:
                self._drag_timer.Start()
            except Exception:
                self._stop_drag_on_ui()

        self._run_on_ui(_do)

    def refresh_orb_avatar(self):
        """Force the floating orb to re-check active character/pet portrait immediately if visible."""
        if not IS_WIN:
            return
        def _do():
            if self.launcher_orb._visible:
                self.launcher_orb._redraw_on_ui()
        self._run_on_ui(_do)

    def show_window(self, activate=True):
        """Expand DeskMate main window and immediately hide the floating launcher orb."""
        self.visible = True
        self._stealth_hidden = False
        if not IS_WIN:
            if self.window is not None:
                try:
                    self.window.restore()
                except Exception:
                    pass
                try:
                    self.window.show()
                except Exception:
                    pass
            return
        def _do():
            self.launcher_orb.hide_on_ui()
            if self.form and not self.form.IsDisposed:
                if activate:
                    self.form.TopMost = self.on_top
                    self.form.Opacity = self.opacity
                    self.form.Show()
                    if self.hwnd:
                        u32, _ = _setup_win32_gdi_sigs()
                        if u32:
                            u32.ShowWindow(self.hwnd, SW_SHOW)
                    self.form.Activate()
                else:
                    self.form.Opacity = self.opacity
                    if self.hwnd:
                        u32, _ = _setup_win32_gdi_sigs()
                        if u32:
                            z_after = wt.HWND(HWND_TOPMOST if self.on_top else HWND_NOTOPMOST)
                            u32.SetWindowPos(
                                self.hwnd,
                                z_after,
                                0, 0, 0, 0,
                                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW,
                            )
        self._run_on_ui(_do)

    def hide_window(self):
        """Collapse DeskMate main window (Windows: restore floating orb; Linux/macOS: minimize to panel)."""
        self.visible = False
        self._stealth_hidden = False
        if not IS_WIN:
            if self.window is not None:
                try:
                    self.window.minimize()
                except Exception:
                    try:
                        self.window.hide()
                    except Exception:
                        pass
            return
        def _do():
            self._stop_drag_on_ui()
            if self.form and not self.form.IsDisposed:
                if self.hwnd:
                    u32, _ = _setup_win32_gdi_sigs()
                    if u32:
                        u32.ShowWindow(self.hwnd, SW_HIDE)
                self.form.Hide()
            self.launcher_orb.show_on_ui()
        self._run_on_ui(_do)

    def toggle_visible(self):
        if self.visible:
            self.hide_window()
        else:
            self.show_window()

    def open_snake_mode(self):
        try:
            self.hub.update_config({"appMode": "snake"})
        except Exception:
            pass
        self.show_window()

    def toggle_on_top(self):
        self.on_top = not self.on_top
        target = self.on_top
        if not IS_WIN:
            if self.window is not None:
                try:
                    self.window.on_top = target
                except Exception:
                    pass
            return target
        def _do():
            if self.form and not self.form.IsDisposed:
                self.form.TopMost = target
        self._run_on_ui(_do)
        return target

    def set_size_preset(self, idx):
        self.size_idx = idx % len(SIZE_PRESETS)
        name, w, h = SIZE_PRESETS[self.size_idx]
        if not IS_WIN:
            if self.window is not None:
                try:
                    self.window.resize(w, h)
                    x, y = self._corner_position_logical(w, h, scale=1.0)
                    self.window.move(x, y)
                except Exception:
                    pass
            return {"sizeName": name, "width": w, "height": h}
        def _do():
            if not self.form or self.form.IsDisposed or not self.hwnd:
                return
            scale = getattr(self.form, "_scale", 1.0) or get_window_dpi_scale(self.hwnd)
            phys_w = int(w * scale)
            phys_h = int(h * scale)
            _, _, right, bottom = get_work_area()
            x = max(16, right - phys_w - int(24 * scale))
            y = max(16, bottom - phys_h - int(24 * scale))
            u32, _ = _setup_win32_gdi_sigs()
            if u32:
                u32.SetWindowPos(
                    self.hwnd, None, x, y, phys_w, phys_h, SWP_NOZORDER | SWP_NOACTIVATE
                )
        self._run_on_ui(_do)
        return {"sizeName": name, "width": w, "height": h}

    def cycle_size(self):
        return self.set_size_preset(self.size_idx + 1)

    def set_opacity(self, val):
        try:
            fval = float(val)
            if not math.isfinite(fval):
                fval = self.opacity
        except (TypeError, ValueError):
            fval = self.opacity
        target = round(max(0.35, min(1.0, fval)), 2)
        self.opacity = target
        if IS_WIN:
            def _do():
                if self.form and not self.form.IsDisposed:
                    self.form.Opacity = target
            self._run_on_ui(_do)
        try:
            self.hub.update_config({"opacity": target})
        except Exception:
            pass
        return target

    def cycle_opacity(self):
        cur = self.opacity
        nxt = OPACITY_PRESETS[0]
        for i, p in enumerate(OPACITY_PRESETS):
            if abs(cur - p) < 0.06:
                nxt = OPACITY_PRESETS[(i + 1) % len(OPACITY_PRESETS)]
                break
        return self.set_opacity(nxt)

    def open_onboarding(self):
        self.show_window()
        self.hub.broadcast("open_onboarding", {"force": True})

    def _stealth_hide_for_host_exit(self):
        """Immediately hide both floating orb and main window via Win32 SW_HIDE so shutdown feels
        instantaneous with host close, without altering WinForms logical Visible state."""
        if self._stealth_hidden:
            return
        self._stealth_hidden = True
        if IS_WIN:
            def _do():
                u32, _ = _setup_win32_gdi_sigs()
                try:
                    orb = self.launcher_orb
                    if orb.form is not None and not orb.form.IsDisposed:
                        if orb.hwnd and u32:
                            u32.ShowWindow(orb.hwnd, SW_HIDE)
                        else:
                            orb.hide_on_ui()
                except Exception:
                    pass
                try:
                    if self.form is not None and not self.form.IsDisposed:
                        if self.hwnd and u32:
                            u32.ShowWindow(self.hwnd, SW_HIDE)
                        else:
                            self.form.Hide()
                except Exception:
                    pass
            self._run_on_ui(_do)
        else:
            try:
                if self.window is not None:
                    self.window.hide()
            except Exception:
                pass

    def _stealth_restore_after_false_alarm(self):
        """Passively restore orb/window (SWP_NOACTIVATE, NEVER Activate()) if a host window reappears
        during the exit grace window, guaranteeing ZERO focus steal and ZERO taskbar orange flash."""
        if not self._stealth_hidden or self._quitting:
            return
        restore_main = bool(self.visible)
        self._stealth_hidden = False
        if not IS_WIN:
            if restore_main:
                self.show_window(activate=False)
            else:
                self.hide_window()
            return
        def _do():
            u32, _ = _setup_win32_gdi_sigs()
            if restore_main:
                if self.form is not None and not self.form.IsDisposed and self.hwnd and u32:
                    z_after = wt.HWND(HWND_TOPMOST if self.on_top else HWND_NOTOPMOST)
                    u32.SetWindowPos(
                        self.hwnd,
                        z_after,
                        0, 0, 0, 0,
                        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW,
                    )
            else:
                orb = self.launcher_orb
                if orb.form is not None and not orb.form.IsDisposed and orb.hwnd and u32:
                    orb._visible = True
                    u32.SetWindowPos(
                        orb.hwnd,
                        wt.HWND(HWND_TOPMOST),
                        0, 0, 0, 0,
                        SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_SHOWWINDOW,
                    )
                    orb._redraw_on_ui()
        self._run_on_ui(_do)

    def quit(self, by_user=True, immediate=False):
        if self._quitting:
            return
        self._quitting = True
        if by_user:
            hub_bridge = None
            try:
                hub_bridge = dict(getattr(self.hub, "_ls_bridge", {}) or {})
            except Exception:
                hub_bridge = None
            write_stopped_sentinel(hub_bridge=hub_bridge)

        cleanup_done = threading.Event()

        def _cleanup_ui():
            try:
                self._stop_drag_on_ui()
                self.launcher_orb.dispose_on_ui()
                try:
                    if self.notify_icon is not None:
                        self.notify_icon.Visible = False
                        self.notify_icon.Dispose()
                except Exception:
                    pass
                try:
                    if self.form is not None and not self.form.IsDisposed:
                        self.form.Hide()
                        self.form.Close()
                except Exception:
                    pass
            finally:
                cleanup_done.set()

        if IS_WIN:
            if self.form is not None:
                self._run_on_ui(_cleanup_ui)
                cleanup_done.wait(timeout=0.45)
            else:
                time.sleep(0.06 if (immediate or not by_user) else 0.12)
        else:
            try:
                if self.window is not None:
                    self.window.destroy()
            except Exception:
                pass
            try:
                if self._browser_proc is not None and self._browser_proc.poll() is None:
                    self._browser_proc.terminate()
            except Exception:
                pass
            time.sleep(0.06 if (immediate or not by_user) else 0.12)
        self._release_mutex()
        os._exit(0)

    def _release_mutex(self):
        handle = self._mutex_handle
        self._mutex_handle = None
        if not handle:
            return
        try:
            if IS_WIN:
                k32 = _get_win32_kernel32()
                if k32:
                    k32.CloseHandle(handle)
            else:
                handle.close()
        except Exception:
            pass

    def _setup_native_winforms_tray(self):
        """Create minimal native WinForms NotifyIcon directly on the WinForms UI thread."""
        if sys.platform != "win32" or self.form is None:
            return
        try:
            import System.Windows.Forms as WinForms
            import System.Drawing as Drawing

            tray = WinForms.NotifyIcon()
            tray.Text = "DeskMate · 桌伴"

            icon_path = resolve_icon_path()
            app_icon = None
            if icon_path and icon_path.suffix.lower() == ".ico":
                app_icon = Drawing.Icon(str(icon_path))
            elif icon_path:
                bmp = Drawing.Bitmap(str(icon_path))
                hicon = None
                try:
                    hicon = bmp.GetHicon()
                    tmp_icon = Drawing.Icon.FromHandle(hicon)
                    try:
                        app_icon = tmp_icon.Clone()
                    finally:
                        tmp_icon.Dispose()
                finally:
                    if hicon is not None:
                        u32, _ = _setup_win32_gdi_sigs()
                        if u32:
                            u32.DestroyIcon(hicon.ToInt64())
                    bmp.Dispose()
            else:
                app_icon = Drawing.SystemIcons.Application

            tray.Icon = app_icon
            try:
                if self.form is not None and not self.form.IsDisposed:
                    self.form.Icon = app_icon
            except Exception:
                pass

            menu = WinForms.ContextMenuStrip()

            def add_item(parent_items, label, callback):
                item = WinForms.ToolStripMenuItem(label)
                item.Click += lambda s, e: callback()
                parent_items.Add(item)
                return item

            add_item(menu.Items, "显示主页面", self.show_window)
            add_item(menu.Items, "结束进程", lambda: self.quit(by_user=True))

            tray.ContextMenuStrip = menu
            tray.DoubleClick += lambda s, e: self.show_window()
            tray.Visible = True
            self.notify_icon = tray
        except Exception:
            pass

    def _bind_native_file_drop(self):
        """Bind pywebview DOM drop event idempotently to extract real full Windows file paths."""
        if self._drop_bound or self.window is None:
            return
        try:
            from webview.dom import DOMEventHandler

            def on_drop(e):
                files = (e.get("dataTransfer") or {}).get("files") or []
                full_paths = [f.get("pywebviewFullPath") for f in files if f.get("pywebviewFullPath")]
                if full_paths:
                    self.hub.trigger_reaction("catch_file", source="drop")
                    self.hub.broadcast("pending_drop", {
                        "files": full_paths,
                        "names": [Path(p).name for p in full_paths],
                    })

            self.window.dom.document.events.drop += DOMEventHandler(on_drop, True, True)
            self._drop_bound = True
        except Exception:
            pass

    def _on_page_loaded(self):
        self._page_loaded.set()
        self._bind_native_file_drop()

    def _on_webview_started(self):
        """Attach to the WinForms BrowserForm, init tray & floating launcher orb, reveal cleanly after load."""
        if not IS_WIN:
            self._page_loaded.wait(timeout=3.5)
            time.sleep(0.15)
            if self.window is not None:
                try:
                    self.window.show()
                except Exception:
                    pass
            return

        try:
            from webview.platforms.winforms import BrowserView
            for _ in range(60):
                form = BrowserView.instances.get(self.window.uid)
                if form is not None:
                    self.form = form

                    def _init_on_ui():
                        self.hwnd = self.form.Handle.ToInt64()
                        self.form.TopMost = self.on_top
                        self.form.Opacity = self.opacity
                        self._setup_native_winforms_tray()
                        self.launcher_orb.create_on_ui()
                        if self.start_dock:
                            # Keep main window silently pre-warmed & hidden; float ONLY the orb button!
                            self.form.Hide()
                            self.launcher_orb.show_on_ui()

                    self._run_on_ui(_init_on_ui)
                    break
                time.sleep(0.05)
        except Exception:
            pass

        # Wait for WebView2 DOM + JS hydration before ever revealing main window (ZERO big-icon flash!)
        self._page_loaded.wait(timeout=4.0)
        time.sleep(0.18)

        if not self.start_dock and self.visible:
            self.show_window()

    def _find_chromium_app_browser(self):
        if IS_WIN:
            candidates = [
                Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
                Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Microsoft" / "Edge" / "Application" / "msedge.exe",
                Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Google" / "Chrome" / "Application" / "chrome.exe",
                Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Google" / "Chrome" / "Application" / "chrome.exe",
                Path(os.environ.get("LOCALAPPDATA", "")) / "Google" / "Chrome" / "Application" / "chrome.exe",
            ]
            for c in candidates:
                if c.is_file():
                    return str(c)
            for name in ("msedge.exe", "chrome.exe"):
                found = shutil.which(name)
                if found:
                    return found
            return None
        if IS_MAC:
            mac_bins = (
                "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
                "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
                "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
                "/Applications/Chromium.app/Contents/MacOS/Chromium",
            )
            for b in mac_bins:
                if Path(b).is_file():
                    return b
        chromium_bins = (
            "google-chrome",
            "google-chrome-stable",
            "chromium",
            "chromium-browser",
            "microsoft-edge",
            "microsoft-edge-stable",
            "brave-browser",
        )
        return next((shutil.which(b) for b in chromium_bins if shutil.which(b)), None)

    def _run_fallback_window(self, url, width, height):
        """Zero-dependency cross-platform floating window fallback when pywebview is unavailable.
        Priority: Edge/Chrome/Chromium/Brave `--app=` chromeless window -> OS default browser -> headless Hub."""
        headless = os.environ.get("DESKMATE_HEADLESS") == "1" or os.environ.get("AGENT_AVATAR_HEADLESS") == "1"
        has_display = IS_WIN or bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY") or IS_MAC)
        if not headless and has_display:
            browser = self._find_chromium_app_browser()
            if browser:
                profile_dir = _deskmate_home() / ("win_app_profile" if IS_WIN else "app_profile")
                profile_dir.mkdir(parents=True, exist_ok=True)
                args = [
                    browser,
                    f"--app={url}",
                    f"--window-size={width},{height + 34}",
                    f"--user-data-dir={profile_dir}",
                    "--no-first-run",
                    "--no-default-browser-check",
                ]
                if IS_LINUX:
                    args.append("--class=DeskMate")
                try:
                    if IS_WIN:
                        self._browser_proc = subprocess.Popen(
                            args,
                            stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                        )
                    else:
                        self._browser_proc = subprocess.Popen(
                            args,
                            stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL,
                            start_new_session=True,
                            close_fds=True,
                        )
                except Exception:
                    self._browser_proc = None
            else:
                try:
                    if IS_WIN:
                        webbrowser.open(url)
                    else:
                        opener = shutil.which("xdg-open") if IS_LINUX else shutil.which("open")
                        if opener:
                            subprocess.Popen(
                                [opener, url],
                                stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL,
                                start_new_session=True,
                                close_fds=True,
                            )
                except Exception:
                    pass

        print(f"[DeskMate] Hub running at http://{self.host}:{self.port}/widget", file=sys.stderr, flush=True)
        try:
            while not self._quitting:
                time.sleep(0.5)
        except KeyboardInterrupt:
            self.quit(by_user=False)

    def _start_host_exit_monitor(self):
        """
        Automatically exit DeskMate cleanly (without writing stopped.json) once Antigravity has closed.
        Never closes standalone/onboarding runs that started with zero Antigravity windows running.
        """
        if os.environ.get("DESKMATE_KEEP_ALIVE_WITHOUT_HOST") == "1" or os.environ.get("DESKMATE_HEADLESS") == "1":
            return
        # Self-heal Windows Task Scheduler host watcher if it is not currently running
        if IS_WIN and os.environ.get("DESKMATE_NO_AUTOSTART") != "1":
            try:
                k32 = _get_win32_kernel32()
                hm = k32.OpenMutexW(0x00100000, False, "Local\\DeskMate_HostWatcher_Mutex_v1") if k32 else None
                if hm:
                    k32.CloseHandle(hm)
                else:
                    subprocess.Popen(
                        ["schtasks.exe", "/Run", "/TN", "DeskMateHostWatcher"],
                        stdin=subprocess.DEVNULL,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    )
            except Exception:
                pass
        hw = _load_host_watcher_module()
        if not hw or not hasattr(hw, "list_host_pids"):
            return

        def _loop():
            saw_host_alive = False
            hosts_gone_since = None
            consecutive_misses = 0
            started_at = time.time()
            grace_sec = float(os.environ.get("DESKMATE_HOST_EXIT_GRACE_SEC") or "0.55")
            has_gui_inspector = hasattr(hw, "inspect_active_gui_hosts")
            has_kernel_wait = IS_WIN and hasattr(hw, "wait_for_any_pid_exit_win")
            while not self._quitting:
                wait_pids = set()
                fast_mode = False
                try:
                    if has_gui_inspector:
                        info = hw.inspect_active_gui_hosts(installed_only=False)
                        active_pids = set(info["active"].get("antigravity") or set())
                        root_pids = set(info["rootPids"].get("antigravity") or set())
                        ls_pids = info.get("lsPids") or set()
                        any_host = bool(active_pids)
                        any_root = bool(root_pids)
                    else:
                        pids = hw.list_host_pids()
                        active_pids = set(pids.get("antigravity") or set())
                        root_pids = active_pids
                        ls_pids = set()
                        any_host = bool(active_pids)
                        any_root = any_host

                    now = time.time()
                    if any_host:
                        saw_host_alive = True
                        hosts_gone_since = None
                        consecutive_misses = 0
                        if self._stealth_hidden:
                            self._stealth_restore_after_false_alarm()
                        wait_pids = root_pids | active_pids | ls_pids
                    elif saw_host_alive:
                        consecutive_misses += 1
                        fast_mode = True
                        if hosts_gone_since is None:
                            hosts_gone_since = now
                        gone_elapsed = now - hosts_gone_since
                        # Hide immediately if root host process actually terminated;
                        # while root process is still alive, require 3 consecutive empty checks
                        # (~180-210ms) before stealth-hiding so transient window/DWM glitches
                        # can NEVER cause flickering or taskbar icon highlights.
                        if (not any_root) or (consecutive_misses >= 3 and gone_elapsed >= 0.16):
                            self._stealth_hide_for_host_exit()
                        if (not any_root and gone_elapsed >= 0.08) or (gone_elapsed >= grace_sec and consecutive_misses >= 4):
                            self.quit(by_user=False, immediate=True)
                            return
                        wait_pids = root_pids
                    elif self.start_dock and not any_root and (now - started_at) >= 6.0:
                        # Auto-launched --start-dock orb whose host exited mid-startup -> never linger as orphan!
                        self.quit(by_user=False, immediate=True)
                        return
                except Exception:
                    pass

                if fast_mode:
                    if has_kernel_wait and wait_pids:
                        hw.wait_for_any_pid_exit_win(wait_pids, timeout_ms=65)
                    else:
                        time.sleep(0.065)
                elif wait_pids:
                    if has_kernel_wait:
                        hw.wait_for_any_pid_exit_win(wait_pids, timeout_ms=140)
                    else:
                        time.sleep(0.25)
                else:
                    time.sleep(0.25 if (time.time() - started_at) < 8.0 else 0.8)

        threading.Thread(target=_loop, daemon=True).start()

    def run(self):
        # 1. Single-instance lock (prevents dual cold-start races between MCP server & hooks!)
        mutex_handle, acquired = acquire_single_instance_mutex(self.port)
        if not acquired:
            # Another DeskMate instance is already starting or running on this port
            for _ in range(25):
                if notify_existing_instance(
                    self.host,
                    self.port,
                    open_onboarding=self.force_onboarding,
                    start_dock=self.start_dock,
                ):
                    return
                time.sleep(0.12)
            return
        self._mutex_handle = mutex_handle

        if notify_existing_instance(
            self.host,
            self.port,
            open_onboarding=self.force_onboarding,
            start_dock=self.start_dock,
        ):
            self._release_mutex()
            return

        if not IS_WIN:
            try:
                signal.signal(signal.SIGTERM, lambda *_: self.quit(by_user=False))
                signal.signal(signal.SIGINT, lambda *_: self.quit(by_user=False))
            except Exception:
                pass

        clear_stopped_sentinel()
        self._start_http_hub()
        self._start_host_exit_monitor()

        # On Linux/macOS without floating orb, --start-dock opens compact "小" corner window
        if not IS_WIN and self.start_dock and self.size_idx > 0:
            self.size_idx = 0

        _, w, h = SIZE_PRESETS[self.size_idx]
        scale = get_window_dpi_scale(0)
        x, y = self._corner_position_logical(w, h, scale=scale)
        is_first_run = not bool(self.hub.get_config().get("onboardingCompleted", False))
        ob_param = "&onboarding=1" if (self.force_onboarding or is_first_run) else ""
        os_tag = "win" if IS_WIN else ("linux" if IS_LINUX else "macos")
        # Cache-bust query token ensures WebView never serves stale HTML/CSS across upgrades
        url = f"http://{self.host}:{self.port}/index.html?compact=1&desktop=1&os={os_tag}{ob_param}&v={int(time.time())}"

        headless = os.environ.get("DESKMATE_HEADLESS") == "1" or os.environ.get("AGENT_AVATAR_HEADLESS") == "1"
        has_display = IS_WIN or bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY") or IS_MAC)
        if headless or webview is None or not has_display:
            self._run_fallback_window(url, w, h)
            return

        # ALWAYS create hidden=True first -> reveal only after page is loaded (or user clicks Floating Orb!)
        try:
            self.window = webview.create_window(
                title="DeskMate · 桌伴",
                url=url,
                width=w,
                height=h,
                x=x,
                y=y,
                resizable=True,
                frameless=True,
                easy_drag=False,
                on_top=self.on_top,
                hidden=True,
                background_color="#EADCCB",
            )

            self.window.events.loaded += self._on_page_loaded
            self.window.events.closed += lambda: self.quit(by_user=True)

            gui = "edgechromium" if IS_WIN else None
            webview.start(func=self._on_webview_started, gui=gui, debug=False)
        except Exception as exc:
            print(f"[DeskMate] Native WebView unavailable ({exc}); switching to browser app fallback.", file=sys.stderr, flush=True)
            self.window = None
            self._run_fallback_window(url, w, h)


def main():
    parser = argparse.ArgumentParser(description="DeskMate Floating Desktop Companion")
    parser.add_argument("--host", default=os.environ.get("DESKMATE_HOST") or os.environ.get("AGENT_AVATAR_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("DESKMATE_PORT") or os.environ.get("AGENT_AVATAR_PORT", "17890")))
    parser.add_argument("--size", type=int, default=1, choices=[0, 1, 2], help="0=Small, 1=Medium, 2=Large")
    parser.add_argument("--no-top", action="store_true", help="Do not start Always-on-Top")
    parser.add_argument("--onboarding", action="store_true", help="Force open the Apple-style onboarding flow")
    parser.add_argument(
        "--start-dock",
        action="store_true",
        help="Start collapsed as the floating desktop launcher orb until the user clicks it",
    )
    parser.add_argument(
        "--watch-host",
        action="store_true",
        help="Run lightweight background host-app watcher that auto-opens DeskMate when Antigravity launches",
    )
    args = parser.parse_args()

    if args.watch_host:
        hw = _load_host_watcher_module()
        if hw and hasattr(hw, "run_watcher"):
            hw.run_watcher()
        return

    app = FloatingAvatarApp(
        host=args.host,
        port=args.port,
        size_idx=args.size,
        on_top=not args.no_top,
        force_onboarding=args.onboarding,
        start_dock=args.start_dock and not args.onboarding,
    )
    app.run()


if __name__ == "__main__":
    main()

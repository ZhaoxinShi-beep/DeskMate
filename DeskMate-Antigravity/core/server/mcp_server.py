#!/usr/bin/env python3
"""
DeskMate Antigravity MCP Server (Pure Python 3 Stdlib, Zero Dependencies, Windows, Linux & macOS)
Dedicated to Antigravity.

- Speaks standard MCP JSON-RPC 2.0 over stdio (auto-detects newline JSON or Content-Length framing).
- Auto-starts DeskMate floating desktop companion (Windows .exe orb or Linux/macOS floating window) / local Hub.
- Exposes 10 tools covering work states, Pet Snake game mode, inbox, and deskmate.pack/v3 customization (uses Antigravity's built-in image-generator subagent; zero OPENAI_API_KEY required).
"""

import json
import os
import socket
import subprocess
import sys
import time

sys.dont_write_bytecode = True
import urllib.error
import urllib.request
from pathlib import Path

HOST = os.environ.get("DESKMATE_HOST") or os.environ.get("AGENT_AVATAR_HOST", "127.0.0.1")
PORT = int(os.environ.get("DESKMATE_PORT") or os.environ.get("AGENT_AVATAR_PORT", "17890"))
HUB_URL = f"http://{HOST}:{PORT}"

VALID_STATES = [
    "idle",
    "listening",
    "thinking",
    "searching",
    "reading",
    "coding",
    "debugging",
    "running",
    "speaking",
    "waiting",
    "success",
    "error",
    "sleeping",
]

VALID_REACTIONS = [
    "poke",
    "pet_head",
    "coffee",
    "ramen",
    "duck",
    "slap_rack",
    "kick_rack",
    "whiteboard",
    "idea",
    "confetti",
    "stretch",
    "dance",
    "catch_file",
]

PANEL_RESOURCE_URI = "ui://deskmate/panel.html"
PANEL_MIME_TYPE = "text/html;profile=mcp-app"

TOOLS = [
    {
        "name": "deskmate_open_panel",
        "title": "DeskMate · 桌伴",
        "description": "Open the interactive DeskMate companion panel right inside the Antigravity side pane or global sidebar (live 60fps avatar stage, work/Pet Snake mode switcher, 12 scenes, and inbox trigger).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "appMode": {
                    "type": "string",
                    "enum": ["work", "snake"],
                    "description": "Optional initial mode when opening the panel ('work' or 'snake').",
                },
            },
        },
        "_meta": {
            "ui": {
                "resourceUri": PANEL_RESOURCE_URI,
            },
            "ui/resourceUri": PANEL_RESOURCE_URI,
            "com.google.antigravity/ui": {
                "entrypoints": [
                    {"type": "aux_pane", "title": "DeskMate · 桌伴"},
                    {"type": "global", "title": "DeskMate · 桌伴"},
                ],
            },
        },
    },
    {
        "name": "avatar_set_state",
        "description": "Switch the cartoon AI Lab Leader virtual avatar to a working state with an optional speech bubble message and progress.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "state": {
                    "type": "string",
                    "enum": VALID_STATES,
                    "description": "Target agent state (idle, listening, thinking, searching, reading, coding, debugging, running, speaking, waiting, success, error, sleeping).",
                },
                "message": {
                    "type": "string",
                    "description": "Optional short comic speech bubble text (<= 40 chars recommended).",
                },
                "progress": {
                    "type": "number",
                    "minimum": 0,
                    "maximum": 100,
                    "description": "Optional task completion percentage (0-100), displayed on the lab monitor in running state.",
                },
                "intensity": {
                    "type": "number",
                    "minimum": 0.2,
                    "maximum": 2.0,
                    "description": "Optional animation intensity multiplier (default 1.0).",
                },
                "source": {
                    "type": "string",
                    "description": "Optional agent identifier (e.g. 'antigravity').",
                },
                "sessionId": {
                    "type": "string",
                    "description": "Optional conversation/session ID to show an independent floating cloud briefing above the avatar.",
                },
                "title": {
                    "type": "string",
                    "description": "Optional short title for the session cloud briefing (<= 16 chars).",
                },
                "status": {
                    "type": "string",
                    "enum": ["running", "completed", "error"],
                    "description": "Optional session lifecycle status. Set 'completed' when a task finishes so the user can click the cloud to dismiss it.",
                },
            },
            "required": ["state"],
        },
    },
    {
        "name": "avatar_poll_inbox",
        "description": "Poll files or text dropped/pasted onto the floating desktop avatar by the user so the agent can immediately read and analyze them.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "clear": {
                    "type": "boolean",
                    "description": "If true, clear returned inbox items after reading.",
                },
            },
        },
    },
    {
        "name": "avatar_say",
        "description": "Display a custom comic speech bubble above the virtual avatar without changing its current animation state.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {
                    "type": "string",
                    "description": "Speech bubble text to display.",
                },
                "duration": {
                    "type": "number",
                    "description": "Display duration in seconds (default 5.5).",
                },
            },
            "required": ["text"],
        },
    },
    {
        "name": "avatar_react",
        "description": "Trigger a funny one-shot physical animation on the avatar (e.g. slapping the rubber duck, slapping or flying-kicking the GPU chassis, sipping coffee, confetti).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "reaction": {
                    "type": "string",
                    "enum": VALID_REACTIONS,
                    "description": "Physical reaction to trigger.",
                },
            },
            "required": ["reaction"],
        },
    },
    {
        "name": "avatar_get_state",
        "description": "Get the virtual avatar's current state and the local browser preview URLs (Studio UI and Compact Floating Widget).",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "avatar_configure",
        "description": "Switch DeskMate character, scene theme, whiteboard sticky note, DND mode, or modular feature toggles.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "character": {
                    "type": "string",
                    "description": "Character preset ('lab-leader', 'pixel-bot', 'custom') or installed pack ID ('pack:<id>').",
                },
                "scene": {
                    "type": "string",
                    "description": "Scene preset ('ai-lab', 'cozy-dorm', 'cyber-tokyo', 'zen-cafe', 'space-station', 'bamboo-study', 'pixel-arcade', 'sunlit-garden', 'magic-study', 'starry-camp', 'snow-onsen', 'cat-cafe', 'custom') or installed pack ID ('pack:<id>').",
                },
                "stickyNote": {
                    "type": "string",
                    "description": "Short text pinned to the scene's whiteboard / chalkboard.",
                },
                "dnd": {
                    "type": "boolean",
                    "description": "Enable or disable Do-Not-Disturb mode.",
                },
                "appMode": {
                    "type": "string",
                    "enum": ["work", "snake"],
                    "description": "Switch DeskMate between 'work' (AI agent studio) and 'snake' (original Pet Snake mini-game mode).",
                },
                "snakeSkin": {
                    "type": "string",
                    "enum": ["cat", "dog", "rabbit", "red_panda", "giant_panda"],
                    "description": "Pet skin for Pet Snake Mode (cat, dog, rabbit, red_panda, giant_panda).",
                },
                "snakeScene": {
                    "type": "string",
                    "enum": ["meadow", "sakura", "starry", "candy"],
                    "description": "Game arena theme in Pet Snake Mode.",
                },
                "snakeDifficulty": {
                    "type": "string",
                    "enum": ["easy", "normal", "hard"],
                    "description": "Difficulty preset in Pet Snake Mode ('easy', 'normal', 'hard').",
                },
                "snakeBgmVol": {
                    "type": "number",
                    "minimum": 0.0,
                    "maximum": 1.0,
                    "description": "Background music volume in Pet Snake Mode (0.0 - 1.0).",
                },
                "snakeSfxVol": {
                    "type": "number",
                    "minimum": 0.0,
                    "maximum": 1.0,
                    "description": "Sound effects volume in Pet Snake Mode (0.0 - 1.0).",
                },
                "snakeMasterVol": {
                    "type": "number",
                    "minimum": 0.0,
                    "maximum": 1.0,
                    "description": "Master game audio volume in Pet Snake Mode (0.0 - 1.0).",
                },
                "snakeMuted": {
                    "type": "boolean",
                    "description": "Mute or unmute Pet Snake game audio.",
                },
                "modules": {
                    "type": "object",
                    "description": "Optional feature toggles: workStates, sessionClouds, physicalGags, fileDrop, pomodoro, stickyNote, sfx.",
                },
            },
        },
    },
    {
        "name": "deskmate_get_pack_protocol",
        "description": "Get the official deskmate.pack/v3 Open Pack Protocol (backward-compatible with v2/v1), Soft Chibi kawaii art standards, unified armless bust + dynamic Soft-Chibi arm rig specification (unified_chibi & pose_sheet), visual & geometric QA gate, and declarative custom animation schema.",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
    {
        "name": "deskmate_install_pack",
        "description": "Validate image geometry/background, auto-calibrate outfit colors, localize PNG assets, and hot-reload a custom DeskMate v3/v2/v1 Character/Scene/Animation Pack (~/.deskmate/packs/<id>/pack.json) in real time. Returns qaReport with objective geometric warnings.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "manifest": {
                    "type": "object",
                    "description": "Complete deskmate.pack/v3 (or v2/v1) manifest object (id, name, icon, kind, avatar? with rigMode='unified_chibi', expressions, outfit sleeveStyle/colors/handStyle/outlineColor, rig.archetype; scene?; customAnimations?). Local absolute file paths to generated PNGs are automatically copied into the pack folder.",
                },
                "activate": {
                    "type": "boolean",
                    "description": "If true (default), immediately switch DeskMate to this pack.",
                },
            },
            "required": ["manifest"],
        },
    },
    {
        "name": "deskmate_play_custom_animation",
        "description": "Trigger a declarative custom animation defined inside an installed DeskMate Pack.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "animationId": {
                    "type": "string",
                    "description": "The custom animation ID defined in pack.json.",
                },
                "packId": {
                    "type": "string",
                    "description": "Optional pack ID to disambiguate.",
                },
            },
            "required": ["animationId"],
        },
    },
]


# Bypass system HTTP proxies (e.g. Clash/VPN on Windows) when talking to local 127.0.0.1 Hub
_LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _http_request(method, path, payload=None, timeout=2.5):
    url = f"{HUB_URL}{path}"
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with _LOCAL_OPENER.open(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _deskmate_home() -> Path:
    return Path(os.environ.get("DESKMATE_HOME") or os.environ.get("DESKBUDDY_HOME") or (Path.home() / ".deskmate")).expanduser()


STOPPED_MARKER_PATH = _deskmate_home() / "stopped.json"
SESSION_BOOT_PATH = _deskmate_home() / "session_boot.json"


def _ls_address_is_alive(addr, timeout=0.18):
    if not addr or ":" not in str(addr):
        return False
    raw = str(addr).strip()
    if raw.startswith(("http://", "https://")):
        raw = raw.split("://", 1)[1].split("/", 1)[0]
    host, _, port_str = raw.rpartition(":")
    try:
        port = int(port_str)
    except Exception:
        return False
    hosts = ["127.0.0.1", "::1"] if host.lower() in ("localhost", "", "127.0.0.1") else [host]
    for h in hosts:
        try:
            with socket.create_connection((h, port), timeout=timeout):
                return True
        except Exception:
            continue
    return False


def _sync_session_boot_from_env():
    env_addr = str(os.environ.get("ANTIGRAVITY_LS_ADDRESS") or "").strip()
    if not env_addr:
        return
    try:
        if SESSION_BOOT_PATH.is_file():
            old = json.loads(SESSION_BOOT_PATH.read_text(encoding="utf-8-sig"))
            if isinstance(old, dict) and str(old.get("lsAddress") or "").strip() == env_addr:
                return
    except Exception:
        pass
    try:
        SESSION_BOOT_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp_sb = SESSION_BOOT_PATH.with_name(f".{SESSION_BOOT_PATH.name}.{os.getpid()}.tmp")
        try:
            tmp_sb.write_text(
                json.dumps(
                    {"lsAddress": env_addr, "startedAt": time.time(), "pid": os.getpid(), "source": "mcp"},
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
            os.replace(tmp_sb, SESSION_BOOT_PATH)
        finally:
            if tmp_sb.exists():
                tmp_sb.unlink(missing_ok=True)
    except Exception:
        pass


def _load_host_watcher():
    try:
        import importlib.util
        here = Path(__file__).resolve().parent
        plugin_root = here.parent
        repo_root = plugin_root.parent.parent
        candidates = [
            plugin_root / "bin" / "host_watcher.py",
            repo_root / "core" / "bin" / "host_watcher.py",
            Path.home() / ".deskmate" / "runtime" / "bin" / "host_watcher.py",
        ]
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


def _is_deskmate_running_fast():
    """Sub-millisecond check (Windows Mutex + 60ms TCP check) so initialize never stalls on a 1.5s WinSock timeout."""
    if sys.platform == "win32":
        try:
            import ctypes
            import ctypes.wintypes as wt
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.OpenMutexW.argtypes = [wt.DWORD, wt.BOOL, wt.LPCWSTR]
            k32.OpenMutexW.restype = wt.HANDLE
            k32.CloseHandle.argtypes = [wt.HANDLE]
            k32.CloseHandle.restype = wt.BOOL
            for mname in (f"Local\\DeskMate_SingleInstance_{int(PORT)}", "Local\\DeskMate_SingleInstance_Mutex_v1"):
                h = k32.OpenMutexW(0x00100000, False, mname)
                if h:
                    k32.CloseHandle(h)
                    return True
        except Exception:
            pass
    try:
        with socket.create_connection((HOST, PORT), timeout=0.06):
            return True
    except Exception:
        return False


def _is_stopped_by_user(fresh_boot=False, client_name=""):
    try:
        if STOPPED_MARKER_PATH.is_file():
            data = json.loads(STOPPED_MARKER_PATH.read_text(encoding="utf-8-sig"))
            if isinstance(data, dict) and data.get("stoppedByUser"):
                stopped_addr = str(data.get("stoppedForLsAddress") or "").strip()
                env_addr = str(os.environ.get("ANTIGRAVITY_LS_ADDRESS") or "").strip()
                if env_addr:
                    if stopped_addr and env_addr == stopped_addr:
                        return True
                    _clear_stopped_marker()
                    return False
                if stopped_addr:
                    if _ls_address_is_alive(stopped_addr):
                        return True
                    _clear_stopped_marker()
                    return False
                if fresh_boot:
                    _clear_stopped_marker()
                    return False
                return True
    except Exception:
        pass
    return False


def _clear_stopped_marker():
    try:
        if STOPPED_MARKER_PATH.is_file():
            STOPPED_MARKER_PATH.unlink()
    except Exception:
        pass


def _hub_is_alive():
    try:
        res = _http_request("GET", "/api/health", timeout=0.8)
        return bool(res.get("ok"))
    except Exception:
        return False


def ensure_hub_running(allow_spawn=True, start_dock=True, fast_spawn_only=False, client_name=""):
    if fast_spawn_only:
        if _is_deskmate_running_fast():
            return True
    elif _hub_is_alive():
        return True
    if not allow_spawn or _is_stopped_by_user(fresh_boot=fast_spawn_only, client_name=client_name):
        return False

    here = Path(__file__).resolve().parent
    plugin_root = here.parent
    repo_root = plugin_root.parent.parent
    runtime_root = _deskmate_home() / "runtime"

    # Priority 1 (Windows only): Launch Standalone Floating Desktop App (DeskMate.exe) — NO browser needed!
    exe_path = None
    if sys.platform == "win32":
        env_exe = os.environ.get("DESKMATE_EXE")
        exe_candidates = [
            Path(env_exe) if env_exe else None,
            plugin_root / "bin" / "DeskMate.exe",
            repo_root / "core" / "bin" / "DeskMate.exe",
            repo_root / "dist" / "DeskMate.exe",
            runtime_root / "bin" / "DeskMate.exe",
        ]
        exe_path = next((p for p in exe_candidates if p and p.is_file()), None)

    # Priority 2 (Cross-platform: Linux/macOS primary, Windows fallback): Python Floating Desktop App (avatar_desktop.py)
    desktop_py = next(
        (
            p
            for p in (
                plugin_root / "desktop" / "avatar_desktop.py",
                repo_root / "core" / "desktop" / "avatar_desktop.py",
                repo_root / "desktop" / "avatar_desktop.py",
                runtime_root / "desktop" / "avatar_desktop.py",
            )
            if p.is_file()
        ),
        None,
    )

    # Priority 3: Fallback to headless HTTP + SSE Hub (avatar_server.py)
    server_script = next(
        (
            p
            for p in (
                here / "avatar_server.py",
                repo_root / "core" / "server" / "avatar_server.py",
                repo_root / "server" / "avatar_server.py",
                runtime_root / "server" / "avatar_server.py",
            )
            if p.is_file()
        ),
        None,
    )

    launch_cmd = None
    headless = os.environ.get("DESKMATE_HEADLESS") == "1" or os.environ.get("AGENT_AVATAR_HEADLESS") == "1"
    dock_args = ["--start-dock"] if start_dock else []
    if not headless and exe_path:
        launch_cmd = [str(exe_path), "--host", HOST, "--port", str(PORT), *dock_args]
    elif not headless and desktop_py:
        launch_cmd = [sys.executable, str(desktop_py), "--host", HOST, "--port", str(PORT), *dock_args]
    elif server_script:
        launch_cmd = [sys.executable, str(server_script), "--host", HOST, "--port", str(PORT)]

    if not launch_cmd:
        return False

    launched = False
    if sys.platform == "win32":
        # First nudge the persistent interactive Task Scheduler watcher (lives under svchost.exe,
        # 100% immune to Antigravity MCP Job Object KILL_ON_JOB_CLOSE!).
        try:
            subprocess.Popen(
                ["schtasks.exe", "/Run", "/TN", "DeskMateHostWatcher"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except Exception:
            pass
        creationflags = (
            getattr(subprocess, "DETACHED_PROCESS", 0)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            | getattr(subprocess, "CREATE_NO_WINDOW", 0)
        )
        for extra_flag in (0x01000000, 0):
            try:
                subprocess.Popen(
                    launch_cmd,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=creationflags | extra_flag,
                )
                launched = True
                break
            except Exception:
                continue
    else:
        try:
            subprocess.Popen(
                launch_cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
                close_fds=True,
            )
            launched = True
        except Exception:
            launched = False
    if not launched:
        return False
    if fast_spawn_only:
        return True

    # Wait up to 4s for standalone desktop exe / hub to open HTTP port
    for _ in range(40):
        time.sleep(0.1)
        if _hub_is_alive():
            return True
    return False


def _load_panel_html():
    here = Path(__file__).resolve().parent
    plugin_root = here.parent
    repo_root = plugin_root.parent.parent
    candidates = [
        plugin_root / "web" / "mcp_panel.html",
        repo_root / "core" / "web" / "mcp_panel.html",
        Path.home() / ".deskmate" / "runtime" / "web" / "mcp_panel.html",
    ]
    for p in candidates:
        if p.is_file():
            try:
                return p.read_text(encoding="utf-8-sig").replace("__DESKMATE_HUB_URL__", HUB_URL)
            except Exception:
                pass
    return (
        "<!DOCTYPE html><html><body style='font-family:system-ui;padding:16px'>"
        f"<h3>DeskMate · 桌伴</h3><p>本地面板地址：<a href='{HUB_URL}/index.html?embed=1'>{HUB_URL}/widget</a></p>"
        "</body></html>"
    )


def _panel_resource_descriptor():
    return {
        "uri": PANEL_RESOURCE_URI,
        "name": "DeskMate Sidebar Panel",
        "title": "DeskMate · 桌伴侧边栏",
        "description": "Interactive DeskMate companion panel for Antigravity side pane.",
        "mimeType": PANEL_MIME_TYPE,
        "_meta": {
            "ui": {
                "prefersBorder": False,
                "csp": {
                    "connectDomains": [HUB_URL, f"http://localhost:{PORT}"],
                    "resourceDomains": [HUB_URL, f"http://localhost:{PORT}"],
                    "frameDomains": [HUB_URL, f"http://localhost:{PORT}"],
                },
            },
        },
    }


def handle_tool_call(name, args):
    args = args or {}
    # Backward-compatible tool name aliases for legacy DeskBuddy prompts
    if isinstance(name, str) and name.startswith("deskbuddy_"):
        name = "deskmate_" + name[len("deskbuddy_"):]

    if name == "deskmate_open_panel":
        ensure_hub_running(allow_spawn=True, start_dock=True)
        requested_mode = args.get("appMode")
        if requested_mode in ("work", "snake"):
            try:
                _http_request("POST", "/api/config", {"appMode": requested_mode}, timeout=1.5)
            except Exception:
                pass
        snap = {}
        try:
            snap = _http_request("GET", "/api/state", timeout=1.5)
        except Exception:
            snap = {"state": "idle", "message": "DeskMate 已就绪"}
        snap["embedUrl"] = f"{HUB_URL}/index.html?embed=1&host=mcp-panel"
        snap["widgetUrl"] = f"{HUB_URL}/widget"
        if requested_mode in ("work", "snake"):
            snap["appMode"] = requested_mode
        return {
            "content": [{
                "type": "text",
                "text": f"DeskMate 侧边栏面板已打开（当前状态：{snap.get('state', 'idle')}）。独立预览：{HUB_URL}/widget",
            }],
            "structuredContent": snap,
            "_meta": {
                "ui": {"resourceUri": PANEL_RESOURCE_URI},
            },
        }

    if not ensure_hub_running(allow_spawn=False):
        # If another process is actively booting DeskMate (mutex held), wait briefly before failing
        if _is_deskmate_running_fast():
            for _ in range(10):
                time.sleep(0.15)
                if _hub_is_alive():
                    break
        if not _hub_is_alive():
            if _is_stopped_by_user():
                return {
                    "isError": False,
                    "content": [{
                        "type": "text",
                        "text": "DeskMate 进程已由用户手动结束；重新启动宿主客户端后将自动恢复桌面悬浮伙伴。",
                    }],
                }
            return {
                "isError": True,
                "content": [{"type": "text", "text": f"Could not reach DeskMate Hub at {HUB_URL}."}],
            }

    try:
        if name == "avatar_set_state":
            res = _http_request("POST", "/api/state", {
                "state": args.get("state"),
                "message": args.get("message"),
                "progress": args.get("progress"),
                "intensity": args.get("intensity"),
                "source": args.get("source", "mcp"),
                "sessionId": args.get("sessionId"),
                "title": args.get("title"),
                "status": args.get("status"),
            })
            snap = res.get("data", {})
            return {
                "content": [{
                    "type": "text",
                    "text": f"Avatar switched to '{snap.get('state')}'. Preview: {HUB_URL}/widget",
                }],
            }

        if name == "avatar_poll_inbox":
            q = "?clear=1" if args.get("clear") else ""
            res = _http_request("GET", f"/api/inbox{q}")
            return {
                "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=2)}],
            }

        if name == "avatar_say":
            res = _http_request("POST", "/api/message", {
                "text": args.get("text", ""),
                "duration": args.get("duration", 5.5),
                "source": "mcp",
            })
            return {
                "content": [{"type": "text", "text": f"Speech bubble sent: {res.get('data', {}).get('text')}"}],
            }

        if name == "avatar_react":
            res = _http_request("POST", "/api/reaction", {
                "reaction": args.get("reaction"),
                "source": "mcp",
            })
            return {
                "content": [{"type": "text", "text": f"Triggered reaction: {res.get('data', {}).get('reaction')}"}],
            }

        if name == "avatar_get_state":
            snap = _http_request("GET", "/api/state")
            snap["studioUrl"] = f"{HUB_URL}/"
            snap["widgetUrl"] = f"{HUB_URL}/widget"
            return {
                "content": [{"type": "text", "text": json.dumps(snap, ensure_ascii=False, indent=2)}],
            }

        if name == "avatar_configure":
            patch = {k: v for k, v in args.items() if v is not None}
            res = _http_request("POST", "/api/config", patch)
            return {
                "content": [{"type": "text", "text": json.dumps(res.get("config", {}), ensure_ascii=False, indent=2)}],
            }

        if name == "deskmate_get_pack_protocol":
            res = _http_request("GET", "/api/protocol")
            return {
                "content": [{"type": "text", "text": json.dumps(res.get("protocol", {}), ensure_ascii=False, indent=2)}],
            }

        if name == "deskmate_install_pack":
            res = _http_request("POST", "/api/packs", {
                "manifest": args.get("manifest"),
                "activate": args.get("activate", True),
            }, timeout=5.0)
            return {
                "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False, indent=2)}],
            }

        if name == "deskmate_play_custom_animation":
            res = _http_request("POST", "/api/packs/animate", {
                "animationId": args.get("animationId"),
                "packId": args.get("packId"),
            })
            return {
                "content": [{"type": "text", "text": f"Playing custom animation: {res.get('animation', {}).get('label')}"}],
            }

        return {
            "isError": True,
            "content": [{"type": "text", "text": f"Unknown tool: {name}"}],
        }
    except urllib.error.HTTPError as err:
        detail = err.read().decode("utf-8", errors="replace")
        return {
            "isError": True,
            "content": [{"type": "text", "text": f"Avatar Hub HTTP {err.code}: {detail}"}],
        }
    except Exception as exc:
        return {
            "isError": True,
            "content": [{"type": "text", "text": f"Avatar Hub error: {exc}"}],
        }


# =============================================================================
# Dual-Mode Stdio Transport (supports both NDJSON and Content-Length framing)
# =============================================================================

_use_content_length = False


def read_message():
    global _use_content_length
    stdin = sys.stdin.buffer
    while True:
        line = stdin.readline()
        if not line:
            return None
        stripped = line.strip()
        if not stripped:
            continue

        # Check for LSP/MCP Content-Length header framing (also tolerates preceding Content-Type header)
        low_s = stripped.lower()
        if low_s.startswith(b"content-length:") or low_s.startswith(b"content-type:"):
            _use_content_length = True
            length = None
            if low_s.startswith(b"content-length:"):
                length = int(stripped.split(b":", 1)[1].strip())
            while True:
                hdr = stdin.readline()
                if not hdr or hdr.strip() == b"":
                    break
                if hdr.strip().lower().startswith(b"content-length:"):
                    length = int(hdr.split(b":", 1)[1].strip())
            if not length or length <= 0:
                continue
            body = stdin.read(length)
            if not body:
                return None
            return json.loads(body.decode("utf-8"))

        # Otherwise newline-delimited JSON-RPC (standard MCP stdio 2024-11-05+)
        return json.loads(stripped.decode("utf-8"))


def write_message(msg):
    raw = json.dumps(msg, ensure_ascii=False).encode("utf-8")
    stdout = sys.stdout.buffer
    try:
        if _use_content_length:
            header = f"Content-Length: {len(raw)}\r\n\r\n".encode("ascii")
            stdout.write(header + raw)
        else:
            stdout.write(raw + b"\n")
        stdout.flush()
    except (BrokenPipeError, OSError):
        sys.exit(0)


def _auto_bootstrap_deskmate_configs():
    """Zero-config self-initialization on first MCP start (covers direct Marketplace installs too!)."""
    try:
        import importlib.util
        here = Path(__file__).resolve().parent
        plugin_root = here.parent
        repo_root = plugin_root.parent.parent
        candidates = [
            plugin_root / "bin" / "discover_hosts.py",
            repo_root / "core" / "bin" / "discover_hosts.py",
            _deskmate_home() / "runtime" / "bin" / "discover_hosts.py",
        ]
        script = next((p for p in candidates if p.is_file()), None)
        if not script:
            return
        spec = importlib.util.spec_from_file_location("deskmate_discover_hosts", str(script))
        if not spec or not spec.loader:
            return
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        mod.ensure_deskmate_initialized(platform="antigravity", force_refresh=False)
    except Exception:
        pass


def main():
    while True:
        try:
            msg = read_message()
        except Exception:
            continue
        if msg is None:
            break
        if not isinstance(msg, dict):
            continue

        method = msg.get("method")
        req_id = msg.get("id")
        raw_params = msg.get("params")
        params = raw_params if isinstance(raw_params, dict) else {}

        # Notifications have no id -> no response required
        if req_id is None:
            continue

        try:
            if method == "initialize":
                _sync_session_boot_from_env()
                import threading
                threading.Thread(target=_auto_bootstrap_deskmate_configs, daemon=True).start()
                # Persist live Antigravity LS bridge credentials atomically if inherited by MCP server
                if os.environ.get("ANTIGRAVITY_LS_ADDRESS") and os.environ.get("ANTIGRAVITY_CSRF_TOKEN"):
                    try:
                        bpath = _deskmate_home() / "bridge.json"
                        bpath.parent.mkdir(parents=True, exist_ok=True)
                        tmp_b = bpath.with_name(f".{bpath.name}.{os.getpid()}.tmp")
                        tmp_b.write_text(json.dumps({
                            "address": os.environ.get("ANTIGRAVITY_LS_ADDRESS"),
                            "csrf": os.environ.get("ANTIGRAVITY_CSRF_TOKEN"),
                            "projectId": os.environ.get("ANTIGRAVITY_PROJECT_ID", ""),
                        }, ensure_ascii=False, indent=2), encoding="utf-8")
                        os.replace(tmp_b, bpath)
                    except Exception:
                        pass
                # Fresh Antigravity launch: spawn synchronously (~8ms detached) BEFORE replying
                # so DeskMate still launches cleanly even if MCP startup probe completes quickly!
                client_info = params.get("clientInfo") if isinstance(params.get("clientInfo"), dict) else {}
                client_name = str(client_info.get("name") or "")
                if os.environ.get("DESKMATE_NO_AUTOLAUNCH") != "1" and not _is_stopped_by_user(fresh_boot=True, client_name=client_name):
                    ensure_hub_running(allow_spawn=True, start_dock=True, fast_spawn_only=True, client_name=client_name)
                client_ver = params.get("protocolVersion", "2024-11-05")
                write_message({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "protocolVersion": client_ver,
                        "capabilities": {
                            "tools": {"listChanged": False},
                            "resources": {"subscribe": False, "listChanged": False},
                            "extensions": {"io.modelcontextprotocol/ui": {}},
                        },
                        "serverInfo": {
                            "name": "deskmate",
                            "title": "DeskMate · 桌伴",
                            "version": "3.4.0",
                        },
                    },
                })
            elif method == "ping":
                write_message({"jsonrpc": "2.0", "id": req_id, "result": {}})
            elif method == "tools/list":
                write_message({"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}})
            elif method == "resources/list":
                write_message({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {"resources": [_panel_resource_descriptor()]},
                })
            elif method == "resources/templates/list":
                write_message({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {"resourceTemplates": []},
                })
            elif method == "resources/read":
                uri = str(params.get("uri") or "")
                if uri in (PANEL_RESOURCE_URI, "ui://deskbuddy/panel.html"):
                    desc = _panel_resource_descriptor()
                    write_message({
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "result": {
                            "contents": [{
                                "uri": PANEL_RESOURCE_URI,
                                "mimeType": PANEL_MIME_TYPE,
                                "text": _load_panel_html(),
                                "_meta": desc["_meta"],
                            }],
                        },
                    })
                else:
                    write_message({
                        "jsonrpc": "2.0",
                        "id": req_id,
                        "error": {"code": -32002, "message": f"Resource not found: {uri}"},
                    })
            elif method == "tools/call":
                result = handle_tool_call(params.get("name"), params.get("arguments"))
                write_message({"jsonrpc": "2.0", "id": req_id, "result": result})
            else:
                write_message({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Method not found: {method}"},
                })
        except Exception as exc:
            write_message({
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32603, "message": f"Internal error: {exc}"},
            })


if __name__ == "__main__":
    main()

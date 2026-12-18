#!/usr/bin/env python3
"""
DeskMate (桌伴) Antigravity Preflight, Host Detection & Installation Doctor.
Zero third-party dependencies — Python 3.8+ standard library only.

Usage:
  python doctor.py [--platform auto|antigravity] [--json] [--live] [--require-live]
  python doctor.py --detect-platforms
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

IS_WIN = sys.platform == "win32"
IS_LINUX = sys.platform.startswith("linux")
IS_MAC = sys.platform == "darwin"

BIN_DIR = Path(__file__).resolve().parent
if str(BIN_DIR) not in sys.path:
    sys.path.insert(0, str(BIN_DIR))

try:
    import discover_hosts  # type: ignore
except Exception:
    discover_hosts = None


def _deskmate_home() -> Path:
    return Path(os.environ.get("DESKMATE_HOME") or (Path.home() / ".deskmate")).expanduser()


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def _resolve_command_exists(cmd: str) -> bool:
    if not cmd or not isinstance(cmd, str):
        return False
    c = cmd.strip().strip('"').strip("'")
    if not c:
        return False
    p = Path(c).expanduser()
    if p.is_file():
        return True
    found = shutil.which(c)
    if found:
        if IS_WIN and "windowsapps" in found.lower():
            return False
        return True
    return False


def detect_host_platforms(host_info: dict = None):
    """Return ['antigravity'] when Antigravity is detected on this machine."""
    if host_info is None:
        host_info = discover_hosts.discover_all_hosts() if discover_hosts else {}
    agy = host_info.get("antigravity") or {}
    agy_cfg = Path(agy.get("configDir") or (Path.home() / ".gemini" / "config"))
    agy_brain_exists = any(Path(b).parent.is_dir() for b in (agy.get("brainDirs") or []) if b)
    if (
        agy.get("appExe")
        or agy.get("agentapiBinary")
        or agy.get("agyBinary")
        or agy.get("installDirs")
        or agy_cfg.is_dir()
        or agy_brain_exists
        or os.environ.get("ANTIGRAVITY_CONFIG_DIR")
        or os.environ.get("GEMINI_CONFIG_DIR")
    ):
        return ["antigravity"]
    return []


def _resolve_paths(host_info: dict):
    dm_home = _deskmate_home()
    cached = {}
    paths_file = dm_home / "paths.json"
    if paths_file.is_file():
        try:
            d = _read_json(paths_file)
            if isinstance(d, dict):
                cached = d
        except Exception:
            pass

    agy_cfg_env = os.environ.get("ANTIGRAVITY_CONFIG_DIR") or os.environ.get("GEMINI_CONFIG_DIR")
    if agy_cfg_env:
        agy_plugin_dir = Path(agy_cfg_env).expanduser() / "plugins" / "deskmate"
    else:
        agy_plugin_dir = Path(
            ((cached.get("antigravity") or {}).get("pluginDir"))
            or ((host_info.get("antigravity") or {}).get("pluginDir"))
            or (Path.home() / ".gemini" / "config" / "plugins" / "deskmate")
        ).expanduser()

    return {
        "deskmateHome": dm_home,
        "agyPluginDir": agy_plugin_dir,
    }


def detect_installed_platforms(paths: dict):
    if (paths["agyPluginDir"] / "plugin.json").is_file():
        return ["antigravity"]
    return []


def _run_mcp_smoke_test(python_exe: str, mcp_server_py: Path, timeout_sec: float = 5.0):
    """Spawn mcp_server.py over stdio and verify initialize + tools/list returns all 10 tools."""
    if not mcp_server_py.is_file():
        return False, f"mcp_server.py not found: {mcp_server_py}"
    if not _resolve_command_exists(python_exe):
        return False, f"Python executable not found: {python_exe}"

    def _frame(obj: dict) -> bytes:
        body = json.dumps(obj, ensure_ascii=True).encode("utf-8")
        return f"Content-Length: {len(body)}\r\n\r\n".encode("ascii") + body

    payload = (
        _frame({
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "deskmate-doctor", "version": "3.4"},
            },
        })
        + _frame({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
        + _frame({"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}})
    )

    env = os.environ.copy()
    env["DESKMATE_NO_AUTOLAUNCH"] = "1"
    env["DESKMATE_NO_AUTOSTART"] = "1"
    env["PYTHONUTF8"] = "1"

    kwargs = {"stdin": subprocess.PIPE, "stdout": subprocess.PIPE, "stderr": subprocess.PIPE, "env": env}
    if IS_WIN:
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)

    proc = None
    try:
        proc = subprocess.Popen([python_exe, "-B", str(mcp_server_py)], **kwargs)
        stdout, stderr = proc.communicate(input=payload, timeout=timeout_sec)
    except subprocess.TimeoutExpired:
        if proc:
            try:
                proc.kill()
                proc.communicate(timeout=1.5)
            except Exception:
                pass
        return False, f"MCP stdio handshake timed out after {timeout_sec:.0f}s"
    except Exception as e:
        return False, f"Failed to spawn MCP server: {e}"

    messages = []
    pos = 0
    raw = stdout or b""
    while pos < len(raw):
        sep = raw.find(b"\r\n\r\n", pos)
        sep_len = 4
        if sep < 0:
            sep = raw.find(b"\n\n", pos)
            sep_len = 2
        if sep < 0:
            break
        header_block = raw[pos:sep].decode("ascii", errors="ignore")
        m_len = re.search(r"content-length\s*:\s*(\d+)", header_block, flags=re.I)
        if not m_len:
            break
        body_len = int(m_len.group(1))
        body_start = sep + sep_len
        body_end = body_start + body_len
        if body_end > len(raw):
            break
        try:
            messages.append(json.loads(raw[body_start:body_end].decode("utf-8")))
        except Exception:
            pass
        pos = body_end

    init_ok = False
    tools_count = -1
    for msg in messages:
        if not isinstance(msg, dict):
            continue
        if msg.get("id") == 1 and isinstance(msg.get("result"), dict):
            init_ok = bool(msg["result"].get("serverInfo"))
        elif msg.get("id") == 2 and isinstance(msg.get("result"), dict):
            tools = msg["result"].get("tools")
            if isinstance(tools, list):
                tools_count = len(tools)

    if not init_ok:
        err_snip = (stderr or b"").decode("utf-8", errors="ignore").strip()[:200]
        return False, f"MCP initialize response missing ({err_snip or 'no valid JSON-RPC output'})"
    if tools_count < 10:
        return False, f"Expected 10 MCP tools, got {tools_count}"
    return True, f"MCP stdio handshake OK ({tools_count} tools ready via {Path(python_exe).name})"


def _probe_live_hub(port: int = 17890, timeout_sec: float = 0.7):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"http://127.0.0.1:{port}/api/health", timeout=timeout_sec) as resp:
            if resp.status == 200:
                data = json.loads(resp.read().decode("utf-8", errors="ignore"))
                if isinstance(data, dict) and data.get("ok"):
                    return True, data
    except Exception:
        pass
    return False, None


def run_doctor(live=False, require_live=False, skip_mcp_smoke=False):
    checks = []

    def add(check_id, status, message, hint=None):
        entry = {"id": check_id, "status": status, "message": message}
        if hint:
            entry["hint"] = hint
        checks.append(entry)

    # 1. Python environment
    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
    if sys.version_info >= (3, 8):
        if IS_WIN and "windowsapps" in str(sys.executable).lower():
            add("env.python", "warn", f"Running from WindowsApps Python ({sys.executable})", "Prefer a standard Python 3.8+ install.")
        else:
            add("env.python", "pass", f"Python {py_ver} ({sys.executable})")
    else:
        add("env.python", "fail", f"Python {py_ver} is below required 3.8+", "Install Python 3.8+ from https://www.python.org/downloads/")

    # 2. Discover Antigravity host & paths
    host_info = discover_hosts.discover_all_hosts() if discover_hosts else {}
    paths = _resolve_paths(host_info)
    detected_hosts = detect_host_platforms(host_info)
    installed_platforms = detect_installed_platforms(paths)

    # 3. Shared DeskMate home & config
    dm_home = paths["deskmateHome"]
    if not dm_home.is_dir():
        add("core.home", "fail", f"DeskMate home directory missing: {dm_home}", "Run install.ps1 / install.sh first.")
    else:
        add("core.home", "pass", f"DeskMate home ready: {dm_home}")
        if (dm_home / ".installing").exists():
            add("core.lock", "warn", "Stale .installing sentinel exists in ~/.deskmate", "Delete ~/.deskmate/.installing if no installer is running.")
        cfg_file = Path(os.environ.get("DESKMATE_CONFIG") or (dm_home / "config.json"))
        if cfg_file.is_file():
            try:
                cfg = _read_json(cfg_file)
                if isinstance(cfg, dict):
                    add("core.config", "pass", f"config.json valid (mode={cfg.get('appMode', 'work')}, unifiedCustomArms={cfg.get('unifiedCustomArms', True)})")
                else:
                    add("core.config", "fail", "config.json root is not a JSON object", f"Backup and recreate {cfg_file} via discover_hosts.py --init")
            except Exception as e:
                add("core.config", "fail", f"config.json invalid JSON: {e}", f"Fix or remove corrupted {cfg_file}")
        else:
            add("core.config", "fail", f"config.json missing: {cfg_file}", "Run discover_hosts.py --init")

    # 4. GUI readiness
    exe_cands = [
        paths["agyPluginDir"] / "bin" / "DeskMate.exe",
        BIN_DIR / "DeskMate.exe",
    ]
    found_exe = next((p for p in exe_cands if p.is_file()), None)
    if IS_WIN:
        if found_exe:
            add("env.gui", "pass", f"Windows native desktop client ready: {found_exe}")
        else:
            add("env.gui", "warn", "DeskMate.exe not found; will fall back to Python pywebview / Edge --app mode")
    else:
        has_webview = False
        try:
            import webview  # noqa: F401
            has_webview = True
        except Exception:
            pass
        browser = next((shutil.which(b) for b in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge", "brave-browser") if shutil.which(b)), None)
        if has_webview:
            add("env.gui", "pass", "Native pywebview desktop GUI engine available")
        elif browser:
            add("env.gui", "pass", f"Zero-dependency browser --app floating window ready ({Path(browser).name})")
        elif IS_MAC:
            add("env.gui", "pass", "macOS desktop window fallback available (install pywebview or Chrome for frameless window)")
        else:
            add("env.gui", "warn", "Neither pywebview nor Chromium/Chrome found; browser UI available at http://127.0.0.1:17890/widget")

    # 5. Antigravity plugin checks
    mcp_probe_target = None
    pdir = paths["agyPluginDir"]
    req_files = [
        "plugin.json",
        "mcp_config.json",
        "hooks.json",
        "sidecars/bridge/sidecar.json",
        "sidecars/bridge/sidecar_bridge.py",
        "rules/AGENTS.md",
        "skills/deskmate/SKILL.md",
        "server/mcp_server.py",
        "server/avatar_server.py",
        "bin/report_state.py",
        "bin/host_watcher.py",
    ]
    missing = [r for r in req_files if not (pdir / r).is_file()]
    if missing:
        add("antigravity.files", "fail", f"Missing Antigravity plugin files in {pdir}: {', '.join(missing[:5])}", "Run install.ps1 (or ./install.sh)")
    else:
        add("antigravity.files", "pass", f"All core Antigravity plugin files present in {pdir}")

    mcp_cfg = pdir / "mcp_config.json"
    if mcp_cfg.is_file():
        try:
            d = _read_json(mcp_cfg)
            srv = (d.get("mcpServers") or {}).get("deskmate") or {}
            cmd = str(srv.get("command") or "")
            if _resolve_command_exists(cmd):
                add("antigravity.mcp", "pass", f"mcp_config.json valid (command={cmd})")
                if (pdir / "server" / "mcp_server.py").is_file():
                    mcp_probe_target = (cmd, pdir / "server" / "mcp_server.py")
            else:
                add("antigravity.mcp", "fail", f"mcp_config.json Python command not executable: {cmd!r}", "Re-run Antigravity installer to bind verified Python path.")
        except Exception as e:
            add("antigravity.mcp", "fail", f"mcp_config.json parse error: {e}")

    hooks_cfg = pdir / "hooks.json"
    if hooks_cfg.is_file():
        try:
            h = _read_json(hooks_cfg)
            dm_h = h.get("deskmate") if isinstance(h, dict) else None
            expected_ev = ("SessionStart", "PreInvocation", "PreToolUse", "PostToolUse", "PostInvocation", "Stop")
            present_ev = [ev for ev in expected_ev if isinstance(dm_h, dict) and ev in dm_h]
            if len(present_ev) == len(expected_ev):
                add("antigravity.hooks", "pass", f"hooks.json valid ({len(present_ev)}/6 lifecycle events)")
            else:
                add("antigravity.hooks", "fail", f"hooks.json missing events: {', '.join(set(expected_ev) - set(present_ev))}")
        except Exception as e:
            add("antigravity.hooks", "fail", f"hooks.json parse error: {e}")

    sc_cfg = pdir / "sidecars" / "bridge" / "sidecar.json"
    if sc_cfg.is_file():
        try:
            sc = _read_json(sc_cfg)
            sc_cmd = str(sc.get("command") or "")
            if _resolve_command_exists(sc_cmd):
                add("antigravity.sidecar", "pass", f"sidecar.json valid (command={sc_cmd})")
            else:
                add("antigravity.sidecar", "fail", f"sidecar.json Python command not executable: {sc_cmd!r}")
        except Exception as e:
            add("antigravity.sidecar", "fail", f"sidecar.json parse error: {e}")

    # Live check: is the 'deskmate' plugin actually enabled in Antigravity Customizations?
    ls_addr = os.environ.get("ANTIGRAVITY_LS_ADDRESS") or ""
    ls_csrf = os.environ.get("ANTIGRAVITY_CSRF_TOKEN") or ""
    if not (ls_addr and ls_csrf):
        bridge_f = dm_home / "bridge.json"
        if bridge_f.is_file():
            try:
                bd = _read_json(bridge_f)
                if isinstance(bd, dict):
                    ls_addr = str(bd.get("address") or "").strip()
                    ls_csrf = str(bd.get("csrf") or "").strip()
            except Exception:
                pass
    if ls_addr and ls_csrf:
        try:
            opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
            req = urllib.request.Request(
                f"http://{ls_addr}/exa.language_server_pb.LanguageServerService/GetAllPlugins",
                data=b"{}",
                headers={
                    "Content-Type": "application/json",
                    "x-codeium-csrf-token": ls_csrf,
                },
                method="POST",
            )
            with opener.open(req, timeout=2.0) as resp:
                if resp.status == 200:
                    pdata = json.loads(resp.read().decode("utf-8", errors="ignore"))
                    plugins = pdata.get("plugins") if isinstance(pdata, dict) else None
                    if isinstance(plugins, list):
                        dm_plug = next(
                            (p for p in plugins if isinstance(p, dict) and (p.get("name") == "deskmate" or str(p.get("path") or "").rstrip("/\\").endswith("deskmate"))),
                            None,
                        )
                        if dm_plug is not None:
                            if dm_plug.get("disabled"):
                                add(
                                    "antigravity.enabled",
                                    "warn",
                                    "Plugin 'deskmate' is currently DISABLED in Antigravity Customizations (MCP tools & hooks inactive)",
                                    "Open customization://deskmate in Antigravity and toggle DeskMate ON (takes effect live).",
                                )
                            else:
                                add("antigravity.enabled", "pass", "Plugin 'deskmate' is enabled in Antigravity Customizations")
        except Exception:
            pass

    # 6. Live MCP stdio smoke test
    if not skip_mcp_smoke:
        if mcp_probe_target is None:
            fallback_mcp = BIN_DIR.parent / "server" / "mcp_server.py"
            if fallback_mcp.is_file():
                mcp_probe_target = (sys.executable, fallback_mcp)
        if mcp_probe_target:
            ok, msg = _run_mcp_smoke_test(mcp_probe_target[0], mcp_probe_target[1])
            add("mcp.smoke", "pass" if ok else "fail", msg)
        else:
            add("mcp.smoke", "fail", "No installed mcp_server.py found for stdio handshake smoke test")

    # 7. Auto-wake watcher check (informational)
    if os.environ.get("DESKMATE_NO_AUTOSTART") != "1" and not os.environ.get("DESKMATE_HOME"):
        if IS_WIN:
            try:
                res = subprocess.run(
                    ["schtasks", "/Query", "/TN", "DeskMateHostWatcher"],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=3.0,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                if res.returncode == 0:
                    add("autostart.watcher", "pass", "Windows Task Scheduler 'DeskMateHostWatcher' registered")
                else:
                    add("autostart.watcher", "warn", "Task Scheduler 'DeskMateHostWatcher' not registered (may use HKCU Run fallback or manual start)")
            except Exception:
                add("autostart.watcher", "warn", "Could not query Task Scheduler for DeskMateHostWatcher")
        elif IS_LINUX:
            autostart = Path.home() / ".config" / "autostart" / "deskmate-watcher.desktop"
            cli_bin = Path.home() / ".local" / "bin" / "deskmate"
            if autostart.is_file() and cli_bin.is_file():
                add("autostart.watcher", "pass", f"Linux CLI launcher & XDG autostart watcher ready ({cli_bin})")
            else:
                add("autostart.watcher", "warn", "Linux desktop/autostart shortcuts incomplete")

    # 8. Optional live Hub health check
    port = int(os.environ.get("DESKMATE_PORT") or "17890")
    hub_ok, hub_data = _probe_live_hub(port=port)
    if hub_ok:
        add("hub.live", "pass", f"Live Hub healthy on 127.0.0.1:{port} (state={hub_data.get('state')}, mode={hub_data.get('appMode')})")
    elif require_live:
        add("hub.live", "fail", f"Live Hub not reachable on 127.0.0.1:{port}", "Start DeskMate.exe or avatar_desktop.py")
    elif live:
        add("hub.live", "warn", f"Live Hub is currently stopped on 127.0.0.1:{port} (normal when installed with --no-launch or Antigravity closed)")

    failed = [c for c in checks if c["status"] == "fail"]
    warned = [c for c in checks if c["status"] == "warn"]
    passed = [c for c in checks if c["status"] == "pass"]

    return {
        "ok": len(failed) == 0,
        "os": "windows" if IS_WIN else ("linux" if IS_LINUX else ("macos" if IS_MAC else sys.platform)),
        "detectedHosts": detected_hosts,
        "installedPlatforms": installed_platforms,
        "checkedPlatforms": ["antigravity"],
        "summary": {
            "pass": len(passed),
            "warn": len(warned),
            "fail": len(failed),
        },
        "checks": checks,
    }


def main():
    parser = argparse.ArgumentParser(description="DeskMate Antigravity Preflight, Host Detection & Verification Doctor")
    parser.add_argument(
        "--platform",
        default="antigravity",
        choices=["auto", "all", "antigravity"],
        help="Target platform to verify (default: antigravity)",
    )
    parser.add_argument("--detect-platforms", action="store_true", help="Print JSON array of detected host platforms on this machine and exit")
    parser.add_argument("--json", action="store_true", help="Output structured JSON report (ASCII-safe)")
    parser.add_argument("--live", action="store_true", help="Include non-fatal live Hub check")
    parser.add_argument("--require-live", action="store_true", help="Fail if live Hub is not running on DESKMATE_PORT")
    parser.add_argument("--skip-mcp-smoke", action="store_true", help="Skip live stdio MCP handshake smoke test")
    args = parser.parse_args()

    if args.detect_platforms:
        print(json.dumps(detect_host_platforms(), ensure_ascii=True))
        return

    report = run_doctor(
        live=args.live,
        require_live=args.require_live,
        skip_mcp_smoke=args.skip_mcp_smoke,
    )

    if args.json:
        print(json.dumps(report, ensure_ascii=True, indent=2))
    else:
        print("=== DeskMate Doctor (Antigravity) ===")
        print(f"OS:                 {report['os']}")
        print(f"Detected Hosts:     {', '.join(report['detectedHosts']) or '(none)'}")
        print(f"Installed Adapters: {', '.join(report['installedPlatforms']) or '(none)'}")
        print("")
        for c in report["checks"]:
            tag = {"pass": "[PASS]", "warn": "[WARN]", "fail": "[FAIL]"}.get(c["status"], "[INFO]")
            print(f"  {tag} {c['id']}: {c['message']}")
            if c.get("hint"):
                print(f"         -> {c['hint']}")
        s = report["summary"]
        print("")
        status_txt = "HEALTHY" if report["ok"] else "ISSUES FOUND"
        print(f"Result: {status_txt} ({s['pass']} pass, {s['warn']} warn, {s['fail']} fail)")

    sys.exit(0 if report["ok"] else 1)


if __name__ == "__main__":
    main()

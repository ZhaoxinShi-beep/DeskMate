#!/usr/bin/env python3
"""
DeskMate-Codex Preflight, Host Detection & Installation Doctor (Windows, Linux, macOS).
Zero third-party dependencies — Python 3.8+ standard library only.

Usage:
  python doctor.py [--json] [--live] [--require-live] [--skip-mcp-smoke]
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
    """Return ['codex'] when ChatGPT Desktop / OpenAI Codex is detected on this machine."""
    if host_info is None:
        host_info = discover_hosts.discover_all_hosts() if discover_hosts else {}
    codex = host_info.get("codex") or {}
    codex_home = Path(codex.get("codexHome") or (Path.home() / ".codex"))
    if (
        codex.get("appExe")
        or codex.get("codexBinary")
        or codex.get("installDirs")
        or codex_home.is_dir()
        or os.environ.get("CODEX_HOME")
        or os.environ.get("CHATGPT_APP_DIR")
        or os.environ.get("CODEX_CLI_PATH")
    ):
        return ["codex"]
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

    if os.environ.get("CODEX_HOME"):
        codex_home = Path(os.environ["CODEX_HOME"]).expanduser()
    else:
        codex_home = Path(
            ((cached.get("codex") or {}).get("codexHome"))
            or ((host_info.get("codex") or {}).get("codexHome"))
            or (Path.home() / ".codex")
        ).expanduser()

    return {
        "deskmateHome": dm_home,
        "runtimeDir": dm_home / "runtime",
        "codexHome": codex_home,
    }


def detect_installed_platforms(paths: dict):
    codex_home = paths["codexHome"]
    codex_toml = codex_home / "config.toml"
    codex_has_adapter = False
    if codex_toml.is_file():
        try:
            raw = codex_toml.read_text(encoding="utf-8-sig", errors="ignore")
            codex_has_adapter = (
                "[mcp_servers.deskmate]" in raw
                or 'deskmate@deskmate-marketplace' in raw
            )
        except Exception:
            pass
    plugin_cache = codex_home / "plugins" / "cache" / "deskmate-marketplace" / "deskmate"
    if (codex_home / "skills" / "deskmate" / "SKILL.md").is_file() or plugin_cache.is_dir() or codex_has_adapter:
        return ["codex"]
    return []


def _run_mcp_smoke_test(python_exe: str, mcp_server_py: Path, timeout_sec: float = 5.0):
    """Spawn mcp_server.py over stdio and verify initialize and the DeskMate tool inventory."""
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
                "clientInfo": {"name": "deskmate-codex-doctor", "version": "3.4"},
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
    names = set()
    bad_ui_keys = []
    has_external_image_tool = False
    for msg in messages:
        if not isinstance(msg, dict):
            continue
        if msg.get("id") == 1 and isinstance(msg.get("result"), dict):
            init_ok = bool(msg["result"].get("serverInfo"))
        elif msg.get("id") == 2 and isinstance(msg.get("result"), dict):
            tools = msg["result"].get("tools")
            if isinstance(tools, list):
                tools_count = len(tools)
                for t in tools:
                    if not isinstance(t, dict):
                        continue
                    names.add(t.get("name"))
                    if t.get("name") == "deskmate_generate_cartoon_asset":
                        has_external_image_tool = True
                    if t.get("name") == "deskmate_open_panel":
                        oai_ui = (t.get("_meta") or {}).get("openai/ui") or {}
                        if isinstance(oai_ui, dict):
                            for bad_k in ("availableDisplayModes", "preferredDisplayMode"):
                                if bad_k in oai_ui:
                                    bad_ui_keys.append(bad_k)
                            for ep in (oai_ui.get("entrypoints") or []):
                                if isinstance(ep, dict) and "title" in ep:
                                    bad_ui_keys.append("entrypoints[].title")

    if not init_ok:
        err_snip = (stderr or b"").decode("utf-8", errors="ignore").strip()[:200]
        return False, f"MCP initialize response missing ({err_snip or 'no valid JSON-RPC output'})"
    required = {"deskmate_open_panel", "avatar_set_state", "avatar_poll_inbox", "avatar_say", "avatar_react",
                "avatar_get_state", "avatar_configure", "deskmate_get_pack_protocol", "deskmate_install_pack",
                "deskmate_play_custom_animation"}
    if required - names:
        return False, "Missing MCP tools: " + ", ".join(sorted(required - names))
    if has_external_image_tool:
        return False, "Deprecated external image API tool deskmate_generate_cartoon_asset should not be exposed"
    if bad_ui_keys:
        return False, f"deskmate_open_panel has rejected openai/ui keys: {', '.join(sorted(set(bad_ui_keys)))}"
    return True, f"MCP stdio handshake OK ({tools_count} tools ready via {Path(python_exe).name})"


def _probe_live_hub(port: int = 17891, timeout_sec: float = 0.7):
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

    # 2. Discover Codex host & paths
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
        paths["runtimeDir"] / "bin" / "DeskMate.exe",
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
            add("env.gui", "warn", "Neither pywebview nor Chromium/Chrome found; browser UI available at http://127.0.0.1:17891/widget")

    # 5. Codex installation checks
    mcp_probe_target = None
    rt = paths["runtimeDir"]
    ch = paths["codexHome"]
    rt_req = ["server/mcp_server.py", "server/avatar_server.py", "bin/report_state.py", "bin/host_watcher.py", "desktop/avatar_desktop.py"]
    rt_missing = [r for r in rt_req if not (rt / r).is_file()]
    if rt_missing:
        add("codex.runtime", "fail", f"Missing runtime files in {rt}: {', '.join(rt_missing)}", "Run install.ps1 (or ./install.sh)")
    else:
        add("codex.runtime", "pass", f"Codex runtime files present in {rt}")

    toml_path = ch / "config.toml"
    plugin_enabled = False
    hooks_flag = None
    plugin_cache_root = None
    if not toml_path.is_file():
        add("codex.config", "fail", f"Codex config.toml missing: {toml_path}", "Re-run install.ps1 / install.sh.")
    else:
        try:
            raw_toml = toml_path.read_text(encoding="utf-8-sig")
            parsed_toml = None
            try:
                import tomllib  # Python 3.11+
                parsed_toml = tomllib.loads(raw_toml)
            except ImportError:
                parsed_toml = None
            if parsed_toml is not None:
                plugins_tbl = parsed_toml.get("plugins") or {}
                dm_plugin = plugins_tbl.get("deskmate@deskmate-marketplace") or {}
                plugin_enabled = bool(dm_plugin.get("enabled"))
                hooks_flag = (parsed_toml.get("features") or {}).get("hooks")

                # Locate installed plugin cache dir (highest version folder)
                p_base = ch / "plugins" / "cache" / "deskmate-marketplace" / "deskmate"
                if p_base.is_dir():
                    vers = sorted([d for d in p_base.iterdir() if d.is_dir()], reverse=True)
                    if vers:
                        plugin_cache_root = vers[0]

                if plugin_enabled and plugin_cache_root and (plugin_cache_root / ".mcp.json").is_file():
                    try:
                        pmcp = _read_json(plugin_cache_root / ".mcp.json")
                        psrv = ((pmcp.get("mcpServers") or {}).get("deskmate")) or {}
                        pcmd = str(psrv.get("command") or "")
                        pargs = psrv.get("args") or []
                        pmcp_arg = (plugin_cache_root / pargs[0]).resolve() if pargs else Path("")
                        if pcmd and _resolve_command_exists(pcmd) and pmcp_arg.is_file():
                            add(
                                "codex.plugin",
                                "pass",
                                f"Official ChatGPT Desktop plugin installed & enabled (deskmate@deskmate-marketplace @ {plugin_cache_root.name}, features.hooks={hooks_flag})",
                            )
                            mcp_probe_target = (pcmd, pmcp_arg)
                        else:
                            add(
                                "codex.plugin",
                                "fail",
                                f"Plugin .mcp.json invalid target (cmd={pcmd!r}, mcp={pmcp_arg})",
                                "Re-run install.ps1 / install.sh.",
                            )
                    except Exception as pe:
                        add("codex.plugin", "fail", f"Plugin .mcp.json parse error: {pe}")
                else:
                    srv = ((parsed_toml.get("mcp_servers") or {}).get("deskmate")) or {}
                    cmd = str(srv.get("command") or "")
                    args = srv.get("args") or []
                    mcp_arg = Path(args[0]) if args else Path("")
                    if cmd and _resolve_command_exists(cmd) and mcp_arg.is_file():
                        add("codex.config", "pass", f"config.toml valid TOML (standalone mcp_servers.deskmate ready, features.hooks={hooks_flag})")
                        mcp_probe_target = (cmd, mcp_arg)
                    else:
                        add("codex.config", "fail", f"DeskMate plugin not enabled and standalone [mcp_servers.deskmate] missing/invalid in {toml_path}")
            else:
                if 'deskmate@deskmate-marketplace' in raw_toml or "[mcp_servers.deskmate]" in raw_toml:
                    add("codex.config", "pass", f"config.toml contains DeskMate registration ({toml_path})")
                    if (rt / "server" / "mcp_server.py").is_file():
                        mcp_probe_target = (sys.executable, rt / "server" / "mcp_server.py")
                else:
                    add("codex.config", "fail", f"config.toml missing DeskMate plugin / MCP config: {toml_path}")
        except Exception as e:
            add("codex.config", "fail", f"config.toml parse error: {e}", f"Inspect {toml_path} for TOML syntax errors.")

    hooks_path = ch / "hooks.json"
    if hooks_path.is_file():
        try:
            from configure_codex import is_deskmate_hook
            hc = _read_json(hooks_path)
            hmap = hc.get("hooks") if isinstance(hc, dict) else None
            ev_count = 0
            if isinstance(hmap, dict):
                for arr in hmap.values():
                    if isinstance(arr, list) and any(
                        is_deskmate_hook(x, rt / "bin" / "report_state.py")
                        for e in arr if isinstance(e, dict)
                        for x in (e.get("hooks") or []) if isinstance(x, dict)
                    ):
                        ev_count += 1
            if ev_count and hooks_flag is False:
                add("codex.hooks", "warn", f"{ev_count} DeskMate hook events configured but features.hooks=false")
            elif ev_count > 0:
                add("codex.hooks", "pass", f"hooks.json valid ({ev_count} DeskMate hook events)")
            else:
                add("codex.hooks", "warn", "hooks.json present but contains no DeskMate entries (normal if installed with --no-hooks)")
        except Exception as e:
            add("codex.hooks", "fail", f"hooks.json invalid JSON: {e}")
    else:
        add("codex.hooks", "warn", "hooks.json not present (normal if installed with --no-hooks)")

    plugin_skill = (plugin_cache_root / "skills" / "deskmate" / "SKILL.md") if plugin_cache_root else None
    loose_skill = ch / "skills" / "deskmate" / "SKILL.md"
    if plugin_skill and plugin_skill.is_file():
        add("codex.skill", "pass", f"Plugin skill ready ({plugin_skill})")
    elif loose_skill.is_file():
        add("codex.skill", "pass", f"Standalone skill ready ({loose_skill})")
    else:
        add("codex.skill", "fail", f"DeskMate skill missing in plugin cache and {ch / 'skills' / 'deskmate'}")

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
                    ["schtasks", "/Query", "/TN", "DeskMateCodexHostWatcher"],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=3.0,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                if res.returncode == 0:
                    add("autostart.watcher", "pass", "Windows Task Scheduler 'DeskMateCodexHostWatcher' registered")
                else:
                    add("autostart.watcher", "warn", "Task Scheduler 'DeskMateCodexHostWatcher' not registered (may use HKCU Run fallback or manual start)")
            except Exception:
                add("autostart.watcher", "warn", "Could not query Task Scheduler for DeskMateCodexHostWatcher")
        elif IS_LINUX:
            autostart = Path.home() / ".config" / "autostart" / "deskmate-codex-watcher.desktop"
            cli_bin = Path.home() / ".local" / "bin" / "deskmate-codex"
            if autostart.is_file() and cli_bin.is_file():
                add("autostart.watcher", "pass", f"Linux CLI launcher & XDG autostart watcher ready ({cli_bin})")
            else:
                add("autostart.watcher", "warn", "Linux desktop/autostart shortcuts incomplete")

    # 8. Optional live Hub health check
    port = int(os.environ.get("DESKMATE_CODEX_PORT") or os.environ.get("DESKMATE_PORT") or "17891")
    hub_ok, hub_data = _probe_live_hub(port=port)
    if hub_ok:
        add("hub.live", "pass", f"Live Hub healthy on 127.0.0.1:{port} (state={hub_data.get('state')}, mode={hub_data.get('appMode')}, host={hub_data.get('hostPlatform')})")
    elif require_live:
        add("hub.live", "fail", f"Live Hub not reachable on 127.0.0.1:{port}", "Start DeskMate.exe or avatar_desktop.py")
    elif live:
        add("hub.live", "warn", f"Live Hub is currently stopped on 127.0.0.1:{port} (normal when installed with --no-launch or ChatGPT Desktop closed)")

    failed = [c for c in checks if c["status"] == "fail"]
    warned = [c for c in checks if c["status"] == "warn"]
    passed = [c for c in checks if c["status"] == "pass"]

    return {
        "ok": len(failed) == 0,
        "os": "windows" if IS_WIN else ("linux" if IS_LINUX else ("macos" if IS_MAC else sys.platform)),
        "detectedHosts": detected_hosts,
        "installedPlatforms": installed_platforms,
        "checkedPlatforms": ["codex"],
        "summary": {
            "pass": len(passed),
            "warn": len(warned),
            "fail": len(failed),
        },
        "checks": checks,
    }


def main():
    parser = argparse.ArgumentParser(description="DeskMate-Codex Preflight, Host Detection & Verification Doctor")
    parser.add_argument("--platform", default="codex", choices=["auto", "codex"], help="Target platform (codex)")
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
        print("=== DeskMate-Codex Doctor ===")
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

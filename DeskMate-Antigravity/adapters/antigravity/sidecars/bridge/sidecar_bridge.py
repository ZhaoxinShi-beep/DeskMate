#!/usr/bin/env python3
"""
DeskMate Official Antigravity Plugin Sidecar (`deskmate/bridge`)
Managed automatically by Antigravity App on every startup (`restart_policy: "always"`).

Responsibilities:
  1. Records the fresh Antigravity session boot address in ~/.deskmate/session_boot.json,
     clears any stale user-stopped marker from a PREVIOUS Antigravity session, and
     automatically launches DeskMate.exe --start-dock (floating desktop launcher orb).
  2. Safely verifies whether env LS credentials work with ConversationService (only writing
     ~/.deskmate/bridge.json on HTTP 200 — never overwriting bridge.json with a 401
     sidecar-scoped token!).
  3. Exposes a lightweight loopback HTTP dispatcher (registered in ~/.deskmate/sidecar.json
     and pushed to /api/bridge) so DeskMate can DIRECTLY launch a brand-new Antigravity
     conversation via ConversationService OR the official `agentapi new-conversation` CLI
     with ZERO queuing across every Antigravity restart!
"""

import atexit
import json
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HUB_HOST = os.environ.get("DESKMATE_HOST") or "127.0.0.1"
HUB_PORT = int(os.environ.get("DESKMATE_PORT") or "17890")
HUB_URL = f"http://{HUB_HOST}:{HUB_PORT}"

DESKMATE_HOME = Path(os.environ.get("DESKMATE_HOME") or os.environ.get("DESKBUDDY_HOME") or (Path.home() / ".deskmate")).expanduser()
BRIDGE_FILE = DESKMATE_HOME / "bridge.json"
SIDECAR_FILE = DESKMATE_HOME / "sidecar.json"
SESSION_BOOT_FILE = DESKMATE_HOME / "session_boot.json"
STOPPED_MARKER_PATH = DESKMATE_HOME / "stopped.json"

_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))
_UUID_RE = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")
_LS_RPC_VERIFIED = None  # None = unchecked, True = user-level RPC works, False = sidecar-scoped (401/403)
_LS_RPC_RETRY_AFTER = 0.0


def _atomic_write_json_if_changed(path: Path, obj: dict):
    text = json.dumps(obj, ensure_ascii=False, indent=2)
    try:
        if path.is_file() and path.read_text(encoding="utf-8-sig") == text:
            return
    except Exception:
        pass
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, path)
    finally:
        try:
            if tmp.exists():
                tmp.unlink(missing_ok=True)
        except Exception:
            pass


def _log(msg):
    sys.stderr.write(f"[DeskMate Sidecar] {msg}\n")
    sys.stderr.flush()


def _ls_env():
    return {
        "address": os.environ.get("ANTIGRAVITY_LS_ADDRESS") or "",
        "csrf": os.environ.get("ANTIGRAVITY_CSRF_TOKEN") or "",
        "projectId": os.environ.get("ANTIGRAVITY_PROJECT_ID") or "",
    }


def _find_agentapi_cmd():
    direct = shutil.which("agentapi")
    if direct:
        return [direct]
    exe = os.environ.get("ANTIGRAVITY_AGENTAPI_EXE")
    if exe and Path(exe).is_file():
        bn = Path(exe).name.lower()
        return [exe] if "agentapi" in bn else [exe, "agentapi"]
    # Dynamic fallback: check ~/.deskmate/paths.json discovered across arbitrary drives/install folders!
    try:
        pfile = DESKMATE_HOME / "paths.json"
        if pfile.is_file():
            pdata = json.loads(pfile.read_text(encoding="utf-8-sig"))
            ag_bin = (pdata.get("antigravity") or {}).get("agentapiBinary") if isinstance(pdata, dict) else None
            if ag_bin and Path(ag_bin).is_file():
                bn = Path(ag_bin).name.lower()
                return [ag_bin] if "agentapi" in bn else [ag_bin, "agentapi"]
    except Exception:
        pass
    return None


def _ls_rpc(method, payload, timeout=15.0):
    env = _ls_env()
    if not env["address"] or not env["csrf"]:
        return None, "missing_ls_env"
    req = urllib.request.Request(
        f"http://{env['address']}/product.v1.ConversationService/{method}",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Connect-Protocol-Version": "1",
            "x-antigravity-csrf-token": env["csrf"],
        },
        method="POST",
    )
    try:
        with _OPENER.open(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            return (json.loads(raw) if raw.strip() else {}), None
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return {"_notFound": True}, "http_404"
        return None, f"http_{exc.code}"
    except Exception as exc:
        return None, type(exc).__name__


def _probe_ls_rpc_usable():
    global _LS_RPC_VERIFIED, _LS_RPC_RETRY_AFTER
    if _LS_RPC_VERIFIED is True:
        return True
    if _LS_RPC_VERIFIED is False:
        return False
    if time.time() < _LS_RPC_RETRY_AFTER:
        return False
    env = _ls_env()
    if not env["address"] or not env["csrf"]:
        return False
    data, err = _ls_rpc("ListConversations", {"pageSize": 1, "includeArchived": False}, timeout=2.5)
    if data is not None and err is None:
        _LS_RPC_VERIFIED = True
        return True
    if err in ("http_401", "http_403"):
        _LS_RPC_VERIFIED = False
        _log(f"LS env token is sidecar-scoped ({err}); will use agentapi CLI and preserve bridge.json")
    else:
        # Transient startup failure (e.g. LS still booting): retry after short cooldown instead of latching False forever!
        _LS_RPC_RETRY_AFTER = time.time() + 5.0
    return False


def _hub_is_alive():
    try:
        with _OPENER.open(f"{HUB_URL}/api/health", timeout=0.6) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
            return bool(isinstance(data, dict) and data.get("ok"))
    except Exception:
        return False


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


def _record_session_boot_and_maybe_launch_deskmate():
    """
    Record this Antigravity launch session and ensure DeskMate.exe --start-dock is running.
    Respects user's explicit '结束 DeskMate 进程' ONLY for the same Antigravity LS session;
    a fresh Antigravity restart has a new ANTIGRAVITY_LS_ADDRESS (or dead old LS port) and automatically clears it!
    """
    DESKMATE_HOME.mkdir(parents=True, exist_ok=True)
    env = _ls_env()
    cur_addr = env["address"].strip()

    if cur_addr:
        try:
            _atomic_write_json_if_changed(
                SESSION_BOOT_FILE,
                {"lsAddress": cur_addr, "startedAt": time.time(), "pid": os.getpid(), "source": "sidecar"},
            )
        except Exception:
            pass

    # Check if user explicitly stopped DeskMate during THIS exact Antigravity instance
    if STOPPED_MARKER_PATH.is_file():
        try:
            st = json.loads(STOPPED_MARKER_PATH.read_text(encoding="utf-8-sig"))
            if isinstance(st, dict) and st.get("stoppedByUser"):
                stopped_addr = str(st.get("stoppedForLsAddress") or "").strip()
                same_live_session = False
                if cur_addr and stopped_addr:
                    same_live_session = (stopped_addr == cur_addr)
                elif stopped_addr:
                    same_live_session = _ls_address_is_alive(stopped_addr)
                if same_live_session:
                    _log(f"DeskMate was explicitly stopped by user for {stopped_addr}; skipping auto-launch.")
                    return False
                # Different Antigravity session (restarted!) or empty legacy marker -> clear old stop sentinel!
                STOPPED_MARKER_PATH.unlink(missing_ok=True)
        except Exception:
            pass

    if os.environ.get("DESKMATE_NO_AUTOLAUNCH") == "1" or os.environ.get("DESKMATE_HEADLESS") == "1":
        return False
    if _hub_is_alive():
        return True

    # Locate installed DeskMate launcher relative to plugins/deskmate/sidecars/bridge/sidecar_bridge.py
    here = Path(__file__).resolve().parent
    plugin_root = here.parent.parent
    agy_plugin_root = Path.home() / ".gemini" / "config" / "plugins" / "deskmate"

    cmd = None
    if sys.platform == "win32":
        env_exe = os.environ.get("DESKMATE_EXE")
        exe_candidates = [
            Path(env_exe) if env_exe else None,
            plugin_root / "bin" / "DeskMate.exe",
            agy_plugin_root / "bin" / "DeskMate.exe",
        ]
        exe = next((p for p in exe_candidates if p and p.is_file()), None)
        if exe:
            cmd = [str(exe), "--host", HUB_HOST, "--port", str(HUB_PORT), "--start-dock"]

    if cmd is None:
        desktop_candidates = [
            plugin_root / "desktop" / "avatar_desktop.py",
            agy_plugin_root / "desktop" / "avatar_desktop.py",
        ]
        desktop_py = next((p for p in desktop_candidates if p.is_file()), None)
        if desktop_py:
            cmd = [sys.executable, str(desktop_py), "--host", HUB_HOST, "--port", str(HUB_PORT), "--start-dock"]
        else:
            server_candidates = [
                plugin_root / "server" / "avatar_server.py",
                agy_plugin_root / "server" / "avatar_server.py",
            ]
            server_py = next((p for p in server_candidates if p.is_file()), None)
            if server_py:
                cmd = [sys.executable, str(server_py), "--host", HUB_HOST, "--port", str(HUB_PORT)]

    if not cmd:
        _log("DeskMate launcher not found; skipping auto-launch.")
        return False

    if sys.platform == "win32":
        flags = (
            getattr(subprocess, "DETACHED_PROCESS", 0)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            | getattr(subprocess, "CREATE_NO_WINDOW", 0)
        )
        for extra_flag in (0x01000000, 0):
            try:
                subprocess.Popen(
                    cmd,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=flags | extra_flag,
                )
                _log(f"Auto-launched {cmd[0]} --start-dock")
                return True
            except Exception as exc:
                _log(f"Launch attempt failed (flag={hex(extra_flag)}): {exc}")
                continue
        return False

    try:
        subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            close_fds=True,
        )
        _log(f"Auto-launched Linux/POSIX DeskMate: {' '.join(cmd)}")
        return True
    except Exception as exc:
        _log(f"POSIX launch failed: {exc}")
        return False


def _extract_conv_id_from_events(since_ts):
    data_dir = os.environ.get("ANTIGRAVITY_EXECUTABLE_DATA_DIR")
    if not data_dir:
        return None
    events_dir = Path(data_dir).parent / "events"
    if not events_dir.is_dir():
        return None
    try:
        entries = []
        for fp in events_dir.glob("*.json"):
            try:
                mt = fp.stat().st_mtime
                if mt >= since_ts - 1.0:
                    entries.append((mt, fp))
            except OSError:
                continue
        entries.sort(key=lambda x: x[0], reverse=True)
        for _mt, fp in entries[:5]:
            txt = fp.read_text(encoding="utf-8", errors="replace")
            m = _UUID_RE.search(txt)
            if m:
                return m.group(0)
    except Exception:
        pass
    return None


def launch_conversation(title, prompt_text, tags=None, model=None, project_id=None):
    # Priority 1: Direct ConversationService RPC ONLY if verified non-401!
    if _probe_ls_rpc_usable():
        body = {
            "title": str(title or "DeskMate 定制任务"),
            "tags": list(tags) if tags else ["deskmate", "co-create", "ephemeral"],
            "prompt": [{"text": str(prompt_text or "")}],
        }
        # NEVER attach sidecar's own ANTIGRAVITY_PROJECT_ID (deskmate/bridge)!
        # Omitting projectId creates a normal standalone user conversation (outside-of-project).
        if project_id:
            body["projectId"] = str(project_id)
        if model:
            body["model"] = str(model)
        data, err = _ls_rpc("CreateConversation", body, timeout=15.0)
        if data and isinstance(data, dict):
            cid = (data.get("conversation") or {}).get("id") or data.get("id")
            if cid:
                return {"ok": True, "conversationId": str(cid), "method": "conversation_service"}
        _log(f"ConversationService/CreateConversation fallback ({err}); trying agentapi CLI...")

    # Priority 2: Official Antigravity sidecar `agentapi new-conversation` CLI
    cmd_base = _find_agentapi_cmd()
    if not cmd_base:
        return {"ok": False, "error": "neither_ls_rpc_nor_agentapi_available"}

    cmd = list(cmd_base) + ["new-conversation"]
    if title:
        cmd.append(f"--title={str(title)[:60]}")
    if model:
        cmd.append(f"--model={str(model)}")
    cmd.extend(["--", str(prompt_text or "")])

    # Strip sidecar's deskmate/bridge project env & cwd so agentapi starts a normal standalone conversation
    clean_env = dict(os.environ)
    if not project_id:
        clean_env.pop("ANTIGRAVITY_PROJECT_ID", None)
        clean_env.pop("ANTIGRAVITY_ENVIRONMENT_ID", None)
    else:
        clean_env["ANTIGRAVITY_PROJECT_ID"] = str(project_id)

    run_kwargs = {
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": 25,
        "env": clean_env,
        "cwd": str(Path.home()),
    }
    if sys.platform == "win32":
        run_kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    started = time.time()
    try:
        res = subprocess.run(cmd, **run_kwargs)
        combined = (res.stdout or "") + "\n" + (res.stderr or "")
        if res.returncode == 0:
            m = _UUID_RE.search(combined)
            cid = m.group(0) if m else _extract_conv_id_from_events(started)
            return {
                "ok": True,
                "conversationId": cid,
                "method": "agentapi",
                "output": combined.strip()[:240],
            }
        _log(f"agentapi new-conversation failed rc={res.returncode}: {combined.strip()[:240]}")
        return {
            "ok": False,
            "error": f"agentapi_rc_{res.returncode}",
            "detail": combined.strip()[:240],
        }
    except Exception as exc:
        _log(f"agentapi exception: {exc}")
        return {"ok": False, "error": type(exc).__name__, "detail": str(exc)[:200]}


def persist_and_sync_to_hub(sidecar_url):
    DESKMATE_HOME.mkdir(parents=True, exist_ok=True)
    env = _ls_env()
    has_ls_rpc = _probe_ls_rpc_usable()
    has_agentapi = bool(_find_agentapi_cmd())

    # 1. ONLY persist bridge.json when env credentials pass ConversationService auth (HTTP 200)!
    #    NEVER write sidecar's internal deskmate/bridge projectId into bridge.json!
    if has_ls_rpc:
        try:
            clean_bridge = {
                "address": env["address"],
                "csrf": env["csrf"],
                "projectId": "",
            }
            _atomic_write_json_if_changed(BRIDGE_FILE, clean_bridge)
        except Exception:
            pass

    # 2. Persist sidecar.json atomically (skip unchanged rewrites!)
    sidecar_meta = {
        "url": sidecar_url,
        "pid": os.getpid(),
        "lsAddress": env["address"],
        "hasLsBridge": has_ls_rpc,
        "hasAgentApi": has_agentapi,
    }
    try:
        _atomic_write_json_if_changed(SIDECAR_FILE, sidecar_meta)
    except Exception:
        pass

    # 3. Push sidecarUrl (and verified LS creds if HTTP 200) directly to running DeskMate Hub
    payload = {"sidecarUrl": sidecar_url}
    if has_ls_rpc:
        payload["address"] = env["address"]
        payload["csrf"] = env["csrf"]
    try:
        req = urllib.request.Request(
            f"{HUB_URL}/api/bridge",
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with _OPENER.open(req, timeout=0.8) as resp:
            resp.read()
    except Exception:
        pass


def make_handler():
    class SidecarHandler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send_json(self, code, data):
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/health":
                self._send_json(200, {
                    "ok": True,
                    "service": "deskmate-antigravity-sidecar",
                    "pid": os.getpid(),
                    "hasLsBridge": _probe_ls_rpc_usable(),
                    "hasAgentApi": bool(_find_agentapi_cmd()),
                })
                return
            self._send_json(404, {"ok": False, "error": "not_found"})

        def do_POST(self):
            try:
                length = int(self.headers.get("Content-Length", "0") or "0")
                raw = self.rfile.read(min(max(0, length), 4 * 1024 * 1024)).decode("utf-8") if length > 0 else "{}"
                body = json.loads(raw) if raw.strip() else {}
                if not isinstance(body, dict):
                    raise ValueError("JSON body must be an object")
            except Exception as exc:
                self._send_json(400, {"ok": False, "error": f"bad_json: {exc}"})
                return

            if self.path == "/launch":
                res = launch_conversation(
                    title=body.get("title"),
                    prompt_text=body.get("prompt"),
                    tags=body.get("tags"),
                    model=body.get("model"),
                    project_id=body.get("projectId"),
                )
                self._send_json(200 if res.get("ok") else 502, res)
                return

            if self.path == "/get":
                cid = body.get("conversationId")
                data, err = _ls_rpc("GetConversation", {"conversationId": str(cid or "")}, timeout=3.0)
                if data is not None:
                    self._send_json(200, {"ok": True, "conversation": data.get("conversation") or data})
                else:
                    self._send_json(502, {"ok": False, "error": err})
                return

            if self.path == "/delete":
                cid = body.get("conversationId")
                data, err = _ls_rpc("DeleteConversation", {"conversationId": str(cid or "")}, timeout=5.0)
                if data is not None or err == "http_404":
                    self._send_json(200, {"ok": True, "deleted": True})
                else:
                    self._send_json(502, {"ok": False, "error": err})
                return

            self._send_json(404, {"ok": False, "error": "not_found"})

    return SidecarHandler


def _load_host_watcher_mod():
    try:
        import importlib.util

        for cand in (
            Path(__file__).resolve().parents[2] / "bin" / "host_watcher.py",
            Path.home() / ".gemini" / "config" / "plugins" / "deskmate" / "bin" / "host_watcher.py",
        ):
            if cand.is_file():
                spec = importlib.util.spec_from_file_location("deskmate_host_watcher", str(cand))
                if spec and spec.loader:
                    mod = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(mod)
                    return mod
    except Exception:
        pass
    return None


def _maybe_shutdown_deskmate_on_sidecar_exit(reason="antigravity_sidecar_exit"):
    """When Antigravity exits and stops this sidecar, shut down DeskMate immediately if no visible host remains."""
    try:
        hw = _load_host_watcher_mod()
        if hw and hasattr(hw, "inspect_active_gui_hosts"):
            info = hw.inspect_active_gui_hosts(installed_only=False)
            active = info.get("active") or {}
            # Keep DeskMate alive ONLY if another visible Antigravity window is still open
            if active.get("antigravity"):
                return
        elif hw and hasattr(hw, "list_host_pids"):
            pids = hw.list_host_pids()
            if pids.get("antigravity"):
                return
        req = urllib.request.Request(
            f"{HUB_URL}/api/window/quit",
            data=json.dumps({"byUser": False, "reason": reason, "immediate": True}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with _OPENER.open(req, timeout=0.6) as resp:
            resp.read()
        _log(f"Signaled DeskMate Hub immediate shutdown (byUser=False, reason={reason}) on Antigravity exit.")
    except Exception:
        pass


def _watch_parent_process_exit():
    """Zero-CPU parent process watchdog: detects language_server.exe exit immediately on Windows/POSIX."""
    ppid = os.getppid()
    if not ppid or ppid <= 1:
        return
    if sys.platform == "win32":
        try:
            import ctypes
            import ctypes.wintypes as wt

            SYNCHRONIZE = 0x00100000
            INFINITE = 0xFFFFFFFF
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
            k32.OpenProcess.restype = wt.HANDLE
            k32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
            k32.WaitForSingleObject.restype = wt.DWORD
            k32.CloseHandle.argtypes = [wt.HANDLE]
            k32.CloseHandle.restype = wt.BOOL

            h = k32.OpenProcess(SYNCHRONIZE, False, int(ppid))
            if not h:
                return
            try:
                k32.WaitForSingleObject(h, INFINITE)
            finally:
                k32.CloseHandle(h)
        except Exception:
            return
    else:
        while True:
            time.sleep(0.25)
            if os.getppid() != ppid:
                break

    # Give Antigravity's closing window a tiny 120ms beat to vanish, then immediately close DeskMate if no host window remains
    time.sleep(0.12)
    _maybe_shutdown_deskmate_on_sidecar_exit(reason="antigravity_parent_exit")
    os._exit(0)


def main():
    atexit.register(lambda: (_maybe_shutdown_deskmate_on_sidecar_exit(), _log("Exiting cleanly.")))
    for sig_name in ("SIGTERM", "SIGINT"):
        sig = getattr(signal, sig_name, None)
        if sig is not None:
            try:
                signal.signal(sig, lambda s, f, n=sig_name: (_log(f"Received {n}, shutting down."), sys.exit(0)))
            except Exception:
                pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), make_handler())
    srv.daemon_threads = True
    port = srv.server_address[1]
    sidecar_url = f"http://127.0.0.1:{port}"
    has_rpc = _probe_ls_rpc_usable()
    _log(f"Started on {sidecar_url} (hasLsRpc={has_rpc}, hasAgentApi={bool(_find_agentapi_cmd())})")

    # Watch parent language_server.exe exit so DeskMate shuts down imperceptibly alongside Antigravity
    threading.Thread(target=_watch_parent_process_exit, daemon=True).start()
    # Launch DeskMate floating launcher orb right on Antigravity startup!
    threading.Thread(target=_record_session_boot_and_maybe_launch_deskmate, daemon=True).start()
    persist_and_sync_to_hub(sidecar_url)

    def _keepalive_loop():
        while True:
            time.sleep(3.5)
            try:
                persist_and_sync_to_hub(sidecar_url)
            except Exception:
                pass

    threading.Thread(target=_keepalive_loop, daemon=True).start()

    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()

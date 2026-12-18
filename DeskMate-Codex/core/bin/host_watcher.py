#!/usr/bin/env python3
"""
DeskMate-Codex Ultra-Lightweight Host Auto-Launch Watcher (Windows, Linux, macOS)
Pure Python 3 standard library — zero external dependencies, zero subprocess polling.

Monitors ChatGPT Desktop / OpenAI Codex ONLY:
  - Whenever ChatGPT Desktop starts or restarts with a real visible top-level window, DeskMate's
    floating launcher orb (`--start-dock`) automatically pops up within ~2 seconds!
  - On Windows, closing the last window to the tray keeps DeskMate alive. Exiting the
    desktop host shuts DeskMate down cleanly (byUser=False).
  - If the user explicitly quits DeskMate (`stopped.json` records `stoppedForCodexPids`),
    the watcher strictly respects that choice until ChatGPT Desktop restarts with a new PID.
  - Uses isolated watcher mutex `Local\\DeskMate_Codex_HostWatcher_Mutex_v1` so it never clashes
    with any other DeskMate installation.
"""

import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

sys.dont_write_bytecode = True

IS_WIN = sys.platform == "win32"
IS_LINUX = sys.platform.startswith("linux")
IS_MAC = sys.platform == "darwin"
IS_SUPPORTED_PLATFORM = IS_WIN or IS_LINUX or IS_MAC

HOST = os.environ.get("DESKMATE_HOST") or os.environ.get("AGENT_AVATAR_HOST", "127.0.0.1")
try:
    PORT = int(os.environ.get("DESKMATE_CODEX_PORT") or os.environ.get("DESKMATE_PORT") or os.environ.get("AGENT_AVATAR_PORT", "17891"))
except Exception:
    PORT = 17891

CODEX_PROC_NAMES_WIN = {"chatgpt.exe", "codex.exe"}
CODEX_GUI_PROC_NAMES_WIN = {"chatgpt.exe"}
CODEX_PROC_NAMES_LINUX = {"chatgpt", "codex"}
CODEX_GUI_PROC_NAMES_LINUX = {"chatgpt"}

_WATCHER_MUTEX_HANDLE = None
_WATCHER_LOCK_FD = None
_INSTALLED_CACHE = {"ts": 0.0, "data": None}
_WIN32_APIS = None
_WIN32_APIS_LOCK = threading.Lock()
_KNOWN_HOST_HWNDS = {"codex": {}}
_KNOWN_HOST_HWNDS_LOCK = threading.Lock()


def _get_win32_apis():
    """Return thread-safe, once-initialized (kernel32, user32, WNDENUMPROC, PROCESSENTRY32W) for 64-bit Windows.
    Using dedicated WinDLL instances avoids mutating shared ctypes.windll argtypes across threads.
    """
    global _WIN32_APIS
    if not IS_WIN:
        return None
    if _WIN32_APIS is not None:
        return _WIN32_APIS
    with _WIN32_APIS_LOCK:
        if _WIN32_APIS is not None:
            return _WIN32_APIS
        import ctypes
        import ctypes.wintypes as wt

        class PROCESSENTRY32W(ctypes.Structure):
            _fields_ = [
                ("dwSize", wt.DWORD),
                ("cntUsage", wt.DWORD),
                ("th32ProcessID", wt.DWORD),
                ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
                ("th32ModuleID", wt.DWORD),
                ("cntThreads", wt.DWORD),
                ("th32ParentProcessID", wt.DWORD),
                ("pcPriClassBase", ctypes.c_long),
                ("dwFlags", wt.DWORD),
                ("szExeFile", wt.WCHAR * 260),
            ]

        WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
        k32.CreateToolhelp32Snapshot.restype = wt.HANDLE
        k32.Process32FirstW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        k32.Process32FirstW.restype = wt.BOOL
        k32.Process32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
        k32.Process32NextW.restype = wt.BOOL
        k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
        k32.OpenProcess.restype = wt.HANDLE
        k32.WaitForMultipleObjects.argtypes = [wt.DWORD, ctypes.POINTER(wt.HANDLE), wt.BOOL, wt.DWORD]
        k32.WaitForMultipleObjects.restype = wt.DWORD
        k32.OpenMutexW.argtypes = [wt.DWORD, wt.BOOL, wt.LPCWSTR]
        k32.OpenMutexW.restype = wt.HANDLE
        k32.CreateMutexW.argtypes = [wt.LPVOID, wt.BOOL, wt.LPCWSTR]
        k32.CreateMutexW.restype = wt.HANDLE
        k32.TerminateProcess.argtypes = [wt.HANDLE, wt.UINT]
        k32.TerminateProcess.restype = wt.BOOL
        k32.CloseHandle.argtypes = [wt.HANDLE]
        k32.CloseHandle.restype = wt.BOOL

        u32 = ctypes.WinDLL("user32", use_last_error=True)
        u32.EnumWindows.argtypes = [WNDENUMPROC, wt.LPARAM]
        u32.EnumWindows.restype = wt.BOOL
        u32.IsWindow.argtypes = [wt.HWND]
        u32.IsWindow.restype = wt.BOOL
        u32.IsWindowVisible.argtypes = [wt.HWND]
        u32.IsWindowVisible.restype = wt.BOOL
        u32.IsIconic.argtypes = [wt.HWND]
        u32.IsIconic.restype = wt.BOOL
        u32.GetWindow.argtypes = [wt.HWND, wt.UINT]
        u32.GetWindow.restype = wt.HWND
        u32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
        u32.GetWindowLongW.restype = wt.LONG
        u32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
        u32.GetWindowRect.restype = wt.BOOL
        u32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
        u32.GetWindowThreadProcessId.restype = wt.DWORD

        _WIN32_APIS = (k32, u32, WNDENUMPROC, PROCESSENTRY32W)
        return _WIN32_APIS


def _deskmate_home() -> Path:
    return Path(os.environ.get("DESKMATE_HOME") or (Path.home() / ".deskmate"))


def _snapshot_processes_win():
    """Return {pid: (ppid, exe_name_lower)} via Win32 Toolhelp32 with ZERO subprocesses."""
    procs = {}
    if not IS_WIN:
        return procs
    try:
        import ctypes

        apis = _get_win32_apis()
        if not apis:
            return procs
        k32, _u32, _enum_t, PROCESSENTRY32W = apis

        TH32CS_SNAPPROCESS = 0x00000002
        INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

        snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
        if snap and snap != INVALID_HANDLE_VALUE:
            try:
                entry = PROCESSENTRY32W()
                entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
                if k32.Process32FirstW(snap, ctypes.byref(entry)):
                    while True:
                        pid = int(entry.th32ProcessID)
                        ppid = int(entry.th32ParentProcessID)
                        name = str(entry.szExeFile or "").lower()
                        procs[pid] = (ppid, name)
                        if not k32.Process32NextW(snap, ctypes.byref(entry)):
                            break
            finally:
                k32.CloseHandle(snap)
    except Exception:
        pass
    return procs


def _is_visible_app_window_win(u32, hwnd):
    """Return True if `hwnd` is a live, visible (or minimized-to-taskbar) top-level app window."""
    import ctypes
    import ctypes.wintypes as wt

    GW_OWNER = 4
    GWL_EXSTYLE = -20
    WS_EX_TOOLWINDOW = 0x00000080

    if not hwnd or not u32.IsWindow(hwnd) or not u32.IsWindowVisible(hwnd):
        return False
    if u32.GetWindow(hwnd, GW_OWNER):
        return False
    ex = u32.GetWindowLongW(hwnd, GWL_EXSTYLE)
    if ex & WS_EX_TOOLWINDOW:
        return False
    if u32.IsIconic(hwnd):
        return True
    rc = wt.RECT()
    if u32.GetWindowRect(hwnd, ctypes.byref(rc)):
        return (rc.right - rc.left) >= 120 and (rc.bottom - rc.top) >= 80
    return False


def _list_visible_windows_by_pid_win():
    """Return (desktop_accessible: bool, visible_hwnds_by_pid: dict[int, set[int]]).
    Uses kernel-atomic Win32 EnumWindows (NOT live Z-order GetWindow/GW_HWNDNEXT walking),
    so closing tooltips/IME popups/overlays mid-scan can NEVER truncate top-level enumeration.
    Minimized-to-taskbar windows still have IsWindowVisible=True and IsIconic=True, so minimizing
    ChatGPT Desktop NEVER triggers a false shutdown; hidden/tray/headless processes return False.
    """
    if not IS_WIN:
        return False, {}
    try:
        import ctypes
        import ctypes.wintypes as wt

        apis = _get_win32_apis()
        if not apis:
            return False, {}
        _k32, u32, WNDENUMPROC, _pe = apis

        total_windows = 0
        by_pid = {}

        def _enum_cb(hwnd, _lparam):
            nonlocal total_windows
            total_windows += 1
            try:
                if _is_visible_app_window_win(u32, hwnd):
                    pid = wt.DWORD()
                    u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                    if pid.value:
                        p = int(pid.value)
                        s = by_pid.get(p)
                        if s is None:
                            by_pid[p] = {int(hwnd)}
                        else:
                            s.add(int(hwnd))
            except Exception:
                pass
            return True

        cb_ref = WNDENUMPROC(_enum_cb)
        u32.EnumWindows(cb_ref, 0)
        return (total_windows > 0), by_pid
    except Exception:
        return False, {}


def _list_visible_window_pids_win():
    """Return (desktop_accessible: bool, pids_with_visible_app_window: set[int])."""
    accessible, by_pid = _list_visible_windows_by_pid_win()
    return accessible, set(by_pid.keys())


def _reconcile_cached_host_hwnds_win(host_key, live_host_pids, enumerated_by_pid):
    """Cross-verify host visibility with a direct O(1) kernel check on previously confirmed HWNDs.
    Immediately drops closed/hidden windows (zero shutdown lag), while preventing any transient
    enumeration miss on a live visible host window.
    """
    matched_pids = set()
    if not IS_WIN or not live_host_pids:
        with _KNOWN_HOST_HWNDS_LOCK:
            _KNOWN_HOST_HWNDS[host_key].clear()
        return matched_pids

    apis = _get_win32_apis()
    if not apis:
        return {p for p in live_host_pids if p in enumerated_by_pid}
    import ctypes
    import ctypes.wintypes as wt

    _k32, u32, _enum_t, _pe = apis

    fresh_map = {}
    for pid in live_host_pids:
        hwnds = enumerated_by_pid.get(pid)
        if hwnds:
            matched_pids.add(pid)
            for hwnd in hwnds:
                fresh_map[int(hwnd)] = pid

    with _KNOWN_HOST_HWNDS_LOCK:
        cache = _KNOWN_HOST_HWNDS[host_key]
        # Verify any previously known host HWND that wasn't already in fresh_map
        still_alive = {}
        for hwnd, cached_pid in list(cache.items()):
            if cached_pid not in live_host_pids:
                continue
            if hwnd in fresh_map:
                continue
            try:
                if _is_visible_app_window_win(u32, hwnd):
                    pid_out = wt.DWORD()
                    u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid_out))
                    if int(pid_out.value) == cached_pid:
                        still_alive[hwnd] = cached_pid
                        matched_pids.add(cached_pid)
            except Exception:
                pass
        cache.clear()
        cache.update(still_alive)
        cache.update(fresh_map)

    return matched_pids


def _has_ancestor_name(pid, procs, target_names, max_depth=6):
    cur = pid
    seen = {pid}
    for _ in range(max_depth):
        info = procs.get(cur)
        if not info:
            return False
        ppid = info[0]
        if not ppid or ppid in seen:
            return False
        seen.add(ppid)
        pinfo = procs.get(ppid)
        if not pinfo:
            return False
        if pinfo[1] in target_names:
            return True
        cur = ppid
    return False


def detect_installed_hosts(ttl=15.0):
    """Detect whether ChatGPT Desktop / Codex adapter is installed (returns {'codex': bool})."""
    now = time.time()
    cached = _INSTALLED_CACHE.get("data")
    if cached is not None and (now - _INSTALLED_CACHE.get("ts", 0.0) < ttl):
        return dict(cached)

    home = Path.home()
    db_home = _deskmate_home()
    codex_homes = []
    if os.environ.get("CODEX_HOME"):
        codex_homes.append(Path(os.environ["CODEX_HOME"]))

    try:
        pfile = db_home / "paths.json"
        if pfile.is_file():
            pdata = json.loads(pfile.read_text(encoding="utf-8-sig"))
            if isinstance(pdata, dict):
                ch = (pdata.get("codex") or {}).get("codexHome")
                if ch:
                    codex_homes.append(Path(ch))
    except Exception:
        pass

    codex_homes.append(home / ".codex")
    has_codex = False
    for ch in codex_homes:
        if (ch / "skills" / "deskmate").is_dir():
            has_codex = True
            break
        toml_p = ch / "config.toml"
        if toml_p.is_file():
            try:
                if "[mcp_servers.deskmate]" in toml_p.read_text(encoding="utf-8-sig", errors="ignore"):
                    has_codex = True
                    break
            except Exception:
                pass

    # Standalone DeskMate-Codex watcher always watches Codex in installed or direct dev mode
    result = {"codex": True if not has_codex else has_codex}
    _INSTALLED_CACHE["ts"] = now
    _INSTALLED_CACHE["data"] = dict(result)
    return result


def list_host_pids():
    """Return {'codex': set[int]} with ALL matching ChatGPT Desktop / Codex PIDs (zero subprocesses)."""
    codex_pids = set()

    if IS_WIN:
        procs = _snapshot_processes_win()
        for pid, (_ppid, name) in procs.items():
            if name in CODEX_PROC_NAMES_WIN:
                codex_pids.add(pid)
    elif IS_LINUX:
        try:
            my_uid = os.getuid()
            for ent in os.scandir("/proc"):
                if not ent.name.isdigit():
                    continue
                try:
                    if ent.stat().st_uid != my_uid:
                        continue
                    comm = Path(ent.path, "comm").read_text(encoding="utf-8", errors="ignore").strip().lower()
                    if comm in CODEX_PROC_NAMES_LINUX:
                        codex_pids.add(int(ent.name))
                except Exception:
                    continue
        except Exception:
            pass
    elif IS_MAC:
        try:
            res = subprocess.run(
                ["ps", "-ax", "-o", "pid=,comm="],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=1.2,
            )
            for ln in (res.stdout or "").splitlines():
                parts = ln.strip().split(None, 1)
                if len(parts) < 2 or not parts[0].isdigit():
                    continue
                bn = Path(parts[1].strip()).name.lower()
                if bn in CODEX_PROC_NAMES_LINUX:
                    codex_pids.add(int(parts[0]))
        except Exception:
            pass

    return {"codex": codex_pids}


def inspect_active_gui_hosts(installed_only=True, previous_host_pids=()):
    """Distinguish true interactive ChatGPT Desktop / Codex GUI windows from headless/CLI/helper processes."""
    installed = detect_installed_hosts()
    all_codex = set()
    root_codex = set()
    win_codex = set()
    desktop_accessible = False

    if IS_WIN:
        procs = _snapshot_processes_win()
        if not procs:
            # An empty Toolhelp snapshot on Windows means enumeration failed. Both
            # monitors retry on the next poll without acting on this sample.
            raise OSError("Windows process snapshot unavailable")
        gui_codex_all = set()
        for pid, (_ppid, name) in procs.items():
            if name in CODEX_PROC_NAMES_WIN:
                all_codex.add(pid)
                if name in CODEX_GUI_PROC_NAMES_WIN:
                    gui_codex_all.add(pid)

        for pid in gui_codex_all:
            if not _has_ancestor_name(pid, procs, CODEX_PROC_NAMES_WIN):
                root_codex.add(pid)

        desktop_accessible, visible_by_pid = _list_visible_windows_by_pid_win()
        if desktop_accessible:
            win_codex = _reconcile_cached_host_hwnds_win("codex", gui_codex_all, visible_by_pid)
    elif IS_LINUX:
        try:
            my_uid = os.getuid()
            linux_procs = {}
            for ent in os.scandir("/proc"):
                if not ent.name.isdigit():
                    continue
                try:
                    if ent.stat().st_uid != my_uid:
                        continue
                    pid = int(ent.name)
                    comm = Path(ent.path, "comm").read_text(encoding="utf-8", errors="ignore").strip().lower()
                    ppid = 0
                    stat_txt = Path(ent.path, "stat").read_text(encoding="utf-8", errors="ignore")
                    rp = stat_txt.rfind(")")
                    if rp != -1:
                        parts = stat_txt[rp + 2:].split()
                        if len(parts) >= 2 and parts[1].isdigit():
                            ppid = int(parts[1])
                    linux_procs[pid] = (ppid, comm)
                except Exception:
                    continue
            for pid, (_ppid, comm) in linux_procs.items():
                if comm in CODEX_PROC_NAMES_LINUX:
                    all_codex.add(pid)
            for pid in all_codex:
                comm = linux_procs[pid][1]
                if comm in CODEX_GUI_PROC_NAMES_LINUX and not _has_ancestor_name(pid, linux_procs, CODEX_PROC_NAMES_LINUX):
                    root_codex.add(pid)
        except Exception:
            pass
    elif IS_MAC:
        try:
            res = subprocess.run(
                ["ps", "-ax", "-o", "pid=,ppid=,comm="],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="ignore",
                timeout=1.2,
            )
            mac_procs = {}
            for ln in (res.stdout or "").splitlines():
                parts = ln.strip().split(None, 2)
                if len(parts) < 3 or not parts[0].isdigit() or not parts[1].isdigit():
                    continue
                pid, ppid = int(parts[0]), int(parts[1])
                bn = Path(parts[2].strip()).name.lower()
                mac_procs[pid] = (ppid, bn)
            for pid, (_ppid, bn) in mac_procs.items():
                if bn in CODEX_PROC_NAMES_LINUX:
                    all_codex.add(pid)
            for pid in all_codex:
                bn = mac_procs[pid][1]
                if bn in CODEX_GUI_PROC_NAMES_LINUX and not _has_ancestor_name(pid, mac_procs, CODEX_PROC_NAMES_LINUX):
                    root_codex.add(pid)
        except Exception:
            pass

    active_codex = set(win_codex) if desktop_accessible else set(root_codex)
    running_codex = active_codex
    if IS_WIN:
        # A confirmed window owner stays the same ChatGPT.exe when its last HWND
        # is hidden or destroyed. Keep every live owner across multi-window polls.
        running_codex = win_codex | gui_codex_all.intersection(previous_host_pids)
        if not running_codex and not previous_host_pids:
            # Cold start while already in the tray: Electron's main process owns
            # helper processes. A lone orphaned crashpad/renderer is not a host.
            gui_parents = {procs[pid][0] for pid in gui_codex_all}
            running_codex.update(root_codex & gui_parents)
        if not desktop_accessible:
            active_codex = running_codex
    if installed_only and not installed.get("codex", True):
        active_codex = set()
        running_codex = set()

    return {
        "allPids": {"codex": all_codex},
        "rootPids": {"codex": root_codex},
        "windowPids": {"codex": win_codex},
        "desktopAccessible": desktop_accessible,
        "installed": installed,
        "active": {"codex": active_codex},
        "running": {"codex": running_codex},
    }


def wait_for_any_pid_exit_win(pids, timeout_ms=150):
    """Kernel-level zero-CPU wait until ANY pid in `pids` terminates or `timeout_ms` elapses.
    Returns True if a process actually signaled exited, False on timeout or error.
    """
    if not IS_WIN or not pids:
        time.sleep(max(0.02, float(timeout_ms) / 1000.0))
        return False
    try:
        import ctypes.wintypes as wt

        apis = _get_win32_apis()
        if not apis:
            time.sleep(max(0.02, float(timeout_ms) / 1000.0))
            return False
        k32, _u32, _enum_t, _pe = apis

        SYNCHRONIZE = 0x00100000
        WAIT_OBJECT_0 = 0x00000000
        MAXIMUM_WAIT_OBJECTS = 64

        handles = []
        missing_any = False
        access_denied_any = False
        import ctypes as _ct

        for pid in list(pids)[:MAXIMUM_WAIT_OBJECTS]:
            h = k32.OpenProcess(SYNCHRONIZE, False, int(pid))
            if h:
                handles.append(h)
            else:
                err = _ct.get_last_error()
                if err == 5:  # ERROR_ACCESS_DENIED (host running elevated as Administrator) -> never hot-spin!
                    access_denied_any = True
                else:
                    missing_any = True
        if not handles:
            if missing_any and not access_denied_any:
                return True
            time.sleep(max(0.02, float(timeout_ms) / 1000.0))
            return False
        try:
            arr = (wt.HANDLE * len(handles))(*handles)
            res = k32.WaitForMultipleObjects(len(handles), arr, False, max(10, int(timeout_ms)))
            return WAIT_OBJECT_0 <= res < (WAIT_OBJECT_0 + len(handles))
        finally:
            for h in handles:
                k32.CloseHandle(h)
    except Exception:
        time.sleep(max(0.02, float(timeout_ms) / 1000.0))
        return False


def is_deskmate_running():
    """Sub-millisecond check whether DeskMate-Codex floating app / local Hub is already running."""
    if IS_WIN:
        try:
            import ctypes
            import ctypes.wintypes as wt

            SYNCHRONIZE = 0x00100000
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.OpenMutexW.argtypes = [wt.DWORD, wt.BOOL, wt.LPCWSTR]
            k32.OpenMutexW.restype = wt.HANDLE
            k32.CloseHandle.argtypes = [wt.HANDLE]
            k32.CloseHandle.restype = wt.BOOL
            for mname in (f"Local\\DeskMate_Codex_SingleInstance_{int(PORT)}",):
                h = k32.OpenMutexW(SYNCHRONIZE, False, mname)
                if h:
                    k32.CloseHandle(h)
                    return True
        except Exception:
            pass
    else:
        try:
            import fcntl

            for lock_path in (
                _deskmate_home() / f"instance_codex_{int(PORT)}.lock",
            ):
                if lock_path.exists():
                    fd = os.open(str(lock_path), os.O_RDWR)
                    try:
                        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        fcntl.flock(fd, fcntl.LOCK_UN)
                    except OSError:
                        return True
                    finally:
                        os.close(fd)
        except Exception:
            pass

    # Fast non-blocking loopback port check (60ms max)
    try:
        with socket.create_connection((HOST, PORT), timeout=0.06):
            return True
    except Exception:
        return False


def _acquire_watcher_single_instance():
    global _WATCHER_MUTEX_HANDLE, _WATCHER_LOCK_FD
    if IS_WIN:
        try:
            import ctypes
            import ctypes.wintypes as wt

            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.CreateMutexW.argtypes = [wt.LPVOID, wt.BOOL, wt.LPCWSTR]
            k32.CreateMutexW.restype = wt.HANDLE
            k32.CloseHandle.argtypes = [wt.HANDLE]
            k32.CloseHandle.restype = wt.BOOL
            h = k32.CreateMutexW(None, False, "Local\\DeskMate_Codex_HostWatcher_Mutex_v1")
            if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
                if h:
                    k32.CloseHandle(h)
                return False
            _WATCHER_MUTEX_HANDLE = h
            return True
        except Exception:
            return True
    else:
        try:
            import fcntl

            lock_path = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp") / "deskmate_codex_host_watcher.lock"
            fd = os.open(str(lock_path), os.O_CREAT | os.O_RDWR, 0o600)
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                os.close(fd)
                return False
            os.ftruncate(fd, 0)
            os.write(fd, str(os.getpid()).encode("ascii"))
            _WATCHER_LOCK_FD = fd
            return True
        except Exception:
            return True


def _resolve_launch_cmd(start_dock=True):
    db_home = _deskmate_home()
    here = Path(__file__).resolve().parent
    roots = [
        here.parent,
        db_home / "runtime",
    ]
    dock_args = ["--start-dock"] if start_dock else []

    if IS_WIN:
        if getattr(sys, "frozen", False) and Path(sys.executable).name.lower() == "deskmate.exe":
            return [str(Path(sys.executable).resolve()), "--host", HOST, "--port", str(PORT), *dock_args]
        for r in roots:
            exe = r / "bin" / "DeskMate.exe"
            if exe.is_file():
                return [str(exe), "--host", HOST, "--port", str(PORT), *dock_args]

    py_bin = sys.executable
    if IS_WIN and Path(py_bin).name.lower() == "pythonw.exe":
        py_alt = Path(py_bin).with_name("python.exe")
        if py_alt.is_file():
            py_bin = str(py_alt)
    for r in roots:
        desk_py = r / "desktop" / "avatar_desktop.py"
        if desk_py.is_file():
            return [py_bin, str(desk_py), "--host", HOST, "--port", str(PORT), *dock_args]
    return None


def _spawn_deskmate(platform_hint="codex"):
    db_home = _deskmate_home()
    # Respect transient installer lock so upgrades NEVER race and lock DeskMate.exe!
    inst_lock = db_home / ".installing"
    try:
        if inst_lock.is_file() and (time.time() - inst_lock.stat().st_mtime) < 90.0:
            return False
    except Exception:
        pass
    stopped_file = db_home / "stopped_codex.json"
    host_file = db_home / "host_codex.json"

    try:
        if stopped_file.is_file():
            stopped_file.unlink()
    except Exception:
        pass

    if platform_hint == "codex":
        try:
            db_home.mkdir(parents=True, exist_ok=True)
            tmp_hf = host_file.with_name(f".{host_file.name}.{os.getpid()}.tmp")
            tmp_hf.write_text(json.dumps({"platform": "codex"}, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(tmp_hf, host_file)
        except Exception:
            pass

    cmd = _resolve_launch_cmd(start_dock=True)
    if not cmd:
        return False

    try:
        if IS_WIN:
            is_gui_exe = Path(cmd[0]).name.lower() == "deskmate.exe"
            flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
            if not is_gui_exe:
                flags |= getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
            subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=flags,
            )
        else:
            subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
                close_fds=True,
            )
        return True
    except Exception:
        return False


def _is_stopped_for_host(host_key, cur_pids):
    """Return True only if user explicitly quit DeskMate-Codex during this EXACT live host process set."""
    stopped_file = _deskmate_home() / "stopped_codex.json"
    if not stopped_file.is_file():
        return False
    try:
        data = json.loads(stopped_file.read_text(encoding="utf-8-sig"))
    except Exception:
        return False
    if not isinstance(data, dict) or not data.get("stoppedByUser"):
        return False

    if host_key == "codex":
        stopped_pids = set(int(x) for x in (data.get("stoppedForCodexPids") or []) if str(x).isdigit())
        if stopped_pids:
            # Same ChatGPT Desktop run still alive -> respect user's Quit!
            if cur_pids & stopped_pids:
                return True
            # All stopped ChatGPT PIDs exited and new ones started -> ChatGPT restarted! Allow wake!
            return False
        # Legacy stopped.json without stoppedForCodexPids: respect for 5s debounce only if stopped just now
        return (time.time() - float(data.get("stoppedAt") or 0)) < 5.0

    return False


_LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def request_deskmate_shutdown(force_after_sec=1.5):
    """Gracefully shut down DeskMate when all host apps have exited (byUser=False -> never writes stopped.json)."""
    url = f"http://{HOST}:{PORT}/api/window/quit"
    payload = json.dumps({"byUser": False, "reason": "host_exited", "immediate": True}).encode("utf-8")
    try:
        req = urllib.request.Request(
            url,
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with _LOCAL_OPENER.open(req, timeout=0.8) as resp:
            resp.read()
    except Exception:
        pass

    deadline = time.time() + max(0.35, float(force_after_sec))
    while time.time() < deadline:
        if not is_deskmate_running():
            return True
        time.sleep(0.1)

    # Fallback clean termination only if HTTP shutdown did not exit in time
    if is_deskmate_running():
        _terminate_deskmate_fallback()
    return not is_deskmate_running()


def _terminate_deskmate_fallback():
    """Emergency fallback if DeskMate-Codex UI froze during host-exit shutdown (ONLY touches Codex runtime DeskMate.exe)."""
    if IS_WIN:
        try:
            import ctypes
            import ctypes.wintypes as wt

            TH32CS_SNAPPROCESS = 0x00000002
            PROCESS_TERMINATE = 0x0001
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

            class PROCESSENTRY32W(ctypes.Structure):
                _fields_ = [
                    ("dwSize", wt.DWORD),
                    ("cntUsage", wt.DWORD),
                    ("th32ProcessID", wt.DWORD),
                    ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
                    ("th32ModuleID", wt.DWORD),
                    ("cntThreads", wt.DWORD),
                    ("th32ParentProcessID", wt.DWORD),
                    ("pcPriClassBase", ctypes.c_long),
                    ("dwFlags", wt.DWORD),
                    ("szExeFile", wt.WCHAR * 260),
                ]

            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            k32.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
            k32.CreateToolhelp32Snapshot.restype = wt.HANDLE
            k32.Process32FirstW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
            k32.Process32FirstW.restype = wt.BOOL
            k32.Process32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
            k32.Process32NextW.restype = wt.BOOL
            k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
            k32.OpenProcess.restype = wt.HANDLE
            k32.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
            k32.QueryFullProcessImageNameW.restype = wt.BOOL
            k32.TerminateProcess.argtypes = [wt.HANDLE, wt.UINT]
            k32.TerminateProcess.restype = wt.BOOL
            k32.CloseHandle.argtypes = [wt.HANDLE]
            k32.CloseHandle.restype = wt.BOOL

            allowed_exes = {
                str((_deskmate_home() / "runtime" / "bin" / "DeskMate.exe").resolve()).lower(),
                str(Path(__file__).resolve().with_name("DeskMate.exe")).lower(),
            }
            my_pid = os.getpid()
            snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
            if snap and snap != INVALID_HANDLE_VALUE:
                try:
                    entry = PROCESSENTRY32W()
                    entry.dwSize = ctypes.sizeof(PROCESSENTRY32W)
                    if k32.Process32FirstW(snap, ctypes.byref(entry)):
                        while True:
                            name = str(entry.szExeFile or "").lower()
                            pid = int(entry.th32ProcessID)
                            if name == "deskmate.exe" and pid != my_pid:
                                hp = k32.OpenProcess(PROCESS_TERMINATE | PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
                                if hp:
                                    try:
                                        buf = ctypes.create_unicode_buffer(520)
                                        sz = wt.DWORD(520)
                                        img_path = ""
                                        if k32.QueryFullProcessImageNameW(hp, 0, buf, ctypes.byref(sz)):
                                            img_path = buf.value.lower()
                                        if img_path in allowed_exes:
                                            k32.TerminateProcess(hp, 0)
                                    finally:
                                        k32.CloseHandle(hp)
                            if not k32.Process32NextW(snap, ctypes.byref(entry)):
                                break
                finally:
                    k32.CloseHandle(snap)
        except Exception:
            pass
    elif IS_LINUX:
        try:
            my_uid = os.getuid()
            my_pid = os.getpid()
            desktop_script = str((_deskmate_home() / "runtime" / "desktop" / "avatar_desktop.py").resolve())
            for ent in os.scandir("/proc"):
                if not ent.name.isdigit():
                    continue
                pid = int(ent.name)
                if pid == my_pid:
                    continue
                try:
                    if ent.stat().st_uid != my_uid:
                        continue
                    argv = os.fsdecode(Path(ent.path, "cmdline").read_bytes()).split("\0")
                    script = next((arg for arg in argv[1:] if arg not in ("-B", "-u", "-I")), "")
                    if Path(argv[0]).name.startswith("python") and script == desktop_script and "--watch-host" not in argv:
                        os.kill(pid, 15)
                except Exception:
                    continue
        except Exception:
            pass


def run_watcher(poll_interval=1.2, once=False):
    if not once and not _acquire_watcher_single_instance():
        return

    host_pids = set()
    last_spawn_at = 0.0
    while True:
        try:
            info = inspect_active_gui_hosts(previous_host_pids=host_pids)
            running = info["running"]["codex"]
            if host_pids and not running:
                # A host exit must not be persisted as a user quit.
                try:
                    (_deskmate_home() / "stopped_codex.json").unlink(missing_ok=True)
                except OSError:
                    pass
                if is_deskmate_running():
                    request_deskmate_shutdown(force_after_sec=0.8)
            elif info["active"]["codex"]:
                now = time.monotonic()
                if (
                    now - last_spawn_at >= 5.0
                    and not is_deskmate_running()
                    and not _is_stopped_for_host("codex", info["allPids"]["codex"])
                ):
                    if _spawn_deskmate("codex"):
                        last_spawn_at = now
            host_pids = running
        except Exception:
            pass

        if once:
            break
        if host_pids and IS_WIN:
            wait_for_any_pid_exit_win(host_pids, timeout_ms=250)
        elif host_pids:
            time.sleep(0.25)
        else:
            time.sleep(max(0.5, float(poll_interval)))


if __name__ == "__main__":
    run_watcher()

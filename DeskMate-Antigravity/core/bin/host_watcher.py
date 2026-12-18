#!/usr/bin/env python3
"""
DeskMate Ultra-Lightweight Antigravity Host Auto-Launch Watcher (Windows, Linux, macOS)
Pure Python 3 standard library — zero external dependencies, zero subprocess polling.

Observes Antigravity desktop launches (Antigravity.exe / antigravity) via Win32 Toolhelp32 / Linux /proc:
  - Whenever Antigravity starts or restarts with a visible top-level window, DeskMate's floating
    launcher orb (`--start-dock`) automatically pops up within ~2 seconds!
  - Whenever all visible Antigravity windows close, DeskMate shuts down cleanly (byUser=False).
  - If the user explicitly quits DeskMate (`stopped.json` records `stoppedForAgyPids` & `stoppedForLsAddress`),
    the watcher strictly respects that choice until Antigravity actually restarts!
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
    PORT = int(os.environ.get("DESKMATE_PORT") or os.environ.get("AGENT_AVATAR_PORT", "17890"))
except Exception:
    PORT = 17890

AGY_PROC_NAMES_WIN = {"antigravity.exe"}
AGY_LS_PROC_NAMES_WIN = {"language_server.exe"}
AGY_PROC_NAMES_LINUX = {"antigravity"}

_WATCHER_MUTEX_HANDLE = None
_WATCHER_LOCK_FD = None
_INSTALLED_CACHE = {"ts": 0.0, "data": None}
_WIN32_APIS = None
_WIN32_APIS_LOCK = threading.Lock()
_KNOWN_HOST_HWNDS = {"antigravity": {}}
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
    Antigravity NEVER triggers a false shutdown; hidden/tray/headless processes return False.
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
    """Detect whether Antigravity DeskMate plugin is installed."""
    now = time.time()
    cached = _INSTALLED_CACHE.get("data")
    if cached is not None and (now - _INSTALLED_CACHE.get("ts", 0.0) < ttl):
        return dict(cached)

    home = Path.home()
    db_home = _deskmate_home()
    agy_plugin_dirs = []
    cfg_dir_env = os.environ.get("ANTIGRAVITY_CONFIG_DIR") or os.environ.get("GEMINI_CONFIG_DIR")
    if cfg_dir_env:
        agy_plugin_dirs.append(Path(cfg_dir_env) / "plugins" / "deskmate")

    try:
        pfile = db_home / "paths.json"
        if pfile.is_file():
            pdata = json.loads(pfile.read_text(encoding="utf-8-sig"))
            if isinstance(pdata, dict):
                ap = (pdata.get("antigravity") or {}).get("pluginDir")
                if ap:
                    agy_plugin_dirs.append(Path(ap))
    except Exception:
        pass

    agy_plugin_dirs.append(home / ".gemini" / "config" / "plugins" / "deskmate")
    has_agy = any((d / "plugin.json").is_file() for d in agy_plugin_dirs)
    result = {"antigravity": True if not has_agy else has_agy}
    _INSTALLED_CACHE["ts"] = now
    _INSTALLED_CACHE["data"] = dict(result)
    return result


def list_host_pids():
    """Return {'antigravity': set[int]} with ALL matching Antigravity PIDs (zero subprocesses)."""
    agy_pids = set()

    if IS_WIN:
        procs = _snapshot_processes_win()
        for pid, (_ppid, name) in procs.items():
            if name in AGY_PROC_NAMES_WIN:
                agy_pids.add(pid)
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
                    if comm in AGY_PROC_NAMES_LINUX:
                        agy_pids.add(int(ent.name))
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
                if bn in AGY_PROC_NAMES_LINUX:
                    agy_pids.add(int(parts[0]))
        except Exception:
            pass

    return {"antigravity": agy_pids}


def inspect_active_gui_hosts(installed_only=True):
    """Distinguish true interactive Antigravity GUI windows from headless/helper/agy-node child processes."""
    installed = detect_installed_hosts()
    all_agy = set()
    root_agy = set()
    ls_pids = set()
    win_agy = set()
    desktop_accessible = False

    if IS_WIN:
        procs = _snapshot_processes_win()
        for pid, (_ppid, name) in procs.items():
            if name in AGY_PROC_NAMES_WIN:
                all_agy.add(pid)
            elif name in AGY_LS_PROC_NAMES_WIN:
                ls_pids.add(pid)

        # True root GUI processes: exclude Electron child helpers and `agy-node` sidecar runners
        for pid in all_agy:
            if not _has_ancestor_name(pid, procs, AGY_PROC_NAMES_WIN | AGY_LS_PROC_NAMES_WIN):
                root_agy.add(pid)

        # Keep only language_server.exe children belonging to Antigravity
        ls_pids = {pid for pid in ls_pids if _has_ancestor_name(pid, procs, AGY_PROC_NAMES_WIN, max_depth=3)}

        desktop_accessible, visible_by_pid = _list_visible_windows_by_pid_win()
        if desktop_accessible:
            win_agy = _reconcile_cached_host_hwnds_win("antigravity", all_agy, visible_by_pid)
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
                if comm in AGY_PROC_NAMES_LINUX:
                    all_agy.add(pid)
            for pid in all_agy:
                if not _has_ancestor_name(pid, linux_procs, AGY_PROC_NAMES_LINUX):
                    root_agy.add(pid)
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
                if bn in AGY_PROC_NAMES_LINUX:
                    all_agy.add(pid)
            for pid in all_agy:
                if not _has_ancestor_name(pid, mac_procs, AGY_PROC_NAMES_LINUX):
                    root_agy.add(pid)
        except Exception:
            pass

    active_agy = set(win_agy) if desktop_accessible else set(root_agy)
    if installed_only and not installed.get("antigravity", True):
        active_agy = set()

    return {
        "allPids": {"antigravity": all_agy},
        "rootPids": {"antigravity": root_agy},
        "windowPids": {"antigravity": win_agy},
        "lsPids": ls_pids,
        "desktopAccessible": desktop_accessible,
        "installed": installed,
        "active": {"antigravity": active_agy},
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
    """Sub-millisecond check whether DeskMate floating app / local Hub is already running."""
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
            for mname in (f"Local\\DeskMate_SingleInstance_{int(PORT)}", "Local\\DeskMate_SingleInstance_Mutex_v1"):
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
                _deskmate_home() / f"instance_{int(PORT)}.lock",
                Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp") / "deskmate_single_instance.lock",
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
            h = k32.CreateMutexW(None, False, "Local\\DeskMate_HostWatcher_Mutex_v1")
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

            lock_path = Path(os.environ.get("XDG_RUNTIME_DIR") or "/tmp") / "deskmate_host_watcher.lock"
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
    home = Path.home()
    here = Path(__file__).resolve().parent
    roots = [
        here.parent,
        home / ".gemini" / "config" / "plugins" / "deskmate",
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


def _spawn_deskmate(platform_hint="antigravity"):
    db_home = _deskmate_home()
    # Respect transient installer lock so upgrades NEVER race and lock DeskMate.exe!
    inst_lock = db_home / ".installing"
    try:
        if inst_lock.is_file() and (time.time() - inst_lock.stat().st_mtime) < 90.0:
            return False
    except Exception:
        pass
    stopped_file = db_home / "stopped.json"
    host_file = db_home / "host.json"

    try:
        if stopped_file.is_file():
            stopped_file.unlink()
    except Exception:
        pass

    if platform_hint == "antigravity":
        try:
            db_home.mkdir(parents=True, exist_ok=True)
            tmp_hf = host_file.with_name(f".{host_file.name}.{os.getpid()}.tmp")
            tmp_hf.write_text(json.dumps({"platform": "antigravity"}, ensure_ascii=False, indent=2), encoding="utf-8")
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
    """Return True only if user explicitly quit DeskMate during this EXACT live host process set."""
    stopped_file = _deskmate_home() / "stopped.json"
    if not stopped_file.is_file():
        return False
    try:
        data = json.loads(stopped_file.read_text(encoding="utf-8-sig"))
    except Exception:
        return False
    if not isinstance(data, dict) or not data.get("stoppedByUser"):
        return False

    if host_key == "antigravity":
        stopped_pids = set(int(x) for x in (data.get("stoppedForAgyPids") or []) if str(x).isdigit())
        if stopped_pids and (cur_pids & stopped_pids):
            return True
        stopped_addr = str(data.get("stoppedForLsAddress") or "").strip()
        if stopped_addr:
            try:
                raw_addr = stopped_addr.split("://", 1)[1].split("/", 1)[0] if stopped_addr.startswith(("http://", "https://")) else stopped_addr
                host_part, port_part = raw_addr.rsplit(":", 1)
                with socket.create_connection((host_part, int(port_part)), timeout=0.12):
                    return True
            except Exception:
                return False
        return False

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
    """Emergency fallback if DeskMate UI froze during host-exit shutdown (never touches host apps)."""
    if IS_WIN:
        try:
            import ctypes

            apis = _get_win32_apis()
            if not apis:
                return
            k32, _u32, _enum_t, PROCESSENTRY32W = apis

            TH32CS_SNAPPROCESS = 0x00000002
            PROCESS_TERMINATE = 0x0001
            INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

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
                                hp = k32.OpenProcess(PROCESS_TERMINATE, False, pid)
                                if hp:
                                    k32.TerminateProcess(hp, 0)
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
            for ent in os.scandir("/proc"):
                if not ent.name.isdigit():
                    continue
                pid = int(ent.name)
                if pid == my_pid:
                    continue
                try:
                    if ent.stat().st_uid != my_uid:
                        continue
                    cmdline = Path(ent.path, "cmdline").read_bytes().decode("utf-8", errors="ignore")
                    if "avatar_desktop.py" in cmdline and "--watch-host" not in cmdline:
                        os.kill(pid, 15)
                except Exception:
                    continue
        except Exception:
            pass


def run_watcher(poll_interval=1.2, exit_grace_sec=0.55, once=False):
    if not once and not _acquire_watcher_single_instance():
        return

    prev_agy = set()
    saw_any_host = False
    hosts_gone_since = None
    consecutive_misses = 0
    last_spawn_at = 0.0
    last_shutdown_at = 0.0
    last_shutdown_pids = set()

    while True:
        wait_root_pids = set()
        fast_sleep = False
        try:
            info = inspect_active_gui_hosts(installed_only=True)
            cur_agy = info["active"]["antigravity"]
            all_agy = info["allPids"]["antigravity"]
            root_pids = info["rootPids"]["antigravity"]
            cur_any = bool(cur_agy)
            now = time.time()

            if cur_any:
                saw_any_host = True
                hosts_gone_since = None
                consecutive_misses = 0
                wait_root_pids = root_pids | cur_agy

                in_shutdown_cooldown = (now - last_shutdown_at) < 3.0
                fresh_after_shutdown = bool(cur_agy - last_shutdown_pids)
                agy_fresh = bool(cur_agy) and (not prev_agy or bool(cur_agy - prev_agy))

                if (
                    now - last_spawn_at >= 5.0
                    and (not in_shutdown_cooldown or fresh_after_shutdown)
                    and not is_deskmate_running()
                ):
                    if agy_fresh or not _is_stopped_for_host("antigravity", all_agy or cur_agy):
                        if not _is_stopped_for_host("antigravity", all_agy or cur_agy):
                            if _spawn_deskmate("antigravity"):
                                last_spawn_at = now
            else:
                if saw_any_host:
                    consecutive_misses += 1
                    fast_sleep = True
                    if hosts_gone_since is None:
                        hosts_gone_since = now
                    gone_elapsed = now - hosts_gone_since
                    all_roots_gone = not bool(root_pids)
                    if (gone_elapsed >= float(exit_grace_sec) and consecutive_misses >= 3) or (
                        all_roots_gone and gone_elapsed >= 0.16
                    ):
                        if all_roots_gone:
                            stopped_file = _deskmate_home() / "stopped.json"
                            try:
                                if stopped_file.is_file():
                                    stopped_file.unlink()
                            except Exception:
                                pass
                        if (now - last_shutdown_at >= 2.0) and is_deskmate_running():
                            request_deskmate_shutdown()
                            last_shutdown_at = time.time()
                            last_shutdown_pids = set(prev_agy)
                        saw_any_host = False
                        hosts_gone_since = None
                        consecutive_misses = 0
                        fast_sleep = False

            prev_agy = cur_agy
        except Exception:
            pass

        if once:
            break
        if fast_sleep:
            time.sleep(0.14)
        elif wait_root_pids and IS_WIN:
            wait_for_any_pid_exit_win(wait_root_pids, timeout_ms=350)
        elif wait_root_pids:
            time.sleep(0.35)
        else:
            time.sleep(max(0.5, float(poll_interval)))


if __name__ == "__main__":
    run_watcher()

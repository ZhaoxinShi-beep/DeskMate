#!/usr/bin/env python3
"""
DeskMate-Codex ChatGPT Desktop Composer Automation Helper (Windows primary, macOS/Linux graceful fallback)

Solves two real-world ChatGPT Desktop UX limitations on user-initiated file-drop / avatar customization:
  1. New Session (`codex://threads/new?prompt=...`): ChatGPT Desktop pre-fills the composer and focuses
     the caret but waits for manual submission. Once `ChatGPT.exe` is confirmed foreground and the prompt
     is populated, this helper submits it cleanly (UI Automation Send button Invoke -> verified Win32 Enter).
  2. Continue in Current Session (`mode="continue"`): `codex://threads/<id>` cannot carry a prompt.
     This helper brings the active `ChatGPT.exe` window to the foreground, focuses the live conversation's
     composer via Windows UI Automation (with safe `WindowFromPoint` fallback), pastes the prompt while
     preserving/restoring the user's clipboard, and submits cleanly.

Safety Guarantees:
  - Strictly binds to real `ChatGPT.exe` top-level windows (verified by Process ID, never browser tabs).
  - Never sends `Ctrl+V` or `Enter` unless `GetForegroundWindow()` is verified to be `ChatGPT.exe`.
  - Waits for modifier keys (`Shift`/`Ctrl`/`Alt`, e.g. from `Shift+Enter` drop shortcut) to be released
    before sending `Enter`, preventing accidental newline insertion.
  - Preserves and restores the user's previous clipboard Unicode text.
"""

import ctypes
import os
import sys
import threading
import time
from pathlib import Path

sys.dont_write_bytecode = True

IS_WIN = sys.platform == "win32"

if IS_WIN:
    import ctypes.wintypes as wt
else:
    wt = None

_UIA_MOD = None
_UIA_INIT_DONE = False
_UIA_LOCK = threading.Lock()
_LOG_LOCK = threading.Lock()

# Localized & English accessible button labels for ChatGPT Desktop's Send vs non-Send buttons
_STOP_KEYWORDS = (
    "stop",
    "abort",
    "停止",
    "中断",
    "终止",
    "取消生成",
)
_STOP_EXCLUDE_KEYWORDS = (
    "send",
    "submit",
    "发送",
    "提交",
    "voice",
    "dictat",
    "mic",
    "audio",
    "record",
    "attach",
    "upload",
    "file",
    "plus",
    "add",
    "approve",
    "model",
    "reasoning",
    "effort",
    "gpt",
    "luna",
    "close",
    "minimize",
    "maximize",
    "sidebar",
    "语音",
    "听写",
    "麦克风",
    "录音",
    "附件",
    "上传",
    "文件",
    "添加",
    "批准",
    "模型",
    "插件",
    "项目",
    "推理",
    "轻度",
    "标准",
    "深度",
    "关闭",
    "最小化",
    "最大化",
    "新聊天",
)
_SEND_KEYWORDS = (
    "send",
    "submit",
    "发送",
    "提交",
    "送出",
)
_NON_SEND_KEYWORDS = (
    "stop",
    "cancel",
    "voice",
    "dictat",
    "mic",
    "audio",
    "record",
    "attach",
    "upload",
    "file",
    "plus",
    "add",
    "approve",
    "model",
    "停止",
    "取消",
    "语音",
    "听写",
    "麦克风",
    "录音",
    "附件",
    "上传",
    "文件",
    "添加",
    "批准",
    "模型",
    "插件",
    "项目",
    "推理",
    "轻度",
    "标准",
    "深度",
    "reasoning",
    "effort",
    "gpt",
    "luna",
)


def _deskmate_home() -> Path:
    return Path(os.environ.get("DESKMATE_HOME") or (Path.home() / ".deskmate")).expanduser()


def _debug_log(msg: str):
    """Append a lightweight diagnostic line to ~/.deskmate/codex_driver.log (auto-trimmed to last 120 lines)."""
    try:
        log_path = _deskmate_home() / "codex_driver.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        line = f"[{ts}] {msg}\n"
        with _LOG_LOCK:
            lines = []
            if log_path.is_file():
                try:
                    lines = log_path.read_text(encoding="utf-8", errors="ignore").splitlines(keepends=True)
                except Exception:
                    lines = []
            lines.append(line)
            if len(lines) > 120:
                lines = lines[-120:]
            log_path.write_text("".join(lines), encoding="utf-8")
    except Exception:
        pass


# =============================================================================
# Win32 Structures & Low-Level Helpers (64-bit & 32-bit ABI safe)
# =============================================================================

if IS_WIN:
    ULONG_PTR = ctypes.c_uint64 if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_uint32

    class _PROCESSENTRY32W(ctypes.Structure):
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

    class _MOUSEINPUT(ctypes.Structure):
        _fields_ = [
            ("dx", wt.LONG),
            ("dy", wt.LONG),
            ("mouseData", wt.DWORD),
            ("dwFlags", wt.DWORD),
            ("time", wt.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class _KEYBDINPUT(ctypes.Structure):
        _fields_ = [
            ("wVk", wt.WORD),
            ("wScan", wt.WORD),
            ("dwFlags", wt.DWORD),
            ("time", wt.DWORD),
            ("dwExtraInfo", ULONG_PTR),
        ]

    class _HARDWAREINPUT(ctypes.Structure):
        _fields_ = [
            ("uMsg", wt.DWORD),
            ("wParamL", wt.WORD),
            ("wParamH", wt.WORD),
        ]

    class _INPUT_UNION(ctypes.Union):
        _fields_ = [
            ("mi", _MOUSEINPUT),
            ("ki", _KEYBDINPUT),
            ("hi", _HARDWAREINPUT),
        ]

    class _INPUT(ctypes.Structure):
        _fields_ = [
            ("type", wt.DWORD),
            ("u", _INPUT_UNION),
        ]

    _WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)

    _WIN_APIS = None
    _WIN_APIS_LOCK = threading.Lock()


def _get_win_apis():
    global _WIN_APIS
    if not IS_WIN:
        return None
    if _WIN_APIS is not None:
        return _WIN_APIS
    with _WIN_APIS_LOCK:
        if _WIN_APIS is not None:
            return _WIN_APIS
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        u32 = ctypes.WinDLL("user32", use_last_error=True)

        k32.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
        k32.CreateToolhelp32Snapshot.restype = wt.HANDLE
        k32.Process32FirstW.argtypes = [wt.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
        k32.Process32FirstW.restype = wt.BOOL
        k32.Process32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
        k32.Process32NextW.restype = wt.BOOL
        k32.CloseHandle.argtypes = [wt.HANDLE]
        k32.CloseHandle.restype = wt.BOOL
        k32.GetCurrentThreadId.argtypes = []
        k32.GetCurrentThreadId.restype = wt.DWORD
        k32.GlobalAlloc.argtypes = [wt.UINT, ctypes.c_size_t]
        k32.GlobalAlloc.restype = wt.HGLOBAL
        k32.GlobalLock.argtypes = [wt.HGLOBAL]
        k32.GlobalLock.restype = ctypes.c_void_p
        k32.GlobalUnlock.argtypes = [wt.HGLOBAL]
        k32.GlobalUnlock.restype = wt.BOOL
        k32.GlobalFree.argtypes = [wt.HGLOBAL]
        k32.GlobalFree.restype = wt.HGLOBAL

        u32.EnumWindows.argtypes = [_WNDENUMPROC, wt.LPARAM]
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
        u32.GetForegroundWindow.argtypes = []
        u32.GetForegroundWindow.restype = wt.HWND
        u32.SetForegroundWindow.argtypes = [wt.HWND]
        u32.SetForegroundWindow.restype = wt.BOOL
        u32.BringWindowToTop.argtypes = [wt.HWND]
        u32.BringWindowToTop.restype = wt.BOOL
        u32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
        u32.ShowWindow.restype = wt.BOOL
        u32.AllowSetForegroundWindow.argtypes = [wt.DWORD]
        u32.AllowSetForegroundWindow.restype = wt.BOOL
        u32.AttachThreadInput.argtypes = [wt.DWORD, wt.DWORD, wt.BOOL]
        u32.AttachThreadInput.restype = wt.BOOL
        u32.GetAsyncKeyState.argtypes = [ctypes.c_int]
        u32.GetAsyncKeyState.restype = ctypes.c_short
        u32.SendInput.argtypes = [wt.UINT, ctypes.POINTER(_INPUT), ctypes.c_int]
        u32.SendInput.restype = wt.UINT
        u32.GetCursorPos.argtypes = [ctypes.POINTER(wt.POINT)]
        u32.GetCursorPos.restype = wt.BOOL
        u32.SetCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
        u32.SetCursorPos.restype = wt.BOOL
        u32.WindowFromPoint.argtypes = [wt.POINT]
        u32.WindowFromPoint.restype = wt.HWND
        u32.GetAncestor.argtypes = [wt.HWND, wt.UINT]
        u32.GetAncestor.restype = wt.HWND
        u32.OpenClipboard.argtypes = [wt.HWND]
        u32.OpenClipboard.restype = wt.BOOL
        u32.CloseClipboard.argtypes = []
        u32.CloseClipboard.restype = wt.BOOL
        u32.EmptyClipboard.argtypes = []
        u32.EmptyClipboard.restype = wt.BOOL
        u32.IsClipboardFormatAvailable.argtypes = [wt.UINT]
        u32.IsClipboardFormatAvailable.restype = wt.BOOL
        u32.GetClipboardData.argtypes = [wt.UINT]
        u32.GetClipboardData.restype = wt.HANDLE
        u32.SetClipboardData.argtypes = [wt.UINT, wt.HANDLE]
        u32.SetClipboardData.restype = wt.HANDLE

        _WIN_APIS = (k32, u32)
        return _WIN_APIS


def _list_chatgpt_pids_win():
    pids = set()
    apis = _get_win_apis()
    if not apis:
        return pids
    k32, _u32 = apis
    TH32CS_SNAPPROCESS = 0x00000002
    INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap and snap != INVALID_HANDLE_VALUE:
        try:
            pe = _PROCESSENTRY32W()
            pe.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
            if k32.Process32FirstW(snap, ctypes.byref(pe)):
                while True:
                    if str(pe.szExeFile or "").lower() == "chatgpt.exe":
                        pids.add(int(pe.th32ProcessID))
                    if not k32.Process32NextW(snap, ctypes.byref(pe)):
                        break
        finally:
            k32.CloseHandle(snap)
    return pids


def find_chatgpt_window():
    """Return (hwnd, pid, (left, top, right, bottom)) for the primary visible ChatGPT.exe desktop window."""
    if not IS_WIN:
        return None, 0, None
    apis = _get_win_apis()
    if not apis:
        return None, 0, None
    _k32, u32 = apis
    chatgpt_pids = _list_chatgpt_pids_win()
    if not chatgpt_pids:
        return None, 0, None

    GW_OWNER = 4
    GWL_EXSTYLE = -20
    WS_EX_TOOLWINDOW = 0x00000080
    candidates = []

    def _cb(hwnd, _lp):
        try:
            if not u32.IsWindow(hwnd) or not u32.IsWindowVisible(hwnd):
                return True
            if u32.GetWindow(hwnd, GW_OWNER):
                return True
            if u32.GetWindowLongW(hwnd, GWL_EXSTYLE) & WS_EX_TOOLWINDOW:
                return True
            pid_out = wt.DWORD()
            u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid_out))
            p = int(pid_out.value)
            if p not in chatgpt_pids:
                return True
            iconic = bool(u32.IsIconic(hwnd))
            rc = wt.RECT()
            u32.GetWindowRect(hwnd, ctypes.byref(rc))
            w = max(0, int(rc.right - rc.left))
            h = max(0, int(rc.bottom - rc.top))
            if not iconic and (w < 260 or h < 180):
                return True
            area = 100000 if iconic else (w * h)
            candidates.append((area, int(hwnd), p, (int(rc.left), int(rc.top), int(rc.right), int(rc.bottom))))
        except Exception:
            pass
        return True

    cb = _WNDENUMPROC(_cb)
    u32.EnumWindows(cb, 0)
    if not candidates:
        return None, 0, None
    candidates.sort(key=lambda x: x[0], reverse=True)
    _, best_hwnd, best_pid, best_rect = candidates[0]
    return best_hwnd, best_pid, best_rect


def activate_chatgpt_window(hwnd, pid=0, wait_sec=0.7):
    """Reliably restore and bring ChatGPT.exe's window to the foreground."""
    if not IS_WIN or not hwnd:
        return False
    apis = _get_win_apis()
    if not apis:
        return False
    k32, u32 = apis
    SW_RESTORE = 9

    try:
        if pid:
            u32.AllowSetForegroundWindow(int(pid))
        else:
            u32.AllowSetForegroundWindow(0xFFFFFFFF)
        if u32.IsIconic(hwnd):
            u32.ShowWindow(hwnd, SW_RESTORE)
            time.sleep(0.08)
        u32.SetForegroundWindow(hwnd)
        if int(u32.GetForegroundWindow() or 0) != int(hwnd):
            fg = u32.GetForegroundWindow()
            cur_tid = k32.GetCurrentThreadId()
            fg_tid = u32.GetWindowThreadProcessId(fg, None) if fg else 0
            tgt_tid = u32.GetWindowThreadProcessId(hwnd, None)
            attached_fg = False
            attached_tgt = False
            try:
                if fg_tid and fg_tid != cur_tid:
                    attached_fg = bool(u32.AttachThreadInput(cur_tid, fg_tid, True))
                if tgt_tid and tgt_tid != cur_tid:
                    attached_tgt = bool(u32.AttachThreadInput(cur_tid, tgt_tid, True))
                u32.BringWindowToTop(hwnd)
                u32.SetForegroundWindow(hwnd)
            finally:
                if attached_tgt and tgt_tid:
                    u32.AttachThreadInput(cur_tid, tgt_tid, False)
                if attached_fg and fg_tid:
                    u32.AttachThreadInput(cur_tid, fg_tid, False)
    except Exception as exc:
        _debug_log(f"activate_chatgpt_window error: {exc}")

    deadline = time.time() + max(0.1, float(wait_sec))
    while time.time() < deadline:
        if int(u32.GetForegroundWindow() or 0) == int(hwnd):
            return True
        time.sleep(0.03)
    return int(u32.GetForegroundWindow() or 0) == int(hwnd)


def _is_chatgpt_foreground(hwnd):
    if not IS_WIN or not hwnd:
        return False
    apis = _get_win_apis()
    if not apis:
        return False
    _k32, u32 = apis
    fg = int(u32.GetForegroundWindow() or 0)
    if fg == int(hwnd):
        return True
    if not fg:
        return False
    pid_fg = wt.DWORD()
    pid_tgt = wt.DWORD()
    u32.GetWindowThreadProcessId(fg, ctypes.byref(pid_fg))
    u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid_tgt))
    return bool(pid_fg.value and pid_fg.value == pid_tgt.value)


def _wait_modifiers_released(timeout_sec=0.45):
    """Wait briefly for Shift/Ctrl/Alt to be released (critical when triggered via Shift+Enter shortcut!)."""
    if not IS_WIN:
        return
    apis = _get_win_apis()
    if not apis:
        return
    _k32, u32 = apis
    MOD_VKS = (0x10, 0xA0, 0xA1, 0x11, 0xA2, 0xA3, 0x12, 0xA4, 0xA5)
    deadline = time.time() + max(0.05, float(timeout_sec))
    while time.time() < deadline:
        if not any((u32.GetAsyncKeyState(vk) & 0x8000) for vk in MOD_VKS):
            return
        time.sleep(0.025)


def _send_key_events(vk_flag_pairs):
    if not IS_WIN:
        return False
    apis = _get_win_apis()
    if not apis:
        return False
    _k32, u32 = apis
    INPUT_KEYBOARD = 1
    n = len(vk_flag_pairs)
    arr = (_INPUT * n)()
    for i, (vk, flags) in enumerate(vk_flag_pairs):
        arr[i].type = INPUT_KEYBOARD
        arr[i].u.ki.wVk = int(vk)
        arr[i].u.ki.wScan = 0
        arr[i].u.ki.dwFlags = int(flags)
        arr[i].u.ki.time = 0
        arr[i].u.ki.dwExtraInfo = 0
    sent = u32.SendInput(n, arr, ctypes.sizeof(_INPUT))
    return sent == n


def send_enter_key(hwnd):
    """Safely send a clean VK_RETURN keystroke ONLY while ChatGPT.exe is verified foreground."""
    if not _is_chatgpt_foreground(hwnd):
        return False
    _wait_modifiers_released(0.45)
    if not _is_chatgpt_foreground(hwnd):
        return False
    KEYEVENTF_KEYUP = 0x0002
    VK_RETURN = 0x0D
    # Release Shift logically just in case a virtual/sticky shift state lingered
    _send_key_events([
        (0xA0, KEYEVENTF_KEYUP),
        (0xA1, KEYEVENTF_KEYUP),
    ])
    return _send_key_events([
        (VK_RETURN, 0),
        (VK_RETURN, KEYEVENTF_KEYUP),
    ])


def send_escape_key(hwnd):
    """Safely send a clean VK_ESCAPE keystroke ONLY while ChatGPT.exe is verified foreground."""
    if not _is_chatgpt_foreground(hwnd):
        return False
    _wait_modifiers_released(0.35)
    if not _is_chatgpt_foreground(hwnd):
        return False
    KEYEVENTF_KEYUP = 0x0002
    VK_ESCAPE = 0x1B
    return _send_key_events([
        (VK_ESCAPE, 0),
        (VK_ESCAPE, KEYEVENTF_KEYUP),
    ])


def send_ctrl_v(hwnd):
    """Safely send Ctrl+V ONLY while ChatGPT.exe is verified foreground."""
    if not _is_chatgpt_foreground(hwnd):
        return False
    _wait_modifiers_released(0.45)
    if not _is_chatgpt_foreground(hwnd):
        return False
    KEYEVENTF_KEYUP = 0x0002
    VK_CONTROL = 0x11
    VK_V = 0x56
    return _send_key_events([
        (VK_CONTROL, 0),
        (VK_V, 0),
        (VK_V, KEYEVENTF_KEYUP),
        (VK_CONTROL, KEYEVENTF_KEYUP),
    ])


def _safe_click_window_point(hwnd, x, y):
    """Click (x, y) ONLY if WindowFromPoint confirms that pixel actually belongs to ChatGPT.exe (never DeskMate!)."""
    if not IS_WIN or not hwnd:
        return False
    apis = _get_win_apis()
    if not apis:
        return False
    _k32, u32 = apis
    GA_ROOT = 2
    MOUSEEVENTF_LEFTDOWN = 0x0002
    MOUSEEVENTF_LEFTUP = 0x0004
    INPUT_MOUSE = 0

    pt = wt.POINT(int(x), int(y))
    hit_hwnd = u32.WindowFromPoint(pt)
    if not hit_hwnd:
        return False
    root_hit = u32.GetAncestor(hit_hwnd, GA_ROOT) or hit_hwnd
    pid_hit = wt.DWORD()
    pid_tgt = wt.DWORD()
    u32.GetWindowThreadProcessId(root_hit, ctypes.byref(pid_hit))
    u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid_tgt))
    if not pid_hit.value or pid_hit.value != pid_tgt.value:
        _debug_log(f"safe_click skipped: point ({x},{y}) covered by pid={pid_hit.value} != chatgpt pid={pid_tgt.value}")
        return False

    orig_pt = wt.POINT()
    had_orig = bool(u32.GetCursorPos(ctypes.byref(orig_pt)))
    try:
        u32.SetCursorPos(int(x), int(y))
        time.sleep(0.025)
        arr = (_INPUT * 2)()
        arr[0].type = INPUT_MOUSE
        arr[0].u.mi.dwFlags = MOUSEEVENTF_LEFTDOWN
        arr[1].type = INPUT_MOUSE
        arr[1].u.mi.dwFlags = MOUSEEVENTF_LEFTUP
        u32.SendInput(2, arr, ctypes.sizeof(_INPUT))
        time.sleep(0.04)
        return True
    finally:
        if had_orig:
            try:
                u32.SetCursorPos(int(orig_pt.x), int(orig_pt.y))
            except Exception:
                pass


def _clipboard_get_unicode():
    apis = _get_win_apis()
    if not apis:
        return None, False
    k32, u32 = apis
    CF_UNICODETEXT = 13
    for _ in range(5):
        if u32.OpenClipboard(None):
            try:
                if not u32.IsClipboardFormatAvailable(CF_UNICODETEXT):
                    return None, False
                h = u32.GetClipboardData(CF_UNICODETEXT)
                if not h:
                    return None, False
                ptr = k32.GlobalLock(h)
                if not ptr:
                    return None, False
                try:
                    return ctypes.wstring_at(ptr), True
                finally:
                    k32.GlobalUnlock(h)
            finally:
                u32.CloseClipboard()
        time.sleep(0.025)
    return None, False


def _clipboard_set_unicode(text: str):
    apis = _get_win_apis()
    if not apis:
        return False
    k32, u32 = apis
    CF_UNICODETEXT = 13
    GMEM_MOVEABLE = 0x0002
    raw = (str(text) + "\0").encode("utf-16-le")
    for _ in range(5):
        if u32.OpenClipboard(None):
            hmem = None
            transferred = False
            try:
                u32.EmptyClipboard()
                hmem = k32.GlobalAlloc(GMEM_MOVEABLE, len(raw))
                if not hmem:
                    return False
                ptr = k32.GlobalLock(hmem)
                if not ptr:
                    return False
                try:
                    ctypes.memmove(ptr, raw, len(raw))
                finally:
                    k32.GlobalUnlock(hmem)
                if u32.SetClipboardData(CF_UNICODETEXT, hmem):
                    transferred = True
                    return True
                return False
            finally:
                if hmem and not transferred:
                    k32.GlobalFree(hmem)
                u32.CloseClipboard()
        time.sleep(0.025)
    return False


# =============================================================================
# Windows UI Automation (.NET WPF UIAutomationClient — Built into Windows!)
# =============================================================================

def _load_uia():
    global _UIA_MOD, _UIA_INIT_DONE
    if not IS_WIN:
        return None
    if _UIA_INIT_DONE:
        return _UIA_MOD
    with _UIA_LOCK:
        if _UIA_INIT_DONE:
            return _UIA_MOD
        _UIA_INIT_DONE = True
        try:
            import clr
            windir = Path(os.environ.get("WINDIR") or r"C:\Windows")
            wpf_candidates = [
                windir / "Microsoft.NET" / "Framework64" / "v4.0.30319" / "WPF",
                windir / "Microsoft.NET" / "Framework" / "v4.0.30319" / "WPF",
            ]
            for wpf_dir in wpf_candidates:
                c_dll = wpf_dir / "UIAutomationClient.dll"
                t_dll = wpf_dir / "UIAutomationTypes.dll"
                if c_dll.is_file() and t_dll.is_file():
                    clr.AddReference(str(c_dll))
                    clr.AddReference(str(t_dll))
                    import System
                    import System.Windows.Automation as UIA
                    _UIA_MOD = (System, UIA)
                    return _UIA_MOD
        except Exception as exc:
            _debug_log(f"UIA load skipped (will use Win32 fallback): {exc}")
        return None


def _uia_get_rect(el):
    try:
        r = el.Current.BoundingRectangle
        if r.IsEmpty:
            return None
        left, top, w, h = float(r.Left), float(r.Top), float(r.Width), float(r.Height)
        if w <= 1 or h <= 1:
            return None
        return (left, top, left + w, top + h)
    except Exception:
        return None


def _uia_get_text(UIA, el) -> str:
    """Read editable composer text via ValuePattern, TextPattern, or Name."""
    try:
        val_pat = el.GetCurrentPattern(UIA.ValuePattern.Pattern)
        if val_pat is not None:
            v = str(val_pat.Current.Value or "")
            if v.strip():
                return v
    except Exception:
        pass
    try:
        txt_pat = el.GetCurrentPattern(UIA.TextPattern.Pattern)
        if txt_pat is not None:
            v = str(txt_pat.DocumentRange.GetText(400) or "")
            if v.strip():
                return v
    except Exception:
        pass
    try:
        # Some Chromium contenteditable nodes expose text in child Text elements
        cond = UIA.PropertyCondition(UIA.AutomationElement.ControlTypeProperty, UIA.ControlType.Text)
        kids = el.FindAll(UIA.TreeScope.Subtree, cond)
        if kids and kids.Count > 0:
            parts = []
            for i in range(min(int(kids.Count), 12)):
                n = str(kids[i].Current.Name or "").strip()
                if n:
                    parts.append(n)
            if parts:
                return " ".join(parts)
    except Exception:
        pass
    # Do NOT fall back to `el.Current.Name`: on Chromium/ProseMirror contenteditable composers,
    # `Name` is the static `aria-label` placeholder (e.g. "给 ChatGPT 发消息"), not typed/pasted text.
    return ""


def _uia_inspect_composer_and_send(hwnd, win_rect):
    """
    Inspect ChatGPT Desktop's live UIA tree to locate:
      - `composer`: the main prompt input Edit/Document element (excluding sidebar search inputs)
      - `composer_rect`: (l, t, r, b)
      - `composer_text`: current text inside composer
      - `send_btn`: the enabled Send button element (if identifiable)
      - `send_rect`: (l, t, r, b)
    """
    uia_pair = _load_uia()
    if not uia_pair or not hwnd:
        return None
    System, UIA = uia_pair
    try:
        root = UIA.AutomationElement.FromHandle(System.IntPtr(int(hwnd)))
        if root is None:
            return None
    except Exception as exc:
        _debug_log(f"UIA FromHandle failed: {exc}")
        return None

    wl, wt_y, wr, wb = win_rect if win_rect else (0, 0, 1920, 1080)
    win_w = max(400, wr - wl)
    win_h = max(300, wb - wt_y)
    # Exclude the left navigation sidebar (typically ~220-260px wide)
    main_pane_min_x = wl + min(240.0, win_w * 0.18)

    composer = None
    composer_rect = None
    composer_text = ""

    # 1. Find editable composer control (Chromium contenteditable exposes ControlType.Edit or Document)
    try:
        cond_edit = UIA.OrCondition(
            UIA.PropertyCondition(UIA.AutomationElement.ControlTypeProperty, UIA.ControlType.Edit),
            UIA.PropertyCondition(UIA.AutomationElement.ControlTypeProperty, UIA.ControlType.Document),
        )
        edits = root.FindAll(UIA.TreeScope.Descendants, cond_edit)
        edit_cands = []
        for i in range(int(edits.Count)):
            el = edits[i]
            try:
                cur = el.Current
                if not cur.IsEnabled or cur.IsOffscreen:
                    continue
                rc = _uia_get_rect(el)
                if not rc:
                    continue
                l, t, r, b = rc
                w, h = r - l, b - t
                # Skip top-level WebView root Document (fills almost the entire window)
                if cur.ControlType == UIA.ControlType.Document and (w > win_w * 0.85 and h > win_h * 0.72):
                    continue
                if w < 150 or h < 18 or h > win_h * 0.55:
                    continue
                if l < main_pane_min_x:
                    continue
                # Skip top search bar (top 12% of window)
                if t < wt_y + win_h * 0.12 and h < 48:
                    continue
                is_edit = (cur.ControlType == UIA.ControlType.Edit)
                has_focus = bool(cur.HasKeyboardFocus)
                # Prefer Edit over Document, focused elements, and lower/wider composer box
                score = (2000 if is_edit else 0) + (800 if has_focus else 0) + t + min(w, 900) * 0.25
                edit_cands.append((score, el, rc))
            except Exception:
                continue
        if edit_cands:
            edit_cands.sort(key=lambda x: x[0], reverse=True)
            _, composer, composer_rect = edit_cands[0]
            composer_text = _uia_get_text(UIA, composer)
    except Exception as exc:
        _debug_log(f"UIA edit scan error: {exc}")

    # 2. Find enabled Send button near composer
    send_btn = None
    send_rect = None
    try:
        cond_btn = UIA.PropertyCondition(UIA.AutomationElement.ControlTypeProperty, UIA.ControlType.Button)
        btns = root.FindAll(UIA.TreeScope.Descendants, cond_btn)
        btn_cands = []
        for i in range(int(btns.Count)):
            el = btns[i]
            try:
                cur = el.Current
                if not cur.IsEnabled or cur.IsOffscreen:
                    continue
                rc = _uia_get_rect(el)
                if not rc:
                    continue
                l, t, r, b = rc
                w, h = r - l, b - t
                if w < 16 or h < 16 or w > 120 or h > 72:
                    continue
                if l < main_pane_min_x:
                    continue
                name_l = (str(cur.Name or "") + " " + str(cur.AutomationId or "")).strip().lower()
                if any(bad in name_l for bad in _NON_SEND_KEYWORDS):
                    continue
                is_named_send = any(kw in name_l for kw in _SEND_KEYWORDS)
                near_composer = False
                if composer_rect:
                    cl, ct, cr, cb = composer_rect
                    # Send button sits inside or just below the right side of the composer card
                    if (l >= cl + (cr - cl) * 0.45) and (r <= cr + 90) and (t >= ct - 20) and (b <= cb + 95):
                        near_composer = True
                if not is_named_send and not near_composer:
                    continue
                # Score named Send buttons highest; among unlabeled icon buttons near composer, prefer right-most & square-ish
                score = (5000 if is_named_send else 0) + (1200 if near_composer else 0) + l + (200 if abs(w - h) <= 12 else 0)
                btn_cands.append((score, el, rc, str(cur.Name or ""), str(cur.AutomationId or "")))
            except Exception:
                continue
        if btn_cands:
            btn_cands.sort(key=lambda x: x[0], reverse=True)
            _, send_btn, send_rect, bname, baid = btn_cands[0]
            _debug_log(f"UIA send_btn candidate: name={bname!r} aid={baid!r} rect={send_rect}")
    except Exception as exc:
        _debug_log(f"UIA button scan error: {exc}")

    return {
        "composer": composer,
        "composer_rect": composer_rect,
        "composer_text": composer_text,
        "send_btn": send_btn,
        "send_rect": send_rect,
        "UIA": UIA,
    }


def _uia_find_stop_button(hwnd, win_rect):
    """
    Inspect ChatGPT Desktop's live UIA tree for an active, enabled Stop/Interrupt button
    (typically in the composer's bottom-right slot where the Send button sits while idle).
    Returns dict: {"stop_btn": el|None, "stop_rect": tuple|None, "has_composer": bool, "has_web_tree": bool, "UIA": UIA}
    """
    uia_pair = _load_uia()
    if not uia_pair or not hwnd:
        return None
    System, UIA = uia_pair
    try:
        root = UIA.AutomationElement.FromHandle(System.IntPtr(int(hwnd)))
        if root is None:
            return None
    except Exception as exc:
        _debug_log(f"UIA stop scan FromHandle failed: {exc}")
        return None

    wl, wt_y, wr, wb = win_rect if win_rect else (0, 0, 1920, 1080)
    win_w = max(400, wr - wl)
    win_h = max(300, wb - wt_y)
    main_pane_min_x = wl + min(240.0, win_w * 0.18)

    # Locate composer rect first (optional hint to boost the composer-slot Stop button)
    composer_rect = None
    has_web_tree = False
    try:
        cond_edit = UIA.OrCondition(
            UIA.PropertyCondition(UIA.AutomationElement.ControlTypeProperty, UIA.ControlType.Edit),
            UIA.PropertyCondition(UIA.AutomationElement.ControlTypeProperty, UIA.ControlType.Document),
        )
        edits = root.FindAll(UIA.TreeScope.Descendants, cond_edit)
        if edits and int(edits.Count) > 0:
            has_web_tree = True
        best_c = None
        for i in range(int(edits.Count)):
            el = edits[i]
            try:
                cur = el.Current
                if not cur.IsEnabled or cur.IsOffscreen:
                    continue
                rc = _uia_get_rect(el)
                if not rc:
                    continue
                l, t, r, b = rc
                w, h = r - l, b - t
                if cur.ControlType == UIA.ControlType.Document and (w > win_w * 0.85 and h > win_h * 0.72):
                    continue
                if w < 150 or h < 18 or h > win_h * 0.55 or l < main_pane_min_x:
                    continue
                if t < wt_y + win_h * 0.12 and h < 48:
                    continue
                score = (2000 if cur.ControlType == UIA.ControlType.Edit else 0) + t + min(w, 900) * 0.25
                if best_c is None or score > best_c[0]:
                    best_c = (score, rc)
            except Exception:
                continue
        if best_c:
            composer_rect = best_c[1]
    except Exception:
        pass

    stop_btn = None
    stop_rect = None
    try:
        cond_btn = UIA.PropertyCondition(UIA.AutomationElement.ControlTypeProperty, UIA.ControlType.Button)
        btns = root.FindAll(UIA.TreeScope.Descendants, cond_btn)
        if btns and int(btns.Count) >= 5:
            has_web_tree = True
        cands = []
        for i in range(int(btns.Count)):
            el = btns[i]
            try:
                cur = el.Current
                if not cur.IsEnabled or cur.IsOffscreen:
                    continue
                rc = _uia_get_rect(el)
                if not rc:
                    continue
                l, t, r, b = rc
                w, h = r - l, b - t
                if w < 16 or h < 16 or w > 180 or h > 72:
                    continue
                if l < main_pane_min_x or t < wt_y + 44:
                    continue
                name_l = (str(cur.Name or "") + " " + str(cur.AutomationId or "")).strip().lower()
                if not name_l:
                    continue
                if any(bad in name_l for bad in _STOP_EXCLUDE_KEYWORDS):
                    continue
                if not any(kw in name_l for kw in _STOP_KEYWORDS):
                    continue
                near_composer = False
                if composer_rect:
                    cl, ct, cr, cb = composer_rect
                    if (l >= cl + (cr - cl) * 0.35) and (r <= cr + 100) and (t >= ct - 30) and (b <= cb + 110):
                        near_composer = True
                # Strongly prefer the composer Stop button (bottom-right of composer card)
                score = (4000 if near_composer else 0) + t + l * 0.5 + (300 if abs(w - h) <= 14 else 0)
                cands.append((score, el, rc, str(cur.Name or ""), str(cur.AutomationId or "")))
            except Exception:
                continue
        if cands:
            cands.sort(key=lambda x: x[0], reverse=True)
            _, stop_btn, stop_rect, bname, baid = cands[0]
            _debug_log(f"UIA stop_btn candidate: name={bname!r} aid={baid!r} rect={stop_rect}")
    except Exception as exc:
        _debug_log(f"UIA stop button scan error: {exc}")

    return {
        "stop_btn": stop_btn,
        "stop_rect": stop_rect,
        "has_composer": composer_rect is not None,
        "has_web_tree": has_web_tree,
        "UIA": UIA,
    }


def _verify_stop_completed(hwnd, win_rect, wait_sec=0.45) -> bool:
    """Verify via UIA that the active Stop button disappeared (turn actually interrupted)."""
    deadline = time.time() + max(0.15, float(wait_sec))
    while time.time() < deadline:
        info = _uia_find_stop_button(hwnd, win_rect)
        if info and info.get("has_web_tree") and info.get("stop_btn") is None:
            return True
        time.sleep(0.09)
    return False


def stop_active_turn(target_thread_id: str = None, need_switch: bool = False, timeout_sec: float = 1.4):
    """
    Immediately stop/interrupt the currently running ChatGPT Desktop turn when the user right-clicks
    a DeskMate session cloud and selects Cancel/Stop:
      1. Optionally switches to `codex://threads/<target_thread_id>` if cancelling a non-focused thread.
      2. Brings `ChatGPT.exe` foreground (PID-verified).
      3. Invokes ChatGPT Desktop's live Stop button via Windows UIA (`InvokePattern`, immune to DeskMate overlay!)
         -> safe `WindowFromPoint` click -> `VK_ESCAPE` fallback.
    Returns dict: {"stopped": bool, "alreadyIdle": bool, "method": str, "detail": str}
    """
    if os.environ.get("DESKMATE_NO_URI_LAUNCH") == "1":
        return {"stopped": False, "alreadyIdle": False, "method": "disabled", "detail": "automation disabled by env"}
    if not IS_WIN:
        return {"stopped": False, "alreadyIdle": False, "method": "unsupported_os", "detail": "instant-stop currently Windows-only"}

    tid = str(target_thread_id or "").strip()
    if need_switch and tid and tid != "default" and not tid.startswith(("avatar-", "scene-", "custom-", "drop-")):
        try:
            os.startfile(f"codex://threads/{tid}")
            time.sleep(0.32)
        except Exception as exc:
            _debug_log(f"stop_active_turn: switch deeplink error: {exc}")

    hwnd, pid, win_rect = find_chatgpt_window()
    if not hwnd:
        _debug_log("stop_active_turn: ChatGPT.exe window not found")
        return {"stopped": False, "alreadyIdle": False, "method": "no_window", "detail": "ChatGPT Desktop window not found"}

    fg_ok = activate_chatgpt_window(hwnd, pid=pid, wait_sec=0.55)
    _, _, fresh_rect = find_chatgpt_window()
    if fresh_rect:
        win_rect = fresh_rect
    _debug_log(f"stop_active_turn: hwnd={hwnd} pid={pid} fg={fg_ok} switch={need_switch} tid={tid!r}")

    uia_available = _load_uia() is not None
    stop_info = None
    saw_web_tree = False
    t0 = time.time()
    poll_limit = max(0.45, float(timeout_sec) if need_switch else min(0.85, float(timeout_sec)))
    if uia_available:
        while time.time() - t0 < poll_limit:
            info = _uia_find_stop_button(hwnd, win_rect)
            if info:
                if info.get("has_web_tree"):
                    saw_web_tree = True
                if info.get("stop_btn") is not None:
                    stop_info = info
                    break
                # If UIA already loaded the web tree and no Stop button exists after a short settle, turn is already idle!
                if saw_web_tree and (time.time() - t0) >= (0.55 if need_switch else 0.30):
                    break
            time.sleep(0.08)

    if stop_info and stop_info.get("stop_btn") is not None:
        UIA = stop_info["UIA"]
        # 1. Preferred: UIA InvokePattern (instant & immune to DeskMate topmost overlap!)
        if _uia_invoke_button(UIA, stop_info["stop_btn"]):
            if _verify_stop_completed(hwnd, win_rect, wait_sec=0.45):
                _debug_log("stop_active_turn: SUCCESS via uia_stop_invoke")
                return {"stopped": True, "alreadyIdle": False, "method": "uia_stop_invoke", "detail": "Invoked ChatGPT Stop button"}
            _debug_log("stop_active_turn: uia_stop_invoke did not clear Stop button; trying safe click")

        # 2. Safe WindowFromPoint click on Stop button
        s_rc = stop_info.get("stop_rect")
        if s_rc and activate_chatgpt_window(hwnd, pid=pid, wait_sec=0.30):
            sx = int((s_rc[0] + s_rc[2]) * 0.5)
            sy = int((s_rc[1] + s_rc[3]) * 0.5)
            if _safe_click_window_point(hwnd, sx, sy):
                if _verify_stop_completed(hwnd, win_rect, wait_sec=0.45):
                    _debug_log("stop_active_turn: SUCCESS via safe_click_stop")
                    return {"stopped": True, "alreadyIdle": False, "method": "safe_click_stop", "detail": "Clicked ChatGPT Stop button"}

        # 3. Escape key fallback while confirmed Stop button is present and ChatGPT is foreground
        if activate_chatgpt_window(hwnd, pid=pid, wait_sec=0.30) and send_escape_key(hwnd):
            if _verify_stop_completed(hwnd, win_rect, wait_sec=0.45):
                _debug_log("stop_active_turn: SUCCESS via stop_escape")
                return {"stopped": True, "alreadyIdle": False, "method": "stop_escape", "detail": "Sent Escape to stop ChatGPT turn"}
            _debug_log("stop_active_turn: Escape sent while Stop button visible (unverified)")
            return {"stopped": True, "alreadyIdle": False, "method": "stop_escape_unverified", "detail": "Sent Escape to ChatGPT"}

    if saw_web_tree:
        _debug_log("stop_active_turn: web tree visible with no active Stop button (turn already finished/idle)")
        return {"stopped": False, "alreadyIdle": True, "method": "already_idle", "detail": "No active Stop button found"}

    # Fallback when UIA didn't expose web elements: send clean Esc while confirmed foreground
    if fg_ok and send_escape_key(hwnd):
        _debug_log("stop_active_turn: fallback Escape sent (no UIA web tree)")
        return {"stopped": True, "alreadyIdle": False, "method": "foreground_escape", "detail": "Sent Escape to foreground ChatGPT"}

    return {"stopped": False, "alreadyIdle": False, "method": "failed", "detail": "Could not trigger instant stop"}


def _uia_invoke_button(UIA, btn) -> bool:
    if btn is None:
        return False
    try:
        inv = btn.GetCurrentPattern(UIA.InvokePattern.Pattern)
        if inv is not None:
            inv.Invoke()
            return True
    except Exception as exc:
        _debug_log(f"UIA InvokePattern failed: {exc}")
    return False


def _prompt_matches_composer(composer_text: str, marker: str = "", prompt_text: str = "") -> bool:
    txt = str(composer_text or "").strip()
    if not txt:
        return False
    if marker and str(marker).strip() in txt:
        return True
    if "avatar_poll_inbox" in txt or "deskmate.pack/v3" in txt:
        return True
    if prompt_text:
        head = str(prompt_text).strip()[:18]
        if head and head in txt:
            return True
    return False


def _verify_composer_submitted(hwnd, win_rect, marker="", prompt_text="", wait_sec=0.45) -> bool:
    """Check via UIA whether the prompt disappeared from the composer after submission."""
    deadline = time.time() + max(0.15, float(wait_sec))
    while time.time() < deadline:
        info = _uia_inspect_composer_and_send(hwnd, win_rect)
        if info and info.get("composer") is not None:
            if not _prompt_matches_composer(info.get("composer_text", ""), marker=marker, prompt_text=prompt_text):
                return True
        time.sleep(0.10)
    return False


# =============================================================================
# Public High-Level Flows
# =============================================================================

def submit_new_thread_prompt(marker: str = "", prompt_text: str = "", timeout_sec: float = 3.8):
    """
    After `codex://threads/new?prompt=...` has been opened, wait for ChatGPT Desktop to populate
    the new thread composer and automatically submit it so the session starts immediately.

    Returns dict: {"submitted": bool, "method": str, "detail": str}
    """
    if os.environ.get("DESKMATE_NO_URI_LAUNCH") == "1" or os.environ.get("DESKMATE_NO_AUTO_SUBMIT") == "1":
        return {"submitted": False, "method": "disabled", "detail": "auto-submit disabled by env"}
    if not IS_WIN:
        return {"submitted": False, "method": "unsupported_os", "detail": "auto-submit currently Windows-only"}

    t0 = time.time()
    hwnd, pid, win_rect = None, 0, None
    # 1. Wait up to 2.2s for ChatGPT.exe main window to appear & come foreground
    while time.time() - t0 < 2.2:
        hwnd, pid, win_rect = find_chatgpt_window()
        if hwnd:
            break
        time.sleep(0.10)
    if not hwnd:
        _debug_log("submit_new_thread_prompt: ChatGPT.exe window not found")
        return {"submitted": False, "method": "no_window", "detail": "ChatGPT Desktop window not found"}

    fg_ok = activate_chatgpt_window(hwnd, pid=pid, wait_sec=0.65)
    _debug_log(f"submit_new_thread_prompt: hwnd={hwnd} pid={pid} fg={fg_ok} rect={win_rect}")
    if not fg_ok:
        return {"submitted": False, "method": "not_foreground", "detail": "Could not focus ChatGPT Desktop window"}

    # Refresh window rect after possible restore from minimized
    _, _, fresh_rect = find_chatgpt_window()
    if fresh_rect:
        win_rect = fresh_rect

    # 2. Poll UIA until the composer contains our prompt (or Send button becomes enabled)
    uia_available = _load_uia() is not None
    matched_info = None
    deadline = t0 + max(1.8, float(timeout_sec))
    while time.time() < deadline:
        if uia_available:
            info = _uia_inspect_composer_and_send(hwnd, win_rect)
            if info:
                ctext = info.get("composer_text") or ""
                if _prompt_matches_composer(ctext, marker=marker, prompt_text=prompt_text):
                    matched_info = info
                    _debug_log(f"submit_new_thread_prompt: UIA matched composer text len={len(ctext)} has_send={bool(info.get('send_btn'))}")
                    break
                # Even if ValuePattern/TextPattern returns empty on a custom editor, enabled named Send btn means prompt populated
                if info.get("send_btn") is not None and (time.time() - t0) >= 0.70:
                    matched_info = info
                    _debug_log("submit_new_thread_prompt: UIA detected enabled send button")
                    break
        # If UIA isn't returning web nodes yet, allow fast Win32 Enter fallback once ChatGPT settles (~1.05s)
        if not uia_available and (time.time() - t0) >= 0.95:
            break
        if uia_available and (time.time() - t0) >= 1.65 and matched_info is None:
            # Chromium may not have populated ValuePattern; break and send clean Enter while foreground
            _debug_log("submit_new_thread_prompt: UIA text unseen after 1.65s; falling back to foreground Enter")
            break
        time.sleep(0.12)

    # 3. Attempt submission!
    if matched_info is not None:
        UIA = matched_info["UIA"]
        time.sleep(0.10)  # Let React finish enabling button handler
        # 3a. Preferred: Invoke Send button directly via UIA (immune to IME & DeskMate topmost overlap!)
        if matched_info.get("send_btn") is not None:
            if _uia_invoke_button(UIA, matched_info["send_btn"]):
                if _verify_composer_submitted(hwnd, win_rect, marker=marker, prompt_text=prompt_text, wait_sec=0.45):
                    _debug_log("submit_new_thread_prompt: SUCCESS via uia_invoke")
                    return {"submitted": True, "method": "uia_invoke", "detail": "Invoked ChatGPT Send button"}
                _debug_log("submit_new_thread_prompt: uia_invoke did not clear composer; trying Enter")

        # 3b. Focus composer explicitly and send Enter via Win32 SendInput
        activate_chatgpt_window(hwnd, pid=pid, wait_sec=0.35)
        if matched_info.get("composer") is not None:
            try:
                matched_info["composer"].SetFocus()
                time.sleep(0.08)
            except Exception:
                pass
        if send_enter_key(hwnd):
            if _verify_composer_submitted(hwnd, win_rect, marker=marker, prompt_text=prompt_text, wait_sec=0.45):
                _debug_log("submit_new_thread_prompt: SUCCESS via uia_focus_enter")
                return {"submitted": True, "method": "uia_focus_enter", "detail": "Sent Enter to focused ChatGPT composer"}
            # If text still wasn't cleared, maybe a second Enter wasn't needed or button is only clickable via safe click
            s_rc = matched_info.get("send_rect")
            if s_rc:
                sx = int((s_rc[0] + s_rc[2]) * 0.5)
                sy = int((s_rc[1] + s_rc[3]) * 0.5)
                if _safe_click_window_point(hwnd, sx, sy):
                    if _verify_composer_submitted(hwnd, win_rect, marker=marker, prompt_text=prompt_text, wait_sec=0.45):
                        _debug_log("submit_new_thread_prompt: SUCCESS via safe_click_send")
                        return {"submitted": True, "method": "safe_click_send", "detail": "Clicked ChatGPT Send button"}
            _debug_log("submit_new_thread_prompt: Enter sent (unverified clear)")
            return {"submitted": True, "method": "enter_unverified", "detail": "Sent Enter to ChatGPT composer"}

    # 3c. Fallback when UIA didn't expose web elements (codex://threads/new already focused the composer!)
    if activate_chatgpt_window(hwnd, pid=pid, wait_sec=0.40):
        if send_enter_key(hwnd):
            _debug_log("submit_new_thread_prompt: SUCCESS via foreground_enter_fallback")
            return {"submitted": True, "method": "foreground_enter", "detail": "Sent Enter to foreground ChatGPT Desktop"}

    return {"submitted": False, "method": "failed", "detail": "Could not submit prompt automatically"}


def inject_and_submit_current_thread(prompt_text: str, marker: str = "", auto_submit: bool = True):
    """
    Bring the active ChatGPT Desktop conversation to the foreground, focus its bottom composer,
    paste `prompt_text` (preserving & restoring the user's clipboard), and submit it.

    Returns dict: {"pasted": bool, "submitted": bool, "method": str, "detail": str}
    """
    if os.environ.get("DESKMATE_NO_URI_LAUNCH") == "1":
        return {"pasted": False, "submitted": False, "method": "disabled", "detail": "automation disabled by env"}
    if not IS_WIN:
        return {"pasted": False, "submitted": False, "method": "unsupported_os", "detail": "continue-inject currently Windows-only"}

    txt = str(prompt_text or "").strip()
    if not txt:
        return {"pasted": False, "submitted": False, "method": "empty_prompt", "detail": "Empty prompt"}

    hwnd, pid, win_rect = find_chatgpt_window()
    if not hwnd:
        _debug_log("inject_and_submit_current_thread: ChatGPT.exe window not found")
        return {"pasted": False, "submitted": False, "method": "no_window", "detail": "ChatGPT Desktop window not found"}

    if not activate_chatgpt_window(hwnd, pid=pid, wait_sec=0.70):
        _debug_log("inject_and_submit_current_thread: could not bring ChatGPT foreground")
        return {"pasted": False, "submitted": False, "method": "not_foreground", "detail": "Could not activate ChatGPT Desktop window"}

    # Refresh rect after restore
    _, _, fresh_rect = find_chatgpt_window()
    if fresh_rect:
        win_rect = fresh_rect

    # 1. Focus the live conversation's composer via UIA (retry to allow Chromium lazy a11y tree init)
    focused_composer = False
    info = None
    for attempt in range(5):
        info = _uia_inspect_composer_and_send(hwnd, win_rect)
        if info and info.get("composer") is not None:
            comp = info["composer"]
            c_rc = info.get("composer_rect")
            _debug_log(f"continue: found UIA composer rect={c_rc} attempt={attempt}")
            try:
                comp.SetFocus()
                time.sleep(0.08)
                focused_composer = True
            except Exception as exc:
                _debug_log(f"continue: SetFocus failed: {exc}")
            # Also safely click left-interior of composer (well away from bottom-right DeskMate!) so ProseMirror sets caret
            if c_rc:
                cx = int(c_rc[0] + min(90.0, max(24.0, (c_rc[2] - c_rc[0]) * 0.22)))
                cy = int((c_rc[1] + c_rc[3]) * 0.5)
                if _safe_click_window_point(hwnd, cx, cy):
                    focused_composer = True
            break
        time.sleep(0.18)

    # Fallback if UIA couldn't expose composer: click safe lower-center-left composer region of ChatGPT window
    if not focused_composer and win_rect:
        wl, wt_y, wr, wb = win_rect
        ww, wh = wr - wl, wb - wt_y
        # Target bottom composer in active thread (or center composer on empty home) avoiding sidebar & DeskMate bottom-right
        for frac_y in (0.89, 0.84, 0.50):
            fx = int(wl + max(280.0, ww * 0.42))
            fy = int(wt_y + wh * frac_y)
            if _safe_click_window_point(hwnd, fx, fy):
                focused_composer = True
                _debug_log(f"continue: fallback safe click at ({fx},{fy})")
                break

    if not focused_composer or not _is_chatgpt_foreground(hwnd):
        return {"pasted": False, "submitted": False, "method": "focus_failed", "detail": "Could not focus ChatGPT composer"}

    # 2. Paste prompt via Win32 Clipboard + Ctrl+V, preserving & restoring user's prior clipboard text!
    prev_clip, had_prev = _clipboard_get_unicode()
    if not _clipboard_set_unicode(txt):
        return {"pasted": False, "submitted": False, "method": "clipboard_busy", "detail": "Clipboard temporarily unavailable"}

    pasted = False
    try:
        time.sleep(0.04)
        pasted = send_ctrl_v(hwnd)
        time.sleep(0.22)  # Give Chromium/ProseMirror time to read clipboard & update React state
    finally:
        if had_prev and prev_clip is not None:
            _clipboard_set_unicode(prev_clip)

    if not pasted:
        return {"pasted": False, "submitted": False, "method": "paste_failed", "detail": "Ctrl+V failed"}

    # Verify paste actually landed when UIA is available
    after_info = _uia_inspect_composer_and_send(hwnd, win_rect)
    if after_info and after_info.get("composer") is not None:
        ctext = after_info.get("composer_text") or ""
        _debug_log(f"continue: post-paste composer len={len(ctext)} has_send={bool(after_info.get('send_btn'))}")
        if ctext and not _prompt_matches_composer(ctext, marker=marker, prompt_text=txt):
            _debug_log("continue: pasted text did not match composer; skipping auto-submit for safety")
            return {"pasted": False, "submitted": False, "method": "paste_unmatched", "detail": "Composer did not receive pasted text"}

    if not auto_submit or os.environ.get("DESKMATE_NO_AUTO_SUBMIT") == "1":
        return {"pasted": True, "submitted": False, "method": "pasted_only", "detail": "Pasted into current ChatGPT composer"}

    # 3. Submit cleanly: UIA Send button Invoke -> verified Enter -> safe click Send button
    if after_info and after_info.get("send_btn") is not None:
        if _uia_invoke_button(after_info["UIA"], after_info["send_btn"]):
            if _verify_composer_submitted(hwnd, win_rect, marker=marker, prompt_text=txt, wait_sec=0.45):
                _debug_log("continue: SUCCESS via uia_invoke")
                return {"pasted": True, "submitted": True, "method": "uia_invoke", "detail": "Injected and sent in current ChatGPT conversation"}

    if send_enter_key(hwnd):
        if _verify_composer_submitted(hwnd, win_rect, marker=marker, prompt_text=txt, wait_sec=0.45):
            _debug_log("continue: SUCCESS via enter")
            return {"pasted": True, "submitted": True, "method": "paste_enter", "detail": "Injected and sent via Enter"}
        if after_info and after_info.get("send_rect"):
            s_rc = after_info["send_rect"]
            if _safe_click_window_point(hwnd, int((s_rc[0] + s_rc[2]) * 0.5), int((s_rc[1] + s_rc[3]) * 0.5)):
                if _verify_composer_submitted(hwnd, win_rect, marker=marker, prompt_text=txt, wait_sec=0.45):
                    _debug_log("continue: SUCCESS via safe_click_send")
                    return {"pasted": True, "submitted": True, "method": "safe_click_send", "detail": "Injected and clicked Send"}
        _debug_log("continue: paste + Enter completed")
        return {"pasted": True, "submitted": True, "method": "paste_enter_unverified", "detail": "Injected and sent Enter"}

    return {"pasted": True, "submitted": False, "method": "pasted_only", "detail": "Pasted into composer; press Enter to send"}

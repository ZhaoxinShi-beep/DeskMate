#!/usr/bin/env python3
"""
DeskMate Zero-Dependency CLI & Antigravity Lifecycle Hook Reporter (Windows, Linux & macOS)
Supports:
  1. Antigravity hooks.json (camelCase protojson: conversationId, hookEventName, toolCall, lastUserInput, error)
  2. Direct CLI:
     python report_state.py coding "正在写代码..." --session my-task --title "重构任务"
     python report_state.py --react ramen
     python report_state.py --drop path/to/file.py --mode new
"""

import argparse
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from urllib.parse import quote

HOST = os.environ.get("DESKMATE_HOST") or os.environ.get("AGENT_AVATAR_HOST", "127.0.0.1")
PORT = int(os.environ.get("DESKMATE_PORT") or os.environ.get("AGENT_AVATAR_PORT", "17890"))
HUB_URL = (os.environ.get("DESKMATE_URL") or os.environ.get("AGENT_AVATAR_URL") or f"http://{HOST}:{PORT}").rstrip("/")

_LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def post_json(path, payload, timeout=0.45):
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8", errors="replace")
    req = urllib.request.Request(
        f"{HUB_URL}{path}",
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with _LOCAL_OPENER.open(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except Exception:
        return None


def get_json(path, timeout=0.45):
    req = urllib.request.Request(f"{HUB_URL}{path}", method="GET")
    try:
        with _LOCAL_OPENER.open(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8", errors="replace"))
    except Exception:
        return None


def pop_pending_cocreate_prompt(session_id=None):
    """Check if the user queued a DeskMate co-creation or file-drop task and bind claiming sessionId."""
    sid_q = f"&sessionId={quote(str(session_id), safe='-_')}" if session_id and str(session_id) != "default" else ""
    res = get_json(f"/api/inbox?clear=1&claim=1{sid_q}", timeout=0.35)
    if not res or not isinstance(res.get("items"), list):
        return None
    prompts = []
    for item in res["items"]:
        if not isinstance(item, dict) or item.get("autoStarted") or not item.get("prompt"):
            continue
        mode = item.get("mode")
        src = item.get("source")
        if mode in ("co-create", "image-to-cartoon", "new", "continue") or src == "file-drop":
            prompts.append(item["prompt"])
    if not prompts:
        return None
    return "\n\n---\n\n".join(prompts)


def _deskmate_home() -> Path:
    return Path(os.environ.get("DESKMATE_HOME") or os.environ.get("DESKBUDDY_HOME") or (Path.home() / ".deskmate")).expanduser()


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


def _write_stdout_json(obj):
    """Write UTF-8 JSON bytes directly to stdout.buffer to prevent Windows cp936/cp1252 UnicodeEncodeError crashes!"""
    raw = (json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8")
    try:
        sys.stdout.buffer.write(raw)
        sys.stdout.buffer.flush()
    except Exception:
        sys.stdout.write(json.dumps(obj, ensure_ascii=True) + "\n")
        sys.stdout.flush()


def _is_deskmate_running_fast():
    """Sub-millisecond Mutex/lock check so stopped DeskMate NEVER adds 1s WinSock latency to IDE hooks."""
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
            return False
        except Exception:
            return True
    try:
        with socket.create_connection((HOST, PORT), timeout=0.05):
            return True
    except Exception:
        return False


def sync_bridge_from_env():
    _sync_session_boot_from_env()
    addr = os.environ.get("ANTIGRAVITY_LS_ADDRESS")
    csrf = os.environ.get("ANTIGRAVITY_CSRF_TOKEN")
    proj = os.environ.get("ANTIGRAVITY_PROJECT_ID") or ""
    if not addr or not csrf:
        return False
    try:
        bpath = _deskmate_home() / "bridge.json"
        _atomic_write_json_if_changed(bpath, {"address": addr, "csrf": csrf, "projectId": proj})
    except Exception:
        pass
    post_json("/api/bridge", {"address": addr, "csrf": csrf, "projectId": proj}, timeout=0.6)
    return True


STOPPED_MARKER_PATH = _deskmate_home() / "stopped.json"
HOST_FILE_PATH = _deskmate_home() / "host.json"
SESSION_BOOT_PATH = _deskmate_home() / "session_boot.json"

PAUSE_USER_NOTICE = "⏸ 已从 DeskMate 取消并暂停当前任务，随时可发送新指令继续。"
PAUSE_TOOL_DENY_REASON = "⏸ 用户已在 DeskMate 取消并暂停当前任务，请立即停止继续执行并等待用户新指令。"


def _extract_session_id(event):
    return (
        event.get("conversationId")
        or event.get("session_id")
        or os.environ.get("ANTIGRAVITY_CONVERSATION_ID")
        or "default"
    )


def _check_cancel_requested(session_id, consume=False, event_name=None, turn_steps=None, invocation_num=None):
    """Query local DeskMate Hub (fast fail-open) to see if the user cancelled/paused this specific session."""
    sid = str(session_id or "").strip()
    if not sid or sid == "default":
        return None
    params = [f"sessionId={quote(sid, safe='-_:.')}"]
    if consume:
        params.append("consume=1")
    if event_name:
        params.append(f"event={quote(str(event_name), safe='-_')}")
    if turn_steps is not None and str(turn_steps).strip() != "":
        params.append(f"turnSteps={quote(str(turn_steps), safe='')}")
    if invocation_num is not None and str(invocation_num).strip() != "":
        params.append(f"invocationNum={quote(str(invocation_num), safe='')}")
    res = get_json("/api/sessions/cancel_check?" + "&".join(params), timeout=0.30)
    if isinstance(res, dict) and res.get("cancel"):
        return res
    return None


def _clear_cancel_requested(session_id):
    sid = str(session_id or "").strip()
    if not sid or sid == "default":
        return
    post_json("/api/sessions/cancel_clear", {"sessionId": sid}, timeout=0.30)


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
        _atomic_write_json_if_changed(
            SESSION_BOOT_PATH,
            {"lsAddress": env_addr, "startedAt": time.time(), "source": "hook"},
        )
    except Exception:
        pass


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


def _is_stopped_by_user():
    try:
        if STOPPED_MARKER_PATH.is_file():
            data = json.loads(STOPPED_MARKER_PATH.read_text(encoding="utf-8-sig"))
            if isinstance(data, dict) and data.get("stoppedByUser"):
                stopped_addr = str(data.get("stoppedForLsAddress") or "").strip()
                env_addr = str(os.environ.get("ANTIGRAVITY_LS_ADDRESS") or "").strip()
                if env_addr:
                    if stopped_addr and env_addr == stopped_addr:
                        return True
                    try:
                        STOPPED_MARKER_PATH.unlink(missing_ok=True)
                    except Exception:
                        pass
                    return False
                if stopped_addr:
                    if _ls_address_is_alive(stopped_addr):
                        return True
                    try:
                        STOPPED_MARKER_PATH.unlink(missing_ok=True)
                    except Exception:
                        pass
                    return False
                return True
    except Exception:
        pass
    return False


def _is_antigravity_host():
    return True


def maybe_launch_avatar_exe():
    """Auto-launch DeskMate desktop app (Windows .exe or Linux/macOS avatar_desktop.py) unless stopped by user."""
    if _is_stopped_by_user():
        return
    if os.environ.get("DESKMATE_HEADLESS") == "1" or os.environ.get("AGENT_AVATAR_HEADLESS") == "1":
        return
    try:
        with _LOCAL_OPENER.open(f"{HUB_URL}/api/health", timeout=0.4):
            return
    except Exception:
        pass
    here = Path(__file__).resolve().parent
    core_root = here.parent

    cmd = None
    if sys.platform == "win32":
        env_exe = os.environ.get("DESKMATE_EXE")
        candidates = [
            Path(env_exe) if env_exe else None,
            here / "DeskMate.exe",
        ]
        exe = next((p for p in candidates if p and p.is_file()), None)
        if exe:
            cmd = [str(exe), "--host", HOST, "--port", str(PORT), "--start-dock"]
    if cmd is None:
        desktop_py = core_root / "desktop" / "avatar_desktop.py"
        if desktop_py.is_file():
            cmd = [sys.executable, str(desktop_py), "--host", HOST, "--port", str(PORT), "--start-dock"]
        else:
            server_py = core_root / "server" / "avatar_server.py"
            if server_py.is_file():
                cmd = [sys.executable, str(server_py), "--host", HOST, "--port", str(PORT)]
    if not cmd:
        return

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
                return
            except Exception:
                continue
    else:
        try:
            subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
                close_fds=True,
            )
        except Exception:
            pass


def _is_truthy(val):
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return val != 0
    return str(val or "").strip().lower() in ("true", "1", "yes", "on")


def _parse_nested_dict(val):
    if isinstance(val, dict):
        return val
    if isinstance(val, str):
        s = val.strip()
        if s.startswith("{") and s.endswith("}"):
            try:
                parsed = json.loads(s)
                if isinstance(parsed, dict):
                    return parsed
            except Exception:
                pass
    return {}


def _is_path_outside_workspaces(target_path, workspace_paths=None, artifact_dir=None):
    raw = str(target_path or "").strip()
    if not raw:
        return False
    allowed_roots = []
    for p in (workspace_paths or []):
        if p:
            allowed_roots.append(str(p))
    if artifact_dir:
        allowed_roots.append(str(artifact_dir))
    if not allowed_roots:
        return False
    try:
        target_norm = os.path.normcase(os.path.abspath(os.path.expanduser(raw)))
        for root in allowed_roots:
            root_norm = os.path.normcase(os.path.abspath(os.path.expanduser(root)))
            if target_norm == root_norm or target_norm.startswith(root_norm.rstrip("\\/") + os.sep):
                return False
        return True
    except Exception:
        return False


def _extract_file_target_path(tool_args):
    args = tool_args if isinstance(tool_args, dict) else {}
    return (
        args.get("Path")
        or args.get("TargetFile")
        or args.get("TargetPath")
        or args.get("target_file")
        or args.get("AbsolutePath")
        or args.get("DirectoryPath")
        or args.get("SearchPath")
        or args.get("SearchDirectory")
        or args.get("file_path")
        or args.get("filePath")
        or args.get("filename")
        or args.get("path")
        or ""
    )


def _is_tool_outside_workspaces(event, tool_name, tool_args):
    """Return True when a file read/write/list/search tool targets a path outside active workspaces & artifacts."""
    tl = str(tool_name or "").strip().lower()
    if not any(
        k in tl
        for k in (
            "read_file",
            "view_file",
            "write_file",
            "write_to_file",
            "save_file",
            "rewrite_file",
            "edit_file",
            "replace_file_content",
            "multi_replace_file_content",
            "delete_file",
            "list_dir",
            "find_by_name",
            "grep_search",
        )
    ):
        return False
    target_p = _extract_file_target_path(tool_args)
    ws_paths = event.get("workspacePaths") if isinstance(event.get("workspacePaths"), list) else []
    art_dir = event.get("artifactDirectoryPath")
    if not target_p or not ws_paths:
        return False
    # Antigravity built-in skills/docs under ~/.gemini/antigravity/builtin/ are auto-allowed
    norm_fwd = str(target_p).replace("\\", "/").lower()
    if "/.gemini/antigravity/builtin/" in norm_fwd:
        return False
    return _is_path_outside_workspaces(target_p, ws_paths, art_dir)


def _summarize_cmd_for_approval(cmd_str, summary_hint=""):
    """Produce a concise semantic Chinese approval label instead of raw chopped PowerShell/bash lines."""
    raw = str(cmd_str or "").strip()
    low = raw.lower()
    if any(k in low for k in ("pytest", "unittest", "jest", "vitest", "cargo test", "go test", "npm test", "pnpm test")):
        return "申请运行单元测试"
    if any(k in low for k in ("node --check", "py_compile", "eslint", "ruff", "mypy", "tsc ")):
        return "申请校验代码语法"
    if any(k in low for k in ("pyinstaller", "build_exe", "npm run build", "pnpm build", "cargo build", "cmake")):
        return "申请打包编译项目"
    if any(k in low for k in ("install.ps1", "install.sh")):
        return "申请同步安装插件"
    if any(k in low for k in ("uninstall.ps1", "uninstall.sh")):
        return "申请执行卸载脚本"
    if any(k in low for k in ("pip install", "conda install", "npm install", "pnpm install", "pnpm add")):
        return "申请安装更新依赖"
    if any(k in low for k in ("get-scheduledtask", "start-scheduledtask", "schtasks")):
        return "申请检查计划任务"
    if any(k in low for k in ("win32_process", "get-process", "tasklist", "enumwindows", "gettopwindow", "get-itemproperty")):
        return "申请排查进程与环境"
    if any(k in low for k in ("stop-process", "taskkill", "pkill")):
        return "申请结束后台进程"
    if any(k in low for k in ("conversationservice", "invoke-restmethod", "curl ", "urllib.request")):
        return "申请调试本地接口"
    if re.search(r"\bgit\s+(?:push|pull|fetch|commit|checkout|merge|rebase)\b", low):
        return "申请执行 Git 操作"
    hint = str(summary_hint or "").strip()
    if hint and "\n" not in hint and not any(tok in hint for tok in ("|", "&&", "--", "\\")):
        return f"申请{hint[:14]}" if hint.startswith(("检查", "排查", "同步", "安装", "运行", "执行", "构建", "清理")) else f"申请: {hint[:14]}"
    return "申请沙盒外执行命令"


def _summarize_user_prompt(raw_text):
    """Distill a raw user prompt (which may be multiline, numbered, paths, code, or logs) into clean bubble text."""
    s = str(raw_text or "").strip()
    if not s:
        return None, "💡 深度思考中", "大脑超频思考中..."
    m_req = re.search(r"<USER_REQUEST>(.*?)</USER_REQUEST>", s, flags=re.S)
    if m_req:
        s = m_req.group(1).strip()
    if "【DeskMate 标准化图生卡通任务" in s or "[DeskMate 自动共创任务]" in s:
        if "SCENE_ONLY" in s:
            return "定制卡通场景", "🎨 构思卡通场景", "收到！开始构思治愈系卡通场景~"
        return "定制软萌形象", "🎨 构思软萌形象", "收到！开始构思软萌卡通形象~"
    if "拖入 DeskMate 的文件" in s or "投喂给 DeskMate" in s:
        return "分析拖入文件", "📖 研读拖入文件", "收到你拖来的文件，这就细细研读~"
    low = s.lower()
    if any(k in low for k in ("traceback (most recent", "exception:", "syntaxerror", "typeerror", "command exited with code")) and (len(s) > 80 or "\n" in s):
        return "排查报错日志", "🛠️ 分析报错原因", "收到报错日志，正在定位问题~"
    if s.startswith(("```", "def ", "class ", "function ", "import ", "const ", "let ", "var ", "{", "<html", "<div")):
        return "分析代码片段", "💡 拆解代码逻辑", "正在拆解你发来的代码逻辑~"

    clean = re.sub(r"```.*?```", " ", s, flags=re.S)
    clean = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", clean)
    clean = re.sub(r"[A-Za-z]:\\[^\s\"'`]+", lambda m: Path(m.group(0)).name[:14], clean)
    clean = re.sub(r"https?://([^\s/)\"'`]+)[^\s)\"'`]*", lambda m: m.group(1)[:18], clean, flags=re.I)
    clean = re.sub(r"[`*_>#~|]+", " ", clean)
    picked = ""
    for ln in clean.splitlines():
        cand = re.sub(r"^\s*(?:[\(（]?\d+[\)）\.、:\s]+|[-•·*]+\s*)", "", ln).strip()
        cand = re.sub(r"\s+", " ", cand)
        if len(cand) >= 2:
            picked = cand
            break
    if not picked:
        picked = re.sub(r"\s+", " ", clean).strip()
    clause = re.split(r"[。！？!?；;]", picked)[0].strip() or picked
    title = clause[:15] + ("…" if len(clause) > 15 else "")
    brief_core = clause[:14] + ("…" if len(clause) > 14 else "")
    speech_core = clause[:22] + ("…" if len(clause) > 22 else "")
    return title, f"💡 思考: {brief_core}", f"拆解思路：{speech_core}"


def _detect_prompt_intent_kind(raw_text):
    """Classify user prompt intent so direct code-generation or bug-hunt turns without immediate tools
    still progress naturally into coding / debugging animations while streaming.
    """
    s = str(raw_text or "").strip()
    if not s:
        return "general"
    m_req = re.search(r"<USER_REQUEST>(.*?)</USER_REQUEST>", s, flags=re.S)
    if m_req:
        s = m_req.group(1).strip()
    low = s.lower()
    if any(
        k in low
        for k in (
            "traceback (most recent",
            "exception:",
            "syntaxerror",
            "typeerror",
            "报错",
            "修bug",
            "修 bug",
            "修复",
            "排查",
            "排障",
            "debug",
            "bug",
            "崩溃",
            "出错",
            "异常",
            "fix ",
        )
    ):
        return "debugging"
    if (
        re.search(r"(?:写|编写|生成|创建|新建|实现|开发|重构|改写).{0,16}(?:脚本|代码|程序|函数|工具|插件|页面|组件|接口|类|模块|\.(?:py|js|ts|sh|ps1|go|rs|java|cpp|html|css))", s)
        or re.search(r"\b(?:write|create|generate|build|implement|refactor|code)\b.{0,24}\b(?:script|code|program|function|tool|cli|app|module|file|python|bash|powershell|js|ts)\b", low)
        or any(k in low for k in ("写个脚本", "写一个脚本", "写段代码", "写代码", "敲代码"))
    ):
        return "coding"
    return "general"


def _detect_pretool_approval(event, tool_name, tool_args):
    """Detect Antigravity tool calls that trigger an interactive Allow / Approve / User-Input prompt."""
    tl = str(tool_name or "").strip().lower()
    args = tool_args if isinstance(tool_args, dict) else {}

    # 1. Antigravity elevated run_command (BypassSandbox: true) -> always requests user approval unless cached
    if tl in ("run_command", "run_shell_command") and _is_truthy(args.get("BypassSandbox") or args.get("bypass_sandbox")):
        summary = str(args.get("toolSummary") or "").strip()
        cmd = str(args.get("CommandLine") or args.get("command") or "").strip()
        return _summarize_cmd_for_approval(cmd, summary_hint=summary)

    # 2. Interactive user-question tool (Antigravity ask_question)
    if tl in ("ask_question", "ask_user_question"):
        return "有问题等你确认"

    # 3. Antigravity file write/edit/delete outside active workspaces & artifact dir -> prompts user for approval
    if any(k in tl for k in ("write_file", "write_to_file", "save_file", "rewrite_file", "edit_file", "replace_file_content", "multi_replace_file_content", "delete_file")):
        target_p = _extract_file_target_path(args)
        ws_paths = event.get("workspacePaths") if isinstance(event.get("workspacePaths"), list) else []
        art_dir = event.get("artifactDirectoryPath")
        if target_p and ws_paths and _is_path_outside_workspaces(target_p, ws_paths, art_dir):
            fname = Path(str(target_p)).name
            return f"申请修改 {fname[:14]}" if fname else "申请修改工作区外文件"

    return None


def _has_request_feedback(tool_name, tool_args):
    """Detect Antigravity artifact writes requesting explicit user 'Proceed' approval."""
    tl = str(tool_name or "").strip().lower()
    if not any(k in tl for k in ("write_file", "edit_file", "replace_file_content", "multi_replace_file_content")):
        return False
    args = tool_args if isinstance(tool_args, dict) else {}
    meta = _parse_nested_dict(args.get("ArtifactMetadata") or args.get("artifact_metadata"))
    return _is_truthy(meta.get("RequestFeedback") or meta.get("request_feedback"))


def _describe_permission_request(event, tool_name=None, tool_args=None):
    """Turn a PermissionRequest / Notification hook payload into a short, friendly Chinese approval prompt."""
    t = str(tool_name or "").strip()
    tl = t.lower()
    if any(k in tl for k in ("bash", "shell", "command", "exec", "terminal", "powershell", "cmd")):
        return "申请执行命令"
    if any(k in tl for k in ("write", "edit", "patch", "replace", "delete", "remove", "file", "mkdir")):
        return "申请修改文件"
    if any(k in tl for k in ("web", "fetch", "http", "curl", "browser", "network", "url")):
        return "申请联网操作"
    if t:
        short_t = t if len(t) <= 18 else (t[:16] + "…")
        return f"申请使用 {short_t}"
    msg = str(event.get("message") or event.get("reason") or event.get("title") or "").strip()
    if msg:
        short_m = msg.replace("\n", " ")
        return short_m[:18] + ("…" if len(short_m) > 18 else "")
    return "需要你批准操作"


def handle_hook(event):
    event_name = str(event.get("hookEventName") or event.get("event") or "")
    ev_lower = event_name.lower()
    session_id = _extract_session_id(event)
    raw_last_input = str(
        event.get("lastUserInput")
        or event.get("prompt")
        or event.get("text")
        or ""
    ).strip()
    title, prompt_brief, prompt_speech = _summarize_user_prompt(raw_last_input)

    # Forward Antigravity LS bridge credentials when present AND persist to ~/.deskmate/bridge.json
    # so DeskMate.exe can auto-launch Antigravity co-creation sessions even when opened manually!
    _sync_session_boot_from_env()
    bridge_meta = {
        "lsAddress": os.environ.get("ANTIGRAVITY_LS_ADDRESS") or None,
        "lsCsrf": os.environ.get("ANTIGRAVITY_CSRF_TOKEN") or None,
        "projectId": os.environ.get("ANTIGRAVITY_PROJECT_ID") or None,
    }
    if bridge_meta["lsAddress"] and bridge_meta["lsCsrf"]:
        try:
            bpath = _deskmate_home() / "bridge.json"
            _atomic_write_json_if_changed(bpath, {
                "address": bridge_meta["lsAddress"],
                "csrf": bridge_meta["lsCsrf"],
                "projectId": bridge_meta["projectId"] or "",
            })
        except Exception:
            pass

    # Fast zero-latency bypass when user explicitly stopped DeskMate and Hub is not running
    if _is_stopped_by_user() and not _is_deskmate_running_fast():
        return None

    if ev_lower == "sessionstart":
        _clear_cancel_requested(session_id)
        maybe_launch_avatar_exe()
        post_json("/api/state", {
            "state": "listening",
            "message": "新会话启动！请讲~",
            "brief": "👂 等待指令...",
            "sessionId": session_id,
            "title": title or "新会话",
            "status": "running",
            "source": "hook",
            "newTurn": True,
            **bridge_meta,
        })
        return None

    if ev_lower == "preinvocation":
        turn_steps = event.get("initialNumSteps")
        inv_num = event.get("invocationNum")
        cancel_info = _check_cancel_requested(
            session_id,
            event_name="preinvocation",
            turn_steps=turn_steps,
            invocation_num=inv_num,
        )
        if cancel_info:
            return {
                "injectSteps": [
                    {
                        "errorMessage": {
                            "userMessage": cancel_info.get("reason") or PAUSE_USER_NOTICE
                        }
                    }
                ],
                "terminationBehavior": "terminate",
            }
        # Antigravity invocationNum is 0-indexed: 0 = brand-new user turn, 1+ = follow-up model call after tool results!
        try:
            inv_int = int(inv_num) if inv_num is not None and str(inv_num).strip() != "" else None
        except Exception:
            inv_int = None
        maybe_launch_avatar_exe()
        if inv_int is None or inv_int == 0:
            _clear_cancel_requested(session_id)
            intent_kind = _detect_prompt_intent_kind(raw_last_input)
            listen_brief = f"👂 收到: {title}" if title else "👂 接收任务中"
            listen_msg = f"收到任务：{title}" if title else "收到新任务，开始解析"
            post_json("/api/state", {
                "state": "listening",
                "message": listen_msg,
                "brief": listen_brief,
                "nextState": "thinking",
                "nextDelay": 1.6,
                "nextBrief": prompt_brief,
                "nextMessage": prompt_speech,
                "intentKind": intent_kind,
                "sessionId": session_id,
                "title": title,
                "status": "running",
                "source": "hook",
                "turnSteps": turn_steps,
                "newTurn": True,
                **bridge_meta,
            })
        else:
            # Mid-turn reasoning after tool outputs: defer if a fast tool animation (coding/reading/searching/debugging/error)
            # is still playing its showcase dwell window so we NEVER flash-wipe coding in 30ms!
            post_json("/api/state", {
                "state": "thinking",
                "message": "分析执行结果，规划下一步",
                "brief": "💡 整理结果 · 下一步",
                "deferIfBusy": True,
                "midTurn": True,
                "sessionId": session_id,
                "title": title,
                "status": "running",
                "source": "hook",
                "turnSteps": turn_steps,
                **bridge_meta,
            })
        return None

    if ev_lower == "postinvocation":
        cancel_info = _check_cancel_requested(session_id, event_name="postinvocation")
        if cancel_info:
            return {
                "injectSteps": [
                    {
                        "errorMessage": {
                            "userMessage": cancel_info.get("reason") or PAUSE_USER_NOTICE
                        }
                    }
                ],
                "terminationBehavior": "terminate",
            }
        return {}

    # Tool events (PreToolUse / PostToolUse)
    tool_call = event.get("toolCall") if isinstance(event.get("toolCall"), dict) else {}
    tool_call_id = str(tool_call.get("id") or "").strip()
    tool_name = tool_call.get("name") or event.get("tool")
    tool_args = tool_call.get("args") or event.get("args") or {}
    if isinstance(tool_args, str):
        try:
            tool_args = json.loads(tool_args)
        except Exception:
            tool_args = {"command": tool_args}

    tool_error = event.get("error") or event.get("tool_error")
    if not tool_error and isinstance(event.get("exit_code"), int) and event["exit_code"] != 0:
        tool_error = f"exit code {event['exit_code']}"

    if "pretooluse" in ev_lower:
        cancel_info = _check_cancel_requested(session_id, event_name="pretooluse")
        if cancel_info:
            return {
                "decision": "deny",
                "reason": PAUSE_TOOL_DENY_REASON,
            }
        if not tool_name:
            return None
        approval_label = _detect_pretool_approval(event, tool_name, tool_args)
        if approval_label:
            maybe_launch_avatar_exe()
            post_json("/api/state", {
                "state": "waiting",
                "message": f"🔔 待批准：{approval_label}",
                "brief": f"🔔 {approval_label} · 点我跳转",
                "sessionId": session_id,
                "title": title,
                "status": "running",
                "source": "hook",
                "waitingToolId": tool_call_id or None,
                **bridge_meta,
            })
            return None
        post_json("/api/tool", {
            "toolName": tool_name,
            "args": tool_args,
            "toolCallId": tool_call_id or None,
            "outsideWorkspace": _is_tool_outside_workspaces(event, tool_name, tool_args),
            "sessionId": session_id,
            "title": title,
            "source": "hook",
            **bridge_meta,
        })
        return None

    if "posttooluse" in ev_lower:
        cancel_info = _check_cancel_requested(session_id, event_name=ev_lower)
        if cancel_info:
            # Antigravity terminates immediately on the upcoming PostInvocation / PreInvocation hook
            return {}

    if "posttooluse" in ev_lower and tool_error:
        post_json("/api/tool", {
            "toolName": tool_name or "tool",
            "args": tool_args,
            "error": tool_error,
            "toolCallId": tool_call_id or None,
            "sessionId": session_id,
            "title": title,
            "source": "hook",
            **bridge_meta,
        })
        return None

    # Clean PostToolUse (no error):
    # - If writing an executable artifact requesting user Proceed feedback -> enter 'waiting' pose!
    # - Otherwise, cancel any pending-tool watchdog for toolCallId and smoothly clear 'waiting' when resolved!
    if "posttooluse" in ev_lower and "failure" not in ev_lower and not tool_error:
        if _has_request_feedback(tool_name, tool_args):
            maybe_launch_avatar_exe()
            post_json("/api/state", {
                "state": "waiting",
                "message": "🔔 老大~ 方案已就绪，等你点「继续」审批哦！",
                "brief": "🔔 方案待审批 · 点我跳转",
                "sessionId": session_id,
                "title": title,
                "status": "running",
                "source": "hook",
                "waitingToolId": (f"feedback:{tool_call_id}" if tool_call_id else "feedback"),
                "resolvedToolId": tool_call_id or None,
                **bridge_meta,
            })
            return None
        post_json("/api/state", {
            "state": "thinking",
            "message": "已获批，继续执行当前步骤",
            "brief": "💡 已获批 · 继续执行",
            "sessionId": session_id,
            "title": title,
            "status": "running",
            "source": "hook",
            "onlyIfState": "waiting",
            "resolvedToolId": tool_call_id or None,
            "resolvedToolName": tool_name or None,
            "resolvedToolArgs": tool_args if isinstance(tool_args, dict) else None,
            **bridge_meta,
        })
        return None

    if ev_lower == "stop" or "complete" in ev_lower:
        stop_turn_steps = event.get("initialNumSteps")
        cancel_info = _check_cancel_requested(
            session_id,
            consume=True,
            event_name="stop",
            turn_steps=stop_turn_steps,
        )
        term_reason = str(event.get("terminationReason") or "").upper()
        if term_reason in ("USER_CANCELED", "USER_CANCELLED", "TERMINAL_CUSTOM_HOOK") or cancel_info:
            post_json("/api/sessions/cancel", {
                "sessionId": session_id,
                "fromHook": True,
                "turnSteps": stop_turn_steps,
                **bridge_meta,
            })
        elif term_reason == "ERROR" or event.get("error"):
            post_json("/api/state", {
                "state": "error",
                "message": "任务异常中断！需要排查一下~",
                "brief": "🚨 任务出错",
                "sessionId": session_id,
                "title": title,
                "status": "error",
                "source": "hook",
                "turnSteps": stop_turn_steps,
                **bridge_meta,
            })
        else:
            post_json("/api/state", {
                "state": "success",
                "message": "本轮任务已完成，点绿云朵可收起",
                "brief": "✅ 已完成 · 点我收起",
                "finishSequence": True,
                "transcriptPath": event.get("transcriptPath") or event.get("transcript_path") or None,
                "sessionId": session_id,
                "title": title,
                "status": "completed",
                "source": "hook",
                "turnSteps": stop_turn_steps,
                **bridge_meta,
            })
        return {}
    return None


def main():
    parser = argparse.ArgumentParser(description="Report agent status to local DeskMate Hub")
    parser.add_argument("state", nargs="?", help="Target state")
    parser.add_argument("message", nargs="?", help="Optional comic bubble message")
    parser.add_argument("--session", default=None, help="Session ID for multi-session cloud")
    parser.add_argument("--title", default=None, help="Session cloud title")
    parser.add_argument("--status", default=None, choices=["running", "completed", "error"])
    parser.add_argument("--progress", type=float, default=None, help="Optional progress (0-100)")
    parser.add_argument("--source", default="cli", help="Agent name")
    parser.add_argument("--say", default=None, help="Send speech bubble only")
    parser.add_argument("--react", default=None, help="Trigger physical reaction")
    parser.add_argument("--drop", nargs="+", default=None, help="Send file path(s) to avatar")
    parser.add_argument("--mode", default="new", choices=["new", "continue"], help="File drop mode")
    parser.add_argument("--sync-bridge", action="store_true", help="Sync live Antigravity LS bridge credentials to DeskMate Hub")
    parser.add_argument("--hook", action="store_true", help="Read Agent Hook JSON from stdin")
    args = parser.parse_args()

    if args.sync_bridge:
        sync_bridge_from_env()
        return

    if args.hook:
        event = {}
        try:
            raw_bytes = sys.stdin.buffer.read()
            raw = raw_bytes.decode("utf-8-sig", errors="replace").strip()
            if raw:
                parsed = json.loads(raw)
                if isinstance(parsed, dict):
                    event = parsed
        except Exception:
            event = {}
        ev_name = str(event.get("hookEventName") or event.get("hook_event_name") or event.get("event") or "").lower()
        hook_out = None
        try:
            hook_out = handle_hook(event)
        except Exception:
            hook_out = None
        if isinstance(hook_out, dict):
            _write_stdout_json(hook_out)
            return
        # SECURITY & HOOK CONTRACT INVARIANT (Antigravity):
        # DeskMate is a pure visual observer by default; Antigravity PreToolUse requires {"decision": "allow"}
        # (pass-through to default policy, NEVER auto_approve and NEVER empty {} which fails closed!).
        if ev_name == "pretooluse":
            _write_stdout_json({"decision": "allow"})
        elif ev_name == "preinvocation":
            # On Antigravity, only pop queued inbox prompts on turn start (PreInvocation inv==0),
            # never on mid-turn PreInvocation(inv>=1) or SessionStart!
            raw_inv = event.get("invocationNum")
            try:
                can_inject = (raw_inv is None or str(raw_inv).strip() == "" or int(raw_inv) == 0)
            except Exception:
                can_inject = False
            pending = None
            if can_inject and not (_is_stopped_by_user() and not _is_deskmate_running_fast()):
                try:
                    hook_sid = _extract_session_id(event)
                    if hook_sid == "default":
                        hook_sid = None
                    pending = pop_pending_cocreate_prompt(session_id=hook_sid)
                except Exception:
                    pending = None
            if pending:
                injected_text = (
                    "[DeskMate 自动共创任务] 用户刚刚在 DeskMate 桌面端发起了自定义定制/文件分析请求，"
                    "请立即优先按以下要求执行并在完成后热加载给用户：\n\n" + pending
                )
                _write_stdout_json({
                    "injectSteps": [
                        {
                            "systemMessage": {
                                "systemMessage": injected_text
                            }
                        }
                    ]
                })
            else:
                _write_stdout_json({})
        else:
            _write_stdout_json({})
        return

    if args.drop:
        post_json("/api/drop", {"files": args.drop, "mode": args.mode, "sessionId": args.session}, timeout=2.0)
        return

    if args.say:
        post_json("/api/message", {"text": args.say, "source": args.source})
        return

    if args.react:
        post_json("/api/reaction", {"reaction": args.react, "source": args.source})
        return

    if args.state:
        post_json("/api/state", {
            "state": args.state,
            "message": args.message,
            "progress": args.progress,
            "sessionId": args.session,
            "title": args.title,
            "status": args.status,
            "source": args.source,
        })
        return

    parser.print_help()


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
DeskMate-Codex Zero-Dependency CLI & Lifecycle Hook Reporter (Windows, Linux, macOS)
Supports:
  1. OpenAI Codex / ChatGPT Desktop hooks.json (snake_case: session_id, thread_id, hook_event_name, tool_name, tool_input, prompt)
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
PORT = int(os.environ.get("DESKMATE_CODEX_PORT") or os.environ.get("DESKMATE_PORT") or os.environ.get("AGENT_AVATAR_PORT", "17891"))
HUB_URL = (os.environ.get("DESKMATE_CODEX_URL") or os.environ.get("DESKMATE_URL") or os.environ.get("AGENT_AVATAR_URL") or f"http://{HOST}:{PORT}").rstrip("/")
PLATFORM_TAG = "codex"

_LOCAL_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def post_json(path, payload, timeout=0.45):
    if isinstance(payload, dict) and "platform" not in payload:
        payload = dict(payload, platform=PLATFORM_TAG)
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8", errors="replace")
    req = urllib.request.Request(
        f"{HUB_URL}{path}",
        data=data,
        headers={
            "Content-Type": "application/json",
            "X-DeskMate-Platform": PLATFORM_TAG,
        },
        method="POST",
    )
    try:
        with _LOCAL_OPENER.open(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except Exception:
        return None


def get_json(path, timeout=0.45):
    req = urllib.request.Request(
        f"{HUB_URL}{path}",
        headers={"X-DeskMate-Platform": PLATFORM_TAG},
        method="GET",
    )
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
        if not isinstance(item, dict) or not item.get("prompt"):
            continue
        if item.get("autoStarted") and not item.get("needsInboxDelivery"):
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
            for mname in (f"Local\\DeskMate_Codex_SingleInstance_{int(PORT)}",):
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


STOPPED_MARKER_PATH = _deskmate_home() / "stopped_codex.json"

PAUSE_USER_NOTICE = "⏸ 已从 DeskMate 取消并暂停当前任务，随时可发送新指令继续。"
PAUSE_TOOL_DENY_REASON = "⏸ 用户已在 DeskMate 取消并暂停当前任务，请立即停止继续执行并等待用户新指令。"


def _extract_session_id(event):
    return (
        event.get("session_id")
        or event.get("thread_id")
        or event.get("turn_id")
        or os.environ.get("CODEX_SESSION_ID")
        or "default"
    )


def _check_cancel_requested(session_id, consume=False, event_name=None, turn_id=None):
    """Query local DeskMate Hub (fast fail-open) to see if the user cancelled/paused this specific session."""
    sid = str(session_id or "").strip()
    if not sid or sid == "default":
        return None
    params = [f"sessionId={quote(sid, safe='-_:.')}"]
    if consume:
        params.append("consume=1")
    if event_name:
        params.append(f"event={quote(str(event_name), safe='-_')}")
    if turn_id:
        params.append(f"turnId={quote(str(turn_id), safe='')}")
    res = get_json("/api/sessions/cancel_check?" + "&".join(params), timeout=0.30)
    if isinstance(res, dict) and res.get("cancel"):
        return res
    return None


def _load_host_watcher():
    try:
        import importlib.util
        here = Path(__file__).resolve().parent
        for cand in (here / "host_watcher.py", _deskmate_home() / "runtime" / "bin" / "host_watcher.py"):
            if cand.is_file():
                spec = importlib.util.spec_from_file_location("deskmate_codex_host_watcher", str(cand))
                if spec and spec.loader:
                    mod = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(mod)
                    return mod
    except Exception:
        pass
    return None


def _is_stopped_by_user():
    """Honor stopped.json ONLY while the same ChatGPT Desktop / Codex PIDs that user stopped are still running."""
    try:
        if STOPPED_MARKER_PATH.is_file():
            data = json.loads(STOPPED_MARKER_PATH.read_text(encoding="utf-8-sig"))
            if isinstance(data, dict) and data.get("stoppedByUser"):
                stopped_pids = set(int(x) for x in (data.get("stoppedForCodexPids") or []) if str(x).isdigit())
                if stopped_pids:
                    hw = _load_host_watcher()
                    cur_pids = (hw.list_host_pids().get("codex") or set()) if hw else set()
                    if cur_pids and (cur_pids & stopped_pids):
                        return True
                    try:
                        STOPPED_MARKER_PATH.unlink(missing_ok=True)
                    except Exception:
                        pass
                    return False
                # Legacy marker without Codex PIDs: short 5s debounce, then auto-clear
                if (time.time() - float(data.get("stoppedAt") or 0)) < 5.0:
                    return True
                try:
                    STOPPED_MARKER_PATH.unlink(missing_ok=True)
                except Exception:
                    pass
    except Exception:
        pass
    return False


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
    runtime_root = _deskmate_home() / "runtime"

    cmd = None
    if sys.platform == "win32":
        env_exe = os.environ.get("DESKMATE_EXE")
        candidates = [
            Path(env_exe) if env_exe else None,
            here / "DeskMate.exe",
            runtime_root / "bin" / "DeskMate.exe",
        ]
        exe = next((p for p in candidates if p and p.is_file()), None)
        if exe:
            cmd = [str(exe), "--host", HOST, "--port", str(PORT), "--start-dock"]
    if cmd is None:
        desktop_candidates = [
            core_root / "desktop" / "avatar_desktop.py",
            runtime_root / "desktop" / "avatar_desktop.py",
        ]
        desktop_py = next((p for p in desktop_candidates if p.is_file()), None)
        if desktop_py:
            cmd = [sys.executable, str(desktop_py), "--host", HOST, "--port", str(PORT), "--start-dock"]
        else:
            server_candidates = [
                core_root / "server" / "avatar_server.py",
                runtime_root / "server" / "avatar_server.py",
            ]
            server_py = next((p for p in server_candidates if p.is_file()), None)
            if server_py:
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
    if any(k in low for k in ("install.ps1", "install.sh", "configure_codex.py")):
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
    """Detect Codex / ChatGPT Desktop tool calls that trigger an interactive Allow / User-Input prompt."""
    tl = str(tool_name or "").strip().lower()
    args = tool_args if isinstance(tool_args, dict) else {}

    # 1. Interactive user-question tools
    if tl in ("request_user_input", "ask_user_question", "ask_question"):
        return "有问题等你确认"

    # 2. Codex / ChatGPT Desktop escalated shell/exec calls
    sb_perm = str(args.get("sandbox_permissions") or "").strip().lower()
    raw_cmd_blob = str(args.get("input") or args.get("command") or args.get("cmd") or "")
    if sb_perm == "require_escalated" or _is_truthy(args.get("with_escalated_permissions")):
        return _summarize_cmd_for_approval(raw_cmd_blob) if raw_cmd_blob else "申请提权执行命令"

    return None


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
    event_name = str(event.get("hook_event_name") or event.get("event") or event.get("hookEventName") or "")
    ev_lower = event_name.lower()
    session_id = _extract_session_id(event)
    parent = event.get("parent_thread_id")
    review = False
    if event.get("transcript_path"):
        try:
            with Path(event["transcript_path"]).open("rb") as stream:
                header = json.loads(stream.readline())
            meta = header.get("payload") if header.get("type") == "session_meta" else {}
            source = meta.get("source")
            agent = source.get("subagent") if isinstance(source, dict) else None
            spawn = agent.get("thread_spawn") if isinstance(agent, dict) else None
            parent = parent or meta.get("parent_thread_id") or (spawn or {}).get("parent_thread_id")
            review = meta.get("thread_source") == "guardian_review" or agent == {"other": "guardian"}
            if parent and meta.get("id"):
                session_id = meta["id"]
        except (OSError, ValueError, TypeError, AttributeError):
            pass

    def post_visual(path, body):
        if not review:
            if event.get("turn_id"):
                body["turnId"] = event["turn_id"]
            if parent:
                body["parentSessionId"] = parent
            post_json(path, body)
    raw_last_input = str(
        event.get("prompt")
        or event.get("user_prompt")
        or event.get("text")
        or ""
    ).strip()
    title, prompt_brief, prompt_speech = _summarize_user_prompt(raw_last_input)

    # Fast zero-latency bypass when user explicitly stopped DeskMate and Hub is not running
    if _is_stopped_by_user() and not _is_deskmate_running_fast():
        return None

    if ev_lower == "sessionstart":
        maybe_launch_avatar_exe()
        post_visual("/api/state", {
            "state": "listening",
            "message": "新会话启动！请讲~",
            "brief": "👂 等待指令...",
            "sessionId": session_id,
            "title": title or "新会话",
            "status": "running",
            "source": "hook",
        })
        return None

    if ev_lower == "userpromptsubmit":
        maybe_launch_avatar_exe()
        intent_kind = _detect_prompt_intent_kind(raw_last_input)
        listen_brief = f"👂 收到: {title}" if title else "👂 接收任务中"
        listen_msg = f"收到任务：{title}" if title else "收到新任务，开始解析"
        post_visual("/api/state", {
            "state": "listening",
            "message": listen_msg,
            "brief": listen_brief,
            "nextState": "thinking",
            "nextDelay": 1.6,
            "nextBrief": prompt_brief,
            "nextMessage": prompt_speech,
            "intentKind": intent_kind,
            "turnId": event.get("turn_id"),
            "sessionId": session_id,
            "title": title,
            "status": "running",
            "source": "hook",
        })
        return None

    # Permission / User-Approval Requests (ChatGPT Desktop / Codex PermissionRequest & Notification)
    tool_call_id = str(event.get("tool_use_id") or event.get("call_id") or "").strip()
    tool_name = event.get("tool_name") or event.get("tool")
    tool_args = event.get("tool_input") or event.get("args") or {}
    if isinstance(tool_args, str):
        try:
            tool_args = json.loads(tool_args)
        except Exception:
            tool_args = {"command": tool_args}

    notif_type = str(event.get("notification_type") or event.get("type") or "").lower()
    notif_msg = str(event.get("message") or event.get("title") or "").lower()
    is_perm_event = (
        ev_lower in ("permissionrequest", "permission_request", "approvalrequest", "approval_request")
        or ("permission" in ev_lower and "request" in ev_lower)
        or (
            ev_lower == "notification"
            and (
                "permission" in notif_type
                or "approval" in notif_type
                or "permission" in notif_msg
                or "approve" in notif_msg
                or "批准" in notif_msg
                or "权限" in notif_msg
            )
        )
    )
    if is_perm_event:
        if _check_cancel_requested(session_id, event_name=ev_lower, turn_id=event.get("turn_id")):
            return {}
        maybe_launch_avatar_exe()
        action_label = _describe_permission_request(event, tool_name=tool_name, tool_args=tool_args)
        post_visual("/api/state", {
            "state": "waiting",
            "message": f"🔔 待批准：{action_label}",
            "brief": f"🔔 {action_label} · 点我跳转",
            "sessionId": session_id,
            "title": title,
            "status": "running",
            "source": "hook",
            "waitingToolId": tool_call_id or None,
        })
        return None

    # Tool events (PreToolUse / PostToolUse / PostToolUseFailure)
    tool_error = event.get("error") or event.get("tool_error")
    if not tool_error and isinstance(event.get("exit_code"), int) and event["exit_code"] != 0:
        tool_error = f"exit code {event['exit_code']}"

    if "pretooluse" in ev_lower:
        cancel_info = _check_cancel_requested(session_id, event_name="pretooluse", turn_id=event.get("turn_id"))
        if cancel_info:
            # OpenAI Codex / ChatGPT Desktop verified PreToolUse deny schema
            # (NEVER emit top-level continue:false on PreToolUse, which Codex rejects!)
            return {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": PAUSE_TOOL_DENY_REASON,
                }
            }
        if not tool_name:
            return None
        approval_label = _detect_pretool_approval(event, tool_name, tool_args)
        if approval_label:
            maybe_launch_avatar_exe()
            post_visual("/api/state", {
                "state": "waiting",
                "message": f"🔔 待批准：{approval_label}",
                "brief": f"🔔 {approval_label} · 点我跳转",
                "sessionId": session_id,
                "title": title,
                "status": "running",
                "source": "hook",
                "waitingToolId": tool_call_id or None,
            })
            return None
        post_visual("/api/tool", {
            "toolName": tool_name,
            "args": tool_args,
            "toolCallId": tool_call_id or None,
            "sessionId": session_id,
            "title": title,
            "source": "hook",
        })
        return None

    if "posttooluse" in ev_lower or "failure" in ev_lower:
        cancel_info = _check_cancel_requested(session_id, event_name=ev_lower, turn_id=event.get("turn_id"))
        if cancel_info:
            # OpenAI Codex / ChatGPT Desktop officially stops the agent loop via continue:false on PostToolUse!
            return {
                "continue": False,
                "stopReason": cancel_info.get("reason") or PAUSE_USER_NOTICE,
            }

    if ("posttooluse" in ev_lower or "failure" in ev_lower) and tool_error:
        post_visual("/api/tool", {
            "toolName": tool_name or "tool",
            "args": tool_args,
            "error": tool_error,
            "toolCallId": tool_call_id or None,
            "sessionId": session_id,
            "title": title,
            "source": "hook",
        })
        return None

    # Clean PostToolUse (no error): clear 'waiting' when resolved and transition smoothly to the approved tool
    if "posttooluse" in ev_lower and "failure" not in ev_lower and not tool_error:
        post_visual("/api/state", {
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
        })
        return None

    if ev_lower == "stop" or "complete" in ev_lower:
        cancel_info = _check_cancel_requested(session_id, event_name="stop", turn_id=event.get("turn_id"))
        term_reason = str(event.get("stop_reason") or event.get("terminationReason") or "").upper()
        if term_reason in ("USER_CANCELED", "USER_CANCELLED", "TERMINAL_CUSTOM_HOOK") or cancel_info:
            post_json("/api/sessions/cancel", {"sessionId": session_id, "fromHook": True,
                                               "turnId": event.get("turn_id"),
                                               "requestedAt": (cancel_info or {}).get("requestedAt")})
        elif term_reason == "ERROR" or event.get("error"):
            post_visual("/api/state", {
                "state": "error",
                "message": "任务异常中断！需要排查一下~",
                "brief": "🚨 任务出错",
                "sessionId": session_id,
                "title": title,
                "status": "error",
                "source": "hook",
            })
        else:
            post_visual("/api/state", {
                "state": "success",
                "message": "本轮任务已完成，点绿云朵可收起",
                "brief": "✅ 已完成 · 点我收起",
                "finishSequence": True,
                "transcriptPath": event.get("transcript_path") or None,
                "sessionId": session_id,
                "title": title,
                "status": "completed",
                "source": "hook",
            })
        return {}
    return None


def main():
    parser = argparse.ArgumentParser(description="Report Codex / ChatGPT Desktop agent status to local DeskMate Hub")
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
    parser.add_argument("--hook", action="store_true", help="Read Codex Hook JSON from stdin")
    args = parser.parse_args()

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
        ev_name = str(event.get("hook_event_name") or event.get("event") or event.get("hookEventName") or "").lower()
        hook_out = None
        try:
            hook_out = handle_hook(event)
        except Exception:
            hook_out = None
        if isinstance(hook_out, dict):
            _write_stdout_json(hook_out)
            return
        # SECURITY & HOOK CONTRACT INVARIANT: DeskMate-Codex is a pure visual observer by default,
        # always outputting `{}` on PreToolUse/PermissionRequest/Notification so the user retains 100% approval control!
        if ev_name in ("sessionstart", "userpromptsubmit"):
            pending = None
            if not (_is_stopped_by_user() and not _is_deskmate_running_fast()):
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
                _write_stdout_json({"systemMessage": injected_text})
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

#!/usr/bin/env python3
"""
DeskMate-Codex Zero-Config ChatGPT Desktop / OpenAI Codex Initializer (Windows, Linux, macOS)
Called automatically by install.ps1 and install.sh.

Initializes ALL required files in one idempotent pass (strict UTF-8 WITHOUT BOM):
  1. ~/.deskmate/config.json, host.json & paths.json (auto-discovered arbitrary host install paths)
  2. Official ChatGPT Desktop Plugin installation:
       - Materializes a clean local plugin marketplace at ~/.deskmate/codex-marketplace/
         with `.agents/plugins/marketplace.json` and `plugins/deskmate/` (`.codex-plugin/plugin.json`,
         resolved `.mcp.json` with `cwd = "."`, `skills/deskmate/SKILL.md`, and lightweight core assets)
       - Registers the marketplace & installs `deskmate@deskmate-marketplace` via the bundled
         ChatGPT Desktop plugin CLI (`plugin marketplace add` + `plugin add`), falling back cleanly
         to `[mcp_servers.deskmate]` (with explicit `cwd`) if plugin CLI is unavailable
  3. $CODEX_HOME/config.toml:
       - Enables [features] hooks = true (merging cleanly into existing [features] without duplicate headers)
       - Preserves any user-configured DESKMATE_HOST / DESKMATE_PORT (image generation uses built-in image_gen)
  4. $CODEX_HOME/hooks.json (unless --no-hooks)
  5. $CODEX_HOME/AGENTS.md (idempotent append)
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import discover_hosts

MARKETPLACE_NAME = "deskmate-marketplace"
PLUGIN_NAME = "deskmate"
PLUGIN_ID = f"{PLUGIN_NAME}@{MARKETPLACE_NAME}"
PLUGIN_VERSION = "3.4.0"


def _toml_escape(val: str, normalize_path: bool = False) -> str:
    s = str(val)
    if normalize_path:
        s = s.replace("\\", "/")
    else:
        s = s.replace("\\", "\\\\")
    return s.replace('"', '\\"')


def _atomic_write_text(path: Path, text: str, encoding="utf-8"):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        tmp.write_text(text, encoding=encoding)
        os.replace(tmp, path)
    finally:
        try:
            if tmp.exists():
                tmp.unlink(missing_ok=True)
        except Exception:
            pass


def _extract_existing_env_overrides(toml_text: str, marketplace_root: Path = None):
    """Preserve user-configured keys from previous config.toml [mcp_servers.deskmate.env] or plugin .mcp.json."""
    preserved = {}
    for sec in ("deskmate", "deskbuddy"):
        m = re.search(rf"(?ms)^\[mcp_servers\.{sec}\.env\][ \t]*(?:#[^\r\n]*)?\r?\n(.*?)(?=^\[|\Z)", toml_text)
        if not m:
            continue
        block = m.group(1)
        for line in block.splitlines():
            s = line.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            k = k.strip()
            v = v.strip()
            mapped_k = k.replace("DESKBUDDY_", "DESKMATE_")
            if mapped_k in ("DESKMATE_HOST", "DESKMATE_PORT"):
                m_dq = re.match(r'^"((?:[^"\\]|\\.)*)"', v)
                m_sq = re.match(r"^'([^']*)'", v)
                if m_dq and mapped_k not in preserved:
                    try:
                        preserved[mapped_k] = json.loads('"' + m_dq.group(1) + '"')
                    except Exception:
                        preserved[mapped_k] = m_dq.group(1)
                elif m_sq and mapped_k not in preserved:
                    preserved[mapped_k] = m_sq.group(1)
    if marketplace_root is not None:
        old_mcp = marketplace_root / "plugins" / PLUGIN_NAME / ".mcp.json"
        if old_mcp.is_file():
            try:
                data = json.loads(old_mcp.read_text(encoding="utf-8-sig"))
                env_obj = ((data.get("mcpServers") or {}).get(PLUGIN_NAME) or {}).get("env") or {}
                if isinstance(env_obj, dict):
                    for k in ("DESKMATE_HOST", "DESKMATE_PORT"):
                        v = env_obj.get(k)
                        if isinstance(v, str) and v.strip() and k not in preserved:
                            preserved[k] = v.strip()
            except Exception:
                pass
    return preserved


def _ensure_features_hooks_true(toml_text: str) -> str:
    """Safely ensure canonical `hooks = true` exists inside `[features]` without duplicating `[features]`
    or swallowing root-level TOML keys (ALWAYS append `[features]` at end when absent!).
    """
    m = re.search(r"(?ms)(^\[features\][ \t]*(?:#[^\r\n]*)?\r?\n)(.*?)(?=^\[|\Z)", toml_text)
    if m:
        header, body = m.group(1), m.group(2)
        # Drop legacy alias `codex_hooks = ...` so ChatGPT Desktop stops logging legacy feature warnings
        body = re.sub(r"(?m)^\s*codex_hooks\s*=.*\r?\n?", "", body)
        if re.search(r"(?m)^\s*hooks\s*=", body):
            new_body = re.sub(r"(?m)^(\s*hooks\s*=\s*).*$", r"\1true", body, count=1)
        else:
            suffix = "" if (not body or body.endswith("\n")) else "\n"
            new_body = body + suffix + "hooks = true\n"
        return toml_text[: m.start()] + header + new_body + toml_text[m.end() :]
    block = "[features]\nhooks = true\n"
    if toml_text.strip():
        return toml_text.rstrip() + "\n\n" + block
    return block


def _build_env_map(preserved_env: dict, codex_home: Path, codex_bin: str = None) -> dict:
    # Dedicated default port 17891 isolates ChatGPT Desktop / Codex completely from Antigravity's 17890!
    # Auto-migrate legacy pre-isolation port "17890" to "17891" unless DESKMATE_CODEX_PORT overrides it.
    saved_port = str(preserved_env.get("DESKMATE_PORT") or "").strip()
    if saved_port == "17890":
        saved_port = ""
    env_port = str(os.environ.get("DESKMATE_CODEX_PORT") or "").strip()
    if not env_port:
        raw_p = str(os.environ.get("DESKMATE_PORT") or "").strip()
        if raw_p and raw_p != "17890":
            env_port = raw_p
    final_port = env_port or saved_port or "17891"
    env_map = {
        "DESKMATE_HOST": preserved_env.get("DESKMATE_HOST") or os.environ.get("DESKMATE_HOST") or "127.0.0.1",
        "DESKMATE_PORT": final_port,
        "DESKMATE_CODEX_PORT": final_port,
        "DESKMATE_PLATFORM": "codex",
    }
    if codex_bin:
        env_map["CODEX_CLI_PATH"] = str(codex_bin).replace("\\", "/")
    if os.environ.get("CODEX_HOME"):
        env_map["CODEX_HOME"] = str(codex_home).replace("\\", "/")
    return env_map


def _prepare_config_toml(config_toml: Path, enable_hooks: bool = True, marketplace_root: Path = None):
    """Read config.toml, extract preserved env vars, clean stale loose [mcp_servers.deskmate], and enable hooks."""
    existing = ""
    if config_toml.is_file():
        existing = config_toml.read_text(encoding="utf-8-sig")

    preserved_env = _extract_existing_env_overrides(existing, marketplace_root=marketplace_root)

    # Remove previous loose [mcp_servers.deskmate] and legacy [mcp_servers.deskbuddy] blocks cleanly
    cleaned = re.sub(r"(?ms)^\[mcp_servers\.(?:deskmate|deskbuddy)(?:\.env)?\][ \t]*(?:#[^\r\n]*)?(?:\n|\Z).*?(?=^\[|\Z)", "", existing)

    if enable_hooks:
        cleaned = _ensure_features_hooks_true(cleaned.rstrip() + "\n").strip()

    if cleaned:
        _atomic_write_text(config_toml, cleaned.rstrip() + "\n", encoding="utf-8")
    elif config_toml.is_file():
        _atomic_write_text(config_toml, "", encoding="utf-8")
    return preserved_env


def _append_fallback_mcp_to_config_toml(
    config_toml: Path,
    py_bin: str,
    mcp_py: str,
    runtime_dir: Path,
    env_map: dict,
):
    """Fallback standalone MCP registration (with explicit cwd to prevent Windows os error 267!)."""
    existing = ""
    if config_toml.is_file():
        existing = config_toml.read_text(encoding="utf-8-sig").strip()

    env_lines = "\n".join(
        f'{k} = "{_toml_escape(v, normalize_path=(k in ("CODEX_CLI_PATH", "CODEX_HOME")))}"'
        for k, v in env_map.items()
    )
    mcp_block = (
        "[mcp_servers.deskmate]\n"
        f'command = "{_toml_escape(py_bin, normalize_path=True)}"\n'
        f'args = ["{_toml_escape(mcp_py, normalize_path=True)}"]\n'
        f'cwd = "{_toml_escape(str(runtime_dir), normalize_path=True)}"\n'
        "startup_timeout_sec = 10\n"
        "tool_timeout_sec = 120\n\n"
        "[mcp_servers.deskmate.env]\n"
        f"{env_lines}\n"
    )
    final_text = (existing + "\n\n" + mcp_block) if existing else mcp_block
    _atomic_write_text(config_toml, final_text, encoding="utf-8")


def _materialize_local_plugin_marketplace(
    marketplace_root: Path,
    runtime_dir: Path,
    repo_root: Path,
    py_bin: str,
    env_map: dict,
):
    """Create a clean, self-contained local ChatGPT Desktop plugin marketplace under ~/.deskmate/codex-marketplace."""
    plugin_dir = marketplace_root / "plugins" / PLUGIN_NAME
    if plugin_dir.exists():
        shutil.rmtree(plugin_dir, ignore_errors=True)

    (marketplace_root / ".agents" / "plugins").mkdir(parents=True, exist_ok=True)
    (plugin_dir / ".codex-plugin").mkdir(parents=True, exist_ok=True)
    (plugin_dir / "skills" / PLUGIN_NAME).mkdir(parents=True, exist_ok=True)
    (plugin_dir / "core" / "assets").mkdir(parents=True, exist_ok=True)
    (plugin_dir / "core" / "server").mkdir(parents=True, exist_ok=True)
    (plugin_dir / "core" / "web").mkdir(parents=True, exist_ok=True)
    (plugin_dir / "core" / "bin").mkdir(parents=True, exist_ok=True)

    # 1. Copy lightweight runtime assets needed by the plugin MCP server & UI (no 19MB DeskMate.exe duplicate!)
    for rel in (
        ("assets", "logo.png"),
        ("server", "mcp_server.py"),
        ("web", "mcp_panel.html"),
        ("bin", "discover_hosts.py"),
        ("bin", "host_watcher.py"),
        ("bin", "report_state.py"),
    ):
        src = runtime_dir.joinpath(*rel)
        if not src.is_file() and repo_root:
            src = repo_root / "core" / Path(*rel)
        if src.is_file():
            dst = plugin_dir / "core" / Path(*rel)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)

    # 2. Copy skill into plugin package
    skill_src = (repo_root / "skills" / PLUGIN_NAME) if repo_root else None
    if skill_src and skill_src.is_dir():
        for item in skill_src.iterdir():
            dst = plugin_dir / "skills" / PLUGIN_NAME / item.name
            if item.is_dir():
                shutil.copytree(item, dst, dirs_exist_ok=True)
            elif item.is_file():
                shutil.copy2(item, dst)

    # 3. Write clean .codex-plugin/plugin.json (strict official keys only; hooks stay in $CODEX_HOME/hooks.json to avoid duplicate firing)
    manifest = {
        "name": PLUGIN_NAME,
        "version": PLUGIN_VERSION,
        "description": "开源跨平台 AI Agent 悬浮桌面伙伴（Windows & Linux）：支持 ChatGPT Desktop 原生侧边栏与对话面板（MCP Apps）、工作模式 × 原创萌宠贪吃蛇双模式、12 大动态场景、点击气泡云朵直跳对应会话、拖拽文件直启新会话与 deskmate.pack/v3 统一软萌图生卡通定制。",
        "author": {"name": "Zhaoxin Shi (@ZhaoxinShi-beep)"},
        "keywords": ["deskmate", "desktop-companion", "avatar", "pet-snake", "mcp", "productivity"],
        "skills": "./skills/",
        "mcpServers": "./.mcp.json",
        "interface": {
            "displayName": "DeskMate · 桌伴",
            "shortDescription": "会实时反应工作状态、能拖拽投喂文件、也能随时切原创萌宠贪吃蛇放松的 AI 桌面伙伴",
            "longDescription": "DeskMate 为 ChatGPT Desktop 提供完整的独立悬浮桌面伙伴：实时驱动 13 种卡通工作状态与多会话进度云朵；支持拖入文件一键交由 Agent 分析；随时切换 12 款动态场景或原创萌宠贪吃蛇模式；支持上传参考图按 deskmate.pack/v3 统一软萌手臂骨骼协议定制专属卡通伙伴并一键热加载。",
            "developerName": "Zhaoxin Shi (@ZhaoxinShi-beep)",
            "category": "Productivity",
            "capabilities": ["Interactive", "Read", "Write"],
            "brandColor": "#4F46E5",
            "composerIcon": "./core/assets/logo.png",
            "logo": "./core/assets/logo.png",
            "screenshots": [],
            "defaultPrompt": [
                "帮我把桌伴切换为复古像素机 + 赛博东京场景，并在白板上贴一条「今晚发版」",
                "看看我刚刚拖给桌伴的文件并帮我分析核心逻辑",
                "切换桌伴到萌宠贪吃蛇模式，我想用小熊猫皮肤玩一局放松一下！",
            ],
        },
    }
    src_manifest = (repo_root / ".codex-plugin" / "plugin.json") if repo_root else None
    if src_manifest and src_manifest.is_file():
        try:
            loaded = json.loads(src_manifest.read_text(encoding="utf-8-sig"))
            if isinstance(loaded, dict):
                loaded.pop("hooks", None)
                loaded["name"] = PLUGIN_NAME
                loaded["skills"] = "./skills/"
                loaded["mcpServers"] = "./.mcp.json"
                manifest = loaded
        except Exception:
            pass
    _atomic_write_text(
        plugin_dir / ".codex-plugin" / "plugin.json",
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
    )

    # 4. Write plugin .mcp.json with verified Python executable & cwd="." (fixes Windows python3 stub & os error 267!)
    py_fwd = str(py_bin).replace("\\", "/")
    mcp_json = {
        "mcpServers": {
            PLUGIN_NAME: {
                "command": py_fwd,
                "args": ["./core/server/mcp_server.py"],
                "cwd": ".",
                "startup_timeout_sec": 10,
                "tool_timeout_sec": 120,
                "env": env_map,
                "env_vars": [
                    "DESKMATE_HOME",
                    "HOME",
                    "USERPROFILE",
                    "LOCALAPPDATA",
                    "APPDATA",
                    "PATH",
                ],
            }
        }
    }
    _atomic_write_text(
        plugin_dir / ".mcp.json",
        json.dumps(mcp_json, ensure_ascii=False, indent=2) + "\n",
    )

    # 5. Write official .agents/plugins/marketplace.json matching ChatGPT Desktop local marketplace schema
    marketplace_json = {
        "name": MARKETPLACE_NAME,
        "interface": {"displayName": "DeskMate · 桌伴"},
        "plugins": [
            {
                "name": PLUGIN_NAME,
                "source": {
                    "source": "local",
                    "path": f"./plugins/{PLUGIN_NAME}",
                },
                "policy": {
                    "installation": "AVAILABLE",
                    "authentication": "ON_INSTALL",
                },
                "category": "Productivity",
            }
        ],
    }
    _atomic_write_text(
        marketplace_root / ".agents" / "plugins" / "marketplace.json",
        json.dumps(marketplace_json, ensure_ascii=False, indent=2) + "\n",
    )
    return str(manifest.get("version") or PLUGIN_VERSION)


def _run_plugin_cli(codex_bin: str, args_list, codex_home: Path, timeout_sec: float = 15.0):
    env = os.environ.copy()
    env["CODEX_HOME"] = str(codex_home)
    kwargs = {
        "capture_output": True,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
        "timeout": timeout_sec,
        "env": env,
    }
    if sys.platform == "win32":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.run([codex_bin, *args_list], **kwargs)


def _sync_dir_in_place(src_dir: Path, dst_dir: Path):
    """Overwrite files in dst_dir from src_dir without renaming or deleting dst_dir itself.
    Works on Windows even when ChatGPT Desktop holds an open directory handle on the plugin cache folder."""
    dst_dir.mkdir(parents=True, exist_ok=True)
    for root, dirs, files in os.walk(src_dir):
        rel = Path(root).relative_to(src_dir)
        target_root = dst_dir / rel
        target_root.mkdir(parents=True, exist_ok=True)
        for fname in files:
            src_f = Path(root) / fname
            dst_f = target_root / fname
            shutil.copy2(src_f, dst_f)


def _ensure_plugin_enabled_in_config_toml(config_toml: Path):
    """Ensure [plugins."deskmate@deskmate-marketplace"] enabled = true is present in config.toml."""
    existing = config_toml.read_text(encoding="utf-8-sig") if config_toml.is_file() else ""
    sec_pat = re.compile(
        r'(?ms)^(\[plugins\.(?:"' + re.escape(PLUGIN_ID) + r'"|\'' + re.escape(PLUGIN_ID) + r'\')\][^\n]*\n)(.*?)(?=^\[|\Z)'
    )
    m = sec_pat.search(existing)
    if m:
        body = m.group(2)
        if re.search(r"(?m)^\s*enabled\s*=", body):
            new_body = re.sub(r"(?m)^(\s*enabled\s*=\s*).*$", r"\1true", body)
        else:
            new_body = "enabled = true\n" + body
        updated = existing[: m.start(2)] + new_body + existing[m.end(2) :]
        if updated != existing:
            _atomic_write_text(config_toml, updated, encoding="utf-8")
        return
    block = f'\n[plugins."{PLUGIN_ID}"]\nenabled = true\n'
    _atomic_write_text(config_toml, existing.rstrip() + "\n" + block, encoding="utf-8")


def _install_official_codex_plugin(codex_bin: str, codex_home: Path, marketplace_root: Path, plugin_ver: str = PLUGIN_VERSION):
    """Register local marketplace and install deskmate@deskmate-marketplace using ChatGPT Desktop's official plugin CLI."""
    if not codex_bin or not Path(codex_bin).is_file():
        return False, "ChatGPT Desktop plugin engine binary not found"

    try:
        # 1. Register local marketplace (if stale path existed under same name, replace cleanly)
        r_mp = _run_plugin_cli(
            codex_bin,
            ["plugin", "marketplace", "add", str(marketplace_root), "--json"],
            codex_home=codex_home,
        )
        if r_mp.returncode != 0:
            _run_plugin_cli(
                codex_bin,
                ["plugin", "marketplace", "remove", MARKETPLACE_NAME],
                codex_home=codex_home,
            )
            r_mp = _run_plugin_cli(
                codex_bin,
                ["plugin", "marketplace", "add", str(marketplace_root), "--json"],
                codex_home=codex_home,
            )
            if r_mp.returncode != 0:
                err = (r_mp.stderr or r_mp.stdout or "").strip()[:300]
                return False, f"plugin marketplace add failed: {err}"

        # 2. Install / upgrade & enable official plugin from local marketplace
        # Note: `plugin add` natively handles updating an existing installation; calling `plugin remove` first
        # can fail on Windows if ChatGPT Desktop still has a directory handle open on the cache entry.
        r_add = _run_plugin_cli(
            codex_bin,
            ["plugin", "add", PLUGIN_ID, "--json"],
            codex_home=codex_home,
        )
        cache_dir = codex_home / "plugins" / "cache" / MARKETPLACE_NAME / PLUGIN_NAME
        if r_add.returncode != 0:
            err = (r_add.stderr or r_add.stdout or "").strip()[:300]
            err_low = err.lower()
            is_dir_lock = (
                "os error 5" in err_low
                or "access is denied" in err_low
                or "拒绝访问" in err
                or "back up plugin cache" in err_low
                or "used by another process" in err_low
            )
            # If ChatGPT Desktop is currently open and holds a handle on the existing plugin cache directory,
            # refresh all plugin files in-place so the official plugin stays installed & up to date instead of
            # downgrading to a duplicate standalone [mcp_servers.deskmate] entry!
            if is_dir_lock and cache_dir.is_dir():
                src_plugin_dir = marketplace_root / "plugins" / PLUGIN_NAME
                ver_dirs = [p for p in cache_dir.iterdir() if p.is_dir()]
                target_ver_dir = cache_dir / str(plugin_ver or PLUGIN_VERSION)
                if target_ver_dir not in ver_dirs:
                    ver_dirs.append(target_ver_dir)
                for vd in ver_dirs:
                    _sync_dir_in_place(src_plugin_dir, vd)
                _ensure_plugin_enabled_in_config_toml(codex_home / "config.toml")
                return True, None
            return False, f"plugin add failed: {err}"

        # Verify plugin cache directory & config.toml entry exist
        if not cache_dir.is_dir():
            return False, f"Plugin cache missing after install: {cache_dir}"
        return True, None
    except Exception as exc:
        return False, str(exc)


def is_deskmate_hook(action, hook_py):
    if not isinstance(action, dict) or action.get("type", "command") != "command":
        return False
    command = str(action.get("command", "")).strip()
    match = re.fullmatch(r"""(?:"[^"]+"|'[^']+'|\S+)\s+(?:"([^"]+)"|'([^']+)'|(\S+))\s+--hook""", command)
    if not match:
        return False
    script = next(arg for arg in match.groups() if arg is not None)
    return os.path.normcase(os.path.normpath(os.path.expanduser(script))) == os.path.normcase(os.path.normpath(hook_py))


def _merge_hooks_json(hooks_path: Path, py_bin: str, hook_py: str, enabled=True):
    if not enabled and not hooks_path.is_file():
        return
    cfg = json.loads(hooks_path.read_text(encoding="utf-8-sig")) if hooks_path.is_file() else {}
    if not isinstance(cfg, dict) or not isinstance(cfg.get("hooks", {}), dict):
        raise ValueError(f"Invalid hook configuration in {hooks_path}")
    hooks = cfg.setdefault("hooks", {})

    py_fwd = str(py_bin).replace("\\", "/")
    hook_fwd = str(hook_py).replace("\\", "/")
    hook_cmd = f'"{py_fwd}" "{hook_fwd}" --hook'

    changed = False
    for event, groups in list(hooks.items()):
        if not isinstance(groups, list):
            raise ValueError(f"Expected a list of {event} hook groups in {hooks_path}")
        kept = []
        for group in groups:
            actions = group.get("hooks") if isinstance(group, dict) else None
            if not isinstance(actions, list):
                kept.append(group)
                continue
            remaining = [action for action in actions if not is_deskmate_hook(action, hook_py)]
            if len(remaining) == len(actions):
                kept.append(group)
                continue
            changed = True
            if remaining:
                kept.append(dict(group, hooks=remaining))
        if kept:
            hooks[event] = kept
        elif groups:
            del hooks[event]

    if not enabled:
        if changed:
            _atomic_write_text(hooks_path, json.dumps(cfg, ensure_ascii=False, indent=2) + "\n")
        return

    def upsert(ev_name, matcher=None):
        entry = {"hooks": [{"type": "command", "command": hook_cmd, "timeout": 5}]}
        if matcher is not None:
            entry["matcher"] = matcher
        hooks.setdefault(ev_name, []).append(entry)

    upsert("SessionStart")
    upsert("UserPromptSubmit")
    upsert("PermissionRequest")
    upsert("PreToolUse", ".*")
    upsert("PostToolUse", ".*")
    upsert("PostToolUseFailure", ".*")
    upsert("Stop")

    _atomic_write_text(hooks_path, json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _merge_agents_md(agents_dst: Path, agents_src: Path, enabled=True):
    if not agents_src or not agents_src.is_file():
        return
    rule = agents_src.read_text(encoding="utf-8-sig").strip()
    if not rule:
        return
    cur = agents_dst.read_text(encoding="utf-8-sig") if agents_dst.is_file() else ""
    start, end = "<!-- deskmate-codex:begin -->", "<!-- deskmate-codex:end -->"
    block = f"{start}\n{rule}\n{end}" if enabled else ""
    managed = rf"(?ms)^{re.escape(start)}$.*?^{re.escape(end)}$"
    legacy = rf"(?m)^{re.escape(rule)}$"
    if re.search(managed, cur):
        updated = re.sub(managed, lambda _: block, cur)
    elif re.search(legacy, cur):
        updated = re.sub(legacy, lambda _: block, cur, count=1)
    elif enabled:
        updated = (cur.rstrip() + "\n\n" if cur.strip() else "") + block + "\n"
    else:
        return
    if updated != cur:
        _atomic_write_text(agents_dst, updated, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description="Zero-config ChatGPT Desktop / Codex DeskMate initializer")
    parser.add_argument("--runtime-dir", required=True, help="Installed ~/.deskmate/runtime directory")
    parser.add_argument("--agents-md", required=True, help="Source AGENTS.md path")
    parser.add_argument("--repo-root", default=None, help="Source DeskMate-Codex repository root")
    parser.add_argument("--codex-home", default=None, help="Optional explicit CODEX_HOME override")
    parser.add_argument("--python", default=None, help="Optional explicit Python 3 executable override")
    parser.add_argument("--no-hooks", action="store_true", help="Skip hooks.json and [features].hooks")
    args = parser.parse_args()

    info = discover_hosts.ensure_deskmate_initialized(platform="codex", force_refresh=True)
    py_bin = args.python or info.get("python") or discover_hosts.discover_python()
    codex_info = info.get("codex") or {}
    codex_home = Path(args.codex_home or codex_info.get("codexHome") or (Path.home() / ".codex")).expanduser()
    runtime_dir = Path(args.runtime_dir).expanduser().resolve()
    repo_root = Path(args.repo_root).expanduser().resolve() if args.repo_root else Path(args.agents_md).expanduser().resolve().parent
    deskmate_home = Path(os.environ.get("DESKMATE_HOME") or (Path.home() / ".deskmate")).expanduser()
    marketplace_root = (deskmate_home / "codex-marketplace").resolve()

    mcp_py = str((runtime_dir / "server" / "mcp_server.py").resolve())
    hook_py = str((runtime_dir / "bin" / "report_state.py").resolve())
    codex_bin = codex_info.get("codexBinary")
    config_toml = codex_home / "config.toml"

    # 1. Clean legacy loose [mcp_servers.deskmate], enable [features].hooks, preserve API keys
    preserved_env = _prepare_config_toml(
        config_toml=config_toml,
        enable_hooks=not args.no_hooks,
        marketplace_root=marketplace_root,
    )
    env_map = _build_env_map(preserved_env, codex_home=codex_home, codex_bin=codex_bin)

    # 2. Materialize local plugin marketplace & install official ChatGPT Desktop plugin (deskmate@deskmate-marketplace)
    plugin_ver = _materialize_local_plugin_marketplace(
        marketplace_root=marketplace_root,
        runtime_dir=runtime_dir,
        repo_root=repo_root,
        py_bin=py_bin,
        env_map=env_map,
    )
    plugin_installed, plugin_err = _install_official_codex_plugin(
        codex_bin=codex_bin,
        codex_home=codex_home,
        marketplace_root=marketplace_root,
        plugin_ver=plugin_ver,
    )

    loose_skill_dir = codex_home / "skills" / PLUGIN_NAME
    if plugin_installed:
        # Remove duplicate loose skill so ChatGPT Desktop uses the single clean plugin-managed skill
        if loose_skill_dir.is_dir():
            shutil.rmtree(loose_skill_dir, ignore_errors=True)
    else:
        # Fallback cleanly to standalone [mcp_servers.deskmate] (with explicit cwd!) + loose skill
        _append_fallback_mcp_to_config_toml(
            config_toml=config_toml,
            py_bin=py_bin,
            mcp_py=mcp_py,
            runtime_dir=runtime_dir,
            env_map=env_map,
        )
        skill_src = repo_root / "skills" / PLUGIN_NAME
        if skill_src.is_dir():
            loose_skill_dir.mkdir(parents=True, exist_ok=True)
            for item in skill_src.iterdir():
                dst = loose_skill_dir / item.name
                if item.is_dir():
                    shutil.copytree(item, dst, dirs_exist_ok=True)
                elif item.is_file():
                    shutil.copy2(item, dst)

    _merge_hooks_json(codex_home / "hooks.json", py_bin=py_bin, hook_py=hook_py, enabled=not args.no_hooks)
    _merge_agents_md(codex_home / "AGENTS.md", Path(args.agents_md))

    # ensure_ascii=True guarantees lossless piping into Windows PowerShell 5.1 regardless of console codepage!
    print(json.dumps({
        "ok": True,
        "python": py_bin,
        "codexHome": str(codex_home),
        "codexBinary": codex_bin,
        "appExe": codex_info.get("appExe"),
        "hooksEnabled": not args.no_hooks,
        "pluginInstalled": plugin_installed,
        "pluginId": PLUGIN_ID if plugin_installed else None,
        "pluginVersion": plugin_ver,
        "marketplaceRoot": str(marketplace_root),
        "pluginError": plugin_err,
    }, ensure_ascii=True))


if __name__ == "__main__":
    main()

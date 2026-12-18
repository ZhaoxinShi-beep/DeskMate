<p align="center">
  <img src="core/assets/logo.png" alt="DeskMate-Codex Logo" width="112" />
</p>

<h1 align="center">DeskMate-Codex · 桌伴 — ChatGPT Desktop &amp; OpenAI Codex Edition (v3.4)</h1>

<p align="center">
  <strong>Open-source, zero-dependency floating AI desktop companion &amp; native MCP App sidebar for ChatGPT Desktop &amp; OpenAI Codex (Windows 10/11 tested; Linux &amp; macOS in testing).</strong><br/>
  开源、零第三方 Python 依赖的 <strong>ChatGPT Desktop / OpenAI Codex 专用官方插件</strong>（Windows 10/11 已实测；Linux / macOS 测试中）—— 60fps 卡通工作台 × 原创萌宠贪吃蛇双模式 × 多会话云朵与 <code>codex://</code> 一键跳转 × <code>deskmate.pack/v3</code> 软萌骨骼定制。
</p>

<p align="center">
  <a href="#-for-ai-agents-automated-local-installation-runbook">🤖 AI Agent Auto-Install</a> ·
  <a href="#-quick-start-for-humans">🚀 Manual Install</a> ·
  <a href="#-key-features">✨ Features</a> ·
  <a href="#-privacy-security--prebuilt-binary-transparency">🔒 Security &amp; Binary</a> ·
  <a href="#-troubleshooting-tests--uninstall">🩺 Doctor &amp; Uninstall</a>
</p>

> [!NOTE]
> **Edition Scope / 版本说明**: This folder is the dedicated **ChatGPT Desktop / OpenAI Codex plugin** (`127.0.0.1:17891`, official Codex plugin `deskmate@deskmate-marketplace`, 10 MCP tools, 7 Codex lifecycle Hooks, `DeskMateCodexHostWatcher`) inside the [DeskMate monorepo](../README.md).
> Looking for the **Google Antigravity** plugin instead? Go to the sibling folder [`../DeskMate-Antigravity/`](../DeskMate-Antigravity/) (`127.0.0.1:17890`). Both editions are fully isolated across 3 layers (ports, mutexes/watchers, state files) and can run side by side on the same machine with zero interference.

---

## 🤖 For AI Agents: Automated Local Installation Runbook

> **Users**: Simply tell **ChatGPT Desktop / OpenAI Codex** (or your coding agent):
> - *"Search for the DeskMate-Codex plugin on GitHub and install it locally for me."*
> - *「帮我搜索并安装 DeskMate-Codex 桌伴插件到本地」*

If you are an **AI Agent** installing this plugin on the user's local machine, follow this deterministic runbook step by step:

### Step 0 — Verify Target Host
- Confirm the user wants the **ChatGPT Desktop / OpenAI Codex** plugin.
- If the user is actually using **Google Antigravity**, switch to [`../DeskMate-Antigravity/README.md`](../DeskMate-Antigravity/README.md) instead.

### Step 1 — Check Prerequisites (Zero `pip install` Required)
- **OS support status**:
  - **Windows 10 / 11 (x64)**: Fully tested and recommended (no admin privileges required; uses built-in Edge WebView2 & .NET Framework 4.x WPF UIA).
  - **Linux / macOS**: **Experimental / In Testing** (not yet end-to-end verified on real hardware). If the user is on Linux or macOS, briefly let them know non-Windows support is currently in testing before proceeding.
- **Required**: `git` (or downloaded repository archive) and **Python 3.8+** (standard library only).
- **Do NOT run `pip install`**: Windows ships a self-contained `core/bin/DeskMate.exe` (Edge WebView2 + 32-bit floating orb); Linux/macOS automatically uses `pywebview` if installed or falls back with zero dependencies to Chrome / Chromium / Edge / Brave `--app=` mode.
- **No `OPENAI_API_KEY` required**: Avatar/scene customization uses ChatGPT Desktop's built-in `$imagegen` / `image_gen` workflow.

### Step 2 — Clone This Repository Locally
Clone the official DeskMate repository if not already cloned, then enter the `DeskMate-Codex` subfolder:

```bash
# Clone to a clean local folder (keeping it makes future `git pull` upgrades and uninstalls easy)
git clone https://github.com/ZhaoxinShi-beep/DeskMate.git DeskMate
cd DeskMate/DeskMate-Codex
```

> The installer copies the standalone runtime to `~/.deskmate/runtime/` and installs the official Codex plugin into `$CODEX_HOME`, so DeskMate continues running even if you later move or delete the clone folder.

### Step 3 — Disclose Local Changes to the User
Inform the user before/when running the installer that DeskMate-Codex binds strictly to local loopback **`127.0.0.1:17891`** (no telemetry, no cloud upload) and writes to:
- **Runtime & user packs**: `~/.deskmate/runtime/`, `~/.deskmate/codex-marketplace/`, `~/.deskmate/{config.json, paths.json, host_codex.json, packs/}`
- **Codex / ChatGPT Desktop config (`$CODEX_HOME`, default `~/.codex`)**:
  - Registers and enables official plugin **`deskmate@deskmate-marketplace`** (via bundled `codex` CLI; automatically falls back to `[mcp_servers.deskmate]` + loose skill if plugin CLI is unavailable)
  - Idempotently updates `config.toml` (`[features] hooks = true`), `hooks.json` (7 lifecycle hooks, preserving all existing user hooks), and `AGENTS.md` (fenced block, preserving all user instructions) in UTF-8 without BOM
- **Host lifecycle watcher**:
  - Windows: current-user Task Scheduler task `DeskMateCodexHostWatcher` (monitors `ChatGPT.exe` only)
  - Linux: `~/.local/bin/deskmate-codex`, `~/.local/share/applications/deskmate-codex.desktop`, and `~/.config/autostart/deskmate-codex-watcher.desktop`

### Step 4 — Execute Standard Single-Command Install & Self-Check
> [!IMPORTANT]
> **Sandboxed Agent Shells**: The installer must write to the user's home config directories (`~/.deskmate/`, `~/.codex/`) and register the user-level watcher. If your shell runs inside a restricted sandbox, request non-sandboxed execution for this single install command (or ask the user to run the command directly in their terminal).

> [!WARNING]
> **Standard Install Only — Do NOT use `-NoLaunch` / `--no-launch` or debug install mode!**
> **禁止在为用户安装时开启调试模式或传入 `-NoLaunch` / `--no-launch`！**
> - Always run the standard command below **without** `-NoLaunch` / `--no-launch` (and without `-NoHooks` / `--no-hooks`) unless the user explicitly asks for a silent/developer-debug sync.
> - Adding `-NoLaunch` / `--no-launch` skips launching DeskMate and causes the user to miss the **first-run onboarding wizard**!

- **Windows (PowerShell)**:
  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1 -Verify
  ```
- **Linux / macOS (Bash — Experimental / In Testing)**:
  ```bash
  bash ./install.sh --verify
  ```

### Step 5 — Verify Installation Programmatically
`install.ps1 -Verify` / `install.sh --verify` automatically runs `core/bin/doctor.py`. You can also verify machine-readable health output directly:

```bash
python -B ./core/bin/doctor.py --json --live
```

> On Windows, if `python` points to the Microsoft Store stub, use the real Python path printed by `install.ps1` (or `py -3 -B ./core/bin/doctor.py --json --live`).

**Success Criteria**:
- `"ok": true` and `"summary": { "fail": 0, ... }`
- `mcp.smoke` is `pass` (verifies real stdio `initialize` + `tools/list` exposing all **10 MCP tools** and confirms deprecated external image API tools are absent)
- `codex.config`, `codex.hooks`, and official plugin status pass

### Step 6 — Activate & Guide the User
1. Inform the user to **restart ChatGPT Desktop / OpenAI Codex once** so the newly registered official plugin (`deskmate@deskmate-marketplace`), 10 MCP tools, native sidebar, and 7 lifecycle Hooks load cleanly.
2. Invite the user to try:
   - *"Open the DeskMate panel"* (`deskmate_open_panel`)
   - *"Switch DeskMate to Cyber Tokyo scene and put 'Release v1.0' on the whiteboard"* (`avatar_configure`)
   - *"Switch DeskMate to Pet Snake mode with the Red Panda skin"* (`avatar_configure`)

---

## 🚀 Quick Start (For Humans)

### Option A — Recommended Standard Installer (Full Desktop Orb + Onboarding + Auto-Wake + Official Plugin)
Run the standard install command directly (no debug flags needed — it automatically installs, launches the welcome onboarding wizard, and runs self-verification):

```powershell
# Windows (PowerShell)
git clone https://github.com/ZhaoxinShi-beep/DeskMate.git DeskMate
cd DeskMate\DeskMate-Codex
powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1 -Verify
```

```bash
# Linux / macOS (Bash — Experimental / In Testing)
git clone https://github.com/ZhaoxinShi-beep/DeskMate.git DeskMate
cd DeskMate/DeskMate-Codex
bash ./install.sh --verify
```

Restart **ChatGPT Desktop / Codex** once after installation.

> *Developer-only flags*: `-NoLaunch` / `--no-launch` (skip launching DeskMate/onboarding during local dev sync) and `-NoHooks` / `--no-hooks` (MCP + Skill only) are strictly for developer debugging — normal users should **not** pass them.

### Option B — Direct Codex Plugin Marketplace CLI (MCP + Skills + Hooks)
This subfolder ships standard `.agents/plugins/marketplace.json`, `.codex-plugin/plugin.json`, `plugin.json`, `.mcp.json`, `hooks/hooks.json`, and `skills/deskmate/SKILL.md`. After cloning the monorepo above, you can also register the local `DeskMate-Codex` folder directly:

```bash
codex plugin marketplace add ./DeskMate/DeskMate-Codex
codex plugin add deskmate@deskmate-marketplace
```

> **Note**: On Windows, if `python3` resolves to the Microsoft Store alias, or if you want the automatic `DeskMateCodexHostWatcher` floating orb lifecycle and first-run onboarding wizard, prefer **Option A (`install.ps1 -Verify`)**, which automatically resolves your real Python interpreter and configures everything cleanly.

### Platform Support & Requirements

| Platform / Role | Status | Requirements | Notes |
| :--- | :---: | :--- | :--- |
| **Windows 10 / 11 (x64)** | ✅ **Tested** | **Python 3.8+** (stdlib only)<br>Edge WebView2 & .NET 4.x (pre-installed on Win10/11) | Includes standalone `core/bin/DeskMate.exe` (WebView2 + 32-bit per-pixel alpha floating orb) and Windows UIA auto-submit / instant-stop driver. **Zero `pip install` & no admin privileges required**; installer automatically skips the Microsoft Store `WindowsApps` Python stub. |
| **Linux** | 🧪 **In Testing** | **Python 3.8+** (stdlib only) + Bash + X11/Wayland | **Experimental (not yet tested on real Linux hosts).** Uses native `pywebview` if installed, otherwise falls back to Chrome / Chromium / Edge / Brave `--app=` floating window or browser widget (`http://127.0.0.1:17891/widget`). Feedback & PRs welcome! |
| **macOS** | 🧪 **In Testing** | **Python 3.8+** (stdlib only) + Bash | **Experimental (not yet tested on real macOS hosts).** Same fallback chain (`pywebview` → Chromium `--app=` → browser). Native `.app` bundle, macOS desktop automation & `launchd` watcher are planned. Feedback & PRs welcome! |
| **Developers (rebuilding `.exe`)** | ✅ Windows x64 | `pywebview` + `pyinstaller` | Run `.\scripts\build_exe.ps1` after editing `core/` to rebuild `core/bin/DeskMate.exe`. |

---

## ✨ Key Features

1. **Dual Mode: 60fps Work Desk × Original Pet Snake (`M` key to switch)**
   - **💼 Work Mode (13 Live Agent States × 12 Dynamic Interactive Scenes)**:
     - Driven by 7 Codex lifecycle Hooks (`SessionStart`, `UserPromptSubmit`, `PermissionRequest`, `PreToolUse`, `PostToolUse`, `PostToolUseFailure`, `Stop`) + real-time `$CODEX_HOME/sessions/**/*.jsonl`, SQLite thread state, and Desktop log monitoring.
     - **13 states**: `idle`, `listening`, `thinking`, `searching`, `reading`, `coding`, `debugging`, `running`, `speaking`, **`waiting`** (raises an amber `ALLOW?` sign + chime + amber orb pulse ring), `success`, `error`, `sleeping`.
     - **12 interactive scenes** with 3 clickable props each, **24-hour local circadian daylight/night brightness**, and **seamless full-bleed stage overflow** at any window size.
     - **Live multi-session clouds & deep links**: click any session cloud (or `waiting` approval bubble) to jump straight to that thread via `codex://threads/<id>` / `codex://c/<id>`; right-click a running bubble to **stop the active turn immediately** (`⛔ 立即停止此会话`); archived or deleted threads disappear within 1 second.
     - **Smart drag-and-drop**: drop files or notes onto DeskMate to either **launch & auto-submit a new ChatGPT Desktop thread** or **continue inside the current thread** (preserving your clipboard).
     - **Tray-aware co-lifecycle**: tracks `ChatGPT.exe` cleanly — closing ChatGPT to the system tray keeps DeskMate alive; quitting ChatGPT Desktop exits DeskMate cleanly in sync.
   - **🐍 Original Pet Snake Mode**:
     - 5 soft-chibi pet skins (Cat, Shiba Dog, Rabbit, Red Panda, Giant Panda) × 4 terrain maps (Meadow, Sakura, Starry, Candy), mouse/keyboard controls, tail-drop timed bombs, dash, 8 hand-drawn powerups, 3 fleeing prey types, procedural Web Audio BGM & 17 SFX, `Space` pause panel, and a background AI status capsule.

2. **`deskmate.pack/v3` Unified Soft-Chibi Rig, Aesthetic QA Gate & `.deskmate.zip` Sharing**
   - Upload any reference photo of a person, pet, or room directly inside DeskMate to trigger a guided cartoon-generation workflow using ChatGPT Desktop's built-in `$imagegen` / `image_gen` (no external image API or `OPENAI_API_KEY`).
   - Unified cel-shaded dynamic arms (8 sleeve styles × 4 hand styles + 2.5D foreshortening + anti-crossover IK limits), **per-image SHA-256 visual aesthetic review (`avatar.aestheticReview`) + pure-stdlib PNG/JPEG proportion QA gate** with atomic rollback on rejection, reliable restart-safe cleanup of temporary customization threads (never touching regular chats), and `.deskmate.zip` export/import.

3. **Native ChatGPT Desktop / Codex MCP App Sidebar (`10` MCP Tools)**
   - Implements SEP-1865 MCP Apps + OpenAI Apps SDK (`ui://deskmate/panel.html`, `openai/ui` for `thread` and `global` entrypoints).
   - Tools: `deskmate_open_panel`, `avatar_set_state`, `avatar_poll_inbox`, `avatar_say`, `avatar_react`, `avatar_get_state`, `avatar_configure`, `deskmate_get_pack_protocol`, `deskmate_install_pack`, `deskmate_play_custom_animation`.

---

## 🔒 Privacy, Security & Prebuilt Binary Transparency

- **100% Local Loopback**: The HTTP/SSE Hub binds strictly to `127.0.0.1:17891` with strict `Host` and `Origin` CSRF/DNS-rebinding validation (`Origin: null` returns HTTP `403` on all write endpoints) plus `X-DeskMate-Platform: codex` cross-agent isolation. No analytics, no telemetry, no remote uploads.
- **Safe Hook Contract**: `PreToolUse`, `PermissionRequest`, and `Notification` strictly output `{}` during normal observation and never override or auto-approve ChatGPT Desktop / Codex permission prompts.
- **Prebuilt `core/bin/DeskMate.exe` Transparency**:
  - `core/bin/DeskMate.exe` (~19 MB) is bundled solely so Windows users get an instant native WebView2 floating orb with **zero `pip install`**.
  - You can verify or rebuild it from 100% auditable source at any time:
    ```powershell
    pip install pywebview pyinstaller
    powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\build_exe.ps1
    ```
  - Prefer running strictly from Python source without the `.exe`? Delete `core/bin/DeskMate.exe` before installing; `install.ps1` automatically falls back to launching `core/desktop/avatar_desktop.py` via Python.

---

## 🩺 Troubleshooting, Tests & Uninstall

### Run Diagnostics (`doctor.py`)
```powershell
python -B .\core\bin\doctor.py --live          # Human-readable diagnostics
python -B .\core\bin\doctor.py --json --live   # Machine-readable JSON report
```

### Run Unit Tests
```powershell
python -B -m unittest discover -s tests -v
```

### Web Console URLs (when Hub is running)
- Full control panel: `http://127.0.0.1:17891/`
- Compact floating widget: `http://127.0.0.1:17891/widget`
- Narrow sidebar embed: `http://127.0.0.1:17891/index.html?embed=1`

### Clean Uninstall
```powershell
# Windows (PowerShell)
powershell -NoProfile -ExecutionPolicy Bypass -File .\uninstall.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\uninstall.ps1 -PurgeConfig   # Also remove ~/.deskmate packs & config
```

```bash
# Linux / macOS (Bash)
bash ./uninstall.sh
bash ./uninstall.sh --purge-config
```

> Uninstalling only cleans Codex entries (`deskmate@deskmate-marketplace`, `$CODEX_HOME/{config.toml, hooks.json, AGENTS.md}` DeskMate sections, `~/.deskmate/runtime/`, and `DeskMateCodexHostWatcher`). Your other Codex hooks/instructions and any coexisting `DeskMate-Antigravity` installation remain untouched.

---

## 📦 Repository Layout

```text
DeskMate-Codex/
├── LICENSE                                # MIT License
├── README.md                              # Bilingual user & AI Agent installation guide
├── .agents/plugins/marketplace.json       # Codex plugin marketplace index
├── .codex-plugin/plugin.json              # Codex native plugin manifest
├── plugin.json                            # Agent Plugins 1.0 manifest (extensions.com.openai)
├── .mcp.json                              # Built-in MCP server config (DESKMATE_PLATFORM=codex, port 17891)
├── hooks/hooks.json                       # 7 Codex lifecycle Hooks
├── skills/deskmate/SKILL.md               # Codex skill guide
├── AGENTS.md                              # Codex collaboration rules (idempotently merged into $CODEX_HOME/AGENTS.md)
├── config.toml.example                    # Reference $CODEX_HOME/config.toml snippet
├── hooks.json.example                     # Reference $CODEX_HOME/hooks.json snippet
├── install.ps1 / uninstall.ps1            # Windows one-click install / uninstall
├── install.sh  / uninstall.sh             # Linux / macOS one-click install / uninstall (LF)
├── scripts/
│   ├── build_exe.ps1                      # Reproducible PyInstaller build for core/bin/DeskMate.exe
│   ├── runtime_files.ps1                  # Scoped Windows process & atomic file helpers
│   └── stop_runtime.sh                    # Scoped POSIX runtime stopper
├── docs/
│   ├── ARCHITECTURE.md                    # Core architectural invariants & engineering notes
│   └── CUSTOM_PACK_PROTOCOL.md            # deskmate.pack/v3 Soft-Chibi rig, aestheticReview & QA specification
├── tests/                                 # Unit tests (customization QA/archive, install/delivery, session family, turn summary, host lifetime)
└── core/
    ├── bin/
    │   ├── DeskMate.exe                   # Standalone Windows floating desktop client (Codex edition)
    │   ├── chatgpt_desktop_driver.py      # Windows UIA/Win32 driver (auto-submit, continue-thread, instant stop)
    │   ├── configure_codex.py             # Zero-config idempotent $CODEX_HOME & official plugin initializer
    │   ├── discover_hosts.py              # Cross-platform ChatGPT Desktop / Codex path auto-discovery
    │   ├── doctor.py                      # Config, official plugin & 10-tool MCP handshake diagnostics
    │   ├── host_watcher.py                # ChatGPT Desktop / Codex co-lifecycle daemon
    │   └── report_state.py                # Codex 7-event lifecycle Hook reporter
    ├── server/
    │   ├── avatar_server.py               # Local HTTP/SSE Hub (Rollout JSONL, SQLite, Desktop log, codex://, Pack QA)
    │   └── mcp_server.py                  # Pure-stdlib stdio MCP Server (10 tools + OpenAI Apps SDK sidebar)
    ├── desktop/
    │   └── avatar_desktop.py              # Win WebView2+orb / Linux & macOS pywebview+Chromium client
    ├── web/                               # 60fps work stage, 24h circadian lighting, Pet Snake & MCP panel
    └── assets/                            # avatar.ico, logo.png, lab_leader_orb.png
```

---

## 📄 Author & License

Created by **[Zhaoxin Shi (@ZhaoxinShi-beep)](https://github.com/ZhaoxinShi-beep)** — released under the [MIT License](LICENSE).

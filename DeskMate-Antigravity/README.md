<p align="center">
  <img src="core/assets/logo.png" alt="DeskMate Logo" width="112" />
</p>

<h1 align="center">DeskMate · 桌伴 — Antigravity Edition (v3.4)</h1>

<p align="center">
  <strong>Open-source, zero-dependency floating AI desktop companion &amp; native MCP App sidebar for Google Antigravity (Windows 10/11 tested; Linux &amp; macOS in testing).</strong><br/>
  开源、零第三方 Python 依赖的 <strong>Antigravity 专用桌面悬浮伙伴插件</strong>（Windows 10/11 已实测；Linux / macOS 测试中）—— 60fps 卡通工作台 × 原创萌宠贪吃蛇双模式 × 12 大动态场景 × <code>deskmate.pack/v3</code> 软萌骨骼定制。
</p>

<p align="center">
  <a href="#-for-ai-agents-automated-local-installation-runbook">🤖 AI Agent Auto-Install</a> ·
  <a href="#-quick-start-for-humans">🚀 Manual Install</a> ·
  <a href="#-key-features">✨ Features</a> ·
  <a href="#-privacy-security--prebuilt-binary-transparency">🔒 Security &amp; Binary</a> ·
  <a href="#-troubleshooting--uninstall">🩺 Doctor &amp; Uninstall</a>
</p>

> [!NOTE]
> **Edition Scope / 版本说明**: This folder is the dedicated **Antigravity plugin** (`127.0.0.1:17890`, 10 MCP tools, 6 Antigravity Hooks, native `com.google.antigravity/ui` sidebar & bridge Sidecar) inside the [DeskMate monorepo](../README.md).
> Looking for the **ChatGPT Desktop / OpenAI Codex** plugin instead? Go to the sibling folder [`../DeskMate-Codex/`](../DeskMate-Codex/) (`127.0.0.1:17891`). Both editions are fully isolated (separate ports, mutexes, watchers, and state files) and can run side by side on the same machine without conflict.

---

## 🤖 For AI Agents: Automated Local Installation Runbook

> **Users**: Simply tell **Antigravity** (or your coding agent):
> - *"Search for the DeskMate Antigravity plugin on GitHub and install it locally for me."*
> - *「帮我搜索并安装 DeskMate Antigravity 桌伴插件到本地」*

If you are an **AI Agent** installing this plugin on the user's local machine, follow this deterministic runbook step by step:

### Step 0 — Verify Target Host
- Confirm the user wants the **Antigravity** plugin.
- If the user is actually using **ChatGPT Desktop / OpenAI Codex**, switch to [`../DeskMate-Codex/README.md`](../DeskMate-Codex/README.md) instead.

### Step 1 — Check Prerequisites (Zero `pip install` Required)
- **OS support status**:
  - **Windows 10 / 11 (x64)**: Fully tested and recommended (no admin privileges required; uses built-in Edge WebView2 & .NET Framework 4.x).
  - **Linux / macOS**: **Experimental / In Testing** (not yet end-to-end verified on real hardware). If the user is on Linux or macOS, briefly let them know non-Windows support is currently in testing before proceeding.
- **Required**: `git` (or downloaded repository archive) and **Python 3.8+** (standard library only).
- **Do NOT run `pip install`**: Windows ships a self-contained `core/bin/DeskMate.exe` (Edge WebView2 + 32-bit floating orb); Linux/macOS automatically uses `pywebview` if installed or falls back with zero dependencies to Chrome / Chromium / Edge / Brave `--app=` mode.

### Step 2 — Clone This Repository Locally
Clone the official DeskMate repository if not already cloned, then enter the `DeskMate-Antigravity` subfolder:

```bash
# Clone to a clean local folder (keeping it makes future `git pull` upgrades and uninstalls easy)
git clone https://github.com/ZhaoxinShi-beep/DeskMate.git DeskMate
cd DeskMate/DeskMate-Antigravity
```

> The installer copies all runtime files into the Antigravity plugin directory (`~/.gemini/config/plugins/deskmate/`), so DeskMate continues running even if you later move or delete the clone folder.

### Step 3 — Disclose Local Changes to the User
Inform the user before/when running the installer that DeskMate only binds to local loopback **`127.0.0.1:17890`** (no telemetry, no cloud upload) and writes to:
- **Antigravity plugin directory**: `~/.gemini/config/plugins/deskmate/` (or `$ANTIGRAVITY_CONFIG_DIR/plugins/deskmate/`)
- **User preferences & custom packs**: `~/.deskmate/` (`config.json`, `paths.json`, `host.json`, `packs/`)
- **Host lifecycle watcher**:
  - Windows: current-user Task Scheduler task `DeskMateHostWatcher` (auto-launches with Antigravity and exits cleanly when Antigravity closes)
  - Linux: `~/.local/bin/deskmate`, `~/.local/share/applications/deskmate.desktop`, and `~/.config/autostart/deskmate-watcher.desktop`

### Step 4 — Execute Standard Single-Command Install & Self-Check
> [!IMPORTANT]
> **Sandboxed Agent Shells**: The installer must write to the user's home config directory (`~/.gemini/`, `~/.deskmate/`) and register the user-level watcher. If your shell runs inside a restricted sandbox, request non-sandboxed execution for this single install command (or ask the user to run the command directly in their terminal).

> [!WARNING]
> **Standard Install Only — Do NOT use `-NoLaunch` / `--no-launch` or debug install mode!**
> **禁止在为用户安装时开启调试模式或传入 `-NoLaunch` / `--no-launch`！**
> - Always run the standard command below **without** `-NoLaunch` / `--no-launch` unless the user explicitly asks for a silent/developer-debug sync.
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
- `mcp.smoke` is `pass` (verifies real stdio `initialize` + `tools/list` exposing all **10 MCP tools**)
- Note: `antigravity.enabled` may show `warn` before Step 6 because the user must toggle Enable in the Antigravity UI.

### Step 6 — Guide the User to Enable the Plugin (Required!)
> [!CAUTION]
> **Do NOT manually edit `~/.gemini/config/config.json`.** Antigravity manages plugin activation through its own UI.

Tell the user to complete these two quick clicks:
1. Click **[DeskMate · 桌伴](customization://deskmate)** (or open **Customizations → Installed**) and toggle **`DeskMate · 桌伴`** to **Enable** (takes effect immediately, no restart needed).
2. Open **Automations** and enable **`DeskMate 直启会话桥接`** (the local Sidecar bridge that enables one-click file-drop and custom avatar sessions).

### Step 7 — Ready-to-Try Prompts for the User
Once enabled, invite the user to try:
- *"Open the DeskMate sidebar panel"* (`deskmate_open_panel`)
- *"Switch DeskMate to Cyber Tokyo scene and put 'Ship v1.0 tonight' on the whiteboard"* (`avatar_configure`)
- *"Switch DeskMate to Pet Snake mode with the Red Panda skin"* (`avatar_configure`)

---

## 🚀 Quick Start (For Humans)

### 1. Install or Update
Run the standard install command directly (no debug flags needed — it automatically installs, launches the welcome onboarding wizard, and runs self-verification):

```powershell
# Windows (PowerShell)
git clone https://github.com/ZhaoxinShi-beep/DeskMate.git DeskMate
cd DeskMate\DeskMate-Antigravity
powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1 -Verify
```

```bash
# Linux / macOS (Bash — Experimental / In Testing)
git clone https://github.com/ZhaoxinShi-beep/DeskMate.git DeskMate
cd DeskMate/DeskMate-Antigravity
bash ./install.sh --verify
```

Then open **[DeskMate · 桌伴](customization://deskmate)** in Antigravity → **Customizations → Installed** → **Enable** `DeskMate · 桌伴`, and enable **`DeskMate 直启会话桥接`** in **Automations**.

> *Developer-only flag*: `-NoLaunch` / `--no-launch` skips launching DeskMate/onboarding and is strictly for developer debugging — normal users and AI agents installing for users should **not** pass it.

### 2. Platform Support & Requirements

| Platform / Role | Status | Requirements | Notes |
| :--- | :---: | :--- | :--- |
| **Windows 10 / 11 (x64)** | ✅ **Tested** | **Python 3.8+** (stdlib only)<br>Edge WebView2 & .NET 4.x (pre-installed on Win10/11) | Includes standalone `core/bin/DeskMate.exe` (WebView2 + 32-bit per-pixel alpha floating orb). **Zero `pip install` & no admin privileges required**; installer automatically skips the Microsoft Store `WindowsApps` Python stub. |
| **Linux** | 🧪 **In Testing** | **Python 3.8+** (stdlib only) + Bash + X11/Wayland | **Experimental (not yet tested on real Linux hosts).** Uses native `pywebview` if installed, otherwise falls back to Chrome / Chromium / Edge / Brave `--app=` floating window or browser widget (`http://127.0.0.1:17890/widget`). Feedback & PRs welcome! |
| **macOS** | 🧪 **In Testing** | **Python 3.8+** (stdlib only) + Bash | **Experimental (not yet tested on real macOS hosts).** Same fallback chain (`pywebview` → Chromium `--app=` → browser). Native `.app` bundle & `launchd` watcher are planned. Feedback & PRs welcome! |
| **Developers (rebuilding `.exe`)** | ✅ Windows x64 | `pywebview` + `pyinstaller` | Run `.\scripts\build_exe.ps1` after editing `core/` to rebuild `core/bin/DeskMate.exe`. |

---

## ✨ Key Features

1. **Dual Mode: 60fps Work Desk × Original Pet Snake (`M` key to switch)**
   - **💼 Work Mode (13 Live Agent States × 12 Dynamic Interactive Scenes)**:
     - Live lifecycle mapping via 6 Antigravity Hooks (`SessionStart`, `PreInvocation`, `PreToolUse`, `PostToolUse`, `PostInvocation`, `Stop`) + active work momentum engine + sandbox permission probe noise filtering.
     - **13 states**: `idle`, `listening`, `thinking`, `searching`, `reading`, `coding`, `debugging`, `running`, `speaking`, **`waiting`** (raises an amber `ALLOW?` approval sign + gentle chime + amber orb pulse ring; click the bubble to jump straight to approval), `success`, `error`, `sleeping`.
     - **12 interactive scenes** (`ai-lab`, `cozy-dorm`, `cyber-tokyo`, `zen-cafe`, `space-station`, `bamboo-study`, `pixel-arcade`, `sunlit-garden`, `magic-study`, `starry-camp`, `snow-onsen`, `cat-cafe`), each with 3 clickable interactive props, **24-hour local circadian daylight/night brightness**, and **seamless full-bleed stage overflow** at any window aspect ratio.
     - **Live multi-session clouds**: shows active/completed Antigravity sessions, supports one-click focus, right-click **pause/cancel single session**, persistent dismiss, and instant cleanup when conversations are deleted or archived.
     - **Seamless host co-lifecycle**: auto-launches as a 76×76 floating avatar orb when Antigravity opens, and stealth-exits cleanly the moment Antigravity closes.
     - **Productivity toolkit**: drag-and-drop files onto DeskMate to launch a standalone Antigravity session, Pomodoro timer, 3-level window opacity, Do-Not-Disturb, whiteboard sticky notes, and screenshot capture.
   - **🐍 Original Pet Snake Mode**:
     - 5 soft-chibi pet skins (Cat, Shiba Dog, Rabbit, Red Panda, Giant Panda) × 4 terrain maps (Meadow, Sakura, Starry, Candy).
     - Mouse/keyboard controls, left-click tail-drop timed bombs, right-click/`Shift` dash, 8 hand-drawn powerups, 3 fleeing prey types, procedural Web Audio BGM & 17 SFX, `Space` pause/control panel, and a background AI status capsule so you never miss an approval prompt while taking a break.

2. **`deskmate.pack/v3` Unified Soft-Chibi Rig & `.deskmate.zip` Sharing**
   - Upload any reference photo of a person, pet, or room directly inside DeskMate to trigger an automated Antigravity cartoon-generation session.
   - Enforces strict armless Soft-Chibi upper-body portraits driven by unified 2-tone cel-shaded dynamic arms (8 sleeve styles × 4 hand styles + 2.5D foreshortening + anti-crossover IK limits) and built-in pure-stdlib PNG/JPEG geometry & color QA (`qaReport`).
   - Automatically deletes the temporary image-generation conversation once installed; supports one-click export/import of `.deskmate.zip` custom packs.

3. **Native Antigravity MCP App Sidebar (`10` MCP Tools — Zero `OPENAI_API_KEY` Required)**
   - Implements SEP-1865 MCP Apps (`ui://deskmate/panel.html`, `com.google.antigravity/ui` for `aux_pane` and `global`).
   - Tools: `deskmate_open_panel`, `avatar_set_state`, `avatar_poll_inbox`, `avatar_say`, `avatar_react`, `avatar_get_state`, `avatar_configure`, `deskmate_get_pack_protocol`, `deskmate_install_pack`, `deskmate_play_custom_animation`.
   - Avatar & scene customization uses Antigravity's built-in `image-generator` subagent (`invoke_subagent(TypeName="image-generator", ...)` powered by Nano Banana) — no external `OPENAI_API_KEY` required.

---

## 🔒 Privacy, Security & Prebuilt Binary Transparency

- **100% Local Loopback**: The HTTP/SSE Hub binds strictly to `127.0.0.1:17890` with strict `Host` and `Origin` CSRF/DNS-rebinding validation (`Origin: null` is blocked on all write endpoints with HTTP `403`). No analytics, no telemetry, no remote servers.
- **Safe Hook Contract**: `PreToolUse` strictly returns pass-through `{"decision": "allow"}` during normal observation (never auto-approves or suppresses native Antigravity permission dialogs).
- **Prebuilt `core/bin/DeskMate.exe` Transparency**:
  - `core/bin/DeskMate.exe` (~18 MB) is bundled solely so Windows users get an instant native WebView2 floating orb with **zero `pip install`**.
  - You can verify or rebuild it from 100% auditable source at any time:
    ```powershell
    pip install pywebview pyinstaller
    powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\build_exe.ps1
    ```
  - Prefer running strictly from Python source without the `.exe`? Delete `core/bin/DeskMate.exe` before installing; `install.ps1` automatically falls back to launching `core/desktop/avatar_desktop.py` via Python.

---

## 🩺 Troubleshooting & Uninstall

### Run Diagnostics (`doctor.py`)
```powershell
python -B .\core\bin\doctor.py --live          # Human-readable diagnostics
python -B .\core\bin\doctor.py --json --live   # Machine-readable JSON report
```

### Common Checks
- **Orb does not appear after restarting Antigravity**: Ensure **`DeskMate · 桌伴`** is Enabled in **[Customizations](customization://deskmate)** and **`DeskMate 直启会话桥接`** is enabled in **Automations**.
- **Web console URLs** (when Hub is running):
  - Full control panel: `http://127.0.0.1:17890/`
  - Compact floating widget: `http://127.0.0.1:17890/widget`
  - Narrow sidebar embed: `http://127.0.0.1:17890/index.html?embed=1`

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

> If `DeskMate-Codex` is also installed (`~/.deskmate/runtime/`), uninstalling this plugin only removes the Antigravity adapter and `DeskMateHostWatcher` — it will never stop or delete your Codex installation or shared packs.

---

## 📦 Repository Layout

```text
DeskMate-Antigravity/
├── LICENSE                                # MIT License
├── README.md                              # Bilingual user & AI Agent installation guide
├── install.ps1 / uninstall.ps1            # Windows one-click install / uninstall
├── install.sh  / uninstall.sh             # Linux / macOS one-click install / uninstall (LF)
├── scripts/
│   └── build_exe.ps1                      # Reproducible PyInstaller build for core/bin/DeskMate.exe
├── docs/
│   ├── ARCHITECTURE.md                    # Core architectural invariants & engineering notes
│   └── CUSTOM_PACK_PROTOCOL.md            # deskmate.pack/v3 Soft-Chibi rig & QA specification
├── core/
│   ├── bin/
│   │   ├── DeskMate.exe                   # Standalone Windows floating desktop client (zero pip deps)
│   │   ├── doctor.py                      # Preflight, Antigravity enable check & 10-tool MCP handshake
│   │   ├── discover_hosts.py              # Cross-platform Antigravity path auto-discovery
│   │   ├── host_watcher.py                # Antigravity co-lifecycle daemon (auto-launch & stealth exit)
│   │   └── report_state.py                # Antigravity 6-event lifecycle Hook reporter
│   ├── server/
│   │   ├── avatar_server.py               # Local HTTP/SSE Hub, live session sync, Pack v3 QA & Zip I/O
│   │   └── mcp_server.py                  # Pure-stdlib stdio MCP Server (10 tools + Antigravity sidebar)
│   ├── desktop/
│   │   └── avatar_desktop.py              # Win WebView2+orb / Linux & macOS pywebview+Chromium client
│   ├── web/                               # 60fps work stage, Pet Snake game/audio, 3D onboarding & UI
│   └── assets/                            # avatar.ico, logo.png, lab_leader_orb.png
└── adapters/
    └── antigravity/                       # plugin.json, hooks.json, mcp_config.json, rules, skills, sidecars/bridge
```

---

## 📄 Author & License

Created by **[Zhaoxin Shi (@ZhaoxinShi-beep)](https://github.com/ZhaoxinShi-beep)** — released under the [MIT License](LICENSE).

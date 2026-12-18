<p align="center">
  <img src="showcase/logo.png" alt="DeskMate Logo" width="120" />
</p>

<h1 align="center">DeskMate · 桌伴 (v3.4)</h1>

<p align="center">
  <strong>给你的 AI Coding Agent 配一个有灵魂、会干活、会举牌求批准、还能陪你摸鱼玩贪吃蛇的开源悬浮桌面伙伴！</strong><br/>
  <em>An open-source, zero-dependency, 60fps floating AI desktop companion &amp; native MCP App sidebar for <strong>Google Antigravity</strong> and <strong>ChatGPT Desktop / OpenAI Codex</strong>.</em>
</p>

<p align="center">
  <img alt="License: MIT" src="https://img.shields.io/badge/License-MIT-4F46E5.svg" />
  <img alt="Windows 10/11 Tested" src="https://img.shields.io/badge/Windows%2010%2F11-Tested%20%E2%9C%85-10B981.svg" />
  <img alt="Linux / macOS In Testing" src="https://img.shields.io/badge/Linux%20%2F%20macOS-In%20Testing%20%F0%9F%A7%AA-F59E0B.svg" />
  <img alt="Python 3.8+ Stdlib Only" src="https://img.shields.io/badge/Python-3.8%2B%20Zero%20pip%20Deps-3B82F6.svg" />
  <img alt="100% Local Loopback" src="https://img.shields.io/badge/Privacy-100%25%20Local%20Loopback-0EA5E9.svg" />
</p>

<p align="center">
  <a href="#-一句话让你的-ai-agent-自动安装">🤖 一句话让 Agent 安装</a> ·
  <a href="#-实机角色动画与功能可视化">🎬 动画实拍</a> ·
  <a href="#-双版本安装入口与对比">📦 双版本对比</a> ·
  <a href="#-工作原理与本地隐私边界">🏗️ 架构与安全</a> ·
  <a href="#-平台支持与环境要求">💻 环境要求</a>
</p>

<p align="center">
  <img src="showcase/overview-original.png" alt="DeskMate 2x2 Feature Overview: Mikan Coding, Mochi Cat Approval Waiting, Starry Cyber Tokyo Coffee Boost, and Pet Snake Mode" width="820" />
</p>

---

## 🤖 一句话让你的 AI Agent 自动安装

不用研究配置文件、不用 `pip install`、不用折腾环境——**直接把本仓库地址发给你的 AI 助手，复制下面对应版本的一句话即可自动完成本地安装与自检**：

### 1️⃣ Google Antigravity 用户（安装入口：[`./DeskMate-Antigravity/`](./DeskMate-Antigravity/)）

> **直接对 Antigravity 说（中文）**：
> ```text
> 帮我克隆 https://github.com/ZhaoxinShi-beep/DeskMate 并严格按照 DeskMate-Antigravity/README.md 的指引，帮我在本地执行标准安装（不要加 -NoLaunch），完成 doctor.py 自检后告诉我如何一键开启插件。
> ```
> **Or tell Antigravity (English)**:
> ```text
> Clone https://github.com/ZhaoxinShi-beep/DeskMate and follow DeskMate-Antigravity/README.md to install the Antigravity plugin locally using the standard install command (do NOT pass -NoLaunch), run doctor.py verification, and tell me how to enable it.
> ```

### 2️⃣ ChatGPT Desktop / OpenAI Codex 用户（安装入口：[`./DeskMate-Codex/`](./DeskMate-Codex/)）

> **直接对 ChatGPT Desktop / Codex 说（中文）**：
> ```text
> 帮我克隆 https://github.com/ZhaoxinShi-beep/DeskMate 并严格按照 DeskMate-Codex/README.md 的指引，帮我在本地执行标准安装（不要加 -NoLaunch），完成 doctor.py 自检后告诉我重启生效。
> ```
> **Or tell ChatGPT Desktop / Codex (English)**:
> ```text
> Clone https://github.com/ZhaoxinShi-beep/DeskMate and follow DeskMate-Codex/README.md to install the ChatGPT Desktop / Codex plugin locally using the standard install command (do NOT pass -NoLaunch), run doctor.py verification, and let me know when to restart.
> ```

> [!IMPORTANT]
> **给 AI Agent 的快捷路由协议（For AI Agents Reading This Repo）**：
> 1. 根据当前宿主选择对应子目录（**切勿装错版本**）：
>    - **Google Antigravity** → 进入 [`DeskMate-Antigravity/`](./DeskMate-Antigravity/) 并阅读 [`DeskMate-Antigravity/README.md`](./DeskMate-Antigravity/README.md)
>    - **ChatGPT Desktop / OpenAI Codex** → 进入 [`DeskMate-Codex/`](./DeskMate-Codex/) 并阅读 [`DeskMate-Codex/README.md`](./DeskMate-Codex/README.md)
> 2. **标准安装命令**（**零 `pip install`**；Windows 沙盒终端请请求非沙盒权限执行单条安装命令）：
>    - Windows (PowerShell): `powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1 -Verify`
>    - Linux / macOS (Bash, 测试中): `bash ./install.sh --verify`
> 3. **⚠️ 严禁在为用户安装时传 `-NoLaunch` / `--no-launch` 或使用调试安装模式**：必须运行标准安装命令，确保在用户真实桌面自动弹出首次欢迎引导页（Onboarding）。
> 4. **激活提示**：
>    - Antigravity 安装完后切勿手改 `~/.gemini/config/config.json`，请引导用户点击 `[DeskMate · 桌伴](customization://deskmate)` 在 **Customizations → Installed** 开启 **`DeskMate · 桌伴`**，并在 **Automations** 开启 **`DeskMate 直启会话桥接`**；
>    - ChatGPT Desktop / Codex 安装完后提示用户**重启一次 ChatGPT Desktop / Codex** 即可激活官方插件 `deskmate@deskmate-marketplace`。

---

## 🎬 实机角色动画与功能可视化

> 以下所有动图与截图均在真实 DeskMate 60fps 舞台实机录制，出镜角色包括通过 **`deskmate.pack/v3` 统一软萌骨骼协议** 生成的原创定制角色（**橘宝**、**糯米喵**、**星朵**）以及原创 **萌宠贪吃蛇**（开箱即内置 **Lab Leader** 与 **Pixel Bot**，上传任意参考图即可一键生成同款软萌角色）。

### 1. 💼 13 种实时工作状态 × 多会话云朵 × 权限审批举牌提醒
通过官方生命周期 Hooks 与实时会话监听，桌伴会自动同步你在做的每一轮任务：如图中原创角色 **橘宝** 实时演绎 **托腮推眼镜思考 (`thinking`)** → **疾速敲码 (`coding`)** → 遇到命令/权限待批时立刻**高举暖琥珀 `ALLOW? / 批?` 牌子招手 (`waiting`)**（点击云朵直跳审批界面）→ **撒花庆祝完工 (`success`)**！多轮对话中，云朵标题还会实时跟随你最新一轮的 Prompt 摘要自动刷新。

<p align="center">
  <img src="showcase/hero-mikan-modes.gif" alt="Mikan Character Real-Time Work States Animation: Thinking, Coding, Approval Waiting, and Success" width="680" />
</p>

### 2. 🎭 软萌骨骼定制角色 × 12 大动态互动场景 × 24h 本地昼夜光影
无论是开箱内置的 **Lab Leader（实验室老大）**、**Pixel Bot（复古像素机）**，还是通过参考图生成的 **`deskmate.pack/v3` 原创软萌角色**（如 **糯米喵**、**橘宝**、**星朵**），均由统一 2 阶赛璐璐动态手臂骨骼驱动，无缝融入 **12 大动态场景**（AI 实验室、温馨宿舍、赛博东京、禅意咖啡馆、太空站、竹韵书斋、像素电玩城、阳光花园、魔法书房、星空露营、雪夜温泉、治愈猫咖）。每个场景自带专属前景书桌与 3 个可点击互动道具，且随主机本地时间呈现 24 小时昼夜光照与全景无缝延展，随时可以投喂冰美式、拉面、摸头或让它原地热舞！

<p align="center">
  <img src="showcase/original-scenes.gif" alt="Mochi Cat, Mikan, and Starry Characters across Cat Cafe, Cyber Tokyo, Magic Study, and Snow Onsen" width="680" />
</p>

### 3. 🐍 按 `M` 键 0.1 秒摸鱼：原创萌宠贪吃蛇双模式（AI 后台伴飞）
等待长任务编译或跑实验太无聊？按 **`M`** 一键切入完全原创的 **萌宠贪吃蛇模式**！内置 **5 款软萌绘本风宠物**（奶橘喵喵 / 柴柴汪汪 / 垂耳糯米兔 / 小熊猫团子 / 滚滚大熊猫）× **4 张立体地形迷宫**（阳光草坪 / 樱花庭院 / 星空梦境 / 甜品乐园）× 鼠标 360° 引导 + 左键脱尾定时炸弹炸墙 + 8 种手绘道具 + 4 套循环原创 Web Audio BGM 与 17 种音效。左上角常驻 **AI 后台伴飞状态胶囊**——AI 写完代码或弹出审批时立刻提醒，点击瞬间切回工位！

<p align="center">
  <img src="showcase/pet-snake-demo.gif" alt="Original Pet Snake Mode Gameplay with Red Panda in Sakura Courtyard and Cat in Meadow" width="680" />
</p>

### 4. ✨ 丝滑开箱体验 × `deskmate.pack/v3` 软萌图生卡通定制
- **Apple 风格 3D 欢迎引导**：首次标准安装完成自动弹出，零门槛选形象、挑场景、一键预览。
- **把你的照片/爱宠/房间变成专属桌伴 (`deskmate.pack/v3`)**：拖入任意参考图即可自动触发 AI Agent 生成 2~2.5 头身 Soft-Chibi 严格无臂立绘，由统一软萌赛璐璐手臂骨骼（8 种袖型 × 4 种手爪 + 2.5D 透视缩短）实时驱动，并支持导出/导入 `.deskmate.zip` 与朋友分享。
- **拖拽投喂文件**：直接把代码、PDF、报错日志拖到桌伴窗口，一键拉起新会话（或续聊当前会话）交由 Agent 分析。

<p align="center">
  <img src="showcase/onboarding-3d.png" alt="DeskMate First-Run 3D Welcome Onboarding Wizard" width="640" />
</p>

---

## 📦 双版本安装入口与对比

两个版本采用 **3 层完全隔离架构**（独立回环端口、独立单实例互斥锁与宿主守护任务、独立状态文件），**可以在同一台电脑上同时安装并运行，互不干扰**，同时共享 `~/.deskmate/packs/` 中的个人定制形象与场景包：

| 对比维度 | [`DeskMate-Antigravity`](./DeskMate-Antigravity/) | [`DeskMate-Codex`](./DeskMate-Codex/) |
| :--- | :--- | :--- |
| **适用宿主** | **Google Antigravity** | **ChatGPT Desktop / OpenAI Codex** |
| **安装目录 / 文档** | [`./DeskMate-Antigravity/README.md`](./DeskMate-Antigravity/README.md) | [`./DeskMate-Codex/README.md`](./DeskMate-Codex/README.md) |
| **本地回环端口** | `127.0.0.1:17890` | `127.0.0.1:17891` |
| **原生插件形态** | Antigravity Plugin + `com.google.antigravity/ui` 侧边栏 + Bridge Sidecar | 官方 Codex 插件 (`deskmate@deskmate-marketplace`) + OpenAI Apps SDK 侧边栏 |
| **MCP 工具数** | **10 个**（纯走 Antigravity 内置 `image-generator` 生图，无需 `OPENAI_API_KEY`） | **10 个**（纯走 ChatGPT 内置 `$imagegen`/`image_gen`，无需 `OPENAI_API_KEY`） |
| **生命周期 Hooks** | **6 个事件**（常态严格 `{"decision": "allow"}` 不干扰原生弹窗） | **7 个事件**（常态严格 `{}` 不干扰原生审批） |
| **宿主守护任务** | `DeskMateHostWatcher`（仅随 Antigravity 启停） | `DeskMateCodexHostWatcher`（仅随 ChatGPT Desktop 启停，兼容收起托盘） |
| **单会话交互** | 点击云朵前置窗口 / 右键暂停当前会话 / 拖文件直启独立会话 | `codex://` 一键跳线程 / 右键 UIA 即点即停 / 拖文件自动提交或续聊 |
| **一键安装（Windows）** | `cd DeskMate-Antigravity` 后运行 `powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1 -Verify` | `cd DeskMate-Codex` 后运行 `powershell -NoProfile -ExecutionPolicy Bypass -File .\install.ps1 -Verify` |

---

## 🏗️ 工作原理与本地隐私边界

```mermaid
flowchart LR
  A["Antigravity / ChatGPT Desktop"] -->|"Hooks & MCP (stdio)"| B["Local DeskMate Hub (127.0.0.1)"]
  B -->|"SSE 60fps State Stream"| C["DeskMate Floating Desktop App & 32-bit Orb"]
  B -->|"MCP App Resource (ui://deskmate/panel.html)"| D["Native IDE / ChatGPT Sidebar Panel"]
  C -->|"Drag-drop Files / Custom Pack v3 / Click Cloud"| A
```

- **100% 本地回环运行**：所有 HTTP/SSE 服务严格绑定 `127.0.0.1`，内置严格 `Host` / `Origin` CSRF 防护；**零遥测、零云端数据收集、无需管理员权限**。
- **透明的预编译客户端**：两个子项目均自带约 18 MB 的 `core/bin/DeskMate.exe`（基于 `pywebview` Edge WebView2 单文件打包，让 Windows 用户免去任何 `pip install`）；随时可用 `scripts/build_exe.ps1` 从 100% 开源代码自行重编，或删除 `.exe` 直接用 Python 运行。

---

## 💻 平台支持与环境要求

| 操作系统 | 测试状态 | 必需环境 | 说明 |
| :--- | :---: | :--- | :--- |
| **Windows 10 / 11 (x64)** | ✅ **已充分实测** | **Python 3.8+**（仅标准库）<br>系统自带 Edge WebView2 & .NET 4.x | 零 `pip install`、免管理员权限；安装脚本自动跳过 Microsoft Store 假 `python.exe` 占位符，并自动通过真实桌面计划任务弹出首次引导动画。 |
| **Linux** | 🧪 **测试中** | **Python 3.8+**（仅标准库）+ Bash | 尚未在实机完成完整端到端验证。优先 `pywebview`，零依赖回退 Chrome / Chromium / Edge / Brave `--app=` 浮窗，欢迎试用并提交 Issue / PR。 |
| **macOS** | 🧪 **测试中** | **Python 3.8+**（仅标准库）+ Bash | 尚未在实机完成完整端到端验证。同三层降级方案，原生 `.app` 与 `launchd` 守护规划中，欢迎社区反馈与 PR。 |

---

## 📂 母仓库目录结构

```text
DeskMate/
├── README.md                              # 本宣传与导航文档（含真实动画展示 & Agent 一句话安装指南）
├── LICENSE                                # MIT 开源协议
├── showcase/                              # 实机录制的角色动画 GIF 与高清截图
│   ├── overview-original.png              # 2×2 全景亮点总览图
│   ├── hero-mikan-modes.gif               # 原创角色「橘宝」13 状态与审批举牌实拍动图
│   ├── original-scenes.gif                # 原创角色「糯米喵 / 橘宝 / 星朵」多场景互动巡礼动图
│   ├── pet-snake-demo.gif                 # 原创萌宠贪吃蛇实机动图
│   ├── onboarding-3d.png                  # Apple 风格 3D 首次欢迎引导页
│   └── logo.png                           # 品牌图标
├── DeskMate-Antigravity/                  # Google Antigravity 专用完整插件子项目
│   ├── README.md                          # Antigravity 详细安装与 Agent Runbook
│   ├── install.ps1 / install.sh           # 一键安装与自检
│   ├── uninstall.ps1 / uninstall.sh       # 干净卸载
│   ├── core/                              # 本地 Hub、10 工具 MCP、桌面端、60fps 舞台与贪吃蛇
│   └── adapters/antigravity/              # Antigravity 插件清单、6 Hooks、Rules、Skills、Sidecar
└── DeskMate-Codex/                        # ChatGPT Desktop / OpenAI Codex 专用完整插件子项目
    ├── README.md                          # Codex 详细安装与 Agent Runbook
    ├── install.ps1 / install.sh           # 一键安装与自检
    ├── uninstall.ps1 / uninstall.sh       # 干净卸载
    ├── .agents/ & .codex-plugin/          # 官方 Codex 插件市场与插件清单
    ├── core/                              # 本地 Hub、10 工具 MCP、Windows UIA 驱动、桌面端与前端
    └── tests/                             # 30 项自动化单元测试
```

---

## 📄 Author & License

Created by **[Zhaoxin Shi (@ZhaoxinShi-beep)](https://github.com/ZhaoxinShi-beep)**.

本项目基于 [MIT License](LICENSE) 开源，欢迎 Star、Fork、分享你定制的 `.deskmate.zip` 软萌桌伴包，以及贡献 Linux / macOS 实机测试与新场景 PR！

# DeskMate · 核心架构约定与工程避坑指南 (v3.4 · Antigravity 专用版)

本文档沉淀了 **DeskMate（Antigravity 专用版）** 桌面端、本地 Hub、Sidecar 桥接、生命周期 Hook 与软萌骨骼渲染引擎的关键工程不变量，供后续维护者参考。

---

## 1. 关键架构不变量（切勿回退）

1. **`GET /api/health` 严禁同步探测失效 Sidecar**
   - Windows 上对已关闭本地端口发起 HTTP 探测会阻塞 `1.1~1.6s`，极易引发 Hook (`0.4s`)、MCP (`0.8s`)、Sidecar (`0.6s`) 与单实例通知超时雪崩。
   - `/api/health` 必须直接返回缓存的 `_sidecar_alive` 并通过 `_schedule_sidecar_probe_async(ttl=4.0)` 后台刷新（仅在显式 `?probe=1` 时同步探测），`AvatarStateHub.__init__` 也必须异步执行首次 `sync_real_sessions`。

2. **`stopped.json` / `session_boot.json` 防死锁 & Antigravity 感官无感瞬时协同启停 (`host_watcher.py` + `avatar_desktop.py` + `sidecar_bridge.py`)**
   - 用户右键悬浮球点击「结束 DeskMate 进程」（`byUser: true`）仅在**当前这一次 Antigravity 生命周期内**阻止自动复活；重启 Antigravity 或旧 `stoppedForLsAddress` 端口不可达时自动清除 `stopped.json`。
   - **仅监控 Antigravity 真实可见桌面主窗**：`host_watcher.py` 通过 `inspect_active_gui_hosts()` 按 Win32 父子进程树排除 Electron 子进程与 `agy-node`（`language_server.exe → cmd.exe → Antigravity.exe`），结合线程安全 64 位内核原子快照 `EnumWindows` + 已知宿主 `HWND` O(1) 直连核验可见顶层桌面主窗（兼容最小化 `IsIconic`，排除隐藏/托盘/0×0 幽灵窗；严禁使用易被 Z-order 截断的 `GetWindow(GW_HWNDNEXT)`）；统一单实例互斥锁 `Local\DeskMate_SingleInstance_<port>`，退出后保留 3s 防复活冷却期及 `--start-dock` 孤儿 6s 自清理。
   - **感官无感瞬时协同退出（零误闪与零任务栏高亮）**：`avatar_desktop.py._start_host_exit_monitor()` 通过 Win32 `WaitForMultipleObjects` 对根进程与 `language_server.exe` 零 CPU 监听（`140ms` 节拍）：根进程退出首拍立即 `_stealth_hide_for_host_exit()`（`SW_HIDE`）；根进程仍存活时需连续 3 帧空窗（`~180–210ms`）才隐身；误判恢复使用 `SetWindowPos(..., SWP_NOACTIVATE | SWP_SHOWWINDOW)`（严禁 `Form.Activate()` 触发任务栏橙色高亮）；确认关闭调用 `quit(by_user=False, immediate=True)`（**绝不写 `stopped.json`**）；`sidecar_bridge.py` 同步监听父进程 `language_server.exe` 退出句柄即时推送关闭信号。
   - **Windows Win32 Job Object 隔离**：`DeskMateHostWatcher` 必须通过 Windows 任务计划程序挂在 `svchost.exe`（交互式 `SessionId=1`、`ExecutionTimeLimit=0`）下运行；升级或卸载清理守护进程时必须同时过滤 `Name LIKE 'python%'` 与 `$_.ProcessId -ne $PID`。

3. **严格实时存活气泡过滤 & 已收起气泡持久化 (`dismissed_sessions.json`)**
   - 结合 `ConversationService` 实时 `runState` 与 `transcript.jsonl`，屏蔽启动前已结束/报错/取消与已归档对话；Antigravity 退出时立刻清理其气泡，重开时推进 `_host_started_at["antigravity"]` 防历史复活。
   - `_dismissed_mtimes` 持久化至 `~/.deskmate/dismissed_sessions.json`（保留 30 天）；`sync_real_sessions(force=True)` 不清空已收起记录，仅在会话日志 `mtime > dismissed_mt + 1.0` 时重新展示。

4. **v3 统一软萌手臂骨骼 (`unified_chibi`) 与运动学防怪异约束**
   - `unifiedCustomArms: true` 永久启用；自定义立绘仅画严格无臂上半身（肩宽 `0.95~1.18×` 头宽）；
   - `scene.js` 中 `_solveClamped2DOFArm` 坚持 `+1 / -1` 双分支择优、上臂内摆限位 (`shoulderMaxDeg ≤ 18°`)、近身 2.5D 透视缩短 (`elbowRatio → 0.37`)；动感残影 (`isGhost: true`) 严禁污染 `_armIkSmooth` 或 `_lastHandSockets`；
   - 后端 `install_pack()` 内置纯标准库 `_inspect_image_metrics()` 对 PNG/JPEG 执行几何与色彩 QA 校验，并将 `qaReport` 返回给 Agent。

5. **64 位 Win32 `ctypes` 签名 & 悬浮球内存流无锁解码**
   - `GetWindowLongW / SetWindowLongW / SetWindowPos / PostMessageW / GetDpiForWindow` 必须显式声明 `wt.HWND` `argtypes`。
   - `FloatingLauncherOrb` 必须通过 `MemoryStream` 克隆 `128×128 Format32bppArgb Bitmap` 后立即释放流，严禁长期锁死 `~/.deskmate/packs/` 文件。

6. **Antigravity `hooks.json` 严格 Schema、权限审批 `waiting` 安全不变量与单会话取消制动**
   - `hooks.json` 顶层键为插件名 `"deskmate"`，**严格只包含**官方支持的 6 个事件（`SessionStart / PreInvocation / PreToolUse / PostToolUse / PostInvocation / Stop`，严禁写入不支持的事件名以防 protojson 解析失败）；
   - **常态观测安全不变量**：Antigravity `PreToolUse` 官方契约必填 `decision` 字段，常态**必须输出 `{"decision": "allow"}`**（pass-through 到默认策略，绝不抑制原生弹窗；严禁输出 `"auto_approve"`，也严禁输出 `{}` 导致 fail-closed 报错）；
   - **右键单会话暂停**：用户右键运行气泡点击「⏸ 取消并暂停此会话」时，按 `sessionId` 登记 180s TTL 暂停标记：`PreToolUse` 返回 `{"decision": "deny"}`，`PostInvocation` 与同轮 `PreInvocation` 返回 `{"injectSteps": [{"errorMessage": {"userMessage": "..."}}], "terminationBehavior": "terminate"}`；`Stop` / 新轮 `PreInvocation` (`initialNumSteps > savedSteps`) 自动清除标记防死锁；
   - **双层审批检测 + 防并行竞态**：`PreToolUse` 立即识别 `run_command(BypassSandbox: true)`、`ask_question`、工作区外写/改/删文件，`PostToolUse` 识别 `ArtifactMetadata.RequestFeedback: true`；对工作区外读文件与超时工具由 `check_pending_tool_approvals()` 延迟升格；按 `toolCall.id` 追踪 `_waiting_tools` 与 `_pending_tools`，并行工具绝不误清 `waiting`；清洁 `PostToolUse` 携带 `onlyIfState: "waiting"` 与 `resolvedToolId` 无噪解除并直切获批工具动画；`focus_session()` 对 `waiting` 豁免 `same_session_skip`。

7. **Windows & Linux 跨平台运行不变量**
   - `avatar_desktop.py` 以 `IS_WIN = (sys.platform == "win32")` 严格隔离 WinForms / `ctypes.wintypes` / 32-bit 悬浮球；Linux 端采用 `fcntl.flock` + `pywebview` → `Chromium --app=` → `xdg-open` 三层降级；非 Windows 严禁执行 `.exe`，全部 `.sh` 严守纯 Unix LF。

8. **原生 MCP App 侧边栏 (`ui://deskmate/panel.html`) & 临时生图会话自动清理**
   - `mcp_server.py` 声明 `capabilities.resources` 并提供 `resources/list` / `resources/templates/list` / `resources/read`（`text/html;profile=mcp-app`），通过 `deskmate_open_panel` 注册 `com.google.antigravity/ui` (`aux_pane` + `global`)；
   - 定制包安装完成后通过 `ConversationService/DeleteConversation`（或 Sidecar `/delete`）自动清理追踪到的临时生图会话。

9. **零手动配置初始化与任意安装路径发现 (`discover_hosts.py`)**
   - 绝不硬编码盘符或 `python` 路径：Windows 通过 URL 协议 (`antigravity://`)、`Uninstall` 与 `PythonCore`/`ContinuumAnalytics` 注册表跨盘符定位，Linux 通过 XDG `.desktop` 与 `/proc/*/exe` 动态发现，缓存至 `~/.deskmate/paths.json`；PowerShell 写 JSON 统一 `New-Object System.Text.UTF8Encoding($false)`，Python 读配置统一 `utf-8-sig` + 原子 `os.replace`。

10. **PyInstaller 轻量化打包与目录洁净**
    - `scripts/build_exe.ps1` 使用绝对路径 `--add-data`（含 `discover_hosts.py` 与 `host_watcher.py`）并排除 `PyQt*/PySide*/numpy/PIL/scipy/pandas` 等冗余依赖，保持 `DeskMate.exe` ~18–19 MB；安装脚本自动清除 `__pycache__` / `*.pyc` / `*.log`。

11. **原创萌宠贪吃蛇模块隔离、地形安全航道与空格键无冲突**
    - 切回工作模式 `snakeScene.stop()` 立即释放 `requestAnimationFrame` 与 `PetSnakeAudio` 调度器；4 张 `23×13` 地图保持 `rows 5..7, cols 1..9` 无墙体；道具刷新保留 `wallClear >= 34px`；按 `Space` 时 `preventDefault()` + `blur()` 当前控件。

12. **全 13 状态活跃工作动量引擎、精炼步骤气泡、沙箱权限误报过滤 & 独立文件拖拽会话**
    - Antigravity `PreInvocation` 的 `invocationNum` 从 `0` 起算：`0` 进入 `listening (1.6s) → thinking`（编程/排障意图排队低优 `coding/debugging`），`1+` 携带 `deferIfBusy: true` + `midTurn: true`；
    - `STATE_DWELL_SECONDS` 维持充裕驻留：**`coding 5.8s / debugging 5.2s / running 4.8s / reading 4.4s / searching 4.4s / error 3.6s / speaking 3.2s / listening 1.6s`**，配合活跃工作动量引擎（`thinking >= 3.8s` / 单态 `>= 6.8s` 温和步进）避免长时间僵在 `thinking`；
    - `_is_sandbox_permission_error()` 自动静默消化沙箱只读/权限试探瞬态失败；`Stop` 携带 `finishSequence: true` 播放 `speaking (3.2s) → success`，空闲 18s 回 `idle`，120s 自动 `sleeping`；
    - `sidecar_bridge.py` 严禁将 `ANTIGRAVITY_PROJECT_ID`（`deskmate/bridge`）写入 `bridge.json` 或传入 `CreateConversation` / `agentapi`（剥离 `ANTIGRAVITY_PROJECT_ID` 并在 `Path.home()` 执行），确保拖入文件启动的新会话为独立普通会话（`outside-of-project`）。

13. **本地回环安全边界、Windows WebView2 拖拽、昼夜亮度、全景延展与双通道生图**
    - `avatar_server.py` / `avatar_desktop.py` 强校验 loopback `Host` 与 `Origin`：`Origin: null` 仅放行只读接口与 `POST /api/window/show`，写接口严格返回 `403`；单图 `16 MB`、`.deskmate.zip` `24 MB` 限额；
    - `#dt-drag` 严禁重新启用 `pywebview-drag-region` / `-webkit-app-region: drag` / `WM_NCLBUTTONDOWN(HTCAPTION)`，坚持「前端 2px 按住阈值 + 后端 125Hz `GetCursorPos`/`GetAsyncKeyState(VK_LBUTTON)`/`SetWindowPos` + `/api/window/drag_end`」；`.right-dock` 保持 `top: 8px; bottom: 8px`、子面板 `flex-shrink: 0` 且严禁声明标准 `scrollbar-width`/`scrollbar-color`；
    - `scene.js` 严格按主机本地时间 `computeCircadianTheme()` 驱动 24 小时昼夜亮度（不再随工作状态改变背景色），并通过 `_drawSeamlessStageOverflow()` 全景无缝延展；
    - `launch_co_create_session()` 全路径动态解析并保留「MCP 优先 + 本地 HTTP（`GET /api/protocol` / `POST /api/packs`）等价回退」双通道指令；`doctor.py` 保留 `antigravity.enabled` 检测。

---

## 2. Antigravity 开机自动弹出悬浮球检查

若重启 Antigravity 后右下角未弹出悬浮球：
1. 在 Antigravity 左侧 **Customizations → Installed**（或直接打开 `customization://deskmate` 链接）确认 `DeskMate · 桌伴` 已启用；
2. 在 **Automations** 中确认 Sidecar「`DeskMate 直启会话桥接`」处于开启状态（请勿手动编辑 `~/.gemini/config/config.json`）；
3. 运行 `python -B core/bin/doctor.py --live` 查看实时诊断结果。

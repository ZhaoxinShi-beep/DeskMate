# DeskMate-Codex · 核心架构约定与工程避坑指南 (v3.4)

本文档沉淀了 **DeskMate-Codex（ChatGPT Desktop / OpenAI Codex 专用版）** 的桌面端、本地 Hub、Hook 契约、会话监听与软萌骨骼渲染引擎的关键工程不变量。

---

## 1. 关键架构不变量（切勿回退）

1. **宿主守护完全独立隔离 (`DeskMateCodexHostWatcher`)**
   - Windows 上注册独立计划任务 `DeskMateCodexHostWatcher`（互斥锁 `Local\DeskMate_Codex_HostWatcher_Mutex_v1`，Linux 锁 `/tmp/deskmate_codex_host_watcher.lock` 与 `~/.config/autostart/deskmate-codex-watcher.desktop`），运行在 `svchost.exe` 交互式 `SessionId=1` 下免疫 Win32 Job Object 误杀；
   - Windows 守护器与 `avatar_desktop.py._start_host_exit_monitor()` 共用 `inspect_active_gui_hosts()`。可见窗口用于发现宿主，已确认的 `ChatGPT.exe` PID 在隐藏或销毁窗口后继续有效。托盘恢复沿用原桌伴；宿主进程退出后桌伴立即联动退出。
   - `stopped_codex.json` 记录 `stoppedForCodexPids`；用户主动退出仅在当前这批 ChatGPT PID 存活期间阻止复活，ChatGPT 重启换新 PID 后 `host_watcher.py`、`mcp_server.py` 与 `report_state.py` 均自动清除旧标记恢复唤起；宿主机关闭触发的协同退出调用 `POST /api/window/quit {"byUser": false, "immediate": true}`，**严禁**写入 `stopped_codex.json`。
   - **3 层跨 Agent 隔离**：独立端口 **`127.0.0.1:17891`**、独立单实例互斥锁 `Local\DeskMate_Codex_SingleInstance_17891`、独立状态文件（`*_codex.json`）及服务端 `_is_foreign_agent_request()`（`X-DeskMate-Platform: codex`），与 Antigravity 版（`17890`）并行零串扰。

2. **Codex Hook 严格契约、审批 `waiting` 安全不变量与单会话取消制动**
   - `report_state.py --hook` 专职处理 Codex / ChatGPT Desktop 的 snake_case 生命周期事件：`SessionStart / UserPromptSubmit / PermissionRequest / Notification / PreToolUse / PostToolUse / PostToolUseFailure / Stop`；
   - **常态观测绝对安全**：`PreToolUse`、`PermissionRequest` 与 `Notification` 常态一律输出 **`{}`**，绝不输出 `permissionDecision: "allow"` 或干扰宿主原生权限审批框；
   - **右键单会话即点即停**：用户右键 DeskMate 气泡点「⛔ 立即停止此会话」时，`cancel_session_task()` 先 0ms 弹出气泡并切回 `idle`，立即通过 `chatgpt_desktop_driver.py` 的 `stop_active_turn()`（可选切回目标线程 → UIA `InvokePattern` 触发 ChatGPT「停止/Stop」按钮 → 安全点击 / `Esc` 兜底）实时中断当前生成，并同步按 `sessionId` 登记 180s TTL Hook 拦截双保险：`PreToolUse` 输出 `{"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "..."}}`（**严禁**在 `PreToolUse` 顶层输出 `continue: false`，Codex 会拒收！）；`PostToolUse` / `PostToolUseFailure` 输出 `{"continue": false, "stopReason": "..."}` 立即停机；`Stop` / 新提问 (`SessionStart` / `UserPromptSubmit`) 自动清除标记。
   - 排队任务注入：`SessionStart` / `UserPromptSubmit` 读取未消费的收件箱任务时输出 `{"systemMessage": "..."}`。

3. **UTF-8 无 BOM 配置合并与任意安装路径发现 (`discover_hosts.py` / `configure_codex.py`)**
   - PowerShell 写 JSON/TOML 统一使用 `New-Object System.Text.UTF8Encoding($false)`，Python 读配置统一 `encoding="utf-8-sig"`，写配置原子 `os.replace`；
   - `configure_codex.py` 物化本地插件市场 `~/.deskmate/codex-marketplace/` 并通过内置 `codex.exe plugin marketplace add` / `plugin add` 安装官方插件 `deskmate@deskmate-marketplace`（`.mcp.json` 固定 `"cwd": "."` 防 Windows `os error 267`，遇插件缓存目录锁 `os error 5` 自动原地热更新），合并 `$CODEX_HOME/config.toml` 时若不存在 `[features]` 永远追加到文件末尾（绝不插入头部吞并 root keys），自动移除旧别名 `codex_hooks` 并启用 `hooks = true`，成功后清理重复散装 `[mcp_servers.deskmate]` 与 `~/.codex/skills/deskmate`；
   - 通过 Windows AppModel MSIX 注册表（`OpenAI.Codex_*`）、URL 协议（`codex://`、`chatgpt://`）、Uninstall 项与 Linux XDG `.desktop` / `/proc` 跨盘符自动定位 ChatGPT Desktop 与内置 `codex` 引擎。

4. **严格实时存活多会话监听 (`discover_chatgpt_desktop_sessions` + `parse_codex_transcript`)**
   - 结合当前存活 ChatGPT PID 过滤 `codex-desktop-*.log`，剔除超过 4h 的过期 resume-token，忽略只读历史点击（`ownerRoutePath=/c/<old>`）与启动前旧 SQLite 线程；
   - 追踪 `$CODEX_HOME/sessions/**/*.jsonl` 的 `call_id` 挂起态、`require_escalated`、`request_user_input` 与 `approval/permission/elicitation` 事件（过滤内部 `guardian_review` 子代理日志、自动提取 `packId:`、将 `turn_aborted` 识别为 `idle`）；点击不同会话或 `waiting` 审批态气泡通过 `codex://threads/<id>`（Chat 模式 `codex://c/<id>`）一键直跳。
   - **三源零延迟归档/删除同步 (`_detect_archived_or_deleted_codex_sessions`)**：每 1s 同时检测 `~/.codex/state_5.sqlite`（`archived != 0` 或删除）、`~/.codex/archived_sessions/` 与实时 `codex-desktop-*.log`（`Archive requested` / `method=thread/archive`），覆盖全部状态与 Chat/Codex 双模式；归档后立即移除气泡、刷新主舞台回 `idle`（或下一存活会话），并用 30s `_archived_session_ids` 窗口屏蔽 `turn_aborted` 尾随 Hook 防止复活。
   - 手动收起的绿气泡持久化至 `~/.deskmate/dismissed_sessions_codex.json`（保留 30 天）。

5. **全 13 状态活跃工作动量引擎、精炼步骤气泡、失败收敛与沙箱权限误报过滤**
   - `STATE_DWELL_SECONDS` 保持充裕驻留（`coding 5.8s / debugging 5.2s / running 4.8s / reading & searching 4.4s / error 3.6s / speaking 3.2s / listening 1.6s`），配合 `STATE_VISUAL_PRIORITY` 与活跃工作动量引擎（仅作用于真实存活会话，严禁对合成占位气泡触发轮播）避免长时间僵在 `thinking`；
   - `_is_sandbox_permission_error()` 自动过滤沙箱试探类“权限受限”报错；`Stop` 携带 `finishSequence: true` 平滑播放 `speaking (3.2s) → success`，`error` 6s 自动回落 `idle`，未产出目标 Pack 的定制会话终止后 3.5s 回落 `idle` 并广播 `task_cancelled(reason="failed")` 重置前端；空闲 18s 回 `idle`，120s 自动 `sleeping`。

6. **原生 MCP App 侧边栏 (`ui://deskmate/panel.html`) + 桌面自动发送/续聊 + 内置 `$imagegen` 图生卡通**
   - `mcp_server.py` 实现 SEP-1865 MCP Apps + OpenAI Apps SDK（`_meta["openai/ui"]` 严格仅含 `entrypoints: [{"type": "thread"}, {"type": "global"}]`），提供 **10 个标准 MCP 工具**（已移除外部生图工具 `deskmate_generate_cartoon_asset`，不申请 `OPENAI_API_KEY`）；
   - 新会话与当前会话继续由 `chatgpt_desktop_driver.py`（PID 绑定 `ChatGPT.exe` + `.NET WPF UIAutomationClient.dll`，日志写 `~/.deskmate/codex_driver.log`）完成自动提交与保留剪贴板粘贴提交，辅以 `_claimed_inbox_ids` 与 30s `_last_claimed_inbox` 回放窗口杜绝 Hook/MCP 竞态与僵尸占位气泡；
   - 图生卡通全链路强制路由到 ChatGPT Desktop 内置 `$imagegen` 技能与内置 `image_gen` 工具（`view_image` 看参考图 → `image_gen` 生成 → `view_image` 自检 → 绝对路径直传 `deskmate_install_pack` 由 Hub 自动复制本地化与写 `pack.json`）；安装完成后校验首条用户消息包含 DeskMate 临时任务标记，再安全清理 `$CODEX_HOME/sessions/` 临时 `.jsonl` 与 `state_*.sqlite` 对应行。

7. **本地回环安全边界、Windows WebView2 拖拽、昼夜亮度与全景无缝延展**
   - HTTP/SSE Hub 强制校验 loopback `Host` 与 `Origin`（防 DNS Rebinding / CSRF）：`Origin: null` 仅放行只读接口与 `POST /api/window/show`，写接口严格返回 `403`；
   - Windows WebView2 左上角拖拽手柄坚持「前端 2px 按住阈值 + 后端 125Hz `GetCursorPos` / `GetAsyncKeyState(VK_LBUTTON)` / `SetWindowPos` + `/api/window/drag_end`」，`.right-dock` 严禁同时声明标准 `scrollbar-width`/`scrollbar-color`；
   - `scene.js` 严格按主机本地时间 `computeCircadianTheme()` 驱动 24 小时昼夜亮度（不再随工作状态改变背景色），并通过 `_drawSeamlessStageOverflow()` 全景无缝延展；
   - `deskmate.pack/v3` 永久启用 `unifiedCustomArms: true` 与运动学硬限位；萌宠贪吃蛇切回工作模式立即停掉 `rAF` 与 Web Audio 调度器。

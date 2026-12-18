---
name: deskmate
description: 控制 DeskMate（桌伴）悬浮桌面伙伴的状态动画、多会话云朵简报、趣味物理互动、拖入文件收件箱，以及 deskmate.pack/v3 统一软萌图生卡通形象/场景定制与热加载。
---

# DeskMate · 桌伴控制技能

通过 `deskmate` MCP 工具（10 个工具）或本地 HTTP 接口 (`http://127.0.0.1:17890`) 实时驱动桌面悬浮伙伴：

- `deskmate_open_panel(appMode?)`：在 Antigravity 右侧辅助面板 (`aux_pane`) 或左侧全局栏 (`global`) 中直接打开交互式 DeskMate 面板 (`ui://deskmate/panel.html`)。
- `avatar_set_state(state, message?, progress?, sessionId?, title?, status?)`：支持 13 种工作状态（`idle` / `listening` / `thinking` / `searching` / `reading` / `coding` / `debugging` / `running` / `speaking` / `waiting` / `success` / `error` / `sleeping`）。
- `avatar_react(reaction)`：支持 13 种物理互动（及 `scene_prop:<propId>` 场景专属互动）。
- `avatar_say(text, duration?)`：发送气泡台词。
- `avatar_get_state()`：读取当前状态与本地控制台/挂件 URL。
- `avatar_poll_inbox(clear?)`：读取用户拖入或粘贴到桌伴窗口的文件与任务。
- `avatar_configure(character?, scene?, appMode?, snakeSkin?, snakeScene?, snakeDifficulty?, snakeBgmVol?, snakeSfxVol?, snakeMasterVol?, snakeMuted?, stickyNote?, dnd?, modules?)`：切换内置角色（`lab-leader`/`pixel-bot`）、12 款内置场景、已安装定制包（`pack:<id>`）、工作/萌宠贪吃蛇双模式、白板便签、勿扰模式或模块化开关。
- `deskmate_get_pack_protocol()`：获取 `deskmate.pack/v3` 软萌绘本风协议、`rigArchetypes` 骨骼约束与 `imageToCartoonRules`。
- `deskmate_install_pack(manifest, activate?)`：执行后端 PNG/JPEG 几何 QA 校验、自动校准肩部衣色/描边色并热安装/覆盖定制包到 `~/.deskmate/packs/<id>/`，返回 `qaReport`。
- `deskmate_play_custom_animation(animationId, packId?)`：触发定制包中定义的专属交互动作。

### 标准化软萌图生卡通工作流 (`deskmate.pack/v3`)
1. **读协议**：优先调用 `deskmate_get_pack_protocol`（若当前会话未挂载 MCP 工具，直接 `GET http://127.0.0.1:17890/api/protocol`）确认 `deskmate.pack/v3`、`rigArchetypes` 与 `imageToCartoonRules`。
2. **提特征 & 归类体型**：调用 `read_file` 读取用户上传的参考图，提取特征并选择 `rig.archetype`（`chibi_human` / `plush_animal` / `compact_mascot`）与 `outfit.sleeveStyle` / `handStyle`。
3. **重绘 Soft Chibi 严格无臂立绘（严禁画丑、严禁复用原图、不要生成独立手臂 PNG、无需 `OPENAI_API_KEY`）**：必须通过 `invoke_subagent(TypeName="image-generator", ...)` 调用 Antigravity 内置 Nano Banana 生图子代理生成素材，收到返回路径后复制到 `targetPackDir`：
   - 形象包（默认轨道 A `rigMode: "unified_chibi"`）：**必须完整生成 3 张必做表情** `512×640` **严格无臂**软萌上半身立绘（`default.png` 默认微笑 + `happy.png` 开心笑眼 + `error.png` 报错慌张，缺一不可，后两张基于 `default.png` 保持同造型同构图仅换表情；头部占 `50%~56%`、躯干宽 `0.95~1.18×` 头宽、`#3A2B28` 柔和描边、纯透明或纯白底，**双肩绝对不画垂臂或小手**，由 DeskMate v3 统一软萌赛璐璐手臂骨骼自动驱动)；超大斗篷/翅膀角色改用 `rigMode: "pose_sheet"`。
   - 场景包（`kind: "scene"`）：`960×580` (16:10) **无人且无前景书桌**的治愈系卡通背景 PNG（`bg.png`，上方 72% 主景，下方 28% 留白）。
4. **视觉自检 + 后端 QA 门禁**：调用 `read_file` 目视确认可爱度、无残余手臂与精准配色，组装 `deskmate.pack/v3` manifest（含 `outfit.sleeveStyle / sleeveColor / cuffColor / handColor / handStyle / outlineColor` + 2 个 `customAnimations`），优先调用 `deskmate_install_pack(manifest, activate=true)`（若未挂载 MCP 工具，直接 `POST http://127.0.0.1:17890/api/packs`，JSON body `{"manifest": <manifest>, "activate": true}`）并检查 `qaReport.warnings`！

---
name: deskmate
description: 在 ChatGPT Desktop / OpenAI Codex 中控制 DeskMate（桌伴）跨平台悬浮桌面伙伴（Windows / Linux / macOS）：实时联动 13 种工作状态与多会话云朵、接收拖入文件、切换 12 大场景与原创萌宠贪吃蛇双模式，以及按 deskmate.pack/v3 协议执行 Soft Chibi 统一软萌手臂骨骼图生卡通定制与热加载。
---

# DeskMate · 桌伴（ChatGPT Desktop / Codex 技能指南）

本技能与 `deskmate` MCP 服务（10 个工具）及 Codex 生命周期 Hooks 协同工作，支持 **Windows**、**Linux** 与 **macOS**（`install.ps1` / `install.sh` 已自动配置 `$CODEX_HOME/config.toml` 与 `$CODEX_HOME/hooks.json`）：

## 1. 实时状态、原生侧边栏面板与多会话云朵
- **原生侧边栏 / 对话面板 (`deskmate_open_panel`)**：调用 `deskmate_open_panel(appMode?)` 可直接在 ChatGPT Desktop 侧边栏/对话面板中渲染交互式 DeskMate MCP App（`ui://deskmate/panel.html`），无需切出主界面即可实时查看与互动。
- 若已启用 `hooks.json`，工具调用、思考、权限待批、报错与任务完成会自动实时同步至 DeskMate，且会自动监听 `$CODEX_HOME/sessions/**/*.jsonl`、SQLite 线程与实时桌面日志；点击不同会话（或 `waiting` 审批态）的云朵气泡会自动通过 `codex://threads/<id>` / `codex://c/<id>` 跳转到对应会话，同会话普通气泡不会重复切换。
- 你也可在关键节点主动调用：
  - `avatar_set_state(state, message?, progress?, sessionId?, title?, status?)`：切换 13 种工作状态（`idle` / `listening` / `thinking` / `searching` / `reading` / `coding` / `debugging` / `running` / `speaking` / `waiting` / `success` / `error` / `sleeping`）。
  - `avatar_say(text, duration?)`：弹出漫画对话气泡。
  - `avatar_react(reaction)`：触发 13 种趣味物理互动（`poke` / `duck` / `slap_rack` / `kick_rack` / `coffee` / `ramen` / `dance` / `stretch` / `pet_head` / `confetti` / `idea` / `whiteboard` / `catch_file` 或 `scene_prop:<propId>`）。
  - `avatar_get_state()`：获取当前状态与本地访问地址（`http://127.0.0.1:17891/` 完整控制台、`http://127.0.0.1:17891/widget` 紧凑挂件、`http://127.0.0.1:17891/index.html?embed=1` 窄栏嵌入视图）。

## 2. 响应桌面拖入文件与待办队列
- 当用户说「看看我拖给桌伴的文件」或「帮我处理桌伴里的定制任务」时，立即调用 `avatar_poll_inbox(clear=true)` 获取拖入文件路径或排队任务并执行。

## 3. 换装、12 大场景、萌宠贪吃蛇双模式与白板便签
- 调用 `avatar_configure(...)` 实时生效：
  - `character`：`lab-leader` / `pixel-bot` / `pack:<id>`
  - `scene`：`ai-lab` / `cozy-dorm` / `cyber-tokyo` / `zen-cafe` / `space-station` / `bamboo-study` / `pixel-arcade` / `sunlit-garden` / `magic-study` / `starry-camp` / `snow-onsen` / `cat-cafe` / `pack:<id>`
  - `appMode`：`"work"`（工作模式）或 `"snake"`（原创萌宠贪吃蛇模式，支持 `snakeSkin` / `snakeScene` / `snakeDifficulty` / `snakeBgmVol` / `snakeSfxVol` / `snakeMasterVol` / `snakeMuted`）
  - `stickyNote` / `dnd` / `modules`

## 4. 标准化软萌图生卡通协议 (`deskmate.pack/v3`)
收到 `【DeskMate 标准化图生卡通任务】` 或 `[DeskMate 自动共创任务]` 时，**无需反复追问确认**，严格按以下 6 步完成：
1. 优先调用 `deskmate_get_pack_protocol()`（若当前会话未挂载 MCP 工具，直接 `GET http://127.0.0.1:17891/api/protocol`，严禁中断任务）获取 `deskmate.pack/v3`、`rigArchetypes` 与 `imageToCartoonRules`。
2. 先调用内置 `view_image` 读取用户上传的参考图（`referenceAvatarPath` / `referenceScenePath`）使其进入对话上下文，提取外貌/服装/场景特征，归类 `rig.archetype`（`chibi_human` / `plush_animal` / `compact_mascot`）与 `outfit.sleeveStyle` / `handStyle`。
3. **仅使用 ChatGPT Desktop 内置 `$imagegen` 技能与内置 `image_gen` 工具生成纯正日系二次元 2D 动漫 Q 版平涂赛璐璐风素材**（严禁调用外部图像生成模型、外部 OpenAI Images API、CLI fallback 脚本或索要 `OPENAI_API_KEY`；**严禁儿童绘本/水彩/彩铅/细碎毛绒笔触**、严禁复用原图、严禁写实五官/皱纹/文字水印）：
   - **形象 (`avatar`，默认 `rigMode: "unified_chibi"`)**：调用内置 `image_gen` **必做完整生成 3 张**透明底 4:5 竖版（`512×640` 比例）**严格无臂**纯正日系二次元 2D 动漫清秀迷你 Q 版上半身表情立绘：`default.png`（日常微笑）+ `happy.png`（开心笑眼/大笑+腮红）+ `error.png`（报错慌张/汗滴/眩晕），**三张缺一不可**（后两张基于 `default` 参考编辑，保持同造型、同服装、同构图仅切换表情；干净平滑二次元线稿 + 平涂 2 阶赛璐璐 + 二次元宝石大眼 + 大头小身，头部占可见高度 `52%~58%`、无臂躯干明显窄于头部约 `0.45~0.78×` 头宽（大耳朵/蓬松卷发 `0.40~0.50×` 亦完全合格，无需重绘）、纤巧窄肩、**严禁儿童绘本风/毛绒细碎阴影/宽肩壮硕/胸部前凸/桶状毛绒胸**、柔和深可可棕描边 `#3A2B28`；**双肩绝对不画垂臂/袖管/小手，不要生成独立手臂贴图**，由 DeskMate v3 统一软萌手臂骨骼驱动；仅超大斗篷/翅膀改用 `pose_sheet`）。
   - **场景 (`scene`)**：调用内置 `image_gen` 生成 16:10 横版（`960×580` 比例）**无人且无前景电脑桌**的治愈系卡通房间背景 `bg.png`（上方 72% 主景，下方 28% 留白给前景书桌）。
4. **目视自检门禁**：使用 `view_image` 亲自查看 `$CODEX_HOME/generated_images/...` 中生成的 PNG，确认足够可爱、双肩绝对干净无残余手臂、背景干净无裁切，并核准 `outfit` 的 `sleeveStyle` / `sleeveColor` / `cuffColor` / `handColor` / `handStyle` / `outlineColor`；逐图确认软萌动漫风和头身比例协调后，以成品 SHA-256 小写摘要为键，在 `avatar.aestheticReview` 填写 `{"cuteAnime":true,"balancedProportions":true,"observation":"该图的具体画风和比例依据"}`。如画崩或误画手臂则用内置 `image_gen` 重绘一次。
5. 组装合法 `deskmate.pack/v3` manifest（含 `rigMode: "unified_chibi"`、`bodyMode: "upper_body"`、`armsBaked: false`、`rig.archetype`、完整 `outfit` 与 2 个 `customAnimations`，图像字段直接填内置 `image_gen` 生成的本地绝对路径）。
6. 直接调用 `deskmate_install_pack(manifest, activate=true)`（若未挂载 MCP 工具，直接 `POST http://127.0.0.1:17891/api/packs`，JSON body `{"manifest": <manifest>, "activate": true}`）——本地 Hub 会自动复制素材到 `~/.deskmate/packs/<id>/`、自动写入 `pack.json` 并秒级热加载生效，检查返回的 `qaReport.warnings`（若有异常自动重绘重装一次），通过后向用户简短确认即可！
7. **同会话迭代原地覆盖（防冗余 ID）**：如果用户在**同一会话**中继续提出优化、微调或重绘要求（换衣服、改比例、改背景、重画某张表情等），**必须严格复用本会话最初的同一个 `manifest.id`（也可通过 `avatar_get_state()` 读取 `activeCharacterPackId` / `activeScenePackId` 核对）原地覆盖安装，绝不新建 `-v2` 或其他新 ID**；仅在用户明确表示“保留当前这个并另外新建一个”时才更换新 ID。局部重画单张表情时，沿用同一 `id` 会自动保留未改动的其余表情与历史 SHA-256 审查记录，且前端通过 `?v=` 自动秒级热刷新新图。

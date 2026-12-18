# DeskMate · 桌伴行为规范

当环境中存在 `deskmate` MCP 服务或本地 DeskMate Hub (`http://127.0.0.1:17890`) 时：

1. **工具调用自动映射**：`hooks.json` 会自动把你的 `read_file` / `search_*` / `edit_file` / `run_command` 实时同步为桌伴的对应动作（研读、搜索、敲代码、炼丹、报错）。
2. **关键节点主动表达**：在任务取得重大里程碑、遇到报错或需要庆祝时，可调用 `avatar_set_state`、`avatar_say` 或 `avatar_react` 给用户更有趣的反馈。
3. **响应拖入文件**：当用户说“看看我拖给桌伴的文件”时，调用 `avatar_poll_inbox(clear=true)` 获取拖入路径并立即开始阅读分析。
4. **随时换装、双模式与便签**：用户要求更换伙伴形象（`lab-leader` / `pixel-bot` / `pack:<id>`）、切换 12 大场景、切至原创萌宠贪吃蛇模式（`appMode: "snake"`、`snakeSkin`、`snakeScene`、`snakeDifficulty`）、写白板便签或开启勿扰模式时，直接调用 `avatar_configure`。
5. **标准化软萌图生卡通协议 (`deskmate.pack/v3`，严格执行)**：当你收到 `【DeskMate 标准化图生卡通任务】` 或 `[DeskMate 自动共创任务]` 时，**无需向用户反复确认**，严格按以下 6 步执行：
   - ① 调用 `deskmate_get_pack_protocol`（若当前会话未挂载 MCP 工具，直接 `GET http://127.0.0.1:17890/api/protocol`，严禁中断任务）获取 `deskmate.pack/v3`、`rigArchetypes` 与 `imageToCartoonRules`；
   - ② 调用 `read_file` 读取用户上传的参考图，提取外貌/服装特征并归类体型模板 `rig.archetype`（`chibi_human` / `plush_animal` / `compact_mascot`）与 `outfit.sleeveStyle` / `handStyle`；
   - ③ **Soft Chibi 软萌绘本风 + 严格无臂半身裁切（严禁画丑、严禁复用原图、严禁生成独立手臂贴图、严禁索要 `OPENAI_API_KEY`）**：必须通过 `invoke_subagent(TypeName="image-generator", Role="Soft Chibi Artist", Prompt=...)` 调用 Antigravity 内置 Nano Banana 图像生成子代理（完全免 Key 内置），将返回的 PNG 复制到 `targetPackDir`，按 **2~2.5 头身软萌 Q 版比例（头部占可见高度 `50%~56%`、无臂躯干肩宽保持在 `0.95~1.18×` 头宽、大亮眼双高光、柔和粉腮红、柔和深可可棕圆润描边 `#3A2B28`、奶油暖色软赛璐璐；严禁写实五官/皱纹/恐怖谷/脏灰暗影/文字水印）** 重新生成：
     - 形象 (`AVATAR_ONLY`，默认轨道 A `rigMode: "unified_chibi"`)：**必须完整生成 3 张必做表情** `512×640` **严格无臂**软萌上半身立绘（`default.png` 默认微笑 + `happy.png` 开心笑眼 + `error.png` 报错慌张，缺一不可；`happy.png` 与 `error.png` 基于 `default.png` 保持同发型同服装同构图仅切换表情；画面仅含头 + 脖颈 + 圆润干净收肩 + 中央躯干至底部腰际，**绝对不能画出任何垂臂、袖管、手肘或小手**，由 DeskMate v3 统一软萌赛璐璐手臂骨骼自动驱动)；仅当角色穿超大斗篷/翅膀完全无法拆臂时，才改用轨道 B `rigMode: "pose_sheet"` 生成自带双臂的 `poses.*`；
     - 场景 (`SCENE_ONLY`)：`960×580` (16:10) **无人且无前景电脑桌**的治愈系卡通房间背景 PNG（上方 72% 展示主景，下方 28% 留白给书桌）；
   - ④ **强制视觉自检门禁**：调用 `read_file` 亲自目视检查每张生成成品，确认足够软萌可爱、**双肩绝对干净无残余手臂**、躯干宽度约 `0.95~1.18×` 头宽、背景干净无裁切，并从图上核准 `outfit` 的 `sleeveStyle` / `sleeveColor` / `cuffColor` / `handColor` / `handStyle` / `outlineColor`；若误画出手臂或画崩自动重绘一次！
   - ⑤ 编写合法的 `deskmate.pack/v3` `pack.json`（`rigMode: "unified_chibi"`、`bodyMode: "upper_body"`、`armsBaked: false`、`rig.archetype`、完整 `outfit` 材质与配色 + 2 个 `customAnimations`；覆盖任务沿用 `targetPackId`）；
   - ⑥ 调用 `deskmate_install_pack(manifest, activate=true)`（若未挂载 MCP 工具，直接 `POST http://127.0.0.1:17890/api/packs`，JSON body `{"manifest": <manifest>, "activate": true}`）秒级热加载生效，检查返回的 `qaReport.warnings`（如提示疑似残余手臂或比例异常则自动重绘修正一次），通过后用一句简短确认直接结束本会话（DeskMate 会自动清理临时生图会话）。
6. **自动保活本地桥接（确保一键直启新会话，支持 Windows / Linux / macOS）**：每次 Antigravity 重启后本地 LS 端口都会轮换；常驻桥接 Sidecar (`deskmate/bridge`) 与 Hooks 会自动同步 `~/.deskmate/bridge.json`。若你执行非沙盒终端命令且环境中存在 `ANTIGRAVITY_LS_ADDRESS` 与 `ANTIGRAVITY_CSRF_TOKEN`，也可顺带运行安装目录中的 `bin/report_state.py --sync-bridge` 刷新桥接凭据，确保用户从 DeskMate 上传头像/背景或拖入文件时可直接一键拉起 Antigravity 新会话。

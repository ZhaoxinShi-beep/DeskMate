# DeskMate 开放定制包与软萌统一骨骼协议 (`deskmate.pack/v3`，向下兼容 `v2 / v1`)

> 本协议定义了 **DeskMate（桌伴）v3.0** 的“纯正日系二次元 2D 动漫 Q 版平涂赛璐璐统一美术标准”、“严格无臂半身立绘 + 统一赛璐璐动态手臂骨骼 (`unified_chibi`)”、“后端自动化几何与色彩 QA 门禁”，以及 `.deskmate.zip` 分享导入/导出规范。

---

## 1. 为什么 v3 升级为「统一软萌手臂骨骼 (`unified_chibi`)」？

在早期 `v2 (layered_2dof)` 中，由扩散生图模型单独生成 `arm_left.png` / `arm_right.png` 并做运行时肘部切片存在天然不可控性（生图模型难以通过文字 Prompt 保证 0° 绝对垂直、固定肘部比例、精确左右手朝向与袖宽一致），容易导致手臂过粗、肘部断层或思考/举手时出现跨胸怪异姿势。

**v3 彻底统一了所有个性化角色的动态手臂表现**：
1. **生图更简、更快、绝不画崩**：Agent 只需生成 **严格无臂的二次元 Q 版上半身三表情立绘**（**必做** `default.png` + `happy.png` + `error.png`），**不再生成独立手臂贴图**（生成速度提升 2~3 倍，零左右手镜像错乱）；
2. **统一高质感 Soft-Chibi 赛璐璐矢量手臂**：渲染引擎内置 8 种袖型材质（`jacket / hoodie / sweater / shirt / short_sleeve / fur / robot / plaid`）+ 4 种软萌手爪（`human / paw / mitten / robot`）+ 2 阶暖调赛璐璐阴影 + 柔光边缘高光 + 肘部自然平滑渐变轮廓（零切片接缝），并**自动采样立绘肩部像素的衣色与描边色**实现无缝融合；
3. **2.5D 透视缩短 + 防跨胸运动学硬约束**：根据角色实际躯干宽度动态适配臂长，支持近身动作（托腮思考、喝咖啡、推眼镜、敲键盘）的自然 2.5D 透视缩短，严格限制上臂向胸前内摆角度 (`≤ 18°`) 与中线防碰撞，杜绝怪异姿势；
4. **向下无缝升级**：历史已安装的 `v1 / v2` 角色包默认自动享受 v3 统一软萌手臂（可在右侧抽屉 → `装扮` 随时切换），同时保留 `pose_sheet` 轨道兜底超大斗篷/翅膀角色。

---

## 2. 纯正日系二次元 2D 动漫 Q 版统一美术标准 (`sharedArtDirection`)

- **画风定位**：**纯正日系二次元 2D 动漫 Q 版平涂赛璐璐风 (`Japanese 2D Anime Chibi / Flat Cel-Shaded Anime`)**——干净平滑的矢量感二次元线稿 + 纯净平涂 2 阶赛璐璐 + 晶莹二次元宝石大眼（严禁儿童绘本/水彩/彩铅/毛绒公仔细碎笔触）。
- **严格构图蓝图（6 项硬规定）**：
  1. **画布尺寸与背景**：`512 × 640` (4:5 竖版 PNG)，纯透明底或干净纯白底 (`#FFFFFF`)；
  2. **头顶留白与头高**：头顶留白 `6% ~ 10%`（绝不裁切头发/耳朵），大头小身，头部占可见高度 `52% ~ 58%`，下巴位于 `y = 58% ~ 62%`；
  3. **清秀躯干黄金比例**：无臂躯干必须**明显窄于头部**，肩宽收窄在 **`0.45 ~ 0.78×` 头部宽度**（含大耳朵/蓬松卷发时 `0.40 ~ 0.50×` 亦完全可爱合格，无需重绘），纤巧圆润窄肩、平直干净 2D 迷你身躯（**严禁宽肩壮硕或前凸桶状胸腔**），躯干底部延伸至画面底边 (`y = 94% ~ 100%`) 以贴合前景桌面不悬空；
  4. **严格无臂人台裁切（Strict Armless Bust Cut，红线！）**：主体图中**只能画头部 + 脖颈 + 圆润干净收肩 + 中央上半身服装躯干**，**绝对不能出现垂下的手臂、向外伸出的袖管、手肘、小手或任何手持道具**（防止与统一动态手臂叠加成四只手）；
  5. **五官与描边配色**：大而澄澈的双高光亮眼、极简精致鼻嘴、柔和粉橘腮红 (`#FDA4AF`)、柔和深可可棕圆润描边 (`#3A2B28`) + 干净 2 阶软赛璐璐光影；
  6. **防丑红线**：严禁儿童绘本风/水彩彩铅颗粒/毛绒细碎毛发阴影/宽肩壮硕/胸部前凸桶状胸/写实皮肤纹理/皱纹/法令纹/油腻反光/恐怖谷五官/脏灰阴影/文字水印/孤立浮空头/前景书桌椅子/直接复用原图。

---

## 3. 双重 QA 门禁（视觉自检 + 后端几何自动化校验）

1. **视觉自检门禁**：生成图片后，Agent 必须调用 `read_file` 目视检查每张成品，核对软萌可爱度、**确认双肩绝对干净无残余手臂**、背景纯净，并采样核准 `outfit` 颜色字段；
2. 用 `view_image` 查看每张表情和姿势，判断动漫画风是否软萌、头颈和躯干是否协调。把通过的成品文件的 SHA-256 小写摘要作为 `avatar.aestheticReview` 的键，值为 `{"cuteAnime":true,"balancedProportions":true,"observation":"该图的具体视觉依据"}`。换图后重新检查并计算摘要。
3. Hub 在安装、覆盖和 ZIP 导入提交前核对审查记录，并检查每张立绘的背景、尺寸和轮廓。使用可测量的 8 位 RGB/RGBA 非交错 PNG，每边 128～2048 px，宽高比 0.60～1.05。普通立绘的清秀肩宽 / 头宽推荐为 0.45～0.78（大头小身、无宽肩胸凸；大耳朵/蓬松发型可至 0.40），低于 0.36 或高于 0.96 时拒绝（高于 0.88 触发偏宽警告）；展开翅膀或斗篷的姿势图由目视审查判断比例。收到拒绝原因后修正成品，再次送审。
4. 首次升级时已安装的角色可继续使用。新角色、重新安装和更换素材均需审查。纯背景包沿用场景验收流程。
5. **同会话原地覆盖与缓存击穿**：在同一会话中继续微调/重绘角色或场景时，应始终沿用原 `manifest.id` 原地覆盖安装（不新建冗余 ID）；服务端会自动保留未改动表情及其已通过的 SHA-256 审查记录、自动清理旧迭代的过期摘要，并在规范化资源 URL 中附加 `?v=<updatedAt_ms>` 触发前端与悬浮球秒级热刷新。

---

## 4. 骨骼体型模板 (`avatar.rig.archetype`) 与 `outfit` 参数

| `archetype` | 适用角色类型 | 臂长系数 | 臂宽系数 | 肩内摆上限 |
| :--- | :--- | :---: | :---: | :---: |
| `chibi_human` | Q 版人形、少年少女、职场形象 | `1.00` | `0.96` | `+18°` |
| `plush_animal` | 软萌猫狗兔狐狸、毛绒兽人 | `0.88` | `1.04` | `+16°` |
| `compact_mascot` | 圆滚滚团子、企鹅、仓鼠、水豚 | `0.76` | `1.02` | `+14°` |

- `outfit.sleeveStyle`：`jacket` | `hoodie` | `sweater` | `shirt` | `short_sleeve` | `fur` | `robot` | `plaid`
- `outfit.handStyle`：`human` | `paw` | `mitten` | `robot`
- **轨道 B 兜底 (`rigMode: "pose_sheet"`)**：仅用于超大斗篷、长披风或大翅膀等完全不适合动态手臂的角色，提供 `poses.idle / working / thinking / happy / error / sleeping`（`512 × 640` 自带双臂）。

---

## 5. 场景背景卡通化规范 (`SCENE_ONLY`)

- `960 × 580` (16:10 横屏) Soft Chibi 治愈系 2D 卡通房间背景 PNG (`bg.png`)；
- 上方 `72%` (`y: 0 ~ 420`) 集中展现窗景、墙面、灯光与氛围摆件；下方 `28%` (`y > 420`) 柔和留白给前景书桌；
- 严禁出现任何人物/宠物/前景电脑桌/显示器/椅子/文字水印或复用原图。

---

## 6. `pack.json` 完整示例 (`deskmate.pack/v3` · `unified_chibi`)

```json
{
  "schemaVersion": "deskmate.pack/v3",
  "id": "orig-mikan-dev",
  "name": "橘宝",
  "icon": "🍊",
  "kind": "character",
  "avatar": {
    "rigMode": "unified_chibi",
    "bodyMode": "upper_body",
    "armsBaked": false,
    "frameShape": "cutout",
    "bodyScale": 1.0,
    "headOffsetY": 0,
    "expressions": {
      "default": "default.png",
      "happy": "happy.png",
      "error": "error.png"
    },
    "rig": {
      "archetype": "chibi_human",
      "shoulderOverlapPx": 15,
      "zOrder": "auto"
    },
    "outfit": {
      "style": "hoodie",
      "sleeveStyle": "hoodie",
      "primaryColor": "#FFF4E6",
      "sleeveColor": "#FFF4E6",
      "cuffColor": "#5EC2A6",
      "handColor": "#FFE2CC",
      "handStyle": "human",
      "outlineColor": "#3A2B28",
      "accentColor": "#F59E56",
      "trimColor": "#5EC2A6",
      "badgeText": "DEV"
    }
  },
  "customAnimations": [
    {
      "id": "cool_cheer",
      "label": "高能庆祝",
      "icon": "✨",
      "duration": 2.6,
      "bindToState": "success",
      "bubbleText": "一次跑通！优雅收工~",
      "sound": "chime",
      "motion": { "bobAmp": 14, "bobFreq": 9, "tiltAmp": 0.10, "tiltFreq": 7, "headNodAmp": 0.12, "scaleSquash": 0.08, "armPose": "cheer" },
      "particles": { "kind": "stars", "count": 24, "color": "#FACC15" },
      "overlay": { "halo": true, "blush": true, "auraColor": "#FDE047" }
    }
  ]
}
```

---

## 7. 包管理与分享接口

- `GET /api/protocol`：读取完整 `deskmate.pack/v3` 协议规范。
- `POST /api/packs`：热安装/覆盖定制包并返回 `qaReport`。
- `POST /api/packs/delete` (`{"packId": "..."}`)：删除自定义包（内置角色/场景受保护返回 HTTP 400）。
- `GET /api/packs/<id>/export`：一键导出 `<id>.deskmate.zip` 分享给他人。
- `POST /api/packs/import` (`{"dataBase64": "...", "activate": true}`)：安全校验并一键导入 `.deskmate.zip` 定制包。

/**
 * DeskMate · Pet Snake (萌宠贪吃蛇) — Original High-Craft 60fps Canvas Game Engine (v3.4)
 *
 * Signature Features:
 * - 4 Hand-Designed Battle-City Style Tactical Maps (Destructible Brick/Wood/Crystal/Wafer Walls,
 *   Indestructible Anchors, Walk-Through Foliage Brush, Speed Stream Lanes, Treasure Vaults, Bouncy Pads)
 * - Left-Click Tail-Bomb Mechanic: detaches 1 tail segment as a cute timed plush bomb to blast open
 *   destructible walls & stun hazards — accompanied by each pet's custom synthesized animal cry!
 * - Right-Click Hold / Shift Sprint Boost + 360° Silky Mouse Steering + Keyboard Fallback
 * - 8 Bespoke Hand-Drawn Vector Power-Up & Magic Emblems with Crisp Micro-Labels
 * - 5 Redesigned Chubby, Balanced, Storybook-Plush Pet Skins (Cat, Dog, Rabbit, Red Panda, Giant Panda)
 * - 3 Smart Evasive AI Chase Targets + Combo Fever + Windows Floating Orb Headshot Export
 */
(function (global) {
  'use strict';

  const WORLD_W = 960;
  const WORLD_H = 580;
  const ARENA_PAD = 28;
  const OUTLINE_COL = '#3A2B28';

  // Crisp centered 23x13 tactical tile grid inside the 960x580 arena
  const TILE_SIZE = 38;
  const GRID_COLS = 23;
  const GRID_ROWS = 13;
  const GRID_X0 = Math.round((WORLD_W - GRID_COLS * TILE_SIZE) * 0.5); // 43
  const GRID_Y0 = Math.round((WORLD_H - GRID_ROWS * TILE_SIZE) * 0.5); // 43

  const SNAKE_SKINS = [
    {
      id: 'cat',
      name: '奶橘喵喵',
      short: '奶橘喵',
      en: 'Tabby Cat',
      icon: '🐱',
      cryText: '喵呜~♪',
      swatch: 'linear-gradient(135deg, #FFB85C, #E67E22)',
      coat: '#F7AC52',
      coatLight: '#FFD79B',
      coatDark: '#C96A22',
      belly: '#FFF7E8',
      earInner: '#FFA8BC',
      cheek: 'rgba(255, 128, 154, 0.56)',
      paw: '#FFF5E3',
      pawPad: '#FFA8BC',
      snackType: 'fish',
      snackLabel: '小鱼干',
      orbBg: '#FFF3DC'
    },
    {
      id: 'dog',
      name: '柴柴汪汪',
      short: '柴柴汪',
      en: 'Shiba Pup',
      icon: '🐶',
      cryText: '汪! ♪',
      swatch: 'linear-gradient(135deg, #F5B461, #C97A32)',
      coat: '#E79B48',
      coatLight: '#FAD08A',
      coatDark: '#B36722',
      belly: '#FFF9EC',
      earInner: '#F4B69C',
      cheek: 'rgba(255, 134, 138, 0.52)',
      paw: '#FFF7E8',
      pawPad: '#F5A3A8',
      snackType: 'bone',
      snackLabel: '蜂蜜骨头',
      orbBg: '#FEF0D5'
    },
    {
      id: 'rabbit',
      name: '垂耳糯米兔',
      short: '糯米兔',
      en: 'Lop Bunny',
      icon: '🐰',
      cryText: '咕唧~♪',
      swatch: 'linear-gradient(135deg, #FFFFFF, #FBCFE8)',
      coat: '#FFFDF8',
      coatLight: '#FFFFFF',
      coatDark: '#E9C4D2',
      belly: '#FFF2F7',
      earInner: '#FFB4CA',
      cheek: 'rgba(255, 138, 174, 0.60)',
      paw: '#FFEBF2',
      pawPad: '#FF9EB9',
      ribbon: '#F472B6',
      snackType: 'carrot',
      snackLabel: '脆甜胡萝卜',
      orbBg: '#FCE8F1'
    },
    {
      id: 'red_panda',
      name: '小熊猫团子',
      short: '小熊猫',
      en: 'Red Panda',
      icon: '🦊',
      cryText: '唧呜~♪',
      swatch: 'linear-gradient(135deg, #E87443, #6E2C1B)',
      coat: '#DC603B',
      coatLight: '#F3905E',
      coatDark: '#9A381D',
      belly: '#3E2520',
      earInner: '#FFF8EE',
      cheek: 'rgba(255, 152, 128, 0.50)',
      paw: '#3C241F',
      pawPad: '#8A564B',
      snackType: 'berry',
      snackLabel: '红浆果',
      orbBg: '#FDE8DC'
    },
    {
      id: 'giant_panda',
      name: '滚滚大熊猫',
      short: '大熊猫',
      en: 'Giant Panda',
      icon: '🐼',
      cryText: '咩哼~♪',
      swatch: 'linear-gradient(135deg, #FFFFFF 48%, #2B292D 52%)',
      coat: '#FAF9F6',
      coatLight: '#FFFFFF',
      coatDark: '#2B292D',
      belly: '#ECEFE9',
      earInner: '#433F48',
      cheek: 'rgba(255, 142, 168, 0.58)',
      paw: '#2B292D',
      pawPad: '#6B6670',
      snackType: 'bamboo',
      snackLabel: '嫩竹笋',
      orbBg: '#ECF7EC'
    }
  ];

  const SNAKE_SCENES = [
    {
      id: 'meadow',
      name: '阳光草坪',
      short: '草坪',
      icon: '🌿',
      dark: false,
      bgOuter: '#88C15D',
      bgTop: '#D6F1A4',
      bgBottom: '#B5DF7D',
      tileA: 'rgba(255, 255, 255, 0.14)',
      tileB: 'rgba(116, 170, 62, 0.08)',
      borderStroke: '#8A5A36',
      borderFill: '#BA8150',
      accent: '#22C55E',
      brickMain: '#D97B48',
      brickAlt: '#C46436',
      brickMortar: '#F7DFC4',
      steelMain: '#94A3B8',
      steelRim: '#64748B',
      foliageMain: '#4EA83E',
      foliageHi: '#7AD461',
      streamMain: 'rgba(56, 189, 248, 0.34)',
      streamLine: 'rgba(255, 255, 255, 0.72)',
      particleColor: 'rgba(255, 254, 240, 0.85)'
    },
    {
      id: 'sakura',
      name: '樱花庭院',
      short: '樱花',
      icon: '🌸',
      dark: false,
      bgOuter: '#E39EB2',
      bgTop: '#FFF4F0',
      bgBottom: '#FADCE5',
      tileA: 'rgba(255, 255, 255, 0.30)',
      tileB: 'rgba(232, 152, 178, 0.09)',
      borderStroke: '#9F3242',
      borderFill: '#CB4C5F',
      accent: '#EC4899',
      brickMain: '#D96473',
      brickAlt: '#BE4E5D',
      brickMortar: '#FFE4E8',
      steelMain: '#CBD5E1',
      steelRim: '#64748B',
      foliageMain: '#F48FB1',
      foliageHi: '#FBCFE8',
      streamMain: 'rgba(96, 165, 250, 0.30)',
      streamLine: 'rgba(255, 255, 255, 0.78)',
      particleColor: '#FFB3CA'
    },
    {
      id: 'starry',
      name: '星空梦境',
      short: '星空',
      icon: '🌌',
      dark: true,
      bgOuter: '#12132B',
      bgTop: '#1A1C42',
      bgBottom: '#2B2158',
      tileA: 'rgba(165, 180, 252, 0.055)',
      tileB: 'rgba(255, 255, 255, 0.025)',
      borderStroke: '#7C6CEB',
      borderFill: '#342B6E',
      accent: '#A78BFA',
      brickMain: '#9333EA',
      brickAlt: '#7E22CE',
      brickMortar: '#E9D5FF',
      steelMain: '#475569',
      steelRim: '#94A3B8',
      foliageMain: '#4F46E5',
      foliageHi: '#818CF8',
      streamMain: 'rgba(167, 139, 250, 0.30)',
      streamLine: 'rgba(253, 224, 71, 0.78)',
      particleColor: '#FDE68A'
    },
    {
      id: 'candy',
      name: '甜品乐园',
      short: '甜品',
      icon: '🍬',
      dark: false,
      bgOuter: '#F29CB8',
      bgTop: '#FFF6F8',
      bgBottom: '#FFE4EE',
      tileA: 'rgba(255, 255, 255, 0.45)',
      tileB: 'rgba(244, 114, 182, 0.08)',
      borderStroke: '#D95B8A',
      borderFill: '#F48FB1',
      accent: '#F472B6',
      brickMain: '#E8A86B',
      brickAlt: '#D48C4D',
      brickMortar: '#FFF2DC',
      steelMain: '#FB7185',
      steelRim: '#BE123C',
      foliageMain: '#F9A8D4',
      foliageHi: '#FCE7F3',
      streamMain: 'rgba(103, 232, 249, 0.36)',
      streamLine: 'rgba(255, 255, 255, 0.85)',
      particleColor: '#A5F3FC'
    }
  ];

  // Hand-Crafted Battle-City Inspired 23x13 Tactical Maps (1 per Scene!)
  // Legend: '.'=open, 'B'=destructible brick/wood/crystal/wafer wall, 'S'=indestructible anchor,
  //         'F'=walk-through foliage brush, '>'/'<'=speed stream, 'J'=bouncy jelly pad, 'T'=treasure pocket
  // Invariant: cols 1..9 on rows 5..7 are ALWAYS clear so the starting snake has a roomy safe runway!
  const SCENE_MAPS = {
    // 🌿 Sunny Meadow: Symmetric Battle-City Garden Forts + Clover Brush + Secret Corner Vaults
    meadow: [
      '.......................',
      '..BB....FFFFF....BBBT..',
      '..B......FFF......B.B..',
      '.....S..BB.BB..S..B....',
      '..J................J...',
      '............S.BB.......',
      '............B.TB.......',
      '............S.BB.......',
      '..J................J...',
      '.....S..BB.BB..S..B....',
      '..B......FFF......B.B..',
      '..BB....FFFFF....BBBT..',
      '.......................'
    ],
    // 🌸 Sakura Courtyard: Zen Corridors + Twin Koi Speed Streams + Blossom Canopies
    sakura: [
      '.......................',
      '..SBB..>>>>>>>..BB..T..',
      '..B.............BB.BB..',
      '.....FFF..S..FFF.......',
      '......F...B...F....J...',
      '............BB.S.......',
      '............BT.B.......',
      '............BB.S.......',
      '......F...B...F....J...',
      '.....FFF..S..FFF.......',
      '..B.............BB.BB..',
      '..SBB..<<<<<<<..BB..T..',
      '.......................'
    ],
    // 🌌 Starry Dreamland: Cosmic Chevron Crystal Fortress + Warp Lanes + Nebula Mist
    starry: [
      '.......................',
      '..S..BB...FFF...BB..S..',
      '....B.....F.F.....B....',
      '..J....S..BBB..S....J..',
      '.......B.......B.......',
      '............BBB..>>>...',
      '...........BBTBB.......',
      '............BBB..<<<...',
      '.......B.......B.......',
      '..J....S..BBB..S....J..',
      '....B.....F.F.....B....',
      '..S..BB...FFF...BB..S..',
      '.......................'
    ],
    // 🍬 Candy Wonderland: Wafer Battlements + Frosting Pillars + Sweet Sugar Streams
    candy: [
      '.......................',
      '..BB..S..>>>>>..S..BB..',
      '..BT...............TB..',
      '....BB..FFF.FFF..BB....',
      '........F..J..F........',
      '............S.BB.......',
      '............B..B..J....',
      '............S.BB.......',
      '........F..J..F........',
      '....BB..FFF.FFF..BB....',
      '..BT...............TB..',
      '..BB..S..<<<<<..S..BB..',
      '.......................'
    ]
  };

  const SNAKE_DIFFICULTIES = {
    easy: {
      id: 'easy',
      name: '悠闲',
      icon: '🌱',
      desc: '软萌护栏 · 更多可炸砖墙 · 轻松治愈',
      baseSpeed: 156,
      boostSpeed: 244,
      turnRate: 6.8,
      movingObstacles: 0,
      softWalls: true,
      selfHitLethal: false,
      scoreMult: 1.0,
      buffScale: 1.25,
      chaseSpeedScale: 0.84
    },
    normal: {
      id: 'normal',
      name: '标准',
      icon: '⚡',
      desc: '经典砖墙与石柱地形 · 炸墙寻宝',
      baseSpeed: 192,
      boostSpeed: 298,
      turnRate: 7.2,
      movingObstacles: 1,
      softWalls: false,
      selfHitLethal: true,
      scoreMult: 1.2,
      buffScale: 1.0,
      chaseSpeedScale: 1.0
    },
    hard: {
      id: 'hard',
      name: '挑战',
      icon: '🔥',
      desc: '极速巡逻与立体要塞 · ×1.5分',
      baseSpeed: 230,
      boostSpeed: 348,
      turnRate: 7.7,
      movingObstacles: 2,
      softWalls: false,
      selfHitLethal: true,
      scoreMult: 1.5,
      buffScale: 0.9,
      chaseSpeedScale: 1.18
    }
  };

  const POWERUP_META = {
    speed:  { id: 'speed',  kind: 'buff',  icon: '💨', short: '疾风', label: '疾风翼',   color: '#0EA5E9', glow: 'rgba(56, 189, 248, 0.44)',  duration: 7.0 },
    magnet: { id: 'magnet', kind: 'buff',  icon: '🧲', short: '磁铁', label: '吸星磁铁', color: '#E11D48', glow: 'rgba(244, 63, 94, 0.42)',   duration: 9.0 },
    shield: { id: 'shield', kind: 'buff',  icon: '🛡️', short: '护盾', label: '泡泡护盾', color: '#10B981', glow: 'rgba(52, 211, 153, 0.44)',  duration: 14.0 },
    double: { id: 'double', kind: 'buff',  icon: '×2', short: '双倍', label: '双倍积分', color: '#D97706', glow: 'rgba(251, 191, 36, 0.48)',  duration: 10.0 }
  };

  const MAGIC_META = {
    ghost:   { id: 'ghost',   kind: 'magic', icon: '👻', short: '穿墙', label: '幽灵斗篷', color: '#9333EA', glow: 'rgba(168, 85, 247, 0.50)', duration: 7.5 },
    freeze:  { id: 'freeze',  kind: 'magic', icon: '❄️', short: '冰冻', label: '时光冰晶', color: '#0891B2', glow: 'rgba(34, 211, 238, 0.50)', duration: 7.5 },
    rainbow: { id: 'rainbow', kind: 'magic', icon: '🌈', short: '彩虹', label: '彩虹魔棒', color: '#DB2777', glow: 'rgba(236, 72, 153, 0.50)', duration: 6.5 },
    shrink:  { id: 'shrink',  kind: 'magic', icon: '🧪', short: '瘦身', label: '瘦身药水', color: '#059669', glow: 'rgba(16, 185, 129, 0.48)', duration: 0.0 }
  };

  const CHASE_META = {
    butterfly: { id: 'butterfly', icon: '🦋', label: '霓虹光蝶', pts: 80,  speed: 146, radius: 16, life: 16, color: '#F472B6' },
    mouse:     { id: 'mouse',     icon: '🐭', label: '发条金鼠', pts: 120, speed: 172, radius: 17, life: 15, color: '#F59E0B' },
    sprite:    { id: 'sprite',    icon: '⭐', label: '流星精灵', pts: 150, speed: 160, radius: 16, life: 13, color: '#38BDF8' }
  };

  function clamp(v, lo, hi) {
    return Math.max(lo, Math.min(hi, v));
  }

  function lerp(a, b, t) {
    return a + (b - a) * t;
  }

  function wrapAngle(a) {
    while (a > Math.PI) a -= Math.PI * 2;
    while (a < -Math.PI) a += Math.PI * 2;
    return a;
  }

  function dist(x1, y1, x2, y2) {
    return Math.hypot(x2 - x1, y2 - y1);
  }

  function circleIntersectsRect(cx, cy, cr, rx, ry, rw, rh) {
    const nx = clamp(cx, rx, rx + rw);
    const ny = clamp(cy, ry, ry + rh);
    const dx = cx - nx;
    const dy = cy - ny;
    return dx * dx + dy * dy < cr * cr;
  }

  function roundRectPath(ctx, x, y, w, h, r) {
    const rr = Math.max(0, Math.min(r, w * 0.5, h * 0.5));
    ctx.beginPath();
    ctx.moveTo(x + rr, y);
    ctx.arcTo(x + w, y, x + w, y + h, rr);
    ctx.arcTo(x + w, y + h, x, y + h, rr);
    ctx.arcTo(x, y + h, x, y, rr);
    ctx.arcTo(x, y, x + w, y, rr);
    ctx.closePath();
  }

  class PetSnakeScene {
    constructor(canvas, audio) {
      this.canvas = canvas;
      this.ctx = canvas ? canvas.getContext('2d') : null;
      this.audio = audio || (global.PetSnakeAudio ? new global.PetSnakeAudio() : null);

      this.skinId = 'cat';
      this.sceneId = 'meadow';
      this.difficultyId = 'normal';
      this.highScores = {};

      this.running = false;
      this.rafId = null;
      this.lastTs = 0;
      this.time = 0;

      // Phases: 'ready' | 'playing' | 'paused' | 'gameover'
      this.phase = 'ready';
      this._pausedFromPhase = null;

      // Viewport transform (uniform world aspect fit inside canvas)
      this.vp = { cssW: WORLD_W, cssH: WORLD_H, dpr: 1, scale: 1, ox: 0, oy: 0 };

      // Pointer & keyboard steering
      this.mouse = { x: WORLD_W * 0.65, y: WORLD_H * 0.5, inside: false, rightDown: false };
      this.keys = { up: false, down: false, left: false, right: false, boost: false };
      this.keySteerActive = false;

      // Snake state (fuller balanced proportions!)
      this.head = { x: GRID_X0 + TILE_SIZE * 5.2, y: WORLD_H * 0.5, angle: 0, speed: 192 };
      this.targetLength = 12;
      this.segSpacing = 9.6;
      this.trail = [];
      this.segments = [];
      this.distTraveled = 0;
      this.earLagAngle = 0;
      this.turnVelocity = 0;
      this.blinkTimer = 2.6;
      this.blinkProgress = 0;
      this.chompTimer = 0;
      this.cryPuffTimer = 0;
      this.stamina = 1.0;
      this.boosting = false;
      this.invulnTimer = 0;
      this.bounceCooldown = 0;
      this.bombCooldown = 0;
      this.phaseBonusCooldowns = new Map();

      // Gameplay stats
      this.score = 0;
      this.maxLength = 12;
      this.catches = 0;
      this.wallsBlasted = 0;
      this.combo = 0;
      this.maxCombo = 0;
      this.comboTimer = 0;
      this.isNewRecord = false;
      this.deathReason = '';

      // Active timed buffs
      this.buffs = {
        speed: 0,
        magnet: 0,
        shield: 0,
        double: 0,
        ghost: 0,
        freeze: 0,
        rainbow: 0
      };

      // Rich Battle-City Terrain & World Entities
      this.wallBlocks = [];   // { id, col, row, x, y, w, h, type:'brick'|'steel', hitFlash }
      this.foliageTiles = []; // { x, y, w, h, swayPhase }
      this.streamTiles = [];  // { x, y, w, h, dirX, dirY }
      this.bouncyPads = [];
      this.patrolHazards = []; // moving orb hazards in Normal/Hard
      this.bombs = [];        // player-dropped plush tail bombs!
      this.blastMarks = [];   // fading scorch / explosion rings
      this.foods = [];
      this.items = [];
      this.chaseTarget = null;
      this.particles = [];
      this.popups = [];
      this.ambientMotes = [];
      this.screenShake = 0;
      this.freezeFlash = 0;
      this.rainbowFlash = 0;
      this.bannerNotice = null;

      // Spawn timers
      this._itemSpawnTimer = 4.2;
      this._goldenTimer = 11.0;
      this._chaseSpawnTimer = 10.5;

      // Callbacks to api.js UI
      this._onHudCallbacks = [];
      this._onPhaseCallbacks = [];
      this._onRecordCallbacks = [];
      this._lastHudPush = 0;

      this._initAmbientMotes();
      this._bindEvents();
      this.resize();
      this._resetWorld('ready');
    }

    // =========================================================================
    // Public API & Configuration
    // =========================================================================

    onHudUpdate(fn) {
      if (typeof fn === 'function') this._onHudCallbacks.push(fn);
    }

    onPhaseChange(fn) {
      if (typeof fn === 'function') this._onPhaseCallbacks.push(fn);
    }

    onNewRecord(fn) {
      if (typeof fn === 'function') this._onRecordCallbacks.push(fn);
    }

    getSkin() {
      return SNAKE_SKINS.find((s) => s.id === this.skinId) || SNAKE_SKINS[0];
    }

    getScene() {
      return SNAKE_SCENES.find((s) => s.id === this.sceneId) || SNAKE_SCENES[0];
    }

    getDifficulty() {
      return SNAKE_DIFFICULTIES[this.difficultyId] || SNAKE_DIFFICULTIES.normal;
    }

    getBestScore(diffId = this.difficultyId) {
      const rec = this.highScores && this.highScores[diffId];
      return (rec && typeof rec.score === 'number') ? rec.score : 0;
    }

    applyConfig(cfg) {
      if (!cfg || typeof cfg !== 'object') return;
      if (cfg.snakeSkin && SNAKE_SKINS.some((s) => s.id === cfg.snakeSkin)) {
        this.skinId = cfg.snakeSkin;
      }
      if (cfg.snakeScene && SNAKE_SCENES.some((s) => s.id === cfg.snakeScene)) {
        if (this.sceneId !== cfg.snakeScene) {
          this.sceneId = cfg.snakeScene;
          this._initAmbientMotes();
          this._buildTerrainMap(this.phase === 'ready');
          this._ensureSafeAfterTerrainRebuild();
          if (this.audio) this.audio.setScene(this.sceneId);
        }
      }
      if (cfg.snakeDifficulty && SNAKE_DIFFICULTIES[cfg.snakeDifficulty]) {
        if (this.difficultyId !== cfg.snakeDifficulty) {
          this.difficultyId = cfg.snakeDifficulty;
          this._buildTerrainMap(this.phase === 'ready');
          this._ensureSafeAfterTerrainRebuild();
        }
      }
      if (cfg.snakeHighScores && typeof cfg.snakeHighScores === 'object') {
        this.highScores = Object.assign({}, this.highScores, cfg.snakeHighScores);
      }
      if (this.audio) {
        this.audio.setVolumes({
          master: typeof cfg.snakeMasterVol === 'number' ? cfg.snakeMasterVol : undefined,
          bgm: typeof cfg.snakeBgmVol === 'number' ? cfg.snakeBgmVol : undefined,
          sfx: typeof cfg.snakeSfxVol === 'number' ? cfg.snakeSfxVol : undefined,
          muted: typeof cfg.snakeMuted === 'boolean' ? cfg.snakeMuted : undefined
        });
        this.audio.setScene(this.sceneId);
      }
      this._pushHud(true);
      if (this.phase === 'paused' || this.phase === 'ready' || this.phase === 'gameover') {
        this.render();
      }
    }

    setSkin(skinId, playChirp = false) {
      if (!SNAKE_SKINS.some((s) => s.id === skinId)) return;
      this.skinId = skinId;
      if (playChirp && this.audio) this.audio.playPetCry(skinId);
      if (!this.running || this.phase === 'paused') this.render();
      this._pushHud(true);
    }

    setScene(sceneId) {
      if (!SNAKE_SCENES.some((s) => s.id === sceneId)) return;
      const changed = this.sceneId !== sceneId;
      this.sceneId = sceneId;
      if (changed) {
        this._initAmbientMotes();
        this._buildTerrainMap(false);
        this._ensureSafeAfterTerrainRebuild();
      }
      if (this.audio) this.audio.setScene(sceneId);
      if (!this.running || this.phase === 'paused') this.render();
      this._pushHud(true);
    }

    setDifficulty(diffId) {
      if (!SNAKE_DIFFICULTIES[diffId]) return;
      const changed = this.difficultyId !== diffId;
      this.difficultyId = diffId;
      if (changed) {
        this._buildTerrainMap(false);
        this._ensureSafeAfterTerrainRebuild();
      }
      if (!this.running || this.phase === 'paused') this.render();
      this._pushHud(true);
    }

    start() {
      if (this.running) return;
      this.running = true;
      this.resize();
      this.lastTs = performance.now();
      if (this.audio) {
        this.audio.setScene(this.sceneId);
        this.audio.setPaused(this.phase === 'paused');
        this.audio.setActive(true);
      }
      const loop = (ts) => {
        if (!this.running) return;
        const dt = Math.min(0.05, Math.max(0.001, (ts - this.lastTs) / 1000));
        this.lastTs = ts;
        try {
          this.update(dt);
          this.render();
        } catch (err) {
          console.error('[DeskMate PetSnake] frame error:', err);
        }
        if (this.running) {
          this.rafId = global.requestAnimationFrame(loop);
        }
      };
      this.rafId = global.requestAnimationFrame(loop);
      this._pushHud(true);
      this._emitPhase();
    }

    _clearInputs() {
      this.mouse.rightDown = false;
      this.keys.up = false;
      this.keys.down = false;
      this.keys.left = false;
      this.keys.right = false;
      this.keys.boost = false;
    }

    _persistRecordIfNeeded() {
      if (this.isNewRecord && this.score > 0) {
        const prevRec = this.highScores[this.difficultyId];
        this.highScores[this.difficultyId] = {
          score: Math.max(this.score, prevRec ? (prevRec.score || 0) : 0),
          length: Math.max(this.maxLength, prevRec ? (prevRec.length || 0) : 0),
          catches: Math.max(this.catches, prevRec ? (prevRec.catches || 0) : 0)
        };
        this._onRecordCallbacks.forEach((fn) => {
          try { fn(Object.assign({}, this.highScores)); } catch (_) {}
        });
      }
    }

    stop() {
      this.running = false;
      if (this.rafId) {
        global.cancelAnimationFrame(this.rafId);
        this.rafId = null;
      }
      this._clearInputs();
      this._persistRecordIfNeeded();
      if (this.phase === 'playing') {
        this._pausedFromPhase = 'playing';
        this.phase = 'paused';
        this._emitPhase();
      }
      if (this.audio) {
        this.audio.setActive(false);
      }
    }

    startGame() {
      if (this.audio) this.audio.unlock();
      this._pausedFromPhase = null;
      this._resetWorld('playing');
      if (this.audio) {
        this.audio.setPaused(false);
        this.audio.setActive(true);
        this.audio.playGameStart();
      }
      this._emitPhase();
      this._pushHud(true);
    }

    restartGame() {
      this.startGame();
    }

    togglePause() {
      if (this.audio) this.audio.unlock();
      if (this.phase === 'playing') {
        this._pausedFromPhase = 'playing';
        this.phase = 'paused';
        this._clearInputs();
        if (this.audio) {
          this.audio.setPaused(true);
          this.audio.playPause(true);
        }
        this._emitPhase();
        this._pushHud(true);
        this.render();
        return 'paused';
      }
      if (this.phase === 'paused') {
        this.resumeGame();
        return this.phase;
      }
      if (this.phase === 'ready' || this.phase === 'gameover') {
        this._pausedFromPhase = this.phase;
        this.phase = 'paused';
        this._clearInputs();
        if (this.audio) {
          this.audio.setPaused(true);
          this.audio.playPause(true);
        }
        this._emitPhase();
        this._pushHud(true);
        this.render();
        return 'paused';
      }
      return this.phase;
    }

    resumeGame() {
      if (this.phase === 'paused') {
        if (this._pausedFromPhase !== 'playing' || this.deathReason) {
          this.startGame();
          return;
        }
        this.phase = 'playing';
        this._pausedFromPhase = null;
        this.lastTs = performance.now();
        if (this.audio) {
          this.audio.setPaused(false);
          this.audio.playPause(false);
        }
        this._emitPhase();
        this._pushHud(true);
      } else if (this.phase === 'ready' || this.phase === 'gameover') {
        this.startGame();
      }
    }

    showNotice(text, color = '#F59E0B', duration = 3.0) {
      this.bannerNotice = { text, color, timer: duration, maxTimer: duration };
    }

    /**
     * Left-Click Signature Mechanic:
     * Detaches 1 plush segment from the pet's tail as a glowing timed bomb that shatters
     * destructible walls & knocks back patrolling hazards, while singing the active pet's animal cry!
     */
    dropTailBomb() {
      if (this.phase !== 'playing') return false;
      if (this.bombCooldown > 0) return false;
      this.bombCooldown = 0.24;

      const skin = this.getSkin();
      if (this.audio) this.audio.playPetCry(skin.id);
      this.cryPuffTimer = 0.42;

      if (this.targetLength <= 5) {
        this.popups.push({
          x: this.head.x,
          y: this.head.y - 26,
          text: `${skin.cryText} 先吃点零食长长~`,
          color: '#F59E0B',
          life: 0.95,
          maxLife: 0.95
        });
        return false;
      }

      const tailSeg = this.segments[this.segments.length - 1] || this.head;
      this.targetLength = Math.max(5, this.targetLength - 1);
      if (this.segments.length > this.targetLength) {
        this.segments.length = this.targetLength;
      }

      // Cute detached plush bomb resting right where the tail tip detached!
      this.bombs.push({
        x: tailSeg.x,
        y: tailSeg.y,
        r: 12.5,
        blastR: 78,
        fuse: 1.05,
        maxFuse: 1.05,
        skinId: skin.id,
        coat: skin.coat,
        coatDark: skin.coatDark,
        belly: skin.belly
      });

      if (this.audio) this.audio.playBombDrop();

      // Cute vocal bubble floating from pet's head!
      this.popups.push({
        x: this.head.x,
        y: this.head.y - 26,
        text: `${skin.cryText} 💣`,
        color: skin.coatDark === '#2B292D' ? '#10B981' : skin.coatDark,
        life: 0.85,
        maxLife: 0.85
      });

      this._spawnParticles(tailSeg.x, tailSeg.y, skin.coatLight, 8, 65, 'dot');
      this._pushHud(true);
      return true;
    }

    resize() {
      if (!this.canvas) return;
      const rect = this.canvas.getBoundingClientRect();
      const cssW = Math.max(240, rect.width || WORLD_W);
      const cssH = Math.max(150, rect.height || WORLD_H);
      const dpr = Math.min(2, global.devicePixelRatio || 1);
      const targetW = Math.round(cssW * dpr);
      const targetH = Math.round(cssH * dpr);
      if (this.canvas.width !== targetW || this.canvas.height !== targetH) {
        this.canvas.width = targetW;
        this.canvas.height = targetH;
      }
      const scale = Math.min(cssW / WORLD_W, cssH / WORLD_H);
      this.vp = {
        cssW,
        cssH,
        dpr,
        scale,
        ox: (cssW - WORLD_W * scale) * 0.5,
        oy: (cssH - WORLD_H * scale) * 0.5
      };
      if (this.phase !== 'playing') {
        this.render();
      }
    }

    // Export crisp 128x128 pet headshot PNG for Windows Floating Launcher Orb!
    exportHeadshotDataUrl(size = 128) {
      try {
        const off = document.createElement('canvas');
        off.width = size;
        off.height = size;
        const octx = off.getContext('2d');
        const skin = this.getSkin();

        octx.save();
        octx.beginPath();
        octx.arc(size * 0.5, size * 0.5, size * 0.48, 0, Math.PI * 2);
        octx.fillStyle = skin.orbBg || '#FFF6E8';
        octx.fill();
        octx.clip();

        const grad = octx.createRadialGradient(size * 0.38, size * 0.30, size * 0.05, size * 0.5, size * 0.5, size * 0.52);
        grad.addColorStop(0, 'rgba(255,255,255,0.68)');
        grad.addColorStop(1, 'rgba(255,255,255,0)');
        octx.fillStyle = grad;
        octx.fillRect(0, 0, size, size);

        octx.translate(size * 0.5, size * 0.54);
        const s = size / 56;
        octx.scale(s, s);
        this._drawPetPortraitHead(octx, skin);
        octx.restore();
        return off.toDataURL('image/png');
      } catch (_) {
        return null;
      }
    }

    // =========================================================================
    // Input Binding (Mouse Steering + Left-Click Tail-Bomb + Right-Click/Shift Boost)
    // =========================================================================

    _clientToWorld(clientX, clientY) {
      const rect = this.canvas.getBoundingClientRect();
      const lx = clientX - rect.left;
      const ly = clientY - rect.top;
      return {
        x: clamp((lx - this.vp.ox) / Math.max(0.001, this.vp.scale), 0, WORLD_W),
        y: clamp((ly - this.vp.oy) / Math.max(0.001, this.vp.scale), 0, WORLD_H)
      };
    }

    _bindEvents() {
      if (!this.canvas) return;
      this.canvas.addEventListener('pointermove', (e) => {
        const pt = this._clientToWorld(e.clientX, e.clientY);
        this.mouse.x = pt.x;
        this.mouse.y = pt.y;
        this.mouse.inside = true;
        this.keySteerActive = false;
      });
      this.canvas.addEventListener('pointerdown', (e) => {
        if (this.audio) this.audio.unlock();
        const pt = this._clientToWorld(e.clientX, e.clientY);
        this.mouse.x = pt.x;
        this.mouse.y = pt.y;
        this.mouse.inside = true;
        this.keySteerActive = false;

        if (this.phase === 'ready') {
          this.startGame();
          return;
        }
        if (this.phase === 'playing') {
          if (e.button === 0) {
            // Left-Click -> Detach Tail-Bomb + Species Pet Cry!
            this.dropTailBomb();
          } else if (e.button === 2) {
            // Right-Click Hold -> Sprint Boost!
            if (!this.mouse.rightDown && this.stamina > 0.14 && this.audio) {
              this.audio.playBoostStart();
            }
            this.mouse.rightDown = true;
          }
        }
      });
      global.addEventListener('pointerup', (e) => {
        if (e.button === 2 || e.buttons === 0) {
          this.mouse.rightDown = false;
        }
      });
      this.canvas.addEventListener('pointerleave', () => {
        this.mouse.inside = false;
      });
      this.canvas.addEventListener('contextmenu', (e) => {
        e.preventDefault();
      });

      global.addEventListener('keydown', (e) => {
        if (!this.running) return;
        if (e.ctrlKey || e.metaKey || e.altKey) return;
        const tag = e.target && e.target.tagName;
        const inpType = e.target && e.target.type ? String(e.target.type).toLowerCase() : '';
        if (
          (e.target && e.target.isContentEditable) ||
          tag === 'TEXTAREA' ||
          (tag === 'INPUT' && inpType !== 'range' && inpType !== 'checkbox' && inpType !== 'button')
        ) return;
        if (e.key === 'Shift') {
          if (!this.keys.boost && this.phase === 'playing' && this.stamina > 0.14 && this.audio) {
            this.audio.playBoostStart();
          }
          this.keys.boost = true;
        }
        const k = e.key.toLowerCase();
        if (e.key === 'ArrowUp' || e.key === 'ArrowDown' || e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
          if (this.phase === 'playing') e.preventDefault();
        }
        if (e.key === 'ArrowUp' || k === 'w') { this.keys.up = true; this.keySteerActive = true; }
        if (e.key === 'ArrowDown' || k === 's') { this.keys.down = true; this.keySteerActive = true; }
        if (e.key === 'ArrowLeft' || k === 'a') { this.keys.left = true; this.keySteerActive = true; }
        if (e.key === 'ArrowRight' || k === 'd') { this.keys.right = true; this.keySteerActive = true; }
      });
      global.addEventListener('keyup', (e) => {
        const k = e.key.toLowerCase();
        if (e.key === 'Shift') this.keys.boost = false;
        if (e.key === 'ArrowUp' || k === 'w') this.keys.up = false;
        if (e.key === 'ArrowDown' || k === 's') this.keys.down = false;
        if (e.key === 'ArrowLeft' || k === 'a') this.keys.left = false;
        if (e.key === 'ArrowRight' || k === 'd') this.keys.right = false;
      });
      global.addEventListener('blur', () => {
        this._clearInputs();
      });
      document.addEventListener('visibilitychange', () => {
        if (document.hidden && this.running && this.phase === 'playing') {
          this.togglePause();
        }
      });
      global.addEventListener('resize', () => this.resize());
    }

    // =========================================================================
    // Tactical Map Generation & Entity Spawning
    // =========================================================================

    _initAmbientMotes() {
      this.ambientMotes = [];
      const count = this.sceneId === 'starry' ? 40 : 22;
      for (let i = 0; i < count; i++) {
        this.ambientMotes.push({
          x: Math.random() * WORLD_W,
          y: Math.random() * WORLD_H,
          vx: (Math.random() - 0.3) * 18,
          vy: 8 + Math.random() * 18,
          r: 2 + Math.random() * 4.2,
          phase: Math.random() * Math.PI * 2,
          rot: Math.random() * Math.PI * 2,
          vrot: (Math.random() - 0.5) * 2.2
        });
      }
    }

    _buildTerrainMap(spawnTreasures = true) {
      const diff = this.getDifficulty();
      const layout = SCENE_MAPS[this.sceneId] || SCENE_MAPS.meadow;

      this.wallBlocks = [];
      this.foliageTiles = [];
      this.streamTiles = [];
      this.bouncyPads = [];
      this.patrolHazards = [];
      this.blastMarks = [];

      const treasureSpots = [];
      let steelCounter = 0;

      for (let row = 0; row < layout.length; row++) {
        const line = layout[row];
        for (let col = 0; col < line.length; col++) {
          const ch = line[col];
          const tx = GRID_X0 + col * TILE_SIZE;
          const ty = GRID_Y0 + row * TILE_SIZE;
          const cx = tx + TILE_SIZE * 0.5;
          const cy = ty + TILE_SIZE * 0.5;

          if (ch === 'B' || ch === 'S') {
            // In Easy mode, convert half of solid steel anchors into destructible bricks for extra blasting fun!
            let type = ch === 'S' ? 'steel' : 'brick';
            if (type === 'steel' && diff.id === 'easy') {
              steelCounter += 1;
              if (steelCounter % 2 === 1) type = 'brick';
            }
            this.wallBlocks.push({
              id: `w_${row}_${col}`,
              col, row,
              x: tx + 1,
              y: ty + 1,
              w: TILE_SIZE - 2,
              h: TILE_SIZE - 2,
              cx, cy,
              type,
              hitFlash: 0
            });
          } else if (ch === 'F') {
            this.foliageTiles.push({
              x: tx, y: ty, w: TILE_SIZE, h: TILE_SIZE,
              swayPhase: (row * 0.9 + col * 0.7)
            });
          } else if (ch === '>' || ch === '<' || ch === '^' || ch === 'v') {
            this.streamTiles.push({
              x: tx, y: ty, w: TILE_SIZE, h: TILE_SIZE,
              dirX: ch === '>' ? 1 : (ch === '<' ? -1 : 0),
              dirY: ch === 'v' ? 1 : (ch === '^' ? -1 : 0)
            });
          } else if (ch === 'J') {
            this.bouncyPads.push({
              x: cx, y: cy, r: 17.5,
              squash: 0,
              hue: (row + col) % 2 === 0 ? '#FB7185' : '#38BDF8'
            });
          } else if (ch === 'T') {
            treasureSpots.push({ x: cx, y: cy });
          }
        }
      }

      // Hard mode adds 2 extra destructible brick barricades along upper/lower mid lanes
      if (diff.id === 'hard') {
        const extras = [[4, 9], [8, 9]];
        extras.forEach(([r, c]) => {
          const tx = GRID_X0 + c * TILE_SIZE;
          const ty = GRID_Y0 + r * TILE_SIZE;
          if (!this.wallBlocks.some((w) => w.row === r && w.col === c)) {
            this.wallBlocks.push({
              id: `wh_${r}_${c}`,
              col: c, row: r,
              x: tx + 1, y: ty + 1, w: TILE_SIZE - 2, h: TILE_SIZE - 2,
              cx: tx + TILE_SIZE * 0.5, cy: ty + TILE_SIZE * 0.5,
              type: 'brick',
              hitFlash: 0
            });
          }
        });
      }

      // Spawn Golden Treasure snacks inside designated destructible fort pockets!
      if (spawnTreasures) {
        treasureSpots.forEach((pt) => {
          this._spawnFood(true, pt);
        });
      }

      // Moving Patrol Hazards in Normal (1) & Hard (2) along guaranteed open patrol rails
      const patrolConfigs = [
        { cx: GRID_X0 + 18.5 * TILE_SIZE, cy: GRID_Y0 + 6.5 * TILE_SIZE, span: 152, horizontal: false, speed: 1.25 },
        { cx: GRID_X0 + 8.5 * TILE_SIZE, cy: GRID_Y0 + 6.5 * TILE_SIZE, span: 120, horizontal: false, speed: 1.45 }
      ];
      for (let i = 0; i < diff.movingObstacles && i < patrolConfigs.length; i++) {
        const pc = patrolConfigs[i];
        this.patrolHazards.push({
          id: `pat_${i}`,
          x: pc.cx,
          y: pc.cy,
          cx: pc.cx,
          cy: pc.cy,
          r: 17,
          span: pc.span,
          horizontal: pc.horizontal,
          phase: i * 1.8,
          speed: pc.speed,
          respawnTimer: 0
        });
      }
    }

    _ensureSafeAfterTerrainRebuild() {
      // If user switched scene mid-pause and head now overlaps a wall block, clear that local tile gently
      for (let i = this.wallBlocks.length - 1; i >= 0; i--) {
        const wb = this.wallBlocks[i];
        if (circleIntersectsRect(this.head.x, this.head.y, 40, wb.x, wb.y, wb.w, wb.h)) {
          this.wallBlocks.splice(i, 1);
        }
      }
    }

    _resetWorld(initialPhase = 'playing') {
      const diff = this.getDifficulty();
      this.phase = initialPhase;
      this.score = 0;
      this.targetLength = 12;
      this.maxLength = 12;
      this.catches = 0;
      this.wallsBlasted = 0;
      this.combo = 0;
      this.maxCombo = 0;
      this.comboTimer = 0;
      this.isNewRecord = false;
      this.deathReason = '';
      this.stamina = 1.0;
      this.boosting = false;
      this.invulnTimer = initialPhase === 'playing' ? 1.2 : 0;
      this.bounceCooldown = 0;
      this.bombCooldown = 0;
      this.chompTimer = 0;
      this.cryPuffTimer = 0;
      this.distTraveled = 0;
      this.earLagAngle = 0;
      this.turnVelocity = 0;
      this.screenShake = 0;
      this.freezeFlash = 0;
      this.rainbowFlash = 0;
      this.phaseBonusCooldowns.clear();

      for (const k of Object.keys(this.buffs)) this.buffs[k] = 0;
      if (this.audio) this.audio.setFever(false);

      // Start pet in guaranteed wall-free mid-left corridor facing right
      const startX = GRID_X0 + TILE_SIZE * 5.4;
      const startY = GRID_Y0 + TILE_SIZE * 6.5;
      this.head = { x: startX, y: startY, angle: 0, speed: diff.baseSpeed };
      this.trail = [];
      for (let i = 0; i < 160; i++) {
        this.trail.push({ x: startX - i * 1.8, y: startY });
      }
      this._sampleSegments();

      this.foods = [];
      this.items = [];
      this.bombs = [];
      this.chaseTarget = null;
      this.particles = [];
      this.popups = [];
      this._itemSpawnTimer = 4.0;
      this._goldenTimer = 11.5;
      this._chaseSpawnTimer = 10.0;

      this._buildTerrainMap(true);
      for (let i = 0; i < 6; i++) {
        this._spawnFood(false);
      }
      // Always have 1 power-up/magic item on the map right away so players immediately see & enjoy them!
      this._spawnSpecialItem('buff');
    }

    _pointHitsAnyWall(x, y, pad = 16) {
      for (const wb of this.wallBlocks) {
        if (circleIntersectsRect(x, y, pad, wb.x, wb.y, wb.w, wb.h)) return true;
      }
      return false;
    }

    _findSafePoint(minMargin = 42, avoidHeadDist = 80, wallClear = 24) {
      for (let tries = 0; tries < 90; tries++) {
        const x = ARENA_PAD + minMargin + Math.random() * (WORLD_W - (ARENA_PAD + minMargin) * 2);
        const y = ARENA_PAD + minMargin + Math.random() * (WORLD_H - (ARENA_PAD + minMargin) * 2);
        if (dist(x, y, this.head.x, this.head.y) < avoidHeadDist) continue;
        if (this._pointHitsAnyWall(x, y, wallClear)) continue;
        let blocked = false;
        for (const b of this.bouncyPads) {
          if (dist(x, y, b.x, b.y) < b.r + 28) { blocked = true; break; }
        }
        if (blocked) continue;
        for (const f of this.foods) {
          if (dist(x, y, f.x, f.y) < 32) { blocked = true; break; }
        }
        if (!blocked) return { x, y };
      }
      return { x: GRID_X0 + TILE_SIZE * 6.5, y: GRID_Y0 + TILE_SIZE * 6.5 };
    }

    _spawnFood(golden = false, atPos = null, kind = null) {
      if (this.foods.length >= 40) return;
      const pos = atPos || this._findSafePoint(36, 70);
      const skin = this.getSkin();
      this.foods.push({
        x: pos.x,
        y: pos.y,
        r: golden ? 13.5 : 10.5,
        golden: !!golden,
        rainbow: kind === 'rainbow',
        crumb: kind === 'crumb',
        pts: kind === 'crumb' ? 8 : (golden ? 35 : (kind === 'rainbow' ? 22 : 10)),
        grow: kind === 'crumb' ? 0 : (golden ? 2 : 1),
        snackType: skin.snackType,
        phase: Math.random() * Math.PI * 2,
        life: golden ? (atPos ? 999 : 15.0) : (kind === 'crumb' ? 10.0 : (kind === 'rainbow' ? 12.0 : 999))
      });
    }

    _spawnSpecialItem(forceKind = null, atPos = null) {
      if (this.items.length >= 3) return;
      const pos = atPos || this._findSafePoint(48, 105, 34);
      const isMagic = forceKind === 'magic' ? true : (forceKind === 'buff' ? false : Math.random() < 0.46);
      let pool;
      if (isMagic) {
        pool = Object.keys(MAGIC_META);
        if (this.targetLength < 16) pool = pool.filter((k) => k !== 'shrink');
      } else {
        pool = Object.keys(POWERUP_META);
      }
      const chosenId = pool[Math.floor(Math.random() * pool.length)];
      const meta = isMagic ? MAGIC_META[chosenId] : POWERUP_META[chosenId];
      this.items.push({
        id: meta.id,
        kind: meta.kind,
        icon: meta.icon,
        short: meta.short,
        label: meta.label,
        color: meta.color,
        glow: meta.glow,
        duration: meta.duration,
        x: pos.x,
        y: pos.y,
        r: 20,
        life: 16.0,
        maxLife: 16.0,
        phase: Math.random() * Math.PI * 2
      });
    }

    _spawnChaseTarget() {
      if (this.chaseTarget) return;
      const types = ['butterfly', 'mouse', 'sprite'];
      const weights = [0.46, 0.34, 0.20];
      let r = Math.random();
      let tid = 'butterfly';
      for (let i = 0; i < types.length; i++) {
        r -= weights[i];
        if (r <= 0) { tid = types[i]; break; }
      }
      const meta = CHASE_META[tid];
      const pos = this._findSafePoint(54, 190);
      this.chaseTarget = {
        id: meta.id,
        icon: meta.icon,
        label: meta.label,
        pts: meta.pts,
        speed: meta.speed * this.getDifficulty().chaseSpeedScale,
        r: meta.radius,
        x: pos.x,
        y: pos.y,
        angle: Math.random() * Math.PI * 2,
        life: meta.life,
        maxLife: meta.life,
        color: meta.color,
        wingPhase: 0,
        stunTimer: 0,
        crumbTimer: 0.55
      };
      if (this.audio && this.phase === 'playing') this.audio.playChaseSpawn();
      this._spawnParticles(pos.x, pos.y, meta.color, 14, 95);
      this.showNotice(`${meta.icon} ${meta.label} 出现啦！快追捕它！`, meta.color, 2.8);
    }

    // =========================================================================
    // Frame Update, Physics, Bomb Detonation & AI
    // =========================================================================

    update(dt) {
      this.time += dt;

      if (this.phase !== 'paused') {
        this._updateAmbientMotes(dt);
        this._updateParticles(dt);
      }

      if (this.phase === 'paused' || this.phase === 'gameover') {
        if (this.screenShake > 0) this.screenShake = Math.max(0, this.screenShake - dt * 28);
        return;
      }

      // Ready title-screen playful patrol loop in open safe left corridor
      if (this.phase === 'ready') {
        const t = this.time * 0.92;
        const cx = GRID_X0 + TILE_SIZE * 5.8;
        const cy = GRID_Y0 + TILE_SIZE * 6.5;
        const tx = cx + Math.cos(t) * 108;
        const ty = cy + Math.sin(t * 2) * 32;
        const desired = Math.atan2(ty - this.head.y, tx - this.head.x);
        const diffAng = wrapAngle(desired - this.head.angle);
        this.turnVelocity = clamp(diffAng * 5.2, -5.2, 5.2);
        this.head.angle = wrapAngle(this.head.angle + this.turnVelocity * dt);
        this.earLagAngle = lerp(this.earLagAngle, clamp(-this.turnVelocity * 0.14, -0.45, 0.45), Math.min(1, dt * 8));
        const spd = 122;
        this.head.x += Math.cos(this.head.angle) * spd * dt;
        this.head.y += Math.sin(this.head.angle) * spd * dt;
        this.distTraveled += spd * dt;
        this._recordTrailAndSample();
        this._updateBlink(dt);
        return;
      }

      // === ACTIVE PLAYING PHASE ===
      const diff = this.getDifficulty();

      if (this.screenShake > 0) this.screenShake = Math.max(0, this.screenShake - dt * 26);
      if (this.invulnTimer > 0) this.invulnTimer = Math.max(0, this.invulnTimer - dt);
      if (this.bounceCooldown > 0) this.bounceCooldown = Math.max(0, this.bounceCooldown - dt);
      if (this.bombCooldown > 0) this.bombCooldown = Math.max(0, this.bombCooldown - dt);
      if (this.chompTimer > 0) this.chompTimer = Math.max(0, this.chompTimer - dt);
      if (this.cryPuffTimer > 0) this.cryPuffTimer = Math.max(0, this.cryPuffTimer - dt);
      if (this.freezeFlash > 0) this.freezeFlash = Math.max(0, this.freezeFlash - dt * 1.4);
      if (this.rainbowFlash > 0) this.rainbowFlash = Math.max(0, this.rainbowFlash - dt * 1.4);
      if (this.bannerNotice) {
        this.bannerNotice.timer -= dt;
        if (this.bannerNotice.timer <= 0) this.bannerNotice = null;
      }

      for (const [k, v] of this.phaseBonusCooldowns.entries()) {
        if (v - dt <= 0) this.phaseBonusCooldowns.delete(k);
        else this.phaseBonusCooldowns.set(k, v - dt);
      }

      // Decay hit flashes & ground blast marks
      for (const wb of this.wallBlocks) {
        if (wb.hitFlash > 0) wb.hitFlash = Math.max(0, wb.hitFlash - dt * 4);
      }
      for (let i = this.blastMarks.length - 1; i >= 0; i--) {
        this.blastMarks[i].life -= dt;
        if (this.blastMarks[i].life <= 0) this.blastMarks.splice(i, 1);
      }

      // Combo decay
      if (this.combo > 0) {
        this.comboTimer -= dt;
        if (this.comboTimer <= 0) {
          this.combo = 0;
          this.comboTimer = 0;
        }
      }

      // Active buff timers
      const prevFever = this.buffs.rainbow > 0 || this.combo >= 4;
      for (const k of Object.keys(this.buffs)) {
        if (this.buffs[k] > 0) this.buffs[k] = Math.max(0, this.buffs[k] - dt);
      }
      const nowFever = this.buffs.rainbow > 0 || this.combo >= 4;
      if (this.audio && prevFever !== nowFever) this.audio.setFever(nowFever);

      // Steering calculation (Mouse 360° analog or Keyboard)
      let desiredAngle = this.head.angle;
      if (this.keySteerActive) {
        const kx = (this.keys.right ? 1 : 0) - (this.keys.left ? 1 : 0);
        const ky = (this.keys.down ? 1 : 0) - (this.keys.up ? 1 : 0);
        if (kx !== 0 || ky !== 0) desiredAngle = Math.atan2(ky, kx);
      } else {
        const dx = this.mouse.x - this.head.x;
        const dy = this.mouse.y - this.head.y;
        if (dx * dx + dy * dy > 30) desiredAngle = Math.atan2(dy, dx);
      }

      // Sprint Boost (Right-Click Hold or Shift)
      const wantBoost = this.mouse.rightDown || this.keys.boost;
      const freeBoost = this.buffs.speed > 0 || this.buffs.rainbow > 0;
      if (wantBoost && (freeBoost || this.stamina > 0.06)) {
        this.boosting = true;
        if (!freeBoost) this.stamina = Math.max(0, this.stamina - dt * 0.42);
      } else {
        this.boosting = false;
        this.stamina = Math.min(1.0, this.stamina + dt * 0.25);
      }

      // Speed stream terrain check!
      let onStreamBoost = false;
      for (const st of this.streamTiles) {
        if (this.head.x >= st.x && this.head.x <= st.x + st.w && this.head.y >= st.y && this.head.y <= st.y + st.h) {
          onStreamBoost = true;
          this.head.x += st.dirX * 36 * dt;
          this.head.y += st.dirY * 36 * dt;
          if (Math.random() < dt * 14) {
            this._spawnParticles(this.head.x, this.head.y, '#BAE6FD', 1, 35, 'dot');
          }
          break;
        }
      }

      const lenBonus = Math.min(30, Math.max(0, (this.targetLength - 12) * 0.55));
      let spd = (this.boosting ? diff.boostSpeed : diff.baseSpeed) + lenBonus;
      if (this.buffs.speed > 0) spd *= 1.32;
      if (this.buffs.rainbow > 0) spd *= 1.12;
      if (onStreamBoost) spd *= 1.18;
      this.head.speed = lerp(this.head.speed, spd, Math.min(1, dt * 10));

      const turnCap = diff.turnRate * (this.buffs.speed > 0 ? 1.15 : 1.0);
      const angDiff = wrapAngle(desiredAngle - this.head.angle);
      const maxStep = turnCap * dt;
      const appliedTurn = clamp(angDiff, -maxStep, maxStep);
      this.turnVelocity = appliedTurn / Math.max(0.001, dt);
      this.head.angle = wrapAngle(this.head.angle + appliedTurn);
      this.earLagAngle = lerp(this.earLagAngle, clamp(-this.turnVelocity * 0.11, -0.52, 0.52), Math.min(1, dt * 9));

      // Advance head
      this.head.x += Math.cos(this.head.angle) * this.head.speed * dt;
      this.head.y += Math.sin(this.head.angle) * this.head.speed * dt;
      this.distTraveled += this.head.speed * dt;

      // Trail particles during Boost / Rainbow / Ghost
      if ((this.boosting || this.buffs.rainbow > 0 || this.buffs.ghost > 0) && Math.random() < dt * 26) {
        const tailSeg = this.segments[this.segments.length - 1] || this.head;
        const col = this.buffs.rainbow > 0
          ? `hsl(${(this.time * 260) % 360}, 92%, 68%)`
          : (this.buffs.ghost > 0 ? '#C084FC' : (this.buffs.speed > 0 ? '#38BDF8' : '#FFFDF5'));
        this.particles.push({
          x: tailSeg.x + (Math.random() - 0.5) * 9,
          y: tailSeg.y + (Math.random() - 0.5) * 9,
          vx: (Math.random() - 0.5) * 32,
          vy: (Math.random() - 0.5) * 32,
          r: 3.0 + Math.random() * 3.5,
          color: col,
          life: 0.42,
          maxLife: 0.42,
          shape: this.buffs.rainbow > 0 ? 'star' : 'dot'
        });
      }

      // Arena outer boundary check
      const minX = ARENA_PAD + 17;
      const maxX = WORLD_W - ARENA_PAD - 17;
      const minY = ARENA_PAD + 17;
      const maxY = WORLD_H - ARENA_PAD - 17;
      const hitOuter = this.head.x < minX || this.head.x > maxX || this.head.y < minY || this.head.y > maxY;
      if (hitOuter) {
        if (diff.softWalls || this.buffs.ghost > 0 || this.invulnTimer > 0) {
          if (this.head.x < minX) { this.head.x = minX; this.head.angle = Math.atan2(Math.sin(this.head.angle), Math.abs(Math.cos(this.head.angle)) + 0.16); }
          if (this.head.x > maxX) { this.head.x = maxX; this.head.angle = Math.atan2(Math.sin(this.head.angle), -Math.abs(Math.cos(this.head.angle)) - 0.16); }
          if (this.head.y < minY) { this.head.y = minY; this.head.angle = Math.atan2(Math.abs(Math.sin(this.head.angle)) + 0.16, Math.cos(this.head.angle)); }
          if (this.head.y > maxY) { this.head.y = maxY; this.head.angle = Math.atan2(-Math.abs(Math.sin(this.head.angle)) - 0.16, Math.cos(this.head.angle)); }
        } else if (this.buffs.shield > 0) {
          this._consumeShield('护盾弹开围栏!', true);
          this.head.x = clamp(this.head.x, minX + 4, maxX - 4);
          this.head.y = clamp(this.head.y, minY + 4, maxY - 4);
          this.head.angle = Math.atan2(WORLD_H * 0.5 - this.head.y, WORLD_W * 0.5 - this.head.x);
        } else {
          this._triggerGameOver('哎呀，撞到小院围栏啦~');
          return;
        }
      }

      this._recordTrailAndSample();
      this._updateBlink(dt);

      // Update player-dropped Tail-Bombs!
      this._updateBombs(dt);

      // Update bouncy jelly pads
      for (const b of this.bouncyPads) {
        if (b.squash > 0) b.squash = Math.max(0, b.squash - dt * 4.5);
        const d = dist(this.head.x, this.head.y, b.x, b.y);
        if (d < b.r + 16 && this.bounceCooldown <= 0) {
          const pushAng = Math.atan2(this.head.y - b.y, this.head.x - b.x);
          this.head.angle = pushAng;
          this.head.x = b.x + Math.cos(pushAng) * (b.r + 19);
          this.head.y = b.y + Math.sin(pushAng) * (b.r + 19);
          b.squash = 1.0;
          this.bounceCooldown = 0.35;
          this.stamina = Math.min(1.0, this.stamina + 0.35);
          this._addScore(15, b.x, b.y - 16, '弹弹乐', '#FB7185');
          this._spawnParticles(b.x, b.y, b.hue, 12, 110);
          if (this.audio) this.audio.playBounce();
        }
      }

      // Check Battle-City Tile Wall collisions (forgiving 13.5px head core radius!)
      for (const wb of this.wallBlocks) {
        if (circleIntersectsRect(this.head.x, this.head.y, 13.5, wb.x, wb.y, wb.w, wb.h)) {
          if (this.buffs.ghost > 0) {
            if (!this.phaseBonusCooldowns.has(wb.id)) {
              this.phaseBonusCooldowns.set(wb.id, 1.8);
              this._addScore(25, this.head.x, this.head.y - 22, '👻 穿墙特技!', '#C084FC');
              this._spawnParticles(this.head.x, this.head.y, '#C084FC', 10, 85);
            }
          } else if (this.invulnTimer > 0) {
            // brief post-shield grace
          } else if (this.buffs.shield > 0) {
            const away = Math.atan2(this.head.y - wb.cy, this.head.x - wb.cx);
            this.head.angle = away;
            this.head.x = clamp(wb.cx + Math.cos(away) * (TILE_SIZE * 0.72 + 12), minX + 4, maxX - 4);
            this.head.y = clamp(wb.cy + Math.sin(away) * (TILE_SIZE * 0.72 + 12), minY + 4, maxY - 4);
            this._consumeShield('护盾弹开墙体!', true);
          } else {
            this._triggerGameOver(wb.type === 'brick' ? '嗷呜，撞到砖墙啦（按左键可炸碎它哦~）' : '嗷呜，撞到坚固石柱啦~');
            return;
          }
        }
      }

      // Update & collide moving patrol hazards
      const isFrozen = this.buffs.freeze > 0;
      for (const pat of this.patrolHazards) {
        if (pat.respawnTimer > 0) {
          pat.respawnTimer = Math.max(0, pat.respawnTimer - dt);
          continue;
        }
        if (!isFrozen) {
          pat.phase += dt * pat.speed;
          if (pat.horizontal) pat.x = pat.cx + Math.sin(pat.phase) * pat.span * 0.5;
          else pat.y = pat.cy + Math.sin(pat.phase) * pat.span * 0.5;
        }
        if (dist(this.head.x, this.head.y, pat.x, pat.y) < pat.r + 13.5) {
          if (this.buffs.ghost > 0) {
            if (!this.phaseBonusCooldowns.has(pat.id)) {
              this.phaseBonusCooldowns.set(pat.id, 1.8);
              this._addScore(30, this.head.x, this.head.y - 22, '👻 穿障特技!', '#C084FC');
            }
          } else if (this.invulnTimer > 0) {
            // grace
          } else if (this.buffs.shield > 0) {
            const away = Math.atan2(this.head.y - pat.y, this.head.x - pat.x);
            this.head.angle = away;
            this._consumeShield('护盾弹开巡逻障!', true);
          } else {
            this._triggerGameOver('哎呀，被巡逻障碍撞到啦~');
            return;
          }
        }
      }

      // Self-body collision (forgiving skip of neck segments 0..11)
      if (diff.selfHitLethal && this.buffs.ghost <= 0 && this.invulnTimer <= 0 && this.segments.length > 14) {
        for (let i = 12; i < this.segments.length; i++) {
          const seg = this.segments[i];
          if (dist(this.head.x, this.head.y, seg.x, seg.y) < 14.5) {
            if (this.buffs.shield > 0) {
              this._consumeShield('护盾防咬尾巴!', false);
              break;
            } else {
              this._triggerGameOver('哎呀，不小心咬到自己尾巴啦~');
              return;
            }
          }
        }
      }

      // Foods & magnet pull
      const magnetRadius = this.buffs.magnet > 0 ? 205 : (diff.id === 'easy' ? 54 : 38);
      for (let i = this.foods.length - 1; i >= 0; i--) {
        const f = this.foods[i];
        f.phase += dt * 4.2;
        if (f.life < 900) {
          f.life -= dt;
          if (f.life <= 0) {
            this.foods.splice(i, 1);
            continue;
          }
        }
        const d = dist(this.head.x, this.head.y, f.x, f.y);
        if (d < magnetRadius && d > 1) {
          const pull = (this.buffs.magnet > 0 ? 390 : 125) * (1 - d / magnetRadius);
          f.x += ((this.head.x - f.x) / d) * pull * dt;
          f.y += ((this.head.y - f.y) / d) * pull * dt;
        }
        if (d < 21 + f.r * 0.65) {
          this._eatFood(f);
          this.foods.splice(i, 1);
        }
      }

      const regularCount = this.foods.filter((f) => !f.golden && !f.crumb && !f.rainbow).length;
      if (regularCount < 6) this._spawnFood(false);

      this._goldenTimer -= dt;
      if (this._goldenTimer <= 0) {
        this._goldenTimer = 12.0 + Math.random() * 5.0;
        if (this.foods.filter((f) => f.golden).length < 2) this._spawnFood(true);
      }

      // Power-ups & Magic Items
      this._itemSpawnTimer -= dt;
      if (this._itemSpawnTimer <= 0) {
        this._itemSpawnTimer = 6.8 + Math.random() * 4.2;
        this._spawnSpecialItem();
      }
      for (let i = this.items.length - 1; i >= 0; i--) {
        const it = this.items[i];
        it.phase += dt * 3.6;
        it.life -= dt;
        if (it.life <= 0) {
          this.items.splice(i, 1);
          continue;
        }
        if (dist(this.head.x, this.head.y, it.x, it.y) < 21 + it.r) {
          this._collectItem(it);
          this.items.splice(i, 1);
        }
      }

      // Chase target AI
      if (!this.chaseTarget) {
        this._chaseSpawnTimer -= dt;
        if (this._chaseSpawnTimer <= 0) {
          this._chaseSpawnTimer = 13.5 + Math.random() * 7.0;
          this._spawnChaseTarget();
        }
      } else {
        this._updateChaseTarget(dt, isFrozen);
      }

      if (this.time - this._lastHudPush > 0.1) this._pushHud(false);
    }

    _updateBombs(dt) {
      for (let i = this.bombs.length - 1; i >= 0; i--) {
        const b = this.bombs[i];
        b.fuse -= dt;
        // Occasional fuse spark particle
        if (Math.random() < dt * 26) {
          this.particles.push({
            x: b.x + 2,
            y: b.y - b.r - 4,
            vx: (Math.random() - 0.5) * 65,
            vy: -30 - Math.random() * 55,
            r: 2.2 + Math.random() * 2.0,
            color: Math.random() < 0.5 ? '#FEF08A' : '#FB923C',
            life: 0.24,
            maxLife: 0.24,
            shape: 'dot'
          });
        }
        if (b.fuse <= 0) {
          this._detonateBomb(b);
          this.bombs.splice(i, 1);
        }
      }
    }

    _detonateBomb(bomb) {
      const scene = this.getScene();
      this.screenShake = Math.max(this.screenShake, 9.5);

      // Visual blast wave & fading scorch ring
      this.blastMarks.push({
        x: bomb.x,
        y: bomb.y,
        r: bomb.blastR,
        life: 0.55,
        maxLife: 0.55
      });
      if (this.blastMarks.length > 20) {
        this.blastMarks.splice(0, this.blastMarks.length - 20);
      }

      this._spawnParticles(bomb.x, bomb.y, '#FDE047', 18, 175, 'star');
      this._spawnParticles(bomb.x, bomb.y, '#FB923C', 16, 150, 'dot');
      this._spawnParticles(bomb.x, bomb.y, bomb.coat, 10, 120, 'dot');

      // 1. Blast destructible wall blocks inside radius!
      let shattered = 0;
      let hitSteel = false;
      for (let i = this.wallBlocks.length - 1; i >= 0; i--) {
        const wb = this.wallBlocks[i];
        if (circleIntersectsRect(bomb.x, bomb.y, bomb.blastR, wb.x, wb.y, wb.w, wb.h)) {
          if (wb.type === 'brick') {
            shattered += 1;
            this.wallsBlasted += 1;
            // Launch themed flying brick/crystal/wafer debris!
            for (let k = 0; k < 7; k++) {
              const a = Math.random() * Math.PI * 2;
              const sp = 70 + Math.random() * 145;
              this.particles.push({
                x: wb.cx + (Math.random() - 0.5) * 18,
                y: wb.cy + (Math.random() - 0.5) * 18,
                vx: Math.cos(a) * sp,
                vy: Math.sin(a) * sp,
                r: 4.5 + Math.random() * 3.5,
                color: k % 2 === 0 ? scene.brickMain : scene.brickMortar,
                life: 0.55 + Math.random() * 0.28,
                maxLife: 0.80,
                shape: 'brick'
              });
            }
            // 38% chance shattered brick pops out a sparkling bonus crumb!
            if (Math.random() < 0.38) {
              this._spawnFood(false, { x: wb.cx, y: wb.cy }, 'crumb');
            }
            this.wallBlocks.splice(i, 1);
          } else {
            wb.hitFlash = 1.0;
            hitSteel = true;
          }
        }
      }

      if (shattered > 0) {
        this._addScore(shattered * 20, bomb.x, bomb.y - 20, `💥 炸碎×${shattered}`, '#F97316');
      } else if (hitSteel) {
        this.popups.push({
          x: bomb.x, y: bomb.y - 18,
          text: '叮! 坚固石柱',
          color: '#94A3B8',
          life: 0.75,
          maxLife: 0.75
        });
        if (this.audio) this.audio.playSteelClink();
      }

      // 2. Blast patrolling hazards temporarily out of commission!
      for (const pat of this.patrolHazards) {
        if (pat.respawnTimer <= 0 && dist(bomb.x, bomb.y, pat.x, pat.y) < bomb.blastR + pat.r) {
          pat.respawnTimer = 7.0;
          this._addScore(50, pat.x, pat.y - 18, '💥 击飞巡逻障!', '#F59E0B');
          this._spawnParticles(pat.x, pat.y, '#FDE047', 16, 150, 'star');
        }
      }

      // 3. Stun fleeing chase target if caught in blast wave!
      if (this.chaseTarget && dist(bomb.x, bomb.y, this.chaseTarget.x, this.chaseTarget.y) < bomb.blastR + this.chaseTarget.r + 12) {
        this.chaseTarget.stunTimer = 1.8;
        this.popups.push({
          x: this.chaseTarget.x, y: this.chaseTarget.y - 20,
          text: '💫 震晕猎物!',
          color: '#38BDF8',
          life: 0.9,
          maxLife: 0.9
        });
      }

      if (this.audio) this.audio.playBombExplode(shattered);
      this._pushHud(true);
    }

    _updateChaseTarget(dt, isFrozen) {
      const ct = this.chaseTarget;
      if (!ct) return;
      if (ct.stunTimer > 0) ct.stunTimer = Math.max(0, ct.stunTimer - dt);
      const immobile = isFrozen || ct.stunTimer > 0;
      ct.wingPhase += dt * (immobile ? 2.0 : 16);

      if (!immobile) {
        ct.life -= dt;
        if (ct.life <= 0) {
          this._spawnParticles(ct.x, ct.y, ct.color, 10, 65);
          this.chaseTarget = null;
          return;
        }

        let vx = Math.cos(ct.angle) * 0.9;
        let vy = Math.sin(ct.angle) * 0.9;

        const dHead = dist(ct.x, ct.y, this.head.x, this.head.y);
        if (dHead < 250 && dHead > 1) {
          const fleeWeight = (250 - dHead) / 92;
          vx += ((ct.x - this.head.x) / dHead) * fleeWeight * 1.9;
          vy += ((ct.y - this.head.y) / dHead) * fleeWeight * 1.9;
        }

        const weave = Math.sin(this.time * 4.5 + ct.wingPhase * 0.08) * 0.52;
        vx += -Math.sin(ct.angle) * weave;
        vy += Math.cos(ct.angle) * weave;

        // Avoid wall tiles smoothly
        for (const wb of this.wallBlocks) {
          const dw = dist(ct.x, ct.y, wb.cx, wb.cy);
          if (dw < TILE_SIZE * 1.5 && dw > 1) {
            const w = (TILE_SIZE * 1.5 - dw) / 22;
            vx += ((ct.x - wb.cx) / dw) * w * 1.25;
            vy += ((ct.y - wb.cy) / dw) * w * 1.25;
          }
        }

        const wallM = ARENA_PAD + 56;
        if (ct.x < wallM) vx += (wallM - ct.x) * 0.09;
        if (ct.x > WORLD_W - wallM) vx -= (ct.x - (WORLD_W - wallM)) * 0.09;
        if (ct.y < wallM) vy += (wallM - ct.y) * 0.09;
        if (ct.y > WORLD_H - wallM) vy -= (ct.y - (WORLD_H - wallM)) * 0.09;

        const desired = Math.atan2(vy, vx);
        const turn = clamp(wrapAngle(desired - ct.angle), -6.2 * dt, 6.2 * dt);
        ct.angle = wrapAngle(ct.angle + turn);

        const rush = dHead < 160 ? 1.22 : 1.0;
        const nx = clamp(ct.x + Math.cos(ct.angle) * ct.speed * rush * dt, ARENA_PAD + 24, WORLD_W - ARENA_PAD - 24);
        const ny = clamp(ct.y + Math.sin(ct.angle) * ct.speed * rush * dt, ARENA_PAD + 24, WORLD_H - ARENA_PAD - 24);
        if (!this._pointHitsAnyWall(nx, ny, ct.r * 0.85)) {
          ct.x = nx;
          ct.y = ny;
        } else {
          ct.angle = wrapAngle(ct.angle + Math.PI * 0.65);
        }

        if (ct.id === 'mouse') {
          ct.crumbTimer -= dt;
          if (ct.crumbTimer <= 0 && this.foods.length < 18) {
            ct.crumbTimer = 0.78;
            this._spawnFood(false, { x: ct.x, y: ct.y }, 'crumb');
          }
        }
      }

      if (dist(this.head.x, this.head.y, ct.x, ct.y) < 22 + ct.r) {
        this.catches += 1;
        this.chompTimer = 0.42;
        this.combo = Math.min(8, this.combo + 2);
        this.maxCombo = Math.max(this.maxCombo, this.combo);
        this.comboTimer = 4.6;
        this.targetLength += 2;
        this.maxLength = Math.max(this.maxLength, this.targetLength);
        this.stamina = 1.0;

        this._addScore(ct.pts, ct.x, ct.y - 16, `${ct.icon} 抓到啦!`, ct.color);
        this._spawnParticles(ct.x, ct.y, ct.color, 26, 175, 'star');
        this._spawnParticles(ct.x, ct.y, '#FDE047', 14, 130, 'dot');
        if (this.audio) this.audio.playChaseCatch();

        if (ct.id === 'butterfly') {
          this._spawnSpecialItem('buff', { x: ct.x, y: ct.y });
        } else if (ct.id === 'sprite') {
          for (let k = 0; k < 4; k++) {
            this._spawnFood(false, null, 'rainbow');
          }
          this._spawnSpecialItem('magic', { x: ct.x, y: ct.y });
        }

        this.chaseTarget = null;
        this._pushHud(true);
      }
    }

    _eatFood(f) {
      this.chompTimer = 0.28;
      this.combo = Math.min(8, this.combo + 1);
      this.maxCombo = Math.max(this.maxCombo, this.combo);
      this.comboTimer = this.buffs.rainbow > 0 ? 5.2 : 3.8;
      this.targetLength += f.grow;
      this.maxLength = Math.max(this.maxLength, this.targetLength);
      this.stamina = Math.min(1.0, this.stamina + (f.golden ? 0.45 : 0.16));

      const comboLabel = this.combo >= 3 ? ` ×${this.combo}` : '';
      const col = f.golden ? '#F59E0B' : (f.rainbow ? '#EC4899' : '#10B981');
      this._addScore(f.pts, f.x, f.y - 12, f.golden ? `🌟 宝藏盛宴${comboLabel}` : (comboLabel ? `连击${comboLabel}` : null), col);
      this._spawnParticles(f.x, f.y, col, f.golden ? 18 : 9, f.golden ? 125 : 75, f.golden ? 'star' : 'dot');

      if (this.audio) {
        if (f.golden) this.audio.playGoldenEat();
        else this.audio.playEat(this.combo);
      }
      this._pushHud(true);
    }

    _collectItem(it) {
      const diff = this.getDifficulty();
      this.chompTimer = 0.34;
      this.stamina = 1.0;

      if (it.kind === 'buff') {
        const dur = it.duration * diff.buffScale;
        this.buffs[it.id] = Math.max(this.buffs[it.id], dur);
        this.showNotice(`${it.icon} ${it.label} 已激活！`, it.color, 2.4);
        this._addScore(20, it.x, it.y - 18, `${it.label}`, it.color);
        this._spawnParticles(it.x, it.y, it.color, 20, 140, 'star');
        if (this.audio) this.audio.playPowerup(it.id);
      } else {
        if (it.id === 'ghost') {
          this.buffs.ghost = Math.max(this.buffs.ghost, it.duration * diff.buffScale);
          this.showNotice('👻 幽灵斗篷：可自由穿过所有墙体与身体！', it.color, 3.0);
        } else if (it.id === 'freeze') {
          this.buffs.freeze = Math.max(this.buffs.freeze, it.duration * diff.buffScale);
          this.freezeFlash = 1.0;
          this.showNotice('❄️ 时光冰晶：冻结巡逻障碍与逃跑猎物！', it.color, 3.0);
        } else if (it.id === 'rainbow') {
          this.buffs.rainbow = Math.max(this.buffs.rainbow, it.duration * diff.buffScale);
          this.rainbowFlash = 1.0;
          if (this.audio) this.audio.setFever(true);
          for (let k = 0; k < 8; k++) this._spawnFood(false, null, 'rainbow');
          this.showNotice('🌈 彩虹魔棒：天降彩虹糖果盛宴！', it.color, 3.0);
        } else if (it.id === 'shrink') {
          const trimCount = Math.max(0, Math.min(Math.floor(this.targetLength * 0.35), this.targetLength - 7));
          if (trimCount > 0) {
            const dropStart = Math.max(7, this.segments.length - trimCount);
            for (let s = dropStart; s < this.segments.length; s += 2) {
              const seg = this.segments[s];
              if (seg) this._spawnFood(false, { x: seg.x, y: seg.y }, 'rainbow');
            }
            this.targetLength = Math.max(7, this.targetLength - trimCount);
          }
          this.showNotice('🧪 瘦身药水：尾巴化作彩虹星糖！', it.color, 2.8);
        }
        this._addScore(30, it.x, it.y - 18, `${it.label}`, it.color);
        this._spawnParticles(it.x, it.y, it.color, 26, 165, 'star');
        if (this.audio) this.audio.playMagic(it.id);
      }
      this._pushHud(true);
    }

    _addScore(basePts, x, y, prefixText = null, color = '#10B981') {
      const diff = this.getDifficulty();
      const comboMult = 1 + Math.min(4, Math.floor(this.combo / 2)) * 0.25;
      const doubleMult = this.buffs.double > 0 ? 2 : 1;
      const rainbowMult = this.buffs.rainbow > 0 ? 1.5 : 1;
      const gained = Math.max(1, Math.round(basePts * diff.scoreMult * comboMult * doubleMult * rainbowMult));
      this.score += gained;

      const label = prefixText ? `${prefixText} +${gained}` : `+${gained}`;
      this.popups.push({ x, y, text: label, color, life: 0.95, maxLife: 0.95 });
      if (this.popups.length > 40) {
        this.popups.splice(0, this.popups.length - 40);
      }

      const prevBest = this.getBestScore();
      if (this.score > prevBest) {
        this.isNewRecord = true;
        this.highScores[this.difficultyId] = {
          score: this.score,
          length: this.maxLength,
          catches: this.catches
        };
      }
    }

    _consumeShield(msg, shake) {
      this.buffs.shield = 0;
      this.invulnTimer = 1.5;
      if (shake) this.screenShake = 8;
      this._spawnParticles(this.head.x, this.head.y, '#34D399', 24, 160, 'star');
      this.showNotice(`🛡️ ${msg}`, '#10B981', 2.2);
      if (this.audio) this.audio.playShieldBreak();
      this._pushHud(true);
    }

    _triggerGameOver(reason) {
      this.phase = 'gameover';
      this.deathReason = reason;
      this.mouse.rightDown = false;
      this.screenShake = 13;
      this._spawnParticles(this.head.x, this.head.y, '#FBBF24', 22, 160, 'star');
      this._spawnParticles(this.head.x, this.head.y, '#FB7185', 14, 120, 'dot');
      if (this.audio) {
        this.audio.setFever(false);
        this.audio.playBonk();
      }
      const prevRec = this.highScores[this.difficultyId];
      if (!prevRec || this.score >= prevRec.score) {
        this.highScores[this.difficultyId] = {
          score: Math.max(this.score, prevRec ? prevRec.score : 0),
          length: Math.max(this.maxLength, prevRec ? (prevRec.length || 0) : 0),
          catches: Math.max(this.catches, prevRec ? (prevRec.catches || 0) : 0)
        };
        this._onRecordCallbacks.forEach((fn) => {
          try { fn(Object.assign({}, this.highScores)); } catch (_) {}
        });
      }
      this._emitPhase();
      this._pushHud(true);
      this.render();
    }

    _recordTrailAndSample() {
      const first = this.trail[0];
      if (!first || dist(first.x, first.y, this.head.x, this.head.y) >= 1.8) {
        this.trail.unshift({ x: this.head.x, y: this.head.y });
      }
      const maxPoints = Math.max(180, Math.ceil((this.targetLength + 5) * this.segSpacing / 1.6));
      if (this.trail.length > maxPoints) this.trail.length = maxPoints;
      this._sampleSegments();
    }

    _sampleSegments() {
      const segs = [{ x: this.head.x, y: this.head.y, angle: this.head.angle }];
      let accum = 0;
      let targetDist = this.segSpacing;
      for (let i = 1; i < this.trail.length && segs.length < this.targetLength; i++) {
        const p0 = this.trail[i - 1];
        const p1 = this.trail[i];
        const d = dist(p0.x, p0.y, p1.x, p1.y);
        if (d < 0.001) continue;
        while (accum + d >= targetDist && segs.length < this.targetLength) {
          const t = (targetDist - accum) / d;
          const sx = lerp(p0.x, p1.x, t);
          const sy = lerp(p0.y, p1.y, t);
          const prev = segs[segs.length - 1];
          const ang = Math.atan2(prev.y - sy, prev.x - sx);
          segs.push({ x: sx, y: sy, angle: ang });
          targetDist += this.segSpacing;
        }
        accum += d;
      }
      while (segs.length < this.targetLength) {
        const last = segs[segs.length - 1];
        segs.push({
          x: last.x - Math.cos(last.angle) * this.segSpacing,
          y: last.y - Math.sin(last.angle) * this.segSpacing,
          angle: last.angle
        });
      }
      this.segments = segs;
    }

    _updateBlink(dt) {
      this.blinkTimer -= dt;
      if (this.blinkTimer <= 0) {
        this.blinkProgress += dt * 11;
        if (this.blinkProgress >= Math.PI) {
          this.blinkProgress = 0;
          this.blinkTimer = 2.4 + Math.random() * 2.8;
        }
      }
    }

    _updateAmbientMotes(dt) {
      for (const m of this.ambientMotes) {
        m.phase += dt * 2.1;
        m.rot += m.vrot * dt;
        if (this.sceneId === 'starry') {
          m.x += m.vx * 0.14 * dt;
          m.y += m.vy * 0.10 * dt;
        } else if (this.sceneId === 'candy') {
          m.x += Math.sin(m.phase) * 14 * dt;
          m.y -= m.vy * 0.55 * dt;
        } else {
          m.x += (m.vx + Math.sin(m.phase) * 16) * dt;
          m.y += m.vy * dt;
        }
        if (m.x < -12) m.x = WORLD_W + 12;
        if (m.x > WORLD_W + 12) m.x = -12;
        if (m.y > WORLD_H + 12) m.y = -12;
        if (m.y < -12) m.y = WORLD_H + 12;
      }
    }

    _spawnParticles(x, y, color, count = 12, speed = 100, shape = 'dot') {
      for (let i = 0; i < count; i++) {
        const a = Math.random() * Math.PI * 2;
        const sp = speed * (0.35 + Math.random() * 0.75);
        this.particles.push({
          x, y,
          vx: Math.cos(a) * sp,
          vy: Math.sin(a) * sp,
          r: 2.8 + Math.random() * 4.0,
          color,
          life: 0.45 + Math.random() * 0.35,
          maxLife: 0.75,
          shape
        });
      }
      if (this.particles.length > 260) {
        this.particles.splice(0, this.particles.length - 260);
      }
    }

    _updateParticles(dt) {
      for (let i = this.particles.length - 1; i >= 0; i--) {
        const p = this.particles[i];
        p.life -= dt;
        if (p.life <= 0) {
          this.particles.splice(i, 1);
          continue;
        }
        p.x += p.vx * dt;
        p.y += p.vy * dt;
        p.vx *= (1 - dt * 2.8);
        p.vy *= (1 - dt * 2.8);
      }
      for (let i = this.popups.length - 1; i >= 0; i--) {
        const pop = this.popups[i];
        pop.life -= dt;
        pop.y -= 34 * dt;
        if (pop.life <= 0) this.popups.splice(i, 1);
      }
    }

    _pushHud(force = false) {
      this._lastHudPush = this.time;
      const activeBuffs = [];
      for (const id of Object.keys(this.buffs)) {
        if (this.buffs[id] > 0.05) {
          const meta = POWERUP_META[id] || MAGIC_META[id];
          if (meta) {
            activeBuffs.push({
              id, icon: meta.icon, label: meta.label, color: meta.color,
              remaining: this.buffs[id],
              ratio: clamp(this.buffs[id] / Math.max(1, meta.duration), 0, 1)
            });
          }
        }
      }
      const snap = {
        phase: this.phase,
        score: this.score,
        best: this.getBestScore(),
        length: this.segments.length,
        maxLength: this.maxLength,
        catches: this.catches,
        wallsBlasted: this.wallsBlasted,
        combo: this.combo,
        maxCombo: this.maxCombo,
        stamina: this.stamina,
        isNewRecord: this.isNewRecord,
        deathReason: this.deathReason,
        skinId: this.skinId,
        sceneId: this.sceneId,
        difficultyId: this.difficultyId,
        activeBuffs
      };
      this._onHudCallbacks.forEach((fn) => {
        try { fn(snap, force); } catch (_) {}
      });
    }

    _emitPhase() {
      const snap = {
        phase: this.phase,
        score: this.score,
        best: this.getBestScore(),
        maxLength: this.maxLength,
        catches: this.catches,
        wallsBlasted: this.wallsBlasted,
        maxCombo: this.maxCombo,
        isNewRecord: this.isNewRecord,
        deathReason: this.deathReason
      };
      this._onPhaseCallbacks.forEach((fn) => {
        try { fn(snap); } catch (_) {}
      });
    }

    // =========================================================================
    // Rendering Pipeline (Layered Battle-City Terrain + Plush Pets + Vector Icons)
    // =========================================================================

    render() {
      if (!this.ctx) return;
      const ctx = this.ctx;
      const { cssW, cssH, dpr, scale, ox, oy } = this.vp;
      const scene = this.getScene();
      const skin = this.getSkin();

      ctx.save();
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

      // 1. Seamless full-canvas scene backdrop
      ctx.fillStyle = scene.bgOuter;
      ctx.fillRect(0, 0, cssW, cssH);

      const shakeX = this.screenShake > 0 ? (Math.random() - 0.5) * this.screenShake : 0;
      const shakeY = this.screenShake > 0 ? (Math.random() - 0.5) * this.screenShake : 0;
      ctx.translate(ox + shakeX * scale, oy + shakeY * scale);
      ctx.scale(scale, scale);

      // 2. Arena Floor, Speed Streams & Fading Blast Waves
      this._drawSceneBackground(ctx, scene);
      this._drawStreamTiles(ctx, scene);
      this._drawBlastMarks(ctx);

      // 3. Battle-City Tile Walls (Destructible Bricks & Solid Anchors), Bouncy Pads & Patrol Hazards
      this._drawBouncyPads(ctx);
      this._drawWallBlocks(ctx, scene);
      this._drawPatrolHazards(ctx, scene);

      // 4. Tail-Bombs, Foods, Bespoke Vector Power-Up/Magic Items & Chase Target
      this._drawBombs(ctx);
      this._drawFoods(ctx);
      this._drawItems(ctx);
      if (this.chaseTarget) this._drawChaseTarget(ctx, this.chaseTarget);

      // 5. Mouse Reticle Guidance Ring
      if (this.phase === 'playing' && this.mouse.inside && !this.keySteerActive) {
        this._drawMouseReticle(ctx, scene);
      }

      // 6. Redesigned Balanced Adorable Plush Pet Snake!
      this._drawPetSnake(ctx, skin);

      // 7. Walk-Through Foliage Brush Layer (drawn semi-translucent OVER snake just like Battle City trees!)
      this._drawFoliageTiles(ctx, scene);

      // 8. Particles, Ambient Foreground Motes & Popups
      this._drawParticles(ctx);
      this._drawAmbientMotes(ctx, scene);
      this._drawPopups(ctx);

      // 9. Magic Arena Overlays & Compact Bottom Status Widgets
      this._drawEffectsOverlay(ctx);
      if (this.phase === 'playing' || this.phase === 'paused') {
        this._drawArenaStatusWidgets(ctx, scene);
      }

      ctx.restore();
    }

    _drawSceneBackground(ctx, scene) {
      const x = ARENA_PAD;
      const y = ARENA_PAD;
      const w = WORLD_W - ARENA_PAD * 2;
      const h = WORLD_H - ARENA_PAD * 2;

      ctx.save();
      roundRectPath(ctx, x - 12, y - 12, w + 24, h + 24, 28);
      ctx.fillStyle = scene.borderFill;
      ctx.fill();
      ctx.lineWidth = 4;
      ctx.strokeStyle = scene.borderStroke;
      ctx.stroke();

      roundRectPath(ctx, x, y, w, h, 20);
      const grad = ctx.createLinearGradient(0, y, 0, y + h);
      grad.addColorStop(0, scene.bgTop);
      grad.addColorStop(1, scene.bgBottom);
      ctx.fillStyle = grad;
      ctx.fill();
      ctx.clip();

      // Grid-aligned subtle checkerboard tiles matching TILE_SIZE = 38!
      for (let r = -1; r <= GRID_ROWS + 1; r++) {
        for (let c = -1; c <= GRID_COLS + 1; c++) {
          ctx.fillStyle = ((r + c) & 1) === 0 ? scene.tileA : scene.tileB;
          ctx.fillRect(GRID_X0 + c * TILE_SIZE, GRID_Y0 + r * TILE_SIZE, TILE_SIZE, TILE_SIZE);
        }
      }

      if (scene.id === 'meadow') {
        ctx.fillStyle = 'rgba(255, 253, 215, 0.14)';
        ctx.beginPath();
        ctx.moveTo(x + 90, y); ctx.lineTo(x + 250, y);
        ctx.lineTo(x + 90, y + h); ctx.lineTo(x - 40, y + h);
        ctx.closePath();
        ctx.fill();
        ctx.beginPath();
        ctx.moveTo(x + 560, y); ctx.lineTo(x + 710, y);
        ctx.lineTo(x + 520, y + h); ctx.lineTo(x + 390, y + h);
        ctx.closePath();
        ctx.fill();
      } else if (scene.id === 'sakura') {
        const corners = [[x + 30, y + 30], [x + w - 30, y + 30], [x + 30, y + h - 30], [x + w - 30, y + h - 30]];
        corners.forEach(([cx, cy]) => {
          const rg = ctx.createRadialGradient(cx, cy, 4, cx, cy, 110);
          rg.addColorStop(0, 'rgba(255, 185, 150, 0.28)');
          rg.addColorStop(1, 'rgba(255, 185, 150, 0)');
          ctx.fillStyle = rg;
          ctx.beginPath(); ctx.arc(cx, cy, 110, 0, Math.PI * 2); ctx.fill();
        });
      } else if (scene.id === 'starry') {
        const neb1 = ctx.createRadialGradient(260, 190, 20, 260, 190, 230);
        neb1.addColorStop(0, 'rgba(139, 92, 246, 0.22)');
        neb1.addColorStop(1, 'rgba(139, 92, 246, 0)');
        ctx.fillStyle = neb1;
        ctx.fillRect(x, y, w, h);

        const neb2 = ctx.createRadialGradient(720, 390, 20, 720, 390, 220);
        neb2.addColorStop(0, 'rgba(56, 189, 248, 0.16)');
        neb2.addColorStop(1, 'rgba(56, 189, 248, 0)');
        ctx.fillStyle = neb2;
        ctx.fillRect(x, y, w, h);
      }

      ctx.strokeStyle = scene.dark ? 'rgba(196, 181, 253, 0.38)' : 'rgba(58, 43, 40, 0.20)';
      ctx.lineWidth = 3;
      roundRectPath(ctx, x + 1.5, y + 1.5, w - 3, h - 3, 19);
      ctx.stroke();

      if (this.getDifficulty().softWalls) {
        ctx.strokeStyle = 'rgba(255, 255, 255, 0.56)';
        ctx.setLineDash([10, 10]);
        ctx.lineWidth = 2.5;
        roundRectPath(ctx, x + 5, y + 5, w - 10, h - 10, 16);
        ctx.stroke();
        ctx.setLineDash([]);
      }

      ctx.restore();
    }

    _drawStreamTiles(ctx, scene) {
      if (!this.streamTiles.length) return;
      ctx.save();
      for (const st of this.streamTiles) {
        roundRectPath(ctx, st.x + 1, st.y + 3, st.w - 2, st.h - 6, 9);
        ctx.fillStyle = scene.streamMain;
        ctx.fill();

        // Animated flow chevrons!
        const cx = st.x + st.w * 0.5;
        const cy = st.y + st.h * 0.5;
        const shift = ((this.time * 28) % 16) - 8;
        ctx.save();
        ctx.translate(cx + st.dirX * shift, cy + st.dirY * shift);
        ctx.rotate(Math.atan2(st.dirY, st.dirX));
        ctx.strokeStyle = scene.streamLine;
        ctx.lineWidth = 2.4;
        ctx.lineCap = 'round';
        ctx.lineJoin = 'round';
        ctx.beginPath();
        ctx.moveTo(-4, -6); ctx.lineTo(3, 0); ctx.lineTo(-4, 6);
        ctx.stroke();
        ctx.restore();
      }
      ctx.restore();
    }

    _drawBlastMarks(ctx) {
      for (const m of this.blastMarks) {
        const p = 1 - clamp(m.life / m.maxLife, 0, 1);
        const alpha = (1 - p) * 0.85;
        ctx.save();
        ctx.globalAlpha = alpha;
        // Expanding cartoon shockwave ring
        ctx.strokeStyle = '#FDE047';
        ctx.lineWidth = Math.max(1.5, (1 - p) * 7);
        ctx.beginPath();
        ctx.arc(m.x, m.y, m.r * (0.25 + p * 0.85), 0, Math.PI * 2);
        ctx.stroke();

        // Warm burst center flash
        const g = ctx.createRadialGradient(m.x, m.y, 4, m.x, m.y, m.r * 0.8);
        g.addColorStop(0, `rgba(255, 250, 210, ${(1 - p) * 0.72})`);
        g.addColorStop(1, 'rgba(251, 146, 60, 0)');
        ctx.fillStyle = g;
        ctx.beginPath();
        ctx.arc(m.x, m.y, m.r * 0.8, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
      }
    }

    _drawWallBlocks(ctx, scene) {
      for (const wb of this.wallBlocks) {
        const { x, y, w, h, type, hitFlash } = wb;
        ctx.save();

        // Soft grounding drop shadow (gives Battle-City 2.5D tabletop depth!)
        ctx.fillStyle = scene.dark ? 'rgba(0, 0, 0, 0.42)' : 'rgba(42, 28, 18, 0.22)';
        roundRectPath(ctx, x + 2.5, y + 4.5, w, h, 8);
        ctx.fill();

        if (type === 'brick') {
          // Destructible Brick / Wood Lattice / Amethyst Crystal / Wafer Biscuit Block!
          roundRectPath(ctx, x, y, w, h, 7);
          ctx.fillStyle = scene.brickMain;
          ctx.fill();

          ctx.save();
          ctx.clip();

          if (scene.id === 'starry') {
            // Faceted glowing purple crystal block
            ctx.fillStyle = scene.brickAlt;
            ctx.beginPath();
            ctx.moveTo(x, y + h); ctx.lineTo(x + w, y + h); ctx.lineTo(x + w, y + h * 0.42); ctx.lineTo(x, y + h * 0.62);
            ctx.closePath();
            ctx.fill();
            ctx.strokeStyle = scene.brickMortar;
            ctx.lineWidth = 1.6;
            ctx.beginPath();
            ctx.moveTo(x + 4, y + h * 0.45); ctx.lineTo(x + w * 0.55, y + 4);
            ctx.moveTo(x + w * 0.55, y + 4); ctx.lineTo(x + w - 4, y + h * 0.6);
            ctx.stroke();
          } else if (scene.id === 'candy') {
            // Checkered crunchy wafer biscuit block!
            ctx.fillStyle = scene.brickAlt;
            ctx.fillRect(x, y + h * 0.5, w, h * 0.5);
            ctx.strokeStyle = scene.brickMortar;
            ctx.lineWidth = 1.6;
            ctx.beginPath();
            ctx.moveTo(x, y + h * 0.34); ctx.lineTo(x + w, y + h * 0.34);
            ctx.moveTo(x, y + h * 0.67); ctx.lineTo(x + w, y + h * 0.67);
            ctx.moveTo(x + w * 0.34, y); ctx.lineTo(x + w * 0.34, y + h);
            ctx.moveTo(x + w * 0.67, y); ctx.lineTo(x + w * 0.67, y + h);
            ctx.stroke();
          } else {
            // Classic Battle-City 2-course warm storybook brick / wooden fence courses!
            ctx.fillStyle = scene.brickAlt;
            ctx.fillRect(x, y + h * 0.52, w, h * 0.48);
            ctx.strokeStyle = scene.brickMortar;
            ctx.lineWidth = 1.8;
            ctx.beginPath();
            ctx.moveTo(x, y + h * 0.50); ctx.lineTo(x + w, y + h * 0.50);
            ctx.moveTo(x + w * 0.50, y); ctx.lineTo(x + w * 0.50, y + h * 0.50);
            ctx.moveTo(x + w * 0.22, y + h * 0.50); ctx.lineTo(x + w * 0.22, y + h);
            ctx.moveTo(x + w * 0.78, y + h * 0.50); ctx.lineTo(x + w * 0.78, y + h);
            ctx.stroke();
          }

          // Top sunny bevel sheen
          ctx.fillStyle = 'rgba(255, 255, 255, 0.24)';
          ctx.fillRect(x, y, w, 5);
          ctx.restore();

          // Warm cocoa outer outline
          roundRectPath(ctx, x, y, w, h, 7);
          ctx.strokeStyle = scene.dark ? '#E9D5FF' : OUTLINE_COL;
          ctx.lineWidth = 2.4;
          ctx.stroke();
        } else {
          // Indestructible Steel / Stone Anchor Pillar (distinct riveted metallic/stone look!)
          roundRectPath(ctx, x, y, w, h, 9);
          ctx.fillStyle = hitFlash > 0 ? '#FFFFFF' : scene.steelMain;
          ctx.fill();
          ctx.strokeStyle = scene.dark ? '#CBD5E1' : OUTLINE_COL;
          ctx.lineWidth = 2.8;
          ctx.stroke();

          // Inner recessed metallic plate + 4 corner rivets
          roundRectPath(ctx, x + 5.5, y + 5.5, w - 11, h - 11, 5);
          ctx.fillStyle = scene.steelRim;
          ctx.fill();
          ctx.fillStyle = 'rgba(255, 255, 255, 0.35)';
          roundRectPath(ctx, x + 7.5, y + 7.5, w - 15, (h - 15) * 0.48, 3);
          ctx.fill();

          // 4 subtle bolts/lantern corners
          ctx.fillStyle = scene.id === 'sakura' ? '#FEF08A' : 'rgba(255,255,255,0.75)';
          [[x + 4.2, y + 4.2], [x + w - 4.2, y + 4.2], [x + 4.2, y + h - 4.2], [x + w - 4.2, y + h - 4.2]].forEach(([rx, ry]) => {
            ctx.beginPath(); ctx.arc(rx, ry, 1.7, 0, Math.PI * 2); ctx.fill();
          });
        }

        ctx.restore();
      }
    }

    _drawFoliageTiles(ctx, scene) {
      if (!this.foliageTiles.length) return;
      ctx.save();
      for (const ft of this.foliageTiles) {
        const sway = Math.sin(this.time * 2.2 + ft.swayPhase) * 1.8;
        const cx = ft.x + ft.w * 0.5 + sway;
        const cy = ft.y + ft.h * 0.5;
        // Translucent canopy so the pet is adorably visible peeking beneath the leaves/petals!
        ctx.globalAlpha = 0.72;
        ctx.fillStyle = scene.foliageMain;
        ctx.beginPath();
        ctx.arc(cx - 8, cy - 5, 11.5, 0, Math.PI * 2);
        ctx.arc(cx + 8, cy - 4, 11.0, 0, Math.PI * 2);
        ctx.arc(cx, cy + 7, 11.5, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = scene.foliageHi;
        ctx.beginPath();
        ctx.arc(cx - 4, cy - 7, 6.2, 0, Math.PI * 2);
        ctx.arc(cx + 7, cy + 2, 5.5, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
    }

    _drawBouncyPads(ctx) {
      for (const b of this.bouncyPads) {
        const s = 1 + Math.sin(b.squash * Math.PI) * 0.24;
        ctx.save();
        ctx.translate(b.x, b.y);
        ctx.scale(s, 2 - s);

        ctx.fillStyle = 'rgba(35, 25, 20, 0.16)';
        ctx.beginPath();
        ctx.ellipse(2, 4, b.r + 2, b.r * 0.85, 0, 0, Math.PI * 2);
        ctx.fill();

        ctx.fillStyle = b.hue;
        ctx.strokeStyle = OUTLINE_COL;
        ctx.lineWidth = 2.6;
        ctx.beginPath(); ctx.arc(0, 0, b.r, 0, Math.PI * 2); ctx.fill(); ctx.stroke();

        ctx.fillStyle = 'rgba(255, 255, 255, 0.36)';
        ctx.beginPath(); ctx.arc(-4, -5, b.r * 0.48, 0, Math.PI * 2); ctx.fill();

        ctx.strokeStyle = '#FFFFFF';
        ctx.lineWidth = 2.2;
        ctx.beginPath(); ctx.arc(0, 0, b.r * 0.44, 0, Math.PI * 1.5); ctx.stroke();
        ctx.restore();
      }
    }

    _drawPatrolHazards(ctx, scene) {
      const isFrozen = this.buffs.freeze > 0;
      for (const pat of this.patrolHazards) {
        if (pat.respawnTimer > 0) continue;
        // Patrol rail
        ctx.save();
        ctx.strokeStyle = scene.dark ? 'rgba(167, 139, 250, 0.34)' : 'rgba(58, 43, 40, 0.20)';
        ctx.lineWidth = 2.8;
        ctx.setLineDash([5, 6]);
        ctx.beginPath();
        if (pat.horizontal) {
          ctx.moveTo(pat.cx - pat.span * 0.5, pat.cy);
          ctx.lineTo(pat.cx + pat.span * 0.5, pat.cy);
        } else {
          ctx.moveTo(pat.cx, pat.cy - pat.span * 0.5);
          ctx.lineTo(pat.cx, pat.cy + pat.span * 0.5);
        }
        ctx.stroke();
        ctx.setLineDash([]);

        ctx.translate(pat.x, pat.y);
        // Spinning spiky chestnut / bumper drone hazard
        ctx.rotate(isFrozen ? 0 : this.time * 2.8);
        this._drawStarShape(ctx, 0, 0, 8, pat.r + 3, pat.r * 0.68, '#EF4444', OUTLINE_COL, 2.4);
        ctx.fillStyle = '#FCA5A5';
        ctx.beginPath(); ctx.arc(0, 0, pat.r * 0.48, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = OUTLINE_COL;
        ctx.beginPath(); ctx.arc(-3.5, -1, 1.8, 0, Math.PI * 2); ctx.arc(3.5, -1, 1.8, 0, Math.PI * 2); ctx.fill();

        if (isFrozen) {
          ctx.fillStyle = 'rgba(103, 232, 249, 0.40)';
          ctx.strokeStyle = '#67E8F9';
          ctx.lineWidth = 2.6;
          ctx.beginPath(); ctx.arc(0, 0, pat.r + 5, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        }
        ctx.restore();
      }
    }

    _drawBombs(ctx) {
      for (const b of this.bombs) {
        const progress = 1 - clamp(b.fuse / b.maxFuse, 0, 1);
        const pulseSpeed = 8 + progress * 22;
        const pulse = 1 + Math.sin(this.time * pulseSpeed) * (0.08 + progress * 0.14);

        ctx.save();
        ctx.translate(b.x, b.y);

        // Pulsing blast radius telegraph circle so player sees exactly which walls will shatter!
        ctx.strokeStyle = progress > 0.65 ? 'rgba(239, 68, 68, 0.55)' : 'rgba(249, 115, 22, 0.36)';
        ctx.fillStyle = progress > 0.65 ? 'rgba(239, 68, 68, 0.10)' : 'rgba(249, 115, 22, 0.06)';
        ctx.lineWidth = 2;
        ctx.setLineDash([6, 5]);
        ctx.beginPath();
        ctx.arc(0, 0, b.blastR, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
        ctx.setLineDash([]);

        ctx.scale(pulse, pulse);

        // Ground shadow
        ctx.fillStyle = 'rgba(35, 25, 20, 0.22)';
        ctx.beginPath(); ctx.ellipse(2, 5, b.r + 1, b.r * 0.72, 0, 0, Math.PI * 2); ctx.fill();

        // Cute plush tail-segment bomb body (flashes warm red-gold right before Kaboom!)
        const flashHot = progress > 0.72 && Math.floor(this.time * 22) % 2 === 0;
        ctx.fillStyle = flashHot ? '#EF4444' : b.coat;
        ctx.strokeStyle = OUTLINE_COL;
        ctx.lineWidth = 2.8;
        ctx.beginPath();
        ctx.arc(0, 0, b.r, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();

        // Cute warning star belly mark on the bomb
        this._drawStarShape(ctx, 0, 1, 5, 6.2, 3.0, flashHot ? '#FEF08A' : b.belly, null, 0);

        // Sizzling cartoon fuse wick + spark on top!
        ctx.strokeStyle = OUTLINE_COL;
        ctx.lineWidth = 2.6;
        ctx.lineCap = 'round';
        ctx.beginPath();
        ctx.moveTo(0, -b.r);
        ctx.quadraticCurveTo(4, -b.r - 6, 8, -b.r - 8);
        ctx.stroke();

        this._drawStarShape(ctx, 8, -b.r - 8, 4, 6.5, 2.8, '#FDE047', '#F97316', 1.4);

        ctx.restore();
      }
    }

    _drawFoods(ctx) {
      for (const f of this.foods) {
        const bob = Math.sin(f.phase) * 2.6;
        const pulse = 1 + Math.sin(f.phase * 1.4) * 0.08;
        ctx.save();
        ctx.translate(f.x, f.y + bob);
        ctx.scale(pulse, pulse);

        if (f.golden) {
          const g = ctx.createRadialGradient(0, 0, 3, 0, 0, 26);
          g.addColorStop(0, 'rgba(251, 191, 36, 0.65)');
          g.addColorStop(1, 'rgba(251, 191, 36, 0)');
          ctx.fillStyle = g;
          ctx.beginPath(); ctx.arc(0, 0, 26, 0, Math.PI * 2); ctx.fill();
          this._drawStarShape(ctx, 0, 0, 5, 14, 6.8, '#FDE047', OUTLINE_COL, 2.4);
          ctx.fillStyle = '#FFFFFF';
          ctx.beginPath(); ctx.arc(-3, -3, 2.6, 0, Math.PI * 2); ctx.fill();
        } else if (f.rainbow) {
          const hue = (this.time * 180 + f.phase * 60) % 360;
          const g = ctx.createRadialGradient(0, 0, 2, 0, 0, 20);
          g.addColorStop(0, `hsla(${hue}, 95%, 68%, 0.55)`);
          g.addColorStop(1, `hsla(${hue}, 95%, 68%, 0)`);
          ctx.fillStyle = g;
          ctx.beginPath(); ctx.arc(0, 0, 20, 0, Math.PI * 2); ctx.fill();
          this._drawStarShape(ctx, 0, 0, 5, 11.5, 5.5, `hsl(${hue}, 92%, 68%)`, OUTLINE_COL, 2.2);
        } else if (f.crumb) {
          ctx.fillStyle = '#FCD34D';
          ctx.strokeStyle = OUTLINE_COL;
          ctx.lineWidth = 2;
          ctx.beginPath(); ctx.arc(0, 0, 6.5, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        } else {
          this._drawSnackArt(ctx, f.snackType);
        }
        ctx.restore();
      }
    }

    _drawSnackArt(ctx, snackType) {
      ctx.fillStyle = 'rgba(35, 25, 20, 0.14)';
      ctx.beginPath(); ctx.ellipse(1, 7, 10, 5, 0, 0, Math.PI * 2); ctx.fill();

      ctx.strokeStyle = OUTLINE_COL;
      ctx.lineWidth = 2.3;

      if (snackType === 'fish') {
        ctx.fillStyle = '#F59E0B';
        ctx.beginPath(); ctx.ellipse(-1, 0, 10, 6.2, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.beginPath(); ctx.moveTo(7, 0); ctx.lineTo(13, -5.5); ctx.lineTo(13, 5.5); ctx.closePath(); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '#FFFDF5';
        ctx.beginPath(); ctx.arc(-5, -1.5, 1.8, 0, Math.PI * 2); ctx.fill();
      } else if (snackType === 'bone') {
        ctx.fillStyle = '#FDE68A';
        [[-9, -3.5], [-9, 3.5], [9, -3.5], [9, 3.5]].forEach(([bx, by]) => {
          ctx.beginPath(); ctx.arc(bx, by, 4, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        });
        roundRectPath(ctx, -8.5, -3.4, 17, 6.8, 2);
        ctx.fill();
        ctx.beginPath(); ctx.moveTo(-6, -3.4); ctx.lineTo(6, -3.4); ctx.moveTo(-6, 3.4); ctx.lineTo(6, 3.4); ctx.stroke();
      } else if (snackType === 'carrot') {
        ctx.fillStyle = '#22C55E';
        ctx.beginPath(); ctx.ellipse(-9, -4, 4.5, 2.5, -0.5, 0, Math.PI * 2); ctx.ellipse(-9, 1, 4.5, 2.5, 0.5, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = '#FB923C';
        ctx.beginPath(); ctx.moveTo(-6, -5.5); ctx.quadraticCurveTo(10, -2, 12, 0); ctx.quadraticCurveTo(10, 3, -6, 5.5); ctx.closePath(); ctx.fill(); ctx.stroke();
      } else if (snackType === 'bamboo') {
        ctx.fillStyle = '#4ADE80';
        roundRectPath(ctx, -9, -5.5, 18, 11, 5); ctx.fill(); ctx.stroke();
        ctx.strokeStyle = '#15803D'; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.moveTo(0, -5); ctx.lineTo(0, 5); ctx.stroke();
        ctx.fillStyle = '#BBF7D0';
        ctx.beginPath(); ctx.ellipse(-4, -2, 3, 1.5, 0, 0, Math.PI * 2); ctx.fill();
      } else {
        ctx.fillStyle = '#F43F5E';
        ctx.beginPath(); ctx.arc(0, 1, 9.5, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '#22C55E';
        ctx.beginPath(); ctx.ellipse(0, -8, 5, 3, -0.2, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.fillStyle = 'rgba(255,255,255,0.65)';
        ctx.beginPath(); ctx.arc(-3.5, -2, 2.4, 0, Math.PI * 2); ctx.fill();
      }
    }

    // =========================================================================
    // Bespoke Hand-Drawn High-Clarity Vector Power-Up & Magic Item Emblems!
    // =========================================================================

    _drawItems(ctx) {
      for (const it of this.items) {
        const bob = Math.sin(it.phase) * 3.2;
        const blinkOut = it.life < 3.0 && Math.floor(it.life * 8) % 2 === 0;
        ctx.save();
        ctx.translate(it.x, it.y + bob);
        if (blinkOut) ctx.globalAlpha = 0.55;

        // Luminous halo
        const grad = ctx.createRadialGradient(0, 0, 4, 0, 0, 34);
        grad.addColorStop(0, it.glow);
        grad.addColorStop(1, 'rgba(255,255,255,0)');
        ctx.fillStyle = grad;
        ctx.beginPath(); ctx.arc(0, 0, 34, 0, Math.PI * 2); ctx.fill();

        // Orbiting arcane stars for Magic items
        if (it.kind === 'magic') {
          for (let k = 0; k < 3; k++) {
            const oa = this.time * 3.2 + (k * Math.PI * 2) / 3;
            this._drawStarShape(ctx, Math.cos(oa) * 24, Math.sin(oa) * 24, 4, 4.2, 1.8, '#FEF08A', null, 0);
          }
        }

        // Emblem Medallion Base (Hexagon Crystal for Magic / Plush Circle for Attribute Buff)
        ctx.fillStyle = '#FFFDF9';
        ctx.strokeStyle = it.color;
        ctx.lineWidth = 3.2;
        if (it.kind === 'magic') {
          ctx.beginPath();
          for (let k = 0; k < 6; k++) {
            const a = (Math.PI / 3) * k - Math.PI / 6;
            const px = Math.cos(a) * it.r;
            const py = Math.sin(a) * it.r;
            if (k === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
          }
          ctx.closePath();
          ctx.fill();
          ctx.stroke();
        } else {
          ctx.beginPath();
          ctx.arc(0, 0, it.r, 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();
        }

        // Countdown progress arc
        const ratio = clamp(it.life / it.maxLife, 0, 1);
        ctx.strokeStyle = it.color;
        ctx.lineWidth = 2.2;
        ctx.beginPath();
        ctx.arc(0, 0, it.r + 4.5, -Math.PI * 0.5, -Math.PI * 0.5 + Math.PI * 2 * ratio);
        ctx.stroke();

        // Custom Hand-Crafted Vector Icon matching exact item meaning!
        this._drawItemVectorIcon(ctx, it.id);

        // Crisp high-contrast Chinese micro-label badge right underneath!
        roundRectPath(ctx, -18, it.r - 1, 36, 14, 7);
        ctx.fillStyle = it.color;
        ctx.fill();
        ctx.strokeStyle = '#FFFFFF';
        ctx.lineWidth = 1.4;
        ctx.stroke();
        ctx.fillStyle = '#FFFFFF';
        ctx.font = '800 9.5px "PingFang SC", "Microsoft YaHei", system-ui, sans-serif';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(it.short || it.label.slice(0, 2), 0, it.r + 6.5);

        ctx.restore();
      }
    }

    _drawItemVectorIcon(ctx, id) {
      ctx.save();
      ctx.lineCap = 'round';
      ctx.lineJoin = 'round';

      if (id === 'speed') {
        // Swept sky-blue feathered wing + golden lightning bolt!
        ctx.fillStyle = '#38BDF8';
        ctx.strokeStyle = OUTLINE_COL;
        ctx.lineWidth = 1.8;
        ctx.beginPath();
        ctx.moveTo(-12, 4);
        ctx.quadraticCurveTo(-8, -10, 10, -10);
        ctx.quadraticCurveTo(6, -3, 10, -2);
        ctx.quadraticCurveTo(4, 3, 6, 4);
        ctx.quadraticCurveTo(-2, 8, -12, 4);
        ctx.closePath();
        ctx.fill();
        ctx.stroke();
        // Golden lightning bolt overlay
        ctx.fillStyle = '#FACC15';
        ctx.beginPath();
        ctx.moveTo(2, -9); ctx.lineTo(-4, 0); ctx.lineTo(1, 0); ctx.lineTo(-2, 10); ctx.lineTo(7, -2); ctx.lineTo(2, -2);
        ctx.closePath();
        ctx.fill();
        ctx.stroke();
      } else if (id === 'magnet') {
        // Iconic Crimson U-Shaped Horseshoe Magnet with Silver Poles & Attraction Waves!
        ctx.strokeStyle = OUTLINE_COL;
        ctx.lineWidth = 8.4;
        ctx.beginPath();
        ctx.arc(0, 1, 8.2, Math.PI, 0, false);
        ctx.lineTo(8.2, 8);
        ctx.moveTo(-8.2, 1);
        ctx.lineTo(-8.2, 8);
        ctx.stroke();

        ctx.strokeStyle = '#E11D48';
        ctx.lineWidth = 5.4;
        ctx.beginPath();
        ctx.arc(0, 1, 8.2, Math.PI, 0, false);
        ctx.lineTo(8.2, 5);
        ctx.moveTo(-8.2, 1);
        ctx.lineTo(-8.2, 5);
        ctx.stroke();

        // Silver tips
        ctx.fillStyle = '#E2E8F0';
        ctx.strokeStyle = OUTLINE_COL;
        ctx.lineWidth = 1.4;
        ctx.fillRect(-11, 4.5, 5.6, 4.5); ctx.strokeRect(-11, 4.5, 5.6, 4.5);
        ctx.fillRect(5.4, 4.5, 5.6, 4.5); ctx.strokeRect(5.4, 4.5, 5.6, 4.5);

        // Magnetic wave arcs
        ctx.strokeStyle = '#38BDF8';
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        ctx.arc(0, -10, 4.5, 0.3, Math.PI - 0.3);
        ctx.stroke();
      } else if (id === 'shield') {
        // Gleaming Emerald-Gold Heraldic Shield!
        ctx.fillStyle = '#34D399';
        ctx.strokeStyle = OUTLINE_COL;
        ctx.lineWidth = 2.0;
        ctx.beginPath();
        ctx.moveTo(0, -12);
        ctx.lineTo(10.5, -7.5);
        ctx.quadraticCurveTo(10.5, 4.5, 0, 12.5);
        ctx.quadraticCurveTo(-10.5, 4.5, -10.5, -7.5);
        ctx.closePath();
        ctx.fill();
        ctx.stroke();
        // Shiny left facet + gold emblem
        ctx.fillStyle = '#A7F3D0';
        ctx.beginPath();
        ctx.moveTo(0, -10); ctx.lineTo(-8, -6.5); ctx.quadraticCurveTo(-8, 2.5, 0, 9.5); ctx.closePath();
        ctx.fill();
        ctx.strokeStyle = '#FFFFFF';
        ctx.lineWidth = 2.0;
        ctx.beginPath(); ctx.moveTo(-4, 0); ctx.lineTo(-1, 3.5); ctx.lineTo(5, -4); ctx.stroke();
      } else if (id === 'double') {
        // Chunky Gold Coin with bold crisp "×2"!
        ctx.fillStyle = '#FACC15';
        ctx.strokeStyle = OUTLINE_COL;
        ctx.lineWidth = 2.0;
        ctx.beginPath(); ctx.arc(0, 0, 12.5, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.strokeStyle = '#B45309';
        ctx.lineWidth = 1.4;
        ctx.beginPath(); ctx.arc(0, 0, 9.8, 0, Math.PI * 2); ctx.stroke();
        ctx.fillStyle = '#78350F';
        ctx.font = '900 12.5px "Segoe UI", system-ui, sans-serif';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText('×2', 0, 1);
      } else if (id === 'ghost') {
        // Cute Floating Storybook Lavender Ghost!
        ctx.fillStyle = '#DDD6FE';
        ctx.strokeStyle = '#6B21A8';
        ctx.lineWidth = 2.0;
        ctx.beginPath();
        ctx.arc(0, -2.5, 9.2, Math.PI, 0, false);
        ctx.lineTo(9.2, 9.5);
        ctx.lineTo(4.6, 6.2);
        ctx.lineTo(0, 9.5);
        ctx.lineTo(-4.6, 6.2);
        ctx.lineTo(-9.2, 9.5);
        ctx.closePath();
        ctx.fill();
        ctx.stroke();
        // Cute ghost eyes & blush
        ctx.fillStyle = '#4C1D95';
        ctx.beginPath(); ctx.arc(-3.4, -2.5, 1.8, 0, Math.PI * 2); ctx.arc(3.4, -2.5, 1.8, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = '#F472B6';
        ctx.beginPath(); ctx.arc(-6, 0.5, 1.5, 0, Math.PI * 2); ctx.arc(6, 0.5, 1.5, 0, Math.PI * 2); ctx.fill();
      } else if (id === 'freeze') {
        // Sharp 6-Arm Ice Crystal Snowflake + Mini Time-Stop Clock Center!
        ctx.strokeStyle = '#06B6D4';
        ctx.lineWidth = 2.2;
        for (let k = 0; k < 6; k++) {
          const a = (Math.PI / 3) * k;
          const ex = Math.cos(a) * 12;
          const ey = Math.sin(a) * 12;
          ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(ex, ey); ctx.stroke();
          // Crystal branch V
          const mx = Math.cos(a) * 7.5;
          const my = Math.sin(a) * 7.5;
          ctx.beginPath();
          ctx.moveTo(mx + Math.cos(a + 0.8) * 3.5, my + Math.sin(a + 0.8) * 3.5);
          ctx.lineTo(mx, my);
          ctx.lineTo(mx + Math.cos(a - 0.8) * 3.5, my + Math.sin(a - 0.8) * 3.5);
          ctx.stroke();
        }
        ctx.fillStyle = '#ECFEFF';
        ctx.strokeStyle = '#0891B2';
        ctx.lineWidth = 1.6;
        ctx.beginPath(); ctx.arc(0, 0, 5.2, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.strokeStyle = '#0E7490';
        ctx.lineWidth = 1.4;
        ctx.beginPath(); ctx.moveTo(0, 0); ctx.lineTo(0, -3.2); ctx.moveTo(0, 0); ctx.lineTo(2.6, 1.2); ctx.stroke();
      } else if (id === 'rainbow') {
        // Vibrant 4-Color Rainbow Arc + Golden Star Magic Wand!
        const cols = ['#F43F5E', '#FB923C', '#FACC15', '#38BDF8'];
        cols.forEach((c, idx) => {
          ctx.strokeStyle = c;
          ctx.lineWidth = 2.3;
          ctx.beginPath();
          ctx.arc(0, 5, 12.2 - idx * 2.2, Math.PI * 1.12, Math.PI * 1.88);
          ctx.stroke();
        });
        // Magic wand handle + star tip
        ctx.strokeStyle = OUTLINE_COL;
        ctx.lineWidth = 2.6;
        ctx.beginPath(); ctx.moveTo(-7, 10); ctx.lineTo(4, -2); ctx.stroke();
        this._drawStarShape(ctx, 5, -3, 5, 6.2, 2.8, '#FDE047', OUTLINE_COL, 1.3);
      } else {
        // Shrink Elixir: Round Glowing Emerald Alchemy Bottle + Cork + Trim Arrows!
        ctx.fillStyle = '#D1FAE5';
        ctx.strokeStyle = OUTLINE_COL;
        ctx.lineWidth = 1.9;
        // Flask bulb
        ctx.beginPath(); ctx.arc(0, 3.5, 8.6, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        // Glowing emerald potion liquid inside
        ctx.fillStyle = '#10B981';
        ctx.beginPath(); ctx.arc(0, 3.8, 6.6, 0.15, Math.PI - 0.15); ctx.closePath(); ctx.fill();
        // Bottle neck & wooden cork
        ctx.fillStyle = '#D1FAE5';
        ctx.fillRect(-3.2, -8.5, 6.4, 4.5); ctx.strokeRect(-3.2, -8.5, 6.4, 4.5);
        ctx.fillStyle = '#D97706';
        ctx.fillRect(-2.6, -12, 5.2, 3.8); ctx.strokeRect(-2.6, -12, 5.2, 3.8);
        // Cute bubble & shine
        ctx.fillStyle = '#FFFFFF';
        ctx.beginPath(); ctx.arc(-2.5, 2, 1.8, 0, Math.PI * 2); ctx.fill();
      }

      ctx.restore();
    }

    _drawChaseTarget(ctx, ct) {
      const immobile = this.buffs.freeze > 0 || ct.stunTimer > 0;
      ctx.save();
      ctx.translate(ct.x, ct.y);

      const ratio = clamp(ct.life / ct.maxLife, 0, 1);
      const rg = ctx.createRadialGradient(0, 0, 4, 0, 0, 32);
      rg.addColorStop(0, immobile ? 'rgba(34, 211, 238, 0.48)' : 'rgba(251, 191, 36, 0.42)');
      rg.addColorStop(1, 'rgba(255,255,255,0)');
      ctx.fillStyle = rg;
      ctx.beginPath(); ctx.arc(0, 0, 32, 0, Math.PI * 2); ctx.fill();

      ctx.strokeStyle = immobile ? '#22D3EE' : ct.color;
      ctx.lineWidth = 2.8;
      ctx.beginPath();
      ctx.arc(0, 0, ct.r + 7, -Math.PI * 0.5, -Math.PI * 0.5 + Math.PI * 2 * ratio);
      ctx.stroke();

      ctx.rotate(ct.angle);
      if (ct.id === 'butterfly') {
        const flap = 0.45 + Math.abs(Math.sin(ct.wingPhase)) * 0.65;
        ctx.fillStyle = '#F472B6';
        ctx.strokeStyle = OUTLINE_COL;
        ctx.lineWidth = 2.2;
        ctx.beginPath();
        ctx.ellipse(-2, -10 * flap, 11, 7 * flap, -0.3, 0, Math.PI * 2);
        ctx.ellipse(-2, 10 * flap, 11, 7 * flap, 0.3, 0, Math.PI * 2);
        ctx.fill(); ctx.stroke();
        ctx.fillStyle = '#FDE047';
        ctx.beginPath();
        ctx.ellipse(-8, -7 * flap, 6, 4.5 * flap, -0.2, 0, Math.PI * 2);
        ctx.ellipse(-8, 7 * flap, 6, 4.5 * flap, 0.2, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = OUTLINE_COL;
        roundRectPath(ctx, -8, -2.5, 16, 5, 2.5);
        ctx.fill();
      } else if (ct.id === 'mouse') {
        ctx.fillStyle = '#FBBF24';
        ctx.strokeStyle = OUTLINE_COL;
        ctx.lineWidth = 2.4;
        ctx.beginPath(); ctx.ellipse(0, 0, 14, 10, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '#FDA4AF';
        ctx.beginPath(); ctx.arc(6, -8, 4.6, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.beginPath(); ctx.arc(6, 8, 4.6, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.fillStyle = OUTLINE_COL;
        ctx.beginPath(); ctx.arc(9, -3.2, 1.8, 0, Math.PI * 2); ctx.arc(9, 3.2, 1.8, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = '#FB7185';
        ctx.beginPath(); ctx.arc(14, 0, 2.5, 0, Math.PI * 2); ctx.fill();
        ctx.strokeStyle = OUTLINE_COL;
        ctx.lineWidth = 2;
        ctx.beginPath(); ctx.moveTo(-14, 0); ctx.quadraticCurveTo(-21, Math.sin(ct.wingPhase) * 6, -24, 0); ctx.stroke();
      } else {
        ctx.rotate(-ct.angle + this.time * 2.4);
        this._drawStarShape(ctx, 0, 0, 5, 16, 8, '#38BDF8', '#FFFFFF', 2.6);
        ctx.fillStyle = OUTLINE_COL;
        ctx.beginPath(); ctx.arc(-3.5, -1, 1.8, 0, Math.PI * 2); ctx.arc(3.5, -1, 1.8, 0, Math.PI * 2); ctx.fill();
      }

      if (this.buffs.freeze > 0) {
        ctx.rotate(-ct.angle);
        ctx.fillStyle = 'rgba(103, 232, 249, 0.34)';
        ctx.strokeStyle = '#67E8F9';
        ctx.lineWidth = 2.5;
        ctx.beginPath(); ctx.arc(0, 0, ct.r + 3, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      } else if (ct.stunTimer > 0) {
        ctx.rotate(-ct.angle);
        for (let k = 0; k < 3; k++) {
          const sa = this.time * 6 + (k * Math.PI * 2) / 3;
          this._drawStarShape(ctx, Math.cos(sa) * 18, Math.sin(sa) * 14, 4, 4.5, 2, '#FDE047', OUTLINE_COL, 1.1);
        }
      }
      ctx.restore();
    }

    _drawMouseReticle(ctx, scene) {
      const mx = this.mouse.x;
      const my = this.mouse.y;
      ctx.save();
      ctx.strokeStyle = scene.dark ? 'rgba(255, 255, 255, 0.36)' : 'rgba(58, 43, 40, 0.25)';
      ctx.lineWidth = 2;
      ctx.setLineDash([4, 4]);
      ctx.beginPath();
      ctx.arc(mx, my, this.boosting ? 13 : 9.5, 0, Math.PI * 2);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.fillStyle = this.boosting ? '#F59E0B' : scene.accent;
      ctx.globalAlpha = 0.72;
      ctx.beginPath(); ctx.arc(mx, my, 3.2, 0, Math.PI * 2); ctx.fill();
      ctx.restore();
    }

    // =========================================================================
    // Redesigned Chubby, Balanced, Storybook-Plush Pet Snake Renderer!
    // =========================================================================

    _drawPetSnake(ctx, skin) {
      const segs = this.segments;
      if (!segs || segs.length === 0) return;

      const isGhost = this.buffs.ghost > 0;
      const isRainbow = this.buffs.rainbow > 0;
      const invulnBlink = this.invulnTimer > 0 && Math.floor(this.invulnTimer * 14) % 2 === 0;

      ctx.save();
      if (isGhost) ctx.globalAlpha = 0.64;
      else if (invulnBlink) ctx.globalAlpha = 0.58;

      // Golden Chibi Proportions: plush plump neck -> harmonious full torso -> cute rounded rump!
      const n = segs.length;
      const radii = new Array(n);
      for (let i = 0; i < n; i++) {
        const frac = i / Math.max(1, n - 1);
        if (i === 0) radii[i] = 18.2;
        else if (i === 1) radii[i] = 16.4;
        else radii[i] = lerp(16.0, 11.0, Math.pow(frac, 1.35));
      }

      const pts = segs.map((s, i) => {
        if (i === 0) return { x: s.x, y: s.y, angle: s.angle };
        const amp = Math.min(2.1, i * 0.20) * (this.phase === 'gameover' ? 0 : 1);
        const wave = Math.sin(this.distTraveled * 0.052 - i * 0.55) * amp;
        return {
          x: s.x - Math.sin(s.angle) * wave,
          y: s.y + Math.cos(s.angle) * wave,
          angle: s.angle
        };
      });

      // 1. Soft Continuous Plush Drop Shadow
      ctx.save();
      ctx.strokeStyle = 'rgba(35, 25, 20, 0.17)';
      ctx.lineCap = 'round';
      ctx.lineJoin = 'round';
      for (let i = n - 1; i >= 1; i--) {
        ctx.lineWidth = (radii[i] + radii[i - 1]) + 4;
        ctx.beginPath();
        ctx.moveTo(pts[i].x + 3, pts[i].y + 5.5);
        ctx.lineTo(pts[i - 1].x + 3, pts[i - 1].y + 5.5);
        ctx.stroke();
      }
      ctx.restore();

      // 2. Species-specific Animated Wagging Tail at Rear
      this._drawSpeciesTail(ctx, skin, pts[n - 1], radii[n - 1], isRainbow);

      // 3. Cute Pillowy Bean-Paws at Shoulders & Haunches!
      const frontIdx = Math.min(n - 1, 2);
      const hindIdx = Math.min(n - 1, Math.max(4, Math.floor(n * 0.72)));
      this._drawPawPair(ctx, skin, pts[frontIdx], radii[frontIdx], 0);
      if (n >= 7) this._drawPawPair(ctx, skin, pts[hindIdx], radii[hindIdx], Math.PI);

      // 4. Silky Continuous Plush Outer Outline Pass (zero bumpy seams!)
      const outCol = isGhost ? '#7E22CE' : OUTLINE_COL;
      ctx.strokeStyle = outCol;
      ctx.lineCap = 'round';
      ctx.lineJoin = 'round';
      for (let i = n - 1; i >= 1; i--) {
        ctx.lineWidth = (radii[i] + radii[i - 1]) + 5.8;
        ctx.beginPath();
        ctx.moveTo(pts[i].x, pts[i].y);
        ctx.lineTo(pts[i - 1].x, pts[i - 1].y);
        ctx.stroke();
      }

      // 5. Silky Continuous Fur Fill Pass (with Giant Panda iconic shoulder bolero!)
      for (let i = n - 1; i >= 1; i--) {
        let segCol = skin.coat;
        if (isRainbow) {
          segCol = `hsl(${(this.time * 240 - i * 16) % 360}, 88%, 70%)`;
        } else if (skin.id === 'giant_panda') {
          segCol = (i <= 3 || i === n - 1) ? skin.coatDark : skin.coat;
        }
        ctx.strokeStyle = segCol;
        ctx.lineWidth = radii[i] + radii[i - 1];
        ctx.beginPath();
        ctx.moveTo(pts[i].x, pts[i].y);
        ctx.lineTo(pts[i - 1].x, pts[i - 1].y);
        ctx.stroke();
      }

      // 6. Soft Cel-Shaded Dorsal Fur Sheen Ribbon
      if (n >= 3) {
        ctx.save();
        ctx.strokeStyle = skin.id === 'giant_panda' ? 'rgba(255, 255, 255, 0.16)' : 'rgba(255, 255, 255, 0.28)';
        ctx.lineCap = 'round';
        ctx.lineJoin = 'round';
        for (let i = n - 1; i >= 2; i--) {
          if (skin.id === 'giant_panda' && i <= 3) continue;
          ctx.lineWidth = Math.max(4, radii[i] * 0.56);
          ctx.beginPath();
          ctx.moveTo(pts[i].x - 2.2, pts[i].y - 3.0);
          ctx.lineTo(pts[i - 1].x - 2.2, pts[i - 1].y - 3.0);
          ctx.stroke();
        }
        ctx.restore();
      }

      // 7. Delicate Species Back Markings & Collars
      if (!isRainbow) {
        for (let i = n - 1; i >= 1; i--) {
          const p = pts[i];
          const r = radii[i];
          ctx.save();
          ctx.translate(p.x, p.y);
          ctx.rotate(p.angle);
          if (skin.id === 'cat' && i >= 3 && i % 3 === 0) {
            ctx.strokeStyle = skin.coatDark;
            ctx.lineWidth = 3.0;
            ctx.lineCap = 'round';
            ctx.globalAlpha *= 0.78;
            ctx.beginPath();
            ctx.moveTo(-1, -r * 0.58);
            ctx.quadraticCurveTo(3.8, 0, -1, r * 0.58);
            ctx.stroke();
          } else if (skin.id === 'dog' && i === 2) {
            // Fluffy Shiba cream shoulder cape accent!
            ctx.fillStyle = skin.belly;
            ctx.globalAlpha *= 0.72;
            ctx.beginPath();
            ctx.ellipse(2, 0, r * 0.44, r * 0.76, 0, 0, Math.PI * 2);
            ctx.fill();
          } else if (skin.id === 'rabbit' && i === 2) {
            // Dainty coral-pink satin neck bow + golden bell!
            ctx.fillStyle = skin.ribbon;
            ctx.strokeStyle = OUTLINE_COL;
            ctx.lineWidth = 2.0;
            ctx.beginPath();
            ctx.ellipse(-2, -10.5, 7.2, 4.8, -0.35, 0, Math.PI * 2);
            ctx.ellipse(-2, 10.5, 7.2, 4.8, 0.35, 0, Math.PI * 2);
            ctx.fill(); ctx.stroke();
            ctx.fillStyle = '#FACC15';
            ctx.beginPath(); ctx.arc(0, 0, 3.8, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
          } else if (skin.id === 'red_panda' && i >= 3 && i % 4 === 0) {
            ctx.fillStyle = skin.coatLight;
            ctx.globalAlpha *= 0.72;
            ctx.beginPath();
            ctx.ellipse(0, 0, r * 0.34, r * 0.74, 0, 0, Math.PI * 2);
            ctx.fill();
          }
          ctx.restore();
        }
      }

      // 8. Redesigned Chubby, Irresistibly Cute Pet Head!
      this._drawPetHead(ctx, skin, pts[0], isRainbow, isGhost);

      // 9. Active Buff Auras around Head
      if (this.buffs.shield > 0) {
        const pulse = 1 + Math.sin(this.time * 7) * 0.05;
        ctx.save();
        ctx.translate(pts[0].x, pts[0].y);
        ctx.scale(pulse, pulse);
        const sg = ctx.createRadialGradient(-7, -7, 4, 0, 0, 31);
        sg.addColorStop(0, 'rgba(255, 255, 255, 0.50)');
        sg.addColorStop(0.65, 'rgba(52, 211, 153, 0.22)');
        sg.addColorStop(1, 'rgba(56, 189, 248, 0.45)');
        ctx.fillStyle = sg;
        ctx.strokeStyle = 'rgba(167, 243, 208, 0.94)';
        ctx.lineWidth = 2.6;
        ctx.beginPath(); ctx.arc(0, 0, 30, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.restore();
      }
      if (this.buffs.magnet > 0) {
        ctx.save();
        ctx.translate(pts[0].x, pts[0].y);
        ctx.strokeStyle = 'rgba(244, 63, 94, 0.44)';
        ctx.lineWidth = 2;
        ctx.setLineDash([7, 7]);
        ctx.rotate(this.time * 2.2);
        ctx.beginPath(); ctx.arc(0, 0, 44 + Math.sin(this.time * 8) * 3, 0, Math.PI * 2); ctx.stroke();
        ctx.setLineDash([]);
        ctx.restore();
      }

      ctx.restore();
    }

    _drawPawPair(ctx, skin, seg, r, phaseOffset) {
      if (!seg) return;
      const stride = Math.sin(this.distTraveled * 0.088 + phaseOffset) * 3.6;
      ctx.save();
      ctx.translate(seg.x, seg.y);
      ctx.rotate(seg.angle);
      ctx.strokeStyle = OUTLINE_COL;
      ctx.lineWidth = 2.3;

      [-1, 1].forEach((side) => {
        const px = side === -1 ? stride : -stride;
        const py = side * (r + 2.4);
        ctx.fillStyle = skin.paw;
        ctx.beginPath();
        ctx.ellipse(px, py, 6.2, 4.8, side * (-0.22), 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
        // Cute tiny paw-pad bean hint!
        ctx.fillStyle = skin.pawPad || skin.earInner;
        ctx.beginPath();
        ctx.arc(px + 2.2, py + side * 0.6, 1.8, 0, Math.PI * 2);
        ctx.fill();
      });
      ctx.restore();
    }

    _drawSpeciesTail(ctx, skin, tailSeg, r, isRainbow) {
      if (!tailSeg) return;
      const wag = Math.sin(this.time * (this.boosting ? 14 : 7.2)) * 0.42;
      ctx.save();
      ctx.translate(tailSeg.x, tailSeg.y);
      ctx.rotate(tailSeg.angle + Math.PI + wag);
      ctx.strokeStyle = OUTLINE_COL;
      ctx.lineWidth = 2.6;

      if (skin.id === 'cat') {
        ctx.lineCap = 'round';
        ctx.strokeStyle = OUTLINE_COL;
        ctx.lineWidth = 12;
        ctx.beginPath(); ctx.moveTo(0, 0); ctx.quadraticCurveTo(14, 9, 24, -4); ctx.stroke();
        ctx.strokeStyle = isRainbow ? '#F472B6' : skin.coat;
        ctx.lineWidth = 7.2;
        ctx.stroke();
        ctx.fillStyle = skin.belly;
        ctx.beginPath(); ctx.arc(24, -4, 4.0, 0, Math.PI * 2); ctx.fill();
      } else if (skin.id === 'dog') {
        // Fluffy curled cinnamon-roll Shiba tail!
        ctx.fillStyle = isRainbow ? '#FBBF24' : skin.coatLight;
        ctx.beginPath(); ctx.arc(11, 0, 9.5, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.fillStyle = skin.belly;
        ctx.beginPath(); ctx.arc(12, 0, 5.2, 0, Math.PI * 2); ctx.fill();
        ctx.strokeStyle = skin.coatDark;
        ctx.lineWidth = 2.0;
        ctx.beginPath(); ctx.arc(11, 0, 4.6, 0.25, Math.PI * 1.65); ctx.stroke();
      } else if (skin.id === 'rabbit') {
        // Big fluffy cloud-puff pom-pom bunny tail!
        ctx.fillStyle = '#FFFFFF';
        ctx.beginPath(); ctx.arc(10, 0, 9.2, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.fillStyle = 'rgba(255, 228, 240, 0.55)';
        ctx.beginPath(); ctx.arc(12, 2, 5.5, 0, Math.PI * 2); ctx.fill();
      } else if (skin.id === 'red_panda') {
        // Big glorious plush ringed Red Panda tail!
        ctx.fillStyle = isRainbow ? '#FB923C' : skin.coat;
        ctx.beginPath(); ctx.ellipse(17, 0, 17, 9.2, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.fillStyle = '#FFF4E2';
        [10, 19].forEach((rx) => {
          ctx.beginPath(); ctx.ellipse(rx, 0, 2.8, 7.6, 0, 0, Math.PI * 2); ctx.fill();
        });
        ctx.fillStyle = skin.belly;
        ctx.beginPath(); ctx.arc(31, 0, 4.8, 0, Math.PI * 2); ctx.fill();
      } else {
        // Plump round Giant Panda stub tail
        ctx.fillStyle = skin.coatDark;
        ctx.beginPath(); ctx.arc(9, 0, 7.2, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      }
      ctx.restore();
    }

    _drawPetHead(ctx, skin, headSeg, isRainbow, isGhost) {
      const chompBoost = this.chompTimer > 0 ? Math.sin((this.chompTimer / 0.28) * Math.PI) * 0.14 : 0;
      const cryPuff = this.cryPuffTimer > 0 ? Math.sin((this.cryPuffTimer / 0.42) * Math.PI) * 0.11 : 0;
      const sx = 1 + chompBoost - cryPuff * 0.4;
      const sy = 1 - chompBoost * 0.5 + cryPuff;

      ctx.save();
      ctx.translate(headSeg.x, headSeg.y);
      ctx.rotate(headSeg.angle);
      ctx.scale(sx, sy);

      const baseFill = isRainbow ? `hsl(${(this.time * 240) % 360}, 90%, 72%)` : skin.coat;
      const outStroke = isGhost ? '#7E22CE' : OUTLINE_COL;

      // 1. Species Ears behind head (with springy turn lag!)
      this._drawSpeciesEars(ctx, skin, outStroke, this.earLagAngle);

      // 2. Chubby Round Cheek-Wide Chibi Head Silhouette (rx=18.2, ry=20.8 — adorably plump cheeks!)
      ctx.fillStyle = baseFill;
      ctx.strokeStyle = outStroke;
      ctx.lineWidth = 3.0;
      ctx.beginPath();
      ctx.ellipse(0.5, 0, 18.2, 20.8, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();

      // Shiba Inu extra chubby cheek tufts
      if (skin.id === 'dog') {
        ctx.fillStyle = skin.belly;
        ctx.beginPath();
        ctx.ellipse(5, -18.5, 4.2, 3.2, -0.3, 0, Math.PI * 2);
        ctx.ellipse(5, 18.5, 4.2, 3.2, 0.3, 0, Math.PI * 2);
        ctx.fill();
      }

      // Soft warm crown sheen
      ctx.fillStyle = 'rgba(255, 255, 255, 0.30)';
      ctx.beginPath();
      ctx.ellipse(-4.5, -5.5, 7.8, 5.2, -0.35, 0, Math.PI * 2);
      ctx.fill();

      // 3. Detailed Species Face Markings
      if (skin.id === 'cat') {
        // Forehead M tabby stripes
        ctx.strokeStyle = skin.coatDark;
        ctx.lineWidth = 2.4;
        ctx.lineCap = 'round';
        ctx.beginPath();
        ctx.moveTo(-10.5, -5.0); ctx.lineTo(-4.5, -4.0);
        ctx.moveTo(-11.5, 0); ctx.lineTo(-3.5, 0);
        ctx.moveTo(-10.5, 5.0); ctx.lineTo(-4.5, 4.0);
        ctx.stroke();
        // Creamy plump muzzle pads
        ctx.fillStyle = skin.belly;
        ctx.beginPath();
        ctx.ellipse(10.2, 0, 6.4, 9.4, 0, 0, Math.PI * 2);
        ctx.fill();
        // Delicate whiskers
        ctx.strokeStyle = outStroke;
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        ctx.moveTo(9, -11.5); ctx.lineTo(13, -20.5);
        ctx.moveTo(6, -12.5); ctx.lineTo(8, -21.5);
        ctx.moveTo(9, 11.5); ctx.lineTo(13, 20.5);
        ctx.moveTo(6, 12.5); ctx.lineTo(8, 21.5);
        ctx.stroke();
      } else if (skin.id === 'dog') {
        // Snowy Shiba cheek mask & signature cream oval eyebrow dots!
        ctx.fillStyle = skin.belly;
        ctx.beginPath();
        ctx.ellipse(8.8, 0, 9.2, 13.8, 0, 0, Math.PI * 2);
        ctx.fill();
        ctx.beginPath();
        ctx.ellipse(-0.5, -7.2, 2.8, 2.1, 0, 0, Math.PI * 2);
        ctx.ellipse(-0.5, 7.2, 2.8, 2.1, 0, 0, Math.PI * 2);
        ctx.fill();
        if (this.boosting || this.chompTimer > 0 || this.cryPuffTimer > 0) {
          ctx.fillStyle = '#FB7185';
          ctx.strokeStyle = outStroke;
          ctx.lineWidth = 1.8;
          ctx.beginPath(); ctx.ellipse(18.5, 0, 4.4, 3.2, 0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        }
      } else if (skin.id === 'red_panda') {
        // Iconic snowy-white cheek flares, muzzle & cream eyebrows!
        ctx.fillStyle = '#FFF9F0';
        ctx.beginPath();
        ctx.ellipse(7.5, -10.5, 6.4, 5.4, 0.25, 0, Math.PI * 2);
        ctx.ellipse(7.5, 10.5, 6.4, 5.4, -0.25, 0, Math.PI * 2);
        ctx.ellipse(12.2, 0, 5.4, 5.8, 0, 0, Math.PI * 2);
        ctx.fill();
        ctx.beginPath();
        ctx.arc(0, -6.4, 2.5, 0, Math.PI * 2);
        ctx.arc(0, 6.4, 2.5, 0, Math.PI * 2);
        ctx.fill();
      } else if (skin.id === 'giant_panda') {
        // Tilted charcoal oval eye patches + cute twin bamboo leaves behind ear!
        ctx.fillStyle = skin.coatDark;
        ctx.beginPath();
        ctx.ellipse(5.8, -8.4, 5.6, 4.9, -0.35, 0, Math.PI * 2);
        ctx.ellipse(5.8, 8.4, 5.6, 4.9, 0.35, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = '#4ADE80';
        ctx.strokeStyle = outStroke;
        ctx.lineWidth = 1.7;
        ctx.beginPath(); ctx.ellipse(-9, -16, 6.4, 3.0, -0.55, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        ctx.beginPath(); ctx.ellipse(-5, -19, 4.8, 2.4, -0.2, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
      }

      // 4. Rosy Soft Pastel Cheeks
      ctx.fillStyle = skin.cheek;
      ctx.beginPath();
      ctx.ellipse(8.8, -13.6, 3.8, 2.6, 0, 0, Math.PI * 2);
      ctx.ellipse(8.8, 13.6, 3.8, 2.6, 0, 0, Math.PI * 2);
      ctx.fill();

      // 5. Big Sparkling Expressive Chibi Eyes
      const blinkClosed = this.blinkProgress > 0.6 && this.blinkProgress < 2.5;
      const isHappy = this.chompTimer > 0.05 || this.cryPuffTimer > 0.14;
      const isDizzy = this.phase === 'gameover';
      const isFever = this.buffs.rainbow > 0 || this.buffs.speed > 0 || this.combo >= 4;

      const eyeX = 6.2;
      const eyeYOff = 8.2;

      if (isDizzy) {
        ctx.strokeStyle = skin.id === 'giant_panda' ? '#FFFFFF' : outStroke;
        ctx.lineWidth = 2.4;
        ctx.lineCap = 'round';
        [-eyeYOff, eyeYOff].forEach((ey) => {
          ctx.beginPath();
          ctx.moveTo(eyeX - 2.6, ey - 2.6); ctx.lineTo(eyeX + 2.6, ey + 2.6);
          ctx.moveTo(eyeX + 2.6, ey - 2.6); ctx.lineTo(eyeX - 2.6, ey + 2.6);
          ctx.stroke();
        });
        for (let k = 0; k < 3; k++) {
          const sa = this.time * 5 + (k * Math.PI * 2) / 3;
          this._drawStarShape(ctx, Math.cos(sa) * 23, Math.sin(sa) * 18, 4, 5.2, 2.4, '#FDE047', outStroke, 1.3);
        }
      } else if (isHappy || blinkClosed) {
        ctx.strokeStyle = skin.id === 'giant_panda' ? '#FFFFFF' : outStroke;
        ctx.lineWidth = 2.5;
        ctx.lineCap = 'round';
        [-eyeYOff, eyeYOff].forEach((ey) => {
          ctx.beginPath();
          ctx.arc(eyeX, ey, 3.4, -Math.PI * 0.65, Math.PI * 0.65);
          ctx.stroke();
        });
      } else {
        const useMouseLook = this.mouse.inside && !this.keySteerActive;
        const lookAng = useMouseLook
          ? wrapAngle(Math.atan2(this.mouse.y - headSeg.y, this.mouse.x - headSeg.x) - headSeg.angle)
          : 0;
        const lx = Math.cos(lookAng) * 1.1;
        const ly = Math.sin(lookAng) * 1.1;
        [-eyeYOff, eyeYOff].forEach((ey) => {
          ctx.fillStyle = skin.id === 'giant_panda' ? '#18181B' : (skin.id === 'rabbit' ? '#4A1D2C' : '#261C1A');
          ctx.beginPath(); ctx.arc(eyeX, ey, 4.1, 0, Math.PI * 2); ctx.fill();
          if (skin.id === 'giant_panda') {
            ctx.strokeStyle = 'rgba(255,255,255,0.68)';
            ctx.lineWidth = 1.2;
            ctx.stroke();
          }
          ctx.fillStyle = isFever ? '#FEF08A' : '#FFFFFF';
          ctx.beginPath(); ctx.arc(eyeX + 1.3 + lx * 0.5, ey - 1.3 + ly * 0.5, 1.65, 0, Math.PI * 2); ctx.fill();
          ctx.beginPath(); ctx.arc(eyeX - 1.2, ey + 1.4, 0.8, 0, Math.PI * 2); ctx.fill();
        });
      }

      // 6. Cute Heart/Button Nose
      ctx.fillStyle = (skin.id === 'cat' || skin.id === 'rabbit') ? '#FB7185' : '#2B211E';
      ctx.beginPath();
      ctx.ellipse(14.5, 0, 2.7, 3.6, 0, 0, Math.PI * 2);
      ctx.fill();

      ctx.restore();
    }

    _drawSpeciesEars(ctx, skin, outStroke, lag) {
      ctx.save();
      ctx.strokeStyle = outStroke;
      ctx.lineWidth = 2.8;

      if (skin.id === 'cat') {
        [-1, 1].forEach((side) => {
          ctx.save();
          ctx.translate(-4.5, side * 15);
          ctx.rotate(side * (-0.36) + lag * 0.65);
          ctx.fillStyle = skin.coat;
          ctx.beginPath();
          ctx.moveTo(-6, -4 * side);
          ctx.quadraticCurveTo(-13.5, 8.5 * side, 5.5, 8.5 * side);
          ctx.closePath();
          ctx.fill(); ctx.stroke();
          ctx.fillStyle = skin.earInner;
          ctx.beginPath();
          ctx.moveTo(-4, -1 * side);
          ctx.quadraticCurveTo(-8.8, 5.8 * side, 2.8, 5.8 * side);
          ctx.closePath();
          ctx.fill();
          ctx.restore();
        });
      } else if (skin.id === 'dog') {
        [-1, 1].forEach((side) => {
          ctx.save();
          ctx.translate(-4.5, side * 15.5);
          ctx.rotate(side * (-0.28) + lag * 0.72);
          ctx.fillStyle = skin.coat;
          ctx.beginPath();
          ctx.ellipse(-3, 2 * side, 8.0, 5.6, side * 0.35, 0, Math.PI * 2);
          ctx.fill(); ctx.stroke();
          ctx.fillStyle = skin.earInner;
          ctx.beginPath();
          ctx.ellipse(-2.5, 2 * side, 4.4, 3.0, side * 0.35, 0, Math.PI * 2);
          ctx.fill();
          ctx.restore();
        });
      } else if (skin.id === 'rabbit') {
        [-1, 1].forEach((side) => {
          ctx.save();
          ctx.translate(-3.5, side * 16);
          ctx.rotate(side * (-0.26) + lag * 1.45);
          ctx.fillStyle = skin.coat;
          ctx.beginPath();
          ctx.ellipse(-10.5, 4 * side, 15.5, 6.6, side * (-0.25), 0, Math.PI * 2);
          ctx.fill(); ctx.stroke();
          ctx.fillStyle = skin.earInner;
          ctx.beginPath();
          ctx.ellipse(-10.5, 4 * side, 10.5, 3.4, side * (-0.25), 0, Math.PI * 2);
          ctx.fill();
          ctx.restore();
        });
      } else if (skin.id === 'red_panda') {
        [-1, 1].forEach((side) => {
          ctx.save();
          ctx.translate(-5.5, side * 16.2);
          ctx.rotate(lag * 0.5);
          ctx.fillStyle = '#FFF9F0';
          ctx.beginPath(); ctx.arc(0, 0, 7.6, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
          ctx.fillStyle = skin.coatDark;
          ctx.beginPath(); ctx.arc(1, 0, 4.0, 0, Math.PI * 2); ctx.fill();
          ctx.restore();
        });
      } else {
        [-1, 1].forEach((side) => {
          ctx.save();
          ctx.translate(-5.5, side * 16.5);
          ctx.rotate(lag * 0.45);
          ctx.fillStyle = skin.coatDark;
          ctx.beginPath(); ctx.arc(0, 0, 8.0, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
          ctx.restore();
        });
      }
      ctx.restore();
    }

    _drawPetPortraitHead(ctx, skin) {
      ctx.save();
      ctx.rotate(-Math.PI * 0.5);
      this._drawSpeciesEars(ctx, skin, OUTLINE_COL, 0);
      ctx.fillStyle = skin.coat;
      ctx.strokeStyle = OUTLINE_COL;
      ctx.lineWidth = 3.0;
      ctx.beginPath();
      ctx.ellipse(0.5, 0, 18.2, 20.8, 0, 0, Math.PI * 2);
      ctx.fill(); ctx.stroke();

      if (skin.id === 'cat') {
        ctx.fillStyle = skin.belly;
        ctx.beginPath(); ctx.ellipse(10.2, 0, 6.4, 9.4, 0, 0, Math.PI * 2); ctx.fill();
      } else if (skin.id === 'dog') {
        ctx.fillStyle = skin.belly;
        ctx.beginPath(); ctx.ellipse(8.8, 0, 9.2, 13.8, 0, 0, Math.PI * 2); ctx.fill();
      } else if (skin.id === 'red_panda') {
        ctx.fillStyle = '#FFF9F0';
        ctx.beginPath();
        ctx.ellipse(7.5, -10.5, 6.4, 5.4, 0.25, 0, Math.PI * 2);
        ctx.ellipse(7.5, 10.5, 6.4, 5.4, -0.25, 0, Math.PI * 2);
        ctx.ellipse(12.2, 0, 5.4, 5.8, 0, 0, Math.PI * 2);
        ctx.fill();
      } else if (skin.id === 'giant_panda') {
        ctx.fillStyle = skin.coatDark;
        ctx.beginPath();
        ctx.ellipse(5.8, -8.4, 5.6, 4.9, -0.35, 0, Math.PI * 2);
        ctx.ellipse(5.8, 8.4, 5.6, 4.9, 0.35, 0, Math.PI * 2);
        ctx.fill();
      }

      ctx.fillStyle = skin.cheek;
      ctx.beginPath();
      ctx.ellipse(8.8, -13.6, 3.8, 2.6, 0, 0, Math.PI * 2);
      ctx.ellipse(8.8, 13.6, 3.8, 2.6, 0, 0, Math.PI * 2);
      ctx.fill();

      [-8.2, 8.2].forEach((ey) => {
        ctx.fillStyle = '#261C1A';
        ctx.beginPath(); ctx.arc(6.2, ey, 4.0, 0, Math.PI * 2); ctx.fill();
        ctx.fillStyle = '#FFFFFF';
        ctx.beginPath(); ctx.arc(7.5, ey - 1.3, 1.6, 0, Math.PI * 2); ctx.fill();
      });

      ctx.fillStyle = (skin.id === 'cat' || skin.id === 'rabbit') ? '#FB7185' : '#2B211E';
      ctx.beginPath(); ctx.ellipse(14.5, 0, 2.7, 3.6, 0, 0, Math.PI * 2); ctx.fill();
      ctx.restore();
    }

    _drawStarShape(ctx, cx, cy, spikes, outerR, innerR, fill, stroke, lineW) {
      let rot = (Math.PI / 2) * 3;
      const step = Math.PI / spikes;
      ctx.beginPath();
      ctx.moveTo(cx, cy - outerR);
      for (let i = 0; i < spikes; i++) {
        ctx.lineTo(cx + Math.cos(rot) * outerR, cy + Math.sin(rot) * outerR);
        rot += step;
        ctx.lineTo(cx + Math.cos(rot) * innerR, cy + Math.sin(rot) * innerR);
        rot += step;
      }
      ctx.closePath();
      ctx.fillStyle = fill;
      ctx.fill();
      if (stroke) {
        ctx.strokeStyle = stroke;
        ctx.lineWidth = lineW || 2;
        ctx.stroke();
      }
    }

    _drawParticles(ctx) {
      for (const p of this.particles) {
        const a = clamp(p.life / p.maxLife, 0, 1);
        ctx.save();
        ctx.globalAlpha = a;
        if (p.shape === 'star') {
          this._drawStarShape(ctx, p.x, p.y, 4, p.r * 1.4, p.r * 0.55, p.color, null, 0);
        } else if (p.shape === 'brick') {
          ctx.translate(p.x, p.y);
          ctx.rotate(p.life * 8);
          ctx.fillStyle = p.color;
          ctx.strokeStyle = OUTLINE_COL;
          ctx.lineWidth = 1.4;
          ctx.fillRect(-p.r, -p.r * 0.72, p.r * 2, p.r * 1.44);
          ctx.strokeRect(-p.r, -p.r * 0.72, p.r * 2, p.r * 1.44);
        } else {
          ctx.fillStyle = p.color;
          ctx.beginPath(); ctx.arc(p.x, p.y, p.r * (0.5 + a * 0.5), 0, Math.PI * 2); ctx.fill();
        }
        ctx.restore();
      }
    }

    _drawAmbientMotes(ctx, scene) {
      ctx.save();
      for (const m of this.ambientMotes) {
        ctx.save();
        ctx.translate(m.x, m.y);
        ctx.rotate(m.rot);
        if (scene.id === 'sakura') {
          ctx.fillStyle = scene.particleColor;
          ctx.globalAlpha = 0.72;
          ctx.beginPath(); ctx.ellipse(0, 0, m.r * 1.4, m.r * 0.72, 0, 0, Math.PI * 2); ctx.fill();
        } else if (scene.id === 'starry') {
          const tw = 0.35 + 0.65 * Math.abs(Math.sin(m.phase));
          ctx.globalAlpha = tw;
          this._drawStarShape(ctx, 0, 0, 4, m.r * 1.1, m.r * 0.35, scene.particleColor, null, 0);
        } else if (scene.id === 'candy') {
          ctx.globalAlpha = 0.45;
          ctx.strokeStyle = '#FFFFFF';
          ctx.fillStyle = scene.particleColor;
          ctx.lineWidth = 1.4;
          ctx.beginPath(); ctx.arc(0, 0, m.r, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        } else {
          ctx.fillStyle = scene.particleColor;
          ctx.globalAlpha = 0.58;
          ctx.beginPath(); ctx.arc(0, 0, m.r * 0.72, 0, Math.PI * 2); ctx.fill();
        }
        ctx.restore();
      }
      ctx.restore();
    }

    _drawPopups(ctx) {
      ctx.save();
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.font = '800 15px "PingFang SC", "Microsoft YaHei", system-ui, sans-serif';
      for (const pop of this.popups) {
        const a = clamp(pop.life / pop.maxLife, 0, 1);
        ctx.globalAlpha = a;
        ctx.lineWidth = 4;
        ctx.strokeStyle = 'rgba(255, 255, 255, 0.94)';
        ctx.strokeText(pop.text, pop.x, pop.y);
        ctx.fillStyle = pop.color;
        ctx.fillText(pop.text, pop.x, pop.y);
      }
      ctx.restore();
    }

    _drawEffectsOverlay(ctx) {
      if (this.buffs.freeze > 0 || this.freezeFlash > 0) {
        const a = Math.max(this.freezeFlash * 0.42, this.buffs.freeze > 0 ? 0.24 : 0);
        const g = ctx.createRadialGradient(WORLD_W * 0.5, WORLD_H * 0.5, WORLD_H * 0.35, WORLD_W * 0.5, WORLD_H * 0.5, WORLD_W * 0.62);
        g.addColorStop(0, 'rgba(34, 211, 238, 0)');
        g.addColorStop(1, `rgba(34, 211, 238, ${a})`);
        ctx.fillStyle = g;
        ctx.fillRect(0, 0, WORLD_W, WORLD_H);
      }
      if (this.buffs.rainbow > 0) {
        ctx.save();
        const hue = (this.time * 180) % 360;
        ctx.strokeStyle = `hsla(${hue}, 92%, 65%, 0.75)`;
        ctx.lineWidth = 5;
        roundRectPath(ctx, ARENA_PAD + 2, ARENA_PAD + 2, WORLD_W - ARENA_PAD * 2 - 4, WORLD_H - ARENA_PAD * 2 - 4, 19);
        ctx.stroke();
        ctx.restore();
      }
      if (this.bannerNotice) {
        const n = this.bannerNotice;
        const a = clamp(Math.min(n.timer * 2.5, (n.maxTimer - n.timer + 0.08) * 6), 0, 1);
        ctx.save();
        ctx.globalAlpha = a;
        ctx.font = '800 14px "PingFang SC", "Microsoft YaHei", system-ui, sans-serif';
        const tw = ctx.measureText(n.text).width + 28;
        const bx = (WORLD_W - tw) * 0.5;
        const by = 52;
        roundRectPath(ctx, bx, by, tw, 30, 15);
        ctx.fillStyle = 'rgba(20, 22, 32, 0.82)';
        ctx.fill();
        ctx.strokeStyle = n.color;
        ctx.lineWidth = 2;
        ctx.stroke();
        ctx.fillStyle = '#FFFFFF';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText(n.text, WORLD_W * 0.5, by + 15.5);
        ctx.restore();
      }
    }

    _drawArenaStatusWidgets(ctx, scene) {
      ctx.save();
      const bx = ARENA_PAD + 12;
      const by = WORLD_H - ARENA_PAD - 26;

      // Boost Stamina Pill (Right-Click / Shift)
      roundRectPath(ctx, bx, by, 108, 18, 9);
      ctx.fillStyle = scene.dark ? 'rgba(15, 23, 42, 0.76)' : 'rgba(255, 253, 248, 0.86)';
      ctx.fill();
      ctx.strokeStyle = scene.dark ? 'rgba(255, 255, 255, 0.22)' : 'rgba(58, 43, 40, 0.22)';
      ctx.lineWidth = 1.5;
      ctx.stroke();

      const fillW = Math.max(6, Math.round(76 * clamp(this.stamina, 0, 1)));
      roundRectPath(ctx, bx + 25, by + 5, fillW, 8, 4);
      ctx.fillStyle = (this.buffs.speed > 0 || this.buffs.rainbow > 0)
        ? '#38BDF8'
        : (this.boosting ? '#F59E0B' : '#10B981');
      ctx.fill();

      ctx.font = '700 10.5px "Segoe UI Emoji", system-ui, sans-serif';
      ctx.fillStyle = scene.dark ? '#F8FAFC' : '#3A2B28';
      ctx.textAlign = 'left';
      ctx.textBaseline = 'middle';
      ctx.fillText('⚡', bx + 7, by + 9.5);

      // Left-Click Tail-Bomb Hint Chip next to stamina bar
      const canBomb = this.targetLength > 5;
      const bombPillX = bx + 116;
      roundRectPath(ctx, bombPillX, by, 108, 18, 9);
      ctx.fillStyle = canBomb
        ? (scene.dark ? 'rgba(234, 88, 12, 0.82)' : 'rgba(255, 247, 237, 0.90)')
        : 'rgba(148, 163, 184, 0.35)';
      ctx.fill();
      ctx.strokeStyle = canBomb ? '#F97316' : 'rgba(148, 163, 184, 0.45)';
      ctx.lineWidth = 1.4;
      ctx.stroke();
      ctx.font = '800 10px "PingFang SC", "Segoe UI Emoji", system-ui, sans-serif';
      ctx.fillStyle = canBomb ? (scene.dark ? '#FFFFFF' : '#C2410C') : '#64748B';
      ctx.textAlign = 'center';
      ctx.fillText(canBomb ? '💣 左键丢尾弹' : '💣 长度需>5', bombPillX + 54, by + 9.5);

      // Active buff countdown chips
      let cx = bombPillX + 116;
      for (const id of Object.keys(this.buffs)) {
        const rem = this.buffs[id];
        if (rem <= 0.05) continue;
        const meta = POWERUP_META[id] || MAGIC_META[id];
        if (!meta) continue;
        const chipW = 74;
        roundRectPath(ctx, cx, by - 1, chipW, 20, 10);
        ctx.fillStyle = 'rgba(20, 22, 32, 0.84)';
        ctx.fill();
        ctx.strokeStyle = meta.color;
        ctx.lineWidth = 1.8;
        ctx.stroke();
        ctx.font = '800 10.5px "PingFang SC", "Segoe UI Emoji", system-ui, sans-serif';
        ctx.fillStyle = '#FFFFFF';
        ctx.textAlign = 'center';
        ctx.fillText(`${meta.short} ${rem.toFixed(1)}s`, cx + chipW * 0.5, by + 9.5);
        cx += chipW + 6;
      }

      if (this.combo >= 2) {
        const cw = 86;
        const rx = WORLD_W - ARENA_PAD - cw - 12;
        roundRectPath(ctx, rx, by - 1, cw, 20, 10);
        ctx.fillStyle = 'rgba(234, 88, 12, 0.92)';
        ctx.fill();
        ctx.fillStyle = '#FFFFFF';
        ctx.font = '800 11.5px "PingFang SC", system-ui, sans-serif';
        ctx.textAlign = 'center';
        ctx.fillText(`🔥 ${this.combo} 连击!`, rx + cw * 0.5, by + 9.5);
      }
      ctx.restore();
    }
  }

  global.SNAKE_SKINS = SNAKE_SKINS;
  global.SNAKE_SCENES = SNAKE_SCENES;
  global.SNAKE_DIFFICULTIES = SNAKE_DIFFICULTIES;
  global.PetSnakeScene = PetSnakeScene;
})(window);

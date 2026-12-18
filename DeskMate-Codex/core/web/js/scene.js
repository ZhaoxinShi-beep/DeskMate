/**
 * DeskMate - 60fps Cartoon Lab & Rigged Character Renderer
 * Faithfully inspired by reference.jpg (high forehead, wavy black hair, big ears,
 * rectangular glasses, iconic half-lidded eyes, signature coral lips with glossy dot,
 * and classic blue plaid collared shirt) inside an interactive cartoon AI Lab.
 */
(function (global) {
  'use strict';

  const W = 960;
  const H = 580;
  const INK = '#16161A';
  const SKIN = '#FFEFE0'; // Exact warm cream skin sampled from reference.jpg

  function lerp(a, b, t) {
    return a + (b - a) * t;
  }

  function clamp(v, min, max) {
    return Math.max(min, Math.min(max, v));
  }

  function hexToRgb(hex) {
    const clean = String(hex || '#16161A').replace('#', '').trim();
    const full = clean.length === 3
      ? clean.split('').map((c) => c + c).join('')
      : clean.padEnd(6, '0').slice(0, 6);
    const num = parseInt(full, 16) || 0;
    return { r: (num >> 16) & 255, g: (num >> 8) & 255, b: num & 255 };
  }

  function parseCssColor(colorStr, fallbackHex = '#4F46E5') {
    if (typeof colorStr === 'string') {
      const s = colorStr.trim();
      if (s.startsWith('#')) return hexToRgb(s);
      const m = s.match(/rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)/i);
      if (m) {
        return {
          r: clamp(parseInt(m[1], 10) || 0, 0, 255),
          g: clamp(parseInt(m[2], 10) || 0, 0, 255),
          b: clamp(parseInt(m[3], 10) || 0, 0, 255)
        };
      }
    }
    return hexToRgb(fallbackHex);
  }

  function rgbToHex(r, g, b) {
    const h = (v) => clamp(Math.round(v), 0, 255).toString(16).padStart(2, '0');
    return `#${h(r)}${h(g)}${h(b)}`;
  }

  function shadeColor(colorStr, factor = 0.85, warmBias = 0) {
    const c = parseCssColor(colorStr);
    if (factor < 1) {
      return rgbToHex(
        c.r * factor + warmBias * 4,
        c.g * factor,
        c.b * factor - warmBias * 3
      );
    }
    const lift = factor - 1;
    return rgbToHex(
      c.r + (255 - c.r) * lift,
      c.g + (255 - c.g) * lift,
      c.b + (255 - c.b) * lift
    );
  }

  function lerpColor(colorA, colorB, t) {
    const a = parseCssColor(colorA, '#EADCCB');
    const b = parseCssColor(colorB, '#EADCCB');
    const r = Math.round(lerp(a.r, b.r, t));
    const g = Math.round(lerp(a.g, b.g, t));
    const bl = Math.round(lerp(a.b, b.b, t));
    return rgbToHex(r, g, bl);
  }

  function roundRectPath(ctx, x, y, w, h, r) {
    const radius = Math.max(0, Math.min(r, w / 2, h / 2));
    ctx.beginPath();
    ctx.moveTo(x + radius, y);
    ctx.arcTo(x + w, y, x + w, y + h, radius);
    ctx.arcTo(x + w, y + h, x, y + h, radius);
    ctx.arcTo(x, y + h, x, y, radius);
    ctx.arcTo(x, y, x + w, y, radius);
    ctx.closePath();
  }

  // Host local-time circadian brightness & sky keyframes (24h wrap-around, C1 smoothstep).
  // Background brightness and window sky strictly follow host local clock — NEVER agent work state.
  const CIRCADIAN_STOPS = [
    // 00:00 深夜 (Midnight)
    { h: 0.0,   wallTop: '#56607E', wallBottom: '#464F6B', skyTop: '#0B132B', skyBottom: '#1C2541', ambientDark: 0.56, warmTint: 0.00, brightLift: 0.00, sunBeamAlpha: 0.00, sunAlpha: 0.00, starAlpha: 1.00, lampAlpha: 1.00 },
    // 04:30 拂晓前 (Pre-dawn)
    { h: 4.5,   wallTop: '#606B8A', wallBottom: '#4E5875', skyTop: '#121D3D', skyBottom: '#2B365E', ambientDark: 0.48, warmTint: 0.04, brightLift: 0.00, sunBeamAlpha: 0.00, sunAlpha: 0.00, starAlpha: 0.85, lampAlpha: 0.90 },
    // 06:15 日出清晨 (Sunrise / Dawn)
    { h: 6.25,  wallTop: '#ECD4C4', wallBottom: '#DDC0AE', skyTop: '#6488C4', skyBottom: '#FDBA8C', ambientDark: 0.18, warmTint: 0.54, brightLift: 0.03, sunBeamAlpha: 0.42, sunAlpha: 0.65, starAlpha: 0.10, lampAlpha: 0.28 },
    // 08:30 上午 (Morning)
    { h: 8.5,   wallTop: '#F6EFE3', wallBottom: '#EADCCB', skyTop: '#6FC2FD', skyBottom: '#D6F0FF', ambientDark: 0.03, warmTint: 0.08, brightLift: 0.10, sunBeamAlpha: 0.78, sunAlpha: 0.95, starAlpha: 0.00, lampAlpha: 0.00 },
    // 12:30 正午 (Midday — Peak Brightness)
    { h: 12.5,  wallTop: '#FCF8F0', wallBottom: '#F2E7D8', skyTop: '#58B6FF', skyBottom: '#E0F4FF', ambientDark: 0.00, warmTint: 0.00, brightLift: 0.18, sunBeamAlpha: 1.00, sunAlpha: 1.00, starAlpha: 0.00, lampAlpha: 0.00 },
    // 15:30 午后 (Afternoon)
    { h: 15.5,  wallTop: '#F8F0E3', wallBottom: '#ECE0CE', skyTop: '#66BDFB', skyBottom: '#D8EEFF', ambientDark: 0.02, warmTint: 0.10, brightLift: 0.10, sunBeamAlpha: 0.82, sunAlpha: 0.95, starAlpha: 0.00, lampAlpha: 0.00 },
    // 17:45 黄昏日落 (Golden Hour Sunset)
    { h: 17.75, wallTop: '#E5C5AC', wallBottom: '#D3AE92', skyTop: '#586CA8', skyBottom: '#FB9262', ambientDark: 0.20, warmTint: 0.66, brightLift: 0.02, sunBeamAlpha: 0.52, sunAlpha: 0.76, starAlpha: 0.08, lampAlpha: 0.36 },
    // 19:30 傍晚暮色 (Dusk / Twilight)
    { h: 19.5,  wallTop: '#8F91AD', wallBottom: '#787A96', skyTop: '#1E2752', skyBottom: '#5B466E', ambientDark: 0.38, warmTint: 0.16, brightLift: 0.00, sunBeamAlpha: 0.00, sunAlpha: 0.00, starAlpha: 0.65, lampAlpha: 0.78 },
    // 21:30 夜晚 (Evening Night)
    { h: 21.5,  wallTop: '#626C8A', wallBottom: '#505A76', skyTop: '#0E1736', skyBottom: '#222E54', ambientDark: 0.51, warmTint: 0.00, brightLift: 0.00, sunBeamAlpha: 0.00, sunAlpha: 0.00, starAlpha: 0.95, lampAlpha: 0.96 },
    // 24:00 Wrap-around (identical to 0.0 for seamless midnight continuity)
    { h: 24.0,  wallTop: '#56607E', wallBottom: '#464F6B', skyTop: '#0B132B', skyBottom: '#1C2541', ambientDark: 0.56, warmTint: 0.00, brightLift: 0.00, sunBeamAlpha: 0.00, sunAlpha: 0.00, starAlpha: 1.00, lampAlpha: 1.00 }
  ];

  // Scenes whose base artwork is inherently dark/nocturnal (modulated gentler at night, lifted gently by day)
  const DARK_BACKDROP_SCENES = new Set([
    'cozy-dorm', 'cyber-tokyo', 'space-station', 'pixel-arcade', 'magic-study', 'starry-camp', 'snow-onsen'
  ]);

  function computeCircadianTheme(hourOverride) {
    let h;
    if (typeof hourOverride === 'number' && Number.isFinite(hourOverride)) {
      h = ((hourOverride % 24) + 24) % 24;
    } else {
      const now = new Date();
      h = now.getHours() + now.getMinutes() / 60 + now.getSeconds() / 3600;
    }

    let a = CIRCADIAN_STOPS[0];
    let b = CIRCADIAN_STOPS[CIRCADIAN_STOPS.length - 1];
    for (let i = 0; i < CIRCADIAN_STOPS.length - 1; i++) {
      if (h >= CIRCADIAN_STOPS[i].h && h <= CIRCADIAN_STOPS[i + 1].h) {
        a = CIRCADIAN_STOPS[i];
        b = CIRCADIAN_STOPS[i + 1];
        break;
      }
    }
    const span = Math.max(0.0001, b.h - a.h);
    const rawT = clamp((h - a.h) / span, 0, 1);
    const t = rawT * rawT * (3 - 2 * rawT); // smoothstep

    let period = 'night';
    if (h >= 5.25 && h < 7.5) period = 'dawn';
    else if (h >= 7.5 && h < 11.25) period = 'morning';
    else if (h >= 11.25 && h < 14.5) period = 'noon';
    else if (h >= 14.5 && h < 17.0) period = 'afternoon';
    else if (h >= 17.0 && h < 19.0) period = 'sunset';
    else if (h >= 19.0 && h < 21.0) period = 'evening';

    return {
      hour: h,
      period,
      sunProgress: clamp((h - 5.5) / 13.0, 0, 1),
      wallTop: lerpColor(a.wallTop, b.wallTop, t),
      wallBottom: lerpColor(a.wallBottom, b.wallBottom, t),
      skyTop: lerpColor(a.skyTop, b.skyTop, t),
      skyBottom: lerpColor(a.skyBottom, b.skyBottom, t),
      ambientDark: lerp(a.ambientDark, b.ambientDark, t),
      warmTint: lerp(a.warmTint, b.warmTint, t),
      brightLift: lerp(a.brightLift, b.brightLift, t),
      sunBeamAlpha: lerp(a.sunBeamAlpha, b.sunBeamAlpha, t),
      sunAlpha: lerp(a.sunAlpha, b.sunAlpha, t),
      starAlpha: lerp(a.starAlpha, b.starAlpha, t),
      lampAlpha: lerp(a.lampAlpha, b.lampAlpha, t)
    };
  }

  class LabAvatarScene {
    constructor(canvas, sfx) {
      this.canvas = canvas;
      this.ctx = canvas ? canvas.getContext('2d') : null;
      this.sfx = sfx;

      this.state = 'idle';
      this.prevState = 'idle';
      this.stateTime = 0;
      this.time = 0;
      this.progress = 0;
      this.intensity = 1.0;

      // Host local-time circadian lighting palette (completely independent of agent work state!)
      this._debugHourOverride = null;
      this._circadianRefreshTimer = 1.0;
      this._circadianTarget = computeCircadianTheme();
      this.theme = { ...this._circadianTarget };

      // Spring / micro-animation state
      this.pointer = { x: W * 0.5, y: H * 0.5, active: false };
      this.gaze = { x: 0, y: 0 };
      this.blinkTimer = 2.6;
      this.blinkProgress = 0;
      this.pokeTimer = 0;
      this.pokeScale = 0;
      this.duckBounce = 0;
      this.duckSquash = 0;
      this.rackShake = 0;
      this.rackSquash = 0;
      this.cameraShake = 0;
      this.glassesGlare = 0;
      this.glassesPushTimer = 0;
      this.coffeeSipTimer = 0;
      this.idleGagCooldown = 5.5;
      this.keyClickTimer = 0;
      this.safeDays = 42;
      this.whiteboardSeed = 0;

      // Dynamic character X position (rolls on swivel chair toward duck or GPU chassis!)
      this.charX = 472;

      // Physical choreographed action states
      this.duckAction = { active: false, t: 0, duration: 1.55, lastHit: -1 };
      this.rackAction = { active: false, mode: 'kick', t: 0, duration: 1.95, lastHit: -1 };
      this.rackClickToggle = false;
      this.debugLastHit = -1;
      // Scene-specific Backbone interactive prop state
      this.sceneAction = { active: false, prop: null, t: 0, duration: 1.55 };
      this.propBounce = {};

      // Brand-new interactive animations & timers
      this.ramenTimer = 0;
      this.stretchTimer = 0;
      this.danceTimer = 0;
      this.petTimer = 0;
      this.fileDragHover = false;
      this.pageFlipTimer = 0;
      this.pomodoro = { active: false, remainingSec: 0 };

      // Head-petting gesture detector (rub mouse left-right on his head!)
      this._petTracker = { lastX: 0, lastDir: 0, flips: 0, lastTime: 0 };

      // Multi-session floating cloud briefings (sorted by zOrder, active cloud floats on top!)
      this.sessions = [];
      this.activeSessionId = null;
      this.hoveredSessionId = null;
      this.cloudRects = [];
      this.cloudScaleMap = {};
      this.cloudPosMap = {};
      this.onSessionClick = null;
      this.onSessionContextMenu = null;

      // Smooth damped rig state & elastic state-change pop for silky Live2D-like transitions
      this.rigSmooth = { bodyY: 0, bodyTilt: 0, headY: 0, headTilt: 0, chairTilt: 0 };
      this.statePop = 0;
      this.trophyBounce = 0;

      // DeskMate multi-character, multi-scene, Open Pack & modular feature state
      this.characterId = 'lab-leader';
      this.sceneId = 'ai-lab';
      this.customAvatarImg = null;
      this.customAvatarReady = false;
      this.customAvatarSrc = null;
      this.customSceneImg = null;
      this.customSceneReady = false;
      this.customSceneSrc = null;
      this.stickyNote = '';
      this.dnd = false;
      this.unifiedCustomArms = true;
      this.snapshotFlash = 0;
      this.packs = {};
      this._packImages = {};
      this._packShoulderAnchors = null;
      this._armIkSmooth = {
        left: { shoulder: 0.25, elbow: 0.35, stretch: 1.0, init: false },
        right: { shoulder: 0.25, elbow: 0.35, stretch: 1.0, init: false }
      };
      this._lastHandSockets = { left: null, right: null };
      this._poseCrossfade = { prevUrl: null, curUrl: null, alpha: 1.0 };
      this.customAnim = null;
      this.modules = {
        workStates: true,
        sessionClouds: true,
        physicalGags: true,
        fileDrop: true,
        pomodoro: true,
        stickyNote: true,
        sfx: true
      };

      // Subtle floating dust motes / fireflies inside window sunbeams
      this.dustMotes = [];
      for (let i = 0; i < 18; i++) {
        this.dustMotes.push({
          x: 60 + ((i * 71) % 720),
          y: 70 + ((i * 43) % 330),
          r: 1.4 + (i % 3) * 0.9,
          phase: i * 1.3,
          speed: 6 + (i % 4) * 3
        });
      }

      // Pixel-faithful head cutout image from reference.jpg (embedded via js/head-asset.js)
      this.headImg = null;
      this.headReady = false;
      this.headMeta = global.REFERENCE_HEAD_META || null;
      if (global.REFERENCE_HEAD_DATA_URI) {
        const img = new Image();
        img.onload = () => {
          this.headImg = img;
          this.headReady = true;
        };
        img.src = global.REFERENCE_HEAD_DATA_URI;
      }

      // DVD bouncing screensaver coordinates for sleeping mode
      this.dvd = { x: 40, y: 35, vx: 38, vy: 28 };

      // Speech bubble
      this.bubble = {
        text: '',
        shownChars: 0,
        timer: 0,
        maxDuration: 6,
        scale: 0
      };

      // Particles & dynamic flying props
      this.particles = [];
      this._initAmbientClouds();

      // Pre-built blue plaid shirt pattern
      this.plaidPattern = this._createPlaidPattern();

      // Hit boxes for playful click interactions
      this.hitboxes = {
        head: { x: 472, y: 248, r: 82 },
        duck: { x: 294, y: 422, r: 34 },
        mug: { x: 646, y: 422, r: 34 },
        rack: { x: 755, y: 158, w: 174, h: 285 },
        whiteboard: { x: 274, y: 30, w: 396, h: 205 }
      };

      this._bindEvents();
      this._lastFrame = performance.now();
      this._rafId = null;
      this.resize();
      this.start();
    }

    _createPlaidPattern() {
      const pCanvas = document.createElement('canvas');
      pCanvas.width = 40;
      pCanvas.height = 40;
      const pctx = pCanvas.getContext('2d');

      // Exact blue plaid vibe from reference.jpg: medium blue base, navy stripes, sky highlights, white grid
      pctx.fillStyle = '#3B6DB3';
      pctx.fillRect(0, 0, 40, 40);

      // Horizontal bands
      pctx.fillStyle = 'rgba(26, 56, 108, 0.72)';
      pctx.fillRect(0, 0, 40, 12);
      pctx.fillStyle = 'rgba(138, 186, 238, 0.65)';
      pctx.fillRect(0, 18, 40, 8);
      pctx.fillStyle = 'rgba(235, 245, 255, 0.75)';
      pctx.fillRect(0, 29, 40, 4);

      // Vertical bands (cross-weave)
      pctx.fillStyle = 'rgba(26, 56, 108, 0.58)';
      pctx.fillRect(0, 0, 12, 40);
      pctx.fillStyle = 'rgba(138, 186, 238, 0.55)';
      pctx.fillRect(18, 0, 8, 40);
      pctx.fillStyle = 'rgba(235, 245, 255, 0.68)';
      pctx.fillRect(29, 0, 4, 40);

      return this.ctx ? this.ctx.createPattern(pCanvas, 'repeat') : '#3B6DB3';
    }

    _initAmbientClouds() {
      this.clouds = [
        { x: 40, y: 78, s: 0.9, v: 9 },
        { x: 145, y: 112, s: 0.7, v: 6 },
        { x: 210, y: 68, s: 0.8, v: 11 }
      ];
      this.stars = [];
      for (let i = 0; i < 24; i++) {
        this.stars.push({
          x: 42 + ((i * 37) % 196),
          y: 44 + ((i * 53) % 128),
          r: 1.2 + (i % 3) * 0.8,
          phase: i * 0.9
        });
      }
    }

    _bindEvents() {
      if (!this.canvas) return;
      const toSceneCoords = (clientX, clientY) => {
        const rect = this.canvas.getBoundingClientRect();
        const scale = Math.max(0.001, Math.min(rect.width / W, rect.height / H));
        const offsetX = (rect.width - W * scale) * 0.5;
        const offsetY = (rect.height - H * scale) * 0.5;
        return {
          x: (clientX - rect.left - offsetX) / scale,
          y: (clientY - rect.top - offsetY) / scale
        };
      };

      this.canvas.addEventListener('pointermove', (e) => {
        const pt = toSceneCoords(e.clientX, e.clientY);
        this.pointer.x = pt.x;
        this.pointer.y = pt.y;
        this.pointer.active = true;

        // Detect playful head-petting (rubbing left/right across his head!)
        if (Math.hypot(pt.x - this.charX, pt.y - this.hitboxes.head.y) <= this.hitboxes.head.r + 6) {
          const dx = pt.x - this._petTracker.lastX;
          if (Math.abs(dx) > 9) {
            const dir = dx > 0 ? 1 : -1;
            const now = performance.now();
            if (now - this._petTracker.lastTime > 900) {
              this._petTracker.flips = 0;
            }
            if (this._petTracker.lastDir !== 0 && dir !== this._petTracker.lastDir) {
              this._petTracker.flips += 1;
              if (this._petTracker.flips >= 4 && this.petTimer <= 0.2) {
                this._petTracker.flips = 0;
                this.triggerReaction('pet_head');
              }
            }
            this._petTracker.lastDir = dir;
            this._petTracker.lastX = pt.x;
            this._petTracker.lastTime = now;
          }
        }

        // Hover highlight for session clouds & interactive props
        const hit = this._hitTest(pt.x, pt.y);
        this.hoveredSessionId = (hit && typeof hit === 'object' && hit.kind === 'cloud') ? hit.session.id : null;
        this.canvas.style.cursor = hit ? 'pointer' : 'default';
      });

      this.canvas.addEventListener('pointerleave', () => {
        this.pointer.active = false;
        this.hoveredSessionId = null;
      });

      this.canvas.addEventListener('pointerdown', (e) => {
        if (e.button !== 0) return;
        const pt = toSceneCoords(e.clientX, e.clientY);
        const hit = this._hitTest(pt.x, pt.y);
        if (hit) {
          // Subtle tactile cartoon click ripple at exact tap point!
          this._spawnTapRipple(pt.x, pt.y);
        }
        if (hit && typeof hit === 'object' && hit.kind === 'cloud') {
          if (typeof this.onSessionClick === 'function') {
            this.onSessionClick(hit.session);
          }
          return;
        }
        if (!this.modules.physicalGags) return;
        if (hit && typeof hit === 'object' && hit.kind === 'scene_prop') {
          this.triggerSceneProp(hit.prop.id);
        } else if (hit === 'head') {
          this.triggerReaction('poke');
        } else if (hit === 'duck') {
          this.triggerReaction('duck');
        } else if (hit === 'mug') {
          this.triggerReaction('coffee');
        } else if (hit === 'rack') {
          // Alternate between slapping and kicking the GPU chassis on each click!
          this.rackClickToggle = !this.rackClickToggle;
          this.triggerReaction(this.rackClickToggle ? 'kick_rack' : 'slap_rack');
        } else if (hit === 'whiteboard') {
          this.triggerReaction('whiteboard');
        }
      });

      this.canvas.addEventListener('contextmenu', (e) => {
        const pt = toSceneCoords(e.clientX, e.clientY);
        const hit = this._hitTest(pt.x, pt.y);
        if (hit && typeof hit === 'object' && hit.kind === 'cloud') {
          e.preventDefault();
          e.stopPropagation();
          if (typeof this.onSessionContextMenu === 'function') {
            this.onSessionContextMenu(hit.session, e.clientX, e.clientY);
          }
        }
      });

      global.addEventListener('resize', () => this.resize());
    }

    _hitTest(x, y) {
      // Check floating session clouds FIRST in reverse draw order (frontmost cloud wins!)
      for (let i = this.cloudRects.length - 1; i >= 0; i--) {
        const cr = this.cloudRects[i];
        if (x >= cr.x && x <= cr.x + cr.w && y >= cr.y && y <= cr.y + cr.h) {
          return { kind: 'cloud', session: cr.session };
        }
      }
      const dist = (ax, ay, bx, by) => Math.hypot(ax - bx, ay - by);
      // Scene-native Backbone interactive props take priority on non-lab scenes!
      const backbone = global.SCENE_BACKBONES && global.SCENE_BACKBONES[this.sceneId];
      if (backbone && !backbone.useLegacyDesk && Array.isArray(backbone.props)) {
        for (const prop of backbone.props) {
          if (typeof prop.x === 'number' && typeof prop.y === 'number' && dist(x, y, prop.x, prop.y) <= (prop.r || 34)) {
            return { kind: 'scene_prop', prop };
          }
        }
      }
      if (dist(x, y, this.charX, this.hitboxes.head.y) <= this.hitboxes.head.r) return 'head';
      if (!backbone || backbone.useLegacyDesk) {
        if (dist(x, y, this.hitboxes.duck.x, this.hitboxes.duck.y) <= this.hitboxes.duck.r) return 'duck';
        if (dist(x, y, this.hitboxes.mug.x, this.hitboxes.mug.y) <= this.hitboxes.mug.r) return 'mug';
        const r = this.hitboxes.rack;
        if (x >= r.x && x <= r.x + r.w && y >= r.y && y <= r.y + r.h) return 'rack';
        const wb = this.hitboxes.whiteboard;
        if (x >= wb.x && x <= wb.x + wb.w && y >= wb.y && y <= wb.y + wb.h) return 'whiteboard';
      }
      return null;
    }

    setSessions(sessions, activeSessionId) {
      const list = Array.isArray(sessions) ? sessions.slice() : [];
      list.sort((a, b) => (a.zOrder || 0) - (b.zOrder || 0));
      const activeIds = new Set();
      list.forEach((s) => {
        activeIds.add(s.id);
        if (this.cloudScaleMap[s.id] === undefined) {
          this.cloudScaleMap[s.id] = 0.25;
        }
      });
      Object.keys(this.cloudScaleMap).forEach((id) => {
        if (!activeIds.has(id)) delete this.cloudScaleMap[id];
      });
      Object.keys(this.cloudPosMap).forEach((id) => {
        if (!activeIds.has(id)) delete this.cloudPosMap[id];
      });
      this.sessions = list;
      this.activeSessionId = activeSessionId || (list.length ? list[list.length - 1].id : null);
    }

    _canPlaySfx(isManual = false) {
      return Boolean(this.sfx && this.modules.sfx && (isManual || !this.dnd));
    }

    popSessionCloud(sessionId, mode = 'complete') {
      const cr = this.cloudRects.find((c) => c.session && c.session.id === sessionId);
      const px = cr ? cr.x + cr.w * 0.5 : this.charX;
      const py = cr ? cr.y + cr.h * 0.5 : 88;
      const isCancel = mode === 'cancel';
      if (this._canPlaySfx(false)) this.sfx.playCloudPop();
      if (this._running) {
        this._spawnShockwave(px, py, isCancel ? '#F43F5E' : '#22C55E', 58);
        for (let i = 0; i < 12; i++) {
          const ang = (i / 12) * Math.PI * 2 + Math.random() * 0.3;
          const spd = 70 + Math.random() * 130;
          this.particles.push({
            kind: 'cloud_puff',
            x: px + (Math.random() - 0.5) * 40,
            y: py + (Math.random() - 0.5) * 18,
            vx: Math.cos(ang) * spd,
            vy: Math.sin(ang) * spd - 24,
            size: 10 + Math.random() * 9,
            life: 0.55 + Math.random() * 0.25,
            maxLife: 0.8
          });
        }
        this._spawnSparks(px, py, isCancel ? 10 : 14, isCancel ? '#FB7185' : '#FACC15');
        this._spawnFloatingText(px, py - 10, isCancel ? '已取消 ✕' : 'POP! ✨', isCancel ? '#E11D48' : '#16A34A');
      }
      delete this.cloudScaleMap[sessionId];
      delete this.cloudPosMap[sessionId];
    }

    setFileDragHover(active) {
      this.fileDragHover = !!active;
    }

    setCharacter(charId, customDataUri) {
      const valid = ['lab-leader', 'pixel-bot', 'custom'];
      if (valid.includes(charId) || (typeof charId === 'string' && charId.startsWith('pack:'))) {
        this.characterId = charId;
        this.statePop = 0.9;
      } else {
        this.characterId = 'lab-leader';
        this.statePop = 0.9;
      }
      if (customDataUri && customDataUri !== this.customAvatarSrc) {
        this.customAvatarSrc = customDataUri;
        this.customAvatarReady = false;
        const img = new Image();
        if (/^https?:\/\//i.test(customDataUri)) img.crossOrigin = 'anonymous';
        img.onload = () => {
          this.customAvatarImg = img;
          this.customAvatarReady = true;
        };
        img.onerror = () => {
          this.customAvatarReady = false;
        };
        img.src = customDataUri;
      }
    }

    setSceneTheme(sceneId, customDataUri) {
      const valid = [
        'ai-lab', 'cozy-dorm', 'cyber-tokyo', 'zen-cafe',
        'space-station', 'bamboo-study', 'pixel-arcade', 'sunlit-garden',
        'magic-study', 'starry-camp', 'snow-onsen', 'cat-cafe',
        'custom'
      ];
      if (valid.includes(sceneId) || (typeof sceneId === 'string' && sceneId.startsWith('pack:'))) {
        if (this.sceneId !== sceneId) {
          this.sceneAction = { active: false, prop: null, t: 0, duration: 1.55 };
          this.propBounce = {};
        }
        this.sceneId = sceneId;
      }
      if (customDataUri && customDataUri !== this.customSceneSrc) {
        this.customSceneSrc = customDataUri;
        this.customSceneReady = false;
        const img = new Image();
        if (/^https?:\/\//i.test(customDataUri)) img.crossOrigin = 'anonymous';
        img.onload = () => {
          this.customSceneImg = img;
          this.customSceneReady = true;
        };
        img.onerror = () => {
          this.customSceneReady = false;
        };
        img.src = customDataUri;
      }
    }

    setPacks(packsList) {
      const map = {};
      const activeUrls = new Set();
      for (const p of (packsList || [])) {
        if (p && p.id) {
          map[p.id] = p;
          const exprs = (p.avatar && p.avatar.expressions) || {};
          Object.values(exprs).forEach((u) => { if (u) activeUrls.add(u); });
          if (p.avatar && p.avatar.arms) {
            if (p.avatar.arms.left) activeUrls.add(p.avatar.arms.left);
            if (p.avatar.arms.right) activeUrls.add(p.avatar.arms.right);
          }
          if (p.avatar && p.avatar.poses) {
            Object.values(p.avatar.poses).forEach((u) => { if (u) activeUrls.add(u); });
          }
          if (p.scene && p.scene.background) activeUrls.add(p.scene.background);
        }
      }
      this.packs = map;
      // Prune stale cached images when packs are overwritten (new ?v= timestamp) or deleted
      Object.keys(this._packImages).forEach((k) => {
        const baseUrl = k.endsWith('::cutout') ? k.slice(0, -8) : k;
        if (!activeUrls.has(baseUrl)) {
          delete this._packImages[k];
        }
      });
    }

    setModules(mods) {
      if (!mods || typeof mods !== 'object') return;
      this.modules = Object.assign({}, this.modules, mods);
      if (!this.modules.pomodoro && this.pomodoro.active) {
        this.pomodoro.active = false;
        this.pomodoro.remainingSec = 0;
      }
    }

    _getCachedImage(url, autoCutout = false) {
      if (!url) return null;
      const key = autoCutout ? `${url}::cutout` : url;
      let entry = this._packImages[key];
      if (!entry) {
        const img = new Image();
        if (/^https?:\/\//i.test(url)) img.crossOrigin = 'anonymous';
        entry = { img, ready: false, processed: null, bounds: null, shoulderSpan: null, metrics: null, sampledPalette: null };
        img.onload = () => {
          entry.ready = true;
          if (autoCutout) {
            try {
              const res = this._buildAutoCutout(img);
              if (res) {
                entry.processed = res.canvas;
                entry.bounds = res.bounds;
                entry.shoulderSpan = res.shoulderSpan || null;
                entry.metrics = res.metrics || null;
                entry.sampledPalette = res.sampledPalette || null;
              }
            } catch (_) {}
          }
        };
        img.onerror = () => {
          entry.ready = false;
          if (this._packImages[key] === entry) {
            delete this._packImages[key];
          }
        };
        img.src = url;
        this._packImages[key] = entry;
      }
      if (!entry.ready) return null;
      if (autoCutout && entry.processed) {
        return {
          drawable: entry.processed,
          bounds: entry.bounds,
          shoulderSpan: entry.shoulderSpan,
          metrics: entry.metrics,
          sampledPalette: entry.sampledPalette
        };
      }
      return autoCutout ? { drawable: entry.img, bounds: null, shoulderSpan: null, metrics: null, sampledPalette: null } : entry.img;
    }

    _buildAutoCutout(img) {
      if (typeof document === 'undefined' || !document.createElement) return null;
      const rawW = img.naturalWidth || img.width || 0;
      const rawH = img.naturalHeight || img.height || 0;
      if (rawW < 8 || rawH < 8) return null;
      const maxDim = 1024;
      const scale = Math.min(1, maxDim / Math.max(rawW, rawH));
      const w = Math.max(8, Math.round(rawW * scale));
      const h = Math.max(8, Math.round(rawH * scale));

      const off = document.createElement('canvas');
      off.width = w;
      off.height = h;
      const octx = off.getContext('2d', { willReadFrequently: true });
      if (!octx || typeof octx.getImageData !== 'function') return null;
      octx.drawImage(img, 0, 0, w, h);
      const idata = octx.getImageData(0, 0, w, h);
      const data = idata.data;

      const idxAt = (x, y) => (y * w + x) * 4;
      const corners = [
        idxAt(0, 0),
        idxAt(w - 1, 0),
        idxAt(0, h - 1),
        idxAt(w - 1, h - 1)
      ];
      const hasAlphaBg = corners.some((ci) => data[ci + 3] < 24);

      if (!hasAlphaBg) {
        // Check if corners share a uniform solid backdrop (common from image generators)
        const r0 = data[corners[0]], g0 = data[corners[0] + 1], b0 = data[corners[0] + 2];
        const uniform = corners.every((ci) => (
          Math.abs(data[ci] - r0) + Math.abs(data[ci + 1] - g0) + Math.abs(data[ci + 2] - b0) < 42
        ));
        if (uniform) {
          const visited = new Uint8Array(w * h);
          const stack = new Int32Array(w * h);
          let sp = 0;
          const tryPush = (x, y) => {
            const p = y * w + x;
            if (visited[p]) return;
            const ci = p * 4;
            const dist = Math.abs(data[ci] - r0) + Math.abs(data[ci + 1] - g0) + Math.abs(data[ci + 2] - b0);
            if (dist <= 64) {
              visited[p] = 1;
              stack[sp++] = p;
            }
          };
          for (let x = 0; x < w; x++) {
            tryPush(x, 0);
            tryPush(x, h - 1);
          }
          for (let y = 1; y < h - 1; y++) {
            tryPush(0, y);
            tryPush(w - 1, y);
          }
          while (sp > 0) {
            const p = stack[--sp];
            data[p * 4 + 3] = 0;
            const x = p % w;
            const y = (p - x) / w;
            if (x > 0) tryPush(x - 1, y);
            if (x + 1 < w) tryPush(x + 1, y);
            if (y > 0) tryPush(x, y - 1);
            if (y + 1 < h) tryPush(x, y + 1);
          }
          // Soft 1px edge de-fringe to eliminate white halo artifacts on dark themes!
          for (let y = 1; y < h - 1; y++) {
            for (let x = 1; x < w - 1; x++) {
              const p = y * w + x;
              if (visited[p]) continue;
              if (visited[p - 1] || visited[p + 1] || visited[p - w] || visited[p + w]) {
                const ci = p * 4;
                const dist = Math.abs(data[ci] - r0) + Math.abs(data[ci + 1] - g0) + Math.abs(data[ci + 2] - b0);
                if (dist < 135) {
                  data[ci + 3] = Math.round(data[ci + 3] * clamp((dist - 48) / 88, 0.15, 1.0));
                }
              }
            }
          }
          octx.putImageData(idata, 0, 0);
        }
      }

      // Compute tight non-transparent bounding box so character sits flush behind the desk!
      let minX = w, minY = h, maxX = -1, maxY = -1;
      for (let y = 0; y < h; y += 2) {
        for (let x = 0; x < w; x += 2) {
          if (data[(y * w + x) * 4 + 3] > 28) {
            if (x < minX) minX = x;
            if (x > maxX) maxX = x;
            if (y < minY) minY = y;
            if (y > maxY) maxY = y;
          }
        }
      }
      const bounds = maxX > minX && maxY > minY
        ? {
            sx: Math.max(0, minX - 2),
            sy: Math.max(0, minY - 2),
            sw: Math.min(w, maxX - minX + 5),
            sh: Math.min(h, maxY - minY + 5)
          }
        : { sx: 0, sy: 0, sw: w, sh: h };

      // Scan horizontal profile across bust to find true head width, neck waist, shoulder line & color palette!
      let shoulderSpan = null;
      let metrics = null;
      let sampledPalette = null;
      if (bounds.sw > 16 && bounds.sh > 24) {
        const rowBounds = (yFrac) => {
          const y = clamp(Math.round(bounds.sy + bounds.sh * yFrac), 0, h - 1);
          let rl = -1, rr = -1;
          for (let x = bounds.sx; x < bounds.sx + bounds.sw && x < w; x++) {
            if (data[(y * w + x) * 4 + 3] > 36) {
              if (rl < 0) rl = x;
              rr = x;
            }
          }
          return rl >= 0 && rr > rl + 6 ? { y, rl, rr, span: (rr - rl) / bounds.sw } : null;
        };

        let headWidthFrac = 0.55;
        for (let f = 0.16; f <= 0.48; f += 0.04) {
          const rb = rowBounds(f);
          if (rb && rb.span > headWidthFrac) headWidthFrac = rb.span;
        }

        // Detect narrowest chin/neck transition row between 48% and 66% of height
        let neckYFrac = 0.58;
        let minNeckSpan = 999;
        for (let f = 0.48; f <= 0.66; f += 0.02) {
          const rb = rowBounds(f);
          if (rb && rb.span < minNeckSpan) {
            minNeckSpan = rb.span;
            neckYFrac = f;
          }
        }

        // True shoulder attach band sits cleanly just below neck
        const shoulderYFrac = clamp(neckYFrac + 0.095, 0.60, 0.75);
        const yStart = clamp(Math.round(bounds.sy + bounds.sh * (shoulderYFrac - 0.02)), 0, h - 1);
        const yEnd = clamp(Math.round(bounds.sy + bounds.sh * Math.min(0.86, shoulderYFrac + 0.11)), yStart, h - 1);

        let sumL = 0, sumR = 0, rows = 0;
        const sleeveSamples = [];
        const outlineSamples = [];
        const skinSamples = [];

        for (let y = yStart; y <= yEnd; y += 2) {
          let rl = -1, rr = -1;
          for (let x = bounds.sx; x < bounds.sx + bounds.sw && x < w; x++) {
            if (data[(y * w + x) * 4 + 3] > 36) {
              if (rl < 0) rl = x;
              rr = x;
            }
          }
          if (rl >= 0 && rr > rl + 12) {
            sumL += (rl - bounds.sx) / bounds.sw;
            sumR += (rr - bounds.sx) / bounds.sw;
            rows += 1;
            const rowW = rr - rl;

            // Sample outer 2px rim for illustration outline ink color
            for (const ox of [rl + 1, rl + 2, rr - 1, rr - 2]) {
              if (ox >= 0 && ox < w) {
                const ci = (y * w + ox) * 4;
                if (data[ci + 3] > 180) {
                  const lum = 0.299 * data[ci] + 0.587 * data[ci + 1] + 0.114 * data[ci + 2];
                  if (lum < 105) outlineSamples.push([data[ci], data[ci + 1], data[ci + 2]]);
                }
              }
            }

            // Sample interior shoulder clothing pixels (12%~24% inward from left & right shoulder rim)
            const inOff1 = Math.max(4, Math.round(rowW * 0.13));
            const inOff2 = Math.max(6, Math.round(rowW * 0.22));
            for (const sx of [rl + inOff1, rl + inOff2, rr - inOff1, rr - inOff2]) {
              if (sx >= 0 && sx < w) {
                const ci = (y * w + sx) * 4;
                if (data[ci + 3] > 210) {
                  sleeveSamples.push([data[ci], data[ci + 1], data[ci + 2]]);
                }
              }
            }
          }
        }

        // Sample central cheek/face pixels for skin fallback (34%~48% height, center width)
        const fy0 = clamp(Math.round(bounds.sy + bounds.sh * 0.36), 0, h - 1);
        const fy1 = clamp(Math.round(bounds.sy + bounds.sh * 0.48), fy0, h - 1);
        const fx0 = clamp(Math.round(bounds.sx + bounds.sw * 0.40), 0, w - 1);
        const fx1 = clamp(Math.round(bounds.sx + bounds.sw * 0.60), fx0, w - 1);
        for (let y = fy0; y <= fy1; y += 3) {
          for (let x = fx0; x <= fx1; x += 3) {
            const ci = (y * w + x) * 4;
            if (data[ci + 3] > 210) {
              const r = data[ci], g = data[ci + 1], b = data[ci + 2];
              const lum = 0.299 * r + 0.587 * g + 0.114 * b;
              // Warm light skin-like band (avoids eyes/glasses/hair)
              if (lum > 150 && lum < 252 && r >= g - 8 && r >= b - 4) {
                skinSamples.push([r, g, b]);
              }
            }
          }
        }

        const medianHex = (arr) => {
          if (!arr || arr.length < 3) return null;
          const rs = arr.map((c) => c[0]).sort((a, b) => a - b);
          const gs = arr.map((c) => c[1]).sort((a, b) => a - b);
          const bs = arr.map((c) => c[2]).sort((a, b) => a - b);
          const mid = Math.floor(arr.length * 0.5);
          return rgbToHex(rs[mid], gs[mid], bs[mid]);
        };

        if (rows > 0) {
          shoulderSpan = {
            leftFrac: sumL / rows,
            rightFrac: sumR / rows
          };
          metrics = {
            headWidthFrac,
            neckYFrac,
            shoulderYFrac,
            torsoWidthFrac: Math.max(0.25, shoulderSpan.rightFrac - shoulderSpan.leftFrac)
          };
        }

        const sampledSleeve = medianHex(sleeveSamples);
        const sampledOutline = medianHex(outlineSamples);
        const sampledSkin = medianHex(skinSamples);
        if (sampledSleeve || sampledOutline || sampledSkin) {
          sampledPalette = {
            sleeveColor: sampledSleeve,
            outlineColor: sampledOutline,
            skinColor: sampledSkin
          };
        }
      }

      return { canvas: off, bounds, shoulderSpan, metrics, sampledPalette };
    }

    _getActivePack(idStr) {
      if (typeof idStr !== 'string' || !idStr.startsWith('pack:')) return null;
      return this.packs[idStr.slice(5)] || null;
    }

    playCustomAnimation(spec) {
      if (!spec || typeof spec !== 'object') return false;
      const dur = clamp(Number(spec.duration) || 2.6, 0.5, 10);
      this.customAnim = { spec, t: 0, duration: dur };
      this.statePop = 0.85;

      // Play mapped SFX safely
      if (this.sfx && !this.dnd && this.modules.sfx) {
        const snd = spec.sound || 'pop';
        if (snd === 'chime' && this.sfx.playPetChime) this.sfx.playPetChime();
        else if (snd === 'slurp' && this.sfx.playSlurp) this.sfx.playSlurp();
        else if (snd === 'disco' && this.sfx.playDiscoBeat) this.sfx.playDiscoBeat();
        else if (snd === 'victory' && this.sfx.playSwitch) this.sfx.playSwitch('success');
        else if (snd === 'boing' && this.sfx.playPokeBoing) this.sfx.playPokeBoing();
        else if (snd !== 'none' && this.sfx.playPop) this.sfx.playPop();
      }

      // Spawn declared particles safely
      const pt = spec.particles || {};
      const count = clamp(Number(pt.count) || 18, 0, 60);
      const col = pt.color || '#FACC15';
      if (pt.kind === 'confetti') {
        this._spawnConfettiBurst(this.charX, 195, count);
      } else if (pt.kind === 'hearts') {
        for (let i = 0; i < Math.min(count, 16); i++) {
          this._spawnHeart(this.charX + (Math.random() - 0.5) * 140, 195 + (Math.random() - 0.5) * 50);
        }
      } else if (pt.kind === 'notes' || pt.kind === 'stars') {
        const glyphs = pt.kind === 'notes' ? ['♪', '♫', '♬'] : ['★', '✦', '✨'];
        for (let i = 0; i < Math.min(count, 16); i++) {
          this._spawnFloatingText(
            this.charX + (Math.random() - 0.5) * 180,
            210 + (Math.random() - 0.5) * 70,
            glyphs[i % glyphs.length],
            col
          );
        }
      } else if (count > 0) {
        this._spawnSparks(this.charX, 220, count, col);
      }

      if (spec.bubbleText) {
        this.setMessage(spec.bubbleText, Math.max(3.2, dur + 0.8), true);
      }
      return true;
    }

    setStickyNote(text) {
      this.stickyNote = String(text || '').trim().slice(0, 80);
    }

    setDnd(enabled) {
      this.dnd = !!enabled;
      if (this.dnd) {
        this.bubble.timer = 0;
      }
    }

    triggerSnapshotFlash() {
      this.snapshotFlash = 1.0;
      if (this.sfx && !this.dnd && this.modules.sfx) this.sfx.playPop();
    }

    applyConfig(cfg) {
      if (!cfg || typeof cfg !== 'object') return;
      if (cfg.modules) this.setModules(cfg.modules);
      if (cfg.character) this.setCharacter(cfg.character, cfg.customAvatar || null);
      else if (cfg.customAvatar) this.setCharacter(this.characterId, cfg.customAvatar);
      if (cfg.scene) this.setSceneTheme(cfg.scene, cfg.customScene || null);
      else if (cfg.customScene) this.setSceneTheme(this.sceneId, cfg.customScene);
      if (cfg.stickyNote !== undefined) this.setStickyNote(cfg.stickyNote);
      if (cfg.dnd !== undefined) this.setDnd(cfg.dnd);
      // Unified Soft-Chibi dynamic arm rig is always strictly enforced for custom packs.
      this.unifiedCustomArms = true;
    }

    togglePomodoro(minutes = 25) {
      if (this.pomodoro.active) {
        this.pomodoro.active = false;
        this.pomodoro.remainingSec = 0;
        this.triggerReaction('stretch');
        return false;
      }
      this.pomodoro.active = true;
      this.pomodoro.remainingSec = minutes * 60;
      if (this.sfx) this.sfx.playPop();
      this.setMessage(`🍅 番茄专注 ${minutes} 分钟开始！一起冲刺~`, 3.6);
      return true;
    }

    resize() {
      if (!this.canvas) return;
      const parent = this.canvas.parentElement;
      if (!parent) return;
      const dpr = Math.min(global.devicePixelRatio || 1, 2);
      const rect = parent.getBoundingClientRect();
      const targetW = Math.max(320, rect.width);
      const targetH = Math.max(200, rect.height);
      this.canvas.width = Math.round(targetW * dpr);
      this.canvas.height = Math.round(targetH * dpr);
      this.dpr = dpr;
    }

    start() {
      if (this._running) return;
      this._running = true;
      this._lastFrame = performance.now();
      const loop = (now) => {
        if (!this._running) return;
        const dt = Math.min(0.05, Math.max(0.001, (now - this._lastFrame) / 1000));
        this._lastFrame = now;
        try {
          this.update(dt);
          this.render();
        } catch (err) {
          console.error('[DeskMate] render loop error:', err);
        }
        this._rafId = requestAnimationFrame(loop);
      };
      this._rafId = requestAnimationFrame(loop);
    }

    pause() {
      this._running = false;
      if (this._rafId) {
        cancelAnimationFrame(this._rafId);
        this._rafId = null;
      }
    }

    resume() {
      this.resize();
      this.start();
    }

    setState(newState, options = {}) {
      if (!global.AVATAR_STATES[newState]) return false;
      this.prevState = this.state;
      this.state = newState;
      this.stateTime = 0;

      if (typeof options.progress === 'number') {
        this.progress = clamp(options.progress, 0, 100);
      } else if (newState === 'running') {
        this.progress = 18;
      } else if (newState === 'success') {
        this.progress = 100;
      }

      if (typeof options.intensity === 'number') {
        this.intensity = clamp(options.intensity, 0.2, 2.0);
      } else {
        this.intensity = 1.0;
      }

      // Reset one-shot timers & trigger elastic transition pop
      this.coffeeSipTimer = 0;
      this.debugLastHit = -1;
      if (newState !== this.prevState) {
        this.statePop = 1.0;
        // Clear any leftover custom pack animation from the previous state so urgent poses
        // (especially 'waiting' approval paddle or 'error') are never hijacked by a stale armPose!
        this.customAnim = null;
      }
      if (newState === 'debugging') {
        this.rackAction.active = false;
        this.duckAction.active = false;
      }

      // State entry bursts & sound
      if (this.sfx && !options.silent && !this.dnd && this.modules.sfx) {
        this.sfx.playSwitch(newState);
      }

      // If active character/scene pack binds a custom animation to this state, trigger it automatically!
      const activeCharPack = this._getActivePack(this.characterId);
      const activeScenePack = this._getActivePack(this.sceneId);
      const candidatePacks = [activeCharPack, activeScenePack].filter(Boolean);
      for (const pk of candidatePacks) {
        const bound = (pk.customAnimations || []).find((a) => a.bindToState === newState);
        if (bound) {
          this.playCustomAnimation(bound);
          break;
        }
      }

      if (newState === 'success') {
        this.safeDays = 99;
        this._spawnConfettiBurst(480, 210, 68);
        this._spawnConfettiBurst(220, 280, 24);
        this._spawnConfettiBurst(740, 280, 24);
        this.cameraShake = 6;
      } else if (newState === 'error') {
        this.safeDays = 0;
        this.cameraShake = 14;
        this.rackShake = 1.0;
        this._spawnFlyingPapers(480, 390, 9);
        this._spawnSparks(820, 240, 18);
      } else if (newState === 'waiting') {
        this._spawnSparks(this.charX + 46, 178, 8, '#F59E0B');
      } else if (newState === 'thinking') {
        this.glassesPushTimer = 1.2;
        this.glassesGlare = 1.0;
      } else if (newState === 'coding') {
        this.glassesGlare = 0.85;
        this.cameraShake = 4;
      } else if (newState === 'idle') {
        if (this.safeDays === 0) this.safeDays = 1;
      }

      // Speech bubble message
      const meta = global.AVATAR_STATES[newState];
      if (options.message !== undefined) {
        if (options.message) {
          this.setMessage(options.message, options.messageDuration || 5.5);
        } else {
          this.bubble.timer = 0;
        }
      } else if (meta.defaultMessages && meta.defaultMessages.length) {
        const msg = meta.defaultMessages[Math.floor(Math.random() * meta.defaultMessages.length)];
        this.setMessage(msg, 5.2);
      }

      return true;
    }

    setMessage(text, durationSec = 5.5, force = false) {
      if (this.dnd && !force && this.state !== 'error' && this.state !== 'waiting') {
        return;
      }
      const clean = String(text || '').replace(/\r\n/g, '\n').trim();
      if (!clean) {
        this.bubble.timer = 0;
        return;
      }
      const alreadyOpen = this.bubble.timer > 0.35 && this.bubble.scale > 0.72;
      // Avoid redundant re-pop/re-typing when an identical message arrives while bubble is still visible
      if (!force && alreadyOpen && this.bubble.text === clean) {
        this.bubble.timer = Math.max(this.bubble.timer, durationSec);
        this.bubble.maxDuration = Math.max(this.bubble.maxDuration, durationSec);
        return;
      }
      const urgentState = this.state === 'waiting' || this.state === 'error' || this.state === 'success';
      this.bubble.text = clean;
      this.bubble.shownChars = (!force && alreadyOpen && !urgentState) ? Math.min(clean.length, 4) : 0;
      this.bubble.timer = durationSec;
      this.bubble.maxDuration = durationSec;
      this.bubble.scale = (!force && alreadyOpen && !urgentState) ? 0.92 : 0.25;
    }

    triggerSceneProp(propId) {
      const cleanId = String(propId || '').replace(/^scene_prop:/, '').trim();
      const backbone = global.SCENE_BACKBONES && global.SCENE_BACKBONES[this.sceneId];
      if (!backbone || !Array.isArray(backbone.props)) return false;
      const prop = backbone.props.find((p) => p.id === cleanId);
      if (!prop) return false;
      if (prop.legacyReaction) {
        this.triggerReaction(prop.legacyReaction);
        return true;
      }

      this.duckAction.active = false;
      this.rackAction.active = false;
      this.coffeeSipTimer = 0;
      this.ramenTimer = 0;
      this.sceneAction = { active: true, prop, t: 0, duration: 1.55 };
      this.propBounce[prop.id] = 1.0;

      // Play themed sound effect
      if (this._canPlaySfx(true)) {
        if (prop.sfx === 'slurp') this.sfx.playSlurp();
        else if (prop.sfx === 'disco') this.sfx.playDiscoBeat();
        else if (prop.sfx === 'pet') this.sfx.playPetChime();
        else if (prop.sfx === 'kick') this.sfx.playKick();
        else if (prop.sfx === 'slap') this.sfx.playSlap();
        else if (prop.sfx === 'thinking') this.sfx.playSwitch('thinking');
        else if (prop.sfx === 'chime') this.sfx.playSwitch('success');
        else this.sfx.playPop();
      }

      // Spawn themed particle burst + comic floating callout right above prop!
      const px = prop.x || this.charX;
      const py = (prop.y || 420) - 18;
      if (prop.particle === 'hearts') {
        for (let i = 0; i < 6; i++) this._spawnHeart(px + (Math.random() - 0.5) * 44, py - Math.random() * 20);
      } else if (prop.particle === 'confetti') {
        this._spawnConfettiBurst(px, py - 24, 28);
      } else if (prop.particle === 'sparks') {
        this._spawnSparks(px, py, 14, prop.color || '#F59E0B');
      } else {
        this._spawnSparks(px, py, 12, prop.color || '#FACC15');
        this._spawnShockwave(px, py + 8, prop.color || '#FACC15', 42);
      }
      if (prop.floatText) {
        this._spawnFloatingText(px, py - 24, prop.floatText, prop.color || '#F59E0B');
      }
      if (Array.isArray(prop.quips) && prop.quips.length > 0) {
        const line = prop.quips[Math.floor(Math.random() * prop.quips.length)];
        this.setMessage(line, 3.8);
      }
      return true;
    }

    triggerReaction(type) {
      if (typeof type === 'string' && type.startsWith('scene_prop:')) {
        this.triggerSceneProp(type);
        return;
      }
      if (type === 'poke') {
        this.pokeTimer = 0.65;
        this.cameraShake = 5;
        if (this._canPlaySfx(true)) this.sfx.playPokeBoing();
        const quips = this.characterId === 'lab-leader'
          ? [
              '别戳我头发！本来就高发际线了！',
              '哎哟！手别乱点，灵感差点被你戳飞了！',
              '干嘛呢？给我加薪吗？',
              '再戳我就要把 Bug 分配给你了啊！'
            ]
          : [
              '哎哟！别乱戳我啦，灵感差点被你戳飞！',
              '干嘛呢？是不是想让我陪你摸鱼啦？',
              '嘿嘿，再戳一下我就反击咯！',
              '收到信号！有什么新任务尽管交给我~'
            ];
        this.setMessage(quips[Math.floor(Math.random() * quips.length)], 3.8);
        this._spawnSparks(this.charX, 220, 10, '#FFD166');
      } else if (type === 'duck') {
        // Trigger physical hand-patting / slapping animation right onto the rubber duck!
        this.rackAction.active = false;
        this.coffeeSipTimer = 0;
        this.duckAction = { active: true, t: 0, duration: 1.55, lastHit: -1 };
        const quips = [
          '啪啪啪！小黄鸭说：这 Bug 绝对不是你的错！',
          '拍两下首席架构师小黄鸭，灵感立刻上线！',
          '嘎嘎嘎！小黄鸭已接管本次 Code Review！'
        ];
        this.setMessage(quips[Math.floor(Math.random() * quips.length)], 3.8);
      } else if (type === 'coffee') {
        this.coffeeSipTimer = 2.4;
        if (this._canPlaySfx(true)) this.sfx.playSlurp();
        this.setMessage('吨吨吨...冰美式续命成功！智商 +50！', 3.6);
        this._spawnFloatingText(640, 380, '+100 HP', '#10B981');
      } else if (type === 'slap_rack') {
        // Scoot chair over and physically SLAP the GPU chassis!
        this.duckAction.active = false;
        this.coffeeSipTimer = 0;
        this.rackAction = { active: true, mode: 'slap', t: 0, duration: 1.9, lastHit: -1 };
        this.setMessage('物理修 Bug 第一式：大力拍打 GPU 机箱！啪啪！', 4.0);
      } else if (type === 'kick_rack') {
        // Scoot chair over and deliver a flying cartoon FOOT-KICK to the GPU chassis!
        this.duckAction.active = false;
        this.coffeeSipTimer = 0;
        this.rackAction = { active: true, mode: 'kick', t: 0, duration: 2.05, lastHit: -1 };
        this.setMessage('物理修复终极奥义：飞起一脚踹机箱！DUANG！（居然稳了）', 4.2);
      } else if (type === 'whiteboard') {
        this.whiteboardSeed = (this.whiteboardSeed + 1) % 3;
        if (this._canPlaySfx(true)) this.sfx.playPop();
        this.setMessage('顺手在白板上又画了个宇宙级架构图~', 3.4);
      } else if (type === 'confetti') {
        if (this._canPlaySfx(true)) this.sfx.playSwitch('success');
        this._spawnConfettiBurst(480, 210, 55);
      } else if (type === 'idea') {
        this.glassesPushTimer = 1.1;
        this.glassesGlare = 1.0;
        if (this._canPlaySfx(true)) this.sfx.playSwitch('thinking');
        this._spawnFloatingText(this.charX, 130, '💡 DING!', '#F59E0B');
      } else if (type === 'ramen') {
        this.coffeeSipTimer = 0;
        this.duckAction.active = false;
        this.rackAction.active = false;
        this.ramenTimer = 3.5;
        if (this._canPlaySfx(true)) this.sfx.playSlurp();
        this.setMessage('吸溜吸溜~ 深夜红烧牛肉面香迷糊了！算力暴涨 +200%！', 3.8);
        this._spawnFloatingText(this.charX + 42, 320, '🍜 +200%', '#EF4444');
      } else if (type === 'pet_head') {
        this.petTimer = 2.6;
        if (this._canPlaySfx(true)) this.sfx.playPetChime();
        const quips = this.characterId === 'lab-leader'
          ? [
              '嗯~ 被顺毛摸头了，今天保证不写 Bug~',
              '呼噜...舒服！再多摸两下灵感就来了！',
              '诶嘿，带头人也是需要夸夸和顺毛的嘛~'
            ]
          : [
              '嗯~ 被顺毛摸头了，今天保证不写 Bug~',
              '呼噜...舒服！再多摸两下灵感就来了！',
              '诶嘿，被夸夸和顺毛的感觉超治愈~'
            ];
        this.setMessage(quips[Math.floor(Math.random() * quips.length)], 3.4);
        for (let i = 0; i < 7; i++) {
          this._spawnHeart(this.charX + (Math.random() - 0.5) * 115, 185 + (Math.random() - 0.5) * 35);
        }
      } else if (type === 'dance') {
        this.danceTimer = 4.6;
        if (this._canPlaySfx(true)) this.sfx.playDiscoBeat();
        this.setMessage('BGM 起！摸鱼迪斯科派对开幕！！🕺✨', 4.4);
        this._spawnConfettiBurst(this.charX, 160, 28);
      } else if (type === 'stretch') {
        this.stretchTimer = 3.2;
        if (this._canPlaySfx(true)) this.sfx.playStretchChime();
        this.setMessage('哈啊——伸个大懒腰！起来喝口水活动下脖子吧~', 3.8);
        this._spawnSparks(this.charX, 190, 14, '#38BDF8');
      } else if (type === 'catch_file') {
        this.cameraShake = 4;
        if (this._canPlaySfx(true)) this.sfx.playPop();
        this._spawnFloatingText(this.charX, 140, '📄 接住了!', '#0EA5E9');
      }
    }

    _spawnConfettiBurst(x, y, count) {
      if (!this._running) return;
      const colors = ['#FF595E', '#FFCA3A', '#8AC926', '#1982C4', '#6A4C93', '#FF9F1C'];
      for (let i = 0; i < count; i++) {
        const angle = -Math.PI / 2 + (Math.random() - 0.5) * 2.4;
        const speed = 150 + Math.random() * 340;
        this.particles.push({
          kind: 'confetti',
          x,
          y,
          vx: Math.cos(angle) * speed,
          vy: Math.sin(angle) * speed - 80,
          rot: Math.random() * Math.PI * 2,
          vrot: (Math.random() - 0.5) * 14,
          w: 7 + Math.random() * 7,
          h: 4 + Math.random() * 5,
          color: colors[i % colors.length],
          life: 1.8 + Math.random() * 1.4,
          maxLife: 3.2
        });
      }
    }

    _spawnSparks(x, y, count, color = '#FF9F1C') {
      if (!this._running) return;
      for (let i = 0; i < count; i++) {
        const angle = Math.random() * Math.PI * 2;
        const speed = 80 + Math.random() * 220;
        this.particles.push({
          kind: 'spark',
          x,
          y,
          vx: Math.cos(angle) * speed,
          vy: Math.sin(angle) * speed - 60,
          size: 3 + Math.random() * 4,
          color,
          life: 0.45 + Math.random() * 0.4,
          maxLife: 0.85
        });
      }
    }

    _spawnFlyingPapers(x, y, count) {
      if (!this._running) return;
      for (let i = 0; i < count; i++) {
        const angle = -Math.PI / 2 + (Math.random() - 0.5) * 1.9;
        const speed = 140 + Math.random() * 210;
        this.particles.push({
          kind: 'paper',
          x: x + (Math.random() - 0.5) * 140,
          y,
          vx: Math.cos(angle) * speed,
          vy: Math.sin(angle) * speed - 70,
          rot: (Math.random() - 0.5) * 1.2,
          vrot: (Math.random() - 0.5) * 6,
          life: 1.8 + Math.random() * 1.2,
          maxLife: 3.0
        });
      }
    }

    _spawnFloatingText(x, y, text, color) {
      if (!this._running) return;
      this.particles.push({
        kind: 'text',
        x,
        y,
        vx: (Math.random() - 0.5) * 24,
        vy: -56 - Math.random() * 24,
        text,
        color,
        life: 1.4,
        maxLife: 1.4
      });
    }

    _spawnImpactBurst(x, y, label, color = '#FF9F1C', radius = 34) {
      if (!this._running) return;
      this._spawnShockwave(x, y, color, radius * 1.65);
      this.particles.push({
        kind: 'impact',
        x,
        y,
        vx: 0,
        vy: 0,
        label,
        color,
        radius,
        life: 0.42,
        maxLife: 0.42
      });
    }

    _spawnTapRipple(x, y) {
      if (!this._running) return;
      this.particles.push({
        kind: 'ripple',
        x,
        y,
        vx: 0,
        vy: 0,
        maxR: 26,
        color: '#38BDF8',
        life: 0.34,
        maxLife: 0.34
      });
    }

    _spawnShockwave(x, y, color = '#FACC15', maxR = 64) {
      if (!this._running) return;
      this.particles.push({
        kind: 'shockwave',
        x,
        y,
        vx: 0,
        vy: 0,
        maxR,
        color,
        life: 0.38,
        maxLife: 0.38
      });
    }

    _spawnHeart(x, y) {
      if (!this._running) return;
      this.particles.push({
        kind: 'heart',
        x,
        y,
        vx: (Math.random() - 0.5) * 32,
        vy: -48 - Math.random() * 34,
        size: 9 + Math.random() * 6,
        phase: Math.random() * Math.PI * 2,
        life: 1.5 + Math.random() * 0.5,
        maxLife: 2.0
      });
    }

    update(dt) {
      this.time += dt;
      this.stateTime += dt;

      // Host local-time circadian lighting (updates smoothly from machine clock, never shifts on state change)
      this._circadianRefreshTimer -= dt;
      if (this._circadianRefreshTimer <= 0) {
        this._circadianRefreshTimer = 1.0;
        this._circadianTarget = computeCircadianTheme(this._debugHourOverride);
      }
      const ct = this._circadianTarget;
      const blend = Math.min(1, dt * 2.5);
      this.theme.hour = ct.hour;
      this.theme.period = ct.period;
      this.theme.sunProgress = ct.sunProgress;
      this.theme.wallTop = lerpColor(this.theme.wallTop, ct.wallTop, blend);
      this.theme.wallBottom = lerpColor(this.theme.wallBottom, ct.wallBottom, blend);
      this.theme.skyTop = lerpColor(this.theme.skyTop, ct.skyTop, blend);
      this.theme.skyBottom = lerpColor(this.theme.skyBottom, ct.skyBottom, blend);
      this.theme.ambientDark = lerp(this.theme.ambientDark, ct.ambientDark, blend);
      this.theme.warmTint = lerp(this.theme.warmTint, ct.warmTint, blend);
      this.theme.brightLift = lerp(this.theme.brightLift, ct.brightLift, blend);
      this.theme.sunBeamAlpha = lerp(this.theme.sunBeamAlpha, ct.sunBeamAlpha, blend);
      this.theme.sunAlpha = lerp(this.theme.sunAlpha, ct.sunAlpha, blend);
      this.theme.starAlpha = lerp(this.theme.starAlpha, ct.starAlpha, blend);
      this.theme.lampAlpha = lerp(this.theme.lampAlpha, ct.lampAlpha, blend);

      // Update clouds
      for (const c of this.clouds) {
        c.x += c.v * dt;
        if (c.x > 265) c.x = 18;
      }

      // DVD bounce screensaver in sleeping
      this.dvd.x += this.dvd.vx * dt;
      this.dvd.y += this.dvd.vy * dt;
      if (this.dvd.x < 16 || this.dvd.x > 136) {
        this.dvd.x = clamp(this.dvd.x, 16, 136);
        this.dvd.vx *= -1;
      }
      if (this.dvd.y < 18 || this.dvd.y > 92) {
        this.dvd.y = clamp(this.dvd.y, 18, 92);
        this.dvd.vy *= -1;
      }

      // Gaze tracking
      let targetGx = 0;
      let targetGy = 0;
      if (this.pointer.active && (this.state === 'idle' || this.state === 'listening' || this.state === 'speaking' || this.state === 'waiting')) {
        targetGx = clamp((this.pointer.x - this.charX) / 140, -1, 1);
        targetGy = clamp((this.pointer.y - 248) / 140, -1, 1);
      } else if (this.state === 'waiting') {
        targetGx = Math.sin(this.time * 2.4) * 0.25;
        targetGy = -0.18;
      } else if (this.state === 'thinking') {
        targetGx = -0.6;
        targetGy = -0.7;
      } else if (this.state === 'running') {
        targetGx = 0.85;
        targetGy = 0.1;
      } else if (this.state === 'coding') {
        targetGx = Math.sin(this.time * 7) * 0.45;
        targetGy = 0.45;
      } else if (this.state === 'searching') {
        targetGx = Math.sin(this.time * 4.2) * 0.85;
        targetGy = Math.cos(this.time * 3.1) * 0.45;
      }
      this.gaze.x = lerp(this.gaze.x, targetGx, dt * 8);
      this.gaze.y = lerp(this.gaze.y, targetGy, dt * 8);

      // Natural blinking
      this.blinkTimer -= dt;
      if (this.blinkTimer <= 0) {
        this.blinkProgress = 1;
        this.blinkTimer = 2.4 + Math.random() * 3.4;
      }
      if (this.blinkProgress > 0) {
        this.blinkProgress = Math.max(0, this.blinkProgress - dt * 7.5);
      }

      // Decay interactive timers
      if (this.pokeTimer > 0) this.pokeTimer = Math.max(0, this.pokeTimer - dt);
      if (this.duckBounce > 0) this.duckBounce = Math.max(0, this.duckBounce - dt * 3.0);
      if (this.duckSquash > 0) this.duckSquash = Math.max(0, this.duckSquash - dt * 4.8);
      if (this.rackShake > 0) this.rackShake = Math.max(0, this.rackShake - dt * 2.2);
      if (this.rackSquash > 0) this.rackSquash = Math.max(0, this.rackSquash - dt * 4.2);
      if (this.cameraShake > 0) this.cameraShake = Math.max(0, this.cameraShake - dt * 22);
      if (this.glassesGlare > 0) this.glassesGlare = Math.max(0, this.glassesGlare - dt * 1.1);
      if (this.glassesPushTimer > 0) this.glassesPushTimer = Math.max(0, this.glassesPushTimer - dt);
      if (this.coffeeSipTimer > 0) this.coffeeSipTimer = Math.max(0, this.coffeeSipTimer - dt);
      if (this.ramenTimer > 0) this.ramenTimer = Math.max(0, this.ramenTimer - dt);
      if (this.stretchTimer > 0) this.stretchTimer = Math.max(0, this.stretchTimer - dt);
      if (this.danceTimer > 0) this.danceTimer = Math.max(0, this.danceTimer - dt);
      if (this.petTimer > 0) this.petTimer = Math.max(0, this.petTimer - dt);
      if (this.statePop > 0) this.statePop = Math.max(0, this.statePop - dt * 3.8);
      if (this.trophyBounce > 0) this.trophyBounce = Math.max(0, this.trophyBounce - dt * 2.2);
      if (this.snapshotFlash > 0) this.snapshotFlash = Math.max(0, this.snapshotFlash - dt * 3.6);
      if (this.customAnim) {
        this.customAnim.t += dt;
        if (this.customAnim.t >= this.customAnim.duration) {
          this.customAnim = null;
        }
      }
      if (this.sceneAction && this.sceneAction.active) {
        this.sceneAction.t += dt;
        if (this.sceneAction.t >= this.sceneAction.duration) {
          this.sceneAction.active = false;
          this.sceneAction.prop = null;
        }
      }
      Object.keys(this.propBounce).forEach((pid) => {
        if (this.propBounce[pid] > 0) {
          this.propBounce[pid] = Math.max(0, this.propBounce[pid] - dt * 1.15);
        }
      });

      // Update floating ambient dust motes
      for (const m of this.dustMotes) {
        m.x += Math.sin(this.time * 0.7 + m.phase) * m.speed * dt;
        m.y -= m.speed * 0.45 * dt;
        if (m.y < 36) {
          m.y = 405;
          m.x = 60 + Math.random() * 700;
        }
      }

      // Emit savory hearts/steam during ramen & music notes during disco dance!
      if (this.ramenTimer > 0 && Math.random() < dt * 4.5) {
        this._spawnHeart(this.charX + (Math.random() - 0.5) * 90, 260);
      }
      if (this.danceTimer > 0 && Math.random() < dt * 5.2) {
        const notes = ['♪', '♫', '♬', '★'];
        const cols = ['#EC4899', '#38BDF8', '#FACC15', '#A855F7'];
        const idx = Math.floor(Math.random() * notes.length);
        this._spawnFloatingText(this.charX + (Math.random() - 0.5) * 240, 220 + Math.random() * 90, notes[idx], cols[idx]);
      }

      // Pomodoro countdown tick
      if (this.pomodoro.active) {
        this.pomodoro.remainingSec -= dt;
        if (this.pomodoro.remainingSec <= 0) {
          this.pomodoro.active = false;
          this.pomodoro.remainingSec = 0;
          this.triggerReaction('stretch');
          this.setMessage('🍅 专注达成！伸个懒腰，按 M 切到「🐍 萌宠贪吃蛇」玩一局放松 5 分钟吧~', 6.5, true);
        }
      }

      // Smooth cloud pop-in scale springs
      for (const s of this.sessions) {
        const cur = this.cloudScaleMap[s.id] ?? 0.25;
        const target = s.id === this.activeSessionId ? 1.06 : (s.id === this.hoveredSessionId ? 1.04 : 0.96);
        this.cloudScaleMap[s.id] = lerp(cur, target, Math.min(1, dt * 12));
      }

      // Update choreographed physical Rubber Duck slapping action!
      if (this.duckAction.active) {
        this.duckAction.t += dt;
        const hitTimes = [0.26, 0.68, 1.10];
        hitTimes.forEach((ht, idx) => {
          if (this.duckAction.t >= ht && this.duckAction.lastHit < idx) {
            this.duckAction.lastHit = idx;
            this.duckSquash = 1.0;
            this.duckBounce = 0.85;
            if (this._canPlaySfx(true)) {
              this.sfx.playSlap();
              this.sfx.playDuckSqueak();
            }
            this._spawnImpactBurst(294, 412, '啪!', '#F59E0B', 26);
            this._spawnFloatingText(294, 382, idx === 2 ? '嘎嘎!!' : '嘎!', '#F97316');
          }
        });
        if (this.duckAction.t >= this.duckAction.duration) {
          this.duckAction.active = false;
        }
      }

      // Update choreographed physical GPU Chassis slap / kick action!
      if (this.rackAction.active) {
        this.rackAction.t += dt;
        if (this.rackAction.mode === 'slap') {
          const slapTimes = [0.44, 0.84, 1.24];
          slapTimes.forEach((st, idx) => {
            if (this.rackAction.t >= st && this.rackAction.lastHit < idx) {
              this.rackAction.lastHit = idx;
              this.rackShake = 0.95;
              this.rackSquash = 0.95;
              this.cameraShake = 6;
              if (this._canPlaySfx(true)) this.sfx.playSlap();
              this._spawnSparks(766, 265, 10, '#38BDF8');
              this._spawnImpactBurst(762, 265, idx === 2 ? '哐!' : '啪!', '#F97316', 32);
            }
          });
        } else {
          // Flying cartoon foot kick!
          const kickTimes = [0.58, 1.22];
          kickTimes.forEach((kt, idx) => {
            if (this.rackAction.t >= kt && this.rackAction.lastHit < idx) {
              this.rackAction.lastHit = idx;
              this.rackShake = 1.25;
              this.rackSquash = 1.3;
              this.trophyBounce = 1.0;
              this.cameraShake = 11;
              if (this._canPlaySfx(true)) this.sfx.playKick();
              this._spawnSparks(764, 342, 16, '#FACC15');
              this._spawnImpactBurst(764, 342, idx === 0 ? 'DUANG!!' : '咣当!!', '#EF4444', 44);
            }
          });
        }
        if (this.rackAction.t >= this.rackAction.duration) {
          this.rackAction.active = false;
        }
      }

      // Continuous physical bug-fixing choreography in 'debugging' state (slap -> slap -> FLYING KICK -> smug glasses push!)
      if (this.state === 'debugging' && !this.rackAction.active && !this.duckAction.active) {
        const cycleDur = 4.2;
        const cycleNum = Math.floor(this.stateTime / cycleDur);
        const phase = this.stateTime % cycleDur;
        const events = [
          { t: 0.55, kind: 'slap', label: '啪!' },
          { t: 1.05, kind: 'slap', label: '哐!' },
          { t: 2.18, kind: 'kick', label: 'DUANG!!' },
          { t: 3.35, kind: 'glare' }
        ];
        events.forEach((ev, idx) => {
          const eventKey = cycleNum * 10 + idx;
          if (phase >= ev.t && this.debugLastHit < eventKey) {
            this.debugLastHit = eventKey;
            if (ev.kind === 'slap') {
              this.rackShake = 0.9;
              this.rackSquash = 0.9;
              this.cameraShake = 5.5;
              if (this._canPlaySfx(false)) this.sfx.playSlap();
              this._spawnSparks(766, 265, 10, '#38BDF8');
              this._spawnImpactBurst(762, 265, ev.label, '#F97316', 32);
            } else if (ev.kind === 'kick') {
              this.rackShake = 1.3;
              this.rackSquash = 1.35;
              this.trophyBounce = 1.0;
              this.cameraShake = 12;
              if (this._canPlaySfx(false)) this.sfx.playKick();
              this._spawnSparks(764, 342, 18, '#FACC15');
              this._spawnImpactBurst(764, 342, ev.label, '#EF4444', 46);
            } else if (ev.kind === 'glare') {
              this.glassesPushTimer = 0.75;
              this.glassesGlare = 1.0;
            }
          }
        });
      }

      // Smoothly roll swivel chair horizontally to reach GPU chassis or rubber duck!
      let targetCharX = 472;
      if (this.rackAction.active) {
        const leave = this.rackAction.t > this.rackAction.duration - 0.35;
        targetCharX = leave ? 472 : (this.rackAction.mode === 'kick' ? 598 : 614);
      } else if (this.state === 'debugging') {
        const phase = this.stateTime % 4.2;
        targetCharX = phase < 1.6 ? 614 : phase < 3.2 ? 598 : 560;
      } else if (this.sceneAction && this.sceneAction.active && this.sceneAction.prop) {
        const leave = this.sceneAction.t > this.sceneAction.duration - 0.25;
        const dir = this.sceneAction.prop.armSide === 'left' ? -1 : 1;
        targetCharX = leave ? 472 : 472 + dir * 44;
      } else if (this.duckAction.active) {
        const leave = this.duckAction.t > this.duckAction.duration - 0.25;
        targetCharX = leave ? 472 : 430;
      }
      this.charX = lerp(this.charX, targetCharX, Math.min(1, dt * 10));

      // Periodic idle coffee sip micro-gag!
      if (this.state === 'idle' && this.coffeeSipTimer <= 0) {
        this.idleGagCooldown -= dt;
        if (this.idleGagCooldown <= 0) {
          this.coffeeSipTimer = 2.3;
          this.idleGagCooldown = 7.5 + Math.random() * 5;
        }
      }

      // Periodic glasses push, anime glint & whiteboard sketch micro-animations while working!
      if (this.state === 'thinking') {
        if (Math.floor(this.stateTime * 0.55) !== Math.floor((this.stateTime - dt) * 0.55)) {
          this.glassesPushTimer = 1.05;
          this.glassesGlare = 1.0;
          if (Math.floor(this.stateTime) % 4 === 0) {
            this.whiteboardSeed = (this.whiteboardSeed + 1) % 3;
            this._spawnFloatingText(this.charX + 24, 138, '💡', '#F59E0B');
          }
        }
      } else if (this.state === 'reading') {
        if (Math.floor(this.stateTime * 0.45) !== Math.floor((this.stateTime - dt) * 0.45)) {
          this.glassesPushTimer = 0.72;
          this.glassesGlare = 0.75;
        }
      }

      // Auto-advance progress in running mode for visual liveliness
      if (this.state === 'running') {
        this.progress = (this.progress + dt * 16) % 100;
      }

      // Continuous state-specific particles & subtle SFX
      this._emitStateParticles(dt);

      // Speech bubble typewriter & pop-in (snappy summary reveal)
      if (this.bubble.timer > 0) {
        this.bubble.timer = Math.max(0, this.bubble.timer - dt);
        this.bubble.scale = lerp(this.bubble.scale, 1.0, dt * 15);
        this.bubble.shownChars = Math.min(this.bubble.text.length, this.bubble.shownChars + dt * 50);
      } else {
        this.bubble.scale = lerp(this.bubble.scale, 0, dt * 12);
      }

      // Update particles (hard cap at 260 so rapid clicks never cause frame drops)
      if (this.particles.length > 260) {
        this.particles.splice(0, this.particles.length - 260);
      }
      for (let i = this.particles.length - 1; i >= 0; i--) {
        const p = this.particles[i];
        p.life -= dt;
        if (p.life <= 0) {
          this.particles.splice(i, 1);
          continue;
        }
        p.x += p.vx * dt;
        p.y += p.vy * dt;
        if (p.kind === 'confetti') {
          p.vy += 320 * dt;
          p.vx *= 0.985;
          p.rot += p.vrot * dt;
        } else if (p.kind === 'spark' || p.kind === 'keycap') {
          p.vy += 480 * dt;
          if (p.rot !== undefined) p.rot += p.vrot * dt;
        } else if (p.kind === 'paper') {
          p.vy += 170 * dt;
          p.vx += Math.sin(this.time * 6 + i) * 35 * dt;
          p.rot += p.vrot * dt;
        } else if (p.kind === 'smoke') {
          p.size += 18 * dt;
          p.vx += Math.sin(this.time * 4 + i) * 14 * dt;
        } else if (p.kind === 'zzz') {
          p.x += Math.sin(this.time * 3 + i) * 16 * dt;
        } else if (p.kind === 'orb') {
          p.t += dt * 1.9;
        }
      }
    }

    _emitStateParticles(dt) {
      // Coffee mug steam (only when the legacy AI-Lab desk mug is present on desk!)
      const backbone = global.SCENE_BACKBONES && global.SCENE_BACKBONES[this.sceneId];
      const hasLegacyMug = !backbone || backbone.useLegacyDesk;
      if (hasLegacyMug && this.coffeeSipTimer <= 0 && Math.random() < dt * 3.5) {
        this.particles.push({
          kind: 'steam',
          x: 644 + (Math.random() - 0.5) * 18,
          y: 396,
          vx: (Math.random() - 0.5) * 10,
          vy: -28 - Math.random() * 14,
          size: 5 + Math.random() * 5,
          life: 1.4,
          maxLife: 1.4
        });
      }

      if (this.state === 'coding') {
        // Flying keycaps + mechanical keyboard clicks
        this.keyClickTimer -= dt;
        if (this.keyClickTimer <= 0) {
          this.keyClickTimer = 0.08 + Math.random() * 0.06;
          if (this._canPlaySfx(false) && Math.random() < 0.5) this.sfx.playKeyClick();
        }
        if (Math.random() < dt * 9 * this.intensity) {
          const keys = ['Ctrl', 'C', 'V', 'Enter', 'Tab', ';', '{', '}', 'Esc', 'F5'];
          this.particles.push({
            kind: 'keycap',
            x: 375 + Math.random() * 195,
            y: 454,
            vx: (Math.random() - 0.5) * 210,
            vy: -170 - Math.random() * 170,
            rot: (Math.random() - 0.5) * 0.8,
            vrot: (Math.random() - 0.5) * 12,
            label: keys[Math.floor(Math.random() * keys.length)],
            life: 0.95,
            maxLife: 0.95
          });
        }
      } else if (this.state === 'thinking') {
        if (Math.random() < dt * 2.8) {
          const syms = ['?', '∑', '∇', 'λ', 'AI', 'O(1)', '?!', '∞'];
          const side = Math.random() < 0.5 ? -1 : 1;
          this.particles.push({
            kind: 'text',
            x: this.charX + side * (60 + Math.random() * 55),
            y: 195 + (Math.random() - 0.5) * 45,
            vx: side * (12 + Math.random() * 18),
            vy: -36 - Math.random() * 20,
            text: syms[Math.floor(Math.random() * syms.length)],
            color: '#7C3AED',
            life: 1.5,
            maxLife: 1.5
          });
        }
      } else if (this.state === 'waiting') {
        if (Math.random() < dt * 1.45) {
          const tags = ['🔔', '批?', '✨', '🛡️'];
          const side = Math.random() < 0.35 ? -1 : 1;
          this.particles.push({
            kind: 'text',
            x: this.charX + side * (72 + Math.random() * 44),
            y: 196 + (Math.random() - 0.5) * 38,
            vx: side * (10 + Math.random() * 14),
            vy: -32 - Math.random() * 18,
            text: tags[Math.floor(Math.random() * tags.length)],
            color: '#D97706',
            life: 1.45,
            maxLife: 1.45
          });
        }
      } else if (this.state === 'error') {
        // Smoke from GPU rack + sweat drops from head + occasional sparks
        if (Math.random() < dt * 8) {
          this.particles.push({
            kind: 'smoke',
            x: 828 + (Math.random() - 0.5) * 60,
            y: 162,
            vx: (Math.random() - 0.5) * 28,
            vy: -48 - Math.random() * 34,
            size: 12 + Math.random() * 10,
            life: 1.6,
            maxLife: 1.6
          });
        }
        if (Math.random() < dt * 6) {
          const side = Math.random() < 0.5 ? -1 : 1;
          this.particles.push({
            kind: 'sweat',
            x: this.charX + side * 68,
            y: 222 + (Math.random() - 0.5) * 28,
            vx: side * (65 + Math.random() * 65),
            vy: -60 - Math.random() * 50,
            life: 0.75,
            maxLife: 0.75
          });
        }
        if (Math.random() < dt * 4) {
          this._spawnSparks(820 + (Math.random() - 0.5) * 50, 210 + Math.random() * 120, 3, '#FF595E');
        }
      } else if (this.state === 'running') {
        // Glowing data orbs flying between desk and GPU tower
        if (Math.random() < dt * 6.5) {
          const toRack = Math.random() < 0.65;
          this.particles.push({
            kind: 'orb',
            t: 0,
            fromX: toRack ? 560 : 770,
            fromY: toRack ? 415 : 270,
            toX: toRack ? 770 : 260,
            toY: toRack ? 260 : 345,
            color: toRack ? '#F59E0B' : '#38BDF8',
            life: 0.65,
            maxLife: 0.65
          });
        }
      } else if (this.state === 'searching') {
        if (Math.random() < dt * 2.2) {
          this._spawnFlyingPapers(this.charX, 395, 1);
        }
      } else if (this.state === 'reading') {
        this.pageFlipTimer -= dt;
        if (this.pageFlipTimer <= 0) {
          this.pageFlipTimer = 0.85;
          if (this._canPlaySfx(false)) this.sfx.playPageFlip();
          const tags = ['核心逻辑', 'AST', 'TODO', 'PDF', '摘要', '接口'];
          this._spawnFloatingText(
            this.charX + (Math.random() - 0.5) * 110,
            260,
            tags[Math.floor(Math.random() * tags.length)],
            '#0284C7'
          );
        }
      } else if (this.state === 'sleeping') {
        if (Math.random() < dt * 1.45) {
          this.particles.push({
            kind: 'zzz',
            x: 520,
            y: 245,
            vx: 18,
            vy: -38,
            size: 16 + Math.random() * 14,
            life: 2.3,
            maxLife: 2.3
          });
        }
      } else if (this.state === 'success') {
        if (Math.random() < dt * 7) {
          this._spawnConfettiBurst(120 + Math.random() * 720, -10, 2);
        }
      }
    }

    render() {
      if (!this.ctx || !this.canvas) return;
      const ctx = this.ctx;
      const cw = this.canvas.width;
      const ch = this.canvas.height;

      ctx.save();
      ctx.clearRect(0, 0, cw, ch);

      // Fit 960x580 virtual stage cleanly into canvas with seamless panoramic edge extension (zero side bars!)
      const scale = Math.min(cw / W, ch / H);
      const offsetX = (cw - W * scale) * 0.5;
      const offsetY = (ch - H * scale) * 0.5;
      const padX = Math.ceil(offsetX / Math.max(0.001, scale)) + 16;
      const padY = Math.ceil(offsetY / Math.max(0.001, scale)) + 16;
      const fullX = -padX;
      const fullY = -padY;
      const fullW = W + padX * 2;
      const fullH = H + padY * 2;

      ctx.translate(offsetX, offsetY);
      ctx.scale(scale, scale);

      // Subtle camera shake for comedic impact (applied uniformly so edges never tear)
      if (this.cameraShake > 0.2 || this.state === 'error') {
        const mag = this.cameraShake + (this.state === 'error' ? 2.2 : 0);
        ctx.translate((Math.random() - 0.5) * mag, (Math.random() - 0.5) * mag);
      }

      // 0. Seamless panoramic room wall / wallpaper bleed outside 960x580 core stage
      const fullBleedHandled = this._drawSeamlessStageOverflow(ctx, padX, padY);

      // 1. Core 960x580 Background Scene (12 built-in themes + custom/pack scenes)
      ctx.save();
      ctx.beginPath();
      ctx.rect(0, 0, W, H);
      ctx.clip();
      this._drawSceneBackdrop(ctx, fullBleedHandled);
      ctx.restore();

      // 1b. Host Local-Time Circadian Background Brightness across entire panoramic window!
      this._drawCircadianBackdropBrightness(ctx, fullX, fullY, fullW, fullH);

      // 2. Speed lines / Dramatic Aura behind character
      this._drawBehindCharacterFX(ctx);

      // 3. Swivel Chair & Lab Leader Torso + Head (behind desk edge)
      const rig = this._computeCharacterRig();
      this._drawChairAndBody(ctx, rig);

      // 4. Foreground Lab Desk (extended seamlessly edge-to-edge), Monitors, Keyboard & Props
      this._drawDeskAndProps(ctx, padX, padY);

      // 5. Character Foreground Arms & Held Props (above desk & keyboard for true 2.5D depth!)
      this._drawCharacterForegroundArms(ctx, rig);

      // 6. Ambient Lighting / Circadian Foreground Overlay across entire panoramic window
      this._drawLightingOverlay(ctx, fullX, fullY, fullW, fullH);

      // 7. Floating Foreground Particles (confetti, keycaps, smoke, Zzz, orbs)
      this._drawParticles(ctx);

      // 8. Disco Ball & RGB Party Spotlights when dancing!
      if (this.danceTimer > 0) {
        this._drawDiscoOverlay(ctx);
      }

      // 9. Victory Banner (in success state, only when no session clouds occupy the top sky)
      if (this.state === 'success' && (!this.modules.sessionClouds || this.sessions.length === 0)) {
        this._drawVictoryBanner(ctx);
      }

      // 10. Multi-Session Floating Fluffy Cloud Briefings (respects sessionClouds module toggle!)
      if (this.modules.sessionClouds && this.sessions.length > 0) {
        this._drawSessionClouds(ctx);
      } else if (!this.modules.sessionClouds) {
        this.cloudRects = [];
      }

      // 11. File Drag-Over Catch Zone Halo
      if (this.fileDragHover) {
        this._drawFileDropZoneOverlay(ctx);
      }

      // 12. Comic Speech Bubble
      if (this.bubble.scale > 0.05 && this.bubble.text) {
        this._drawSpeechBubble(ctx);
      }

      // 12b. Universal Floating Pomodoro Timer Pill (works cleanly across all 12 scenes!)
      if (this.modules.pomodoro && this.pomodoro.active && this.pomodoro.remainingSec > 0) {
        this._drawPomodoroBadge(ctx);
      }

      // 13. Camera Snapshot Shutter Flash
      if (this.snapshotFlash > 0.01) {
        ctx.fillStyle = `rgba(255, 255, 255, ${(this.snapshotFlash * 0.88).toFixed(2)})`;
        ctx.fillRect(fullX, fullY, fullW, fullH);
      }

      ctx.restore();
    }

    _drawSeamlessStageOverflow(ctx, padX, padY) {
      const fx = -padX;
      const fy = -padY;
      const fw = W + padX * 2;
      const fh = H + padY * 2;

      const drawFullCoverImage = (img, vigBottomAlpha = 0.24) => {
        const iw = img.naturalWidth || img.width || W;
        const ih = img.naturalHeight || img.height || H;
        const sc = Math.max(fw / iw, fh / ih);
        const dw = iw * sc;
        const dh = ih * sc;
        ctx.save();
        ctx.drawImage(img, fx + (fw - dw) * 0.5, fy + (fh - dh) * 0.5, dw, dh);
        const vig = ctx.createLinearGradient(0, fy, 0, fy + fh);
        vig.addColorStop(0, 'rgba(15, 23, 42, 0.14)');
        vig.addColorStop(0.55, 'rgba(15, 23, 42, 0.04)');
        vig.addColorStop(1, `rgba(15, 23, 42, ${vigBottomAlpha})`);
        ctx.fillStyle = vig;
        ctx.fillRect(fx, fy, fw, fh);
        ctx.restore();
      };

      // Open Pack Scene: full-bleed background image or palette
      const packScene = this._getActivePack(this.sceneId);
      if (packScene && packScene.scene) {
        const bgImg = this._getCachedImage(packScene.scene.background);
        if (bgImg) {
          drawFullCoverImage(bgImg, 0.22);
          return true;
        }
        const pal = packScene.scene.palette || {};
        const grad = ctx.createLinearGradient(0, 0, 0, 435);
        grad.addColorStop(0, pal.wallTop || '#1E293B');
        grad.addColorStop(1, pal.wallBottom || '#334155');
        ctx.fillStyle = grad;
        ctx.fillRect(fx, fy, fw, 435 - fy);
        ctx.fillStyle = '#0F172A';
        ctx.fillRect(fx, 425, fw, fh - (425 - fy));
        return false;
      }

      // Custom Uploaded Wallpaper: seamless full-bleed cover across entire window
      if (this.sceneId === 'custom' && this.customSceneReady && this.customSceneImg) {
        drawFullCoverImage(this.customSceneImg, 0.24);
        return true;
      }

      const drawDadoLine = (y, color, width = 3) => {
        ctx.strokeStyle = color;
        ctx.lineWidth = width;
        ctx.beginPath();
        ctx.moveTo(fx, y);
        ctx.lineTo(fx + fw, y);
        ctx.stroke();
      };

      ctx.save();
      const sid = this.sceneId;

      if (sid === 'pixel-arcade') {
        const g = ctx.createLinearGradient(0, 0, 0, 435);
        g.addColorStop(0, '#1B0B3B');
        g.addColorStop(0.65, '#2E1065');
        g.addColorStop(1, '#4C1D95');
        ctx.fillStyle = g;
        ctx.fillRect(fx, fy, fw, 435 - fy);
        ctx.fillStyle = '#1E1B4B';
        ctx.fillRect(fx, 325, fw, 110);
        drawDadoLine(325, '#FACC15', 3);
        ctx.fillStyle = '#0F172A';
        ctx.fillRect(fx, 425, fw, fh - (425 - fy));
      } else if (sid === 'cyber-tokyo') {
        const g = ctx.createLinearGradient(0, 0, 0, 435);
        g.addColorStop(0, '#0B1026');
        g.addColorStop(0.65, '#161B3B');
        g.addColorStop(1, '#221C4A');
        ctx.fillStyle = g;
        ctx.fillRect(fx, fy, fw, 435 - fy);
        ctx.strokeStyle = 'rgba(56, 189, 248, 0.12)';
        ctx.lineWidth = 1.4;
        for (let x = Math.floor(fx / 48) * 48; x <= fx + fw; x += 48) {
          ctx.beginPath();
          ctx.moveTo(x, fy);
          ctx.lineTo(x, 425);
          ctx.stroke();
        }
        for (let y = 0; y <= 425; y += 48) {
          ctx.beginPath();
          ctx.moveTo(fx, y);
          ctx.lineTo(fx + fw, y);
          ctx.stroke();
        }
        drawDadoLine(325, '#EC4899', 3);
        ctx.fillStyle = '#0F172A';
        ctx.fillRect(fx, 425, fw, fh - (425 - fy));
      } else if (sid === 'cozy-dorm') {
        const g = ctx.createLinearGradient(0, 0, 0, 435);
        g.addColorStop(0, '#3B2F4A');
        g.addColorStop(0.55, '#59425B');
        g.addColorStop(1, '#7D5A5A');
        ctx.fillStyle = g;
        ctx.fillRect(fx, fy, fw, 435 - fy);
        ctx.fillStyle = '#8B5E3C';
        ctx.fillRect(fx, 315, fw, 120);
        ctx.strokeStyle = 'rgba(22, 22, 26, 0.22)';
        ctx.lineWidth = 2;
        for (let x = Math.floor(fx / 48) * 48; x <= fx + fw; x += 48) {
          ctx.beginPath();
          ctx.moveTo(x, 315);
          ctx.lineTo(x, 435);
          ctx.stroke();
        }
        drawDadoLine(315, INK, 3);
        ctx.strokeStyle = '#1F2937';
        ctx.lineWidth = 2.4;
        ctx.beginPath();
        ctx.moveTo(fx, 6);
        ctx.lineTo(0, 14);
        ctx.moveTo(W, 14);
        ctx.lineTo(fx + fw, 6);
        ctx.stroke();
        ctx.fillStyle = '#6B4423';
        ctx.fillRect(fx, 425, fw, fh - (425 - fy));
      } else if (sid === 'space-station') {
        const g = ctx.createLinearGradient(0, 0, 0, 435);
        g.addColorStop(0, '#0B132B');
        g.addColorStop(0.55, '#1C2541');
        g.addColorStop(1, '#2D3A5B');
        ctx.fillStyle = g;
        ctx.fillRect(fx, fy, fw, 435 - fy);
        ctx.fillStyle = '#1E293B';
        ctx.fillRect(fx, 325, fw, 110);
        drawDadoLine(325, '#38BDF8', 2.5);
        ctx.fillStyle = '#0F172A';
        ctx.fillRect(fx, 425, fw, fh - (425 - fy));
      } else if (sid === 'zen-cafe') {
        const g = ctx.createLinearGradient(0, 0, 0, 435);
        g.addColorStop(0, '#FFF8EB');
        g.addColorStop(1, '#F3E3C9');
        ctx.fillStyle = g;
        ctx.fillRect(fx, fy, fw, 435 - fy);
        ctx.fillStyle = '#B7D3B0';
        ctx.fillRect(fx, 325, fw, 110);
        drawDadoLine(325, INK, 3);
        ctx.fillStyle = '#D9B99B';
        ctx.fillRect(fx, 425, fw, fh - (425 - fy));
      } else if (sid === 'bamboo-study') {
        const g = ctx.createLinearGradient(0, 0, 0, 435);
        g.addColorStop(0, '#FBF5E6');
        g.addColorStop(1, '#EADBB8');
        ctx.fillStyle = g;
        ctx.fillRect(fx, fy, fw, 435 - fy);
        ctx.fillStyle = '#8C5A3C';
        ctx.fillRect(fx, 325, fw, 110);
        drawDadoLine(325, INK, 3);
        ctx.fillStyle = '#6D432B';
        ctx.fillRect(fx, 425, fw, fh - (425 - fy));
      } else if (sid === 'sunlit-garden') {
        const g = ctx.createLinearGradient(0, 0, 0, 435);
        g.addColorStop(0, '#E0F7FA');
        g.addColorStop(0.55, '#F1F8E9');
        g.addColorStop(1, '#DCEDC8');
        ctx.fillStyle = g;
        ctx.fillRect(fx, fy, fw, 435 - fy);
        ctx.fillStyle = '#C5E1A5';
        ctx.fillRect(fx, 325, fw, 110);
        drawDadoLine(325, INK, 3);
        ctx.fillStyle = '#D7CCC8';
        ctx.fillRect(fx, 425, fw, fh - (425 - fy));
      } else if (sid === 'magic-study') {
        const g = ctx.createLinearGradient(0, 0, 0, 440);
        g.addColorStop(0, '#251B3A');
        g.addColorStop(1, '#181129');
        ctx.fillStyle = g;
        ctx.fillRect(fx, fy, fw, fh);
      } else if (sid === 'starry-camp') {
        const g = ctx.createLinearGradient(0, 0, 0, 420);
        g.addColorStop(0, '#0B132B');
        g.addColorStop(0.55, '#1C2541');
        g.addColorStop(1, '#3A506B');
        ctx.fillStyle = g;
        ctx.fillRect(fx, fy, fw, 440 - fy);
        // Continue distant mountain silhouettes smoothly into side margins
        ctx.fillStyle = '#152238';
        ctx.beginPath();
        ctx.moveTo(fx, 368);
        ctx.lineTo(0, 360);
        ctx.lineTo(0, 440);
        ctx.lineTo(fx, 440);
        ctx.closePath();
        ctx.fill();
        ctx.beginPath();
        ctx.moveTo(W, 330);
        ctx.lineTo(fx + fw, 344);
        ctx.lineTo(fx + fw, 440);
        ctx.lineTo(W, 440);
        ctx.closePath();
        ctx.fill();
        // Continue overhead string light wire seamlessly off both edges
        ctx.strokeStyle = '#475569';
        ctx.lineWidth = 2.4;
        ctx.beginPath();
        ctx.moveTo(fx, 50);
        ctx.lineTo(0, 62);
        ctx.moveTo(W, 56);
        ctx.lineTo(fx + fw, 44);
        ctx.stroke();
        ctx.fillStyle = '#0F172A';
        ctx.fillRect(fx, 425, fw, fh - (425 - fy));
      } else if (sid === 'snow-onsen') {
        const g = ctx.createLinearGradient(0, 0, 0, 440);
        g.addColorStop(0, '#EFE4D2');
        g.addColorStop(1, '#DECBB0');
        ctx.fillStyle = g;
        ctx.fillRect(fx, fy, fw, 445 - fy);
        // Extend top wooden cedar beam seamlessly
        ctx.fillStyle = '#8C5E3C';
        ctx.fillRect(fx, fy, fw, 32 - fy);
        drawDadoLine(32, '#2F2530', 3.2);
        ctx.fillStyle = '#DECBB0';
        ctx.fillRect(fx, 425, fw, fh - (425 - fy));
      } else if (sid === 'cat-cafe') {
        const g = ctx.createLinearGradient(0, 0, 0, 440);
        g.addColorStop(0, '#FFF7ED');
        g.addColorStop(1, '#FFEDD5');
        ctx.fillStyle = g;
        ctx.fillRect(fx, fy, fw, 445 - fy);
        ctx.fillStyle = '#F5D8B8';
        ctx.fillRect(fx, 310, fw, 135);
        drawDadoLine(310, '#D9B18A', 3);
        ctx.fillStyle = '#F5D8B8';
        ctx.fillRect(fx, 425, fw, fh - (425 - fy));
      } else {
        // Default: AI Lab (host local-time circadian wall + dado rail + subtle tile grid + floor)
        const g = ctx.createLinearGradient(0, 0, 0, 430);
        g.addColorStop(0, this.theme.wallTop);
        g.addColorStop(1, this.theme.wallBottom);
        ctx.fillStyle = g;
        ctx.fillRect(fx, fy, fw, 435 - fy);
        ctx.strokeStyle = 'rgba(0, 0, 0, 0.035)';
        ctx.lineWidth = 1.5;
        for (let x = Math.floor(fx / 64) * 64; x <= fx + fw; x += 64) {
          ctx.beginPath();
          ctx.moveTo(x, fy);
          ctx.lineTo(x, 425);
          ctx.stroke();
        }
        ctx.fillStyle = 'rgba(0, 0, 0, 0.06)';
        ctx.fillRect(fx, 325, fw, 110);
        drawDadoLine(325, INK, 3);
        ctx.fillStyle = lerpColor('#C7A687', '#6E5E52', clamp(this.theme.ambientDark * 0.9, 0, 1));
        ctx.fillRect(fx, 425, fw, fh - (425 - fy));
      }
      ctx.restore();
      return false;
    }

    _drawSceneBackdrop(ctx, fullBleedHandled = false) {
      const packScene = this._getActivePack(this.sceneId);
      if (packScene && packScene.scene) {
        this._drawPackSceneBackdrop(ctx, packScene.scene, fullBleedHandled);
        return;
      }
      if (this.sceneId === 'custom' && this.customSceneReady && this.customSceneImg) {
        if (!fullBleedHandled) this._drawCustomSceneBackground(ctx);
        if (this.modules.stickyNote) this._drawCustomStickyPinIfNeeded(ctx, 26, 52);
        return;
      }
      if (this.sceneId === 'cozy-dorm') {
        this._drawCozyDormBackdrop(ctx);
        return;
      }
      if (this.sceneId === 'cyber-tokyo') {
        this._drawCyberTokyoBackdrop(ctx);
        return;
      }
      if (this.sceneId === 'zen-cafe') {
        this._drawZenCafeBackdrop(ctx);
        return;
      }
      if (this.sceneId === 'space-station') {
        this._drawSpaceStationBackdrop(ctx);
        return;
      }
      if (this.sceneId === 'bamboo-study') {
        this._drawBambooStudyBackdrop(ctx);
        return;
      }
      if (this.sceneId === 'pixel-arcade') {
        this._drawPixelArcadeBackdrop(ctx);
        return;
      }
      if (this.sceneId === 'sunlit-garden') {
        this._drawSunlitGardenBackdrop(ctx);
        return;
      }
      if (this.sceneId === 'magic-study' && typeof global.drawMagicStudyBackdrop === 'function') {
        global.drawMagicStudyBackdrop(ctx, this);
        return;
      }
      if (this.sceneId === 'starry-camp' && typeof global.drawStarryCampBackdrop === 'function') {
        global.drawStarryCampBackdrop(ctx, this);
        return;
      }
      if (this.sceneId === 'snow-onsen' && typeof global.drawSnowOnsenBackdrop === 'function') {
        global.drawSnowOnsenBackdrop(ctx, this);
        return;
      }
      if (this.sceneId === 'cat-cafe' && typeof global.drawCatCafeBackdrop === 'function') {
        global.drawCatCafeBackdrop(ctx, this);
        return;
      }
      // Default: AI Lab
      this._drawRoomBackground(ctx);
      this._drawWindow(ctx);
      this._drawWhiteboard(ctx);
      this._drawSafeDaysPoster(ctx);
      this._drawEmergencySiren(ctx);
      this._drawGpuRack(ctx);
    }

    _drawPackSceneBackdrop(ctx, scSpec, fullBleedHandled = false) {
      if (!fullBleedHandled) {
        const bgImg = this._getCachedImage(scSpec.background);
        if (bgImg) {
          const iw = bgImg.naturalWidth || bgImg.width || W;
          const ih = bgImg.naturalHeight || bgImg.height || H;
          const sc = Math.max(W / iw, H / ih);
          const dw = iw * sc;
          const dh = ih * sc;
          ctx.save();
          ctx.drawImage(bgImg, (W - dw) * 0.5, (H - dh) * 0.5, dw, dh);
          const vig = ctx.createLinearGradient(0, 0, 0, H);
          vig.addColorStop(0, 'rgba(15, 23, 42, 0.14)');
          vig.addColorStop(0.6, 'rgba(15, 23, 42, 0.04)');
          vig.addColorStop(1, 'rgba(15, 23, 42, 0.22)');
          ctx.fillStyle = vig;
          ctx.fillRect(0, 0, W, H);
          ctx.restore();
        } else {
          const pal = scSpec.palette || {};
          const grad = ctx.createLinearGradient(0, 0, 0, 435);
          grad.addColorStop(0, pal.wallTop || '#1E293B');
          grad.addColorStop(1, pal.wallBottom || '#334155');
          ctx.fillStyle = grad;
          ctx.fillRect(0, 0, W, 435);
          ctx.fillStyle = '#0F172A';
          ctx.fillRect(0, 425, W, 155);
        }
      }
      this._drawAmbientEffect(ctx, scSpec.ambientEffect || 'dust');
      if (this.modules.stickyNote) {
        this._drawCustomStickyPinIfNeeded(ctx, 26, 52);
      }
    }

    _drawAmbientEffect(ctx, kind) {
      if (!kind || kind === 'none') return;
      ctx.save();
      const t = this.time;
      if (kind === 'rain') {
        ctx.strokeStyle = 'rgba(125, 211, 252, 0.45)';
        ctx.lineWidth = 1.8;
        for (let i = 0; i < 28; i++) {
          const rx = (i * 53 + t * 40) % W;
          const ry = (i * 67 + t * 240) % 430;
          ctx.beginPath();
          ctx.moveTo(rx, ry);
          ctx.lineTo(rx - 6, ry + 18);
          ctx.stroke();
        }
      } else if (kind === 'snow') {
        ctx.fillStyle = 'rgba(255, 255, 255, 0.78)';
        for (let i = 0; i < 26; i++) {
          const sx = (i * 71 + Math.sin(t * 1.4 + i) * 24 + W) % W;
          const sy = (i * 47 + t * (28 + (i % 4) * 8)) % 430;
          ctx.beginPath();
          ctx.arc(sx, sy, 2 + (i % 3) * 1.2, 0, Math.PI * 2);
          ctx.fill();
        }
      } else if (kind === 'petals') {
        for (let i = 0; i < 18; i++) {
          const px = (i * 83 + t * 34 + Math.sin(t * 2 + i) * 18) % W;
          const py = (i * 59 + t * 26) % 430;
          ctx.save();
          ctx.translate(px, py);
          ctx.rotate(t * 1.6 + i);
          ctx.fillStyle = i % 2 === 0 ? 'rgba(251, 182, 206, 0.82)' : 'rgba(253, 224, 71, 0.78)';
          ctx.beginPath();
          ctx.ellipse(0, 0, 5.5, 3, 0, 0, Math.PI * 2);
          ctx.fill();
          ctx.restore();
        }
      } else if (kind === 'stars' || kind === 'fireflies') {
        for (let i = 0; i < 24; i++) {
          const x = (i * 79 + 30) % (W - 60);
          const y = 30 + ((i * 53) % 340) + (kind === 'fireflies' ? Math.sin(t * 1.5 + i) * 12 : 0);
          const a = 0.25 + 0.7 * Math.abs(Math.sin(t * 2.1 + i * 1.3));
          ctx.fillStyle = kind === 'fireflies'
            ? `rgba(190, 242, 100, ${a.toFixed(2)})`
            : `rgba(254, 240, 138, ${a.toFixed(2)})`;
          ctx.beginPath();
          ctx.arc(x, y, kind === 'fireflies' ? 3.2 : 1.6 + (i % 2) * 1.1, 0, Math.PI * 2);
          ctx.fill();
        }
      }
      ctx.restore();
    }

    _drawSpaceStationBackdrop(ctx) {
      // Sleek orbital command cabin bulkhead
      const grad = ctx.createLinearGradient(0, 0, 0, 435);
      grad.addColorStop(0, '#0B132B');
      grad.addColorStop(0.55, '#1C2541');
      grad.addColorStop(1, '#2D3A5B');
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, W, 435);

      // Metallic cabin panel seams & rivets
      ctx.save();
      ctx.strokeStyle = 'rgba(148, 163, 184, 0.22)';
      ctx.lineWidth = 2;
      for (let x = 160; x < W; x += 160) {
        ctx.beginPath();
        ctx.moveTo(x, 0);
        ctx.lineTo(x, 425);
        ctx.stroke();
      }
      ctx.fillStyle = '#1E293B';
      ctx.fillRect(0, 325, W, 110);
      ctx.strokeStyle = '#38BDF8';
      ctx.lineWidth = 2.5;
      ctx.beginPath();
      ctx.moveTo(0, 325);
      ctx.lineTo(W, 325);
      ctx.stroke();
      ctx.restore();
      ctx.fillStyle = '#0F172A';
      ctx.fillRect(0, 425, W, 155);

      // Curved Orbital Porthole Viewport looking out at glowing Earth!
      const cx = 140, cy = 132, pr = 96;
      ctx.save();
      ctx.beginPath();
      ctx.arc(cx, cy, pr, 0, Math.PI * 2);
      ctx.save();
      ctx.clip();
      ctx.fillStyle = '#020617';
      ctx.fillRect(cx - pr, cy - pr, pr * 2, pr * 2);
      // Twinkling deep-space stars
      for (let i = 0; i < 24; i++) {
        const sx = cx - pr + ((i * 37) % (pr * 2));
        const sy = cy - pr + ((i * 29) % (pr * 2));
        const a = 0.35 + 0.65 * Math.abs(Math.sin(this.time * 2 + i));
        ctx.fillStyle = `rgba(255, 255, 255, ${a.toFixed(2)})`;
        ctx.beginPath();
        ctx.arc(sx, sy, 1.2 + (i % 2), 0, Math.PI * 2);
        ctx.fill();
      }
      // Glowing curved Earth horizon
      const earthG = ctx.createRadialGradient(cx + 25, cy + 128, 30, cx + 25, cy + 128, 130);
      earthG.addColorStop(0, '#38BDF8');
      earthG.addColorStop(0.75, '#0284C7');
      earthG.addColorStop(1, '#7DD3FC');
      ctx.fillStyle = earthG;
      ctx.beginPath();
      ctx.arc(cx + 25, cy + 128, 122, 0, Math.PI * 2);
      ctx.fill();
      // White swirling cloud bands on Earth
      ctx.fillStyle = 'rgba(255, 255, 255, 0.55)';
      ctx.beginPath();
      ctx.ellipse(cx - 10, cy + 52, 34, 9, -0.25, 0, Math.PI * 2);
      ctx.ellipse(cx + 46, cy + 68, 28, 8, 0.2, 0, Math.PI * 2);
      ctx.fill();
      // Drifting tiny satellite
      const satX = cx - 72 + ((this.time * 18) % 150);
      const satY = cy - 42 + Math.sin(this.time * 1.4) * 8;
      ctx.fillStyle = '#FACC15';
      ctx.fillRect(satX - 4, satY - 3, 8, 6);
      ctx.fillStyle = '#38BDF8';
      ctx.fillRect(satX - 14, satY - 2, 9, 4);
      ctx.fillRect(satX + 5, satY - 2, 9, 4);
      ctx.restore();

      // Heavy titanium porthole bezel + bolts
      ctx.strokeStyle = '#94A3B8';
      ctx.lineWidth = 10;
      ctx.beginPath();
      ctx.arc(cx, cy, pr, 0, Math.PI * 2);
      ctx.stroke();
      ctx.strokeStyle = INK;
      ctx.lineWidth = 3.6;
      ctx.beginPath();
      ctx.arc(cx, cy, pr + 5, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();

      this._drawWhiteboard(ctx);
      this._drawEmergencySiren(ctx);

      // Glowing Sci-Fi Fusion Core Reactor Rack on right
      const rx = 762, ry = 158, rw = 166, rh = 278;
      ctx.save();
      let sx = this.rackShake > 0 ? Math.sin(this.time * 55) * 6 * this.rackShake : 0;
      ctx.translate(rx + sx, ry);
      ctx.fillStyle = '#1E293B';
      ctx.strokeStyle = INK;
      ctx.lineWidth = 4;
      roundRectPath(ctx, 0, 0, rw, rh, 16);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = '#0F172A';
      roundRectPath(ctx, 18, 22, rw - 36, rh - 44, 12);
      ctx.fill();
      ctx.stroke();
      const pulse = 0.55 + 0.45 * Math.sin(this.time * (this.state === 'running' ? 12 : 4));
      const coreCol = this.state === 'error' ? '#EF4444' : '#38BDF8';
      ctx.fillStyle = coreCol;
      ctx.shadowColor = coreCol;
      ctx.shadowBlur = 18 * pulse;
      for (let i = 0; i < 4; i++) {
        roundRectPath(ctx, 36, 44 + i * 52, rw - 72, 26, 13);
        ctx.fill();
      }
      ctx.shadowBlur = 0;
      ctx.fillStyle = '#E0F2FE';
      ctx.font = 'bold 11px Consolas, monospace';
      ctx.textAlign = 'center';
      ctx.fillText('ORBIT CORE MK-9', rw * 0.5, 16);
      ctx.restore();
    }

    _drawBambooStudyBackdrop(ctx) {
      // Warm antique rice-paper & cedar traditional study
      const grad = ctx.createLinearGradient(0, 0, 0, 435);
      grad.addColorStop(0, '#FBF5E6');
      grad.addColorStop(1, '#EADBB8');
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, W, 435);

      // Warm rosewood wainscoting
      ctx.fillStyle = '#8C5A3C';
      ctx.fillRect(0, 325, W, 110);
      ctx.strokeStyle = INK;
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.moveTo(0, 325);
      ctx.lineTo(W, 325);
      ctx.stroke();
      ctx.fillStyle = '#6D432B';
      ctx.fillRect(0, 425, W, 155);

      // Round Moon-Gate Lattice Window overlooking swaying Bamboo Grove!
      const cx = 140, cy = 134, r = 92;
      ctx.save();
      ctx.beginPath();
      ctx.arc(cx, cy, r, 0, Math.PI * 2);
      ctx.save();
      ctx.clip();
      const skyG = ctx.createLinearGradient(cx, cy - r, cx, cy + r);
      skyG.addColorStop(0, '#D9F0E3');
      skyG.addColorStop(1, '#F8F9EA');
      ctx.fillStyle = skyG;
      ctx.fillRect(cx - r, cy - r, r * 2, r * 2);
      // Distant ink-wash mountain silhouette
      ctx.fillStyle = 'rgba(71, 110, 96, 0.28)';
      ctx.beginPath();
      ctx.moveTo(cx - r, cy + r);
      ctx.quadraticCurveTo(cx - 28, cy + 2, cx + 18, cy + 44);
      ctx.quadraticCurveTo(cx + 62, cy + 10, cx + r, cy + r);
      ctx.closePath();
      ctx.fill();
      // Gently swaying bamboo stalks + leaves
      const sway = Math.sin(this.time * 1.4) * 5;
      for (const bx of [cx - 42, cx + 12, cx + 48]) {
        ctx.strokeStyle = '#2E7D32';
        ctx.lineWidth = 6;
        ctx.beginPath();
        ctx.moveTo(bx, cy + r);
        ctx.quadraticCurveTo(bx + sway * 0.6, cy, bx + sway, cy - r);
        ctx.stroke();
        ctx.fillStyle = '#4CAF50';
        for (let k = -1; k <= 1; k++) {
          ctx.beginPath();
          ctx.ellipse(bx + sway * 0.5 + 14, cy + k * 34, 14, 4.5, -0.4, 0, Math.PI * 2);
          ctx.fill();
        }
      }
      ctx.restore();
      // Wooden window frame & subtle lattice bars
      ctx.strokeStyle = '#7C3F1E';
      ctx.lineWidth = 8;
      ctx.beginPath();
      ctx.arc(cx, cy, r, 0, Math.PI * 2);
      ctx.stroke();
      ctx.strokeStyle = INK;
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.arc(cx, cy, r + 4, 0, Math.PI * 2);
      ctx.stroke();
      ctx.restore();

      // Gently swinging warm red lantern at top-right!
      ctx.save();
      ctx.translate(744, 0);
      ctx.rotate(Math.sin(this.time * 1.8) * 0.05);
      ctx.strokeStyle = INK;
      ctx.lineWidth = 2.6;
      ctx.beginPath();
      ctx.moveTo(0, 0);
      ctx.lineTo(0, 32);
      ctx.stroke();
      ctx.fillStyle = '#DC2626';
      ctx.beginPath();
      ctx.ellipse(0, 56, 22, 26, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = '#FACC15';
      ctx.fillRect(-10, 28, 20, 6);
      ctx.fillRect(-10, 79, 20, 6);
      ctx.strokeStyle = '#F59E0B';
      ctx.lineWidth = 2.5;
      ctx.beginPath();
      ctx.moveTo(0, 85);
      ctx.lineTo(0, 104);
      ctx.stroke();
      ctx.restore();

      this._drawWhiteboard(ctx);

      // Antique Wooden Tea-Set & Scroll Shelf on right
      const rx = 762, ry = 158, rw = 166, rh = 278;
      ctx.save();
      let sx = this.rackShake > 0 ? Math.sin(this.time * 55) * 6 * this.rackShake : 0;
      ctx.translate(rx + sx, ry);
      ctx.fillStyle = '#8C5A3C';
      ctx.strokeStyle = INK;
      ctx.lineWidth = 4;
      roundRectPath(ctx, 0, 0, rw, rh, 12);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = '#5C3A21';
      roundRectPath(ctx, 12, 14, rw - 24, rh - 28, 6);
      ctx.fill();
      // Shelves + celadon teapot & scroll jars
      for (const sy of [104, 192]) {
        ctx.fillStyle = '#A47148';
        ctx.fillRect(12, sy, rw - 24, 10);
        ctx.strokeRect(12, sy, rw - 24, 10);
      }
      // Celadon teapot
      ctx.fillStyle = '#6EE7B7';
      ctx.beginPath();
      ctx.ellipse(66, 86, 22, 16, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = '#FDE68A';
      roundRectPath(ctx, 112, 74, 24, 28, 6);
      ctx.fill();
      ctx.stroke();
      // Ceramic vase on middle shelf
      ctx.fillStyle = '#93C5FD';
      roundRectPath(ctx, 52, 134, 34, 56, 12);
      ctx.fill();
      ctx.stroke();
      ctx.restore();
    }

    _drawPixelArcadeBackdrop(ctx) {
      // Retro synthwave pixel arcade lounge
      const grad = ctx.createLinearGradient(0, 0, 0, 435);
      grad.addColorStop(0, '#1B0B3B');
      grad.addColorStop(0.65, '#2E1065');
      grad.addColorStop(1, '#4C1D95');
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, W, 435);

      // Subtle retro checkerboard floor & neon stars
      this._drawAmbientEffect(ctx, 'stars');
      ctx.fillStyle = '#1E1B4B';
      ctx.fillRect(0, 325, W, 110);
      ctx.strokeStyle = '#FACC15';
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.moveTo(0, 325);
      ctx.lineTo(W, 325);
      ctx.stroke();
      ctx.fillStyle = '#0F172A';
      ctx.fillRect(0, 425, W, 155);

      // Glowing Neon Arcade Marquee Sign on left wall
      ctx.save();
      const blink = Math.sin(this.time * 6) > -0.4 ? 1 : 0.65;
      ctx.globalAlpha = blink;
      ctx.fillStyle = '#0F172A';
      ctx.strokeStyle = '#FACC15';
      ctx.shadowColor = '#FACC15';
      ctx.shadowBlur = 16;
      ctx.lineWidth = 4;
      roundRectPath(ctx, 38, 44, 204, 84, 14);
      ctx.fill();
      ctx.stroke();
      ctx.shadowBlur = 0;
      ctx.fillStyle = '#F472B6';
      ctx.font = '900 22px Consolas, monospace';
      ctx.textAlign = 'center';
      ctx.fillText('1P // PLAY!', 140, 82);
      ctx.fillStyle = '#38BDF8';
      ctx.font = 'bold 12px Consolas, monospace';
      ctx.fillText('INSERT COIN · 9999 PTS', 140, 108);
      ctx.restore();

      // Pixel trophy shelf under marquee
      ctx.fillStyle = '#EC4899';
      ctx.strokeStyle = INK;
      ctx.lineWidth = 3;
      roundRectPath(ctx, 48, 178, 184, 14, 5);
      ctx.fill();
      ctx.stroke();

      this._drawWhiteboard(ctx);

      // Vintage Glowing Arcade Cabinet on right!
      const rx = 762, ry = 148, rw = 166, rh = 288;
      ctx.save();
      let sx = this.rackShake > 0 ? Math.sin(this.time * 55) * 6 * this.rackShake : 0;
      ctx.translate(rx + sx, ry);
      ctx.fillStyle = '#7C3AED';
      ctx.strokeStyle = INK;
      ctx.lineWidth = 4;
      roundRectPath(ctx, 0, 0, rw, rh, 14);
      ctx.fill();
      ctx.stroke();
      // Header marquee
      ctx.fillStyle = '#FACC15';
      roundRectPath(ctx, 12, 12, rw - 24, 34, 8);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = INK;
      ctx.font = '900 13px Consolas, monospace';
      ctx.textAlign = 'center';
      ctx.fillText('BUG INVADERS', rw * 0.5, 34);
      // CRT screen with animated pixel invader!
      ctx.fillStyle = '#090D1F';
      roundRectPath(ctx, 16, 56, rw - 32, 112, 10);
      ctx.fill();
      ctx.stroke();
      const invX = 64 + Math.sin(this.time * 3.5) * 26;
      ctx.fillStyle = '#4ADE80';
      ctx.fillRect(invX, 92, 32, 16);
      ctx.fillRect(invX + 6, 84, 20, 8);
      ctx.fillStyle = '#090D1F';
      ctx.fillRect(invX + 6, 96, 6, 6);
      ctx.fillRect(invX + 20, 96, 6, 6);
      // Joystick & arcade buttons
      ctx.fillStyle = '#EF4444';
      ctx.beginPath();
      ctx.arc(48, 198, 10, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
      for (const [bx, col] of [[96, '#38BDF8'], [122, '#FACC15']]) {
        ctx.fillStyle = col;
        ctx.beginPath();
        ctx.arc(bx, 202, 8, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
      }
      ctx.restore();
    }

    _drawSunlitGardenBackdrop(ctx) {
      // Bright glasshouse botanical conservatory
      const grad = ctx.createLinearGradient(0, 0, 0, 435);
      grad.addColorStop(0, '#E0F7FA');
      grad.addColorStop(0.55, '#F1F8E9');
      grad.addColorStop(1, '#DCEDC8');
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, W, 435);

      // Conservatory arched glass mullions
      ctx.save();
      ctx.strokeStyle = 'rgba(255, 255, 255, 0.85)';
      ctx.lineWidth = 6;
      for (let x = 120; x < W; x += 180) {
        ctx.beginPath();
        ctx.moveTo(x, 0);
        ctx.lineTo(x, 325);
        ctx.stroke();
      }
      ctx.fillStyle = '#C5E1A5';
      ctx.fillRect(0, 325, W, 110);
      ctx.strokeStyle = INK;
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.moveTo(0, 325);
      ctx.lineTo(W, 325);
      ctx.stroke();
      ctx.fillStyle = '#D7CCC8';
      ctx.fillRect(0, 425, W, 155);
      ctx.restore();

      // Sunlit botanical window with blooming sunflowers on left
      const wx = 34, wy = 36, ww = 212, wh = 192;
      ctx.save();
      roundRectPath(ctx, wx, wy, ww, wh, 18);
      ctx.save();
      ctx.clip();
      const skyG = ctx.createLinearGradient(wx, wy, wx, wy + wh);
      skyG.addColorStop(0, '#7DD3FC');
      skyG.addColorStop(0.7, '#E0F2FE');
      skyG.addColorStop(1, '#86EFAC');
      ctx.fillStyle = skyG;
      ctx.fillRect(wx, wy, ww, wh);
      // Warm sun
      ctx.fillStyle = '#FDE047';
      ctx.beginPath();
      ctx.arc(wx + 52, wy + 46, 22, 0, Math.PI * 2);
      ctx.fill();
      // Swaying cheerful sunflowers
      const sw = Math.sin(this.time * 2) * 4;
      for (const [fx, fy] of [[wx + 92, wy + 132], [wx + 152, wy + 118]]) {
        ctx.strokeStyle = '#15803D';
        ctx.lineWidth = 5;
        ctx.beginPath();
        ctx.moveTo(fx, wy + wh);
        ctx.quadraticCurveTo(fx + sw, fy + 24, fx + sw, fy);
        ctx.stroke();
        ctx.fillStyle = '#FACC15';
        ctx.beginPath();
        ctx.arc(fx + sw, fy, 18, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = '#78350F';
        ctx.beginPath();
        ctx.arc(fx + sw, fy, 9, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
      ctx.strokeStyle = '#FFFFFF';
      ctx.lineWidth = 7;
      roundRectPath(ctx, wx, wy, ww, wh, 18);
      ctx.stroke();
      ctx.strokeStyle = INK;
      ctx.lineWidth = 3;
      roundRectPath(ctx, wx - 2, wy - 2, ww + 4, wh + 4, 19);
      ctx.stroke();
      ctx.restore();

      this._drawAmbientEffect(ctx, 'petals');
      this._drawWhiteboard(ctx);

      // Greenhouse Botanical Plant Rack on right
      const rx = 762, ry = 158, rw = 166, rh = 278;
      ctx.save();
      let sx = this.rackShake > 0 ? Math.sin(this.time * 55) * 6 * this.rackShake : 0;
      ctx.translate(rx + sx, ry);
      ctx.fillStyle = '#A1887F';
      ctx.strokeStyle = INK;
      ctx.lineWidth = 4;
      roundRectPath(ctx, 0, 0, rw, rh, 14);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = '#EFEBE9';
      roundRectPath(ctx, 12, 14, rw - 24, rh - 28, 8);
      ctx.fill();
      for (let row = 0; row < 3; row++) {
        const sy = 86 + row * 78;
        ctx.fillStyle = '#8D6E63';
        ctx.fillRect(12, sy, rw - 24, 9);
        ctx.strokeRect(12, sy, rw - 24, 9);
        // Cute potted plants on each shelf
        for (const px of [48, 114]) {
          ctx.fillStyle = '#D97757';
          roundRectPath(ctx, px - 14, sy - 24, 28, 24, 5);
          ctx.fill();
          ctx.stroke();
          ctx.fillStyle = (px + row) % 2 === 0 ? '#22C55E' : '#10B981';
          ctx.beginPath();
          ctx.arc(px, sy - 34, 15, 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();
        }
      }
      ctx.restore();
    }

    _drawCustomSceneBackground(ctx) {
      const img = this.customSceneImg;
      const iw = img.naturalWidth || img.width || W;
      const ih = img.naturalHeight || img.height || H;
      const sc = Math.max(W / iw, H / ih);
      const dw = iw * sc;
      const dh = ih * sc;
      ctx.save();
      ctx.drawImage(img, (W - dw) * 0.5, (H - dh) * 0.5, dw, dh);
      // Gentle artistic vignette so character & clouds stay crisp
      const vig = ctx.createLinearGradient(0, 0, 0, H);
      vig.addColorStop(0, 'rgba(15, 23, 42, 0.14)');
      vig.addColorStop(0.55, 'rgba(15, 23, 42, 0.04)');
      vig.addColorStop(1, 'rgba(15, 23, 42, 0.24)');
      ctx.fillStyle = vig;
      ctx.fillRect(0, 0, W, H);
      ctx.restore();
    }

    _drawCustomStickyPinIfNeeded(ctx, x, y) {
      if (!this.stickyNote) return;
      ctx.save();
      ctx.translate(x, y);
      ctx.rotate(-0.025);
      ctx.fillStyle = '#FEF08A';
      ctx.strokeStyle = INK;
      ctx.lineWidth = 2.8;
      roundRectPath(ctx, 0, 0, 210, 52, 8);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = '#EF4444';
      ctx.beginPath();
      ctx.arc(105, 6, 4.5, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = '#1E293B';
      ctx.font = 'bold 13px "Microsoft YaHei", sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      const txt = this.stickyNote.length > 14 ? this.stickyNote.slice(0, 13) + '…' : this.stickyNote;
      ctx.fillText(`📌 ${txt}`, 105, 30);
      ctx.restore();
    }

    _drawCozyDormBackdrop(ctx) {
      // Warm late-night timber & cream dorm study room
      const grad = ctx.createLinearGradient(0, 0, 0, 435);
      grad.addColorStop(0, '#3B2F4A');
      grad.addColorStop(0.55, '#59425B');
      grad.addColorStop(1, '#7D5A5A');
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, W, 435);

      // Warm cedar wood paneling on lower wall
      ctx.fillStyle = '#8B5E3C';
      ctx.fillRect(0, 315, W, 120);
      ctx.strokeStyle = 'rgba(22, 22, 26, 0.22)';
      ctx.lineWidth = 2;
      for (let x = 0; x <= W; x += 48) {
        ctx.beginPath();
        ctx.moveTo(x, 315);
        ctx.lineTo(x, 435);
        ctx.stroke();
      }
      ctx.strokeStyle = INK;
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.moveTo(0, 315);
      ctx.lineTo(W, 315);
      ctx.stroke();
      ctx.fillStyle = '#6B4423';
      ctx.fillRect(0, 425, W, 155);

      // Cozy twinkling fairy string lights draped across top wall!
      ctx.save();
      ctx.strokeStyle = '#1F2937';
      ctx.lineWidth = 2.4;
      ctx.beginPath();
      ctx.moveTo(0, 14);
      ctx.quadraticCurveTo(240, 56, 480, 20);
      ctx.quadraticCurveTo(720, 58, W, 14);
      ctx.stroke();
      const bulbColors = ['#FDE68A', '#FDBA74', '#FCA5A5', '#FEF08A'];
      for (let i = 1; i <= 15; i++) {
        const u = i / 16;
        const bx = u * W;
        const localU = (u * 2) % 1;
        const by = 14 + Math.sin(localU * Math.PI) * 30;
        const glow = 0.55 + 0.45 * Math.sin(this.time * 3.2 + i * 1.1);
        const col = bulbColors[i % bulbColors.length];
        ctx.fillStyle = `rgba(254, 240, 138, ${(glow * 0.35).toFixed(2)})`;
        ctx.beginPath();
        ctx.arc(bx, by + 6, 13, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = col;
        ctx.strokeStyle = INK;
        ctx.lineWidth = 1.6;
        ctx.beginPath();
        ctx.arc(bx, by + 6, 4.5, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
      }
      ctx.restore();

      // Starry night window on left + warm corkboard + wooden bookshelf
      this._drawWindow(ctx);
      this._drawWhiteboard(ctx);

      // Cozy Wooden Dorm Bookshelf on right (replaces heavy GPU rack visually while keeping hitbox fun!)
      const rx = 762, ry = 146, rw = 166, rh = 290;
      ctx.save();
      let sx = this.rackShake > 0 ? Math.sin(this.time * 55) * 6 * this.rackShake : 0;
      ctx.translate(rx + sx, ry);
      ctx.fillStyle = '#A47148';
      ctx.strokeStyle = INK;
      ctx.lineWidth = 4;
      roundRectPath(ctx, 0, 0, rw, rh, 12);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = '#6F4518';
      roundRectPath(ctx, 10, 12, rw - 20, rh - 24, 6);
      ctx.fill();
      // 3 shelves + colorful manga/textbooks
      const bookPal = ['#EF4444', '#38BDF8', '#FACC15', '#A855F7', '#22C55E', '#FB923C'];
      for (let row = 0; row < 3; row++) {
        const sy = 82 + row * 78;
        ctx.fillStyle = '#BC8A5F';
        ctx.fillRect(10, sy, rw - 20, 10);
        ctx.strokeRect(10, sy, rw - 20, 10);
        let bx = 18;
        for (let b = 0; b < 6; b++) {
          const bw = 16 + ((b + row) % 3) * 4;
          const bh = 42 + ((b * 7 + row * 5) % 18);
          ctx.fillStyle = bookPal[(b + row * 2) % bookPal.length];
          ctx.fillRect(bx, sy - bh, bw, bh);
          ctx.lineWidth = 2.2;
          ctx.strokeRect(bx, sy - bh, bw, bh);
          bx += bw + 3;
          if (bx > rw - 32) break;
        }
      }
      // Glowing miniature moon lamp on top of bookshelf
      const hop = Math.sin(this.trophyBounce * Math.PI) * 20;
      ctx.fillStyle = '#FEF08A';
      ctx.shadowColor = '#FDE047';
      ctx.shadowBlur = 18;
      ctx.beginPath();
      ctx.arc(rw * 0.5, -20 - hop, 18, 0, Math.PI * 2);
      ctx.fill();
      ctx.shadowBlur = 0;
      ctx.lineWidth = 2.8;
      ctx.stroke();
      ctx.restore();
    }

    _drawCyberTokyoBackdrop(ctx) {
      // Deep midnight cyberpunk room
      const grad = ctx.createLinearGradient(0, 0, 0, 435);
      grad.addColorStop(0, '#0B1026');
      grad.addColorStop(0.65, '#161B3B');
      grad.addColorStop(1, '#221C4A');
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, W, 435);

      // Subtle glowing cyan cyber grid lines
      ctx.save();
      ctx.strokeStyle = 'rgba(56, 189, 248, 0.12)';
      ctx.lineWidth = 1.4;
      for (let x = 0; x <= W; x += 48) {
        ctx.beginPath();
        ctx.moveTo(x, 0);
        ctx.lineTo(x, 425);
        ctx.stroke();
      }
      for (let y = 0; y <= 425; y += 48) {
        ctx.beginPath();
        ctx.moveTo(0, y);
        ctx.lineTo(W, y);
        ctx.stroke();
      }
      ctx.restore();

      // Floor strip
      ctx.fillStyle = '#0F172A';
      ctx.fillRect(0, 425, W, 155);
      // Glowing magenta horizon strip
      ctx.strokeStyle = '#EC4899';
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.moveTo(0, 325);
      ctx.lineTo(W, 325);
      ctx.stroke();

      // Neon Rain-Streaked Tokyo Window on left
      const wx = 34, wy = 36, ww = 212, wh = 192;
      ctx.save();
      roundRectPath(ctx, wx, wy, ww, wh, 10);
      ctx.save();
      ctx.clip();
      const skyG = ctx.createLinearGradient(wx, wy, wx, wy + wh);
      skyG.addColorStop(0, '#090D24');
      skyG.addColorStop(0.65, '#1E1B4B');
      skyG.addColorStop(1, '#4C1D95');
      ctx.fillStyle = skyG;
      ctx.fillRect(wx, wy, ww, wh);
      // Neon skyline silhouettes with glowing windows
      const bldgs = [
        { x: 6, y: 78, w: 38, h: 118, c: '#38BDF8' },
        { x: 48, y: 52, w: 46, h: 144, c: '#EC4899' },
        { x: 98, y: 88, w: 36, h: 108, c: '#A855F7' },
        { x: 138, y: 42, w: 44, h: 154, c: '#22D3EE' },
        { x: 184, y: 72, w: 28, h: 124, c: '#F472B6' }
      ];
      for (const b of bldgs) {
        ctx.fillStyle = '#0F172A';
        ctx.fillRect(wx + b.x, wy + b.y, b.w, b.h);
        ctx.fillStyle = b.c;
        for (let r = 0; r < 6; r++) {
          for (let c = 0; c < 3; c++) {
            if ((r + c + b.x) % 2 === 0) {
              ctx.fillRect(wx + b.x + 6 + c * 10, wy + b.y + 10 + r * 14, 5, 6);
            }
          }
        }
      }
      // Animated neon rain streaks!
      ctx.strokeStyle = 'rgba(103, 232, 249, 0.45)';
      ctx.lineWidth = 1.6;
      for (let i = 0; i < 16; i++) {
        const rx = wx + ((i * 29 + this.time * 24) % ww);
        const ry = wy + ((i * 41 + this.time * 180) % wh);
        ctx.beginPath();
        ctx.moveTo(rx, ry);
        ctx.lineTo(rx - 4, ry + 14);
        ctx.stroke();
      }
      ctx.restore();
      ctx.strokeStyle = '#38BDF8';
      ctx.lineWidth = 4;
      roundRectPath(ctx, wx, wy, ww, wh, 10);
      ctx.stroke();
      ctx.restore();

      // Flickering Neon Sign above right corner
      ctx.save();
      const flick = Math.sin(this.time * 11) > -0.82 ? 1 : 0.4;
      ctx.globalAlpha = flick;
      ctx.strokeStyle = '#EC4899';
      ctx.shadowColor = '#EC4899';
      ctx.shadowBlur = 14;
      ctx.lineWidth = 3;
      roundRectPath(ctx, 688, 36, 128, 44, 10);
      ctx.stroke();
      ctx.fillStyle = '#F9A8D4';
      ctx.font = '900 16px Consolas, monospace';
      ctx.textAlign = 'center';
      ctx.fillText('CYBER // AI', 752, 64);
      ctx.restore();

      this._drawWhiteboard(ctx);
      this._drawEmergencySiren(ctx);
      this._drawGpuRack(ctx);
    }

    _drawZenCafeBackdrop(ctx) {
      // Warm sunlit coastal cafe plaster wall
      const grad = ctx.createLinearGradient(0, 0, 0, 435);
      grad.addColorStop(0, '#FFF8EB');
      grad.addColorStop(1, '#F3E3C9');
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, W, 435);

      // Sage-green lower cafe wainscoting
      ctx.fillStyle = '#B7D3B0';
      ctx.fillRect(0, 325, W, 110);
      ctx.strokeStyle = INK;
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.moveTo(0, 325);
      ctx.lineTo(W, 325);
      ctx.stroke();
      ctx.fillStyle = '#D9B99B';
      ctx.fillRect(0, 425, W, 155);

      // Panoramic Sunlit Ocean Window on left
      const wx = 34, wy = 36, ww = 212, wh = 192;
      ctx.save();
      roundRectPath(ctx, wx, wy, ww, wh, 14);
      ctx.save();
      ctx.clip();
      const skyG = ctx.createLinearGradient(wx, wy, wx, wy + 125);
      skyG.addColorStop(0, '#38BDF8');
      skyG.addColorStop(1, '#E0F2FE');
      ctx.fillStyle = skyG;
      ctx.fillRect(wx, wy, ww, 125);
      // Warm sun
      ctx.fillStyle = '#FDE047';
      ctx.beginPath();
      ctx.arc(wx + 166, wy + 44, 22, 0, Math.PI * 2);
      ctx.fill();
      // Turquoise ocean + gentle animated waves
      ctx.fillStyle = '#0EA5E9';
      ctx.fillRect(wx, wy + 122, ww, 72);
      ctx.strokeStyle = 'rgba(255, 255, 255, 0.72)';
      ctx.lineWidth = 2.6;
      for (let row = 0; row < 3; row++) {
        const wyRow = wy + 138 + row * 18;
        ctx.beginPath();
        for (let px = 0; px <= ww; px += 12) {
          const yOff = Math.sin(this.time * 2.5 + px * 0.08 + row) * 3;
          if (px === 0) ctx.moveTo(wx + px, wyRow + yOff);
          else ctx.lineTo(wx + px, wyRow + yOff);
        }
        ctx.stroke();
      }
      ctx.restore();
      ctx.strokeStyle = '#92400E';
      ctx.lineWidth = 6;
      roundRectPath(ctx, wx, wy, ww, wh, 14);
      ctx.stroke();
      ctx.strokeStyle = INK;
      ctx.lineWidth = 3;
      roundRectPath(ctx, wx - 2, wy - 2, ww + 4, wh + 4, 15);
      ctx.stroke();
      ctx.restore();

      // Hanging green potted fern swaying at top-right!
      ctx.save();
      const sway = Math.sin(this.time * 1.6) * 0.06;
      ctx.translate(744, 0);
      ctx.rotate(sway);
      ctx.strokeStyle = INK;
      ctx.lineWidth = 2.5;
      ctx.beginPath();
      ctx.moveTo(0, 0);
      ctx.lineTo(0, 54);
      ctx.stroke();
      ctx.fillStyle = '#D97757';
      roundRectPath(ctx, -20, 52, 40, 26, 8);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = '#22C55E';
      for (let l = -2; l <= 2; l++) {
        ctx.beginPath();
        ctx.ellipse(l * 12, 50 + Math.abs(l) * 5, 11, 6, l * 0.35, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
      }
      ctx.restore();

      this._drawWhiteboard(ctx);

      // Espresso & Matcha Bar Rack on right
      const rx = 762, ry = 158, rw = 166, rh = 278;
      ctx.save();
      let sx = this.rackShake > 0 ? Math.sin(this.time * 55) * 6 * this.rackShake : 0;
      ctx.translate(rx + sx, ry);
      ctx.fillStyle = '#C89B6E';
      ctx.strokeStyle = INK;
      ctx.lineWidth = 4;
      roundRectPath(ctx, 0, 0, rw, rh, 14);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = '#3F6212';
      roundRectPath(ctx, 14, 14, rw - 28, 38, 8);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = '#FEF9C3';
      ctx.font = 'bold 13px "Microsoft YaHei", sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText('☕ ZEN CAFE BAR', rw * 0.5, 38);
      // Coffee bean & matcha jars
      const jarCols = ['#65A30D', '#92400E', '#F59E0B', '#D97706'];
      for (let i = 0; i < 4; i++) {
        const jx = 24 + (i % 2) * 68;
        const jy = 78 + Math.floor(i / 2) * 86;
        ctx.fillStyle = '#FFFBEB';
        roundRectPath(ctx, jx, jy, 48, 56, 10);
        ctx.fill();
        ctx.stroke();
        ctx.fillStyle = jarCols[i];
        roundRectPath(ctx, jx + 5, jy + 18, 38, 32, 6);
        ctx.fill();
        ctx.fillStyle = '#78350F';
        roundRectPath(ctx, jx + 6, jy - 8, 36, 12, 4);
        ctx.fill();
        ctx.stroke();
      }
      ctx.restore();
    }

    _drawRoomBackground(ctx) {
      // Wall gradient
      const wallGrad = ctx.createLinearGradient(0, 0, 0, 430);
      wallGrad.addColorStop(0, this.theme.wallTop);
      wallGrad.addColorStop(1, this.theme.wallBottom);
      ctx.fillStyle = wallGrad;
      ctx.fillRect(0, 0, W, 435);

      // Subtle comic wall grid/tile texture
      ctx.save();
      ctx.strokeStyle = 'rgba(0, 0, 0, 0.035)';
      ctx.lineWidth = 1.5;
      for (let x = 0; x <= W; x += 64) {
        ctx.beginPath();
        ctx.moveTo(x, 0);
        ctx.lineTo(x, 425);
        ctx.stroke();
      }
      ctx.restore();

      // Wainscoting / dado rail along lower wall
      ctx.fillStyle = 'rgba(0, 0, 0, 0.06)';
      ctx.fillRect(0, 325, W, 110);
      ctx.strokeStyle = INK;
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.moveTo(0, 325);
      ctx.lineTo(W, 325);
      ctx.stroke();

      // Diagonal warm sunlight shafts streaming from lab window based on host local daytime!
      if (this.theme.sunBeamAlpha > 0.02) {
        ctx.save();
        const beamAlpha = (this.theme.sunBeamAlpha * 0.24).toFixed(3);
        const warm = this.theme.warmTint || 0;
        const r = Math.round(lerp(255, 255, warm));
        const g = Math.round(lerp(250, 214, warm));
        const b = Math.round(lerp(224, 152, warm));
        const beamGrad = ctx.createLinearGradient(90, 60, 480, 425);
        beamGrad.addColorStop(0, `rgba(${r}, ${g}, ${b}, ${beamAlpha})`);
        beamGrad.addColorStop(1, `rgba(${r}, ${g}, ${b}, 0)`);
        ctx.fillStyle = beamGrad;
        ctx.beginPath();
        ctx.moveTo(42, 42);
        ctx.lineTo(246, 42);
        ctx.lineTo(540, 425);
        ctx.lineTo(235, 425);
        ctx.closePath();
        ctx.fill();
        ctx.restore();
      }

      // Subtle drifting ambient dust motes / evening fireflies (driven by time of day)
      ctx.save();
      for (const m of this.dustMotes) {
        const twinkle = 0.25 + 0.55 * Math.abs(Math.sin(this.time * 1.4 + m.phase));
        ctx.fillStyle = this.theme.ambientDark > 0.30
          ? `rgba(186, 230, 253, ${(twinkle * 0.45).toFixed(2)})`
          : `rgba(255, 248, 210, ${(twinkle * 0.65).toFixed(2)})`;
        ctx.beginPath();
        ctx.arc(m.x, m.y, m.r, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();

      // Floor strip (smoothly shaded with room circadian brightness)
      ctx.fillStyle = lerpColor('#C7A687', '#6E5E52', clamp(this.theme.ambientDark * 0.9, 0, 1));
      ctx.fillRect(0, 425, W, 155);
    }

    _drawWindow(ctx) {
      const x = 34, y = 36, w = 212, h = 192;

      ctx.save();
      // Sky clipped inside window
      roundRectPath(ctx, x, y, w, h, 10);
      ctx.save();
      ctx.clip();

      const skyGrad = ctx.createLinearGradient(x, y, x, y + h);
      skyGrad.addColorStop(0, this.theme.skyTop);
      skyGrad.addColorStop(1, this.theme.skyBottom);
      ctx.fillStyle = skyGrad;
      ctx.fillRect(x, y, w, h);

      // Celestial objects strictly follow host local time of day (zero state-change jumps!)
      const starAlpha = clamp(this.theme.starAlpha || 0, 0, 1);
      const sunAlpha = clamp(this.theme.sunAlpha || 0, 0, 1);
      const warmTint = clamp(this.theme.warmTint || 0, 0, 1);

      if (starAlpha > 0.02) {
        ctx.save();
        // Twinkling stars
        for (const s of this.stars) {
          const twinkle = 0.4 + 0.6 * Math.abs(Math.sin(this.time * 2.2 + s.phase));
          ctx.fillStyle = `rgba(255, 250, 210, ${(twinkle * starAlpha).toFixed(2)})`;
          ctx.beginPath();
          ctx.arc(s.x, s.y, s.r, 0, Math.PI * 2);
          ctx.fill();
        }
        // Soft lunar halo + crisp vector Crescent Moon
        const mx = x + 160;
        const my = y + 48;
        const moonHalo = ctx.createRadialGradient(mx, my, 8, mx, my, 42);
        moonHalo.addColorStop(0, `rgba(255, 240, 170, ${(0.32 * starAlpha).toFixed(2)})`);
        moonHalo.addColorStop(1, 'rgba(255, 240, 170, 0)');
        ctx.fillStyle = moonHalo;
        ctx.beginPath();
        ctx.arc(mx, my, 42, 0, Math.PI * 2);
        ctx.fill();

        ctx.globalAlpha = starAlpha;
        ctx.fillStyle = '#FFE885';
        ctx.beginPath();
        ctx.arc(mx, my, 19, 0.35 * Math.PI, 1.82 * Math.PI, false);
        ctx.quadraticCurveTo(mx - 2, my + 2, mx + Math.cos(0.35 * Math.PI) * 19, my + Math.sin(0.35 * Math.PI) * 19);
        ctx.closePath();
        ctx.fill();
        ctx.restore();
      }

      if (sunAlpha > 0.02) {
        ctx.save();
        // Sun arcs gracefully from left (dawn) -> high center (midday) -> right (sunset)
        const p = clamp(this.theme.sunProgress != null ? this.theme.sunProgress : 0.5, 0, 1);
        const sunX = x + 34 + p * (w - 68);
        const sunY = y + 114 - Math.sin(p * Math.PI) * 72;
        const sunColor = lerpColor('#FFE46B', '#FB923C', warmTint * 0.85);
        const halo = ctx.createRadialGradient(sunX, sunY, 8, sunX, sunY, 44);
        halo.addColorStop(0, `rgba(255, 232, 130, ${(0.45 * sunAlpha).toFixed(2)})`);
        halo.addColorStop(1, 'rgba(255, 220, 120, 0)');
        ctx.fillStyle = halo;
        ctx.beginPath();
        ctx.arc(sunX, sunY, 44, 0, Math.PI * 2);
        ctx.fill();

        ctx.globalAlpha = sunAlpha;
        ctx.fillStyle = sunColor;
        ctx.beginPath();
        ctx.arc(sunX, sunY, 17, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
      }

      // Soft drifting cartoon clouds tinted naturally by time of day
      const cloudDay = lerpColor('#FFFFFF', '#FFE2C8', warmTint * 0.85);
      const cloudColor = lerpColor(cloudDay, '#94A3B8', clamp(this.theme.ambientDark * 1.25, 0, 1));
      const cloudAlpha = lerp(0.90, 0.18, clamp(this.theme.ambientDark * 1.4, 0, 1));
      ctx.save();
      ctx.globalAlpha = cloudAlpha;
      ctx.fillStyle = cloudColor;
      for (const c of this.clouds) {
        ctx.save();
        ctx.translate(c.x, c.y);
        ctx.scale(c.s, c.s);
        ctx.beginPath();
        ctx.arc(0, 0, 18, 0, Math.PI * 2);
        ctx.arc(16, -5, 22, 0, Math.PI * 2);
        ctx.arc(34, 1, 16, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
      }
      ctx.restore();

      // Distant city/campus silhouette at bottom of window (smooth day->night tone + warm lit windows at night)
      const nightRatio = clamp(this.theme.ambientDark * 1.5, 0, 1);
      ctx.save();
      ctx.fillStyle = lerpColor('#6D8BB0', '#131936', nightRatio);
      ctx.globalAlpha = lerp(0.38, 0.92, nightRatio);
      ctx.fillRect(x, y + 150, 48, 45);
      ctx.fillRect(x + 56, y + 136, 40, 60);
      ctx.fillRect(x + 106, y + 155, 52, 40);
      ctx.fillRect(x + 166, y + 140, 46, 55);
      ctx.restore();

      if (starAlpha > 0.20) {
        const winA = clamp((starAlpha - 0.20) / 0.80, 0, 1) * 0.72;
        ctx.fillStyle = `rgba(253, 230, 138, ${winA.toFixed(2)})`;
        const bWin = [
          [x + 10, y + 158], [x + 24, y + 164], [x + 34, y + 174],
          [x + 66, y + 146], [x + 80, y + 156], [x + 66, y + 170],
          [x + 118, y + 164], [x + 138, y + 172],
          [x + 176, y + 150], [x + 194, y + 158], [x + 182, y + 174]
        ];
        for (const [wx, wy] of bWin) {
          ctx.fillRect(wx, wy, 5, 6);
        }
      }

      ctx.restore(); // end clip

      // Window crossbars & outer frame
      ctx.strokeStyle = INK;
      ctx.lineWidth = 4;
      roundRectPath(ctx, x, y, w, h, 10);
      ctx.stroke();

      ctx.strokeStyle = '#FFF8EE';
      ctx.lineWidth = 8;
      ctx.beginPath();
      ctx.moveTo(x + w / 2, y + 2);
      ctx.lineTo(x + w / 2, y + h - 2);
      ctx.moveTo(x + 2, y + h * 0.56);
      ctx.lineTo(x + w - 2, y + h * 0.56);
      ctx.stroke();

      ctx.strokeStyle = INK;
      ctx.lineWidth = 3;
      ctx.strokeRect(x + w / 2 - 4, y, 8, h);
      ctx.strokeRect(x, y + h * 0.56 - 4, w, 8);

      // Thick wooden windowsill
      ctx.fillStyle = '#E5C39B';
      roundRectPath(ctx, x - 12, y + h - 4, w + 24, 18, 6);
      ctx.fill();
      ctx.lineWidth = 3.5;
      ctx.strokeStyle = INK;
      ctx.stroke();

      // Cute potted cactus on windowsill
      this._drawWindowCactus(ctx, x + 42, y + h - 4);
      ctx.restore();
    }

    _drawWindowCactus(ctx, cx, baseY) {
      ctx.save();
      // Cactus grooves along to the disco beat when dancing!
      if (this.danceTimer > 0) {
        const sway = Math.sin(this.time * 11) * 0.14;
        const hop = Math.abs(Math.sin(this.time * 11)) * 6;
        ctx.translate(cx, baseY - hop);
        ctx.rotate(sway);
        ctx.translate(-cx, -baseY);
      }
      // Cactus body
      ctx.fillStyle = '#4EBA6F';
      ctx.strokeStyle = INK;
      ctx.lineWidth = 3;
      roundRectPath(ctx, cx - 12, baseY - 52, 24, 34, 12);
      ctx.fill();
      ctx.stroke();
      // Tiny arm
      roundRectPath(ctx, cx + 8, baseY - 40, 12, 8, 4);
      ctx.fill();
      ctx.stroke();
      // Little flower on top
      ctx.fillStyle = '#FF6B8B';
      ctx.beginPath();
      ctx.arc(cx, baseY - 54, 5, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();

      // Terracotta pot
      ctx.fillStyle = '#D97757';
      ctx.beginPath();
      ctx.moveTo(cx - 17, baseY - 22);
      ctx.lineTo(cx + 17, baseY - 22);
      ctx.lineTo(cx + 13, baseY);
      ctx.lineTo(cx - 13, baseY);
      ctx.closePath();
      ctx.fill();
      ctx.stroke();

      // Tiny mood face on the pot!
      ctx.fillStyle = INK;
      ctx.beginPath();
      ctx.arc(cx - 5, baseY - 12, 1.6, 0, Math.PI * 2);
      ctx.arc(cx + 5, baseY - 12, 1.6, 0, Math.PI * 2);
      ctx.fill();
      ctx.lineWidth = 1.8;
      ctx.beginPath();
      if (this.state === 'error') {
        ctx.arc(cx, baseY - 6, 3, Math.PI, Math.PI * 2);
      } else {
        ctx.arc(cx, baseY - 10, 3.2, 0.15 * Math.PI, 0.85 * Math.PI);
      }
      ctx.stroke();
      ctx.restore();
    }

    _drawWhiteboard(ctx) {
      const x = 274, y = 30, w = 396, h = 196;
      ctx.save();

      // Drop shadow
      ctx.fillStyle = 'rgba(0,0,0,0.12)';
      roundRectPath(ctx, x + 6, y + 8, w, h, 10);
      ctx.fill();

      // Board frame (adapts subtly to all built-in scene themes!)
      const isCyber = this.sceneId === 'cyber-tokyo' || this.sceneId === 'space-station' || this.sceneId === 'pixel-arcade';
      const isCafe = this.sceneId === 'zen-cafe' || this.sceneId === 'sunlit-garden';
      const isDorm = this.sceneId === 'cozy-dorm' || this.sceneId === 'bamboo-study';
      const isDarkBoard = isCyber || isCafe;
      const bodyInk = isDarkBoard ? '#E2E8F0' : '#1E293B';
      const mutedInk = isDarkBoard ? '#CBD5E1' : '#334155';
      const blueInk = isDarkBoard ? '#7DD3FC' : '#2563EB';
      const tealInk = isDarkBoard ? '#5EEAD4' : '#0F766E';
      const violetInk = isDarkBoard ? '#C4B5FD' : '#6D28D9';
      ctx.fillStyle = isCyber ? '#0EA5E9' : isCafe ? '#92400E' : isDorm ? '#A47148' : '#CBD5E1';
      ctx.strokeStyle = isCyber ? '#38BDF8' : INK;
      ctx.lineWidth = 4;
      roundRectPath(ctx, x, y, w, h, 10);
      ctx.fill();
      ctx.stroke();

      // Inner whiteboard / chalkboard / holographic glass surface
      ctx.fillStyle = isCyber ? '#0F172A' : isCafe ? '#1E3A2F' : isDorm ? '#FEF3C7' : '#FDFDFB';
      roundRectPath(ctx, x + 10, y + 10, w - 20, h - 20, 5);
      ctx.fill();
      ctx.lineWidth = 2.5;
      ctx.stroke();

      // Dynamic hilarious doodles per state — replaced cleanly when user pins a custom sticky note!
      ctx.save();
      ctx.beginPath();
      ctx.rect(x + 12, y + 12, w - 24, h - 24);
      ctx.clip();

      if (this.modules.stickyNote && this.stickyNote) {
        // Dedicated clean custom memo view positioned in the unobstructed upper whiteboard band (above character's head!)
        const cardX = x + 22;
        const cardY = y + 20;
        const cardW = w - 44;
        const cardH = 88;

        ctx.save();
        // Subtle soft shadow
        ctx.fillStyle = 'rgba(22, 22, 26, 0.14)';
        roundRectPath(ctx, cardX + 3, cardY + 4, cardW, cardH, 10);
        ctx.fill();

        // Warm pastel sticky card (or sleek dark-cyan card in Cyber Tokyo)
        ctx.fillStyle = isCyber ? '#1E293B' : '#FEF08A';
        ctx.strokeStyle = isCyber ? '#38BDF8' : INK;
        ctx.lineWidth = 2.6;
        roundRectPath(ctx, cardX, cardY, cardW, cardH, 10);
        ctx.fill();
        ctx.stroke();

        // Top decorative tape / red pushpin
        ctx.fillStyle = isCyber ? '#EC4899' : '#EF4444';
        ctx.strokeStyle = INK;
        ctx.lineWidth = 2;
        ctx.beginPath();
        ctx.arc(cardX + cardW * 0.5, cardY + 8, 5, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();

        // Subtle label
        ctx.fillStyle = isCyber ? '#7DD3FC' : '#92400E';
        ctx.font = '800 10.5px "Microsoft YaHei", sans-serif';
        ctx.textAlign = 'left';
        ctx.textBaseline = 'top';
        ctx.fillText('📌 置顶便签', cardX + 12, cardY + 9);

        // Crisp 2-line wrapped user note text
        ctx.fillStyle = isCyber ? '#F8FAFC' : '#1E293B';
        ctx.font = '900 17px "Microsoft YaHei", "PingFang SC", sans-serif';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        const maxLineW = cardW - 28;
        const wrapped = [];
        let line = '';
        for (const ch of this.stickyNote) {
          if (ctx.measureText(line + ch).width > maxLineW && line.length > 0) {
            wrapped.push(line);
            line = ch;
            if (wrapped.length >= 2) break;
          } else {
            line += ch;
          }
        }
        if (line && wrapped.length < 2) wrapped.push(line);
        if (wrapped.length === 1) {
          ctx.fillText(wrapped[0], cardX + cardW * 0.5, cardY + 52);
        } else {
          ctx.fillText(wrapped[0], cardX + cardW * 0.5, cardY + 41);
          ctx.fillText(wrapped[1], cardX + cardW * 0.5, cardY + 66);
        }
        ctx.restore();
      } else {
        ctx.font = 'bold 17px "Comic Sans MS", "Microsoft YaHei", sans-serif';
        const mode = this.state;

        if (mode === 'error') {
          ctx.fillStyle = '#EF4444';
          ctx.font = '900 28px "Comic Sans MS", "Microsoft YaHei", sans-serif';
          ctx.fillText('CUDA OOM!! 🔥', x + 36, y + 66);
          ctx.strokeStyle = '#EF4444';
          ctx.lineWidth = 3;
          ctx.beginPath();
          ctx.moveTo(x + 34, y + 84);
          ctx.lineTo(x + 250, y + 84);
          ctx.stroke();
          ctx.font = 'bold 16px "Microsoft YaHei", sans-serif';
          ctx.fillStyle = bodyInk;
          ctx.fillText('为什么本地能跑线上炸了?!', x + 36, y + 116);
          ctx.fillStyle = isDarkBoard ? '#FCA5A5' : '#EF4444';
          ctx.fillText('HELP!! SOS!!', x + 235, y + 150);
        } else if (mode === 'waiting') {
          ctx.fillStyle = isDarkBoard ? '#FBBF24' : '#D97706';
          ctx.font = '900 23px "Comic Sans MS", "Microsoft YaHei", sans-serif';
          ctx.fillText('🔔 等待老大签字批准', x + 28, y + 58);
          ctx.fillStyle = isDarkBoard ? '#FDE68A' : '#475569';
          ctx.font = 'bold 15px "Microsoft YaHei", sans-serif';
          ctx.fillText('▸ 点击上方琥珀气泡即可直跳审批', x + 32, y + 94);
          // Cute drawn [ ✓ ALLOW ] badge
          const wp = 0.5 + 0.5 * Math.sin(this.time * 5.2);
          ctx.fillStyle = `rgba(245, 158, 11, ${0.18 + wp * 0.16})`;
          ctx.strokeStyle = '#F59E0B';
          ctx.lineWidth = 2.6;
          roundRectPath(ctx, x + 34, y + 114, 118, 34, 9);
          ctx.fill();
          ctx.stroke();
          ctx.fillStyle = isDarkBoard ? '#FEF3C7' : '#B45309';
          ctx.font = '900 15px "Microsoft YaHei", sans-serif';
          ctx.fillText('✓ 批准放行', x + 52, y + 136);
        } else if (mode === 'success') {
          ctx.fillStyle = isDarkBoard ? '#4ADE80' : '#16A34A';
          ctx.font = '900 28px "Comic Sans MS", "Microsoft YaHei", sans-serif';
          ctx.fillText('ACCEPTED!! 🎉', x + 34, y + 66);
          ctx.fillStyle = '#F59E0B';
          ctx.font = 'bold 18px "Microsoft YaHei", sans-serif';
          ctx.fillText('★ 100% PASS / 0 BUGS ★', x + 34, y + 104);
          ctx.fillStyle = blueInk;
          ctx.font = 'bold 16px "Microsoft YaHei", sans-serif';
          ctx.fillText('今晚全组加鸡腿 🍗🍗', x + 34, y + 140);
        } else if (mode === 'thinking') {
          ctx.fillStyle = violetInk;
          ctx.font = 'bold 18px "Comic Sans MS", "Microsoft YaHei", sans-serif';
          ctx.fillText('Attention(Q,K,V) = ???', x + 30, y + 54);
          ctx.fillStyle = blueInk;
          ctx.fillText('E = mc² + AI', x + 34, y + 90);
          // Scribbled flowchart
          ctx.strokeStyle = violetInk;
          ctx.lineWidth = 2.5;
          ctx.strokeRect(x + 230, y + 36, 70, 32);
          ctx.strokeRect(x + 250, y + 104, 82, 34);
          ctx.beginPath();
          ctx.moveTo(x + 265, y + 68);
          ctx.lineTo(x + 286, y + 104);
          ctx.stroke();
          ctx.fillStyle = isDarkBoard ? '#FDA4AF' : '#DC2626';
          ctx.font = 'bold 24px "Comic Sans MS", sans-serif';
          ctx.fillText('?  ?!', x + 156, y + 130);
        } else if (mode === 'reading') {
          ctx.fillStyle = isDarkBoard ? '#38BDF8' : '#0284C7';
          ctx.font = '900 19px "Microsoft YaHei", sans-serif';
          ctx.fillText('📖 深度研读 · 文件分析中', x + 26, y + 52);
          ctx.fillStyle = mutedInk;
          ctx.font = 'bold 14px "Microsoft YaHei", sans-serif';
          ctx.fillText('▸ 解析目录结构与关键函数', x + 30, y + 86);
          ctx.fillText('▸ 提炼核心逻辑与潜在风险', x + 30, y + 112);
          ctx.fillStyle = '#0EA5E9';
          ctx.fillText('▸ 扫描进度: 逐页翻阅中...', x + 30, y + 138);
        } else if (mode === 'coding') {
          ctx.fillStyle = isDarkBoard ? '#38BDF8' : '#0284C7';
          ctx.font = 'bold 16px Consolas, monospace';
          ctx.fillText('while (alive) {', x + 30, y + 52);
          ctx.fillText('  drinkCoffee();', x + 30, y + 76);
          ctx.fillText('  shipFeature();', x + 30, y + 100);
          ctx.fillText('}', x + 30, y + 124);
          ctx.fillStyle = isDarkBoard ? '#FB7185' : '#EF4444';
          ctx.font = 'bold 17px "Microsoft YaHei", sans-serif';
          ctx.fillText('⚡ 手速拉满中 ⚡', x + 215, y + 76);
        } else if (mode === 'debugging') {
          ctx.fillStyle = isDarkBoard ? '#FB923C' : '#EA580C';
          ctx.font = '900 20px "Microsoft YaHei", sans-serif';
          ctx.fillText('🛠️ 物理修 Bug 祖传三步', x + 26, y + 52);
          ctx.fillStyle = bodyInk;
          ctx.font = 'bold 16px "Microsoft YaHei", sans-serif';
          ctx.fillText('1. 大力拍打机箱 (啪啪!)', x + 32, y + 88);
          ctx.fillText('2. 飞起一脚踹稳 (DUANG!)', x + 32, y + 116);
          ctx.fillStyle = isDarkBoard ? '#4ADE80' : '#16A34A';
          ctx.fillText('3. 推眼镜：这不就好了吗✓', x + 32, y + 144);
        } else if (mode === 'running') {
          ctx.fillStyle = isDarkBoard ? '#FBBF24' : '#D97706';
          ctx.font = 'bold 18px "Microsoft YaHei", sans-serif';
          ctx.fillText('🔥 炼丹炉 Loss 曲线', x + 30, y + 50);
          // Animated decreasing loss curve
          ctx.strokeStyle = bodyInk;
          ctx.lineWidth = 2.2;
          ctx.beginPath();
          ctx.moveTo(x + 36, y + 68);
          ctx.lineTo(x + 36, y + 148);
          ctx.lineTo(x + 220, y + 148);
          ctx.stroke();
          ctx.strokeStyle = '#10B981';
          ctx.lineWidth = 3;
          ctx.beginPath();
          for (let i = 0; i <= 16; i++) {
            const px = x + 42 + i * 10.5;
            const py = y + 74 + (1 - Math.exp(-i * 0.22)) * 66 + Math.sin(this.time * 5 + i) * 2.5;
            if (i === 0) ctx.moveTo(px, py);
            else ctx.lineTo(px, py);
          }
          ctx.stroke();
          ctx.fillStyle = tealInk;
          ctx.font = 'bold 16px Consolas, monospace';
          ctx.fillText(`GPU: 99%`, x + 245, y + 92);
          ctx.fillText(`PROG: ${Math.round(this.progress)}%`, x + 245, y + 118);
        } else if (mode === 'sleeping') {
          ctx.fillStyle = isDarkBoard ? '#A5B4FC' : '#6366F1';
          ctx.font = 'bold 22px "Comic Sans MS", "Microsoft YaHei", sans-serif';
          ctx.fillText('Z z z ... 充 电 中', x + 42, y + 66);
          ctx.fillStyle = mutedInk;
          ctx.font = 'bold 15px "Microsoft YaHei", sans-serif';
          ctx.fillText('1只羊... 2只羊... 1024只羊...', x + 42, y + 108);
        } else {
          // Default / idle / listening / speaking / searching neural net sketch
          const titles = [
            'AI Lab 核心架构 v9.9',
            'TODO: 1.发顶会 2.喝咖啡',
            'DDL 是第一生产力!'
          ];
          ctx.fillStyle = blueInk;
          ctx.font = 'bold 17px "Microsoft YaHei", sans-serif';
          ctx.fillText(titles[this.whiteboardSeed % titles.length], x + 28, y + 48);

          // Mini neural network nodes
          const layers = [
            [76, 108, 140],
            [68, 96, 124, 152],
            [88, 124]
          ];
          ctx.strokeStyle = '#94A3B8';
          ctx.lineWidth = 1.6;
          for (let l = 0; l < 2; l++) {
            for (const ya of layers[l]) {
              for (const yb of layers[l + 1]) {
                ctx.beginPath();
                ctx.moveTo(x + 54 + l * 64, y + ya);
                ctx.lineTo(x + 54 + (l + 1) * 64, y + yb);
                ctx.stroke();
              }
            }
          }
          const nodeColors = ['#3B82F6', '#8B5CF6', '#10B981'];
          layers.forEach((ys, l) => {
            ys.forEach((yy) => {
              ctx.fillStyle = nodeColors[l];
              ctx.strokeStyle = INK;
              ctx.lineWidth = 2;
              ctx.beginPath();
              ctx.arc(x + 54 + l * 64, y + yy, 6.5, 0, Math.PI * 2);
              ctx.fill();
              ctx.stroke();
            });
          });

          ctx.fillStyle = isDarkBoard ? '#FDA4AF' : '#E11D48';
          ctx.font = 'bold 16px "Comic Sans MS", sans-serif';
          ctx.fillText('Loss -> 0 ?', x + 225, y + 88);
          ctx.fillStyle = tealInk;
          ctx.font = 'bold 14px "Microsoft YaHei", sans-serif';
          ctx.fillText(mode === 'searching' ? '🔍 线索追踪中...' : '✓ 稳如老狗', x + 225, y + 122);
        }

        // Colorful sticky notes stuck on whiteboard corner (hidden when user pins custom note)
        this._drawStickyNote(ctx, x + w - 68, y + 22, 42, 42, '#FEF08A', 0.08, 'DDL');
        this._drawStickyNote(ctx, x + w - 74, y + 74, 42, 42, '#FBCFE8', -0.07, '☕!');
      }

      ctx.restore();

      // Marker tray at bottom of whiteboard
      ctx.fillStyle = '#94A3B8';
      ctx.strokeStyle = INK;
      ctx.lineWidth = 3;
      roundRectPath(ctx, x + 52, y + h - 4, 150, 12, 4);
      ctx.fill();
      ctx.stroke();
      // Tiny colored markers
      ctx.fillStyle = '#EF4444';
      ctx.fillRect(x + 68, y + h - 8, 28, 6);
      ctx.fillStyle = '#2563EB';
      ctx.fillRect(x + 104, y + h - 8, 28, 6);
      ctx.fillStyle = '#1E293B';
      ctx.fillRect(x + 144, y + h - 10, 34, 8);

      ctx.restore();
    }

    _drawStickyNote(ctx, x, y, w, h, color, angle, label) {
      ctx.save();
      ctx.translate(x + w / 2, y + h / 2);
      ctx.rotate(angle);
      ctx.fillStyle = color;
      ctx.strokeStyle = INK;
      ctx.lineWidth = 2;
      ctx.fillRect(-w / 2, -h / 2, w, h);
      ctx.strokeRect(-w / 2, -h / 2, w, h);
      ctx.fillStyle = '#334155';
      ctx.font = 'bold 12px "Comic Sans MS", sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText(label, 0, 5);
      ctx.restore();
    }

    _drawSafeDaysPoster(ctx) {
      const x = 696, y = 38, w = 104, h = 84;
      ctx.save();
      ctx.translate(x + w / 2, y + h / 2);
      const tilt = this.state === 'error' ? 0.16 + Math.sin(this.time * 24) * 0.04 : -0.03;
      ctx.rotate(tilt);

      ctx.fillStyle = '#FFFDF5';
      ctx.strokeStyle = INK;
      ctx.lineWidth = 3.2;
      roundRectPath(ctx, -w / 2, -h / 2, w, h, 8);
      ctx.fill();
      ctx.stroke();

      // Header bar
      ctx.fillStyle = this.state === 'error' ? '#EF4444' : '#2563EB';
      roundRectPath(ctx, -w / 2 + 3, -h / 2 + 3, w - 6, 22, 5);
      ctx.fill();

      ctx.fillStyle = '#FFFFFF';
      ctx.font = 'bold 11px "Microsoft YaHei", sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText('无BUG天数', 0, -h / 2 + 18);

      ctx.fillStyle = this.state === 'error' ? '#DC2626' : '#0F172A';
      ctx.font = '900 32px "Comic Sans MS", sans-serif';
      ctx.fillText(String(this.safeDays), 0, 18);

      ctx.fillStyle = '#64748B';
      ctx.font = 'bold 10px sans-serif';
      ctx.fillText('DAYS SAFE', 0, 34);

      // Pin
      ctx.fillStyle = '#EF4444';
      ctx.beginPath();
      ctx.arc(0, -h / 2 + 2, 5, 0, Math.PI * 2);
      ctx.fill();
      ctx.lineWidth = 2;
      ctx.stroke();

      ctx.restore();
    }

    _drawEmergencySiren(ctx) {
      const cx = 860, cy = 62;
      ctx.save();

      // Wall bracket
      ctx.fillStyle = '#64748B';
      ctx.strokeStyle = INK;
      ctx.lineWidth = 3.2;
      roundRectPath(ctx, cx - 22, cy + 12, 44, 14, 4);
      ctx.fill();
      ctx.stroke();

      // Siren glass dome
      const active = this.state === 'error';
      const pulse = active ? 0.5 + 0.5 * Math.sin(this.time * 18) : 0;
      ctx.fillStyle = active ? (pulse > 0.5 ? '#FF2A40' : '#FF7A85') : '#B84A52';
      ctx.beginPath();
      ctx.arc(cx, cy + 12, 18, Math.PI, Math.PI * 2);
      ctx.closePath();
      ctx.fill();
      ctx.stroke();

      // Gloss highlight
      ctx.fillStyle = 'rgba(255,255,255,0.6)';
      ctx.beginPath();
      ctx.ellipse(cx - 6, cy + 2, 4, 7, -0.4, 0, Math.PI * 2);
      ctx.fill();

      ctx.restore();
    }

    _drawGpuRack(ctx) {
      const baseX = 762, baseY = 158, w = 166, h = 278;
      ctx.save();

      // Shake & cartoon impact squash if slapped/kicked or in error/turbo
      let sx = 0, sy = 0;
      let rackScaleX = 1, rackScaleY = 1;
      if (this.rackShake > 0) {
        sx = Math.sin(this.time * 60) * 7 * this.rackShake + this.rackSquash * 11;
        sy = Math.cos(this.time * 50) * 3 * this.rackShake;
      } else if (this.state === 'error') {
        sx = (Math.random() - 0.5) * 4;
      } else if (this.state === 'running') {
        sx = Math.sin(this.time * 42) * 1.4;
      }
      if (this.rackSquash > 0.01) {
        rackScaleX = 1 - this.rackSquash * 0.11;
        rackScaleY = 1 + this.rackSquash * 0.07;
      }
      ctx.translate(baseX + w * 0.5 + sx, baseY + h * 0.5 + sy);
      ctx.scale(rackScaleX, rackScaleY);
      ctx.translate(-w * 0.5, -h * 0.5);

      // Chassis body
      ctx.fillStyle = '#2A3347';
      ctx.strokeStyle = INK;
      ctx.lineWidth = 4;
      roundRectPath(ctx, 0, 0, w, h, 14);
      ctx.fill();
      ctx.stroke();

      // Side bevel highlight
      ctx.fillStyle = '#3A4660';
      roundRectPath(ctx, 8, 8, w - 16, 36, 8);
      ctx.fill();
      ctx.lineWidth = 2.5;
      ctx.stroke();

      // Label
      ctx.fillStyle = '#E2E8F0';
      ctx.font = 'bold 13px Consolas, monospace';
      ctx.fillText('LAB-GPU-9090', 18, 31);

      // Blinking status LEDs
      const ledColors = this.state === 'error'
        ? ['#EF4444', '#EF4444', '#F59E0B']
        : this.state === 'sleeping'
          ? ['#6366F1', '#334155', '#334155']
          : ['#22C55E', '#38BDF8', '#F59E0B'];

      for (let i = 0; i < 3; i++) {
        const blink = Math.sin(this.time * (this.state === 'running' || this.state === 'error' ? 14 : 3.5) + i * 2) > -0.2;
        ctx.fillStyle = blink ? ledColors[i] : '#1E293B';
        ctx.beginPath();
        ctx.arc(128 + i * 12, 26, 4, 0, Math.PI * 2);
        ctx.fill();
        ctx.lineWidth = 1.5;
        ctx.stroke();
      }

      // 3 Spinning RGB Fans
      const fanSpeed = this.state === 'running' ? 22
        : this.state === 'coding' ? 15
        : this.state === 'error' ? 30
        : this.state === 'sleeping' ? 1.5
        : 5;

      for (let i = 0; i < 3; i++) {
        const fy = 82 + i * 64;
        const fx = w / 2;

        // Fan housing
        ctx.fillStyle = '#182030';
        ctx.beginPath();
        ctx.arc(fx, fy, 25, 0, Math.PI * 2);
        ctx.fill();
        ctx.lineWidth = 3;
        ctx.strokeStyle = INK;
        ctx.stroke();

        // RGB ring glow
        const hue = this.state === 'error'
          ? 0
          : this.state === 'sleeping'
            ? 235
            : (this.time * 80 + i * 75) % 360;
        ctx.strokeStyle = `hsla(${hue}, 90%, 60%, ${this.state === 'sleeping' ? 0.3 : 0.85})`;
        ctx.lineWidth = 3.5;
        ctx.beginPath();
        ctx.arc(fx, fy, 20, 0, Math.PI * 2);
        ctx.stroke();

        // Fan blades
        ctx.save();
        ctx.translate(fx, fy);
        ctx.rotate(this.time * fanSpeed + i);
        ctx.fillStyle = '#64748B';
        for (let b = 0; b < 5; b++) {
          ctx.rotate((Math.PI * 2) / 5);
          ctx.beginPath();
          ctx.ellipse(9, 0, 9, 4, 0.3, 0, Math.PI * 2);
          ctx.fill();
        }
        ctx.fillStyle = '#E2E8F0';
        ctx.beginPath();
        ctx.arc(0, 0, 5, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
      }

      // Sticky note on lower GPU tower
      this._drawStickyNote(ctx, 18, 224, 58, 34, '#FDE047', -0.06, '别踢我!');

      // Tiny Golden "BEST PAPER" Lab Trophy perched on top of GPU tower (hops wildly when kicked!)
      if (this.state !== 'error') {
        ctx.save();
        const hop = Math.sin(this.trophyBounce * Math.PI) * 26;
        const tilt = Math.sin(this.trophyBounce * Math.PI * 3) * 0.35 * this.trophyBounce;
        ctx.translate(w * 0.5, -2 - hop);
        ctx.rotate(tilt);
        // Pedestal
        ctx.fillStyle = '#78350F';
        ctx.strokeStyle = INK;
        ctx.lineWidth = 2.6;
        roundRectPath(ctx, -14, -7, 28, 9, 2);
        ctx.fill();
        ctx.stroke();
        // Stem
        ctx.fillStyle = '#F59E0B';
        ctx.fillRect(-4, -16, 8, 9);
        ctx.strokeRect(-4, -16, 8, 9);
        // Cup bowl
        ctx.fillStyle = '#FACC15';
        ctx.beginPath();
        ctx.moveTo(-13, -34);
        ctx.lineTo(13, -34);
        ctx.quadraticCurveTo(11, -16, 0, -16);
        ctx.quadraticCurveTo(-11, -16, -13, -34);
        ctx.closePath();
        ctx.fill();
        ctx.stroke();
        // Shine highlight
        ctx.fillStyle = '#FEF9C3';
        ctx.fillRect(-7, -30, 4, 10);
        ctx.restore();
      }

      // Cartoon flames on top in error state
      if (this.state === 'error') {
        for (let f = 0; f < 3; f++) {
          const fx = 42 + f * 40;
          const fh = 24 + Math.sin(this.time * 18 + f * 2) * 10;
          ctx.fillStyle = '#FF5722';
          ctx.strokeStyle = INK;
          ctx.lineWidth = 2.8;
          ctx.beginPath();
          ctx.moveTo(fx - 15, 2);
          ctx.quadraticCurveTo(fx - 10, -fh, fx, -fh - 8);
          ctx.quadraticCurveTo(fx + 10, -fh, fx + 15, 2);
          ctx.closePath();
          ctx.fill();
          ctx.stroke();

          ctx.fillStyle = '#FFD54F';
          ctx.beginPath();
          ctx.moveTo(fx - 7, 2);
          ctx.quadraticCurveTo(fx, -fh * 0.65, fx + 7, 2);
          ctx.closePath();
          ctx.fill();
        }
      }

      ctx.restore();
    }

    _drawBehindCharacterFX(ctx) {
      const cx = this.charX, cy = 275;
      ctx.save();

      // Custom Animation Aura Halo (from declarative pack customAnimations!)
      if (this.customAnim && this.customAnim.spec && this.customAnim.spec.overlay && this.customAnim.spec.overlay.auraColor) {
        const col = this.customAnim.spec.overlay.auraColor;
        const pulse = 0.55 + 0.35 * Math.sin(this.time * 10);
        const grad = ctx.createRadialGradient(cx, cy - 15, 24, cx, cy - 15, 165);
        grad.addColorStop(0, col);
        grad.addColorStop(1, 'rgba(255,255,255,0)');
        ctx.save();
        ctx.globalAlpha = 0.45 * pulse;
        ctx.fillStyle = grad;
        ctx.beginPath();
        ctx.arc(cx, cy - 15, 165, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
      }

      if (this.state === 'coding') {
        // Dramatic manga speed lines + cyber aura!
        ctx.save();
        ctx.translate(cx, cy);
        const rays = 24;
        for (let i = 0; i < rays; i++) {
          const ang = (i / rays) * Math.PI * 2 + this.time * 0.6;
          const inner = 135 + Math.sin(this.time * 14 + i * 3) * 18;
          ctx.strokeStyle = i % 2 === 0 ? 'rgba(6, 182, 212, 0.35)' : 'rgba(56, 189, 248, 0.2)';
          ctx.lineWidth = 3 + (i % 3);
          ctx.beginPath();
          ctx.moveTo(Math.cos(ang) * inner, Math.sin(ang) * inner);
          ctx.lineTo(Math.cos(ang) * 340, Math.sin(ang) * 340);
          ctx.stroke();
        }
        ctx.restore();
      } else if (this.state === 'success') {
        // Golden rotating sunburst behind character
        ctx.save();
        ctx.translate(cx, cy - 10);
        ctx.rotate(this.time * 0.45);
        for (let i = 0; i < 14; i++) {
          ctx.rotate((Math.PI * 2) / 14);
          ctx.fillStyle = 'rgba(255, 214, 70, 0.24)';
          ctx.beginPath();
          ctx.moveTo(0, 0);
          ctx.lineTo(-18, -280);
          ctx.lineTo(18, -280);
          ctx.closePath();
          ctx.fill();
        }
        ctx.restore();
      } else if (this.state === 'thinking') {
        // Soft contemplative aura behind head + cloud-aware gear/lightbulb framing (never clips session clouds!)
        const hasClouds = this.modules.sessionClouds && this.sessions.length > 0;
        const aura = ctx.createRadialGradient(cx, 232, 18, cx, 232, 148);
        aura.addColorStop(0, 'rgba(139, 92, 246, 0.22)');
        aura.addColorStop(1, 'rgba(139, 92, 246, 0)');
        ctx.fillStyle = aura;
        ctx.beginPath();
        ctx.arc(cx, 232, 148, 0, Math.PI * 2);
        ctx.fill();

        const gearY = hasClouds ? 186 : 168;
        this._drawGear(ctx, cx - 114, gearY, 21, this.time * 1.6, '#A78BFA');
        this._drawGear(ctx, cx - 84, gearY - 22, 13, -this.time * 2.5, '#DDD6FE');
        this._drawGear(ctx, cx + 114, gearY - 2, 18, -this.time * 1.9, '#818CF8');
        if (hasClouds) {
          // Tuck glowing lightbulb cleanly on upper-right side of head so it never collides with overhead cloud!
          this._drawLightbulb(ctx, cx + 92, 142 + Math.sin(this.time * 5) * 4);
        } else {
          this._drawLightbulb(ctx, cx, 114 + Math.sin(this.time * 5) * 6);
        }
      } else if (this.state === 'listening') {
        // Expanding green radar / audio waves
        for (let i = 0; i < 3; i++) {
          const p = (this.time * 0.9 + i * 0.33) % 1;
          ctx.strokeStyle = `rgba(16, 185, 129, ${(1 - p) * 0.55})`;
          ctx.lineWidth = 4;
          ctx.beginPath();
          ctx.arc(cx, cy - 15, 95 + p * 125, -Math.PI * 0.85, -Math.PI * 0.15);
          ctx.stroke();
        }
      } else if (this.state === 'waiting') {
        // Warm breathing amber approval halo + soft pulsing notification ripples (distinct from red error!)
        const pulse = 0.5 + 0.5 * Math.sin(this.time * 4.5);
        const aura = ctx.createRadialGradient(cx, 236, 20, cx, 236, 162);
        aura.addColorStop(0, `rgba(251, 191, 36, ${0.18 + pulse * 0.14})`);
        aura.addColorStop(1, 'rgba(245, 158, 11, 0)');
        ctx.fillStyle = aura;
        ctx.beginPath();
        ctx.arc(cx, 236, 162, 0, Math.PI * 2);
        ctx.fill();

        for (let i = 0; i < 2; i++) {
          const p = (this.time * 0.65 + i * 0.5) % 1;
          ctx.strokeStyle = `rgba(245, 158, 11, ${(1 - p) * 0.52})`;
          ctx.lineWidth = 3.5;
          ctx.beginPath();
          ctx.arc(cx, cy - 18, 92 + p * 108, -Math.PI * 0.92, -Math.PI * 0.08);
          ctx.stroke();
        }
      }

      ctx.restore();
    }

    _drawGear(ctx, x, y, r, angle, color) {
      ctx.save();
      ctx.translate(x, y);
      ctx.rotate(angle);
      ctx.fillStyle = color;
      ctx.strokeStyle = INK;
      ctx.lineWidth = 2.6;
      const teeth = 8;
      ctx.beginPath();
      for (let i = 0; i < teeth * 2; i++) {
        const a = (i / (teeth * 2)) * Math.PI * 2;
        const rad = i % 2 === 0 ? r : r * 0.76;
        const px = Math.cos(a) * rad;
        const py = Math.sin(a) * rad;
        if (i === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      }
      ctx.closePath();
      ctx.fill();
      ctx.stroke();

      ctx.fillStyle = '#FFFFFF';
      ctx.beginPath();
      ctx.arc(0, 0, r * 0.34, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
      ctx.restore();
    }

    _drawLightbulb(ctx, x, y) {
      ctx.save();
      ctx.translate(x, y);
      const glow = 0.65 + 0.35 * Math.sin(this.time * 7);

      // Glow halo
      const grad = ctx.createRadialGradient(0, -6, 4, 0, -6, 42);
      grad.addColorStop(0, `rgba(255, 224, 71, ${0.75 * glow})`);
      grad.addColorStop(1, 'rgba(255, 224, 71, 0)');
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.arc(0, -6, 42, 0, Math.PI * 2);
      ctx.fill();

      // Bulb glass
      ctx.fillStyle = '#FDE047';
      ctx.strokeStyle = INK;
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.arc(0, -8, 17, Math.PI * 0.78, Math.PI * 2.22);
      ctx.lineTo(9, 12);
      ctx.lineTo(-9, 12);
      ctx.closePath();
      ctx.fill();
      ctx.stroke();

      // Screw base
      ctx.fillStyle = '#94A3B8';
      roundRectPath(ctx, -8, 11, 16, 10, 3);
      ctx.fill();
      ctx.stroke();

      // Rays
      ctx.strokeStyle = '#F59E0B';
      ctx.lineWidth = 3;
      ctx.lineCap = 'round';
      for (let i = 0; i < 6; i++) {
        const a = -Math.PI + (i / 5) * Math.PI;
        ctx.beginPath();
        ctx.moveTo(Math.cos(a) * 24, -8 + Math.sin(a) * 24);
        ctx.lineTo(Math.cos(a) * (31 + glow * 4), -8 + Math.sin(a) * (31 + glow * 4));
        ctx.stroke();
      }
      ctx.restore();
    }

    _computeCharacterRig() {
      const t = this.time;

      let bodyY = 0;
      let bodyTilt = 0;
      let headY = 0;
      let headTilt = 0;
      let chairTilt = 0;
      let scaleX = 1;
      let scaleY = 1;

      if (this.state === 'idle') {
        bodyY = Math.sin(t * 2.2) * 3;
        headTilt = Math.sin(t * 1.4) * 0.035;
        chairTilt = Math.sin(t * 1.1) * 0.025;
      } else if (this.state === 'listening') {
        bodyY = -4 + Math.abs(Math.sin(t * 4.2)) * -4;
        headTilt = 0.07 + Math.sin(t * 4.2) * 0.06;
        bodyTilt = 0.03;
      } else if (this.state === 'thinking') {
        bodyY = Math.sin(t * 2.0) * 2.5;
        headTilt = -0.09 + Math.sin(t * 1.8) * 0.04;
        chairTilt = -0.04;
      } else if (this.state === 'searching') {
        bodyY = Math.sin(t * 8) * 4;
        bodyTilt = Math.sin(t * 3.5) * 0.07;
        headTilt = Math.sin(t * 3.5) * 0.1;
      } else if (this.state === 'reading') {
        bodyY = 2 + Math.sin(t * 3.4) * 2.5;
        headTilt = Math.sin(t * 5.2) * 0.055;
        bodyTilt = Math.sin(t * 2.6) * 0.025;
      } else if (this.state === 'coding') {
        bodyY = 6 + Math.sin(t * 28) * 3.5;
        bodyTilt = Math.sin(t * 14) * 0.045;
        headY = 5 + Math.sin(t * 28) * 3;
        headTilt = Math.sin(t * 16) * 0.06;
      } else if (this.state === 'debugging') {
        const phase = this.stateTime % 4.2;
        if (phase < 1.6) {
          // Leaning right toward GPU chassis to slap it!
          bodyTilt = 0.14 + Math.sin(t * 16) * 0.05;
          headTilt = 0.1;
          bodyY = Math.sin(t * 14) * 3;
        } else if (phase < 3.2) {
          // Leaning BACK dramatically in swivel chair to deliver a flying foot-kick!
          const k = phase - 1.6;
          const kickPeak = Math.exp(-Math.pow((k - 0.58) / 0.24, 2));
          bodyTilt = -0.18 - kickPeak * 0.14;
          chairTilt = -0.22 - kickPeak * 0.14;
          headTilt = 0.08;
          bodyY = -6 - kickPeak * 10;
        } else {
          // Smug check & glasses push
          bodyTilt = 0.03;
          headTilt = -0.05;
        }
      } else if (this.state === 'running') {
        bodyY = Math.sin(t * 12) * 3.5;
        headTilt = 0.08 + Math.sin(t * 6) * 0.05;
        chairTilt = 0.04;
      } else if (this.state === 'speaking') {
        bodyY = Math.sin(t * 6) * 4;
        headTilt = Math.sin(t * 4.5) * 0.07;
        bodyTilt = Math.sin(t * 3.2) * 0.035;
      } else if (this.state === 'waiting') {
        // Expectant forward lean + gentle beckoning bounce + cute periodic head-tilt
        const pulse = Math.sin(t * 3.8);
        bodyY = -5 + Math.abs(pulse) * -4.5;
        bodyTilt = 0.045 + Math.sin(t * 2.6) * 0.03;
        headY = -2 + Math.sin(t * 3.8) * 2;
        headTilt = 0.09 + Math.sin(t * 2.2) * 0.075;
        chairTilt = 0.03 + Math.sin(t * 2.6) * 0.02;
      } else if (this.state === 'success') {
        const bounce = Math.abs(Math.sin(t * 8.5));
        bodyY = -bounce * 22;
        scaleY = 1 + bounce * 0.06;
        scaleX = 1 - bounce * 0.04;
        headTilt = Math.sin(t * 8.5) * 0.14;
        chairTilt = Math.sin(t * 8.5) * 0.08;
      } else if (this.state === 'error') {
        bodyY = Math.sin(t * 40) * 4;
        headTilt = Math.sin(t * 36) * 0.12;
        bodyTilt = Math.sin(t * 30) * 0.06;
        chairTilt = Math.sin(t * 26) * 0.07;
      } else if (this.state === 'sleeping') {
        const breath = Math.sin(t * 1.8);
        bodyY = 26 + breath * 4;
        headY = 16 + breath * 5;
        headTilt = 0.16 + breath * 0.04;
        chairTilt = -0.05;
      }

      // Override posture when actively performing physical one-shot actions or custom pack animations!
      if (this.customAnim && this.customAnim.spec) {
        const m = this.customAnim.spec.motion || {};
        const ct = this.customAnim.t;
        const bob = Math.sin(ct * (m.bobFreq || 8));
        bodyY = -Math.abs(bob) * (m.bobAmp || 10);
        bodyTilt = Math.sin(ct * (m.tiltFreq || 6)) * (m.tiltAmp || 0.1);
        headTilt = Math.cos(ct * (m.tiltFreq || 6)) * (m.headNodAmp || 0.1);
        chairTilt = bodyTilt * 0.7;
        const sq = Math.sin(ct * (m.bobFreq || 8)) * (m.scaleSquash || 0.06);
        scaleX = 1 - sq;
        scaleY = 1 + sq;
      } else if (this.fileDragHover) {
        bodyY = -8 + Math.sin(t * 9) * 4;
        headTilt = Math.sin(t * 7) * 0.06;
        scaleY = 1.04;
      } else if (this.danceTimer > 0) {
        const beat = Math.sin(t * 11);
        bodyY = -Math.abs(beat) * 14;
        bodyTilt = beat * 0.12;
        headTilt = -beat * 0.15;
        chairTilt = beat * 0.1;
      } else if (this.stretchTimer > 0) {
        const arc = Math.sin(Math.min(1, (3.2 - this.stretchTimer) / 0.6) * Math.PI * 0.5);
        bodyY = -12 * arc;
        scaleY = 1 + 0.08 * arc;
        scaleX = 1 - 0.05 * arc;
        headTilt = -0.14 * arc + Math.sin(t * 4) * 0.04;
        chairTilt = -0.1 * arc;
      } else if (this.ramenTimer > 0) {
        bodyY = 4 + Math.sin(t * 10) * 3;
        headTilt = 0.06 + Math.sin(t * 8) * 0.05;
      } else if (this.petTimer > 0) {
        headTilt = Math.sin(t * 6) * 0.11;
        bodyY = 3 + Math.sin(t * 4) * 2.5;
      } else if (this.sceneAction && this.sceneAction.active && this.sceneAction.prop) {
        const sp = this.sceneAction.prop;
        const dir = sp.armSide === 'left' ? -1 : 1;
        bodyTilt = dir * 0.11;
        headTilt = dir * 0.12;
        chairTilt = dir * 0.06;
        bodyY = -4 + Math.sin(this.sceneAction.t * 10) * 4;
      } else if (this.duckAction.active) {
        bodyTilt = -0.14;
        headTilt = -0.15;
        chairTilt = -0.08;
        bodyY = 4 + Math.sin(this.duckAction.t * 15) * 4;
      } else if (this.rackAction.active) {
        if (this.rackAction.mode === 'slap') {
          bodyTilt = 0.15 + Math.sin(this.rackAction.t * 16) * 0.05;
          headTilt = 0.1;
          chairTilt = 0.08;
        } else {
          // Dramatic lean-back flying kick posture!
          const kickPeak =
            Math.exp(-Math.pow((this.rackAction.t - 0.58) / 0.22, 2)) +
            Math.exp(-Math.pow((this.rackAction.t - 1.22) / 0.22, 2));
          bodyTilt = -0.18 - kickPeak * 0.14;
          chairTilt = -0.22 - kickPeak * 0.14;
          headTilt = 0.08;
          bodyY = -5 - kickPeak * 10;
        }
      }

      // Elastic squash-and-stretch on state transitions & pokes!
      if (this.statePop > 0.01) {
        const pop = Math.sin(this.statePop * Math.PI * 1.5) * this.statePop * 0.085;
        scaleX -= pop;
        scaleY += pop;
      }
      if (this.pokeTimer > 0) {
        const w = Math.sin(this.pokeTimer * 28) * this.pokeTimer * 0.24;
        scaleX += w;
        scaleY -= w;
        headTilt += w * 0.6;
      }

      // Smooth damped interpolation so state transitions feel fluid & Live2D-like!
      const k = 0.28;
      this.rigSmooth.bodyY = lerp(this.rigSmooth.bodyY, bodyY, k);
      this.rigSmooth.bodyTilt = lerp(this.rigSmooth.bodyTilt, bodyTilt, k);
      this.rigSmooth.headY = lerp(this.rigSmooth.headY, headY, k);
      this.rigSmooth.headTilt = lerp(this.rigSmooth.headTilt, headTilt, k);
      this.rigSmooth.chairTilt = lerp(this.rigSmooth.chairTilt, chairTilt, k);

      return {
        cx: this.charX,
        bodyY: this.rigSmooth.bodyY,
        bodyTilt: this.rigSmooth.bodyTilt,
        headY: this.rigSmooth.headY,
        headTilt: this.rigSmooth.headTilt,
        chairTilt: this.rigSmooth.chairTilt,
        scaleX,
        scaleY
      };
    }

    _drawChairAndBody(ctx, rig) {
      const { cx, bodyY, bodyTilt, headY, headTilt, chairTilt, scaleX, scaleY } = rig;

      // 1. Swivel Chair Backrest (behind torso)
      ctx.save();
      ctx.translate(cx, 415);
      ctx.rotate(chairTilt);
      ctx.fillStyle = '#334155';
      ctx.strokeStyle = INK;
      ctx.lineWidth = 4.2;
      roundRectPath(ctx, -92, -196, 184, 178, 34);
      ctx.fill();
      ctx.stroke();

      // Inner chair cushion stitching
      ctx.fillStyle = '#475569';
      roundRectPath(ctx, -74, -176, 148, 134, 24);
      ctx.fill();
      ctx.lineWidth = 2.5;
      ctx.stroke();

      // Chair headrest accent stripe (gaming/lab chair vibe)
      ctx.fillStyle = '#38BDF8';
      roundRectPath(ctx, -44, -186, 88, 16, 8);
      ctx.fill();
      ctx.stroke();
      ctx.restore();

      // 2. Character Torso + Head (supports v2 pose_sheet, v2 layered_2dof, and v1 upper_body!)
      ctx.save();
      ctx.translate(cx, 408 + bodyY);
      ctx.rotate(bodyTilt);
      ctx.scale(scaleX, scaleY);

      const activePk = this._getActivePack(this.characterId);
      const avSpec = activePk && activePk.avatar ? activePk.avatar : null;
      if (avSpec && avSpec.rigMode === 'pose_sheet' && avSpec.poses && Object.keys(avSpec.poses).length > 0) {
        this._packShoulderAnchors = null;
        this._drawPackPoseSheet(ctx, avSpec, headY, headTilt);
      } else if (avSpec && avSpec.bodyMode === 'upper_body') {
        const armsBehind = this._shouldDrawArmsBehind(avSpec);
        // Compute pixel-locked rotated shoulder anchors BEFORE optional back-arm pass
        this._preparePackUpperBodyAnchors(avSpec, headY, headTilt);
        if (armsBehind && !avSpec.armsBaked) {
          this._drawCharacterArms(ctx, headY, headTilt, cx);
        }
        this._drawPackUpperBody(ctx, avSpec, headY, headTilt);
      } else {
        this._packShoulderAnchors = null;
        // Torso (adapts cleanly to selected character!)
        this._drawTorsoByCharacter(ctx);

        // Head (centered around y = -164 relative to torso anchor)
        ctx.save();
        ctx.translate(0, -164 + headY);
        ctx.rotate(headTilt);
        this._drawHeadByCharacter(ctx);
        ctx.restore();
      }

      ctx.restore();
    }

    _shouldDrawArmsBehind(avSpec) {
      if (!avSpec) return false;
      if (avSpec.rigMode !== 'layered_2dof' && avSpec.rigMode !== 'unified_chibi' && !this.unifiedCustomArms) return false;
      const zOrder = (avSpec.rig && avSpec.rig.zOrder) || 'auto';
      if (zOrder === 'back') return true;
      if (zOrder === 'front') return false;
      // Auto Z-order: tuck arms cleanly behind torso only during relaxing stretch
      return this.stretchTimer > 0 && !this.fileDragHover && this.ramenTimer <= 0;
    }

    _computePackUpperBodyLayout(avSpec, headY, headTilt = 0) {
      const exprs = avSpec.expressions || {};
      const stateKey = (this.state === 'success' || this.petTimer > 0) && exprs.happy
        ? 'happy'
        : (exprs[this.state] ? this.state : 'default');
      const imgUrl = exprs[stateKey] || exprs.default || Object.values(exprs)[0] || null;
      const cutout = this._getCachedImage(imgUrl, true);
      const pointerTilt = this.pointer.active ? clamp((this.pointer.x - this.charX) * 0.00018, -0.05, 0.05) : 0;
      const torsoSubTilt = headTilt * 0.30 + pointerTilt;
      if (!cutout || !cutout.drawable) {
        return { cutout: null, torsoSubTilt, anchors: null };
      }
      const d = cutout.drawable;
      const b = cutout.bounds || {
        sx: 0,
        sy: 0,
        sw: d.naturalWidth || d.width || 512,
        sh: d.naturalHeight || d.height || 640
      };
      const sc = avSpec.bodyScale || avSpec.headScale || 1.0;
      const offY = avSpec.headOffsetY || 0;
      const targetH = 280 * sc;
      const maxW = 194 * sc;
      const fit = Math.min(targetH / Math.max(1, b.sh), maxW / Math.max(1, b.sw));
      const dw = b.sw * fit;
      const dh = b.sh * fit;
      const dy = 30 - dh + offY + headY * 0.25;

      const rig = avSpec.rig || {};
      const metrics = cutout.metrics || null;
      const span = cutout.shoulderSpan || {
        leftFrac: (rig.shoulderSpanFrac && rig.shoulderSpanFrac[0]) || 0.20,
        rightFrac: (rig.shoulderSpanFrac && rig.shoulderSpanFrac[1]) || 0.80
      };
      const overlap = clamp(Number(rig.shoulderOverlapPx || 14), 8, 22);
      const yFrac = (metrics && typeof metrics.shoulderYFrac === 'number')
        ? metrics.shoulderYFrac
        : (typeof rig.shoulderYFrac === 'number' ? rig.shoulderYFrac : 0.67);
      const neckYFrac = (metrics && typeof metrics.neckYFrac === 'number') ? metrics.neckYFrac : 0.58;

      const baseLx = clamp(-dw * 0.5 + dw * span.leftFrac + overlap * 0.62, -66, -28);
      const baseRx = clamp(-dw * 0.5 + dw * span.rightFrac - overlap * 0.62, 28, 66);
      const baseSy = clamp(dy + dh * yFrac, -82, -38);
      const neckY = clamp(dy + dh * neckYFrac, -118, -76);
      const torsoW = Math.max(72, baseRx - baseLx);

      // Rotate shoulder anchor points by the EXACT same torsoSubTilt used to draw the bust so shoulders never detach!
      const cs = Math.cos(torsoSubTilt);
      const sn = Math.sin(torsoSubTilt);
      const rotPt = (px, py) => ({ x: px * cs - py * sn, y: px * sn + py * cs });
      const ptL = rotPt(baseLx, baseSy);
      const ptR = rotPt(baseRx, baseSy);

      // If legacy v2 pack has arm PNGs and no explicit skin color, opportunistically cache its palette too
      const anchors = {
        lx: ptL.x,
        ly: ptL.y,
        rx: ptR.x,
        ry: ptR.y,
        sy: (ptL.y + ptR.y) * 0.5,
        torsoW,
        neckY,
        dw,
        dh,
        dy,
        sampledPalette: cutout.sampledPalette || null
      };
      return { cutout, d, b, dw, dh, dy, torsoSubTilt, anchors };
    }

    _preparePackUpperBodyAnchors(avSpec, headY, headTilt = 0) {
      const layout = this._computePackUpperBodyLayout(avSpec, headY, headTilt);
      this._packShoulderAnchors = layout.anchors;
    }

    _resolvePoseSheetUrl(avSpec) {
      const poses = avSpec.poses || {};
      const mapOrder = {
        idle: ['idle', 'default'],
        listening: ['thinking', 'idle', 'default'],
        thinking: ['thinking', 'idle', 'default'],
        searching: ['thinking', 'working', 'idle', 'default'],
        reading: ['working', 'thinking', 'idle', 'default'],
        coding: ['working', 'coding', 'idle', 'default'],
        debugging: ['working', 'error', 'idle', 'default'],
        running: ['working', 'happy', 'idle', 'default'],
        speaking: ['happy', 'thinking', 'idle', 'default'],
        waiting: ['waiting', 'thinking', 'idle', 'default'],
        success: ['happy', 'idle', 'default'],
        error: ['error', 'thinking', 'idle', 'default'],
        sleeping: ['sleeping', 'idle', 'default']
      };
      if (this.petTimer > 0 && poses.happy) return poses.happy;
      const candidates = mapOrder[this.state] || ['idle', 'default'];
      for (const k of candidates) {
        if (poses[k]) return poses[k];
      }
      return Object.values(poses)[0] || null;
    }

    _drawPackPoseSheet(ctx, avSpec, headY, headTilt) {
      const t = this.time;
      const url = this._resolvePoseSheetUrl(avSpec);
      if (url && url !== this._poseCrossfade.curUrl) {
        this._poseCrossfade.prevUrl = this._poseCrossfade.curUrl;
        this._poseCrossfade.curUrl = url;
        this._poseCrossfade.alpha = 0;
      }
      if (this._poseCrossfade.alpha < 1) {
        this._poseCrossfade.alpha = Math.min(1, this._poseCrossfade.alpha + 0.14);
      }

      const sc = avSpec.bodyScale || avSpec.headScale || 1.0;
      const offY = avSpec.headOffsetY || 0;
      const ov = (this.customAnim && this.customAnim.spec && this.customAnim.spec.overlay) || {};
      const pointerTilt = this.pointer.active ? clamp((this.pointer.x - this.charX) * 0.00018, -0.05, 0.05) : 0;

      ctx.save();
      ctx.rotate(headTilt * 0.34 + pointerTilt);

      const drawPoseImg = (imgUrl, alpha) => {
        if (!imgUrl || alpha <= 0.01) return false;
        const cutout = this._getCachedImage(imgUrl, true);
        if (!cutout || !cutout.drawable) return false;
        const d = cutout.drawable;
        const b = cutout.bounds || { sx: 0, sy: 0, sw: d.naturalWidth || 512, sh: d.naturalHeight || 640 };
        const targetH = 290 * sc;
        const maxW = 248 * sc;
        const fit = Math.min(targetH / Math.max(1, b.sh), maxW / Math.max(1, b.sw));
        const dw = b.sw * fit;
        const dh = b.sh * fit;
        const dy = 32 - dh + offY + headY * 0.24;
        ctx.save();
        ctx.globalAlpha = alpha;
        ctx.drawImage(d, b.sx, b.sy, b.sw, b.sh, -dw * 0.5, dy, dw, dh);
        ctx.restore();
        return true;
      };

      if (this._poseCrossfade.alpha < 0.99 && this._poseCrossfade.prevUrl) {
        drawPoseImg(this._poseCrossfade.prevUrl, 1 - this._poseCrossfade.alpha);
      }
      const drew = drawPoseImg(this._poseCrossfade.curUrl, this._poseCrossfade.alpha);
      if (!drew) {
        const o = avSpec.outfit || {};
        this._drawHoodieTorso(ctx, o.primaryColor || '#F59E0B', o.accentColor || '#FFFBEB', o.badgeText || '★', o.trimColor || '#FDE68A');
      }

      // Cute overlays (blush, halo, dance sunglasses, sleep bubble)
      ctx.save();
      ctx.translate(0, -164 + headY * 0.5 + offY);
      if (ov.blush || this.petTimer > 0) {
        ctx.fillStyle = 'rgba(244, 114, 182, 0.40)';
        ctx.beginPath();
        ctx.ellipse(-40, 20, 14, 8, 0, 0, Math.PI * 2);
        ctx.ellipse(40, 20, 14, 8, 0, 0, Math.PI * 2);
        ctx.fill();
      }
      if (ov.halo) {
        ctx.strokeStyle = '#FACC15';
        ctx.shadowColor = '#FACC15';
        ctx.shadowBlur = 10;
        ctx.lineWidth = 4.5;
        ctx.beginPath();
        ctx.ellipse(0, -86, 42, 11, 0, 0, Math.PI * 2);
        ctx.stroke();
        ctx.shadowBlur = 0;
      }
      if (ov.sunglasses || this.danceTimer > 0) {
        ctx.fillStyle = '#0F172A';
        ctx.fillRect(-44, -12, 36, 17);
        ctx.fillRect(8, -12, 36, 17);
        ctx.fillRect(-8, -8, 16, 6);
        ctx.fillStyle = '#FFFFFF';
        ctx.fillRect(-38, -8, 7, 4);
        ctx.fillRect(14, -8, 7, 4);
      }
      if (this.state === 'sleeping') {
        this._drawSnotBubble(ctx, 16, 26, t);
      }
      ctx.restore();
      ctx.restore();
    }

    _drawPackUpperBody(ctx, avSpec, headY, headTilt) {
      const t = this.time;
      const layout = this._computePackUpperBodyLayout(avSpec, headY, headTilt);
      const offY = avSpec.headOffsetY || 0;
      const ov = (this.customAnim && this.customAnim.spec && this.customAnim.spec.overlay) || {};

      ctx.save();
      ctx.rotate(layout.torsoSubTilt);

      // Listening headphones sit behind/around head zone (y ≈ -164)
      if (this.state === 'listening') {
        ctx.save();
        ctx.translate(0, -164 + headY * 0.5 + offY);
        this._drawHeadphones(ctx);
        ctx.restore();
      }

      if (layout.cutout && layout.d) {
        const { d, b, dw, dh, dy } = layout;
        // Soft grounded drop shadow behind bust for 2.5D spatial integration
        ctx.save();
        ctx.shadowColor = 'rgba(28, 22, 34, 0.20)';
        ctx.shadowBlur = 12;
        ctx.shadowOffsetY = 4;
        ctx.drawImage(d, b.sx, b.sy, b.sw, b.sh, -dw * 0.5, dy, dw, dh);
        ctx.restore();
        this._packShoulderAnchors = layout.anchors;
      } else {
        this._packShoulderAnchors = null;
        // Gentle fallback while image is still decoding
        const o = avSpec.outfit || {};
        this._drawHoodieTorso(ctx, o.primaryColor || '#4F46E5', o.accentColor || '#EEF2FF', o.badgeText || '★', o.trimColor || '#C7D2FE');
      }

      // Head-anchored state & custom animation overlays (blush, halo, dance sunglasses, sleep bubble)
      ctx.save();
      ctx.translate(0, -164 + headY * 0.5 + offY);
      if (ov.blush || this.petTimer > 0) {
        ctx.fillStyle = 'rgba(244, 114, 182, 0.42)';
        ctx.beginPath();
        ctx.ellipse(-40, 20, 14, 8, 0, 0, Math.PI * 2);
        ctx.ellipse(40, 20, 14, 8, 0, 0, Math.PI * 2);
        ctx.fill();
      }
      if (ov.halo) {
        ctx.strokeStyle = '#FACC15';
        ctx.shadowColor = '#FACC15';
        ctx.shadowBlur = 10;
        ctx.lineWidth = 4.5;
        ctx.beginPath();
        ctx.ellipse(0, -86, 42, 11, 0, 0, Math.PI * 2);
        ctx.stroke();
        ctx.shadowBlur = 0;
      }
      if (ov.sunglasses || this.danceTimer > 0) {
        ctx.fillStyle = '#0F172A';
        ctx.fillRect(-44, -12, 36, 17);
        ctx.fillRect(8, -12, 36, 17);
        ctx.fillRect(-8, -8, 16, 6);
        ctx.fillStyle = '#FFFFFF';
        ctx.fillRect(-38, -8, 7, 4);
        ctx.fillRect(14, -8, 7, 4);
      }
      if (this.state === 'sleeping') {
        this._drawSnotBubble(ctx, 16, 26, t);
      }
      ctx.restore();

      ctx.restore();
    }

    _drawTorsoByCharacter(ctx) {
      const pk = this._getActivePack(this.characterId);
      if (pk && pk.avatar) {
        const o = pk.avatar.outfit || {};
        if (o.style === 'plaid') {
          this._drawPlaidTorso(ctx);
        } else if (o.style === 'robot') {
          this._drawRobotTorso(ctx);
        } else {
          this._drawHoodieTorso(
            ctx,
            o.primaryColor || '#4F46E5',
            o.accentColor || '#EEF2FF',
            o.badgeText || pk.icon || '★',
            o.trimColor || '#C7D2FE'
          );
        }
        return;
      }
      if (this.characterId === 'pixel-bot') {
        this._drawRobotTorso(ctx);
        return;
      }
      if (this.characterId === 'custom') {
        this._drawHoodieTorso(ctx, '#4F46E5', '#EEF2FF', '★', '#C7D2FE');
        return;
      }
      this._drawPlaidTorso(ctx);
    }

    _drawHeadByCharacter(ctx) {
      const pk = this._getActivePack(this.characterId);
      if (pk && pk.avatar) {
        this._drawPackAvatarHead(ctx, pk.avatar);
        return;
      }
      if (this.characterId === 'pixel-bot') {
        this._drawPixelBotHead(ctx);
        return;
      }
      if (this.characterId === 'custom') {
        this._drawCustomAvatarHead(ctx);
        return;
      }
      this._drawLabLeaderHead(ctx);
    }

    _drawPackAvatarHead(ctx, avSpec) {
      const t = this.time;
      const exprs = avSpec.expressions || {};
      const stateKey = (this.state === 'success' || this.petTimer > 0) && exprs.happy
        ? 'happy'
        : (exprs[this.state] ? this.state : 'default');
      const imgUrl = exprs[stateKey] || exprs.default || Object.values(exprs)[0] || null;
      const shape = avSpec.frameShape || 'cutout';
      const cutoutRes = shape === 'cutout' ? this._getCachedImage(imgUrl, true) : null;
      const img = shape === 'cutout' ? (cutoutRes && cutoutRes.drawable) : this._getCachedImage(imgUrl);

      const sc = avSpec.headScale || 1.0;
      const offY = avSpec.headOffsetY || 0;
      const ov = (this.customAnim && this.customAnim.spec && this.customAnim.spec.overlay) || {};

      ctx.save();
      ctx.translate(0, offY);
      ctx.scale(sc, sc);

      if (this.state === 'listening') {
        this._drawHeadphones(ctx);
      }

      const r = 76;
      if (shape === 'cutout' && img) {
        const b = (cutoutRes && cutoutRes.bounds) || {
          sx: 0,
          sy: 0,
          sw: img.naturalWidth || img.width || 180,
          sh: img.naturalHeight || img.height || 180
        };
        const fit = Math.min(186 / Math.max(1, b.sw), 186 / Math.max(1, b.sh));
        const dw = b.sw * fit;
        const dh = b.sh * fit;
        ctx.drawImage(img, b.sx, b.sy, b.sw, b.sh, -dw * 0.5, -dh * 0.5 - 6, dw, dh);
      } else {
        ctx.save();
        if (shape === 'squircle') {
          roundRectPath(ctx, -r, -r, r * 2, r * 2, 34);
        } else {
          ctx.beginPath();
          ctx.arc(0, 0, r, 0, Math.PI * 2);
        }
        ctx.clip();
        if (img) {
          const iw = img.naturalWidth || img.width || 160;
          const ih = img.naturalHeight || img.height || 160;
          const fit = Math.max((r * 2) / iw, (r * 2) / ih);
          ctx.drawImage(img, -(iw * fit) * 0.5, -(ih * fit) * 0.5, iw * fit, ih * fit);
        } else {
          ctx.fillStyle = '#E0E7FF';
          ctx.fillRect(-r, -r, r * 2, r * 2);
        }
        ctx.restore();
        ctx.strokeStyle = INK;
        ctx.lineWidth = 4.6;
        if (shape === 'squircle') {
          roundRectPath(ctx, -r, -r, r * 2, r * 2, 34);
        } else {
          ctx.beginPath();
          ctx.arc(0, 0, r, 0, Math.PI * 2);
        }
        ctx.stroke();
      }

      if (ov.blush || this.petTimer > 0) {
        ctx.fillStyle = 'rgba(244, 114, 182, 0.42)';
        ctx.beginPath();
        ctx.ellipse(-42, 22, 14, 8, 0, 0, Math.PI * 2);
        ctx.ellipse(42, 22, 14, 8, 0, 0, Math.PI * 2);
        ctx.fill();
      }
      if (ov.halo) {
        ctx.strokeStyle = '#FACC15';
        ctx.shadowColor = '#FACC15';
        ctx.shadowBlur = 10;
        ctx.lineWidth = 4.5;
        ctx.beginPath();
        ctx.ellipse(0, -86, 42, 11, 0, 0, Math.PI * 2);
        ctx.stroke();
        ctx.shadowBlur = 0;
      }
      if (ov.sunglasses || this.danceTimer > 0) {
        ctx.fillStyle = '#0F172A';
        ctx.fillRect(-46, -12, 38, 18);
        ctx.fillRect(8, -12, 38, 18);
        ctx.fillRect(-8, -8, 16, 6);
        ctx.fillStyle = '#FFFFFF';
        ctx.fillRect(-40, -8, 8, 5);
        ctx.fillRect(14, -8, 8, 5);
      }
      if (this.state === 'sleeping') {
        this._drawSnotBubble(ctx, 16, 26, t);
      }
      ctx.restore();
    }

    _drawHoodieTorso(ctx, primaryCol, accentCol, badgeText, trimCol) {
      ctx.save();
      ctx.beginPath();
      ctx.moveTo(-76, 18);
      ctx.quadraticCurveTo(-80, -56, -54, -84);
      ctx.quadraticCurveTo(-24, -98, 0, -98);
      ctx.quadraticCurveTo(24, -98, 54, -84);
      ctx.quadraticCurveTo(80, -56, 76, 18);
      ctx.closePath();
      ctx.fillStyle = primaryCol;
      ctx.fill();
      ctx.strokeStyle = INK;
      ctx.lineWidth = 4.4;
      ctx.lineJoin = 'round';
      ctx.stroke();

      // Hoodie collar rim
      ctx.fillStyle = trimCol;
      ctx.beginPath();
      ctx.ellipse(0, -86, 30, 13, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.lineWidth = 3.2;
      ctx.stroke();

      // Hoodie drawstrings
      ctx.strokeStyle = accentCol;
      ctx.lineWidth = 3.6;
      ctx.lineCap = 'round';
      ctx.beginPath();
      ctx.moveTo(-12, -76);
      ctx.lineTo(-14, -44);
      ctx.moveTo(12, -76);
      ctx.lineTo(14, -44);
      ctx.stroke();

      // Cute center pocket + chest emblem
      ctx.fillStyle = 'rgba(0,0,0,0.12)';
      roundRectPath(ctx, -40, -24, 80, 36, 12);
      ctx.fill();
      ctx.strokeStyle = INK;
      ctx.lineWidth = 2.6;
      ctx.stroke();

      ctx.fillStyle = accentCol;
      ctx.font = '900 14px "Comic Sans MS", "Microsoft YaHei", sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText(badgeText, 0, -48);
      ctx.restore();
    }

    _drawRobotTorso(ctx) {
      ctx.save();
      ctx.fillStyle = '#0D9488';
      ctx.strokeStyle = INK;
      ctx.lineWidth = 4.4;
      roundRectPath(ctx, -70, -94, 140, 112, 24);
      ctx.fill();
      ctx.stroke();

      // Metallic chest panel
      ctx.fillStyle = '#0F172A';
      roundRectPath(ctx, -46, -74, 92, 64, 12);
      ctx.fill();
      ctx.lineWidth = 3;
      ctx.stroke();

      // Animated equalizer LED bars reacting to state!
      const barColors = this.state === 'error'
        ? ['#EF4444', '#F97316', '#EF4444', '#F97316', '#EF4444']
        : ['#22D3EE', '#38BDF8', '#A855F7', '#34D399', '#FACC15'];
      const speed = this.state === 'coding' || this.danceTimer > 0 ? 15 : this.state === 'sleeping' ? 2 : 7;
      for (let i = 0; i < 5; i++) {
        const h = this.state === 'sleeping'
          ? 6
          : 12 + Math.abs(Math.sin(this.time * speed + i * 1.1)) * 32;
        ctx.fillStyle = barColors[i];
        roundRectPath(ctx, -34 + i * 15, -20 - h, 10, h, 3);
        ctx.fill();
      }
      ctx.restore();
    }

    _drawPixelBotHead(ctx) {
      const t = this.time;
      ctx.save();

      // Bouncy glowing antenna on top!
      const antSway = Math.sin(t * 7) * 6;
      const ledCol = this.state === 'error' ? '#EF4444'
        : this.state === 'waiting' ? '#F59E0B'
        : this.state === 'success' ? '#22C55E'
        : this.state === 'coding' ? '#38BDF8'
        : this.state === 'thinking' ? '#A855F7'
        : '#FACC15';
      ctx.strokeStyle = INK;
      ctx.lineWidth = 4;
      ctx.beginPath();
      ctx.moveTo(0, -64);
      ctx.quadraticCurveTo(antSway * 0.5, -86, antSway, -96);
      ctx.stroke();
      if (this.state === 'waiting') {
        const ringP = (t * 1.4) % 1;
        ctx.strokeStyle = `rgba(245, 158, 11, ${(1 - ringP) * 0.78})`;
        ctx.lineWidth = 2.6;
        ctx.beginPath();
        ctx.arc(antSway, -98, 11 + ringP * 18, 0, Math.PI * 2);
        ctx.stroke();
      }
      ctx.fillStyle = ledCol;
      ctx.shadowColor = ledCol;
      ctx.shadowBlur = 12;
      ctx.beginPath();
      ctx.arc(antSway, -98, 9, 0, Math.PI * 2);
      ctx.fill();
      ctx.shadowBlur = 0;
      ctx.lineWidth = 2.8;
      ctx.stroke();

      // Retro rounded-square CRT chassis
      ctx.fillStyle = '#E2E8F0';
      ctx.strokeStyle = INK;
      ctx.lineWidth = 4.4;
      roundRectPath(ctx, -78, -64, 156, 134, 26);
      ctx.fill();
      ctx.stroke();

      // Side ear bolts / headphones
      for (const dir of [-1, 1]) {
        ctx.fillStyle = this.state === 'listening' ? '#10B981' : '#0D9488';
        roundRectPath(ctx, dir > 0 ? 74 : -90, -14, 16, 36, 7);
        ctx.fill();
        ctx.stroke();
      }

      // Dark glossy CRT visor screen
      ctx.fillStyle = '#0F172A';
      roundRectPath(ctx, -60, -44, 120, 94, 16);
      ctx.fill();
      ctx.lineWidth = 3.2;
      ctx.stroke();

      // Pixel-LED Face inside visor!
      ctx.save();
      roundRectPath(ctx, -58, -42, 116, 90, 14);
      ctx.clip();

      const glowCol = this.state === 'error' ? '#F87171'
        : this.state === 'waiting' ? '#FBBF24'
        : this.state === 'success' ? '#4ADE80'
        : this.state === 'thinking' ? '#C084FC'
        : '#38BDF8';
      ctx.fillStyle = glowCol;
      ctx.strokeStyle = glowCol;
      ctx.shadowColor = glowCol;
      ctx.shadowBlur = 10;

      const isBlink = this.blinkProgress > 0.35 && this.state !== 'error' && this.state !== 'sleeping';
      if (this.danceTimer > 0) {
        // Pixel Deal-With-It sunglasses!
        ctx.fillStyle = '#FACC15';
        ctx.fillRect(-46, -16, 36, 18);
        ctx.fillRect(10, -16, 36, 18);
        ctx.fillRect(-10, -12, 20, 6);
        ctx.fillStyle = '#FFFFFF';
        ctx.fillRect(-40, -12, 8, 5);
        ctx.fillRect(16, -12, 8, 5);
      } else if (this.petTimer > 0 || this.ramenTimer > 0) {
        ctx.lineWidth = 5;
        ctx.lineCap = 'round';
        for (const ex of [-24, 24]) {
          ctx.beginPath();
          ctx.arc(ex, -2, 12, 1.15 * Math.PI, 1.85 * Math.PI);
          ctx.stroke();
        }
      } else if (this.state === 'sleeping' || isBlink) {
        ctx.fillRect(-38, -6, 26, 5);
        ctx.fillRect(12, -6, 26, 5);
      } else if (this.state === 'error') {
        ctx.lineWidth = 5;
        for (const ex of [-24, 24]) {
          ctx.beginPath();
          ctx.moveTo(ex - 10, -16);
          ctx.lineTo(ex + 10, 4);
          ctx.moveTo(ex + 10, -16);
          ctx.lineTo(ex - 10, 4);
          ctx.stroke();
        }
      } else if (this.state === 'waiting') {
        const wp = 0.72 + 0.28 * Math.sin(t * 7);
        ctx.save();
        ctx.globalAlpha = wp;
        ctx.font = '900 30px Consolas, monospace';
        ctx.textAlign = 'center';
        ctx.fillText('[ ? ]', 0, 7);
        ctx.restore();
      } else if (this.state === 'success') {
        ctx.font = '900 28px Consolas, monospace';
        ctx.textAlign = 'center';
        ctx.fillText('★   ★', 0, 6);
      } else {
        const gx = this.gaze.x * 6;
        const gy = this.gaze.y * 4;
        roundRectPath(ctx, -34 + gx, -20 + gy, 20, 26, 6);
        ctx.fill();
        roundRectPath(ctx, 14 + gx, -20 + gy, 20, 26, 6);
        ctx.fill();
      }

      // LED Mouth / Waveform
      ctx.lineWidth = 4;
      ctx.beginPath();
      if (this.state === 'speaking') {
        for (let x = -28; x <= 28; x += 4) {
          const y = 26 + Math.sin(t * 22 + x * 0.4) * 6;
          if (x === -28) ctx.moveTo(x, y);
          else ctx.lineTo(x, y);
        }
      } else if (this.state === 'error') {
        ctx.moveTo(-20, 32);
        ctx.lineTo(-10, 22);
        ctx.lineTo(0, 32);
        ctx.lineTo(10, 22);
        ctx.lineTo(20, 32);
      } else {
        ctx.arc(0, 18, 14, 0.18 * Math.PI, 0.82 * Math.PI);
      }
      ctx.stroke();

      // Reading laser scan line or coding matrix rain on CRT!
      if (this.state === 'reading') {
        const sy = -40 + ((t * 80) % 88);
        ctx.fillStyle = 'rgba(56, 189, 248, 0.65)';
        ctx.fillRect(-58, sy, 116, 4);
      } else if (this.state === 'coding') {
        ctx.fillStyle = 'rgba(52, 211, 153, 0.5)';
        for (let c = 0; c < 8; c++) {
          const cy = -44 + ((t * 70 + c * 19) % 94);
          ctx.fillRect(-52 + c * 14, cy, 4, 10);
        }
      }
      ctx.restore();
      ctx.restore();
    }

    _drawCustomAvatarHead(ctx) {
      const t = this.time;
      ctx.save();

      if (this.state === 'listening') {
        this._drawHeadphones(ctx);
      }

      // Crisp comic medallion frame around user's custom uploaded portrait!
      const r = 74;
      ctx.save();
      ctx.beginPath();
      ctx.arc(0, 0, r, 0, Math.PI * 2);
      ctx.clip();
      if (this.customAvatarReady && this.customAvatarImg) {
        const img = this.customAvatarImg;
        const iw = img.naturalWidth || img.width || 160;
        const ih = img.naturalHeight || img.height || 160;
        const sc = Math.max((r * 2) / iw, (r * 2) / ih);
        const dw = iw * sc;
        const dh = ih * sc;
        ctx.drawImage(img, -dw * 0.5, -dh * 0.5, dw, dh);
      } else {
        ctx.fillStyle = '#E0E7FF';
        ctx.fillRect(-r, -r, r * 2, r * 2);
        ctx.fillStyle = '#4F46E5';
        ctx.font = '900 42px sans-serif';
        ctx.textAlign = 'center';
        ctx.textBaseline = 'middle';
        ctx.fillText('🙂', 0, 4);
      }

      // Subtle state-reactive tint & scanlines over custom portrait
      if (this.state === 'reading') {
        const sy = -r + ((t * 110) % (r * 2));
        ctx.fillStyle = 'rgba(56, 189, 248, 0.45)';
        ctx.fillRect(-r, sy, r * 2, 5);
      } else if (this.state === 'error') {
        ctx.fillStyle = 'rgba(239, 68, 68, 0.22)';
        ctx.fillRect(-r, -r, r * 2, r * 2);
      } else if (this.state === 'waiting') {
        const wp = 0.08 + 0.08 * Math.sin(t * 5.2);
        ctx.fillStyle = `rgba(245, 158, 11, ${wp})`;
        ctx.fillRect(-r, -r, r * 2, r * 2);
      }
      ctx.restore();

      // Thick comic ink ring + inner shine (warm pulsing amber ring in waiting!)
      if (this.state === 'waiting') {
        const wp = 0.5 + 0.5 * Math.sin(t * 5.2);
        ctx.strokeStyle = `rgba(245, 158, 11, ${0.45 + wp * 0.45})`;
        ctx.lineWidth = 7.5 + wp * 3.0;
        ctx.beginPath();
        ctx.arc(0, 0, r + 4, 0, Math.PI * 2);
        ctx.stroke();
      }
      ctx.strokeStyle = INK;
      ctx.lineWidth = 4.8;
      ctx.beginPath();
      ctx.arc(0, 0, r, 0, Math.PI * 2);
      ctx.stroke();

      // Deal-With-It sunglasses when dancing!
      if (this.danceTimer > 0) {
        ctx.fillStyle = '#0F172A';
        ctx.fillRect(-46, -12, 38, 18);
        ctx.fillRect(8, -12, 38, 18);
        ctx.fillRect(-8, -8, 16, 6);
        ctx.fillStyle = '#FFFFFF';
        ctx.fillRect(-40, -8, 8, 5);
        ctx.fillRect(14, -8, 8, 5);
      }

      if (this.state === 'sleeping') {
        this._drawSnotBubble(ctx, 16, 26, t);
      }
      ctx.restore();
    }

    _drawSnotBubble(ctx, nx, ny, t) {
      const bubbleR = 13 + Math.sin(t * 1.8) * 6;
      ctx.save();
      ctx.translate(nx, ny);
      ctx.fillStyle = 'rgba(186, 230, 253, 0.72)';
      ctx.strokeStyle = '#38BDF8';
      ctx.lineWidth = 2.4;
      ctx.beginPath();
      ctx.arc(bubbleR * 0.55, bubbleR * 0.35, bubbleR, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = 'rgba(255,255,255,0.88)';
      ctx.beginPath();
      ctx.ellipse(bubbleR * 0.25, bubbleR * 0.05, bubbleR * 0.28, bubbleR * 0.16, -0.5, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    }

    _drawCharacterForegroundArms(ctx, rig) {
      const activePk = this._getActivePack(this.characterId);
      const avSpec = activePk && activePk.avatar ? activePk.avatar : null;
      const skipArms = Boolean(
        avSpec && (
          avSpec.armsBaked === true
          || avSpec.rigMode === 'pose_sheet'
          || this._shouldDrawArmsBehind(avSpec)
        )
      );
      if (!skipArms) {
        const { cx, bodyY, bodyTilt, headY, headTilt, scaleX, scaleY } = rig;
        ctx.save();
        ctx.translate(cx, 408 + bodyY);
        ctx.rotate(bodyTilt);
        ctx.scale(scaleX, scaleY);
        this._drawCharacterArms(ctx, headY, headTilt, cx);
        ctx.restore();
      }

      // Draw animated kicking leg in world space so the sneaker lands with pixel accuracy on GPU chassis!
      this._drawKickingLegIfActive(ctx, rig);
    }

    _drawPlaidTorso(ctx) {
      ctx.save();

      // Main torso silhouette (broad chibi shoulders sloping neatly to desk)
      ctx.beginPath();
      ctx.moveTo(-76, 18);
      ctx.quadraticCurveTo(-80, -56, -54, -84);
      ctx.quadraticCurveTo(-24, -98, 0, -98);
      ctx.quadraticCurveTo(24, -98, 54, -84);
      ctx.quadraticCurveTo(80, -56, 76, 18);
      ctx.closePath();

      // Fill with custom blue plaid pattern!
      ctx.save();
      ctx.clip();
      ctx.rotate(0.14);
      ctx.fillStyle = this.plaidPattern;
      ctx.fillRect(-130, -130, 260, 200);
      // Subtle bottom shading
      const shade = ctx.createLinearGradient(0, -100, 0, 20);
      shade.addColorStop(0, 'rgba(255,255,255,0.08)');
      shade.addColorStop(1, 'rgba(15, 23, 42, 0.22)');
      ctx.fillStyle = shade;
      ctx.fillRect(-130, -130, 260, 200);
      ctx.restore();

      ctx.strokeStyle = INK;
      ctx.lineWidth = 4.4;
      ctx.lineJoin = 'round';
      ctx.stroke();

      // Neck skin triangle
      ctx.fillStyle = SKIN;
      ctx.beginPath();
      ctx.moveTo(-18, -96);
      ctx.lineTo(18, -96);
      ctx.lineTo(0, -68);
      ctx.closePath();
      ctx.fill();
      ctx.lineWidth = 3.2;
      ctx.stroke();

      // Center shirt button placket line
      ctx.strokeStyle = INK;
      ctx.lineWidth = 3.5;
      ctx.beginPath();
      ctx.moveTo(0, -68);
      ctx.lineTo(0, 18);
      ctx.stroke();

      // Tiny shirt buttons
      ctx.fillStyle = '#E2E8F0';
      for (const by of [-44, -18]) {
        ctx.beginPath();
        ctx.arc(0, by, 3.2, 0, Math.PI * 2);
        ctx.fill();
        ctx.lineWidth = 2;
        ctx.stroke();
      }

      // Iconic pointed plaid shirt collars (left & right, faithful to reference.jpg!)
      const drawCollar = (dir) => {
        ctx.beginPath();
        ctx.moveTo(dir * 2, -68);
        ctx.lineTo(dir * 24, -97);
        ctx.lineTo(dir * 38, -82);
        ctx.lineTo(dir * 22, -60);
        ctx.closePath();
        ctx.save();
        ctx.clip();
        ctx.fillStyle = this.plaidPattern;
        ctx.fillRect(-50, -110, 100, 70);
        ctx.restore();
        ctx.strokeStyle = INK;
        ctx.lineWidth = 3.6;
        ctx.lineJoin = 'round';
        ctx.stroke();
      };
      drawCollar(-1);
      drawCollar(1);

      // Cute Lab ID Badge clipped to chest!
      ctx.save();
      ctx.translate(34, -44);
      ctx.rotate(0.08);
      ctx.fillStyle = '#FFFFFF';
      ctx.strokeStyle = INK;
      ctx.lineWidth = 2.4;
      roundRectPath(ctx, -14, -10, 28, 22, 4);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = '#EF4444';
      ctx.fillRect(-12, -8, 24, 6);
      ctx.fillStyle = '#1E293B';
      ctx.fillRect(-9, 2, 18, 2.5);
      ctx.fillRect(-9, 7, 12, 2.5);
      ctx.restore();

      ctx.restore();
    }

    _drawLabLeaderHead(ctx) {
      const t = this.time;
      ctx.save();

      // Use pixel-faithful transparent cutout from reference.jpg for 100% likeness!
      if (this.headReady && this.headImg && this.headMeta) {
        const meta = this.headMeta;
        const headW = 182;
        const headH = Math.round((headW * meta.h) / meta.w);
        const hx0 = -headW * 0.5;
        const hy0 = -104;

        // Playful electric hair spikes popping above his original hair in error / poke!
        if (this.state === 'error' || this.pokeTimer > 0) {
          ctx.save();
          ctx.strokeStyle = '#1C1C1F';
          ctx.lineWidth = 4.5;
          ctx.lineCap = 'round';
          for (let i = -2; i <= 2; i++) {
            const wig = Math.sin(t * 28 + i * 2) * 5;
            ctx.beginPath();
            ctx.moveTo(i * 20, hy0 + 18);
            ctx.quadraticCurveTo(i * 24 + wig, hy0 - 6, i * 28 - wig, hy0 - 16 - Math.abs(i % 2) * 8);
            ctx.stroke();
          }
          ctx.restore();
        }

        // Optional green lab headphones behind/over ears in listening mode
        if (this.state === 'listening') {
          this._drawHeadphones(ctx);
        }

        // 1. Draw the EXACT original reference.jpg head!
        ctx.drawImage(this.headImg, hx0, hy0, headW, headH);

        // Compute exact feature rectangles in head-local coordinates
        const lLens = {
          x: hx0 + meta.leftLens[0] * headW,
          y: hy0 + meta.leftLens[1] * headH,
          w: meta.leftLens[2] * headW,
          h: meta.leftLens[3] * headH
        };
        const rLens = {
          x: hx0 + meta.rightLens[0] * headW,
          y: hy0 + meta.rightLens[1] * headH,
          w: meta.rightLens[2] * headW,
          h: meta.rightLens[3] * headH
        };
        const lips = {
          x: hx0 + meta.lips[0] * headW,
          y: hy0 + meta.lips[1] * headH,
          w: meta.lips[2] * headW,
          h: meta.lips[3] * headH
        };
        const noseX = hx0 + meta.noseTip[0] * headW;
        const noseY = hy0 + meta.noseTip[1] * headH;

        // 2. Mood face overlays (dread lines in error, rosy blush in success/coffee)
        if (this.state === 'error') {
          ctx.save();
          const dread = ctx.createLinearGradient(0, hy0 + 42, 0, hy0 + 102);
          dread.addColorStop(0, 'rgba(67, 56, 202, 0.36)');
          dread.addColorStop(1, 'rgba(67, 56, 202, 0)');
          ctx.fillStyle = dread;
          roundRectPath(ctx, -50, hy0 + 44, 100, 56, 18);
          ctx.fill();

          ctx.strokeStyle = 'rgba(49, 46, 129, 0.55)';
          ctx.lineWidth = 2;
          for (let lx = -38; lx <= 38; lx += 11) {
            ctx.beginPath();
            ctx.moveTo(lx, hy0 + 46);
            ctx.lineTo(lx, hy0 + 72 + (Math.abs(lx) % 10));
            ctx.stroke();
          }
          ctx.restore();
        } else if (this.state === 'success' || this.coffeeSipTimer > 0 || this.ramenTimer > 0 || this.petTimer > 0) {
          ctx.save();
          ctx.fillStyle = this.petTimer > 0 ? 'rgba(244, 114, 182, 0.42)' : 'rgba(255, 118, 118, 0.28)';
          ctx.beginPath();
          ctx.ellipse(-44, noseY + 8, 16, 10, 0, 0, Math.PI * 2);
          ctx.ellipse(44, noseY + 8, 16, 10, 0, 0, Math.PI * 2);
          ctx.fill();
          ctx.restore();
        }

        // 3. Dynamic Lens / Eye Overlays (strictly inset inside the original black glasses frames!)
        const isBlinking = this.blinkProgress > 0.35 && this.state !== 'error' && this.state !== 'sleeping';
        const drawLensOverlay = (lens, dir) => {
          const pad = 3.2;
          const ix = lens.x + pad;
          const iy = lens.y + pad;
          const iw = lens.w - pad * 2;
          const ih = lens.h - pad * 2;
          const cx = ix + iw * 0.5;
          const cy = iy + ih * 0.5;

          ctx.save();
          roundRectPath(ctx, ix, iy, iw, ih, 5);
          ctx.clip();

          if (this.petTimer > 0 || this.ramenTimer > 0) {
            // Blissful happy ^ ^ closed eyes!
            ctx.fillStyle = SKIN;
            ctx.fillRect(ix - 2, iy - 2, iw + 4, ih + 4);
            ctx.strokeStyle = INK;
            ctx.lineWidth = 3.4;
            ctx.lineCap = 'round';
            ctx.beginPath();
            ctx.arc(cx, cy + 5, 10, 1.15 * Math.PI, 1.85 * Math.PI);
            ctx.stroke();
          } else if (this.state === 'sleeping' || isBlinking) {
            // Smoothly close eyelids using exact sampled skin color
            ctx.fillStyle = SKIN;
            ctx.fillRect(ix - 2, iy - 2, iw + 4, ih + 4);
            ctx.strokeStyle = INK;
            ctx.lineWidth = 3.2;
            ctx.lineCap = 'round';
            ctx.beginPath();
            ctx.arc(cx, cy - 2, 11, 0.16 * Math.PI, 0.84 * Math.PI);
            ctx.stroke();
          } else if (this.state === 'success') {
            ctx.fillStyle = SKIN;
            ctx.fillRect(ix - 2, iy - 2, iw + 4, ih + 4);
            ctx.fillStyle = '#F59E0B';
            ctx.strokeStyle = INK;
            ctx.lineWidth = 2;
            const rOuter = 11 + Math.sin(t * 14) * 1.5;
            const rInner = 4.6;
            ctx.beginPath();
            for (let i = 0; i < 10; i++) {
              const a = (i * Math.PI) / 5 - Math.PI / 2;
              const r = i % 2 === 0 ? rOuter : rInner;
              const px = cx + Math.cos(a) * r;
              const py = cy + Math.sin(a) * r;
              if (i === 0) ctx.moveTo(px, py);
              else ctx.lineTo(px, py);
            }
            ctx.closePath();
            ctx.fill();
            ctx.stroke();
          } else if (this.state === 'error' || this.pokeTimer > 0.15) {
            // Shocked O_O cartoon eyes inside the original glasses!
            ctx.fillStyle = '#FFFFFF';
            ctx.fillRect(ix - 2, iy - 2, iw + 4, ih + 4);
            ctx.fillStyle = INK;
            ctx.beginPath();
            ctx.arc(cx + Math.sin(t * 50) * 1.8, cy + Math.cos(t * 45) * 1.5, 4.2, 0, Math.PI * 2);
            ctx.fill();
          }

          // Waiting mode: warm golden expectant sparkle inside glasses lenses!
          if (this.state === 'waiting') {
            const wp = 0.55 + 0.45 * Math.sin(t * 6.5 + dir);
            ctx.fillStyle = `rgba(251, 191, 36, ${0.12 + wp * 0.1})`;
            ctx.fillRect(ix, iy, iw, ih);
            ctx.fillStyle = `rgba(255, 251, 235, ${0.7 + wp * 0.3})`;
            const sx = cx + dir * 6;
            const sy = cy - 4;
            const sr = 4.2 + wp * 2.2;
            ctx.beginPath();
            ctx.moveTo(sx, sy - sr);
            ctx.lineTo(sx + sr * 0.32, sy - sr * 0.32);
            ctx.lineTo(sx + sr, sy);
            ctx.lineTo(sx + sr * 0.32, sy + sr * 0.32);
            ctx.lineTo(sx, sy + sr);
            ctx.lineTo(sx - sr * 0.32, sy + sr * 0.32);
            ctx.lineTo(sx - sr, sy);
            ctx.lineTo(sx - sr * 0.32, sy - sr * 0.32);
            ctx.closePath();
            ctx.fill();
          }

          // Reading mode: sleek cyan document scanner beam sweeping lenses!
          if (this.state === 'reading') {
            const scanY = iy + ((t * 36) % ih);
            ctx.fillStyle = 'rgba(14, 165, 233, 0.16)';
            ctx.fillRect(ix, iy, iw, ih);
            ctx.fillStyle = 'rgba(56, 189, 248, 0.85)';
            ctx.fillRect(ix, scanY, iw, 2.5);
          }

          // Coding mode: translucent cascading Matrix code reflections (keeps his real eyes visible underneath!)
          if (this.state === 'coding') {
            ctx.fillStyle = 'rgba(16, 185, 129, 0.16)';
            ctx.fillRect(ix, iy, iw, ih);
            ctx.fillStyle = 'rgba(52, 211, 153, 0.78)';
            for (let c = 0; c < 5; c++) {
              const cyBar = ((t * 42 + c * 13) % (ih + 10)) - 6;
              ctx.fillRect(ix + 3 + c * 8, iy + cyBar, 2.8, 6.5);
            }
          }

          // Anime blinding white glasses glare flash (thinking / debugging / coding burst)
          if (this.glassesGlare > 0.05) {
            ctx.fillStyle = `rgba(255, 255, 255, ${Math.min(0.92, this.glassesGlare)})`;
            ctx.fillRect(ix, iy, iw, ih);
            ctx.fillStyle = 'rgba(186, 230, 253, 0.72)';
            ctx.beginPath();
            ctx.moveTo(ix + 10, iy);
            ctx.lineTo(ix + 24, iy);
            ctx.lineTo(ix + 12, iy + ih);
            ctx.lineTo(ix - 2, iy + ih);
            ctx.closePath();
            ctx.fill();
          }

          ctx.restore();
        };

        drawLensOverlay(lLens, -1);
        drawLensOverlay(rLens, 1);

        // Deal-With-It pixel sunglasses during Disco Dance party!
        if (this.danceTimer > 0) {
          ctx.save();
          ctx.fillStyle = '#0F172A';
          ctx.fillRect(lLens.x - 3, lLens.y, lLens.w + 6, lLens.h + 2);
          ctx.fillRect(rLens.x - 3, rLens.y, rLens.w + 6, rLens.h + 2);
          ctx.fillRect(lLens.x + lLens.w, lLens.y + 4, rLens.x - (lLens.x + lLens.w), 7);
          // Classic white pixel sheen stripes
          ctx.fillStyle = '#FFFFFF';
          for (const L of [lLens, rLens]) {
            ctx.fillRect(L.x + 6, L.y + 5, 6, 4);
            ctx.fillRect(L.x + 12, L.y + 9, 6, 4);
            ctx.fillRect(L.x + 18, L.y + 13, 6, 4);
          }
          ctx.restore();
        }

        // 4. Mouth Overlay (ONLY when actively talking / screaming / grinning / snoring; otherwise keep 100% original lips!)
        const mx = lips.x + lips.w * 0.5;
        const my = lips.y + lips.h * 0.48;
        const needsCustomMouth =
          this.state === 'speaking' ||
          this.state === 'error' ||
          this.state === 'success' ||
          this.state === 'sleeping' ||
          this.state === 'coding' ||
          this.ramenTimer > 0 ||
          this.stretchTimer > 0 ||
          this.danceTimer > 0 ||
          this.pokeTimer > 0.2;

        if (needsCustomMouth) {
          ctx.save();
          // Cover original lips cleanly with exact sampled skin color
          ctx.fillStyle = SKIN;
          roundRectPath(ctx, lips.x - 6, lips.y - 3, lips.w + 12, lips.h + 7, 8);
          ctx.fill();

          if (this.ramenTimer > 0) {
            // Slurping 'o' mouth!
            ctx.fillStyle = '#881337';
            ctx.strokeStyle = '#F97865';
            ctx.lineWidth = 4;
            const r = 6 + Math.abs(Math.sin(t * 14)) * 3.5;
            ctx.beginPath();
            ctx.arc(mx, my + 2, r, 0, Math.PI * 2);
            ctx.fill();
            ctx.stroke();
            ctx.strokeStyle = INK;
            ctx.lineWidth = 2;
            ctx.stroke();
          } else if (this.stretchTimer > 0) {
            // Big relaxing yawn oval!
            ctx.fillStyle = '#7F1D1D';
            ctx.strokeStyle = '#F97865';
            ctx.lineWidth = 4;
            ctx.beginPath();
            ctx.ellipse(mx, my + 3, 12, 13, 0, 0, Math.PI * 2);
            ctx.fill();
            ctx.stroke();
            ctx.strokeStyle = INK;
            ctx.lineWidth = 2.2;
            ctx.stroke();
          } else if (this.danceTimer > 0) {
            // Smug cool disco grin!
            ctx.fillStyle = '#FFFFFF';
            ctx.strokeStyle = INK;
            ctx.lineWidth = 2.8;
            ctx.beginPath();
            ctx.moveTo(mx - 18, my - 2);
            ctx.quadraticCurveTo(mx, my + 16, mx + 18, my - 2);
            ctx.closePath();
            ctx.fill();
            ctx.stroke();
          } else if (this.state === 'error' || this.pokeTimer > 0.2) {
            ctx.fillStyle = '#7F1D1D';
            ctx.strokeStyle = '#F97865';
            ctx.lineWidth = 4.2;
            const openH = 12 + Math.sin(t * 30) * 2.5;
            ctx.beginPath();
            ctx.ellipse(mx, my + 2, 13, openH, 0, 0, Math.PI * 2);
            ctx.fill();
            ctx.stroke();
            ctx.strokeStyle = INK;
            ctx.lineWidth = 2.4;
            ctx.stroke();
            ctx.fillStyle = '#FB7185';
            ctx.beginPath();
            ctx.ellipse(mx, my + 9, 7, 4, 0, 0, Math.PI * 2);
            ctx.fill();
          } else if (this.state === 'success') {
            ctx.fillStyle = '#FFFFFF';
            ctx.strokeStyle = INK;
            ctx.lineWidth = 2.8;
            ctx.beginPath();
            ctx.moveTo(mx - 19, my - 3);
            ctx.quadraticCurveTo(mx, my + 20, mx + 19, my - 3);
            ctx.closePath();
            ctx.fill();
            ctx.stroke();
            ctx.strokeStyle = '#F97865';
            ctx.lineWidth = 3;
            ctx.beginPath();
            ctx.moveTo(mx - 15, my + 2);
            ctx.quadraticCurveTo(mx, my + 17, mx + 15, my + 2);
            ctx.stroke();
          } else if (this.state === 'sleeping') {
            ctx.fillStyle = '#7F1D1D';
            ctx.strokeStyle = '#F97865';
            ctx.lineWidth = 3.5;
            const r = 5.5 + Math.sin(t * 1.8) * 1.8;
            ctx.beginPath();
            ctx.arc(mx, my + 1, r, 0, Math.PI * 2);
            ctx.fill();
            ctx.stroke();
            ctx.strokeStyle = INK;
            ctx.lineWidth = 2;
            ctx.stroke();
          } else if (this.state === 'speaking') {
            const open = 2.5 + Math.abs(Math.sin(t * 14)) * 8.5;
            ctx.fillStyle = '#881337';
            ctx.strokeStyle = '#F97865';
            ctx.lineWidth = 4;
            ctx.beginPath();
            ctx.ellipse(mx, my + 1, 13, open, 0, 0, Math.PI * 2);
            ctx.fill();
            ctx.stroke();
            ctx.strokeStyle = INK;
            ctx.lineWidth = 2.2;
            ctx.stroke();
          } else if (this.state === 'coding') {
            ctx.fillStyle = '#FFFFFF';
            ctx.strokeStyle = INK;
            ctx.lineWidth = 2.6;
            roundRectPath(ctx, mx - 16, my - 5, 32, 11, 5);
            ctx.fill();
            ctx.stroke();
            ctx.lineWidth = 1.8;
            ctx.beginPath();
            ctx.moveTo(mx - 16, my + 0.5);
            ctx.lineTo(mx + 16, my + 0.5);
            ctx.moveTo(mx - 5, my - 5);
            ctx.lineTo(mx - 5, my + 6);
            ctx.moveTo(mx + 5, my - 5);
            ctx.lineTo(mx + 5, my + 6);
            ctx.stroke();
          }
          ctx.restore();
        }

        // 5. Giant Sleeping Snot Bubble right at nose!
        if (this.state === 'sleeping') {
          const bubbleR = 14 + Math.sin(t * 1.8) * 7;
          ctx.save();
          ctx.translate(noseX + 8, noseY + 4);
          ctx.fillStyle = 'rgba(186, 230, 253, 0.72)';
          ctx.strokeStyle = '#38BDF8';
          ctx.lineWidth = 2.4;
          ctx.beginPath();
          ctx.arc(bubbleR * 0.55, bubbleR * 0.35, bubbleR, 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();
          ctx.fillStyle = 'rgba(255,255,255,0.88)';
          ctx.beginPath();
          ctx.ellipse(bubbleR * 0.25, bubbleR * 0.05, bubbleR * 0.28, bubbleR * 0.16, -0.5, 0, Math.PI * 2);
          ctx.fill();
          ctx.restore();
        }

        ctx.restore();
        return;
      }

      // Wait silently during the ~1ms initial image decode instead of drawing an awkward blank circle
      ctx.restore();
    }

    _drawHeadphones(ctx) {
      ctx.save();
      // Band over top of head
      ctx.strokeStyle = '#10B981';
      ctx.lineWidth = 10;
      ctx.beginPath();
      ctx.arc(0, -10, 84, Math.PI * 1.08, Math.PI * 1.92);
      ctx.stroke();
      ctx.strokeStyle = INK;
      ctx.lineWidth = 3.5;
      ctx.beginPath();
      ctx.arc(0, -10, 89, Math.PI * 1.07, Math.PI * 1.93);
      ctx.stroke();

      // Ear cups
      for (const dir of [-1, 1]) {
        ctx.fillStyle = '#059669';
        ctx.strokeStyle = INK;
        ctx.lineWidth = 3.5;
        roundRectPath(ctx, dir > 0 ? 64 : -86, -6, 22, 42, 10);
        ctx.fill();
        ctx.stroke();
      }
      ctx.restore();
    }

    _getArmAppearance() {
      const pk = this._getActivePack(this.characterId);
      if (pk && pk.avatar) {
        const o = pk.avatar.outfit || {};
        const style = o.style || 'hoodie';
        const handStyle = o.handStyle || (style === 'robot' ? 'robot' : 'human');
        const defaultHand = handStyle === 'robot' ? '#CBD5E1' : SKIN;
        return {
          sleeveStyle: style === 'plaid' ? 'plaid' : 'solid',
          sleeveColor: o.sleeveColor || o.primaryColor || '#4F46E5',
          handColor: o.handColor || defaultHand,
          handStyle
        };
      }
      if (this.characterId === 'pixel-bot') {
        return { sleeveStyle: 'solid', sleeveColor: '#0D9488', handColor: '#CBD5E1', handStyle: 'robot' };
      }
      if (this.characterId === 'custom') {
        return { sleeveStyle: 'solid', sleeveColor: '#4F46E5', handColor: SKIN, handStyle: 'human' };
      }
      return { sleeveStyle: 'plaid', sleeveColor: null, handColor: SKIN, handStyle: 'human' };
    }

    _wrapAnglePi(rad) {
      let a = rad;
      while (a > Math.PI) a -= Math.PI * 2;
      while (a < -Math.PI) a += Math.PI * 2;
      return a;
    }

    _getHandSocket(side, fallbackX, fallbackY) {
      const sock = this._lastHandSockets && this._lastHandSockets[side];
      if (sock && Number.isFinite(sock.x) && Number.isFinite(sock.y)) {
        return sock;
      }
      return { x: fallbackX, y: fallbackY, angle: 0 };
    }

    _resolveUnifiedArmStyle(avSpec) {
      const o = (avSpec && avSpec.outfit) || {};
      const sampled = (this._packShoulderAnchors && this._packShoulderAnchors.sampledPalette) || {};
      const style = String(o.style || 'hoodie').toLowerCase();
      const rawSleeveStyle = String(o.sleeveStyle || '').toLowerCase();
      let sleeveStyle = rawSleeveStyle;
      if (!sleeveStyle) {
        if (style === 'plaid' || style === 'robot' || style === 'jacket' || style === 'sweater' || style === 'shirt' || style === 'short_sleeve' || style === 'fur') {
          sleeveStyle = style;
        } else if (o.handStyle === 'paw') {
          sleeveStyle = 'hoodie';
        } else {
          sleeveStyle = 'hoodie';
        }
      }

      // Prefer sampled torso shoulder color when pack uses generic fallback or dark/custom jacket that differs sharply
      const hasExplicitSleeve = Boolean(o.sleeveColor && typeof o.sleeveColor === 'string' && o.sleeveColor.trim());
      const hasExplicitPrimary = Boolean(o.primaryColor && typeof o.primaryColor === 'string' && o.primaryColor.trim());
      let sleeveColor = hasExplicitSleeve
        ? o.sleeveColor.trim()
        : (sampled.sleeveColor || (hasExplicitPrimary ? o.primaryColor.trim() : '#4F46E5'));
      // If manifest only carried default placeholder '#4F46E5' while actual torso pixels clearly differ, trust sampled torso!
      if (sampled.sleeveColor && sleeveColor.toLowerCase() === '#4f46e5') {
        const sRgb = parseCssColor(sampled.sleeveColor);
        const pRgb = parseCssColor('#4F46E5');
        if (Math.abs(sRgb.r - pRgb.r) + Math.abs(sRgb.g - pRgb.g) + Math.abs(sRgb.b - pRgb.b) > 75) {
          sleeveColor = sampled.sleeveColor;
        }
      }

      const handStyle = String(o.handStyle || (style === 'robot' ? 'robot' : 'human')).toLowerCase();
      const defaultHand = handStyle === 'robot'
        ? '#CBD5E1'
        : (sampled.skinColor || SKIN);
      const handColor = (o.handColor && typeof o.handColor === 'string' && o.handColor.trim())
        ? o.handColor.trim()
        : defaultHand;
      const outlineColor = (o.outlineColor && typeof o.outlineColor === 'string' && o.outlineColor.trim())
        ? o.outlineColor.trim()
        : (sampled.outlineColor || '#3A2B28');
      const cuffColor = (o.cuffColor && typeof o.cuffColor === 'string' && o.cuffColor.trim())
        ? o.cuffColor.trim()
        : ((o.trimColor && o.trimColor.toLowerCase() !== '#c7d2fe')
          ? o.trimColor
          : shadeColor(sleeveColor, 0.88));

      return {
        sleeveStyle,
        sleeveColor,
        sleeveShadow: shadeColor(sleeveColor, 0.80, 1),
        sleeveLight: shadeColor(sleeveColor, 1.15),
        cuffColor,
        handColor,
        handShadow: shadeColor(handColor, 0.90, 1),
        handStyle,
        outlineColor
      };
    }

    _solveClamped2DOFArm(side, sx, sy, ax, ay, ex, ey, targetX, targetY, avSpec, opts = null) {
      const rig = (avSpec && avSpec.rig) || {};
      const arms = (avSpec && avSpec.arms) || {};
      const dof = rig.dof || {};
      const anchors = this._packShoulderAnchors;
      const neckY = (anchors && Number.isFinite(anchors.neckY)) ? anchors.neckY : -106;
      const fsz = rig.faceSafeZone || { cx: 0, cy: neckY - 58, rx: 56, ry: 50 };
      const sc = (avSpec && (avSpec.bodyScale || avSpec.headScale)) || 1.0;
      const isGhost = Boolean(opts && opts.isGhost);
      const allowCenter = Boolean(opts && opts.allowCenter);
      const isReachGag = Boolean(opts && opts.isReachGag);
      const isUnified = Boolean(opts && opts.isUnified);

      const baseElbowRatio = clamp(Number(arms.elbowRatio || 0.51), 0.40, 0.62);
      const archetype = String(rig.archetype || 'chibi_human').toLowerCase();
      const archMult = archetype === 'compact_mascot' ? 0.68 : (archetype === 'plush_animal' ? 0.80 : 0.90);
      const torsoSpan = (anchors && Number.isFinite(anchors.torsoW)) ? anchors.torsoW : 108;
      const lenScale = clamp(Number(rig.armLengthScale || 1.0) * Number(arms.lengthScale || 1.0), 0.68, 1.18);

      // Proportion-aware chibi arm length (fixes old 128px oversized limbs that collapsed on close targets!)
      const naturalBase = isUnified
        ? clamp(torsoSpan * archMult, 68, 104)
        : clamp(torsoSpan * archMult * 1.04, 74, 108);
      const totalBaseLen = naturalBase * clamp(lenScale, 0.74, 1.14) * clamp(sc, 0.84, 1.22);

      const dirSign = side === 'left' ? -1 : 1; // +1 right arm (outward = +X), -1 left arm (outward = -X)

      // Proportionally remap canonical DeskMate reach targets into this character's natural reach
      // while preserving exact desk/keyboard contact (targetY >= 8) and chin/face height!
      const rawOffX = targetX - sx;
      const rawOffY = targetY - sy;
      const reachFactor = isReachGag ? 1.0 : clamp(totalBaseLen / 98, 0.78, 1.06);
      let tx = ax + rawOffX * reachFactor;
      let ty = (targetY >= 8 && !isReachGag)
        ? clamp(targetY, 10, 34)
        : (ay + rawOffY * reachFactor);

      // Centerline anti-collision guard: prevents left & right arms from tangling across the chest!
      if (!allowCenter) {
        const minSideX = 12;
        if (side === 'left' && tx > -minSideX) tx = -minSideX;
        if (side === 'right' && tx < minSideX) tx = minSideX;
      }

      // Face Safe Zone enforcement: gently route hand around eyes/cheeks unless intentional face pose
      const allowFaceTouch = this.state === 'thinking' || this.glassesPushTimer > 0 || this.state === 'error' || this.ramenTimer > 0 || this.coffeeSipTimer > 0 || this.state === 'searching';
      if (!allowFaceTouch && fsz.rx > 10 && fsz.ry > 10) {
        const nx = (tx - fsz.cx) / fsz.rx;
        const ny = (ty - fsz.cy) / fsz.ry;
        const norm2 = nx * nx + ny * ny;
        if (norm2 < 1.0) {
          const norm = Math.sqrt(norm2) || 0.001;
          const pushX = norm2 < 0.04 ? dirSign : nx / norm;
          const pushY = norm2 < 0.04 ? 0.35 : ny / norm;
          tx = fsz.cx + pushX * fsz.rx * 1.05;
          ty = fsz.cy + pushY * fsz.ry * 1.05;
        }
      }

      // True 2.5D perspective foreshortening:
      // When reaching INWARD & UPWARD (chin rest, coffee sip, glasses push, chopsticks),
      // the upper arm angles forward/outward toward camera (shorter 2D projection) while the forearm rises cleanly!
      const dx = tx - ax;
      const dy = ty - ay;
      const rawDist = Math.hypot(dx, dy) || 1;
      const inwardUp = isUnified && (dx * dirSign < -6) && (dy < -8);
      const elbowRatio = inwardUp ? Math.min(baseElbowRatio, 0.37) : baseElbowRatio;
      const L1 = totalBaseLen * elbowRatio;
      const L2 = totalBaseLen * (1 - elbowRatio);

      // Map caller's anatomical elbow hint into this shoulder's frame (for inwardUp, guide elbow gracefully outward!)
      const hasHint = Number.isFinite(ex) && Number.isFinite(ey);
      const hintX = inwardUp
        ? (ax + dirSign * (L1 * 0.92))
        : (hasHint ? (ax + (ex - sx) * reachFactor) : (ax + dirSign * 44));
      const hintY = inwardUp
        ? (ay - 4)
        : (hasHint ? (ay + (ey - sy) * reachFactor) : (ay + 34));

      const stretchMin = isUnified ? 0.64 : clamp(Number(dof.stretchMin || 0.72), 0.66, 0.85);
      const stretchMax = isReachGag ? 1.38 : clamp(Number(dof.stretchMax || 1.14), 1.04, 1.24);
      const fullLen = Math.max(1, L1 + L2);
      let targetStretch;
      if (inwardUp) {
        // Keep enough reach for elbow to flare naturally outward while hand lands accurately on chin/mug!
        targetStretch = clamp(Math.max(rawDist / (fullLen * 0.56), 0.76), 0.76, 1.0);
      } else if (rawDist < fullLen * 0.96) {
        targetStretch = clamp(rawDist / (fullLen * 0.84), stretchMin, 1.06);
      } else {
        targetStretch = clamp(rawDist / (fullLen * 0.94), 0.96, stretchMax);
      }

      const l1 = L1 * targetStretch;
      const l2 = L2 * targetStretch;
      const dc = clamp(rawDist, Math.abs(l1 - l2) + 5, l1 + l2 - 0.8);

      // Exact Canvas angle pointing from shoulder A to target T (0 = down +Y; v(rot) = (-sin(rot), cos(rot)))
      const baseRot = Math.atan2(-dx, dy);
      const cosAlpha = clamp((l1 * l1 + dc * dc - l2 * l2) / Math.max(1e-4, 2 * l1 * dc), -1, 1);
      const cosBeta = clamp((l1 * l1 + l2 * l2 - dc * dc) / Math.max(1e-4, 2 * l1 * l2), -1, 1);
      const alpha = Math.acos(cosAlpha);
      const rawBend = Math.PI - Math.acos(cosBeta);

      // STRICT anatomical shoulder inward cap (+18 deg unified / +22 deg legacy) prevents cross-chest rods!
      const sMin = (Math.max(-156, Number(dof.shoulderMinDeg !== undefined ? dof.shoulderMinDeg : -148)) * Math.PI) / 180;
      const sMax = (Math.min(isUnified ? 18 : 22, Number(dof.shoulderMaxDeg !== undefined ? dof.shoulderMaxDeg : 18)) * Math.PI) / 180;
      const eMin = (Number(dof.elbowMinDeg !== undefined ? dof.elbowMinDeg : 6) * Math.PI) / 180;
      const eMaxDeg = inwardUp ? 134 : Math.min(114, Number(dof.elbowMaxDeg !== undefined ? dof.elbowMaxDeg : 114));
      const eMax = (eMaxDeg * Math.PI) / 180;
      const bendMag = clamp(rawBend, eMin, eMax);

      // Evaluate BOTH exact 2-bone IK elbow solutions (+1 vs -1) and pick the anatomically outward natural elbow!
      const sm = this._armIkSmooth[side];
      const evalBranch = (bSign) => {
        const uRot = this._wrapAnglePi(baseRot - bSign * alpha);
        const kx = ax - Math.sin(uRot) * l1;
        const ky = ay + Math.cos(uRot) * l1;
        const outward = (kx - ax) * dirSign;
        const lower = ky - ay;
        const hintDist = Math.hypot(kx - hintX, ky - hintY);
        // Hard anatomical penalty if elbow tries to cross inward in front of torso!
        const crossesTorso = kx * dirSign < Math.abs(ax) * 0.50;
        const inwardPenalty = (outward < -2 ? (-outward * 8.0) : 0) + (crossesTorso ? 320 : 0);
        const continuity = sm.init ? -Math.abs(this._wrapAnglePi(uRot - sm.shoulder)) * 14 : 0;
        const score = outward * 2.6 + lower * (inwardUp ? 0.25 : 0.55) - hintDist * 1.15 - inwardPenalty + continuity;
        return { bSign, uRot, sElbow: bSign * bendMag, kx, ky, score };
      };

      const candPos = evalBranch(1);
      const candNeg = evalBranch(-1);
      const chosen = candPos.score >= candNeg.score ? candPos : candNeg;

      // Apply shoulder DOF bounds in unified space (0 = down, - = outward/up, + = inward)
      const unifiedUpper = this._wrapAnglePi(dirSign === 1 ? chosen.uRot : -chosen.uRot);
      const clampedUnifiedUpper = clamp(unifiedUpper, sMin, sMax);
      const finalUpperRot = dirSign === 1 ? clampedUnifiedUpper : -clampedUnifiedUpper;
      let finalSignedElbow = chosen.sElbow;

      // If shoulder hit its DOF limit, re-aim forearm smoothly toward target on the natural inward-folding side!
      if (Math.abs(clampedUnifiedUpper - unifiedUpper) > 1e-3) {
        const ckx = ax - Math.sin(finalUpperRot) * l1;
        const cky = ay + Math.cos(finalUpperRot) * l1;
        const aimedFore = Math.atan2(-(tx - ckx), ty - cky);
        const delta = this._wrapAnglePi(aimedFore - finalUpperRot);
        // Natural inward elbow bend sign: right arm (+1) bends clockwise (+delta), left arm (-1) bends CCW (-delta)
        const naturalSign = dirSign;
        if (delta * naturalSign >= 0) {
          finalSignedElbow = naturalSign * clamp(Math.abs(delta), eMin, eMax);
        } else if (delta * chosen.bSign >= 0) {
          finalSignedElbow = chosen.bSign * clamp(Math.abs(delta), eMin, eMax * 0.72);
        } else {
          finalSignedElbow = naturalSign * clamp(Math.abs(delta) * 0.35, eMin, 0.36);
        }
      }

      // Smooth damped joint interpolation (NEVER mutate persistent IK state on motion-blur ghost passes!)
      let upperCanvasRot = finalUpperRot;
      let signedElbow = finalSignedElbow;
      let smoothStretch = targetStretch;
      if (!isGhost) {
        if (!sm.init) {
          sm.shoulder = finalUpperRot;
          sm.elbow = finalSignedElbow;
          sm.stretch = targetStretch;
          sm.init = true;
        } else {
          const k = 0.34;
          sm.shoulder = this._wrapAnglePi(sm.shoulder + this._wrapAnglePi(finalUpperRot - sm.shoulder) * k);
          sm.elbow = lerp(sm.elbow, finalSignedElbow, k);
          sm.stretch = lerp(sm.stretch, targetStretch, k);
        }
        upperCanvasRot = sm.shoulder;
        signedElbow = sm.elbow;
        smoothStretch = sm.stretch;
      }

      const fl1 = L1 * smoothStretch;
      const fl2 = L2 * smoothStretch;
      const foreCanvasRot = upperCanvasRot + signedElbow;

      const kx = ax - Math.sin(upperCanvasRot) * fl1;
      const ky = ay + Math.cos(upperCanvasRot) * fl1;
      const fx = kx - Math.sin(foreCanvasRot) * fl2;
      const fy = ky + Math.cos(foreCanvasRot) * fl2;

      return {
        ax,
        ay,
        kx,
        ky,
        fx,
        fy,
        l1: fl1,
        l2: fl2,
        upperRot: upperCanvasRot,
        foreRot: foreCanvasRot,
        signedElbow,
        elbowRatio,
        torsoSpan
      };
    }

    _buildTaperedArmRibbon(ax, ay, cx, cy, wx, wy, rStart, rMid, rEnd, steps = 14) {
      const pts = [];
      for (let i = 0; i <= steps; i++) {
        const u = i / steps;
        const inv = 1 - u;
        const x = inv * inv * ax + 2 * inv * u * cx + u * u * wx;
        const y = inv * inv * ay + 2 * inv * u * cy + u * u * wy;
        let dx = 2 * inv * (cx - ax) + 2 * u * (wx - cx);
        let dy = 2 * inv * (cy - ay) + 2 * u * (wy - cy);
        const len = Math.hypot(dx, dy) || 1;
        dx /= len;
        dy /= len;
        const r = u < 0.5
          ? lerp(rStart, rMid, u * 2)
          : lerp(rMid, rEnd, (u - 0.5) * 2);
        pts.push({ x, y, tx: dx, ty: dy, nx: -dy, ny: dx, r });
      }
      return pts;
    }

    _traceRibbonPath(ctx, pts) {
      const n = pts.length;
      if (n < 2) return;
      const p0 = pts[0];
      const pN = pts[n - 1];
      const a0 = Math.atan2(p0.ny, p0.nx);
      const aN = Math.atan2(pN.ny, pN.nx);

      ctx.beginPath();
      // Rounded shoulder cap
      for (let k = 0; k <= 6; k++) {
        const ang = a0 + Math.PI - (k / 6) * Math.PI;
        const sx = p0.x + Math.cos(ang) * p0.r;
        const sy = p0.y + Math.sin(ang) * p0.r;
        if (k === 0) ctx.moveTo(sx, sy);
        else ctx.lineTo(sx, sy);
      }
      // Side +N (shoulder -> wrist)
      for (let i = 1; i < n; i++) {
        ctx.lineTo(pts[i].x + pts[i].nx * pts[i].r, pts[i].y + pts[i].ny * pts[i].r);
      }
      // Rounded wrist cap
      for (let k = 1; k <= 6; k++) {
        const ang = aN - (k / 6) * Math.PI;
        ctx.lineTo(pN.x + Math.cos(ang) * pN.r, pN.y + Math.sin(ang) * pN.r);
      }
      // Side -N (wrist -> shoulder)
      for (let i = n - 2; i >= 0; i--) {
        ctx.lineTo(pts[i].x - pts[i].nx * pts[i].r, pts[i].y - pts[i].ny * pts[i].r);
      }
      ctx.closePath();
    }

    _drawSoftChibiHand(ctx, hx, hy, foreRot, side, style, handScale = 1, openPalmAngle = null, handPose = 'relaxed') {
      const dirSign = side === 'left' ? -1 : 1; // -1 left (thumb toward +X), +1 right (thumb toward -X)
      const hs = clamp(handScale, 0.85, 1.25);
      const r = 11.8 * hs;

      ctx.save();
      ctx.translate(hx, hy);
      // Forearm axis points along +Y in rotated frame (dir(foreRot) = (-sin, cos))
      const rot = openPalmAngle !== null ? (openPalmAngle - Math.PI * 0.5) : foreRot;
      ctx.rotate(rot);

      ctx.lineJoin = 'round';
      ctx.lineCap = 'round';
      ctx.strokeStyle = style.outlineColor;
      ctx.lineWidth = 2.8;

      if (style.handStyle === 'paw') {
        // Fluffy rounded plush paw with pink main pad & 3 tiny toe beans!
        ctx.fillStyle = style.handColor;
        ctx.beginPath();
        ctx.ellipse(0, r * 0.25, r * 1.05, r * 0.96, 0, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();

        // Soft cel shading along bottom edge
        ctx.fillStyle = style.handShadow;
        ctx.beginPath();
        ctx.ellipse(0, r * 0.62, r * 0.72, r * 0.34, 0, 0, Math.PI * 2);
        ctx.fill();

        // Cute pink toe beans
        ctx.fillStyle = '#FDA4AF';
        ctx.beginPath();
        ctx.ellipse(0, r * 0.34, r * 0.42, r * 0.32, 0, 0, Math.PI * 2);
        ctx.fill();
        for (const [bx, by] of [[-0.44, -0.14], [0, -0.26], [0.44, -0.14]]) {
          ctx.beginPath();
          ctx.arc(bx * r, by * r + r * 0.25, r * 0.17, 0, Math.PI * 2);
          ctx.fill();
        }
      } else if (style.handStyle === 'robot') {
        // Sleek rounded cyber mitten with glowing core
        ctx.fillStyle = style.handColor;
        roundRectPath(ctx, -r * 0.92, -r * 0.58, r * 1.84, r * 1.62, r * 0.72);
        ctx.fill();
        ctx.stroke();
        ctx.fillStyle = '#38BDF8';
        ctx.beginPath();
        ctx.arc(0, r * 0.22, r * 0.34, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = '#E0F2FE';
        ctx.beginPath();
        ctx.arc(-r * 0.10, r * 0.12, r * 0.12, 0, Math.PI * 2);
        ctx.fill();
      } else if (style.handStyle === 'mitten') {
        // Ultra-cute smooth mascot bean mitten with thumb nub
        const thumbX = -dirSign * r * 0.76;
        ctx.fillStyle = style.handColor;
        ctx.beginPath();
        ctx.ellipse(0, r * 0.26, r * 0.94, r * 0.98, 0, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
        ctx.beginPath();
        ctx.ellipse(thumbX, r * 0.08, r * 0.38, r * 0.30, -dirSign * 0.45, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
      } else {
        // Soft-Chibi 4-finger rounded picture-book hand (properly mirrored thumb side!)
        const thumbDir = -dirSign; // Inward toward body centerline
        const isOpen = openPalmAngle !== null || handPose === 'open_palm' || handPose === 'wave';

        ctx.fillStyle = style.handColor;
        if (isOpen) {
          // Open friendly chibi palm with 3 cute rounded finger tips + soft thumb
          ctx.beginPath();
          ctx.ellipse(0, r * 0.18, r * 0.92, r * 0.88, 0, 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();

          // Cute rounded fingers fanning gently
          const fOffsets = [
            { x: -0.46, y: 0.92, ang: 0.22 },
            { x: 0.0, y: 1.04, ang: 0.0 },
            { x: 0.46, y: 0.90, ang: -0.22 }
          ];
          for (const f of fOffsets) {
            ctx.beginPath();
            ctx.ellipse(f.x * r, f.y * r, r * 0.24, r * 0.36, f.ang, 0, Math.PI * 2);
            ctx.fill();
            ctx.stroke();
          }
          // Soft inward thumb
          ctx.beginPath();
          ctx.ellipse(thumbDir * r * 0.84, r * 0.20, r * 0.34, r * 0.24, thumbDir * 0.45, 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();
          // Smooth interior palm fill to unify finger seams
          ctx.beginPath();
          ctx.ellipse(0, r * 0.24, r * 0.78, r * 0.72, 0, 0, Math.PI * 2);
          ctx.fill();
        } else {
          // Compact adorable chibi hand (palm + tucked thumb + delicate finger crease hints)
          ctx.beginPath();
          ctx.ellipse(0, r * 0.26, r * 0.92, r * 0.94, 0, 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();

          // Tucked thumb nub on anatomical inner side
          ctx.beginPath();
          ctx.ellipse(thumbDir * r * 0.76, r * 0.12, r * 0.34, r * 0.27, thumbDir * 0.4, 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();
          // Soften thumb inner joint
          ctx.beginPath();
          ctx.ellipse(thumbDir * r * 0.52, r * 0.16, r * 0.32, r * 0.34, 0, 0, Math.PI * 2);
          ctx.fill();

          // Delicate warm rosy fingertip tint
          ctx.fillStyle = 'rgba(253, 164, 175, 0.24)';
          ctx.beginPath();
          ctx.ellipse(0, r * 0.66, r * 0.56, r * 0.28, 0, 0, Math.PI * 2);
          ctx.fill();

          // Subtle 2-stroke chibi finger division ticks at distal tip
          ctx.strokeStyle = style.outlineColor;
          ctx.globalAlpha = 0.55;
          ctx.lineWidth = 1.7;
          ctx.beginPath();
          ctx.moveTo(-r * 0.24, r * 0.72);
          ctx.lineTo(-r * 0.28, r * 1.04);
          ctx.moveTo(r * 0.24, r * 0.72);
          ctx.lineTo(r * 0.28, r * 1.04);
          ctx.stroke();
          ctx.globalAlpha = 1;
        }
      }

      ctx.restore();
    }

    _drawUnifiedChibiArm(ctx, avSpec, sx, sy, ex, ey, hx, hy, handScale = 1, openPalmAngle = null, opts = null) {
      const side = sx < 0 ? 'left' : 'right';
      const dirSign = side === 'left' ? -1 : 1;
      const isGhost = Boolean(opts && opts.isGhost);
      const handPose = (opts && opts.handPose) || 'relaxed';

      let ax = sx;
      let ay = sy;
      if (this._packShoulderAnchors) {
        const anch = this._packShoulderAnchors;
        ax = side === 'left' ? anch.lx : anch.rx;
        const baseSy = side === 'left' ? (anch.ly ?? anch.sy) : (anch.ry ?? anch.sy);
        ay = baseSy + (sy + 52) * 0.35;
      }

      const ik = this._solveClamped2DOFArm(
        side, sx, sy, ax, ay, ex, ey, hx, hy, avSpec,
        Object.assign({}, opts, { isUnified: true })
      );
      if (!isGhost) {
        this._lastHandSockets[side] = { x: ik.fx, y: ik.fy, angle: ik.foreRot };
      }

      const style = this._resolveUnifiedArmStyle(avSpec);
      const rig = (avSpec && avSpec.rig) || {};
      const widthMult = clamp(Number(rig.armWidthScale || 1.0), 0.78, 1.18);
      const torsoW = ik.torsoSpan || 108;
      // Sleek Soft-Chibi sleeve radii (shoulder -> elbow -> wrist): never bulky Hulk tubes!
      const rShoulder = clamp(torsoW * 0.122 * widthMult, 10.2, 14.4);
      const rElbow = rShoulder * 0.88;
      const rWrist = rShoulder * 0.76;

      // Wrist sits slightly back from hand center so hand nests neatly inside cuff
      const fdx = ik.fx - ik.kx;
      const fdy = ik.fy - ik.ky;
      const fLen = Math.hypot(fdx, fdy) || 1;
      const wristBack = Math.min(fLen * 0.28, 7.5);
      const wx = ik.fx - (fdx / fLen) * wristBack;
      const wy = ik.fy - (fdy / fLen) * wristBack;

      // Smooth quadratic control point that tracks the solved elbow cleanly without sharp corners
      const midX = (ik.ax + wx) * 0.5;
      const midY = (ik.ay + wy) * 0.5;
      const softKx = lerp(midX, ik.kx, 0.76);
      const softKy = lerp(midY, ik.ky, 0.76);
      const ctrlX = 2 * softKx - midX;
      const ctrlY = 2 * softKy - midY;

      const ribbon = this._buildTaperedArmRibbon(ik.ax, ik.ay, ctrlX, ctrlY, wx, wy, rShoulder, rElbow, rWrist, 14);
      const isShortSleeve = style.sleeveStyle === 'short_sleeve';

      ctx.save();
      ctx.lineJoin = 'round';
      ctx.lineCap = 'round';

      if (isShortSleeve) {
        // Draw bare skin/fur forearm first, then upper short sleeve on top!
        const foreRibbon = ribbon.slice(5);
        this._traceRibbonPath(ctx, foreRibbon);
        ctx.fillStyle = style.handColor;
        ctx.fill();
        ctx.strokeStyle = style.outlineColor;
        ctx.lineWidth = 3.0;
        ctx.stroke();

        const upperRibbon = ribbon.slice(0, 8);
        this._traceRibbonPath(ctx, upperRibbon);
        ctx.fillStyle = style.sleeveColor;
        ctx.fill();
        ctx.save();
        ctx.clip();
        ctx.strokeStyle = style.sleeveShadow;
        ctx.lineWidth = rShoulder * 0.62;
        ctx.beginPath();
        for (let i = 0; i < upperRibbon.length; i++) {
          const p = upperRibbon[i];
          const px = p.x - p.nx * p.r * 0.55 * dirSign;
          const py = p.y - p.ny * p.r * 0.55 * dirSign + 2;
          if (i === 0) ctx.moveTo(px, py);
          else ctx.lineTo(px, py);
        }
        ctx.stroke();
        ctx.restore();
        this._traceRibbonPath(ctx, upperRibbon);
        ctx.strokeStyle = style.outlineColor;
        ctx.lineWidth = 3.1;
        ctx.stroke();
      } else {
        // Full tapered Soft-Chibi sleeve with 2-tone cel shading, rim highlight & cuff!
        this._traceRibbonPath(ctx, ribbon);
        ctx.fillStyle = style.sleeveStyle === 'plaid' ? this.plaidPattern : style.sleeveColor;
        ctx.fill();

        // Clipped 2-tone cel shading + upper rim light + bespoke cuff band
        ctx.save();
        ctx.clip();

        // Lower cel shadow band
        if (style.sleeveStyle !== 'plaid') {
          ctx.strokeStyle = style.sleeveShadow;
          ctx.globalAlpha = 0.42;
          ctx.lineWidth = rShoulder * 0.72;
          ctx.beginPath();
          for (let i = 0; i < ribbon.length; i++) {
            const p = ribbon[i];
            const px = p.x + 2.2 * dirSign;
            const py = p.y + rShoulder * 0.58;
            if (i === 0) ctx.moveTo(px, py);
            else ctx.lineTo(px, py);
          }
          ctx.stroke();

          // Soft upper rim highlight
          ctx.strokeStyle = style.sleeveLight;
          ctx.globalAlpha = 0.28;
          ctx.lineWidth = rShoulder * 0.34;
          ctx.beginPath();
          for (let i = 0; i < ribbon.length; i++) {
            const p = ribbon[i];
            const px = p.x - 1.5 * dirSign;
            const py = p.y - rShoulder * 0.52;
            if (i === 0) ctx.moveTo(px, py);
            else ctx.lineTo(px, py);
          }
          ctx.stroke();
          ctx.globalAlpha = 1;
        }

        // Bespoke wrist cuff band oriented cleanly perpendicular to wrist tangent
        const pEnd = ribbon[ribbon.length - 1];
        const wristAng = Math.atan2(pEnd.ty, pEnd.tx);
        if (style.sleeveStyle !== 'fur') {
          ctx.save();
          ctx.translate(pEnd.x, pEnd.y);
          ctx.rotate(wristAng);
          const cuffLen = style.sleeveStyle === 'jacket' ? 7.5 : (style.sleeveStyle === 'shirt' ? 8.5 : 9.5);
          ctx.fillStyle = style.cuffColor;
          ctx.fillRect(-cuffLen, -rWrist * 1.4, cuffLen + 5, rWrist * 2.8);
          ctx.strokeStyle = style.outlineColor;
          ctx.lineWidth = 2.0;
          ctx.beginPath();
          ctx.moveTo(-cuffLen, -rWrist * 1.3);
          ctx.lineTo(-cuffLen, rWrist * 1.3);
          ctx.stroke();
          if (style.sleeveStyle === 'jacket' || style.sleeveStyle === 'shirt') {
            // Subtle metallic jacket snap / shirt cuff button
            ctx.fillStyle = style.sleeveStyle === 'jacket' ? '#CBD5E1' : '#FFFFFF';
            ctx.beginPath();
            ctx.arc(-cuffLen * 0.45, -dirSign * rWrist * 0.36, 2.2, 0, Math.PI * 2);
            ctx.fill();
          } else if (style.sleeveStyle === 'robot') {
            ctx.strokeStyle = '#38BDF8';
            ctx.lineWidth = 2.4;
            ctx.beginPath();
            ctx.moveTo(-cuffLen * 0.5, -rWrist * 0.9);
            ctx.lineTo(-cuffLen * 0.5, rWrist * 0.9);
            ctx.stroke();
          }
          ctx.restore();
        }
        ctx.restore();

        // Crisp warm Soft-Chibi outer outline
        this._traceRibbonPath(ctx, ribbon);
        ctx.strokeStyle = style.outlineColor;
        ctx.lineWidth = 3.1;
        ctx.stroke();

        // Seamless shoulder blend: softly mask torso-facing cap stroke so sleeve melts into bust!
        if (this._packShoulderAnchors && style.sleeveStyle !== 'plaid') {
          ctx.fillStyle = style.sleeveColor;
          ctx.beginPath();
          ctx.arc(ik.ax - dirSign * (rShoulder * 0.28), ik.ay + 1.5, rShoulder * 0.84, 0, Math.PI * 2);
          ctx.fill();
        }

        // Delicate anime fabric fold tick on inner elbow crease when bent
        if (Math.abs(ik.signedElbow) > 0.62) {
          const midP = ribbon[Math.floor(ribbon.length * 0.5)];
          ctx.save();
          ctx.strokeStyle = style.outlineColor;
          ctx.globalAlpha = clamp((Math.abs(ik.signedElbow) - 0.62) * 0.85, 0.16, 0.46);
          ctx.lineWidth = 1.9;
          const foldSign = ik.signedElbow > 0 ? 1 : -1;
          ctx.beginPath();
          ctx.moveTo(midP.x + midP.nx * foldSign * rElbow * 0.30, midP.y + midP.ny * foldSign * rElbow * 0.30);
          ctx.lineTo(midP.x + midP.nx * foldSign * rElbow * 0.92, midP.y + midP.ny * foldSign * rElbow * 0.92);
          ctx.stroke();
          ctx.restore();
        }
      }

      // Draw expressive Soft-Chibi hand / plush paw / robot mitten at exact hand socket!
      this._drawSoftChibiHand(ctx, ik.fx, ik.fy, ik.foreRot, side, style, handScale, openPalmAngle, handPose);

      ctx.restore();
      return true;
    }

    _drawCartoonArm(ctx, sx, sy, ex, ey, hx, hy, handScale = 1, openPalmAngle = null, opts = null) {
      const side = sx < 0 ? 'left' : 'right';
      const isGhost = Boolean(opts && opts.isGhost);
      const activePk = this._getActivePack(this.characterId);

      // v3 Unified Soft-Chibi Arm Engine (mandatory, non-toggleable):
      // Every non-pose-sheet custom pack ALWAYS renders with the unified proportion-locked,
      // cel-shaded Soft-Chibi vector arm rig to permanently prevent distorted/misaligned arm poses.
      if (activePk && activePk.avatar) {
        const av = activePk.avatar;
        if (av.rigMode !== 'pose_sheet' && !av.armsBaked) {
          if (this._drawUnifiedChibiArm(ctx, av, sx, sy, ex, ey, hx, hy, handScale, openPalmAngle, opts)) {
            return;
          }
        }
      }

      if (!isGhost) {
        this._lastHandSockets[side] = { x: hx, y: hy, angle: Math.atan2(-(hx - ex), hy - ey) };
      }

      const arm = this._getArmAppearance();
      if (this._packShoulderAnchors) {
        const anch = this._packShoulderAnchors;
        sx = sx < 0 ? anch.lx : anch.rx;
        sy = anch.sy + (sy + 52);
      }
      ctx.save();
      ctx.lineCap = 'round';
      ctx.lineJoin = 'round';

      // Outer ink outline
      ctx.strokeStyle = INK;
      ctx.lineWidth = 34;
      ctx.beginPath();
      ctx.moveTo(sx, sy);
      ctx.quadraticCurveTo(ex, ey, hx, hy);
      ctx.stroke();

      // Inner sleeve fill matched to active character or custom pack!
      ctx.strokeStyle = arm.sleeveStyle === 'plaid' ? this.plaidPattern : arm.sleeveColor;
      ctx.lineWidth = 25;
      ctx.beginPath();
      ctx.moveTo(sx, sy);
      ctx.quadraticCurveTo(ex, ey, hx, hy);
      ctx.stroke();

      // Seamless shoulder seam blend for solid sleeves on armless upper-body packs (softens chest-facing cap)
      if (this._packShoulderAnchors && arm.sleeveStyle !== 'plaid' && arm.sleeveColor) {
        ctx.fillStyle = arm.sleeveColor;
        ctx.beginPath();
        ctx.arc(sx - Math.sign(sx) * 4, sy + 2, 12.5, 0, Math.PI * 2);
        ctx.fill();
      }

      // Cartoon hand / paw / robot mitten matched to character identity!
      ctx.fillStyle = arm.handColor;
      ctx.strokeStyle = INK;
      ctx.lineWidth = 3.8;
      if (openPalmAngle !== null) {
        ctx.save();
        ctx.translate(hx, hy);
        ctx.rotate(openPalmAngle);
        ctx.beginPath();
        ctx.ellipse(0, 0, 20 * handScale, 12 * handScale, 0, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
        if (arm.handStyle === 'paw') {
          ctx.fillStyle = '#FDA4AF';
          ctx.beginPath();
          ctx.ellipse(-2 * handScale, 0, 6 * handScale, 4.5 * handScale, 0, 0, Math.PI * 2);
          ctx.fill();
          for (const ty of [-5.5, 0, 5.5]) {
            ctx.beginPath();
            ctx.arc(8 * handScale, ty * handScale, 2.3 * handScale, 0, Math.PI * 2);
            ctx.fill();
          }
        } else if (arm.handStyle === 'robot') {
          ctx.strokeStyle = '#38BDF8';
          ctx.lineWidth = 2.6;
          ctx.beginPath();
          ctx.moveTo(-6 * handScale, -6 * handScale);
          ctx.lineTo(-6 * handScale, 6 * handScale);
          ctx.stroke();
        } else {
          ctx.lineWidth = 2.4;
          ctx.beginPath();
          ctx.moveTo(8 * handScale, -4 * handScale);
          ctx.lineTo(16 * handScale, -4 * handScale);
          ctx.moveTo(8 * handScale, 1 * handScale);
          ctx.lineTo(17 * handScale, 1 * handScale);
          ctx.moveTo(7 * handScale, 6 * handScale);
          ctx.lineTo(14 * handScale, 6 * handScale);
          ctx.stroke();
        }
        ctx.restore();
      } else {
        ctx.beginPath();
        ctx.arc(hx, hy, 15 * handScale, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
        if (arm.handStyle === 'paw') {
          ctx.fillStyle = '#FDA4AF';
          ctx.beginPath();
          ctx.arc(hx, hy + 2 * handScale, 4.5 * handScale, 0, Math.PI * 2);
          ctx.fill();
          for (const dx of [-5, 0, 5]) {
            ctx.beginPath();
            ctx.arc(hx + dx * handScale, hy - 4.5 * handScale, 2.1 * handScale, 0, Math.PI * 2);
            ctx.fill();
          }
        } else if (arm.handStyle === 'robot') {
          ctx.fillStyle = '#38BDF8';
          ctx.beginPath();
          ctx.arc(hx, hy, 4.5 * handScale, 0, Math.PI * 2);
          ctx.fill();
        }
      }

      ctx.restore();
    }

    _drawCharacterArms(ctx, headY, headTilt, cx = 472) {
      const t = this.time;

      // 0A. File Drag-Over Catch Pose (both arms stretched UP ready to catch dragged file!)
      if (this.fileDragHover) {
        const w = Math.sin(t * 10) * 10;
        this._drawCartoonArm(ctx, -64, -54, -108, -112, -88, -172 + w, 1.1, -0.4, { handPose: 'open_palm' });
        this._drawCartoonArm(ctx, 64, -54, 108, -112, 88, -172 - w, 1.1, 0.4, { handPose: 'open_palm' });
        return;
      }

      // 0B. Eating Steaming Late-Night Cup Noodles (🍜 投喂泡面!)
      if (this.ramenTimer > 0) {
        const slurp = Math.sin(t * 9) * 14;
        // Left hand holds red-and-gold cup noodle right in front of chest
        this._drawCartoonArm(ctx, -64, -52, -92, -24, -30, -44, 1, null, { allowCenter: true });
        const lh = this._getHandSocket('left', -30, -44);
        // Draw steaming cup noodle locked to left hand socket!
        ctx.save();
        ctx.translate(lh.x + 16, lh.y - 6);
        ctx.fillStyle = '#DC2626';
        ctx.strokeStyle = INK;
        ctx.lineWidth = 3.4;
        ctx.beginPath();
        ctx.moveTo(-24, -18);
        ctx.lineTo(24, -18);
        ctx.lineTo(18, 24);
        ctx.lineTo(-18, 24);
        ctx.closePath();
        ctx.fill();
        ctx.stroke();
        // Gold stripe & label
        ctx.fillStyle = '#FACC15';
        ctx.fillRect(-20, -6, 40, 14);
        ctx.fillStyle = '#991B1B';
        ctx.font = '900 10px "Microsoft YaHei", sans-serif';
        ctx.textAlign = 'center';
        ctx.fillText('战神面', 0, 5);
        // Wavy yellow noodles pulled up to mouth!
        ctx.strokeStyle = '#FDE047';
        ctx.lineWidth = 4;
        ctx.lineCap = 'round';
        for (let n = -1; n <= 1; n++) {
          ctx.beginPath();
          ctx.moveTo(n * 6, -16);
          ctx.quadraticCurveTo(10 + n * 4 + Math.sin(t * 12 + n) * 4, -42, 16 + n * 3, -68 + slurp * 0.6);
          ctx.stroke();
        }
        ctx.restore();

        // Right hand holds wooden chopsticks lifting noodles!
        const chx = 34;
        const chy = -110 + slurp * 0.6;
        this._drawCartoonArm(ctx, 64, -52, 96, -68, chx, chy);
        const rh = this._getHandSocket('right', chx, chy);
        ctx.save();
        ctx.strokeStyle = '#92400E';
        ctx.lineWidth = 4;
        ctx.lineCap = 'round';
        ctx.beginPath();
        ctx.moveTo(rh.x + 12, rh.y - 7);
        ctx.lineTo(rh.x - 36, rh.y + 6);
        ctx.moveTo(rh.x + 12, rh.y + 3);
        ctx.lineTo(rh.x - 34, rh.y + 14);
        ctx.stroke();
        ctx.restore();
        return;
      }

      // 0A. Declarative Custom Pack Animation Arm Pose!
      if (this.customAnim && this.customAnim.spec && this.customAnim.spec.motion) {
        const pose = this.customAnim.spec.motion.armPose || 'cheer';
        const ct = this.customAnim.t;
        if (pose === 'wave') {
          this._drawCartoonArm(ctx, -64, -54, -92, -16, -68, 16);
          this._drawCartoonArm(ctx, 64, -54, 114, -102, 108 + Math.sin(ct * 14) * 20, -158, 1.05, null, { handPose: 'wave' });
          return;
        }
        if (pose === 'hug') {
          const squeeze = Math.sin(ct * 8) * 6;
          this._drawCartoonArm(ctx, -64, -52, -94, -30, -24 + squeeze, -28, 1, null, { allowCenter: true });
          this._drawCartoonArm(ctx, 64, -52, 94, -30, 24 - squeeze, -28, 1, null, { allowCenter: true });
          return;
        }
        if (pose === 'type') {
          const p = Math.sin(ct * 26) * 10;
          this._drawCartoonArm(ctx, -64, -54, -90, -10, -44, 22 + p);
          this._drawCartoonArm(ctx, 64, -54, 90, -10, 44, 22 - p);
          return;
        }
        if (pose === 'spin' || pose === 'cheer') {
          const w = Math.sin(ct * 12) * 16;
          this._drawCartoonArm(ctx, -64, -52, -112, -106, -98, -162 + w, 1.05, null, { handPose: 'open_palm' });
          this._drawCartoonArm(ctx, 64, -52, 112, -106, 98, -162 - w, 1.05, null, { handPose: 'open_palm' });
          return;
        }
      }

      // 0C. Big Luxurious Stretch (🙆‍♂️ 伸懒腰!)
      if (this.stretchTimer > 0) {
        const w = Math.sin(t * 6) * 8;
        this._drawCartoonArm(ctx, -64, -54, -118, -128, -74, -206 + w);
        this._drawCartoonArm(ctx, 64, -54, 118, -128, 74, -206 - w);
        return;
      }

      // 0D. Disco Party Dance Arms (💃 摸鱼蹦迪!)
      if (this.danceTimer > 0) {
        const groove = Math.sin(t * 11);
        this._drawCartoonArm(ctx, -64, -52, -114, -78 + groove * 22, -104, -142 + groove * 46, 1.05, null, { handPose: 'open_palm' });
        this._drawCartoonArm(ctx, 64, -52, 114, -78 - groove * 22, 104, -142 - groove * 46, 1.05, null, { handPose: 'open_palm' });
        return;
      }

      // 0E. Reading / Reviewing Document Binder (📖 研读文件 — open illustrated dossier with flipping page!)
      if (this.state === 'reading' && !this.duckAction.active && !this.rackAction.active) {
        this._drawCartoonArm(ctx, -64, -52, -94, -24, -54, -14);
        this._drawCartoonArm(ctx, 64, -52, 94, -24, 54, -14);
        const lh = this._getHandSocket('left', -54, -14);
        const rh = this._getHandSocket('right', 54, -14);

        ctx.save();
        ctx.translate((lh.x + rh.x) * 0.5, (lh.y + rh.y) * 0.5 - 4);
        // Open binder cover
        ctx.fillStyle = '#0284C7';
        ctx.strokeStyle = INK;
        ctx.lineWidth = 3.5;
        roundRectPath(ctx, -58, -32, 116, 62, 6);
        ctx.fill();
        ctx.stroke();

        // Left & right crisp pages with center gutter shadow
        ctx.fillStyle = '#FFFFFF';
        roundRectPath(ctx, -52, -27, 50, 52, 3);
        ctx.fill();
        ctx.stroke();
        roundRectPath(ctx, 2, -27, 50, 52, 3);
        ctx.fill();
        ctx.stroke();

        // Highlighted text lines on pages
        for (let r = 0; r < 5; r++) {
          ctx.fillStyle = r === 1 ? '#38BDF8' : '#94A3B8';
          ctx.fillRect(-45, -18 + r * 8, 34, 3);
          ctx.fillStyle = r === 3 ? '#F59E0B' : '#94A3B8';
          ctx.fillRect(9, -18 + r * 8, 34, 3);
        }

        // Smooth curved page-turn arc!
        const flip = (this.time * 1.18) % 1;
        if (flip < 0.45) {
          const u = flip / 0.45;
          const px = lerp(48, -48, u);
          const lift = Math.sin(u * Math.PI) * 20;
          ctx.fillStyle = '#F0F9FF';
          ctx.strokeStyle = INK;
          ctx.lineWidth = 2.4;
          ctx.beginPath();
          ctx.moveTo(0, -27);
          ctx.quadraticCurveTo(px * 0.5, -27 - lift, px, -24 - lift * 0.4);
          ctx.lineTo(px, 24 - lift * 0.4);
          ctx.quadraticCurveTo(px * 0.5, 25 - lift * 0.5, 0, 25);
          ctx.closePath();
          ctx.fill();
          ctx.stroke();
        }
        ctx.restore();
        return;
      }

      // 0C. Scene-Specific Backbone Prop Interaction (works seamlessly with built-in AND v3 unified_chibi arms!)
      if (this.sceneAction && this.sceneAction.active && this.sceneAction.prop) {
        const sp = this.sceneAction.prop;
        const st = this.sceneAction.t;
        const localX = clamp((sp.x || cx) - cx, -210, 210);
        const localY = clamp((sp.y || 420) - 408, -190, 36);
        const bob = Math.sin(st * 13) * 14;
        const swirlX = sp.anim === 'spin' ? Math.cos(st * 12) * 18 : (sp.anim === 'wave' ? Math.sin(st * 14) * 20 : 0);
        const swirlY = sp.anim === 'spin' ? Math.sin(st * 12) * 10 : (sp.anim === 'sip' ? -62 + Math.sin(st * 8) * 10 : bob);
        const reachX = sp.anim === 'sip' ? (sp.armSide === 'left' ? -26 : 26) : localX + swirlX;
        const reachY = sp.anim === 'sip' ? -94 + Math.sin(st * 8) * 10 : localY - 12 + swirlY;
        if (sp.armSide === 'left') {
          this._drawCartoonArm(ctx, -64, -52, (reachX - 64) * 0.52, Math.min(-24, reachY - 22), reachX, reachY, 1.06, 0.12, { isReachGag: sp.anim !== 'sip' });
          this._drawCartoonArm(ctx, 64, -52, 92, -12, 68, 16);
        } else {
          this._drawCartoonArm(ctx, -64, -52, -92, -12, -68, 16);
          this._drawCartoonArm(ctx, 64, -52, (reachX + 64) * 0.52, Math.min(-24, reachY - 22), reachX, reachY, 1.06, -0.12, { isReachGag: sp.anim !== 'sip' });
        }
        return;
      }

      // 1. PRIORITY PHYSICAL ACTION: Hand physically SLAPPING / PATTING the rubber duck!
      if (this.duckAction.active) {
        const dtAction = this.duckAction.t;
        const duckLocalX = 298 - cx;
        const hitTimes = [0.26, 0.68, 1.10];
        let lift = 0;
        let slappingDown = false;
        for (const ht of hitTimes) {
          const d = dtAction - ht;
          if (d >= -0.22 && d < 0) {
            const u = (d + 0.22) / 0.22;
            lift = Math.sin(u * Math.PI) * 58;
            if (u > 0.65) slappingDown = true;
          } else if (d >= 0 && d < 0.16) {
            lift = -10 * (1 - d / 0.16);
          }
        }
        const handX = duckLocalX + 4;
        const handY = -6 - lift;

        // Motion-blur slap smear (ghost pass — NEVER mutates IK state!)
        if (slappingDown) {
          ctx.save();
          ctx.globalAlpha = 0.28;
          this._drawCartoonArm(ctx, -64, -52, (duckLocalX - 64) * 0.5, -92, handX, handY - 30, 1.12, 0.18, { isGhost: true, isReachGag: true });
          ctx.restore();
        }
        this._drawCartoonArm(ctx, -64, -52, (duckLocalX - 64) * 0.52, -74 - lift * 0.5, handX, handY, 1.12, 0.15, { isReachGag: true });
        this._drawCartoonArm(ctx, 64, -52, 92, -12, 68, 16);
        return;
      }

      // 2. PRIORITY PHYSICAL ACTION: Slapping or Kicking the GPU Chassis!
      const isRackSlapping =
        (this.rackAction.active && this.rackAction.mode === 'slap') ||
        (this.state === 'debugging' && !this.rackAction.active && (this.stateTime % 4.2) < 1.6);

      const isRackKicking =
        (this.rackAction.active && this.rackAction.mode === 'kick') ||
        (this.state === 'debugging' && !this.rackAction.active && (this.stateTime % 4.2) >= 1.6 && (this.stateTime % 4.2) < 3.2);

      if (isRackSlapping) {
        const localT = this.rackAction.active ? this.rackAction.t : (this.stateTime % 4.2);
        const slapHits = this.rackAction.active ? [0.44, 0.84, 1.24] : [0.55, 1.05];
        const rackLocalX = 768 - cx;
        let swing = 0;
        let smear = false;
        for (const st of slapHits) {
          const d = localT - st;
          if (d >= -0.26 && d < 0) {
            const u = (d + 0.26) / 0.26;
            swing = u < 0.65 ? -Math.sin((u / 0.65) * Math.PI * 0.5) : lerp(-1, 1, (u - 0.65) / 0.35);
            if (u >= 0.65) smear = true;
          } else if (d >= 0 && d < 0.18) {
            swing = 1 - (d / 0.18) * 0.55;
          }
        }
        const hx = lerp(rackLocalX - 66, rackLocalX + 4, (swing + 1) * 0.5);
        const hy = -132 - Math.max(0, -swing) * 34;

        if (smear) {
          ctx.save();
          ctx.globalAlpha = 0.26;
          this._drawCartoonArm(ctx, 64, -54, 108, -110, hx - 34, hy - 14, 1.15, -1.25, { isGhost: true, isReachGag: true });
          ctx.restore();
        }
        this._drawCartoonArm(ctx, -64, -52, -98, -14, -76, 12);
        this._drawCartoonArm(ctx, 64, -54, 110 + swing * 12, -108, hx, hy, 1.15, -1.35, { isReachGag: true });
        return;
      }

      if (isRackKicking) {
        this._drawCartoonArm(ctx, -64, -52, -104, -22, -88, 12);
        this._drawCartoonArm(ctx, 64, -52, 92, -32, 68, -6);
        return;
      }

      // Smug glasses push at the end of debugging cycle!
      if (this.state === 'debugging' && this.glassesPushTimer > 0.08) {
        this._drawCartoonArm(ctx, -64, -52, -94, -92, -52, -142);
        this._drawCartoonArm(ctx, 64, -52, 94, -10, 68, 16);
        return;
      }

      if (this.coffeeSipTimer > 0 && this.state === 'idle') {
        // Right hand raises the steaming coffee mug right up to lips!
        const lift = Math.sin(Math.min(1, (2.4 - this.coffeeSipTimer) / 0.45) * Math.PI * 0.5);
        const drop = this.coffeeSipTimer < 0.45 ? this.coffeeSipTimer / 0.45 : 1;
        const p = Math.min(lift, drop);
        const hx = lerp(104, 34, p);
        const hy = lerp(8, -98, p);
        this._drawCartoonArm(ctx, -64, -54, -94, -14, -68, 14);
        this._drawCartoonArm(ctx, 64, -54, 98, -32, hx, hy);
        const rh = this._getHandSocket('right', hx, hy);

        // Draw mug locked directly to right hand socket!
        ctx.save();
        ctx.translate(rh.x - 12, rh.y - 5);
        ctx.rotate(-0.32 * p);
        this._drawMugShape(ctx, 0, 0, 0.90);
        ctx.restore();
        return;
      }

      if (this.state === 'coding') {
        // TURBO BLUR KEYBOARD SMASH! Non-polluting ghost arms + blazing foreground hands!
        const fL = Math.sin(t * 36);
        const fR = Math.cos(t * 36);

        ctx.save();
        ctx.globalAlpha = 0.24;
        this._drawCartoonArm(ctx, -64, -52, -94, -6, -40, 24 - fL * 18, 1, null, { isGhost: true });
        this._drawCartoonArm(ctx, 64, -52, 94, -6, 40, 24 - fR * 18, 1, null, { isGhost: true });
        ctx.restore();

        this._drawCartoonArm(ctx, -64, -52, -90, -10, -36 + Math.sin(t * 14) * 14, 30 + fL * 15);
        this._drawCartoonArm(ctx, 64, -52, 90, -10, 36 + Math.cos(t * 14) * 14, 30 + fR * 15);
      } else if (this.state === 'thinking') {
        // Clean, non-crossing Thinking Pose:
        // Right hand gently rests under right chin; left hand either pushes glasses or rests on desk!
        this._drawCartoonArm(ctx, 64, -52, 90, -46, 28, -92 + Math.sin(t * 3) * 2.5);
        if (this.glassesPushTimer > 0.15) {
          this._drawCartoonArm(ctx, -64, -52, -94, -92, -52, -142);
        } else {
          this._drawCartoonArm(ctx, -64, -52, -94, -12, -66, 16);
        }
      } else if (this.state === 'searching') {
        // Right hand holds GIANT CARTOON MAGNIFYING GLASS in front of right eye!
        const mx = 30 + Math.sin(t * 3.2) * 7;
        const my = -144 + headY + Math.cos(t * 2.7) * 5;
        this._drawCartoonArm(ctx, -64, -52, -100, -16, -78 + Math.sin(t * 9) * 12, 14);
        this._drawCartoonArm(ctx, 64, -52, 104, -74, mx + 26, my + 34);
        const rh = this._getHandSocket('right', mx + 26, my + 34);
        const lensX = rh.x - 24;
        const lensY = rh.y - 32;

        // Magnifying Glass anchored cleanly to right hand!
        ctx.save();
        ctx.translate(lensX, lensY);
        ctx.lineCap = 'round';
        ctx.strokeStyle = INK;
        ctx.lineWidth = 15;
        ctx.beginPath();
        ctx.moveTo(16, 20);
        ctx.lineTo(32, 40);
        ctx.stroke();
        ctx.strokeStyle = '#B45309';
        ctx.lineWidth = 9;
        ctx.stroke();

        ctx.fillStyle = 'rgba(224, 242, 254, 0.85)';
        ctx.strokeStyle = '#64748B';
        ctx.lineWidth = 7;
        ctx.beginPath();
        ctx.arc(0, 0, 29, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
        ctx.strokeStyle = INK;
        ctx.lineWidth = 3;
        ctx.stroke();

        ctx.save();
        ctx.beginPath();
        ctx.arc(0, 0, 25, 0, Math.PI * 2);
        ctx.clip();
        ctx.fillStyle = '#FFFFFF';
        ctx.beginPath();
        ctx.ellipse(0, 2, 21, 17, 0, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = INK;
        ctx.beginPath();
        ctx.arc(Math.sin(t * 4) * 6, 2, 10.5, 0, Math.PI * 2);
        ctx.fill();
        ctx.fillStyle = '#FFFFFF';
        ctx.beginPath();
        ctx.arc(Math.sin(t * 4) * 6 - 3.5, -2, 3.8, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
        ctx.restore();
      } else if (this.state === 'listening') {
        this._drawCartoonArm(ctx, -64, -52, -104, -86, -80, -138 + Math.sin(t * 5) * 4);
        this._drawCartoonArm(ctx, 64, -52, 92, -12, 66, 16 + Math.sin(t * 10) * 5);
      } else if (this.state === 'waiting') {
        // Signature Permission-Approval Pose:
        // Left hand gently taps desk edge; right hand raises & waves a warm amber cartoon approval paddle ("批?")!
        // Works seamlessly across lab-leader, pixel-bot, and ALL deskmate.pack/v3 unified_chibi custom packs!
        const tapY = Math.abs(Math.sin(t * 6.5)) * -7;
        const waveX = Math.sin(t * 4.8) * 8;
        const waveY = Math.cos(t * 4.8) * 5;
        const handX = 104 + waveX;
        const handY = -136 + waveY;

        this._drawCartoonArm(ctx, -64, -52, -94, -14, -64, 14 + tapY);
        this._drawCartoonArm(ctx, 64, -52, 106, -84, handX, handY, 1.02, null, { handPose: 'open_palm' });
        const rh = this._getHandSocket('right', handX, handY);

        // Cartoon Approval Sign Paddle locked cleanly to right hand socket!
        const waitPulse = 0.5 + 0.5 * Math.sin(t * 6.0);
        ctx.save();
        ctx.translate(rh.x + 2, rh.y - 2);
        ctx.rotate(0.08 + Math.sin(t * 4.8) * 0.16);

        // Wooden paddle handle
        ctx.lineCap = 'round';
        ctx.strokeStyle = INK;
        ctx.lineWidth = 8.5;
        ctx.beginPath();
        ctx.moveTo(0, 12);
        ctx.lineTo(0, -24);
        ctx.stroke();
        ctx.strokeStyle = '#D97706';
        ctx.lineWidth = 4.2;
        ctx.stroke();

        // Soft pulsing warm amber halo behind the sign board
        ctx.save();
        ctx.shadowColor = `rgba(245, 158, 11, ${0.42 + waitPulse * 0.36})`;
        ctx.shadowBlur = 12 + waitPulse * 8;
        ctx.fillStyle = '#FFFBEB';
        ctx.strokeStyle = '#F59E0B';
        ctx.lineWidth = 4.2;
        roundRectPath(ctx, -31, -70, 62, 46, 13);
        ctx.fill();
        ctx.stroke();
        ctx.restore();

        // Crisp dark cartoon ink border around paddle board
        ctx.strokeStyle = INK;
        ctx.lineWidth = 2.6;
        roundRectPath(ctx, -31, -70, 62, 46, 13);
        ctx.stroke();

        // Warm amber top ribbon strip
        ctx.fillStyle = '#F59E0B';
        roundRectPath(ctx, -27, -66, 54, 13, 7);
        ctx.fill();

        // Tiny pulsing amber notification dot at top-right corner of paddle
        ctx.fillStyle = waitPulse > 0.45 ? '#FEF3C7' : '#FDE68A';
        ctx.beginPath();
        ctx.arc(20, -59.5, 3.2 + waitPulse * 1.1, 0, Math.PI * 2);
        ctx.fill();

        // Header text "ALLOW?" + bold centerpiece "批?"
        ctx.fillStyle = '#FFFFFF';
        ctx.font = '900 8.5px Consolas, sans-serif';
        ctx.textAlign = 'left';
        ctx.textBaseline = 'middle';
        ctx.fillText('ALLOW?', -21, -59.5);

        ctx.fillStyle = '#B45309';
        ctx.font = '900 19px "Microsoft YaHei", sans-serif';
        ctx.textAlign = 'center';
        ctx.fillText('批?', 1, -38);
        ctx.restore();
      } else if (this.state === 'speaking') {
        // Professor keynote gesture with wooden pointer stick locked to right hand socket!
        const wave = Math.sin(t * 6.5) * 18;
        this._drawCartoonArm(ctx, -64, -52, -92, -12, -66, 16);
        this._drawCartoonArm(ctx, 64, -52, 104, -78, 104, -114 + wave);
        const rh = this._getHandSocket('right', 104, -114 + wave);

        ctx.save();
        ctx.strokeStyle = '#B45309';
        ctx.lineWidth = 5;
        ctx.lineCap = 'round';
        ctx.beginPath();
        ctx.moveTo(rh.x, rh.y);
        ctx.lineTo(rh.x + 42, rh.y - 66 + wave * 0.35);
        ctx.stroke();
        ctx.fillStyle = '#EF4444';
        ctx.beginPath();
        ctx.arc(rh.x + 42, rh.y - 66 + wave * 0.35, 4.5, 0, Math.PI * 2);
        ctx.fill();
        ctx.restore();
      } else if (this.state === 'running') {
        // Holding cartoon wrench locked to right hand socket!
        const pump = Math.sin(t * 10) * 12;
        this._drawCartoonArm(ctx, -64, -52, -98, -46, -82, -84 - pump);
        this._drawCartoonArm(ctx, 64, -52, 104, -66, 104, -104 + pump);
        const rh = this._getHandSocket('right', 104, -104 + pump);

        ctx.save();
        ctx.translate(rh.x + 3, rh.y - 6);
        ctx.rotate(0.4 + Math.sin(t * 10) * 0.25);
        ctx.fillStyle = '#CBD5E1';
        ctx.strokeStyle = INK;
        ctx.lineWidth = 3;
        roundRectPath(ctx, -6, -34, 12, 42, 4);
        ctx.fill();
        ctx.stroke();
        ctx.beginPath();
        ctx.arc(0, -36, 13, 0.35 * Math.PI, 2.65 * Math.PI);
        ctx.fill();
        ctx.stroke();
        ctx.restore();
      } else if (this.state === 'success') {
        // BOTH ARMS UP VICTORY DANCE + pennant locked to right hand socket!
        const dL = Math.sin(t * 11) * 14;
        const dR = -dL;
        this._drawCartoonArm(ctx, -64, -52, -112, -106, -98, -164 + dL, 1.05, null, { handPose: 'open_palm' });
        this._drawCartoonArm(ctx, 64, -52, 112, -106, 98, -164 + dR, 1.05, null, { handPose: 'open_palm' });
        const rh = this._getHandSocket('right', 98, -164 + dR);

        ctx.save();
        ctx.translate(rh.x, rh.y - 2);
        ctx.rotate(Math.sin(t * 10) * 0.2);
        ctx.strokeStyle = INK;
        ctx.lineWidth = 4;
        ctx.beginPath();
        ctx.moveTo(0, 10);
        ctx.lineTo(0, -56);
        ctx.stroke();
        ctx.fillStyle = '#22C55E';
        ctx.beginPath();
        ctx.moveTo(0, -56);
        ctx.lineTo(54, -40);
        ctx.lineTo(0, -24);
        ctx.closePath();
        ctx.fill();
        ctx.lineWidth = 3;
        ctx.stroke();
        ctx.fillStyle = '#FFFFFF';
        ctx.font = 'bold 11px sans-serif';
        ctx.fillText('PASS!', 6, -36);
        ctx.restore();
      } else if (this.state === 'error') {
        // Classic Edvard Munch "The Scream" hands clamped cleanly to cheeks!
        const sh = Math.sin(t * 36) * 3.5;
        this._drawCartoonArm(ctx, -64, -52, -102, -94, -64 + sh, -124, 1.05, null, { handPose: 'open_palm' });
        this._drawCartoonArm(ctx, 64, -52, 102, -94, 64 - sh, -124, 1.05, null, { handPose: 'open_palm' });
      } else if (this.state === 'sleeping') {
        // Arms folded comfortably on desk like a pillow
        this._drawCartoonArm(ctx, -64, -44, -86, -2, -24, 16, 1, null, { allowCenter: true });
        this._drawCartoonArm(ctx, 64, -44, 86, -2, 24, 16, 1, null, { allowCenter: true });
      } else {
        // Relaxed idle arms resting comfortably on desk
        this._drawCartoonArm(ctx, -64, -54, -94, -12, -66, 16);
        this._drawCartoonArm(ctx, 64, -54, 94, -12, 66, 16);
      }
    }

    _drawKickingLegIfActive(ctx, rig) {
      const isKickAction = this.rackAction.active && this.rackAction.mode === 'kick';
      const debugPhase = this.stateTime % 4.2;
      const isDebugKick = this.state === 'debugging' && !this.rackAction.active && debugPhase >= 1.6 && debugPhase < 3.2;
      if (!isKickAction && !isDebugKick) return;

      const localT = isKickAction ? this.rackAction.t : (debugPhase - 1.6);
      const kickHits = isKickAction ? [0.58, 1.22] : [0.58];

      // Compute kick extension curve (0 = tucked/chambered, 1 = FULL FLYING KICK INTO GPU CHASSIS!)
      let ext = 0;
      let speedBlur = false;
      for (const kt of kickHits) {
        const d = localT - kt;
        if (d >= -0.34 && d < 0) {
          const u = (d + 0.34) / 0.34;
          ext = u < 0.65 ? -0.25 * Math.sin((u / 0.65) * Math.PI) : lerp(0, 1, (u - 0.65) / 0.35);
          if (u >= 0.65) speedBlur = true;
        } else if (d >= 0 && d < 0.26) {
          ext = Math.max(0, 1 - d / 0.26);
        }
      }

      const hipX = rig.cx + 18;
      const hipY = 432 + rig.bodyY;
      const footX = lerp(rig.cx + 68, 756, clamp(ext, -0.3, 1));
      const footY = lerp(420, 344, clamp(ext, 0, 1));
      const kneeX = lerp(hipX + 26, (hipX + footX) * 0.5, clamp(ext, 0, 1));
      const kneeY = lerp(374, (hipY + footY) * 0.5 - 12, clamp(ext, 0, 1));

      ctx.save();
      ctx.lineCap = 'round';
      ctx.lineJoin = 'round';

      // Comic kick motion lines when extending!
      if (speedBlur || ext > 0.65) {
        ctx.strokeStyle = 'rgba(250, 204, 21, 0.85)';
        ctx.lineWidth = 4;
        for (let i = -1; i <= 1; i++) {
          ctx.beginPath();
          ctx.moveTo(footX - 95, footY + i * 16);
          ctx.lineTo(footX - 30, footY + i * 11);
          ctx.stroke();
        }
      }

      // Cartoon trouser leg (dark navy slacks with thick black ink outline)
      ctx.strokeStyle = INK;
      ctx.lineWidth = 40;
      ctx.beginPath();
      ctx.moveTo(hipX, hipY);
      ctx.quadraticCurveTo(kneeX, kneeY, footX - 10, footY + 4);
      ctx.stroke();

      ctx.strokeStyle = '#1E293B';
      ctx.lineWidth = 30;
      ctx.beginPath();
      ctx.moveTo(hipX, hipY);
      ctx.quadraticCurveTo(kneeX, kneeY, footX - 10, footY + 4);
      ctx.stroke();

      // White athletic sock cuff
      ctx.fillStyle = '#F8FAFC';
      ctx.strokeStyle = INK;
      ctx.lineWidth = 3.2;
      ctx.beginPath();
      ctx.arc(footX - 12, footY + 3, 13, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();

      // Chunky red-and-white cartoon sneaker slamming SOLE-FIRST into GPU chassis!
      ctx.save();
      ctx.translate(footX, footY);
      ctx.rotate(-0.22 * clamp(ext, 0, 1));

      // Shoe upper (red sneaker)
      ctx.fillStyle = '#EF4444';
      ctx.strokeStyle = INK;
      ctx.lineWidth = 3.8;
      roundRectPath(ctx, -20, -24, 30, 44, 12);
      ctx.fill();
      ctx.stroke();

      // Thick white rubber sole facing right (hitting the GPU chassis!)
      ctx.fillStyle = '#FFFFFF';
      roundRectPath(ctx, 4, -26, 13, 48, 5);
      ctx.fill();
      ctx.stroke();

      // Sneaker laces accent
      ctx.strokeStyle = '#FFFFFF';
      ctx.lineWidth = 2.6;
      ctx.beginPath();
      ctx.moveTo(-12, -8);
      ctx.lineTo(-2, -11);
      ctx.moveTo(-12, 2);
      ctx.lineTo(-2, -1);
      ctx.stroke();

      ctx.restore();
      ctx.restore();
    }

    _drawDeskAndProps(ctx, padX = 0, padY = 0) {
      ctx.save();

      const dx = -padX;
      const dw = W + padX * 2;
      const backbone = global.SCENE_BACKBONES && global.SCENE_BACKBONES[this.sceneId];
      const deskPal = (backbone && backbone.desk) || {
        top1: '#E8C699', top2: '#D5AA78', front: '#B58555', grain: 'rgba(110, 68, 30, 0.22)'
      };

      // Scene-Matched Desk Surface extended seamlessly edge-to-edge (zero vertical side seams!)
      const deskGrad = ctx.createLinearGradient(0, 422, 0, 472);
      deskGrad.addColorStop(0, deskPal.top1);
      deskGrad.addColorStop(1, deskPal.top2);
      ctx.fillStyle = deskGrad;
      ctx.fillRect(dx, 422, dw, 50);

      ctx.strokeStyle = INK;
      ctx.lineWidth = 4.4;
      ctx.beginPath();
      ctx.moveTo(dx, 422);
      ctx.lineTo(dx + dw, 422);
      ctx.stroke();

      // Desk front panel with subtle depth shadow under lip (extended seamlessly across full width & bottom)
      ctx.fillStyle = deskPal.front;
      ctx.fillRect(dx, 472, dw, 108 + padY);
      ctx.fillStyle = 'rgba(22, 22, 26, 0.16)';
      ctx.fillRect(dx, 472, dw, 10);
      ctx.beginPath();
      ctx.moveTo(dx, 472);
      ctx.lineTo(dx + dw, 472);
      ctx.stroke();

      // Optional subtle glowing accent strip along desk lip for sci-fi / cyber / magic scenes
      if (deskPal.neonEdge) {
        ctx.save();
        ctx.strokeStyle = deskPal.neonEdge;
        ctx.globalAlpha = 0.65;
        ctx.lineWidth = 2.6;
        ctx.beginPath();
        ctx.moveTo(dx, 474);
        ctx.lineTo(dx + dw, 474);
        ctx.stroke();
        ctx.restore();
      }

      // Subtle desk surface grain / accent lines
      ctx.strokeStyle = deskPal.grain || 'rgba(110, 68, 30, 0.22)';
      ctx.lineWidth = 2.4;
      ctx.beginPath();
      ctx.moveTo(30, 444);
      ctx.lineTo(240, 444);
      ctx.moveTo(710, 448);
      ctx.lineTo(920, 448);
      ctx.stroke();

      const useLegacyLab = !backbone || backbone.useLegacyDesk;

      if (useLegacyLab) {
        // Grounded soft contact shadows under Lab desk props
        ctx.save();
        ctx.fillStyle = 'rgba(65, 38, 16, 0.19)';
        const shadows = [
          [164, 438, 52, 8],
          [294, 448, 24, 6],
          [344, 480, 18, 5],
          [498, 487, 130, 8],
          [646, 446, 22, 6],
          [728, 446, 36, 7],
          [886, 450, 32, 8]
        ];
        for (const [sx, sy, rx, ry] of shadows) {
          ctx.beginPath();
          ctx.ellipse(sx, sy, rx, ry, 0, 0, Math.PI * 2);
          ctx.fill();
        }
        ctx.restore();

        // 1. Left Angled Code/Status Monitor
        this._drawLeftMonitor(ctx);
        // 2. Cute Yellow Rubber Duck Debugger!
        this._drawRubberDuck(ctx, 294, 434);
        // 3. Mechanical RGB Keyboard + Mouse
        this._drawKeyboardAndMouse(ctx);
        // 4. Steaming Lab Coffee Mug (hidden from desk when sipping)
        if (this.coffeeSipTimer <= 0) {
          this._drawMugShape(ctx, 646, 424, 1.0);
        }
        // 5. Stack of Research Papers
        this._drawPaperStack(ctx, 728, 434);
        // 6. Articulated Cartoon Desk Lamp on right side
        this._drawDeskLamp(ctx, 886, 436);
      } else {
        // Bespoke Scene Backbone Props + Compact Monitor + Keyboard!
        ctx.save();
        ctx.fillStyle = 'rgba(28, 18, 12, 0.22)';
        ctx.beginPath();
        ctx.ellipse(164, 438, 52, 8, 0, 0, Math.PI * 2);
        ctx.ellipse(498, 487, 130, 8, 0, 0, Math.PI * 2);
        for (const p of (backbone.props || [])) {
          if (typeof p.x === 'number' && typeof p.y === 'number' && p.y > 400) {
            ctx.moveTo(p.x + 26, p.y + 18);
            ctx.ellipse(p.x, p.y + 18, 26, 7, 0, 0, Math.PI * 2);
          }
        }
        ctx.fill();
        ctx.restore();

        // Keep left status monitor (displays live Agent progress/code!) & center keyboard
        this._drawLeftMonitor(ctx);
        this._drawKeyboardAndMouse(ctx);

        // Render all 3 bespoke interactive props native to this scene!
        if (typeof global.drawSceneProp === 'function') {
          for (const prop of (backbone.props || [])) {
            const b = this.propBounce[prop.id] || 0;
            global.drawSceneProp(ctx, this, prop, b, this.time);
          }
        }
      }

      ctx.restore();
    }

    _drawLeftMonitor(ctx) {
      const x = 62, y = 266, w = 204, h = 142;
      ctx.save();

      // Monitor stand
      ctx.fillStyle = '#475569';
      ctx.strokeStyle = INK;
      ctx.lineWidth = 3.8;
      ctx.fillRect(x + 84, y + h - 4, 34, 34);
      ctx.strokeRect(x + 84, y + h - 4, 34, 34);
      roundRectPath(ctx, x + 52, y + h + 22, 98, 14, 6);
      ctx.fill();
      ctx.stroke();

      // Outer monitor bezel
      ctx.fillStyle = '#1E293B';
      roundRectPath(ctx, x, y, w, h, 14);
      ctx.fill();
      ctx.stroke();

      // Inner glowing screen
      const sx = x + 12, sy = y + 12, sw = w - 24, sh = h - 24;
      ctx.save();
      roundRectPath(ctx, sx, sy, sw, sh, 6);
      ctx.clip();

      if (this.state === 'error') {
        // BSOD!
        ctx.fillStyle = '#1D4ED8';
        ctx.fillRect(sx, sy, sw, sh);
        ctx.fillStyle = '#FFFFFF';
        ctx.font = 'bold 30px Consolas, monospace';
        ctx.fillText(':(', sx + 14, sy + 42);
        ctx.font = 'bold 12px Consolas, monospace';
        ctx.fillText('FATAL: CUDA OOM', sx + 14, sy + 68);
        ctx.fillText('ERR_LAB_ON_FIRE', sx + 14, sy + 88);
        ctx.fillText('REBOOTING...', sx + 14, sy + 106);
      } else if (this.state === 'success') {
        ctx.fillStyle = '#064E3B';
        ctx.fillRect(sx, sy, sw, sh);
        ctx.fillStyle = '#34D399';
        ctx.font = '900 42px sans-serif';
        ctx.textAlign = 'center';
        ctx.fillText('✓', sx + sw / 2, sy + 64);
        ctx.font = 'bold 15px Consolas, monospace';
        ctx.fillText('ALL PASSED!', sx + sw / 2, sy + 96);
      } else if (this.state === 'waiting') {
        // Warm amber approval prompt screen on desk laptop!
        ctx.fillStyle = '#1F1609';
        ctx.fillRect(sx, sy, sw, sh);
        const wp = 0.5 + 0.5 * Math.sin(this.time * 6.0);
        ctx.fillStyle = '#FBBF24';
        ctx.font = 'bold 12px Consolas, monospace';
        ctx.textAlign = 'left';
        ctx.fillText('PERMISSION REQ', sx + 12, sy + 26);
        ctx.fillStyle = '#FDE68A';
        ctx.font = 'bold 11px Consolas, monospace';
        ctx.fillText('> WAITING USER...', sx + 12, sy + 48);

        // Glowing pulsing [ ALLOW ? ] button
        ctx.fillStyle = `rgba(245, 158, 11, ${0.72 + wp * 0.28})`;
        roundRectPath(ctx, sx + 22, sy + 64, sw - 44, 28, 7);
        ctx.fill();
        ctx.fillStyle = '#1F1609';
        ctx.font = '900 13px Consolas, monospace';
        ctx.textAlign = 'center';
        ctx.fillText('[ ALLOW ? ]', sx + sw / 2, sy + 82);
        ctx.textAlign = 'left';
      } else if (this.state === 'listening') {
        // Live dancing audio equalizer!
        ctx.fillStyle = '#0B1726';
        ctx.fillRect(sx, sy, sw, sh);
        const bars = 12;
        for (let i = 0; i < bars; i++) {
          const bh = 14 + Math.abs(Math.sin(this.time * 8 + i * 0.7)) * 68;
          ctx.fillStyle = i % 2 === 0 ? '#10B981' : '#34D399';
          roundRectPath(ctx, sx + 12 + i * 13.2, sy + sh - 14 - bh, 9, bh, 4);
          ctx.fill();
        }
      } else if (this.state === 'reading') {
        ctx.fillStyle = '#0C1A2A';
        ctx.fillRect(sx, sy, sw, sh);
        ctx.fillStyle = '#38BDF8';
        ctx.font = 'bold 12px Consolas, monospace';
        ctx.fillText('DOC ANALYZER v2', sx + 12, sy + 24);
        const scanRow = Math.floor(this.time * 4) % 5;
        for (let r = 0; r < 5; r++) {
          const ry = sy + 36 + r * 15;
          if (r === scanRow) {
            ctx.fillStyle = 'rgba(56, 189, 248, 0.28)';
            ctx.fillRect(sx + 8, ry - 2, sw - 16, 12);
          }
          ctx.fillStyle = r === scanRow ? '#7DD3FC' : '#64748B';
          roundRectPath(ctx, sx + 14 + (r % 2) * 10, ry + 1, 70 + ((r * 29) % 75), 6, 3);
          ctx.fill();
        }
      } else if (this.state === 'debugging') {
        ctx.fillStyle = '#1C1410';
        ctx.fillRect(sx, sy, sw, sh);
        ctx.fillStyle = '#FB923C';
        ctx.font = 'bold 13px Consolas, monospace';
        ctx.fillText('DEBUGGING BUG...', sx + 12, sy + 28);
        ctx.fillStyle = '#FACC15';
        ctx.font = 'bold 12px Consolas, monospace';
        ctx.fillText('> PERCUSSIVE FIX', sx + 12, sy + 54);
        ctx.fillStyle = '#34D399';
        const dots = '.'.repeat(1 + (Math.floor(this.time * 4) % 3));
        ctx.fillText(`> KICK CHASSIS${dots}`, sx + 12, sy + 78);
        ctx.fillStyle = '#38BDF8';
        ctx.fillText('> STATUS: HEALING', sx + 12, sy + 102);
      } else if (this.state === 'running') {
        ctx.fillStyle = '#111827';
        ctx.fillRect(sx, sy, sw, sh);
        ctx.fillStyle = '#F59E0B';
        ctx.font = 'bold 13px Consolas, monospace';
        ctx.fillText('RUNNING TASK...', sx + 12, sy + 30);

        // Animated progress bar
        ctx.strokeStyle = '#4B5563';
        ctx.lineWidth = 2;
        roundRectPath(ctx, sx + 12, sy + 48, sw - 24, 22, 6);
        ctx.stroke();
        ctx.fillStyle = '#F59E0B';
        roundRectPath(ctx, sx + 15, sy + 51, ((sw - 30) * this.progress) / 100, 16, 4);
        ctx.fill();

        ctx.fillStyle = '#9CA3AF';
        ctx.font = 'bold 12px Consolas, monospace';
        ctx.fillText(`PROGRESS: ${Math.round(this.progress)}%`, sx + 12, sy + 94);
      } else if (this.state === 'sleeping') {
        // Retro bouncing Zzz screensaver!
        ctx.fillStyle = '#090D1F';
        ctx.fillRect(sx, sy, sw, sh);
        ctx.fillStyle = '#818CF8';
        ctx.font = '900 20px "Comic Sans MS", sans-serif';
        ctx.fillText('Zzz', sx + this.dvd.x, sy + this.dvd.y);
      } else {
        // Scrolling colorful code lines (hyper-speed in coding!)
        ctx.fillStyle = '#0F172A';
        ctx.fillRect(sx, sy, sw, sh);
        const speed = this.state === 'coding' ? 75 : this.state === 'searching' ? 50 : 12;
        const colors = ['#38BDF8', '#A78BFA', '#34D399', '#FBBF24', '#F472B6'];
        for (let row = 0; row < 10; row++) {
          const ry = ((row * 16 - this.time * speed) % 160 + 160) % 160 - 16;
          const indent = (row % 3) * 14;
          const lw = 38 + ((row * 37) % 88);
          ctx.fillStyle = colors[row % colors.length];
          roundRectPath(ctx, sx + 12 + indent, sy + ry, lw, 7, 3);
          ctx.fill();
        }
      }

      ctx.restore();
      ctx.restore();
    }

    _drawRubberDuck(ctx, x, y) {
      ctx.save();
      const bounce = Math.abs(Math.sin(this.duckBounce * Math.PI * 2)) * 18 * this.duckBounce;
      const discoHop = this.danceTimer > 0 ? Math.abs(Math.sin(this.time * 11)) * 14 : 0;
      const idleBob = this.state === 'success' ? Math.abs(Math.sin(this.time * 9)) * 10 : Math.sin(this.time * 2.8) * 1.5;

      // Dramatic pancake squash-and-stretch when slapped by his hand!
      let sx = 1;
      let sy = 1;
      if (this.duckSquash > 0.01) {
        const s = this.duckSquash;
        sx = 1 + s * 0.52;
        sy = 1 - s * 0.48;
      } else if (this.duckBounce > 0.15) {
        sx = 0.88;
        sy = 1.15;
      }

      // Anchor bottom of duck on the desk surface so it squashes flat downward!
      ctx.translate(x, y + 14 - bounce * (1 - this.duckSquash) - discoHop - idleBob);
      if (this.danceTimer > 0) ctx.rotate(Math.sin(this.time * 11) * 0.16);
      ctx.scale(sx, sy);
      ctx.translate(0, -14);

      // Duck body
      ctx.fillStyle = '#FACC15';
      ctx.strokeStyle = INK;
      ctx.lineWidth = 3.2;
      ctx.beginPath();
      ctx.ellipse(0, 0, 22, 14, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();

      // Duck head
      ctx.beginPath();
      ctx.arc(10, -16, 13, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();

      // Wing curve
      ctx.beginPath();
      ctx.arc(-4, 0, 9, 0.1 * Math.PI, 0.9 * Math.PI);
      ctx.stroke();

      // Orange beak
      ctx.fillStyle = '#F97316';
      ctx.beginPath();
      ctx.ellipse(23, -14, 8, 4.5, 0.1, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();

      // Eye or Deal-With-It sunglasses in success mode!
      if (this.state === 'success') {
        ctx.fillStyle = '#111827';
        ctx.fillRect(6, -21, 14, 6);
        ctx.fillStyle = '#FFFFFF';
        ctx.fillRect(8, -20, 3, 2);
      } else {
        ctx.fillStyle = INK;
        ctx.beginPath();
        ctx.arc(14, -18, 2.5, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.restore();
    }

    _drawKeyboardAndMouse(ctx) {
      // Character faces the viewer -> character's RIGHT hand is on screen LEFT, and spacebar faces character (top row r===0)!
      const kx = 374, ky = 440, kw = 248, kh = 46;
      ctx.save();

      // Keyboard slab (trapezoid perspective)
      ctx.fillStyle = '#334155';
      ctx.strokeStyle = INK;
      ctx.lineWidth = 3.8;
      ctx.beginPath();
      ctx.moveTo(kx + 12, ky);
      ctx.lineTo(kx + kw - 12, ky);
      ctx.lineTo(kx + kw, ky + kh);
      ctx.lineTo(kx, ky + kh);
      ctx.closePath();
      ctx.fill();
      ctx.stroke();

      // RGB underglow strip in coding / running
      if (this.state === 'coding' || this.state === 'running') {
        const hue = (this.time * 160) % 360;
        ctx.strokeStyle = `hsl(${hue}, 95%, 60%)`;
        ctx.lineWidth = 4;
        ctx.beginPath();
        ctx.moveTo(kx + 4, ky + kh + 2);
        ctx.lineTo(kx + kw - 4, ky + kh + 2);
        ctx.stroke();
      }

      // Keycaps grid (spacebar on row 0 closest to the character!)
      for (let r = 0; r < 3; r++) {
        const cols = r === 0 ? 7 : 10;
        for (let c = 0; c < cols; c++) {
          const pressed = this.state === 'coding' && ((Math.floor(this.time * 24) + r * 5 + c * 3) % 7 === 0);
          const kwCell = r === 0 && c === 3 ? 58 : 18;
          let cx = kx + 18 + c * 21.5;
          if (r === 0 && c > 3) cx += 40;
          const cy = ky + 7 + r * 12 + (pressed ? 2 : 0);
          ctx.fillStyle = pressed ? '#38BDF8' : '#E2E8F0';
          ctx.strokeStyle = INK;
          ctx.lineWidth = 1.6;
          roundRectPath(ctx, cx, cy, kwCell, 8.5, 2.5);
          ctx.fill();
          ctx.stroke();
        }
      }

      // Wireless Mouse on character's RIGHT-hand side (screen left of keyboard), buttons facing forward!
      ctx.fillStyle = '#F8FAFC';
      ctx.strokeStyle = INK;
      ctx.lineWidth = 3.2;
      ctx.beginPath();
      ctx.ellipse(344, 464, 15, 20, -0.14, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();
      // Left/right click divider facing forward (toward viewer / away from character's palm)
      ctx.beginPath();
      ctx.moveTo(342, 483);
      ctx.lineTo(344, 468);
      ctx.stroke();
      // Subtle scroll wheel
      ctx.fillStyle = '#64748B';
      roundRectPath(ctx, 341.5, 471, 3.5, 7, 1.5);
      ctx.fill();

      ctx.restore();
    }

    _drawMugShape(ctx, x, y, sc = 1) {
      ctx.save();
      ctx.translate(x, y);
      ctx.scale(sc, sc);

      // Handle
      ctx.strokeStyle = INK;
      ctx.lineWidth = 5;
      ctx.beginPath();
      ctx.arc(17, 2, 10, -Math.PI * 0.45, Math.PI * 0.45);
      ctx.stroke();

      // Mug body
      ctx.fillStyle = '#FFFBEB';
      ctx.strokeStyle = INK;
      ctx.lineWidth = 3.5;
      roundRectPath(ctx, -18, -18, 36, 40, 6);
      ctx.fill();
      ctx.stroke();

      // Coffee liquid rim
      ctx.fillStyle = '#6F4E37';
      ctx.beginPath();
      ctx.ellipse(0, -16, 15, 4.5, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.lineWidth = 2;
      ctx.stroke();

      // Funny label
      ctx.fillStyle = '#EF4444';
      ctx.font = '900 11px "Comic Sans MS", sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText('续命', 0, 9);

      ctx.restore();
    }

    _drawPaperStack(ctx, x, y) {
      ctx.save();
      ctx.translate(x, y);
      for (let i = 0; i < 3; i++) {
        ctx.save();
        ctx.rotate((i - 1) * 0.08);
        ctx.fillStyle = '#FFFFFF';
        ctx.strokeStyle = INK;
        ctx.lineWidth = 2.6;
        ctx.fillRect(-30, -8 - i * 4, 60, 22);
        ctx.strokeRect(-30, -8 - i * 4, 60, 22);
        ctx.restore();
      }
      ctx.fillStyle = '#94A3B8';
      ctx.fillRect(-18, -10, 32, 3);
      ctx.fillRect(-18, -4, 24, 3);
      ctx.restore();
    }

    _drawDeskLamp(ctx, x, y) {
      ctx.save();
      ctx.translate(x, y);
      ctx.strokeStyle = INK;
      ctx.lineWidth = 3.8;

      // Base
      ctx.fillStyle = '#F59E0B';
      ctx.beginPath();
      ctx.ellipse(0, 12, 28, 10, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();

      // Articulated arm
      ctx.lineWidth = 7;
      ctx.lineCap = 'round';
      ctx.beginPath();
      ctx.moveTo(0, 8);
      ctx.lineTo(20, -48);
      ctx.lineTo(-20, -98);
      ctx.stroke();
      ctx.strokeStyle = '#FBBF24';
      ctx.lineWidth = 3.5;
      ctx.stroke();

      // Lamp shade pointing toward desk/character
      ctx.save();
      ctx.translate(-22, -98);
      ctx.rotate(-0.45);
      ctx.fillStyle = '#F59E0B';
      ctx.strokeStyle = INK;
      ctx.lineWidth = 3.5;
      ctx.beginPath();
      ctx.moveTo(-14, -12);
      ctx.lineTo(14, -12);
      ctx.lineTo(26, 18);
      ctx.lineTo(-26, 18);
      ctx.closePath();
      ctx.fill();
      ctx.stroke();
      ctx.restore();

      ctx.restore();
    }

    setTimeOfDayOverride(hourOrNull) {
      this._debugHourOverride = (typeof hourOrNull === 'number' && Number.isFinite(hourOrNull)) ? hourOrNull : null;
      this._circadianRefreshTimer = 0;
      this._circadianTarget = computeCircadianTheme(this._debugHourOverride);
      this.theme = { ...this._circadianTarget };
    }

    getCircadianTheme() {
      return { ...this.theme };
    }

    _drawCircadianBackdropBrightness(ctx, rx = 0, ry = 0, rw = W, rh = H) {
      const dark = clamp(this.theme.ambientDark || 0, 0, 1);
      const warm = clamp(this.theme.warmTint || 0, 0, 1);
      const lift = clamp(this.theme.brightLift || 0, 0, 1);
      const isAiLab = this.sceneId === 'ai-lab' && !this._getActivePack(this.sceneId);
      const isDarkScene = DARK_BACKDROP_SCENES.has(this.sceneId);

      ctx.save();

      // 1. Midday / bright daytime luminance lift (keeps noon noticeably crisp & sunny across all scenes)
      if (lift > 0.01) {
        const liftScale = isAiLab ? 0.16 : isDarkScene ? 0.42 : 0.30;
        const grad = ctx.createLinearGradient(0, ry, 0, ry + rh);
        grad.addColorStop(0, isDarkScene
          ? `rgba(232, 244, 255, ${(lift * liftScale).toFixed(3)})`
          : `rgba(255, 253, 240, ${(lift * liftScale).toFixed(3)})`);
        grad.addColorStop(1, isDarkScene
          ? `rgba(232, 244, 255, ${(lift * liftScale * 0.35).toFixed(3)})`
          : `rgba(255, 253, 240, ${(lift * liftScale * 0.30).toFixed(3)})`);
        ctx.fillStyle = grad;
        ctx.fillRect(rx, ry, rw, rh);
      }

      // 2. Sunrise & Golden-Hour Sunset warm sunlight sheen
      if (warm > 0.01) {
        const warmScale = isAiLab ? 0.18 : isDarkScene ? 0.15 : 0.24;
        const grad = ctx.createLinearGradient(0, ry, 0, ry + rh);
        grad.addColorStop(0, `rgba(255, 162, 88, ${(warm * warmScale).toFixed(3)})`);
        grad.addColorStop(0.65, `rgba(255, 198, 128, ${(warm * warmScale * 0.55).toFixed(3)})`);
        grad.addColorStop(1, `rgba(255, 212, 152, ${(warm * warmScale * 0.25).toFixed(3)})`);
        ctx.fillStyle = grad;
        ctx.fillRect(rx, ry, rw, rh);
      }

      // 3. Evening & Night circadian dimming veil (bright scenes dim richly; inherently dark scenes stay crisp)
      if (dark > 0.02) {
        const darkScale = isAiLab ? 0.22 : isDarkScene ? 0.26 : 0.56;
        ctx.fillStyle = `rgba(11, 18, 42, ${(dark * darkScale).toFixed(3)})`;
        ctx.fillRect(rx, ry, rw, rh);
      }

      ctx.restore();
    }

    _drawLightingOverlay(ctx, rx = 0, ry = 0, rw = W, rh = H) {
      ctx.save();

      // Subtle cohesive foreground circadian tint so character & desk sit naturally inside day/night room lighting
      const dark = clamp(this.theme.ambientDark || 0, 0, 1);
      const warm = clamp(this.theme.warmTint || 0, 0, 1);
      const lamp = clamp(this.theme.lampAlpha || 0, 0, 1);

      if (dark > 0.02) {
        ctx.fillStyle = `rgba(10, 16, 38, ${(dark * 0.20).toFixed(3)})`;
        ctx.fillRect(rx, ry, rw, rh);
      }

      if (warm > 0.05) {
        ctx.fillStyle = `rgba(255, 184, 112, ${(warm * 0.06).toFixed(3)})`;
        ctx.fillRect(rx, ry, rw, rh);
      }

      // Warm cozy desk lamp light cone at dusk & night (only on scenes that feature the desk lamp)
      const hasLegacyDesk = !this._getActivePack(this.sceneId) && this.sceneId === 'ai-lab';
      if (lamp > 0.02 && hasLegacyDesk) {
        const grad = ctx.createRadialGradient(840, 355, 18, 660, 420, 320);
        grad.addColorStop(0, `rgba(255, 224, 130, ${(0.34 * lamp).toFixed(3)})`);
        grad.addColorStop(1, 'rgba(255, 224, 130, 0)');
        ctx.fillStyle = grad;
        ctx.beginPath();
        ctx.moveTo(852, 342);
        ctx.lineTo(440, 560);
        ctx.lineTo(940, 560);
        ctx.closePath();
        ctx.fill();
      }

      // Localized pulsing siren beacon glow around the wall alarm prop on error (does not tint room background!)
      const hasSirenProp = !this._getActivePack(this.sceneId)
        && (this.sceneId === 'ai-lab' || this.sceneId === 'cyber-tokyo' || this.sceneId === 'space-station');
      if (this.state === 'error' && hasSirenProp) {
        const pulse = 0.28 + 0.34 * Math.sin(this.time * 16);
        const halo = ctx.createRadialGradient(860, 62, 6, 860, 62, 86);
        halo.addColorStop(0, `rgba(255, 42, 64, ${pulse.toFixed(3)})`);
        halo.addColorStop(1, 'rgba(255, 42, 64, 0)');
        ctx.fillStyle = halo;
        ctx.beginPath();
        ctx.arc(860, 62, 86, 0, Math.PI * 2);
        ctx.fill();
      }

      ctx.restore();
    }

    _drawParticles(ctx) {
      ctx.save();
      for (const p of this.particles) {
        const alpha = clamp(p.life / p.maxLife, 0, 1);
        ctx.save();
        ctx.globalAlpha = alpha;

        if (p.kind === 'confetti') {
          ctx.translate(p.x, p.y);
          ctx.rotate(p.rot);
          ctx.fillStyle = p.color;
          ctx.fillRect(-p.w / 2, -p.h / 2, p.w, p.h);
        } else if (p.kind === 'spark') {
          ctx.fillStyle = p.color;
          ctx.beginPath();
          ctx.arc(p.x, p.y, p.size, 0, Math.PI * 2);
          ctx.fill();
        } else if (p.kind === 'keycap') {
          ctx.translate(p.x, p.y);
          ctx.rotate(p.rot);
          ctx.fillStyle = '#F8FAFC';
          ctx.strokeStyle = INK;
          ctx.lineWidth = 2.2;
          roundRectPath(ctx, -14, -10, 28, 20, 4);
          ctx.fill();
          ctx.stroke();
          ctx.fillStyle = INK;
          ctx.font = 'bold 10px Consolas, monospace';
          ctx.textAlign = 'center';
          ctx.fillText(p.label, 0, 4);
        } else if (p.kind === 'paper') {
          ctx.translate(p.x, p.y);
          ctx.rotate(p.rot);
          ctx.fillStyle = '#FFFFFF';
          ctx.strokeStyle = INK;
          ctx.lineWidth = 2;
          ctx.fillRect(-14, -18, 28, 36);
          ctx.strokeRect(-14, -18, 28, 36);
          ctx.fillStyle = '#94A3B8';
          ctx.fillRect(-9, -10, 18, 2.5);
          ctx.fillRect(-9, -4, 14, 2.5);
          ctx.fillRect(-9, 2, 16, 2.5);
        } else if (p.kind === 'smoke') {
          ctx.fillStyle = 'rgba(51, 65, 85, 0.72)';
          ctx.strokeStyle = 'rgba(15, 23, 42, 0.5)';
          ctx.lineWidth = 2;
          ctx.beginPath();
          ctx.arc(p.x, p.y, p.size, 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();
        } else if (p.kind === 'steam') {
          ctx.strokeStyle = 'rgba(255, 255, 255, 0.75)';
          ctx.lineWidth = 3;
          ctx.lineCap = 'round';
          ctx.beginPath();
          ctx.arc(p.x, p.y, p.size, 0, Math.PI * 1.2);
          ctx.stroke();
        } else if (p.kind === 'sweat') {
          ctx.fillStyle = '#38BDF8';
          ctx.strokeStyle = INK;
          ctx.lineWidth = 2;
          ctx.beginPath();
          ctx.moveTo(p.x, p.y - 8);
          ctx.quadraticCurveTo(p.x + 7, p.y + 4, p.x, p.y + 8);
          ctx.quadraticCurveTo(p.x - 7, p.y + 4, p.x, p.y - 8);
          ctx.fill();
          ctx.stroke();
        } else if (p.kind === 'zzz') {
          ctx.fillStyle = '#A5B4FC';
          ctx.strokeStyle = INK;
          ctx.lineWidth = 3;
          ctx.font = `900 ${Math.round(p.size)}px "Comic Sans MS", sans-serif`;
          ctx.strokeText('Z', p.x, p.y);
          ctx.fillText('Z', p.x, p.y);
        } else if (p.kind === 'text') {
          ctx.font = '900 20px "Comic Sans MS", "Microsoft YaHei", sans-serif';
          ctx.strokeStyle = '#FFFFFF';
          ctx.lineWidth = 4;
          ctx.strokeText(p.text, p.x, p.y);
          ctx.fillStyle = p.color;
          ctx.fillText(p.text, p.x, p.y);
        } else if (p.kind === 'impact') {
          // Comic manga impact starburst ("啪!" / "DUANG!!" / "哐!")
          const progress = 1 - p.life / p.maxLife;
          const sc = 0.55 + Math.sin(Math.min(1, progress * 2.2) * Math.PI * 0.5) * 0.65;
          ctx.translate(p.x, p.y);
          ctx.scale(sc, sc);
          const spikes = 10;
          ctx.fillStyle = p.color;
          ctx.strokeStyle = INK;
          ctx.lineWidth = 3;
          ctx.beginPath();
          for (let s = 0; s < spikes * 2; s++) {
            const ang = (s / (spikes * 2)) * Math.PI * 2;
            const rad = s % 2 === 0 ? p.radius : p.radius * 0.48;
            const sx = Math.cos(ang) * rad;
            const sy = Math.sin(ang) * rad;
            if (s === 0) ctx.moveTo(sx, sy);
            else ctx.lineTo(sx, sy);
          }
          ctx.closePath();
          ctx.fill();
          ctx.stroke();

          ctx.fillStyle = '#FFFFFF';
          ctx.strokeStyle = INK;
          ctx.lineWidth = 3.5;
          ctx.font = '900 17px "Comic Sans MS", "Microsoft YaHei", sans-serif';
          ctx.textAlign = 'center';
          ctx.textBaseline = 'middle';
          ctx.strokeText(p.label, 0, 1);
          ctx.fillText(p.label, 0, 1);
        } else if (p.kind === 'ripple') {
          const u = 1 - p.life / p.maxLife;
          ctx.strokeStyle = p.color;
          ctx.lineWidth = 3 * (1 - u);
          ctx.beginPath();
          ctx.arc(p.x, p.y, 6 + u * p.maxR, 0, Math.PI * 2);
          ctx.stroke();
        } else if (p.kind === 'shockwave') {
          const u = 1 - p.life / p.maxLife;
          ctx.strokeStyle = p.color;
          ctx.lineWidth = 5 * (1 - u);
          ctx.beginPath();
          ctx.arc(p.x, p.y, 10 + u * p.maxR, 0, Math.PI * 2);
          ctx.stroke();
        } else if (p.kind === 'cloud_puff') {
          ctx.fillStyle = '#FFFFFF';
          ctx.strokeStyle = 'rgba(22, 22, 26, 0.45)';
          ctx.lineWidth = 2;
          ctx.beginPath();
          ctx.arc(p.x, p.y, p.size * (0.6 + alpha * 0.5), 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();
        } else if (p.kind === 'heart') {
          // Hand-drawn glossy pink cartoon heart with crisp outline!
          const s = p.size;
          const sway = Math.sin(this.time * 5 + p.phase) * 4;
          ctx.translate(p.x + sway, p.y);
          ctx.fillStyle = '#F472B6';
          ctx.strokeStyle = INK;
          ctx.lineWidth = 2.2;
          ctx.beginPath();
          ctx.moveTo(0, s * 0.65);
          ctx.bezierCurveTo(-s * 1.15, -s * 0.1, -s * 0.75, -s * 1.05, 0, -s * 0.35);
          ctx.bezierCurveTo(s * 0.75, -s * 1.05, s * 1.15, -s * 0.1, 0, s * 0.65);
          ctx.closePath();
          ctx.fill();
          ctx.stroke();
          // Gloss highlight dot
          ctx.fillStyle = '#FFFFFF';
          ctx.beginPath();
          ctx.arc(-s * 0.32, -s * 0.32, s * 0.16, 0, Math.PI * 2);
          ctx.fill();
        } else if (p.kind === 'orb') {
          const u = clamp(p.t, 0, 1);
          const ox = lerp(p.fromX, p.toX, u);
          const oy = lerp(p.fromY, p.toY, u) - Math.sin(u * Math.PI) * 58;
          ctx.fillStyle = p.color;
          ctx.shadowColor = p.color;
          ctx.shadowBlur = 12;
          ctx.beginPath();
          ctx.arc(ox, oy, 6.5, 0, Math.PI * 2);
          ctx.fill();
        }

        ctx.restore();
      }
      ctx.restore();
    }

    _drawVictoryBanner(ctx) {
      const drop = clamp(this.stateTime * 4, 0, 1);
      const y = lerp(-70, 16, 1 - Math.pow(1 - drop, 3));
      ctx.save();
      ctx.translate(W / 2, y);

      ctx.fillStyle = '#22C55E';
      ctx.strokeStyle = INK;
      ctx.lineWidth = 4;
      roundRectPath(ctx, -185, 0, 370, 44, 22);
      ctx.fill();
      ctx.stroke();

      ctx.fillStyle = '#FFFFFF';
      ctx.font = '900 20px "Microsoft YaHei", sans-serif';
      ctx.textAlign = 'center';
      ctx.fillText('🎉 MISSION COMPLETE · 一次通过！ 🎉', 0, 29);
      ctx.restore();
    }

    _drawSpeechBubble(ctx) {
      const text = this.bubble.text.slice(0, Math.ceil(this.bubble.shownChars));
      if (!text) return;

      ctx.save();
      ctx.font = 'bold 16px "Microsoft YaHei", "PingFang SC", sans-serif';

      // Wrap text cleanly with newline support & strict max-3-lines cap so speech bubble never obscures character
      const maxWidth = 264;
      const maxLines = 3;
      const lines = [];
      let truncated = false;
      const paragraphs = text.split('\n');
      for (let p = 0; p < paragraphs.length; p++) {
        const para = paragraphs[p].replace(/\s+/g, ' ').trim();
        if (!para) continue;
        let current = '';
        for (const ch of para) {
          const test = current + ch;
          if (ctx.measureText(test).width > maxWidth && current.length > 0) {
            lines.push(current);
            if (lines.length >= maxLines) {
              truncated = true;
              current = '';
              break;
            }
            current = ch;
          } else {
            current = test;
          }
        }
        if (truncated) break;
        if (current) {
          lines.push(current);
          if (lines.length >= maxLines && p < paragraphs.length - 1) {
            truncated = true;
            break;
          }
        }
      }
      if (lines.length === 0) {
        ctx.restore();
        return;
      }
      if (truncated) {
        let last = lines[lines.length - 1];
        while (last.length > 2 && ctx.measureText(last + '…').width > maxWidth) {
          last = last.slice(0, -1);
        }
        lines[lines.length - 1] = last.replace(/[….,，、:：]+$/, '') + '…';
      }

      const lineH = 22;
      const padX = 16;
      const padY = 12;
      let boxW = 0;
      for (const ln of lines) {
        boxW = Math.max(boxW, ctx.measureText(ln).width);
      }
      boxW = Math.max(90, boxW + padX * 2);
      const boxH = lines.length * lineH + padY * 2;

      // Anchor near top-right of character's head (shifts left when scooted right or raising the right-hand approval paddle!)
      const placeLeft = this.charX > 540 || this.state === 'waiting';
      const hasClouds = this.modules.sessionClouds && this.sessions.length > 0;
      const anchorX = placeLeft ? this.charX - boxW - 86 : (this.state === 'success' ? this.charX + 108 : this.charX + 90);
      const anchorY = hasClouds ? 242 : (this.state === 'success' ? 186 : 162);
      const minTop = hasClouds ? 148 : (this.state === 'success' ? 68 : 18);
      const bx = clamp(anchorX, 24, W - boxW - 24);
      const by = clamp(anchorY - boxH, minTop, 255);

      ctx.translate(bx, by + boxH);
      ctx.scale(this.bubble.scale, this.bubble.scale);
      ctx.translate(-bx, -(by + boxH));

      // Comic drop shadow
      ctx.fillStyle = 'rgba(22, 22, 26, 0.22)';
      roundRectPath(ctx, bx + 5, by + 5, boxW, boxH, 16);
      ctx.fill();

      // Bubble body
      ctx.fillStyle = '#FFFFFF';
      ctx.strokeStyle = INK;
      ctx.lineWidth = 3.5;
      roundRectPath(ctx, bx, by, boxW, boxH, 16);
      ctx.fill();
      ctx.stroke();

      // Seamless comic tail pointing toward his mouth/head (flips side when placed left!)
      const tailLeft = placeLeft ? bx + boxW - 42 : bx + 18;
      const tailRight = placeLeft ? bx + boxW - 18 : bx + 42;
      const tailTipX = placeLeft ? bx + boxW + 12 : bx - 12;
      ctx.beginPath();
      ctx.moveTo(tailLeft, by + boxH - 4);
      ctx.lineTo(tailTipX, by + boxH + 18);
      ctx.lineTo(tailRight, by + boxH - 4);
      ctx.closePath();
      ctx.fillStyle = '#FFFFFF';
      ctx.fill();

      ctx.beginPath();
      ctx.moveTo(tailLeft + 2, by + boxH);
      ctx.lineTo(tailTipX, by + boxH + 18);
      ctx.lineTo(tailRight - 2, by + boxH);
      ctx.stroke();

      // Text
      ctx.fillStyle = INK;
      ctx.textBaseline = 'top';
      lines.forEach((ln, idx) => {
        ctx.fillText(ln, bx + padX, by + padY + idx * lineH);
      });

      ctx.restore();
    }

    _drawPomodoroBadge(ctx) {
      const rem = Math.max(0, Math.ceil(this.pomodoro.remainingSec));
      const mm = String(Math.floor(rem / 60)).padStart(2, '0');
      const ss = String(rem % 60).padStart(2, '0');
      const label = `🍅 ${mm}:${ss}`;
      ctx.save();
      ctx.font = '900 14px "Segoe UI", "Microsoft YaHei", monospace';
      const w = Math.max(96, ctx.measureText(label).width + 26);
      const h = 32;
      const x = W - w - 18;
      const y = 14;

      ctx.fillStyle = 'rgba(22, 22, 26, 0.22)';
      roundRectPath(ctx, x + 2, y + 3, w, h, 16);
      ctx.fill();

      ctx.fillStyle = 'rgba(255, 250, 245, 0.94)';
      ctx.strokeStyle = '#EF4444';
      ctx.lineWidth = 2.6;
      roundRectPath(ctx, x, y, w, h, 16);
      ctx.fill();
      ctx.stroke();

      ctx.fillStyle = '#B91C1C';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(label, x + w * 0.5, y + h * 0.5 + 0.5);
      ctx.restore();
    }

    _drawCloudShape(ctx, x, y, w, h, fill, stroke, lineWidth = 2.8, glowColor = null, glowBlur = 0) {
      // Refined single-contour Soft-Chibi cloud card (smooth integrated top scallop, ZERO overlapping orb shadows!)
      ctx.save();
      const r = Math.min(22, h * 0.36);

      const traceUnifiedCloud = () => {
        ctx.beginPath();
        ctx.moveTo(x + r, y);
        // Gentle integrated cloud crown along top edge (subtle soft dome, never clips top!)
        ctx.lineTo(x + w * 0.24, y);
        ctx.quadraticCurveTo(x + w * 0.35, y - 9, x + w * 0.48, y - 7);
        ctx.quadraticCurveTo(x + w * 0.62, y - 10, x + w * 0.74, y);
        ctx.lineTo(x + w - r, y);
        ctx.arcTo(x + w, y, x + w, y + r, r);
        ctx.lineTo(x + w, y + h - r);
        ctx.arcTo(x + w, y + h, x + w - r, y + h, r);
        ctx.lineTo(x + r, y + h);
        ctx.arcTo(x, y + h, x, y + h - r, r);
        ctx.lineTo(x, y + r);
        ctx.arcTo(x, y, x + r, y, r);
        ctx.closePath();
      };

      // 1. Clean unified drop shadow + optional active focus halo (applied ONCE on single unified path!)
      ctx.save();
      if (glowColor && glowBlur > 0) {
        ctx.shadowColor = glowColor;
        ctx.shadowBlur = glowBlur;
      } else {
        ctx.shadowColor = 'rgba(22, 22, 26, 0.16)';
        ctx.shadowBlur = 10;
        ctx.shadowOffsetY = 4;
      }
      traceUnifiedCloud();
      ctx.fillStyle = fill;
      ctx.fill();
      ctx.restore();

      // 2. Subtle inner top gloss sheen for studio editorial depth
      ctx.save();
      traceUnifiedCloud();
      ctx.clip();
      const gloss = ctx.createLinearGradient(0, y - 8, 0, y + h * 0.55);
      gloss.addColorStop(0, 'rgba(255, 255, 255, 0.72)');
      gloss.addColorStop(1, 'rgba(255, 255, 255, 0)');
      ctx.fillStyle = gloss;
      ctx.fillRect(x - 2, y - 12, w + 4, h * 0.6);
      ctx.restore();

      // 3. Crisp single-pass outer outline
      traceUnifiedCloud();
      ctx.strokeStyle = stroke;
      ctx.lineWidth = lineWidth;
      ctx.lineJoin = 'round';
      ctx.stroke();

      ctx.restore();
    }

    _drawSessionClouds(ctx) {
      // Compute crisp arced positions above his head; draw in ascending zOrder so focused cloud floats ON TOP!
      const list = this.sessions;
      const n = list.length;
      if (n === 0) {
        this.cloudRects = [];
        return;
      }

      // Deterministic slot index by stable session ID sorting so clouds don't teleport when zOrder changes!
      const stableOrder = list.slice().sort((a, b) => String(a.id).localeCompare(String(b.id)));
      const slotMap = {};
      const cloudW = n >= 5 ? Math.max(156, Math.floor((W - 44) / n) - 8) : (n >= 4 ? 218 : 254);
      const cloudH = 62;
      const spacing = n === 1 ? 0 : Math.min(266, (W - cloudW - 36) / Math.max(1, n - 1));
      const startX = W * 0.5 - ((n - 1) * spacing) * 0.5;

      stableOrder.forEach((s, idx) => {
        const cx = n === 1 ? this.charX : startX + idx * spacing;
        const arcY = n === 1 ? 30 : (idx % 2 === 0 ? 28 : 66);
        slotMap[s.id] = {
          x: clamp(cx - cloudW * 0.5, 18, W - cloudW - 18),
          y: arcY
        };
      });

      this.cloudRects = [];

      // Render in zOrder ascending -> active/clicked cloud ALWAYS renders last (frontmost & elevated!)
      for (let i = 0; i < list.length; i++) {
        const sess = list[i];
        const targetPos = slotMap[sess.id] || { x: 360, y: 34 };
        if (!this.cloudPosMap[sess.id]) {
          this.cloudPosMap[sess.id] = { x: targetPos.x, y: targetPos.y + 16 };
        }
        this.cloudPosMap[sess.id].x = lerp(this.cloudPosMap[sess.id].x, targetPos.x, 0.18);
        this.cloudPosMap[sess.id].y = lerp(this.cloudPosMap[sess.id].y, targetPos.y, 0.18);

        const isActive = sess.id === this.activeSessionId;
        const isHovered = sess.id === this.hoveredSessionId;
        const isCompleted = sess.status === 'completed';
        const isError = sess.status === 'error';
        const isWaiting = sess.state === 'waiting' && !isCompleted && !isError;
        const isQueued = sess.status === 'queued' || !!sess.queued;
        const meta = global.AVATAR_STATES[sess.state] || global.AVATAR_STATES.idle;
        const waitPulse = isWaiting ? (0.5 + 0.5 * Math.sin(this.time * 5.2)) : 0;

        const bob = Math.sin(this.time * 2.2 + i * 1.4) * 2.8;
        const liftY = (isActive ? -5 : 0) + (isHovered ? -2.5 : 0) + (isWaiting ? -2.5 - waitPulse * 2.5 : 0);
        const sc = this.cloudScaleMap[sess.id] ?? 1.0;

        const x = this.cloudPosMap[sess.id].x;
        const y = this.cloudPosMap[sess.id].y + bob + liftY;
        const cx = x + cloudW * 0.5;
        const cy = y + cloudH * 0.5;

        // Record hitbox in exact draw order (hit-test iterates in reverse!)
        this.cloudRects.push({ x, y: y - 10, w: cloudW, h: cloudH + 14, session: sess });

        ctx.save();
        ctx.translate(cx, cy);
        ctx.scale(sc, sc);
        ctx.translate(-cx, -cy);

        // Delicate thought-cloud trail dots pointing down toward character's head
        const headTargetX = this.charX;
        const headTargetY = 172;
        ctx.fillStyle = isCompleted ? '#DCFCE7' : (isWaiting || isQueued) ? '#FEF3C7' : '#FFFFFF';
        ctx.strokeStyle = isCompleted ? '#16A34A' : isWaiting ? '#F59E0B' : isQueued ? '#D97706' : '#3A2B28';
        ctx.lineWidth = 2.0;
        for (const frac of [0.20, 0.38]) {
          const dx = lerp(cx, headTargetX, frac);
          const dy = lerp(y + cloudH, headTargetY, frac);
          const dr = frac < 0.3 ? 5.2 : 3.4;
          ctx.beginPath();
          ctx.arc(dx, dy, dr, 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();
        }

        const cloudFill = isCompleted
          ? '#ECFDF5'
          : isError
          ? '#FEF2F2'
          : (isWaiting || isQueued)
          ? '#FFFBEB'
          : (isActive ? 'rgba(255,255,255,0.97)' : 'rgba(255,255,255,0.92)');
        const cloudStroke = isCompleted
          ? '#16A34A'
          : isError
          ? '#EF4444'
          : isWaiting
          ? '#F59E0B'
          : isQueued
          ? '#D97706'
          : (isActive ? (meta.color || '#3A2B28') : '#3A2B28');

        const glowCol = isWaiting
          ? `rgba(245, 158, 11, ${(0.34 + waitPulse * 0.34).toFixed(2)})`
          : (isActive || isHovered)
          ? (isCompleted ? 'rgba(34, 197, 94, 0.42)' : isQueued ? 'rgba(245, 158, 11, 0.42)' : `${meta.color || '#38BDF8'}55`)
          : null;
        const strokeW = isWaiting ? (2.8 + waitPulse * 0.9) : (isActive ? 2.8 : 2.3);
        const shadowBlur = isWaiting ? (12 + waitPulse * 8) : (isActive ? 14 : (isHovered ? 10 : 0));
        this._drawCloudShape(ctx, x, y, cloudW, cloudH, cloudFill, cloudStroke, strokeW, glowCol, shadowBlur);

        // Status tag pill on top-right of cloud (measured first so title cleanly avoids overlapping it!)
        const tagText = isCompleted
          ? '✓ 点收起'
          : isError
          ? '报错'
          : isWaiting
          ? '🔔 待批准'
          : isQueued
          ? '排队·右键'
          : (isActive ? '前置中' : '运行中');
        const tagBg = isCompleted
          ? '#22C55E'
          : isError
          ? '#EF4444'
          : isWaiting
          ? (waitPulse > 0.5 ? '#F59E0B' : '#D97706')
          : isQueued
          ? '#F59E0B'
          : (isActive ? meta.color : '#64748B');
        ctx.font = '800 10px "Microsoft YaHei", sans-serif';
        const tw = ctx.measureText(tagText).width + 12;
        ctx.fillStyle = tagBg;
        roundRectPath(ctx, x + cloudW - tw - 12, y + 11, tw, 18, 9);
        ctx.fill();
        ctx.textAlign = 'left';
        ctx.textBaseline = 'middle';
        ctx.fillStyle = '#FFFFFF';
        ctx.fillText(tagText, x + cloudW - tw - 6, y + 20);

        // Header line: [State Icon] Session Title (pixel-width clipped to never overlap tag pill!)
        ctx.fillStyle = '#1E1B24';
        ctx.font = '900 13px "Microsoft YaHei", sans-serif';
        const maxTitleW = cloudW - tw - 34;
        const cleanTitle = String(sess.turnSummary || sess.title || '会话').trim();
        let titleText = `${isQueued ? '📥' : meta.icon} ${cleanTitle}`;
        while (titleText.length > 4 && ctx.measureText(titleText).width > maxTitleW) {
          titleText = titleText.slice(0, -2) + '…';
        }
        ctx.fillText(titleText, x + 14, y + 20);

        // Concise brief line (deduplicate if brief merely repeats the title!)
        ctx.fillStyle = isCompleted ? '#15803D' : isWaiting ? '#B45309' : isQueued ? '#92400E' : '#475569';
        ctx.font = '700 11.5px "Microsoft YaHei", sans-serif';
        let rawBrief = String(sess.brief || sess.message || '').trim().replace(/^【[^】]{1,28}】\s*/, '');
        const normTitle = cleanTitle.replace(/[….\s]/g, '');
        const normBrief = rawBrief.replace(/^[^\u4e00-\u9fa5A-Za-z0-9]+/, '').replace(/[….\s]/g, '');
        if (!rawBrief || (normTitle.length >= 4 && normBrief.startsWith(normTitle.slice(0, 6)))) {
          rawBrief = isCompleted
            ? '任务已完成 · 点击收起气泡'
            : isWaiting
            ? '等待你的批准 · 点我直跳审批'
            : isQueued
            ? '等待 Agent 接管 · 右键可取消'
            : `${meta.label}中 · ${isActive ? '实时同步' : '点击前置查看'}`;
        }
        const maxBriefW = cloudW - 28;
        let briefText = rawBrief;
        while (briefText.length > 5 && ctx.measureText(briefText).width > maxBriefW) {
          briefText = briefText.slice(0, -2) + '…';
        }
        ctx.fillText(briefText, x + 14, y + 43);

        // Tiny progress bar when running with progress > 0
        if (!isCompleted && sess.progress > 0) {
          ctx.fillStyle = '#E2E8F0';
          roundRectPath(ctx, x + 14, y + cloudH - 8, cloudW - 28, 3.5, 2);
          ctx.fill();
          ctx.fillStyle = meta.color || '#38BDF8';
          roundRectPath(ctx, x + 14, y + cloudH - 8, ((cloudW - 28) * clamp(sess.progress, 0, 100)) / 100, 3.5, 2);
          ctx.fill();
        }

        ctx.restore();
      }
    }

    _drawDiscoOverlay(ctx) {
      const t = this.time;
      ctx.save();
      // Rotating translucent RGB disco beams across the lab
      const colors = ['rgba(236,72,153,0.18)', 'rgba(56,189,248,0.18)', 'rgba(250,204,21,0.18)', 'rgba(168,85,247,0.18)'];
      for (let i = 0; i < 4; i++) {
        ctx.save();
        ctx.translate(W * 0.5, 42);
        ctx.rotate(Math.sin(t * 3 + i * 1.6) * 0.9);
        ctx.fillStyle = colors[i];
        ctx.beginPath();
        ctx.moveTo(0, 0);
        ctx.lineTo(-95, 560);
        ctx.lineTo(95, 560);
        ctx.closePath();
        ctx.fill();
        ctx.restore();
      }

      // Hanging spinning cartoon Disco Ball from ceiling!
      const drop = clamp((4.6 - this.danceTimer) * 4, 0, 1);
      const by = lerp(-45, 52, drop);
      ctx.strokeStyle = INK;
      ctx.lineWidth = 4;
      ctx.beginPath();
      ctx.moveTo(W * 0.5, 0);
      ctx.lineTo(W * 0.5, by - 26);
      ctx.stroke();

      ctx.fillStyle = '#E2E8F0';
      ctx.beginPath();
      ctx.arc(W * 0.5, by, 26, 0, Math.PI * 2);
      ctx.fill();
      ctx.stroke();

      // Mirror tile shimmer
      for (let r = -1; r <= 1; r++) {
        for (let c = -2; c <= 2; c++) {
          const sx = W * 0.5 + ((c * 10 + Math.floor(t * 18)) % 36) - 18;
          const sy = by + r * 9;
          if (Math.hypot(sx - W * 0.5, sy - by) < 21) {
            ctx.fillStyle = (c + r) % 2 === 0 ? '#FFFFFF' : '#38BDF8';
            ctx.fillRect(sx - 3, sy - 3, 6, 6);
          }
        }
      }
      ctx.restore();
    }

    _drawFileDropZoneOverlay(ctx) {
      ctx.save();
      ctx.fillStyle = 'rgba(14, 165, 233, 0.14)';
      ctx.fillRect(0, 0, W, H);
      ctx.strokeStyle = '#0284C7';
      ctx.lineWidth = 6;
      ctx.setLineDash([16, 10]);
      roundRectPath(ctx, 16, 16, W - 32, H - 32, 22);
      ctx.stroke();
      ctx.setLineDash([]);

      // Big friendly comic banner
      ctx.fillStyle = '#0EA5E9';
      ctx.strokeStyle = INK;
      ctx.lineWidth = 3.8;
      roundRectPath(ctx, W * 0.5 - 210, 22, 420, 48, 24);
      ctx.fill();
      ctx.stroke();
      ctx.fillStyle = '#FFFFFF';
      ctx.font = '900 18px "Microsoft YaHei", sans-serif';
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText('📄 松手投喂文件！马上启动阅读分析~', W * 0.5, 46);
      ctx.restore();
    }
  }

  LabAvatarScene.computeCircadianTheme = computeCircadianTheme;
  global.LabAvatarScene = LabAvatarScene;
})(window);

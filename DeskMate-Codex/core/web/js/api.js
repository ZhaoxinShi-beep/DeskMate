/**
 * DeskMate - Unified State Bridge, Open Pack Protocol, Modular Toggles & Apple-Style Onboarding
 */
(function (global) {
  'use strict';

  const CHARACTER_CATALOG = [
    { id: 'lab-leader', name: '实验室老大', short: '老大', icon: '🧑‍🔬', tag: '经典写实', aura: '#2563eb', bg: 'linear-gradient(155deg, #ffffff 0%, #eff6ff 100%)' },
    { id: 'pixel-bot', name: '像素机器', short: '像素机', icon: '🤖', tag: '复古CRT', aura: '#06b6d4', bg: 'linear-gradient(155deg, #f7feff 0%, #cffafe 100%)' },
    { id: 'custom', name: '上传头像', short: '传头像', icon: '➕', tag: '本地图片', aura: '#7c3aed', bg: 'linear-gradient(155deg, #fcfaff 0%, #ede9fe 100%)' }
  ];

  const SCENE_CATALOG = [
    { id: 'ai-lab', name: 'AI 实验室', short: '实验室', icon: '🔬', tag: 'GPU炼丹', aura: '#2563eb', bg: 'linear-gradient(155deg, #ffffff 0%, #dbeafe 100%)' },
    { id: 'cozy-dorm', name: '深夜宿舍', short: '宿舍', icon: '🌙', tag: '暖灯黑胶', aura: '#f59e0b', bg: 'linear-gradient(155deg, #fffdf5 0%, #fef3c7 100%)' },
    { id: 'cyber-tokyo', name: '赛博东京', short: '赛博', icon: '🌆', tag: '霓虹骇客', aura: '#ec4899', bg: 'linear-gradient(155deg, #fff5fb 0%, #fce7f3 100%)' },
    { id: 'zen-cafe', name: '海边咖啡馆', short: '咖啡馆', icon: '☕', tag: '招财甜点', aura: '#0ea5e9', bg: 'linear-gradient(155deg, #f5fcff 0%, #e0f2fe 100%)' },
    { id: 'space-station', name: '轨道空间站', short: '空间站', icon: '🚀', tag: '失重星图', aura: '#4f46e5', bg: 'linear-gradient(155deg, #f8f9ff 0%, #e0e7ff 100%)' },
    { id: 'bamboo-study', name: '竹林书房', short: '竹林', icon: '🎋', tag: '品茗挥毫', aura: '#10b981', bg: 'linear-gradient(155deg, #f5fdf9 0%, #d1fae5 100%)' },
    { id: 'pixel-arcade', name: '像素街机厅', short: '街机厅', icon: '🕹️', tag: '摇杆扭蛋', aura: '#a855f7', bg: 'linear-gradient(155deg, #fcf7ff 0%, #f3e8ff 100%)' },
    { id: 'sunlit-garden', name: '阳光温室', short: '温室', icon: '🌿', tag: '浇花逗蝶', aura: '#84cc16', bg: 'linear-gradient(155deg, #f9fef4 0%, #ecfccb 100%)' },
    { id: 'magic-study', name: '魔法书斋', short: '魔法屋', icon: '🪄', tag: '魔药水晶', aura: '#8b5cf6', bg: 'linear-gradient(155deg, #faf5ff 0%, #e9d5ff 100%)' },
    { id: 'starry-camp', name: '星空露营', short: '露营', icon: '🏕️', tag: '篝火吉他', aura: '#f97316', bg: 'linear-gradient(155deg, #fff7ed 0%, #fed7aa 100%)' },
    { id: 'snow-onsen', name: '雪夜温泉', short: '雪夜', icon: '❄️', tag: '抹茶暖炉', aura: '#38bdf8', bg: 'linear-gradient(155deg, #f0f9ff 0%, #bae6fd 100%)' },
    { id: 'cat-cafe', name: '暖阳猫咖', short: '猫咖', icon: '🐾', tag: '逗猫毛球', aura: '#fb7185', bg: 'linear-gradient(155deg, #fff1f2 0%, #fecdd3 100%)' },
    { id: 'custom', name: '上传壁纸', short: '传背景', icon: '🖼️', tag: '本地图片', aura: '#7c3aed', bg: 'linear-gradient(155deg, #fcfaff 0%, #ede9fe 100%)' }
  ];

  const MODULE_CATALOG = [
    { key: 'workStates', label: '⚡ Agent 工作状态联动' },
    { key: 'sessionClouds', label: '☁️ 真实多会话云朵' },
    { key: 'physicalGags', label: '🎮 趣味物理互动' },
    { key: 'fileDrop', label: '📄 拖入文件研读' },
    { key: 'pomodoro', label: '🍅 番茄专注钟' },
    { key: 'stickyNote', label: '📌 白板置顶便签' },
    { key: 'sfx', label: '🔊 卡通交互音效' }
  ];

  const DEFAULT_MODULES = {
    workStates: true,
    sessionClouds: true,
    physicalGags: true,
    fileDrop: true,
    pomodoro: true,
    stickyNote: true,
    sfx: true
  };

  const HELLO_GREETINGS = ['你好', 'Hello', 'こんにちは', 'Bonjour', 'DeskMate'];

  function escapeHtml(val) {
    return String(val == null ? '' : val)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function safeImgUrl(val) {
    const s = String(val == null ? '' : val).trim();
    if (!s) return '';
    if (/^(data:image\/|https?:\/\/|\/api\/)/i.test(s)) return escapeHtml(s);
    return '';
  }

  class AgentAvatarController {
    constructor() {
      this.sfx = new global.CartoonSFX();
      this.snakeAudio = global.PetSnakeAudio ? new global.PetSnakeAudio() : null;
      this.canvas = document.getElementById('avatar-canvas');
      this.snakeCanvas = document.getElementById('snake-canvas');
      this.scene = new global.LabAvatarScene(this.canvas, this.sfx);
      this.snakeScene = (this.snakeCanvas && global.PetSnakeScene)
        ? new global.PetSnakeScene(this.snakeCanvas, this.snakeAudio)
        : null;

      this.appMode = 'work';
      this._snakeSliderSaveTimer = null;

      this.demoRunning = false;
      this.demoTimer = null;
      this.demoIndex = 0;
      this.listeners = new Set();
      this.hubOrigin = '';
      this.pendingDrop = null;
      this.packs = [];

      this.config = {
        onboardingCompleted: false,
        appMode: 'work',
        character: 'lab-leader',
        scene: 'ai-lab',
        customAvatar: null,
        customScene: null,
        stickyNote: '',
        dnd: false,
        opacity: 1.0,
        sound: true,
        snakeSkin: 'cat',
        snakeScene: 'meadow',
        snakeDifficulty: 'normal',
        snakeBgmVol: 0.45,
        snakeSfxVol: 0.65,
        snakeMasterVol: 0.80,
        snakeMuted: false,
        snakeHighScores: {},
        modules: Object.assign({}, DEFAULT_MODULES)
      };
      this.obStep = 0;
      this.obHelloTimer = null;
      this.forceOnboardingParam = false;
      this._onboardingAutoOpened = false;
      this.carouselIdx = { char: 0, scene: 0 };
      this._carouselKeySig = { char: '', scene: '' };
      this.useRawUpload = false;
      this.pendingOverwritePackId = { char: null, scene: null };
      this.customStylize = {
        char: { status: 'idle', packId: null, refPreview: null, resultUrl: null, resultName: '', startedAt: 0, justRevealed: false },
        scene: { status: 'idle', packId: null, refPreview: null, resultUrl: null, resultName: '', startedAt: 0, justRevealed: false }
      };
      this._stylizeTickTimer = null;
      this._stylizePollTimer = null;

      this.scene.onSessionClick = (session) => this._handleSessionCloudClick(session);
      this.scene.onSessionContextMenu = (session, clientX, clientY) => this._openSessionContextMenu(session, clientX, clientY);
      this._ctxMenuSession = null;

      this._initUI();
      this._initSessionContextMenu();
      this._initTactileFeedback();
      this._initRightDock();
      this._initSnakeModeControls();
      this._initOnboarding();
      this._initCustomUploaders();
      this._initExternalBridge();
      this._initFileDropAndPaste();
      this._applyInitialParams();
      this._initLiveHubBridge();
    }

    // =========================================================================
    // Public Unified State API (exposed on window.DeskMate & window.AgentAvatar)
    // =========================================================================

    setState(state, options = {}) {
      if (!global.AVATAR_STATES[state]) {
        console.warn(`[DeskMate] Unknown state: "${state}". Valid:`, global.STATE_ORDER);
        return false;
      }
      if (this.config.modules && this.config.modules.workStates === false && !options._manual && state !== 'idle') {
        return false;
      }
      if (!options._fromDemo && this.demoRunning) {
        this.stopDemo();
      }
      const ok = this.scene.setState(state, options);
      if (ok) {
        this._syncUIState(state);
        this._emit({ type: 'stateChange', state, options });
      }
      return ok;
    }

    setMessage(text, durationSec = 5.5, force = false) {
      this.scene.setMessage(text, durationSec, force);
      this._emit({ type: 'message', text });
    }

    triggerReaction(type) {
      this.scene.triggerReaction(type);
      this._emit({ type: 'reaction', reaction: type });
    }

    playCustomAnimation(spec) {
      return this.scene.playCustomAnimation(spec);
    }

    getState() {
      return {
        state: this.scene.state,
        meta: global.AVATAR_STATES[this.scene.state],
        progress: Math.round(this.scene.progress),
        message: this.scene.bubble.text,
        demoRunning: this.demoRunning,
        config: Object.assign({}, this.config),
        packs: this.packs.slice()
      };
    }

    listStates() {
      return global.STATE_ORDER.map((id) => ({
        id,
        label: global.AVATAR_STATES[id].label,
        en: global.AVATAR_STATES[id].en,
        icon: global.AVATAR_STATES[id].icon
      }));
    }

    setCompactMode(enabled) {
      document.body.classList.toggle('widget-mode', !!enabled);
      const btn = document.getElementById('btn-widget-mode');
      if (btn) btn.classList.toggle('active', !!enabled);
      setTimeout(() => {
        this.scene.resize();
        if (this.snakeScene) this.snakeScene.resize();
      }, 40);
    }

    setAppMode(mode, persist = true, silent = false) {
      const target = (mode === 'snake' && this.snakeScene) ? 'snake' : 'work';
      const changed = this.appMode !== target;
      this.appMode = target;
      this.config.appMode = target;
      const isSnake = target === 'snake';

      document.body.classList.toggle('snake-mode', isSnake);
      this._syncSnakeSceneBodyClass();

      if (isSnake) {
        if (this.demoRunning) this.stopDemo();
        this.scene.pause();
        this.snakeScene.start();
        this._syncSnakePhaseBodyClass(this.snakeScene.phase || 'ready');
        this._updateAmbientAgentPill(this.scene.state, null, false);
        this._syncSnakeControlsUI();
      } else {
        if (this.snakeScene) this.snakeScene.stop();
        this._syncSnakePhaseBodyClass(null);
        this.scene.resume();
        this._clearSnakeWorkAlert();
      }

      document.querySelectorAll('[data-app-mode]').forEach((el) => {
        el.classList.toggle('active', el.dataset.appMode === target);
      });
      const workSec = document.getElementById('rd-work-section');
      const snakeSec = document.getElementById('rd-snake-section');
      if (workSec) workSec.classList.toggle('active', !isSnake);
      if (snakeSec) snakeSec.classList.toggle('active', isSnake);

      const topToggle = document.getElementById('btn-mode-toggle');
      if (topToggle) {
        topToggle.textContent = isSnake ? '💼 返回工作模式 (M)' : '🐍 萌宠贪吃蛇 (M)';
        topToggle.classList.toggle('active', isSnake);
      }

      if (changed && !silent) {
        if (this.sfx) this.sfx.playModeSwitch(isSnake);
        this.showToast(isSnake ? '🐍 萌宠贪吃蛇 · 按空格暂停设置' : '💼 工作模式');
      }
      if (persist && changed) {
        this.saveConfig({ appMode: target });
      }
      if (this.isMcpPanel && global.parent && global.parent !== global) {
        try {
          global.parent.postMessage({ type: 'DESKMATE_MODE_CHANGED', appMode: target }, '*');
        } catch (_) {}
      }
      this._emit({ type: 'modeChange', mode: target });
      return target;
    }

    toggleAppMode() {
      return this.setAppMode(this.appMode === 'snake' ? 'work' : 'snake', true);
    }

    _syncSnakeSceneBodyClass() {
      const sc = this.config.snakeScene || 'meadow';
      document.body.classList.remove('snake-scene-meadow', 'snake-scene-sakura', 'snake-scene-starry', 'snake-scene-candy');
      document.body.classList.add(`snake-scene-${sc}`);
    }

    _syncSnakePhaseBodyClass(phase) {
      document.body.classList.remove(
        'snake-phase-ready',
        'snake-phase-playing',
        'snake-phase-paused',
        'snake-phase-gameover'
      );
      if (this.appMode === 'snake' && phase) {
        document.body.classList.add(`snake-phase-${phase}`);
      }
    }

    _updateAmbientAgentPill(state, customText = null, triggerNotice = false) {
      const el = document.getElementById('snake-work-alert');
      const txt = document.getElementById('snake-work-alert-text');
      if (!el || !txt) return;
      const meta = global.AVATAR_STATES && global.AVATAR_STATES[state];
      const isErr = state === 'error';
      const isWaiting = state === 'waiting';
      const isSuccess = state === 'success';
      const isIdle = !state || state === 'idle' || state === 'sleeping';

      el.classList.toggle('is-busy', !isIdle && !isErr && !isWaiting && !isSuccess);
      el.classList.toggle('visible', isErr || isWaiting || isSuccess);
      el.classList.toggle('is-error', isErr);
      el.classList.toggle('is-waiting', isWaiting);

      if (isErr) {
        txt.textContent = customText || '🚨 AI 遇到报错 · 点击查看';
        document.querySelectorAll('[data-app-mode="work"]').forEach((b) => b.classList.add('has-work-alert'));
        if (triggerNotice && this.snakeScene && this.appMode === 'snake') {
          this.snakeScene.showNotice('⚠️ 后台 AI 遇到报错，点左上角查看~', '#EF4444', 3.5);
        }
      } else if (isWaiting) {
        txt.textContent = customText || '🔔 有权限待批准 · 点此查看';
        document.querySelectorAll('[data-app-mode="work"]').forEach((b) => b.classList.add('has-work-alert'));
        if (triggerNotice && this.snakeScene && this.appMode === 'snake') {
          this.snakeScene.showNotice('🔔 后台有权限审批等你确认哦！', '#F59E0B', 3.6);
        }
      } else if (isSuccess) {
        txt.textContent = customText || '✨ AI 任务已完成 · 点击验收';
        document.querySelectorAll('[data-app-mode="work"]').forEach((b) => b.classList.add('has-work-alert'));
        if (triggerNotice && this.snakeScene && this.appMode === 'snake') {
          this.snakeScene.showNotice('✨ 后台 AI 任务已完成，可以去验收啦！', '#10B981', 3.5);
        }
      } else if (!isIdle && meta) {
        txt.textContent = customText || `${meta.icon} AI ${meta.label}中 · 点此查看`;
      } else {
        txt.textContent = customText || '☕ AI 待命中 · 点此回工位';
      }
    }

    _showSnakeWorkAlert(state, text) {
      if (this.appMode !== 'snake') return;
      this._updateAmbientAgentPill(state, text, true);
    }

    _clearSnakeWorkAlert() {
      const el = document.getElementById('snake-work-alert');
      if (el) el.classList.remove('visible', 'is-error', 'is-waiting', 'is-busy');
      document.querySelectorAll('[data-app-mode="work"]').forEach((b) => b.classList.remove('has-work-alert'));
    }

    setSoundEnabled(enabled) {
      this.sfx.setEnabled(!!enabled);
      if (this.snakeAudio) this.snakeAudio.setGlobalEnabled(!!enabled);
      this.config.sound = !!enabled;
      const btn = document.getElementById('btn-sfx');
      if (btn) {
        btn.classList.toggle('active', !!enabled);
        btn.textContent = enabled ? '🔊 音效开' : '🔇 音效关';
      }
      const dtBtn = document.getElementById('dt-sfx');
      if (dtBtn) {
        dtBtn.classList.toggle('active', !!enabled);
        dtBtn.textContent = enabled ? '🔊' : '🔇';
      }
      this._syncSnakeVolumeInputs();
    }

    _bindTwoStepDelete(btn, idleText, onConfirm) {
      let armed = false;
      let timer = null;
      btn.addEventListener('click', (e) => {
        e.stopPropagation();
        if (!armed) {
          armed = true;
          btn.textContent = '确认?';
          btn.classList.add('is-armed');
          timer = setTimeout(() => {
            armed = false;
            btn.textContent = idleText;
            btn.classList.remove('is-armed');
          }, 3000);
          return;
        }
        clearTimeout(timer);
        armed = false;
        btn.textContent = idleText;
        btn.classList.remove('is-armed');
        onConfirm();
      });
    }

    on(fn) {
      if (typeof fn === 'function') this.listeners.add(fn);
      return () => this.listeners.delete(fn);
    }

    _emit(payload) {
      this.listeners.forEach((fn) => {
        try {
          fn(payload);
        } catch (err) {
          console.error('[DeskMate] listener error:', err);
        }
      });
    }

    // =========================================================================
    // Open Packs & Persistent Profile Config
    // =========================================================================

    applyPacks(packsList) {
      const prevIds = new Set(this.packs.map((p) => p.id));
      const wasOnCustom = {
        char: this.carouselIdx.char === Math.max(0, this._getCarouselItems('char').length - 1),
        scene: this.carouselIdx.scene === Math.max(0, this._getCarouselItems('scene').length - 1)
      };
      this.packs = Array.isArray(packsList) ? packsList : [];
      this.scene.setPacks(this.packs);

      // Keep custom slide focused if a new pack grew the list while user was on the custom card
      ['char', 'scene'].forEach((kind) => {
        if (wasOnCustom[kind]) {
          const items = this._getCarouselItems(kind);
          if (items.length > 0) this.carouselIdx[kind] = items.length - 1;
        }
      });

      // Check whether any newly arrived pack fulfills a pending onboarding custom image-to-cartoon job!
      const addedPacks = this.packs.filter((p) => !prevIds.has(p.id));
      for (const pk of addedPacks) {
        this._syncStylizeResultFromPack(pk);
      }
      // Also check exact packId match in case an existing pack ID was overwritten in place
      ['char', 'scene'].forEach((kind) => {
        const st = this.customStylize[kind];
        if (st && st.status === 'waiting' && st.packId) {
          const hit = this.packs.find((p) => p.id === st.packId);
          if (hit && ((hit.updatedAt || 0) * 1000 >= st.startedAt - 1500 || !prevIds.has(hit.id))) {
            this._syncStylizeResultFromPack(hit);
          }
        }
      });

      this._renderDynamicStyleLists();
      this._renderCustomAnimationButtons();
      this._syncSelectionHighlights();
    }

    _triggerUploadForKind(kind, overwritePackId = null) {
      const slotKey = kind === 'scene' ? 'scene' : 'char';
      this.pendingOverwritePackId[slotKey] = overwritePackId || null;
      const inp = document.getElementById(slotKey === 'scene' ? 'upload-scene-input' : 'upload-avatar-input');
      if (inp) inp.click();
    }

    async deleteCustomPack(packId, kindHint = null) {
      const pid = String(packId || '').replace(/^pack:/, '').trim();
      if (!pid) return false;
      // Built-ins are strictly protected both on frontend and backend
      const isBuiltIn = CHARACTER_CATALOG.some((c) => c.id === pid) || SCENE_CATALOG.some((s) => s.id === pid);
      if (isBuiltIn) {
        this.setMessage('⚠️ 内置形象/场景受保护，不可删除哦~', 3.0, true);
        return false;
      }
      if (!this.hubOrigin) return false;
      try {
        const res = await fetch(`${this.hubOrigin}/api/packs/delete`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ packId: pid })
        });
        const data = await res.json();
        if (!res.ok || !data || !data.ok) {
          this.setMessage(`⚠️ ${(data && data.error) || '删除失败'}`, 3.2, true);
          return false;
        }
        ['char', 'scene'].forEach((k) => {
          if (this.customStylize[k] && this.customStylize[k].packId === pid) {
            this.customStylize[k] = {
              status: 'idle',
              packId: null,
              refPreview: null,
              resultUrl: null,
              resultName: '',
              startedAt: 0,
              justRevealed: false
            };
          }
        });
        if (Array.isArray(data.packs)) this.applyPacks(data.packs);
        if (data.config) this.applyConfig(data.config, false);
        const stEl = document.getElementById(kindHint === 'scene' ? 'ob-scene-status' : 'ob-char-status');
        const msg = '🗑️ 已移除自定义包（内置形象与场景保留不可删除）';
        if (stEl) stEl.textContent = msg;
        this.setMessage(msg, 3.0, true);
        return true;
      } catch (_) {
        this.setMessage('⚠️ 移除失败，请检查本地 Hub 连接', 3.0, true);
        return false;
      }
    }

    exportCustomPackZip(packId) {
      const pid = String(packId || '').replace(/^pack:/, '').trim();
      if (!pid || !this.hubOrigin) return;
      const a = document.createElement('a');
      a.href = `${this.hubOrigin}/api/packs/${encodeURIComponent(pid)}/export`;
      a.download = `${pid}.deskmate.zip`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      this.showToast(`📦 正在导出「${pid}」定制包...`);
    }

    async importCustomPackZip(file) {
      if (!file || !this.hubOrigin) {
        this.showToast('⚠️ 需连接本地 DeskMate Hub 后导入');
        return false;
      }
      if (file.size > 24 * 1024 * 1024) {
        this.showToast('⚠️ 定制包超过 24 MB 上限，请压缩后再导入');
        return false;
      }
      try {
        const dataUrl = await new Promise((resolve, reject) => {
          const reader = new FileReader();
          reader.onerror = () => reject(new Error('read failed'));
          reader.onload = () => resolve(String(reader.result || ''));
          reader.readAsDataURL(file);
        });
        const res = await fetch(`${this.hubOrigin}/api/packs/import`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ dataBase64: dataUrl, activate: true })
        });
        const data = await res.json();
        if (!res.ok || !data || !data.ok) {
          this.setMessage(`⚠️ 导入失败：${(data && data.error) || '无效的定制包归档'}`, 3.6, true);
          return false;
        }
        if (Array.isArray(data.packs)) this.applyPacks(data.packs);
        const pk = data.pack || {};
        this.showToast(`📦 已导入并启用「${pk.name || pk.id || '定制包'}」`);
        this.setMessage(`🎉 定制包「${pk.name || pk.id}」导入成功并已热加载生效！`, 3.6, true);
        return true;
      } catch (_) {
        this.setMessage('⚠️ 导入定制包失败，请确认是有效的 .deskmate.zip 文件', 3.4, true);
        return false;
      }
    }

    _syncStylizeResultFromPack(pack) {
      if (!pack || typeof pack !== 'object') return;
      const platLbl = this._hostPlatformLabel();
      const cacheBust = `?t=${Date.now()}`;
      const resolveUrl = (u) => {
        if (!u) return null;
        if (u.startsWith('data:') || u.startsWith('http://') || u.startsWith('https://')) return u;
        const base = this.hubOrigin || '';
        return `${base}${u}${u.includes('?') ? '&' : ''}${u.includes('?') ? 't=' + Date.now() : cacheBust}`;
      };

      // 1. Avatar sync (supports v3 unified_chibi, v2 pose_sheet, v2 layered_2dof, and v1 expressions)
      const stChar = this.customStylize.char;
      if (pack.avatar && stChar && stChar.status === 'waiting' && (!stChar.packId || stChar.packId === pack.id)) {
        const expr = pack.avatar.expressions || {};
        const poses = pack.avatar.poses || {};
        const rawUrl = expr.default || Object.values(expr)[0] || poses.idle || Object.values(poses)[0] || null;
        const url = resolveUrl(rawUrl);
        if (url) {
          stChar.status = 'ready';
          stChar.packId = pack.id;
          stChar.resultUrl = url;
          stChar.resultName = pack.name || pack.id;
          stChar.isUpperBody = pack.avatar.bodyMode === 'upper_body' || pack.avatar.rigMode === 'pose_sheet';
          stChar.justRevealed = true;
          this.saveConfig({ character: `pack:${pack.id}` });
          this._focusCustomSlide('char');
          const charSt = document.getElementById('ob-char-status');
          const msg = `✨ 已同步 ${platLbl} 生成的卡通形象「${stChar.resultName}」，可直接点击下一步！`;
          if (charSt) charSt.textContent = msg;
          this.setMessage(msg, 4.2, true);
          if (this.sfx && typeof this.sfx.playPetChime === 'function') this.sfx.playPetChime();
        }
      }

      // 2. Scene sync
      const stScene = this.customStylize.scene;
      if (pack.scene && stScene && stScene.status === 'waiting' && (!stScene.packId || stScene.packId === pack.id)) {
        const url = resolveUrl(pack.scene.background);
        if (url) {
          stScene.status = 'ready';
          stScene.packId = pack.id;
          stScene.resultUrl = url;
          stScene.resultName = pack.name || pack.id;
          stScene.justRevealed = true;
          this.saveConfig({ scene: `pack:${pack.id}` });
          this._focusCustomSlide('scene');
          const sceneSt = document.getElementById('ob-scene-status');
          const msg = `✨ 已同步 ${platLbl} 生成的卡通场景「${stScene.resultName}」，可直接点击下一步！`;
          if (sceneSt) sceneSt.textContent = msg;
          this.setMessage(msg, 4.2, true);
          if (this.sfx && typeof this.sfx.playPetChime === 'function') this.sfx.playPetChime();
        }
      }

      this._stopStylizeTimersIfIdle();
    }

    _focusCustomSlide(kind) {
      const items = this._getCarouselItems(kind);
      const customIdx = items.findIndex((it) => it.isCustom);
      if (customIdx >= 0) {
        this.carouselIdx[kind] = customIdx;
      }
      this._renderCarousel(kind, { forceCustomRefresh: true });
    }

    _startStylizeTimers() {
      const MAX_WAIT_MS = 10 * 60 * 1000;
      if (!this._stylizeTickTimer) {
        this._stylizeTickTimer = setInterval(() => {
          let anyWaiting = false;
          const now = Date.now();
          ['char', 'scene'].forEach((kind) => {
            const st = this.customStylize[kind];
            if (st && st.status === 'waiting') {
              if (now - (st.startedAt || now) > MAX_WAIT_MS) {
                st.status = 'idle';
                this._renderCarousel(kind, { forceCustomRefresh: true });
                return;
              }
              anyWaiting = true;
              const stage = document.getElementById(kind === 'char' ? 'ob-char-stage' : 'ob-scene-stage');
              const customSlide = stage && stage.querySelector('.ob-slide.is-custom');
              if (customSlide) this._updateCustomSlideWaitingText(customSlide, kind);
            }
          });
          if (!anyWaiting) this._stopStylizeTimersIfIdle();
        }, 1000);
      }
      if (!this._stylizePollTimer && this.hubOrigin) {
        const pollOnce = async () => {
          this._stylizePollTimer = null;
          const anyWaiting = this.customStylize.char.status === 'waiting' || this.customStylize.scene.status === 'waiting';
          if (!anyWaiting) {
            this._stopStylizeTimersIfIdle();
            return;
          }
          try {
            const res = await fetch(`${this.hubOrigin}/api/packs?rescan=1`);
            if (res.ok) {
              const data = await res.json();
              if (data && Array.isArray(data.packs)) {
                this.applyPacks(data.packs);
              }
            }
          } catch (_) {}
          if (this.customStylize.char.status === 'waiting' || this.customStylize.scene.status === 'waiting') {
            this._stylizePollTimer = setTimeout(pollOnce, 2400);
          } else {
            this._stopStylizeTimersIfIdle();
          }
        };
        this._stylizePollTimer = setTimeout(pollOnce, 2400);
      }
    }

    _stopStylizeTimersIfIdle() {
      const anyWaiting = this.customStylize.char.status === 'waiting' || this.customStylize.scene.status === 'waiting';
      if (anyWaiting) return;
      if (this._stylizeTickTimer) {
        clearInterval(this._stylizeTickTimer);
        this._stylizeTickTimer = null;
      }
      if (this._stylizePollTimer) {
        clearTimeout(this._stylizePollTimer);
        this._stylizePollTimer = null;
      }
    }

    applyConfig(cfg, fromServer = false) {
      if (!cfg || typeof cfg !== 'object') return;
      const mergedModules = Object.assign({}, DEFAULT_MODULES, this.config.modules || {}, cfg.modules || {});
      this.config = Object.assign({}, this.config, cfg, { modules: mergedModules });
      this.scene.applyConfig(this.config);

      if (cfg.sound !== undefined || (cfg.modules && cfg.modules.sfx !== undefined)) {
        this.setSoundEnabled(!!(this.config.sound && mergedModules.sfx));
      }

      this._syncSelectionHighlights();
      this._syncModuleVisibility();
      this._syncHostPlatformLabels();
      this._renderSceneGagButtons();

      const dndBtn = document.getElementById('rd-tool-dnd');
      if (dndBtn) {
        dndBtn.classList.toggle('active', !!this.config.dnd);
        dndBtn.textContent = this.config.dnd ? '🔕勿扰中' : '🔕勿扰';
      }
      const stickyInput = document.getElementById('rd-sticky-input');
      if (stickyInput && document.activeElement !== stickyInput && cfg.stickyNote !== undefined) {
        stickyInput.value = cfg.stickyNote || '';
      }
      const opBtn = document.getElementById('rd-tool-opacity');
      if (opBtn && typeof this.config.opacity === 'number') {
        opBtn.textContent = `👻${Math.round(this.config.opacity * 100)}%`;
      }
      const snakeOpBtn = document.getElementById('rd-snake-opacity');
      if (snakeOpBtn && typeof this.config.opacity === 'number') {
        snakeOpBtn.textContent = `👻${Math.round(this.config.opacity * 100)}%`;
      }
      if (this.snakeScene) {
        this.snakeScene.applyConfig(this.config);
        this._syncSnakeControlsUI();
      }
      if (cfg.appMode) {
        const normalizedMode = cfg.appMode === 'snake' ? 'snake' : 'work';
        if (normalizedMode !== this.appMode) {
          this.setAppMode(normalizedMode, false, true);
        }
      }
      this._refreshOnboardingSummary();

      if (fromServer && !this._onboardingAutoOpened && (!this.config.onboardingCompleted || this.forceOnboardingParam)) {
        this._onboardingAutoOpened = true;
        this.openOnboarding(0);
      }
    }

    _syncSelectionHighlights() {
      document.querySelectorAll('[data-char-id]').forEach((el) => {
        el.classList.toggle('active', el.dataset.charId === this.config.character);
        el.classList.toggle('selected', el.dataset.charId === this.config.character);
      });
      document.querySelectorAll('[data-scene-id]').forEach((el) => {
        el.classList.toggle('active', el.dataset.sceneId === this.config.scene);
        el.classList.toggle('selected', el.dataset.sceneId === this.config.scene);
      });
      const mods = this.config.modules || DEFAULT_MODULES;
      document.querySelectorAll('[data-mod-key]').forEach((el) => {
        const on = !!mods[el.dataset.modKey];
        el.classList.toggle('enabled', on);
        const badge = el.querySelector('.ob-mod-badge');
        if (badge) badge.textContent = on ? '已启用' : '关闭';
      });
    }

    _syncModuleVisibility() {
      const m = this.config.modules || DEFAULT_MODULES;
      const setVis = (id, show) => {
        const el = document.getElementById(id);
        if (el) el.style.display = show ? '' : 'none';
      };
      setVis('rd-gag-wrap', m.physicalGags);
      setVis('rd-session-actions', m.sessionClouds);
      setVis('rd-tool-pomo', m.pomodoro);
      setVis('rd-sticky-wrap', m.stickyNote);
    }

    _hostPlatformLabel() {
      return 'ChatGPT / Codex';
    }

    _syncHostPlatformLabels() {
      // Update custom upload slide CTA text to reflect the pinned host Agent platform
      this._renderCarousel('char', { forceCustomRefresh: true });
      this._renderCarousel('scene', { forceCustomRefresh: true });
    }

    async saveConfig(patch) {
      this.applyConfig(patch, false);
      if (!this.hubOrigin) {
        try {
          localStorage.setItem('deskmate_config_v2', JSON.stringify(this.config));
        } catch (err) {
          if (err && err.name === 'QuotaExceededError') {
            this.showToast('⚠️ 离线存储空间已满，建议使用本地 Hub 保存自定义图');
          }
        }
        return;
      }
      try {
        await fetch(`${this.hubOrigin}/api/config`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(patch)
        });
      } catch (_) {}
    }

    // =========================================================================
    // Auto-Story Demo Mode
    // =========================================================================

    startDemo() {
      this.stopDemo();
      this.demoRunning = true;
      this.demoIndex = 0;
      this._updateDemoButton();

      const runStep = () => {
        if (!this.demoRunning) return;
        const step = global.DEMO_SCRIPT[this.demoIndex];
        this.setState(step.state, {
          message: step.message,
          progress: step.progress,
          messageDuration: step.duration / 1000 + 0.5,
          _fromDemo: true,
          _manual: true
        });
        this.demoIndex = (this.demoIndex + 1) % global.DEMO_SCRIPT.length;
        this.demoTimer = setTimeout(runStep, step.duration);
      };

      runStep();
    }

    stopDemo() {
      this.demoRunning = false;
      if (this.demoTimer) {
        clearTimeout(this.demoTimer);
        this.demoTimer = null;
      }
      this._updateDemoButton();
    }

    toggleDemo() {
      if (this.demoRunning) this.stopDemo();
      else this.startDemo();
    }

    _updateDemoButton() {
      const btn = document.getElementById('btn-demo');
      if (btn) {
        btn.classList.toggle('running', this.demoRunning);
        btn.textContent = this.demoRunning ? '⏹ 停止演示' : '🎬 自动演示';
      }
      const rdBtn = document.getElementById('rd-tool-demo');
      if (rdBtn) {
        rdBtn.classList.toggle('active', this.demoRunning);
        rdBtn.textContent = this.demoRunning ? '⏹停演' : '🎬演示';
      }
    }

    // =========================================================================
    // Studio UI Wiring
    // =========================================================================

    _initUI() {
      const grid = document.getElementById('state-grid');
      if (grid) {
        grid.innerHTML = '';
        global.STATE_ORDER.forEach((id, idx) => {
          const meta = global.AVATAR_STATES[id];
          const btn = document.createElement('button');
          btn.className = 'state-btn';
          btn.dataset.state = id;
          btn.style.setProperty('--accent', meta.color);
          const keyHint = idx < 9 ? String(idx + 1) : idx === 9 ? '0' : idx === 10 ? '-' : idx === 11 ? '=' : '`';
          btn.innerHTML = `
            <span class="state-icon">${meta.icon}</span>
            <span class="state-names">
              <span class="state-cn">${meta.label}</span>
              <span class="state-en">${meta.en}</span>
            </span>
            <kbd class="state-key">${keyHint}</kbd>
          `;
          btn.addEventListener('click', () => this.setState(id, { _manual: true }));
          grid.appendChild(btn);
        });
      }

      const openObBtn = document.getElementById('btn-open-onboarding');
      if (openObBtn) openObBtn.addEventListener('click', () => this.openOnboarding(0));

      const demoBtn = document.getElementById('btn-demo');
      if (demoBtn) demoBtn.addEventListener('click', () => this.toggleDemo());

      const sfxBtn = document.getElementById('btn-sfx');
      if (sfxBtn) {
        sfxBtn.addEventListener('click', () => {
          const next = !this.sfx.enabled;
          this.setSoundEnabled(next);
          this.saveConfig({ sound: next, modules: { sfx: next } });
        });
      }

      const widgetBtn = document.getElementById('btn-widget-mode');
      if (widgetBtn) {
        widgetBtn.addEventListener('click', () => {
          this.setCompactMode(!document.body.classList.contains('widget-mode'));
        });
      }

      const exitWidgetBtn = document.getElementById('btn-exit-widget');
      if (exitWidgetBtn) exitWidgetBtn.addEventListener('click', () => this.setCompactMode(false));

      const apiBtn = document.getElementById('btn-api-modal');
      const apiModal = document.getElementById('api-modal');
      const apiClose = document.getElementById('btn-api-close');
      if (apiBtn && apiModal) {
        apiBtn.addEventListener('click', () => apiModal.classList.toggle('open'));
        if (apiClose) apiClose.addEventListener('click', () => apiModal.classList.remove('open'));
        apiModal.addEventListener('click', (e) => {
          if (e.target === apiModal) apiModal.classList.remove('open');
        });
      }

      const msgForm = document.getElementById('msg-form');
      const msgInput = document.getElementById('msg-input');
      if (msgForm && msgInput) {
        msgForm.addEventListener('submit', (e) => {
          e.preventDefault();
          const val = msgInput.value.trim();
          if (!val) return;
          this.setMessage(val, 6.0, true);
          msgInput.value = '';
        });
      }

      document.querySelectorAll('[data-reaction]').forEach((el) => {
        el.addEventListener('click', () => this.triggerReaction(el.dataset.reaction));
      });

      const demoSessBtn = document.getElementById('btn-demo-sessions');
      if (demoSessBtn) demoSessBtn.addEventListener('click', () => this.syncRealSessions());

      const pomoBtn = document.getElementById('btn-pomodoro');
      if (pomoBtn) pomoBtn.addEventListener('click', () => this._togglePomodoro());

      global.addEventListener('keydown', (e) => {
        if (this.sfx && typeof this.sfx.unlock === 'function') this.sfx.unlock();
        if (e.ctrlKey || e.metaKey || e.altKey) return;
        const tag = e.target && e.target.tagName;
        const inpType = e.target && e.target.type ? String(e.target.type).toLowerCase() : '';
        const isTextEntry = (e.target && e.target.isContentEditable) || tag === 'TEXTAREA' || (tag === 'INPUT' && inpType !== 'range' && inpType !== 'checkbox' && inpType !== 'radio' && inpType !== 'button');
        if (isTextEntry) return;
        if (this.pendingDrop) return;
        const apiModalEl = document.getElementById('api-modal');
        if (apiModalEl && apiModalEl.classList.contains('open')) {
          if (e.key === 'Escape') {
            apiModalEl.classList.remove('open');
          }
          return;
        }
        const ob = document.getElementById('onboarding-overlay');
        if (ob && ob.classList.contains('open')) {
          if (e.key === 'Escape') {
            if (this.customStylize.char.status === 'waiting' || this.customStylize.scene.status === 'waiting') {
              const stEl = document.getElementById(this.obStep === 2 ? 'ob-scene-status' : 'ob-char-status');
              if (stEl) stEl.textContent = '⏳ 正在等待自定义卡通结果回显，请稍候或点击卡片内「取消」~';
              return;
            }
            this.closeOnboarding(true);
          }
          return;
        }
        const canToggleWidget = !document.body.classList.contains('desktop-app') && !document.body.classList.contains('embed-mode');
        if (this.appMode === 'snake' && this.snakeScene) {
          if (e.code === 'Space' || e.key === ' ') {
            e.preventDefault();
            e.stopPropagation();
            if (e.repeat) return;
            if (document.activeElement && typeof document.activeElement.blur === 'function') {
              document.activeElement.blur();
            }
            this.snakeScene.togglePause();
            return;
          }
          if (e.key === 'Escape') {
            e.preventDefault();
            this.snakeScene.togglePause();
            return;
          }
          if (e.key === 'Enter' && (this.snakeScene.phase === 'ready' || this.snakeScene.phase === 'gameover')) {
            e.preventDefault();
            this.snakeScene.startGame();
            return;
          }
          if (e.key.toLowerCase() === 'm') {
            this.toggleAppMode();
            return;
          }
          if (e.key.toLowerCase() === 'w' && canToggleWidget && this.snakeScene.phase !== 'playing') {
            this.setCompactMode(!document.body.classList.contains('widget-mode'));
            return;
          }
          return;
        }
        if (e.key >= '1' && e.key <= '9') {
          const id = global.STATE_ORDER[parseInt(e.key, 10) - 1];
          if (id) this.setState(id, { _manual: true });
        } else if (e.key === '0') {
          if (global.STATE_ORDER[9]) this.setState(global.STATE_ORDER[9], { _manual: true });
        } else if (e.key === '-') {
          if (global.STATE_ORDER[10]) this.setState(global.STATE_ORDER[10], { _manual: true });
        } else if (e.key === '=') {
          if (global.STATE_ORDER[11]) this.setState(global.STATE_ORDER[11], { _manual: true });
        } else if (e.key === '`') {
          if (global.STATE_ORDER[12]) this.setState(global.STATE_ORDER[12], { _manual: true });
        } else if (e.key.toLowerCase() === 'd' && this.appMode === 'work') {
          const nextDnd = !this.config.dnd;
          this.saveConfig({ dnd: nextDnd });
          this.showToast(nextDnd ? '🔕 勿扰模式已开启' : '🔔 勿扰模式已关闭');
        } else if (e.key.toLowerCase() === 'w' && canToggleWidget) {
          this.setCompactMode(!document.body.classList.contains('widget-mode'));
        } else if (e.key.toLowerCase() === 'm') {
          this.toggleAppMode();
        }
      });
    }

    showToast(text) {
      const el = document.getElementById('studio-toast');
      if (!el || !text) return;
      el.textContent = text;
      el.classList.remove('visible');
      void el.offsetWidth;
      el.classList.add('visible');
      if (this._toastTimer) clearTimeout(this._toastTimer);
      this._toastTimer = setTimeout(() => {
        el.classList.remove('visible');
      }, 1750);
    }

    _initTactileFeedback() {
      const SELECTOR = [
        '.pill-btn',
        '.state-btn',
        '.rd-pill',
        '.rd-action-btn',
        '.rd-snake-card',
        '.rd-mode-btn',
        '.rd-tab',
        '.dm-seg',
        '.dt-btn',
        '.rd-lock-btn',
        '.snake-btn',
        '.spc-chip',
        '.sh-pause-btn',
        '.ob-btn',
        '.ob-nav-arrow'
      ].join(',');

      document.addEventListener('pointerdown', (e) => {
        if (this.sfx && typeof this.sfx.unlock === 'function') this.sfx.unlock();
        const btn = e.target && e.target.closest ? e.target.closest(SELECTOR) : null;
        if (!btn || btn.disabled) return;

        // 1. Subtle radial light-bloom ripple originating from exact cursor contact point
        try {
          const rect = btn.getBoundingClientRect();
          const size = Math.max(rect.width, rect.height) * 1.45;
          const bloom = document.createElement('span');
          bloom.className = 'tactile-bloom';
          bloom.style.width = `${size}px`;
          bloom.style.height = `${size}px`;
          bloom.style.left = `${e.clientX - rect.left - size * 0.5}px`;
          bloom.style.top = `${e.clientY - rect.top - size * 0.5}px`;
          btn.appendChild(bloom);
          setTimeout(() => bloom.remove(), 420);
        } catch (_) {}

        // 2. Refined tactile acoustic detent
        if (this.sfx) {
          if (btn.matches('.rd-tab, .rd-mode-btn, .dm-seg')) {
            this.sfx.playUiClick('tab');
          } else if (btn.matches('.rd-snake-card, .spc-chip, .rd-lock-btn, .dt-btn, .ob-nav-arrow')) {
            this.sfx.playUiClick('toggle');
          } else {
            this.sfx.playUiClick('soft');
          }
        }
      }, { passive: true });
    }

    // =========================================================================
    // Dual-Mode Switcher & Original Pet Snake Controls (Spacebar Panel + Dock)
    // =========================================================================

    _initSnakeModeControls() {
      // 1. Bind all mode-switcher buttons (top-center hover pill + right-dock top bar)
      document.querySelectorAll('[data-app-mode]').forEach((btn) => {
        btn.addEventListener('click', () => {
          this.setAppMode(btn.dataset.appMode, true);
        });
      });

      const topToggle = document.getElementById('btn-mode-toggle');
      if (topToggle) {
        topToggle.addEventListener('click', () => this.toggleAppMode());
      }

      const alertBtn = document.getElementById('snake-work-alert');
      if (alertBtn) {
        alertBtn.addEventListener('click', () => this.setAppMode('work', true));
      }

      // 2. Build dynamic Pet Skin, Game Scene & Difficulty selectors in BOTH Spacebar Control Panel & Right Dock
      const skins = global.SNAKE_SKINS || [];
      const scenes = global.SNAKE_SCENES || [];
      const diffs = global.SNAKE_DIFFICULTIES ? Object.values(global.SNAKE_DIFFICULTIES) : [];

      const selectSkin = (skinId) => {
        if (this.snakeScene) this.snakeScene.setSkin(skinId, true);
        this.saveConfig({ snakeSkin: skinId });
        const sk = skins.find((s) => s.id === skinId);
        if (sk) this.showToast(`${sk.icon} 已切换皮肤：${sk.name}`);
      };
      const selectScene = (sceneId) => {
        if (this.snakeScene) this.snakeScene.setScene(sceneId);
        this.saveConfig({ snakeScene: sceneId });
        const sc = scenes.find((s) => s.id === sceneId);
        if (sc) this.showToast(`${sc.icon} 已切换场景：${sc.name}`);
      };
      const selectDiff = (diffId) => {
        if (this.snakeScene) this.snakeScene.setDifficulty(diffId);
        this.saveConfig({ snakeDifficulty: diffId });
        const df = diffs.find((d) => d.id === diffId);
        if (df) this.showToast(`${df.icon} 难度已切换为「${df.name}」`);
      };

      const spcSkins = document.getElementById('spc-skin-grid');
      const rdSkins = document.getElementById('rd-snake-skins');
      if (spcSkins) spcSkins.innerHTML = '';
      if (rdSkins) rdSkins.innerHTML = '';
      skins.forEach((sk) => {
        if (spcSkins) {
          const b = document.createElement('button');
          b.type = 'button';
          b.className = 'spc-chip is-skin';
          b.dataset.snakeSkin = sk.id;
          b.title = `${sk.name} (${sk.en}) · 最爱${sk.snackLabel}`;
          b.innerHTML = `<span class="spc-skin-dot" style="background:${sk.swatch}">${sk.icon}</span><span>${sk.short || sk.name}</span>`;
          b.addEventListener('click', () => selectSkin(sk.id));
          spcSkins.appendChild(b);
        }
        if (rdSkins) {
          const b = document.createElement('button');
          b.type = 'button';
          b.className = 'rd-snake-card';
          b.dataset.snakeSkin = sk.id;
          b.title = `${sk.name} (${sk.en})`;
          b.innerHTML = `<span class="rd-snake-swatch" style="background:${sk.swatch}">${sk.icon}</span><span>${sk.short || sk.name}</span>`;
          b.addEventListener('click', () => selectSkin(sk.id));
          rdSkins.appendChild(b);
        }
      });

      const spcScenes = document.getElementById('spc-scene-grid');
      const rdScenes = document.getElementById('rd-snake-scenes');
      if (spcScenes) spcScenes.innerHTML = '';
      if (rdScenes) rdScenes.innerHTML = '';
      scenes.forEach((sc) => {
        if (spcScenes) {
          const b = document.createElement('button');
          b.type = 'button';
          b.className = 'spc-chip';
          b.dataset.snakeScene = sc.id;
          b.textContent = `${sc.icon} ${sc.name}`;
          b.addEventListener('click', () => selectScene(sc.id));
          spcScenes.appendChild(b);
        }
        if (rdScenes) {
          const b = document.createElement('button');
          b.type = 'button';
          b.className = 'rd-pill';
          b.dataset.snakeScene = sc.id;
          b.textContent = `${sc.icon}${sc.short}`;
          b.addEventListener('click', () => selectScene(sc.id));
          rdScenes.appendChild(b);
        }
      });

      const spcDiffs = document.getElementById('spc-diff-grid');
      const rdDiffs = document.getElementById('rd-snake-diffs');
      if (spcDiffs) spcDiffs.innerHTML = '';
      if (rdDiffs) rdDiffs.innerHTML = '';
      diffs.forEach((df) => {
        if (spcDiffs) {
          const b = document.createElement('button');
          b.type = 'button';
          b.className = 'spc-chip';
          b.dataset.snakeDiff = df.id;
          b.title = df.desc;
          b.textContent = `${df.icon} ${df.name}`;
          b.addEventListener('click', () => selectDiff(df.id));
          spcDiffs.appendChild(b);
        }
        if (rdDiffs) {
          const b = document.createElement('button');
          b.type = 'button';
          b.className = 'rd-pill';
          b.dataset.snakeDiff = df.id;
          b.title = df.desc;
          b.textContent = `${df.icon}${df.name}`;
          b.addEventListener('click', () => selectDiff(df.id));
          rdDiffs.appendChild(b);
        }
      });

      // 3. Action buttons (Start / Pause / Resume / Restart / Game Over)
      const bindClick = (id, fn) => {
        const el = document.getElementById(id);
        if (el) el.addEventListener('click', fn);
      };
      bindClick('snake-start-btn', () => { if (this.snakeScene) this.snakeScene.startGame(); });
      bindClick('snake-start-settings-btn', () => { if (this.snakeScene) this.snakeScene.togglePause(); });
      bindClick('snake-btn-pause', () => { if (this.snakeScene) this.snakeScene.togglePause(); });
      bindClick('spc-resume-btn', () => { if (this.snakeScene) this.snakeScene.resumeGame(); });
      bindClick('spc-restart-btn', () => { if (this.snakeScene) this.snakeScene.restartGame(); });
      bindClick('sgo-retry-btn', () => { if (this.snakeScene) this.snakeScene.restartGame(); });
      bindClick('sgo-settings-btn', () => { if (this.snakeScene) this.snakeScene.togglePause(); });
      bindClick('rd-snake-pause', () => { if (this.snakeScene) this.snakeScene.togglePause(); });
      bindClick('rd-snake-restart', () => { if (this.snakeScene) this.snakeScene.restartGame(); });

      // 4. Audio Volume Sliders (Spacebar Control Panel + Right Dock synced)
      const scheduleAudioSave = () => {
        if (this._snakeSliderSaveTimer) clearTimeout(this._snakeSliderSaveTimer);
        this._snakeSliderSaveTimer = setTimeout(() => {
          this.saveConfig({
            snakeBgmVol: this.config.snakeBgmVol,
            snakeSfxVol: this.config.snakeSfxVol,
            snakeMasterVol: this.config.snakeMasterVol
          });
        }, 220);
      };
      const bindVolSlider = (elId, key) => {
        const inp = document.getElementById(elId);
        if (!inp) return;
        inp.addEventListener('input', () => {
          const val = parseInt(inp.value, 10) / 100;
          this.config[key] = val;
          if (this.snakeAudio) {
            this.snakeAudio.unlock();
            this.snakeAudio.setVolumes({
              bgm: this.config.snakeBgmVol,
              sfx: this.config.snakeSfxVol,
              master: this.config.snakeMasterVol,
              muted: !!this.config.snakeMuted
            });
            this.snakeAudio.playUiTick();
          }
          this._syncSnakeVolumeInputs();
          scheduleAudioSave();
        });
      };
      bindVolSlider('spc-bgm-vol', 'snakeBgmVol');
      bindVolSlider('rd-snake-bgm', 'snakeBgmVol');
      bindVolSlider('spc-sfx-vol', 'snakeSfxVol');
      bindVolSlider('rd-snake-sfx', 'snakeSfxVol');
      bindVolSlider('spc-master-vol', 'snakeMasterVol');

      const toggleSnakeMute = () => {
        const next = !this.config.snakeMuted;
        this.saveConfig({ snakeMuted: next });
        this.showToast(next ? '🔇 贪吃蛇声音已静音' : '🔊 贪吃蛇声音已开启');
      };
      bindClick('spc-mute-btn', toggleSnakeMute);
      bindClick('rd-snake-mute', toggleSnakeMute);

      // 5. Window utility buttons in Right Dock Snake section
      bindClick('rd-snake-opacity', () => this.cycleOpacity());
      bindClick('rd-snake-snap', () => this.takeSnapshot());
      const snakeTopBtn = document.getElementById('rd-snake-top');
      if (snakeTopBtn) {
        snakeTopBtn.addEventListener('click', async () => {
          const res = await this._postWindow('/api/window/toggle_top');
          if (res && typeof res.onTop === 'boolean') {
            snakeTopBtn.classList.toggle('active', res.onTop);
            const toolTop = document.getElementById('rd-tool-top');
            if (toolTop) toolTop.classList.toggle('active', res.onTop);
            const dtPin = document.getElementById('dt-pin');
            if (dtPin) dtPin.classList.toggle('active', res.onTop);
          }
        });
      }

      // 6. Subscribe to PetSnakeScene HUD, Phase & High-Score events
      if (this.snakeScene) {
        this.snakeScene.onHudUpdate((snap) => this._renderSnakeHud(snap));
        this.snakeScene.onPhaseChange((snap) => this._renderSnakePhaseOverlays(snap));
        this.snakeScene.onNewRecord((highScores) => {
          this.config.snakeHighScores = highScores;
          if (this.hubOrigin) {
            fetch(`${this.hubOrigin}/api/config`, {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({ snakeHighScores: highScores })
            }).catch(() => {});
          } else {
            try { localStorage.setItem('deskmate_config_v2', JSON.stringify(this.config)); } catch (_) {}
          }
        });
      }

      this._syncSnakeControlsUI();
    }

    _renderSnakeHud(snap) {
      if (!snap) return;
      const setTxt = (id, v) => {
        const el = document.getElementById(id);
        if (el) el.textContent = String(v);
      };
      setTxt('sh-score', snap.score);
      setTxt('sh-len', snap.length);
      setTxt('sh-best', snap.best);
      setTxt('spc-score', snap.score);
      setTxt('spc-best', snap.best);
      setTxt('rd-snake-best', snap.best);
    }

    _renderSnakePhaseOverlays(snap) {
      if (!snap) return;
      this._syncSnakePhaseBodyClass(snap.phase);
      const startOv = document.getElementById('snake-start-overlay');
      const pauseOv = document.getElementById('snake-pause-overlay');
      const overOv = document.getElementById('snake-gameover-overlay');

      if (startOv) startOv.classList.toggle('open', snap.phase === 'ready');
      if (pauseOv) {
        const isPaused = snap.phase === 'paused';
        pauseOv.classList.toggle('open', isPaused);
        pauseOv.setAttribute('aria-hidden', isPaused ? 'false' : 'true');
      }
      if (overOv) {
        const isOver = snap.phase === 'gameover';
        overOv.classList.toggle('open', isOver);
        overOv.setAttribute('aria-hidden', isOver ? 'false' : 'true');
        if (isOver) {
          const setTxt = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = String(v); };
          setTxt('sgo-reason', snap.deathReason || '本局精彩落幕~');
          setTxt('sgo-score', snap.score);
          setTxt('sgo-best', snap.best);
          setTxt('sgo-len', snap.maxLength);
          setTxt('sgo-catches', snap.catches);
          const recBadge = document.getElementById('sgo-record-badge');
          if (recBadge) recBadge.classList.toggle('show', !!snap.isNewRecord && snap.score > 0);
        }
      }

      const hudPauseBtn = document.getElementById('snake-btn-pause');
      if (hudPauseBtn) {
        hudPauseBtn.textContent = snap.phase === 'paused' ? '▶ 继续 (空格)' : '⏸ 空格设置';
      }
      const rdPauseBtn = document.getElementById('rd-snake-pause');
      if (rdPauseBtn) {
        rdPauseBtn.textContent = snap.phase === 'paused' ? '▶ 继续游戏' : '⏸ 暂停面板';
      }
    }

    _syncSnakeVolumeInputs() {
      const bgmPct = Math.round((typeof this.config.snakeBgmVol === 'number' ? this.config.snakeBgmVol : 0.45) * 100);
      const sfxPct = Math.round((typeof this.config.snakeSfxVol === 'number' ? this.config.snakeSfxVol : 0.65) * 100);
      const masterPct = Math.round((typeof this.config.snakeMasterVol === 'number' ? this.config.snakeMasterVol : 0.80) * 100);

      const setSlider = (id, valId, pct) => {
        const inp = document.getElementById(id);
        const lbl = document.getElementById(valId);
        if (inp) inp.value = String(pct);
        if (lbl) lbl.textContent = `${pct}%`;
      };
      setSlider('spc-bgm-vol', 'spc-bgm-val', bgmPct);
      setSlider('rd-snake-bgm', 'rd-snake-bgm-val', bgmPct);
      setSlider('spc-sfx-vol', 'spc-sfx-val', sfxPct);
      setSlider('rd-snake-sfx', 'rd-snake-sfx-val', sfxPct);
      setSlider('spc-master-vol', 'spc-master-val', masterPct);

      const muted = !!this.config.snakeMuted || !this.config.sound;
      const spcMute = document.getElementById('spc-mute-btn');
      if (spcMute) {
        spcMute.classList.toggle('muted', muted);
        spcMute.textContent = muted ? '🔇 已静音' : '🔊 声音开';
      }
      const rdMute = document.getElementById('rd-snake-mute');
      if (rdMute) {
        rdMute.classList.toggle('active', !muted);
        rdMute.textContent = muted ? '🔇静音中' : '🔊声音开';
      }
    }

    _syncSnakeControlsUI() {
      const skinId = this.config.snakeSkin || 'cat';
      const sceneId = this.config.snakeScene || 'meadow';
      const diffId = this.config.snakeDifficulty || 'normal';

      this._syncSnakeSceneBodyClass();

      document.querySelectorAll('[data-snake-skin]').forEach((el) => {
        el.classList.toggle('active', el.dataset.snakeSkin === skinId);
      });
      document.querySelectorAll('[data-snake-scene]').forEach((el) => {
        el.classList.toggle('active', el.dataset.snakeScene === sceneId);
      });
      document.querySelectorAll('[data-snake-diff]').forEach((el) => {
        el.classList.toggle('active', el.dataset.snakeDiff === diffId);
      });

      const dfMeta = global.SNAKE_DIFFICULTIES && global.SNAKE_DIFFICULTIES[diffId];
      const dfDesc = document.getElementById('spc-diff-desc');
      if (dfDesc && dfMeta) dfDesc.textContent = dfMeta.desc;

      this._syncSnakeVolumeInputs();

      if (this.config.appMode === 'snake') {
        setTimeout(() => { this._syncOrbAvatarSnapshot(); }, 200);
      }
    }

    async _syncOrbAvatarSnapshot() {
      if (!this.hubOrigin || this.config.appMode !== 'snake') return;
      if (!this.snakeScene || typeof this.snakeScene.exportHeadshotDataUrl !== 'function') return;
      const skinId = this.config.snakeSkin || 'cat';
      const key = `snake:${skinId}`;
      if (this._lastOrbSnakeSynced === key) return;
      const dataUrl = this.snakeScene.exportHeadshotDataUrl(128);
      if (!dataUrl) return;
      this._lastOrbSnakeSynced = key;
      try {
        await fetch(`${this.hubOrigin}/api/window/orb_avatar`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ key, dataUrl })
        });
      } catch (e) {}
    }

    // =========================================================================
    // Right-Edge Hidden Slide-Out Reusable Feature Dock (3 Tabs + Dynamic Packs)
    // =========================================================================

    _initRightDock() {
      const dock = document.getElementById('right-dock');
      const handleBtn = document.getElementById('right-dock-handle');
      const lockBtn = document.getElementById('rd-lock');

      const togglePinDock = () => {
        if (!dock) return;
        const pinned = dock.classList.toggle('pinned');
        if (lockBtn) lockBtn.classList.toggle('active', pinned);
      };
      if (handleBtn) handleBtn.addEventListener('click', togglePinDock);
      if (lockBtn) lockBtn.addEventListener('click', togglePinDock);

      document.querySelectorAll('.rd-tab').forEach((tab) => {
        tab.addEventListener('click', () => {
          const target = tab.dataset.rdTab;
          document.querySelectorAll('.rd-tab').forEach((t) => t.classList.toggle('active', t === tab));
          document.querySelectorAll('.rd-pane').forEach((p) => {
            p.classList.toggle('active', p.dataset.rdPane === target);
          });
        });
      });

      const stateList = document.getElementById('rd-state-list');
      if (stateList) {
        stateList.innerHTML = '';
        const shortNames = {
          idle: '待机', listening: '听讲', thinking: '思考', searching: '搜资料',
          reading: '研读', coding: '敲码', debugging: '修Bug', running: '炼丹',
          speaking: '汇报', waiting: '求批', success: '成功', error: '报警', sleeping: '休眠'
        };
        global.STATE_ORDER.forEach((id) => {
          const meta = global.AVATAR_STATES[id];
          const b = document.createElement('button');
          b.className = 'rd-pill';
          b.dataset.state = id;
          b.style.setProperty('--accent', meta.color);
          b.textContent = `${meta.icon}${shortNames[id] || meta.label}`;
          b.addEventListener('click', () => this.setState(id, { _manual: true }));
          stateList.appendChild(b);
        });
      }

      this._renderSceneGagButtons();

      const syncBtn = document.getElementById('rd-sync-btn');
      if (syncBtn) syncBtn.addEventListener('click', () => this.syncRealSessions());

      const clearDoneBtn = document.getElementById('rd-clear-done-btn');
      if (clearDoneBtn) clearDoneBtn.addEventListener('click', () => this.clearCompletedSessions());

      const toolPomo = document.getElementById('rd-tool-pomo');
      if (toolPomo) toolPomo.addEventListener('click', () => this._togglePomodoro());

      const toolOpacity = document.getElementById('rd-tool-opacity');
      if (toolOpacity) toolOpacity.addEventListener('click', () => this.cycleOpacity());

      const toolDnd = document.getElementById('rd-tool-dnd');
      if (toolDnd) {
        toolDnd.addEventListener('click', () => {
          const next = !this.config.dnd;
          this.saveConfig({ dnd: next });
          if (!next) this.setMessage('🔔 勿扰模式已关闭，随时为你汇报~', 3.0, true);
        });
      }

      const toolSnap = document.getElementById('rd-tool-snap');
      if (toolSnap) toolSnap.addEventListener('click', () => this.takeSnapshot());

      const toolTop = document.getElementById('rd-tool-top');
      if (toolTop) {
        toolTop.addEventListener('click', async () => {
          const res = await this._postWindow('/api/window/toggle_top');
          if (res && typeof res.onTop === 'boolean') {
            toolTop.classList.toggle('active', res.onTop);
            const dtPin = document.getElementById('dt-pin');
            if (dtPin) dtPin.classList.toggle('active', res.onTop);
            const snakeTop = document.getElementById('rd-snake-top');
            if (snakeTop) snakeTop.classList.toggle('active', res.onTop);
          }
        });
      }

      const toolDemo = document.getElementById('rd-tool-demo');
      if (toolDemo) toolDemo.addEventListener('click', () => this.toggleDemo());

      const stickyForm = document.getElementById('rd-sticky-form');
      const stickyInput = document.getElementById('rd-sticky-input');
      if (stickyForm && stickyInput) {
        stickyInput.addEventListener('focus', () => {
          if (dock && !dock.classList.contains('pinned')) {
            dock.classList.add('pinned');
            if (lockBtn) lockBtn.classList.add('active');
          }
          const stageEl = document.querySelector('.stage-card');
          if (stageEl) stageEl.scrollLeft = 0;
        });
        stickyForm.addEventListener('submit', (e) => {
          e.preventDefault();
          const val = stickyInput.value.trim();
          this.saveConfig({ stickyNote: val });
          if (val) this.setMessage(`📌 已把「${val}」贴到白板上啦~`, 3.2, true);
        });
      }
      const stickyClear = document.getElementById('rd-sticky-clear');
      if (stickyClear) {
        stickyClear.addEventListener('click', () => {
          if (stickyInput) stickyInput.value = '';
          this.saveConfig({ stickyNote: '' });
        });
      }

      this._renderDynamicStyleLists();

      const upAvatarBtn = document.getElementById('rd-upload-avatar');
      if (upAvatarBtn) {
        upAvatarBtn.addEventListener('click', () => {
          this._triggerUploadForKind('char', null);
        });
      }
      const upSceneBtn = document.getElementById('rd-upload-scene');
      if (upSceneBtn) {
        upSceneBtn.addEventListener('click', () => {
          this._triggerUploadForKind('scene', null);
        });
      }
      const rdRawChk = document.getElementById('rd-raw-upload');
      if (rdRawChk) {
        rdRawChk.addEventListener('change', () => {
          this.useRawUpload = !!rdRawChk.checked;
          document.querySelectorAll('.ob-raw-sync').forEach((el) => { el.checked = this.useRawUpload; });
        });
      }
      const importPackBtn = document.getElementById('rd-import-pack');
      const importPackInp = document.getElementById('import-pack-input');
      if (importPackBtn && importPackInp) {
        importPackBtn.addEventListener('click', () => importPackInp.click());
        importPackInp.addEventListener('change', async () => {
          const file = importPackInp.files && importPackInp.files[0];
          importPackInp.value = '';
          if (!file) return;
          await this.importCustomPackZip(file);
        });
      }

      const reopenObBtn = document.getElementById('rd-reopen-onboarding');
      if (reopenObBtn) reopenObBtn.addEventListener('click', () => this.openOnboarding(0));
    }

    _renderSceneGagButtons() {
      const gagList = document.getElementById('rd-gag-list');
      if (!gagList) return;
      gagList.innerHTML = '';

      const sid = this.config.scene || 'ai-lab';
      const backbone = global.SCENE_BACKBONES && global.SCENE_BACKBONES[sid];
      const divLbl = document.getElementById('rd-gag-divider');
      if (divLbl) {
        divLbl.textContent = backbone ? `${backbone.icon}${backbone.short}互动` : '场景互动';
      }

      const sceneProps = (backbone && Array.isArray(backbone.props)) ? backbone.props : [
        { id: 'duck', icon: '🦆', label: '拍鸭', legacyReaction: 'duck' },
        { id: 'kick_rack', icon: '🥾', label: '踹机箱', legacyReaction: 'kick_rack' },
        { id: 'coffee', icon: '☕', label: '喝咖啡', legacyReaction: 'coffee' }
      ];

      // 1. Active scene's 3 bespoke interactive backbone props!
      sceneProps.forEach((p) => {
        const b = document.createElement('button');
        b.type = 'button';
        b.className = 'rd-pill is-scene-prop';
        b.dataset.sceneProp = p.id;
        b.textContent = `${p.icon}${String(p.label || p.id || '').slice(0, 4)}`;
        b.title = `触发场景专属互动：${p.label || p.id}`;
        b.addEventListener('click', () => {
          if (p.legacyReaction) this.triggerReaction(p.legacyReaction);
          else this.scene.triggerSceneProp(p.id);
        });
        gagList.appendChild(b);
      });

      // 2. Universal beloved companion gags available in every scene
      [
        { r: 'ramen', t: '🍜泡面' },
        { r: 'dance', t: '💃蹦迪' },
        { r: 'stretch', t: '🙆‍♂️懒腰' }
      ].forEach((item) => {
        const b = document.createElement('button');
        b.type = 'button';
        b.className = 'rd-pill';
        b.textContent = item.t;
        b.addEventListener('click', () => this.triggerReaction(item.r));
        gagList.appendChild(b);
      });
    }

    _renderDynamicStyleLists() {
      const charPacks = this.packs.filter((p) => p.avatar);
      const scenePacks = this.packs.filter((p) => p.scene);

      // Right Dock character pills
      const charList = document.getElementById('rd-char-list');
      if (charList) {
        charList.innerHTML = '';
        CHARACTER_CATALOG.filter((c) => c.id !== 'custom').forEach((c) => {
          const b = document.createElement('button');
          b.className = 'rd-pill';
          b.dataset.charId = c.id;
          b.style.setProperty('--accent', '#2563eb');
          b.textContent = `${c.icon}${c.short}`;
          b.addEventListener('click', () => this.saveConfig({ character: c.id }));
          charList.appendChild(b);
        });
        charPacks.forEach((p) => {
          const pName = String(p.name || p.id || '角色');
          const wrap = document.createElement('div');
          wrap.className = 'rd-pack-wrap';
          const b = document.createElement('button');
          b.className = 'rd-pill';
          b.dataset.charId = `pack:${p.id}`;
          b.style.setProperty('--accent', '#7c3aed');
          b.textContent = `${p.icon || '✨'}${pName.slice(0, 4)}`;
          b.addEventListener('click', () => this.saveConfig({ character: `pack:${p.id}` }));
          const exp = document.createElement('button');
          exp.type = 'button';
          exp.className = 'rd-pack-exp';
          exp.title = `导出分享「${pName}」(.zip)`;
          exp.textContent = '⬇';
          exp.addEventListener('click', (e) => {
            e.stopPropagation();
            this.exportCustomPackZip(p.id);
          });
          const del = document.createElement('button');
          del.type = 'button';
          del.className = 'rd-pack-del';
          del.title = `移除自定义形象「${pName}」（需二次确认）`;
          del.textContent = '×';
          this._bindTwoStepDelete(del, '×', () => this.deleteCustomPack(p.id, 'char'));
          wrap.appendChild(b);
          wrap.appendChild(exp);
          wrap.appendChild(del);
          charList.appendChild(wrap);
        });
      }

      // Right Dock scene pills (all 12 built-in + installed scene packs!)
      const sceneList = document.getElementById('rd-scene-list');
      if (sceneList) {
        sceneList.innerHTML = '';
        SCENE_CATALOG.filter((s) => s.id !== 'custom').forEach((s) => {
          const b = document.createElement('button');
          b.className = 'rd-pill';
          b.dataset.sceneId = s.id;
          b.style.setProperty('--accent', '#0d9488');
          b.textContent = `${s.icon}${s.short}`;
          b.addEventListener('click', () => this.saveConfig({ scene: s.id }));
          sceneList.appendChild(b);
        });
        scenePacks.forEach((p) => {
          const pName = String(p.name || p.id || '场景');
          const wrap = document.createElement('div');
          wrap.className = 'rd-pack-wrap';
          const b = document.createElement('button');
          b.className = 'rd-pill';
          b.dataset.sceneId = `pack:${p.id}`;
          b.style.setProperty('--accent', '#7c3aed');
          b.textContent = `${p.icon || '🌌'}${pName.slice(0, 4)}`;
          b.addEventListener('click', () => this.saveConfig({ scene: `pack:${p.id}` }));
          const exp = document.createElement('button');
          exp.type = 'button';
          exp.className = 'rd-pack-exp';
          exp.title = `导出分享「${pName}」(.zip)`;
          exp.textContent = '⬇';
          exp.addEventListener('click', (e) => {
            e.stopPropagation();
            this.exportCustomPackZip(p.id);
          });
          const del = document.createElement('button');
          del.type = 'button';
          del.className = 'rd-pack-del';
          del.title = `移除自定义场景「${pName}」（需二次确认）`;
          del.textContent = '×';
          this._bindTwoStepDelete(del, '×', () => this.deleteCustomPack(p.id, 'scene'));
          wrap.appendChild(b);
          wrap.appendChild(exp);
          wrap.appendChild(del);
          sceneList.appendChild(wrap);
        });
      }

      // Sync Apple-style infinite-loop carousels for Step 1 (Characters) & Step 2 (Scenes)
      this._renderCarousel('char');
      this._renderCarousel('scene');
    }

    _getCarouselItems(kind) {
      const resolveThumb = (u) => {
        if (!u) return null;
        if (u.startsWith('data:') || u.startsWith('http://') || u.startsWith('https://')) return u;
        return `${this.hubOrigin || ''}${u}`;
      };
      if (kind === 'char') {
        const charPacks = this.packs.filter((p) => p.avatar);
        return [
          ...CHARACTER_CATALOG.filter((c) => c.id !== 'custom').map((c) => ({
            id: c.id, name: c.name, icon: c.icon, desc: c.tag, aura: c.aura, bg: c.bg, isCustom: false
          })),
          ...charPacks.map((p) => {
            const expr = (p.avatar && p.avatar.expressions) || {};
            const poses = (p.avatar && p.avatar.poses) || {};
            const ver = p.updatedAt ? `?v=${Math.round(p.updatedAt)}` : '';
            const rawThumb = resolveThumb(expr.default || Object.values(expr)[0] || poses.idle || Object.values(poses)[0]);
            const rigTag = p.avatar && p.avatar.rigMode === 'unified_chibi'
              ? '统一软萌骨骼 · v3'
              : p.avatar && p.avatar.rigMode === 'layered_2dof'
                ? '软萌双臂骨骼 · 自动升级'
                : p.avatar && p.avatar.rigMode === 'pose_sheet'
                  ? '软萌姿态集 · v3'
                  : '自定义卡通角色';
            return {
              id: `pack:${p.id}`,
              packId: p.id,
              isPack: true,
              name: p.name,
              icon: p.icon || '✨',
              thumb: rawThumb && !rawThumb.startsWith('data:') ? `${rawThumb}${rawThumb.includes('?') ? '' : ver}` : rawThumb,
              desc: rigTag,
              aura: '#8b5cf6',
              bg: 'linear-gradient(155deg, #fdfaff 0%, #ede9fe 100%)',
              isCustom: false
            };
          }),
          {
            id: 'custom',
            name: '自定义形象',
            icon: '➕',
            desc: `上传图片 · ${this._hostPlatformLabel()} 转卡通`,
            aura: '#7c3aed',
            bg: 'linear-gradient(155deg, #fcfaff 0%, #ede9fe 100%)',
            isCustom: true
          }
        ];
      }
      const scenePacks = this.packs.filter((p) => p.scene);
      return [
        ...SCENE_CATALOG.filter((s) => s.id !== 'custom').map((s) => ({
          id: s.id, name: s.name, icon: s.icon, desc: s.tag, aura: s.aura, bg: s.bg, isCustom: false
        })),
        ...scenePacks.map((p) => {
          const ver = p.updatedAt ? `?v=${Math.round(p.updatedAt)}` : '';
          const rawThumb = resolveThumb(p.scene && p.scene.background);
          return {
            id: `pack:${p.id}`,
            packId: p.id,
            isPack: true,
            name: p.name,
            icon: p.icon || '🌌',
            thumb: rawThumb && !rawThumb.startsWith('data:') ? `${rawThumb}${rawThumb.includes('?') ? '' : ver}` : rawThumb,
            desc: '自定义卡通场景',
            aura: '#8b5cf6',
            bg: 'linear-gradient(155deg, #fdfaff 0%, #ede9fe 100%)',
            isCustom: false
          };
        }),
        {
          id: 'custom',
          name: '自定义场景',
          icon: '🖼️',
          desc: `上传图片 · ${this._hostPlatformLabel()} 转卡通`,
          aura: '#7c3aed',
          bg: 'linear-gradient(155deg, #fcfaff 0%, #ede9fe 100%)',
          isCustom: true
        }
      ];
    }

    _updateCustomSlideWaitingText(slide, kind) {
      const st = this.customStylize[kind];
      if (!st || st.status !== 'waiting') return;
      const elapsed = Math.max(0, Math.floor((Date.now() - st.startedAt) / 1000));
      const phases = st.pendingPrompt
        ? ['等待对话触发 / 粘贴指令…', '接收生成包并自动热加载…', '可点「📋 复制指令」粘贴到对话']
        : (kind === 'char'
          ? ['提取参考头像特征…', '生图模型重绘卡通形象…', '正在封装热加载包…']
          : ['提取空间与氛围色调…', '生图模型重绘卡通场景…', '正在封装热加载包…']);
      const phaseIdx = elapsed < 4 ? 0 : (elapsed < 18 ? 1 : 2);
      const phaseEl = slide.querySelector('.ob-gen-phase');
      const timeEl = slide.querySelector('.ob-gen-elapsed');
      if (phaseEl) phaseEl.textContent = phases[phaseIdx];
      if (timeEl) timeEl.textContent = `${this._hostPlatformLabel()} · ${elapsed}s`;
    }

    _renderCustomSlideInner(slide, kind) {
      const st = this.customStylize[kind];
      const isScene = kind === 'scene';
      slide.classList.toggle('is-waiting', st.status === 'waiting');
      slide.classList.toggle('is-ready', st.status === 'ready' || st.status === 'raw');

      const triggerUpload = (e) => {
        if (e) e.stopPropagation();
        this._triggerUploadForKind(kind, st.packId || null);
      };

      if (st.status === 'waiting') {
        const copyBtnHtml = st.pendingPrompt
          ? '<button type="button" class="ob-mini-reupload ob-mini-copy">📋 复制指令</button>'
          : '';
        slide.innerHTML = `
          <div class="ob-custom-gen-box">
            <div class="ob-gen-preview-wrap${isScene ? ' is-scene' : ''}">
              <div class="ob-gen-preview-inner">
                ${safeImgUrl(st.refPreview) ? `<img class="ob-gen-preview-img" src="${safeImgUrl(st.refPreview)}" alt="reference" />` : ''}
                <div class="ob-gen-scanline"></div>
              </div>
            </div>
            <div class="ob-gen-phase">正在重绘卡通${isScene ? '场景' : '形象'}…</div>
            <div class="ob-gen-sub">
              <span class="ob-gen-elapsed">${escapeHtml(this._hostPlatformLabel())} · 0s</span>
              ${copyBtnHtml}
              <button type="button" class="ob-mini-reupload ob-mini-retry">重传</button>
              <button type="button" class="ob-mini-reupload ob-mini-cancel">取消</button>
            </div>
          </div>
        `;
        this._updateCustomSlideWaitingText(slide, kind);
        const copyBtn = slide.querySelector('.ob-mini-copy');
        if (copyBtn && st.pendingPrompt) {
          copyBtn.addEventListener('click', async (e) => {
            e.stopPropagation();
            try {
              await navigator.clipboard.writeText(st.pendingPrompt);
              copyBtn.textContent = '✅ 已复制';
              this.showToast(`📋 已复制定制指令！粘贴到 ${this._hostPlatformLabel()} 即可开始生成`);
              setTimeout(() => { copyBtn.textContent = '📋 复制指令'; }, 2200);
            } catch (_) {
              this.showToast('⚠️ 剪贴板不可用，直接在对话发任意消息也会自动注入');
            }
          });
        }
        const reBtn = slide.querySelector('.ob-mini-retry');
        if (reBtn) reBtn.addEventListener('click', triggerUpload);
        const cancelBtn = slide.querySelector('.ob-mini-cancel');
        if (cancelBtn) {
          cancelBtn.addEventListener('click', async (e) => {
            e.stopPropagation();
            if (st !== this.customStylize[kind]) return;
            st.cancelRequested = true;
            cancelBtn.disabled = true;
            if (st.launchPending) return;
            if (!await this.cancelSessionTask({ id: st.packId, packId: st.packId })) {
              st.cancelRequested = false;
              cancelBtn.disabled = false;
            }
          });
        }
        return;
      }

      if (st.status === 'ready' || st.status === 'raw') {
        const badgeText = st.status === 'ready'
          ? (isScene ? '✨ 卡通场景已同步' : '✨ 卡通形象已同步')
          : '📎 已使用原图';
        const revClass = st.justRevealed ? ' just-revealed' : '';
        const imgClass = isScene ? ' is-scene' : (st.isUpperBody ? ' is-upper-body' : '');
        st.justRevealed = false;
        const previewSrc = safeImgUrl(st.resultUrl || st.refPreview || '');
        slide.innerHTML = `
          <div class="ob-custom-result-box${revClass}">
            ${previewSrc ? `<img class="ob-result-img${imgClass}" src="${previewSrc}" alt="custom result" />` : ''}
            <span class="ob-result-badge">${badgeText}</span>
            <div class="ob-result-row">
              <button type="button" class="ob-mini-reupload ob-mini-overwrite">🔄 重绘覆盖</button>
              <button type="button" class="ob-mini-reupload ob-mini-danger">🗑️ 移除</button>
            </div>
          </div>
        `;
        const reBtn = slide.querySelector('.ob-mini-overwrite');
        if (reBtn) reBtn.addEventListener('click', triggerUpload);
        const delBtn = slide.querySelector('.ob-mini-danger');
        if (delBtn) {
          this._bindTwoStepDelete(delBtn, '🗑️ 移除', async () => {
            if (st.status === 'ready' && st.packId) {
              await this.deleteCustomPack(st.packId, kind);
            } else {
              this.customStylize[kind] = {
                status: 'idle',
                packId: null,
                refPreview: null,
                resultUrl: null,
                resultName: '',
                startedAt: 0,
                justRevealed: false
              };
              await this.saveConfig(isScene ? { scene: 'ai-lab', customScene: null } : { character: 'lab-leader', customAvatar: null });
              this._renderCarousel(kind, { forceCustomRefresh: true });
            }
          });
        }
        return;
      }

      slide.innerHTML = `
        <span class="ob-slide-icon">${isScene ? '🖼️' : '➕'}</span>
        <span class="ob-slide-title">${isScene ? '自定义场景' : '自定义形象'}</span>
        <button type="button" class="ob-slide-upload-btn">${isScene ? '📤 上传参考场景' : '📤 上传参考头像'}</button>
        <label class="ob-slide-raw-opt"><input class="ob-raw-sync" type="checkbox" ${this.useRawUpload ? 'checked' : ''} />无需重生成(直用原图)</label>
      `;
      const upBtn = slide.querySelector('.ob-slide-upload-btn');
      if (upBtn) upBtn.addEventListener('click', (e) => {
        if (e) e.stopPropagation();
        this._triggerUploadForKind(kind, null);
      });
      const rawLbl = slide.querySelector('.ob-slide-raw-opt');
      if (rawLbl) rawLbl.addEventListener('click', (e) => e.stopPropagation());
      const rawChk = slide.querySelector('.ob-raw-sync');
      if (rawChk) {
        rawChk.addEventListener('click', (e) => e.stopPropagation());
        rawChk.addEventListener('change', () => {
          this.useRawUpload = !!rawChk.checked;
          const rdChk = document.getElementById('rd-raw-upload');
          if (rdChk) rdChk.checked = this.useRawUpload;
          document.querySelectorAll('.ob-raw-sync').forEach((el) => { el.checked = this.useRawUpload; });
        });
      }
    }

    _renderCarousel(kind, opts = {}) {
      const stage = document.getElementById(kind === 'char' ? 'ob-char-stage' : 'ob-scene-stage');
      const dotsEl = document.getElementById(kind === 'char' ? 'ob-char-dots' : 'ob-scene-dots');
      const auraEl = document.getElementById(kind === 'char' ? 'ob-char-aura' : 'ob-scene-aura');
      const counterEl = document.getElementById(kind === 'char' ? 'ob-char-counter' : 'ob-scene-counter');
      if (!stage) return;

      const items = this._getCarouselItems(kind);
      const n = items.length;
      if (n === 0) return;
      const curIdx = ((this.carouselIdx[kind] || 0) % n + n) % n;
      this.carouselIdx[kind] = curIdx;

      // Persistent DOM keying: NEVER wipe stage.innerHTML on swipe so 3D gallery transitions glide smoothly!
      const sig = items.map((it) => `${it.id}:${it.name || ''}:${it.icon || ''}:${it.thumb || ''}`).join('|');
      const needsRebuild = sig !== this._carouselKeySig[kind] || stage.children.length !== n;

      if (needsRebuild) {
        this._carouselKeySig[kind] = sig;
        stage.innerHTML = '';
        items.forEach((item, i) => {
          const slide = document.createElement('div');
          slide.className = `ob-slide${item.isCustom ? ' is-custom' : ''}`;
          slide.dataset.slideIdx = String(i);
          slide.dataset.slideId = item.id;
          slide.style.setProperty('--slide-aura', item.aura || '#2563eb');
          slide.style.setProperty('--slide-bg', item.bg || 'linear-gradient(155deg, #ffffff 0%, #f8fafc 100%)');

          if (item.isCustom) {
            this._renderCustomSlideInner(slide, kind);
          } else if (item.isPack) {
            slide.classList.add('is-pack');
            const thumbSrc = safeImgUrl(item.thumb);
            const safeName = escapeHtml(item.name || item.packId || '自定义包');
            const safeIcon = escapeHtml(item.icon || '✨');
            slide.innerHTML = `
              ${thumbSrc ? `<img class="ob-slide-thumb${kind === 'scene' ? ' scene-thumb' : ''}" src="${thumbSrc}" alt="${safeName}" />` : `<span class="ob-slide-icon">${safeIcon}</span>`}
              <span class="ob-slide-title">${safeName}</span>
              <div class="ob-pack-actions">
                <button type="button" class="ob-mini-reupload ob-pack-overwrite">🔄 重绘覆盖</button>
                <button type="button" class="ob-mini-reupload ob-mini-danger ob-pack-delete">🗑️ 删除</button>
              </div>
            `;
            const owBtn = slide.querySelector('.ob-pack-overwrite');
            if (owBtn) {
              owBtn.addEventListener('click', (e) => {
                e.stopPropagation();
                this._triggerUploadForKind(kind, item.packId);
              });
            }
            const delBtn = slide.querySelector('.ob-pack-delete');
            if (delBtn) {
              this._bindTwoStepDelete(delBtn, '🗑️ 删除', () => this.deleteCustomPack(item.packId, kind));
            }
          } else {
            slide.innerHTML = `
              <span class="ob-slide-icon">${escapeHtml(item.icon)}</span>
              <span class="ob-slide-title">${escapeHtml(item.name)}</span>
              <span class="ob-slide-desc">${escapeHtml(item.desc)}</span>
            `;
          }

          slide.addEventListener('click', (e) => {
            if (stage.dataset.justDragged === '1') return;
            const liveCur = this.carouselIdx[kind] || 0;
            const d = (i - liveCur + n) % n;
            if (d === 0) {
              if (item.isCustom) {
                const st = this.customStylize[kind];
                if (st.status === 'idle') {
                  this._triggerUploadForKind(kind, null);
                } else if (st.status === 'ready' && st.packId) {
                  this.saveConfig(kind === 'char' ? { character: `pack:${st.packId}` } : { scene: `pack:${st.packId}` });
                }
              } else {
                this.saveConfig(kind === 'char' ? { character: item.id } : { scene: item.id });
              }
            } else {
              const stepDir = d <= n / 2 ? 1 : -1;
              this._stepCarousel(kind, stepDir);
            }
          });
          stage.appendChild(slide);
        });
      } else if (opts.forceCustomRefresh) {
        const customSlide = stage.querySelector('.ob-slide.is-custom');
        if (customSlide) this._renderCustomSlideInner(customSlide, kind);
      }

      // Update directional 3D arc classes in-place for silky spring transitions!
      const slides = Array.from(stage.children);
      slides.forEach((slide, i) => {
        const diff = (i - curIdx + n) % n;
        let posClass = 'pos-hidden';
        if (diff === 0) posClass = 'pos-center';
        else if (diff === 1) posClass = 'pos-next';
        else if (diff === n - 1) posClass = 'pos-prev';
        else if (diff === 2 && n >= 5) posClass = 'pos-far-next';
        else if (diff === n - 2 && n >= 5) posClass = 'pos-far-prev';

        slide.classList.remove('pos-center', 'pos-prev', 'pos-next', 'pos-far-prev', 'pos-far-next', 'pos-hidden', 'sheen-burst');
        slide.classList.add(posClass);
        if (posClass === 'pos-center' && opts.animateSheen) {
          void slide.offsetWidth;
          slide.classList.add('sheen-burst');
        }
      });

      // Tint the ambient aura orb behind the active gallery card
      const activeItem = items[curIdx];
      if (auraEl && activeItem) {
        const aura = activeItem.aura || '#2563eb';
        auraEl.style.background = `radial-gradient(circle, ${aura}48 0%, ${aura}1c 48%, rgba(255,255,255,0) 74%)`;
      }

      if (counterEl) {
        const pad = (v) => String(v).padStart(2, '0');
        counterEl.textContent = `${pad(curIdx + 1)} / ${pad(n)}`;
      }

      if (dotsEl) {
        if (dotsEl.children.length !== n) {
          dotsEl.innerHTML = '';
          items.forEach((_, i) => {
            const d = document.createElement('button');
            d.type = 'button';
            d.className = 'ob-c-dot';
            d.addEventListener('click', () => this._selectCarouselIndex(kind, i));
            dotsEl.appendChild(d);
          });
        }
        Array.from(dotsEl.children).forEach((d, i) => {
          d.classList.toggle('active', i === curIdx);
        });
      }

      this._syncOnboardingNextGate(kind);
    }

    _getStepGateState(kind) {
      const items = this._getCarouselItems(kind);
      const curItem = items[this.carouselIdx[kind] || 0] || null;
      const st = this.customStylize[kind] || { status: 'idle' };
      const label = kind === 'scene' ? '场景' : '形象';
      if (st.status === 'waiting') {
        return {
          blocked: true,
          waiting: true,
          btnText: `⏳ 等待卡通${label}回显…`,
          reason: `⏳ 请等待 ${this._hostPlatformLabel()} 生成卡通${label}并回显后再进入下一步（或点击「取消」）`
        };
      }
      if (curItem && curItem.isCustom && st.status === 'idle') {
        return {
          blocked: true,
          waiting: false,
          btnText: `请先上传${label}图或滑动选内置`,
          reason: `📤 请先上传参考${label}图等待回显，或左右滑动选择内置${label}~`
        };
      }
      const nextLabel = kind === 'scene' ? '下一步：选功能 →' : '下一步：选场景 →';
      return {
        blocked: false,
        waiting: false,
        btnText: st.status === 'ready' && curItem && curItem.isCustom ? `✨ ${nextLabel}` : nextLabel,
        reason: ''
      };
    }

    _syncOnboardingNextGate(kind) {
      const btn = document.getElementById(kind === 'scene' ? 'ob-scene-next' : 'ob-char-next');
      if (!btn) return;
      const g = this._getStepGateState(kind);
      btn.disabled = g.blocked;
      btn.classList.toggle('is-locked', g.blocked);
      btn.classList.toggle('is-waiting-lock', g.waiting);
      btn.textContent = g.btnText;
    }

    _selectCarouselIndex(kind, idx) {
      const items = this._getCarouselItems(kind);
      const n = items.length;
      if (!n) return;
      const next = ((idx % n) + n) % n;
      const changed = next !== this.carouselIdx[kind];
      this.carouselIdx[kind] = next;
      const item = items[next];
      if (item && !item.isCustom) {
        this.saveConfig(kind === 'char' ? { character: item.id } : { scene: item.id });
      } else if (item && item.isCustom) {
        const st = this.customStylize[kind];
        if (st && st.status === 'ready' && st.packId) {
          this.saveConfig(kind === 'char' ? { character: `pack:${st.packId}` } : { scene: `pack:${st.packId}` });
        }
      }
      this._renderCarousel(kind, { animateSheen: changed });
      if (changed && this.sfx && typeof this.sfx.playPageFlip === 'function') {
        this.sfx.playPageFlip();
      }
    }

    _stepCarousel(kind, delta) {
      this._selectCarouselIndex(kind, (this.carouselIdx[kind] || 0) + delta);
    }

    _renderCustomAnimationButtons() {
      const wrap = document.getElementById('rd-custom-anim-wrap');
      const list = document.getElementById('rd-custom-anim-list');
      if (!wrap || !list) return;
      const anims = [];
      for (const p of this.packs) {
        for (const a of (p.customAnimations || [])) {
          anims.push(a);
        }
      }
      if (anims.length === 0) {
        wrap.style.display = 'none';
        return;
      }
      wrap.style.display = '';
      list.innerHTML = '';
      anims.forEach((a) => {
        const lbl = String((a && (a.label || a.name || a.id)) || '动作');
        const b = document.createElement('button');
        b.className = 'rd-pill';
        b.style.setProperty('--accent', '#7c3aed');
        b.textContent = `${(a && a.icon) || '✨'}${lbl.slice(0, 4)}`;
        b.title = lbl;
        b.addEventListener('click', () => this.playCustomAnimation(a));
        list.appendChild(b);
      });
    }

    // =========================================================================
    // Apple "Hello"-Style 5-Step Onboarding & Local Agent Co-Creation
    // =========================================================================

    _initOnboarding() {
      this._renderDynamicStyleLists();

      // Step 3: Modular Reusable Capabilities opt-in/opt-out chips
      const modGrid = document.getElementById('ob-module-grid');
      if (modGrid) {
        modGrid.innerHTML = '';
        MODULE_CATALOG.forEach((m) => {
          const b = document.createElement('button');
          b.type = 'button';
          b.className = 'ob-mod-chip enabled';
          b.dataset.modKey = m.key;
          b.innerHTML = `<span>${m.label}</span><span class="ob-mod-badge">已启用</span>`;
          b.addEventListener('click', () => {
            const cur = !!(this.config.modules && this.config.modules[m.key]);
            this.saveConfig({ modules: { [m.key]: !cur } });
          });
          modGrid.appendChild(b);
        });
      }

      // Bind artistic follow-the-cursor circular swipe, arrow buttons & wheel for both Carousels!
      document.querySelectorAll('.ob-carousel').forEach((el) => {
        const kind = el.dataset.carousel;
        el.querySelectorAll('.ob-nav-arrow').forEach((btn) => {
          btn.addEventListener('click', () => {
            this._stepCarousel(kind, parseInt(btn.dataset.dir, 10) || 1);
          });
        });

        const vp = el.querySelector('.ob-carousel-viewport');
        const stage = el.querySelector('.ob-carousel-stage');
        if (vp && stage) {
          let dragStartX = null;
          let dragStartT = 0;
          let activePointerId = null;

          const clearDragVars = () => {
            stage.classList.remove('is-dragging');
            stage.style.removeProperty('--drag-x');
            stage.style.removeProperty('--drag-ry');
            stage.style.removeProperty('--drag-rz');
            stage.style.removeProperty('--drag-cscale');
            stage.style.removeProperty('--drag-prev-boost');
            stage.style.removeProperty('--drag-next-boost');
          };

          vp.addEventListener('pointerdown', (e) => {
            if (e.target.closest('button, input, label')) return;
            dragStartX = e.clientX;
            dragStartT = performance.now();
            activePointerId = e.pointerId;
            stage.dataset.justDragged = '0';
            try { vp.setPointerCapture(e.pointerId); } catch (_) {}
          });

          vp.addEventListener('pointermove', (e) => {
            if (dragStartX === null) return;
            const dx = e.clientX - dragStartX;
            if (Math.abs(dx) < 4) return;
            stage.classList.add('is-dragging');
            const clamped = Math.max(-150, Math.min(150, dx));
            const ratio = clamped / 150;
            stage.style.setProperty('--drag-x', `${(clamped * 0.56).toFixed(1)}px`);
            stage.style.setProperty('--drag-ry', `${(ratio * 18).toFixed(2)}deg`);
            stage.style.setProperty('--drag-rz', `${(ratio * 3.2).toFixed(2)}deg`);
            stage.style.setProperty('--drag-cscale', `${(1 - Math.abs(ratio) * 0.1).toFixed(3)}`);
            stage.style.setProperty('--drag-prev-boost', `${Math.max(0, ratio * 0.14).toFixed(3)}`);
            stage.style.setProperty('--drag-next-boost', `${Math.max(0, -ratio * 0.14).toFixed(3)}`);
          });

          const finishDrag = (e) => {
            if (dragStartX === null) return;
            const dx = e ? (e.clientX - dragStartX) : 0;
            const dt = Math.max(16, performance.now() - dragStartT);
            const vx = dx / dt;
            dragStartX = null;
            if (activePointerId !== null) {
              try { vp.releasePointerCapture(activePointerId); } catch (_) {}
              activePointerId = null;
            }
            clearDragVars();
            if (Math.abs(dx) >= 24 || Math.abs(vx) >= 0.38) {
              stage.dataset.justDragged = '1';
              setTimeout(() => { stage.dataset.justDragged = '0'; }, 80);
              this._stepCarousel(kind, dx < 0 ? 1 : -1);
            }
          };

          vp.addEventListener('pointerup', finishDrag);
          vp.addEventListener('pointercancel', () => finishDrag(null));

          let lastWheelAt = 0;
          vp.addEventListener('wheel', (e) => {
            const dominant = Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY;
            if (Math.abs(dominant) < 10) return;
            e.preventDefault();
            const now = performance.now();
            if (now - lastWheelAt < 280) return;
            lastWheelAt = now;
            this._stepCarousel(kind, dominant > 0 ? 1 : -1);
          }, { passive: false });
        }
      });

      // Keyboard Left/Right support while on Step 1 or Step 2 of Onboarding
      global.addEventListener('keydown', (e) => {
        const ov = document.getElementById('onboarding-overlay');
        if (!ov || !ov.classList.contains('open')) return;
        if (this.obStep === 1 && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) {
          e.preventDefault();
          this._stepCarousel('char', e.key === 'ArrowRight' ? 1 : -1);
        } else if (this.obStep === 2 && (e.key === 'ArrowLeft' || e.key === 'ArrowRight')) {
          e.preventDefault();
          this._stepCarousel('scene', e.key === 'ArrowRight' ? 1 : -1);
        }
      });

      const startBtn = document.getElementById('ob-start-btn');
      if (startBtn) startBtn.addEventListener('click', () => this._setOnboardingStep(1));

      const skipBtn = document.getElementById('ob-skip-btn');
      if (skipBtn) skipBtn.addEventListener('click', () => this.closeOnboarding(true));

      document.querySelectorAll('[data-ob-nav]').forEach((btn) => {
        btn.addEventListener('click', () => {
          const delta = parseInt(btn.dataset.obNav, 10) || 0;
          if (delta > 0 && (this.obStep === 1 || this.obStep === 2)) {
            const kind = this.obStep === 1 ? 'char' : 'scene';
            const g = this._getStepGateState(kind);
            if (g.blocked) {
              const stEl = document.getElementById(kind === 'scene' ? 'ob-scene-status' : 'ob-char-status');
              if (stEl && g.reason) stEl.textContent = g.reason;
              return;
            }
          }
          this._setOnboardingStep(this.obStep + delta);
        });
      });

      const finishBtn = document.getElementById('ob-finish-btn');
      if (finishBtn) {
        finishBtn.addEventListener('click', () => {
          this.closeOnboarding(true);
          this.triggerReaction('confetti');
          this.setMessage('🎉 DeskMate 定制完成！现在一起开始高效工作吧~', 4.6, true);
        });
      }
    }

    _refreshOnboardingSummary() {
      const box = document.getElementById('ob-summary-pills');
      if (!box) return;
      const pkChar = this.packs.find((p) => `pack:${p.id}` === this.config.character);
      const pkScene = this.packs.find((p) => `pack:${p.id}` === this.config.scene);
      const ch = pkChar
        ? { icon: pkChar.icon || '✨', name: pkChar.name }
        : (CHARACTER_CATALOG.find((c) => c.id === this.config.character) || CHARACTER_CATALOG[0]);
      const sc = pkScene
        ? { icon: pkScene.icon || '🌌', name: pkScene.name }
        : (SCENE_CATALOG.find((s) => s.id === this.config.scene) || SCENE_CATALOG[0]);
      const enabledCount = Object.values(this.config.modules || DEFAULT_MODULES).filter(Boolean).length;
      box.innerHTML = `
        <span class="ob-summary-pill">伙伴：${escapeHtml(ch.icon)} ${escapeHtml(ch.name)}</span>
        <span class="ob-summary-pill">场景：${escapeHtml(sc.icon)} ${escapeHtml(sc.name)}</span>
        <span class="ob-summary-pill">已启模块：${enabledCount}/${MODULE_CATALOG.length}</span>
      `;
    }

    openOnboarding(step = 0) {
      const ov = document.getElementById('onboarding-overlay');
      if (!ov) return;
      if (this.appMode === 'snake' && this.snakeScene && this.snakeScene.phase === 'playing') {
        this.snakeScene.togglePause();
      }
      // Sync carousel selection indices to active character & scene before showing
      ['char', 'scene'].forEach((kind) => {
        const items = this._getCarouselItems(kind);
        const curVal = kind === 'char' ? this.config.character : this.config.scene;
        const found = items.findIndex((it) => it.id === curVal);
        if (found >= 0) this.carouselIdx[kind] = found;
        this._renderCarousel(kind, { forceCustomRefresh: true });
      });
      document.body.classList.add('onboarding-active');
      ov.classList.add('open');
      ov.setAttribute('aria-hidden', 'false');
      this._setOnboardingStep(step);
      this._refreshOnboardingSummary();

      if (this.obHelloTimer) {
        clearInterval(this.obHelloTimer);
        this.obHelloTimer = null;
      }
      if (this.obStep === 0) {
        let idx = 0;
        const wordEl = document.getElementById('ob-hello-word');
        if (wordEl) {
          wordEl.textContent = HELLO_GREETINGS[0];
          this.obHelloTimer = setInterval(() => {
            idx = (idx + 1) % HELLO_GREETINGS.length;
            wordEl.style.opacity = '0';
            wordEl.style.transform = 'translateY(4px)';
            setTimeout(() => {
              wordEl.textContent = HELLO_GREETINGS[idx];
              wordEl.style.opacity = '1';
              wordEl.style.transform = 'translateY(0)';
            }, 220);
          }, 2000);
        }
      }
    }

    closeOnboarding(markComplete = false) {
      const ov = document.getElementById('onboarding-overlay');
      if (ov) {
        ov.classList.remove('open');
        ov.setAttribute('aria-hidden', 'true');
      }
      document.documentElement.classList.remove('boot-onboarding');
      document.body.classList.remove('onboarding-active');
      if (this.obHelloTimer) {
        clearInterval(this.obHelloTimer);
        this.obHelloTimer = null;
      }
      if (markComplete && !this.config.onboardingCompleted) {
        this.saveConfig({ onboardingCompleted: true });
      }
      setTimeout(() => this.scene.resize(), 40);
    }

    _setOnboardingStep(step) {
      this.obStep = Math.max(0, Math.min(4, step));
      if (this.obStep !== 0 && this.obHelloTimer) {
        clearInterval(this.obHelloTimer);
        this.obHelloTimer = null;
      }
      document.querySelectorAll('.ob-step').forEach((el) => {
        el.classList.toggle('active', parseInt(el.dataset.obStep, 10) === this.obStep);
      });
      document.querySelectorAll('.ob-dot').forEach((dot) => {
        dot.classList.toggle('active', parseInt(dot.dataset.step, 10) === this.obStep);
      });
      if (this.obStep === 4) this._refreshOnboardingSummary();
    }

    // =========================================================================
    // Client-Side Resized Custom Avatar & Scene Image Uploaders
    // =========================================================================

    _initCustomUploaders() {
      const resizeImageFile = (file, maxW, maxH, mime, quality) => new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onerror = () => reject(new Error('read failed'));
        reader.onload = () => {
          const img = new Image();
          img.onerror = () => reject(new Error('decode failed'));
          img.onload = () => {
            if (!img.width || !img.height) {
              reject(new Error('invalid image dimensions'));
              return;
            }
            const scale = Math.min(1, maxW / img.width, maxH / img.height);
            const tw = Math.max(32, Math.round(img.width * scale));
            const th = Math.max(32, Math.round(img.height * scale));
            const off = document.createElement('canvas');
            off.width = tw;
            off.height = th;
            const octx = off.getContext('2d');
            octx.drawImage(img, 0, 0, tw, th);
            resolve(off.toDataURL(mime, quality));
          };
          img.src = reader.result;
        };
        reader.readAsDataURL(file);
      });

      const shouldUseRawUpload = () => {
        const rdChk = document.getElementById('rd-raw-upload');
        return Boolean(this.useRawUpload || (rdChk && rdChk.checked));
      };

      const dispatchReferenceStylize = async (kind, dataUrl, filename) => {
        const slotKey = kind === 'scene' ? 'scene' : 'char';
        const overwriteId = this.pendingOverwritePackId[slotKey] || null;
        this.pendingOverwritePackId[slotKey] = null;
        const statusEl = document.getElementById(slotKey === 'scene' ? 'ob-scene-status' : 'ob-char-status');
        const platLbl = this._hostPlatformLabel();

        // Immediately switch the onboarding Custom Slide into live iridescent waiting mode!
        const request = this.customStylize[slotKey] = {
          status: 'waiting',
          launchPending: true,
          packId: overwriteId,
          refPreview: dataUrl,
          resultUrl: null,
          resultName: '',
          startedAt: Date.now(),
          justRevealed: false
        };
        this._focusCustomSlide(slotKey);
        this._startStylizeTimers();
        if (statusEl) {
          statusEl.textContent = overwriteId
            ? `🎨 正在拉起 ${platLbl} 重新生成并覆盖原定制包「${overwriteId}」，请稍候...`
            : `🎨 正在拉起 ${platLbl} 提取参考图特征并重绘标准卡通风格，请稍候...`;
        }
        const launchMsg = `🚀 正在直接启动 ${platLbl} 新会话生成卡通${kind === 'scene' ? '场景' : '形象'}，请稍候...`;
        this.setMessage(launchMsg, 8.0, true);
        if (typeof this.showToast === 'function') {
          this.showToast(`🚀 正在启动 ${platLbl} 新会话...`);
        }

        if (this.hubOrigin) {
          try {
            const res = await fetch(`${this.hubOrigin}/api/upload-reference`, {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({
                kind,
                dataUrl,
                filename,
                wantAnimations: kind === 'avatar',
                overwritePackId: overwriteId
              })
            });
            const data = await res.json();
            const item = data && data.item ? data.item : null;
            request.launchPending = false;
            if (item && item.packId) {
              request.packId = item.packId;
              if (request.cancelRequested) {
                if (!await this.cancelSessionTask({ id: item.packId, packId: item.packId })) {
                  request.cancelRequested = false;
                  this._renderCarousel(slotKey, { forceCustomRefresh: true });
                }
                return;
              }
            }
            if (this.customStylize[slotKey] !== request || request.status !== 'waiting') return;
            if (item && item.autoStarted) {
              const msg = `🚀 已直接启动 ${platLbl} 新会话生成卡通${kind === 'scene' ? '场景' : '形象'}，完成后将自动热加载生效并清理临时会话！`;
              if (statusEl) statusEl.textContent = msg;
              this.setMessage(msg, 4.8, true);
              if (typeof this.showToast === 'function') {
                this.showToast(`🚀 已直启 ${platLbl} 新会话生图`);
              }
              const dock = document.getElementById('right-dock');
              if (dock && !dock.classList.contains('pinned')) {
                dock.classList.remove('open');
              }
              return;
            }
            // If running inside ChatGPT Desktop / Codex MCP Sidebar Panel, forward task directly into host chat!
            if (item && item.prompt && this.isMcpPanel && global.parent && global.parent !== global) {
              try {
                global.parent.postMessage({
                  type: 'DESKMATE_SEND_HOST_MESSAGE',
                  text: `请立即调用 deskmate 的 avatar_poll_inbox(clear=true) 读取我的定制任务并严格按 deskmate.pack/v3 规范完成热加载！`
                }, '*');
                const msg = `🚀 已通过侧边栏面板直发定制任务给 ${platLbl}，完成后自动热加载！`;
                if (statusEl) statusEl.textContent = msg;
                this.setMessage(msg, 5.2, true);
                return;
              } catch (_) {}
            }
            if (item && item.deepLinkOpened) {
              this.customStylize[slotKey].pendingPrompt = item.prompt || null;
              this._renderCarousel(slotKey, { forceCustomRefresh: true });
              const msg = `🚀 已直接拉起 ${platLbl} 新会话并填好指令（按回车即可自动生成并热加载）！`;
              if (statusEl) statusEl.textContent = msg;
              this.setMessage(msg, 5.5, true);
              if (typeof this.showToast === 'function') {
                this.showToast(`🚀 已拉起 ${platLbl} 新会话 · 按回车开始`);
              }
              const dock = document.getElementById('right-dock');
              if (dock && !dock.classList.contains('pinned')) {
                dock.classList.remove('open');
              }
              return;
            }
            if (item && item.queued && item.prompt) {
              this.customStylize[slotKey].pendingPrompt = item.prompt;
              this._renderCarousel(slotKey, { forceCustomRefresh: true });
              const msg = `📥 任务已就绪！在 ${platLbl} 发任意消息即可自动触发，或点「📋 复制指令」粘贴发送，完成后自动热加载！`;
              if (statusEl) statusEl.textContent = msg;
              this.setMessage(msg, 6.0, true);
              if (typeof this.showToast === 'function') {
                this.showToast(`📥 已入队 · 可在 ${platLbl} 触发或复制指令`);
              }
              return;
            }
          } catch (_) {}
        }
        this.customStylize[slotKey].status = 'idle';
        this._renderCarousel(slotKey, { forceCustomRefresh: true });
        this._stopStylizeTimersIfIdle();
        const warn = `⏳ 未连接到 ${platLbl} 桥接，无法自动重绘卡通风（如需直接使用原图，请勾选「无需重生成」）。`;
        if (statusEl) statusEl.textContent = warn;
        this.setMessage(warn, 4.2, true);
      };

      const avatarInp = document.getElementById('upload-avatar-input');
      if (avatarInp) {
        avatarInp.addEventListener('change', async () => {
          const file = avatarInp.files && avatarInp.files[0];
          avatarInp.value = '';
          if (!file) return;
          try {
            const dataUrl = await resizeImageFile(file, 512, 512, 'image/png', 0.92);
            if (shouldUseRawUpload()) {
              this.customStylize.char = {
                status: 'raw',
                packId: null,
                refPreview: dataUrl,
                resultUrl: dataUrl,
                resultName: file.name.replace(/\.[^.]+$/, '') || '自定义头像',
                startedAt: Date.now(),
                justRevealed: true
              };
              await this.saveConfig({ character: 'custom', customAvatar: dataUrl });
              this._focusCustomSlide('char');
              const charSt = document.getElementById('ob-char-status');
              if (charSt) charSt.textContent = '📎 已按要求直接使用原图作为头像，可点击下一步~';
              this.setMessage('🎭 已按要求直接使用原图作为头像！', 3.2, true);
            } else {
              await dispatchReferenceStylize('avatar', dataUrl, file.name);
            }
          } catch (_) {
            this.setMessage('⚠️ 图片解析失败，请换一张 PNG/JPG 试试~', 3.4, true);
          }
        });
      }

      const sceneInp = document.getElementById('upload-scene-input');
      if (sceneInp) {
        sceneInp.addEventListener('change', async () => {
          const file = sceneInp.files && sceneInp.files[0];
          sceneInp.value = '';
          if (!file) return;
          try {
            const dataUrl = await resizeImageFile(file, 960, 580, 'image/jpeg', 0.88);
            if (shouldUseRawUpload()) {
              this.customStylize.scene = {
                status: 'raw',
                packId: null,
                refPreview: dataUrl,
                resultUrl: dataUrl,
                resultName: file.name.replace(/\.[^.]+$/, '') || '自定义场景',
                startedAt: Date.now(),
                justRevealed: true
              };
              await this.saveConfig({ scene: 'custom', customScene: dataUrl });
              this._focusCustomSlide('scene');
              const sceneSt = document.getElementById('ob-scene-status');
              if (sceneSt) sceneSt.textContent = '📎 已按要求直接使用原图作为场景背景，可点击下一步~';
              this.setMessage('🖼️ 已按要求直接使用原图作为场景背景！', 3.2, true);
            } else {
              await dispatchReferenceStylize('scene', dataUrl, file.name);
            }
          } catch (_) {
            this.setMessage('⚠️ 背景图解析失败，请换一张 PNG/JPG 试试~', 3.4, true);
          }
        });
      }
    }

    // =========================================================================
    // Reusable Tool Actions
    // =========================================================================

    _togglePomodoro() {
      if (this.config.modules && !this.config.modules.pomodoro) return;
      const active = this.scene.togglePomodoro(25);
      const btn = document.getElementById('rd-tool-pomo');
      const studioBtn = document.getElementById('btn-pomodoro');
      const syncLabel = () => {
        const on = Boolean(this.scene && this.scene.pomodoro && this.scene.pomodoro.active);
        const rem = on ? Math.max(0, Math.ceil(this.scene.pomodoro.remainingSec)) : 0;
        const mm = String(Math.floor(rem / 60)).padStart(2, '0');
        const ss = String(rem % 60).padStart(2, '0');
        if (btn) {
          btn.classList.toggle('active', on);
          btn.textContent = on ? `🍅${mm}:${ss}` : '🍅番茄钟';
        }
        if (studioBtn) {
          studioBtn.classList.toggle('active', on);
          studioBtn.textContent = on ? `🍅 ${mm}:${ss}` : '🍅 番茄钟';
        }
        if (!on && this._pomoUiTimer) {
          clearInterval(this._pomoUiTimer);
          this._pomoUiTimer = null;
        }
      };
      if (this._pomoUiTimer) {
        clearInterval(this._pomoUiTimer);
        this._pomoUiTimer = null;
      }
      syncLabel();
      if (active) {
        this._pomoUiTimer = setInterval(syncLabel, 1000);
      }
    }

    async cycleOpacity() {
      if (this.hubOrigin) {
        const res = await this._postWindow('/api/window/opacity');
        if (res && typeof res.opacity === 'number') {
          this.applyConfig({ opacity: res.opacity }, false);
          return;
        }
      }
      const presets = [1.0, 0.82, 0.62];
      const idx = presets.findIndex((p) => Math.abs((this.config.opacity || 1) - p) < 0.06);
      const next = presets[(idx + 1) % presets.length];
      const stageCard = document.querySelector('.stage-card');
      if (stageCard) stageCard.style.opacity = String(next);
      this.applyConfig({ opacity: next }, false);
    }

    async takeSnapshot() {
      try {
        const isSnake = this.appMode === 'snake' && this.snakeCanvas;
        if (!isSnake) this.scene.triggerSnapshotFlash();
        const targetCanvas = isSnake ? this.snakeCanvas : this.canvas;
        const dataUrl = targetCanvas.toDataURL('image/png');
        if (this.hubOrigin) {
          const res = await fetch(`${this.hubOrigin}/api/snapshot`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ dataUrl })
          });
          const data = await res.json();
          if (data && data.ok) {
            this.setMessage(`📸 截屏已保存：${data.filename}`, 3.8, true);
            return;
          }
        }
        const a = document.createElement('a');
        a.href = dataUrl;
        a.download = `DeskMate-${Date.now()}.png`;
        a.click();
        this.setMessage('📸 已导出当前画面截屏！', 3.2, true);
      } catch (_) {
        this.setMessage('⚠️ 截屏导出失败', 2.8, true);
      }
    }

    async clearCompletedSessions() {
      if (this.hubOrigin) {
        try {
          const res = await fetch(`${this.hubOrigin}/api/sessions/clear_completed`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: '{}'
          });
          const data = await res.json();
          if (data && data.count === 0) {
            this.setMessage('当前没有已完成的云朵需要清理~', 2.6, true);
          }
          return;
        } catch (_) {}
      }
      const remain = this.scene.sessions.filter((s) => s.status !== 'completed');
      this.scene.setSessions(remain, remain.length ? remain[remain.length - 1].id : null);
    }

    _syncUIState(state) {
      const meta = global.AVATAR_STATES[state];
      document.querySelectorAll('.state-btn, .rd-pill[data-state]').forEach((btn) => {
        btn.classList.toggle('active', btn.dataset.state === state);
      });

      const badge = document.getElementById('hud-state-badge');
      if (badge && meta) {
        badge.style.setProperty('--badge-color', meta.color);
        badge.innerHTML = `<span class="dot"></span>${meta.icon} ${meta.label} <small>${meta.en}</small>`;
      }
      if (this.appMode === 'snake') {
        this._updateAmbientAgentPill(state, null, false);
      }
    }

    _initExternalBridge() {
      const isTrustedOrigin = (origin, source) => {
        if (source === global.parent && this.isMcpPanel) return true;
        if (!origin || origin === 'null') return source === global.parent;
        if (origin === global.location.origin) return true;
        if (this.hubOrigin && origin === this.hubOrigin) return true;
        return /^https?:\/\/(127\.0\.0\.1|localhost|\[::1\])(:\d+)?$/i.test(origin);
      };
      global.addEventListener('message', (event) => {
        if (!isTrustedOrigin(event.origin, event.source)) return;
        const data = event.data;
        if (!data || typeof data !== 'object') return;
        if (data.type === 'AGENT_AVATAR_STATE' && data.state) {
          this.setState(data.state, {
            message: data.message,
            progress: data.progress,
            intensity: data.intensity
          });
        } else if (data.type === 'AGENT_AVATAR_MESSAGE' && data.text) {
          this.setMessage(data.text, data.duration || 5.5);
        } else if (data.type === 'AGENT_AVATAR_REACTION' && data.reaction) {
          this.triggerReaction(data.reaction);
        } else if (data.type === 'AGENT_AVATAR_COMPACT') {
          this.setCompactMode(!!data.enabled);
        } else if (data.type === 'DESKMATE_CONFIG' && data.config) {
          this.saveConfig(data.config);
        }
      });
    }

    _applyInitialParams() {
      const params = new URLSearchParams(global.location.search);
      if (params.get('onboarding') === '1') {
        this.forceOnboardingParam = true;
        this._onboardingAutoOpened = true;
        this.openOnboarding(0);
      }
      const compact = params.get('compact');
      if (compact === '1' || compact === 'true') {
        this.setCompactMode(true);
      }
      const embed = params.get('embed');
      if (embed === '1' || embed === 'true') {
        document.body.classList.add('embed-mode');
        this.setCompactMode(true);
      }
      this.isMcpPanel = (params.get('host') || '').toLowerCase() === 'mcp-panel';
      const osParam = (params.get('os') || '').toLowerCase();
      this.hostOs = osParam || (navigator.userAgent.toLowerCase().includes('linux') ? 'linux' : 'win');
      const desktop = params.get('desktop');
      if (desktop === '1' || desktop === 'true') {
        document.body.classList.add('desktop-app');
        document.body.classList.add(`os-${this.hostOs}`);
        this.setCompactMode(true);
        this._initDesktopControls();
      }
      const sound = params.get('sound');
      if (sound === '0' || sound === 'false') {
        this.setSoundEnabled(false);
      }

      if (global.location.protocol !== 'http:' && global.location.protocol !== 'https:') {
        try {
          const saved = JSON.parse(localStorage.getItem('deskmate_config_v2') || 'null');
          if (saved) this.applyConfig(saved, false);
        } catch (_) {}
        if (this.forceOnboardingParam) {
          this.openOnboarding(0);
        }
      }

      const modeParam = params.get('mode');
      if (modeParam === 'snake' || modeParam === 'work') {
        this.setAppMode(modeParam, false, true);
      }

      const initialState = params.get('state');
      const initialMsg = params.get('message');
      if (initialState && global.AVATAR_STATES[initialState]) {
        this.setState(initialState, { message: initialMsg || undefined, silent: true, _manual: true });
      } else {
        this.setState('idle', {
          message: 'DeskMate 已就绪！右侧滑出抽屉可切换 12 大场景、萌宠贪吃蛇或定制专属软萌形象~',
          silent: true,
          _manual: true
        });
      }
    }

    async _postWindow(path, body = {}) {
      try {
        const url = /^https?:\/\//i.test(path) ? path : `${this.hubOrigin || ''}${path}`;
        const res = await fetch(url, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(body)
        });
        return await res.json();
      } catch (_) {
        return null;
      }
    }

    _initDesktopControls() {
      const dragEl = document.getElementById('dt-drag');
      if (dragEl) {
        if (this.hostOs !== 'win') {
          // On Linux/macOS, pywebview-drag-region / CSS app-region handles native window drag
          dragEl.classList.add('pywebview-drag-region');
        } else {
          // On Windows, strip pywebview-drag-region so it never fights our hardware-verified Win32 drag tracker!
          dragEl.classList.remove('pywebview-drag-region');
          let dragPending = false;
          let dragStarted = false;
          let startX = 0;
          let startY = 0;

          const finishDrag = () => {
            const wasStarted = dragStarted;
            dragPending = false;
            dragStarted = false;
            if (wasStarted) {
              this._postWindow('/api/window/drag_end');
            }
          };

          dragEl.addEventListener('mousedown', (e) => {
            if (e.button !== 0) return;
            e.preventDefault();
            dragPending = true;
            dragStarted = false;
            startX = e.screenX;
            startY = e.screenY;
          });

          global.addEventListener('mousemove', (e) => {
            if (!dragPending || dragStarted) return;
            if ((e.buttons & 1) !== 1) {
              dragPending = false;
              return;
            }
            if (Math.hypot(e.screenX - startX, e.screenY - startY) >= 2) {
              dragPending = false;
              dragStarted = true;
              this._postWindow('/api/window/drag');
            }
          });

          global.addEventListener('mouseup', finishDrag);
          global.addEventListener('blur', finishDrag);
          global.addEventListener('contextmenu', finishDrag);
        }
      }

      const hideBtn = document.getElementById('dt-hide');
      if (hideBtn && this.hostOs !== 'win') {
        hideBtn.title = '最小化窗口';
      }

      const pinBtn = document.getElementById('dt-pin');
      if (pinBtn) {
        pinBtn.addEventListener('click', async () => {
          const res = await this._postWindow('/api/window/toggle_top');
          if (res && typeof res.onTop === 'boolean') {
            pinBtn.classList.toggle('active', res.onTop);
            const toolTop = document.getElementById('rd-tool-top');
            if (toolTop) toolTop.classList.toggle('active', res.onTop);
            const snakeTop = document.getElementById('rd-snake-top');
            if (snakeTop) snakeTop.classList.toggle('active', res.onTop);
          }
        });
      }

      const sizeBtn = document.getElementById('dt-size');
      if (sizeBtn) {
        sizeBtn.addEventListener('click', async () => {
          await this._postWindow('/api/window/cycle_size');
          setTimeout(() => {
            this.scene.resize();
            if (this.snakeScene) this.snakeScene.resize();
          }, 120);
        });
      }

      const sfxBtn = document.getElementById('dt-sfx');
      if (sfxBtn) {
        sfxBtn.addEventListener('click', () => {
          const next = !this.sfx.enabled;
          this.setSoundEnabled(next);
          this.saveConfig({ sound: next, modules: { sfx: next } });
        });
      }

      if (hideBtn) hideBtn.addEventListener('click', async () => {
        if (this.config && this.config.appMode === 'snake') {
          this._lastOrbSnakeSynced = null;
          await this._syncOrbAvatarSnapshot();
        }
        this._postWindow('/api/window/hide');
      });

      const quitBtn = document.getElementById('dt-quit');
      if (quitBtn) quitBtn.addEventListener('click', () => this._postWindow('/api/window/quit'));
    }

    _initFileDropAndPaste() {
      const stage = document.querySelector('.stage-card') || document.body;
      const card = document.getElementById('drop-action-card');
      const titleEl = document.getElementById('drop-card-title');
      const descEl = document.getElementById('drop-card-desc');
      const btnNew = document.getElementById('drop-btn-new');
      const btnCont = document.getElementById('drop-btn-continue');
      const btnCancel = document.getElementById('drop-btn-cancel');

      const closeCard = () => {
        this.pendingDrop = null;
        if (card) card.classList.remove('open');
      };

      const fileBadge = (name) => {
        const lower = String(name || '').toLowerCase();
        if (lower.endsWith('.py')) return '🐍';
        if (lower.endsWith('.js') || lower.endsWith('.ts') || lower.endsWith('.tsx')) return '⚡';
        if (lower.endsWith('.md') || lower.endsWith('.txt') || lower.endsWith('.pdf') || lower.endsWith('.docx')) return '📖';
        if (lower.endsWith('.json') || lower.endsWith('.csv') || lower.endsWith('.yaml') || lower.endsWith('.toml')) return '📊';
        if (/\.(png|jpg|jpeg|gif|webp|svg)$/.test(lower)) return '🖼️';
        return '📄';
      };

      const openCard = (payload) => {
        this.scene.setFileDragHover(false);
        if (this.config.modules && !this.config.modules.fileDrop) return;
        // If native pywebview full-path drop arrives slightly after HTML5 fallback, upgrade paths in-place!
        if (this.pendingDrop && payload && Array.isArray(payload.files) && payload.files.some((p) => /[\\/]/.test(String(p)))) {
          this.pendingDrop = Object.assign({}, this.pendingDrop, payload);
        } else {
          this.pendingDrop = payload;
        }
        const cur = this.pendingDrop;
        const names = cur.names || [];
        if (titleEl) {
          titleEl.textContent = names.length
            ? `${fileBadge(names[0])} 收到 ${names.length === 1 ? names[0] : `${names[0]} 等${names.length}个文件`}`
            : '📋 收到剪贴板内容';
        }
        if (descEl) {
          descEl.textContent = names.length
            ? 'Enter 新会话分析 · Shift+Enter 当前会话继续 · Esc 取消'
            : String(cur.text || '').slice(0, 46);
        }
        if (card) card.classList.add('open');
      };

      this._openDropCard = openCard;

      const submitDrop = async (mode) => {
        const p = this.pendingDrop;
        closeCard();
        if (!p) return;
        const realSessions = (this.scene.sessions || []).filter(s =>
          !s.queued && s.status !== 'queued' && s.id !== 'default' && s.id !== s.packId &&
          !/^(drop-|avatar-|scene-|custom-)/.test(s.id));
        const target = realSessions.find(s => s.id === this.scene.activeSessionId) || realSessions[realSessions.length - 1];
        if (this.hubOrigin) {
          try {
            const resp = await fetch(`${this.hubOrigin}/api/drop`, {
              method: 'POST',
              headers: { 'Content-Type': 'application/json' },
              body: JSON.stringify({
                files: p.files || [],
                text: p.text || null,
                mode,
                sessionId: mode === 'continue' && target ? target.id : null
              })
            });
            const data = await resp.json().catch(() => null);
            const item = data && data.item ? data.item : null;
            if (item && typeof this.showToast === 'function') {
              if (item.autoStarted) {
                this.showToast(mode === 'continue' ? '🚀 已在当前 ChatGPT 会话自动发送' : '🚀 已自动开启 ChatGPT 新会话');
              } else if (item.deliveryMode === 'desktop_pasted') {
                this.showToast('➕ 已填入当前 ChatGPT 输入框 · 按回车发送');
              } else if (item.deepLinkOpened && mode === 'new') {
                this.showToast('🚀 已拉起 ChatGPT 新会话 · 按回车开始');
              }
            }
            if (item && !item.autoStarted && this.isMcpPanel && global.parent && global.parent !== global) {
              try {
                global.parent.postMessage({
                  type: 'DESKMATE_SEND_HOST_MESSAGE',
                  text: '请立即调用 deskmate 的 avatar_poll_inbox(clear=true) 读取我刚刚拖入桌伴的文件并帮我分析核心逻辑！'
                }, '*');
              } catch (_) {}
            }
            return;
          } catch (_) {}
        }
        const label = (p.names && p.names[0]) || '文本片段';
        const sid = mode === 'new' ? `drop-${Date.now()}` : (target ? target.id : 'default');
        const nextList = this.scene.sessions.slice();
        const existing = nextList.find((s) => s.id === sid);
        const maxZ = nextList.reduce((m, s) => Math.max(m, s.zOrder || 0), 1);
        if (existing) {
          existing.state = 'reading';
          existing.brief = `📖 研读 ${label}`;
          existing.status = 'running';
          existing.zOrder = maxZ + 1;
        } else {
          nextList.push({
            id: sid,
            title: `研读 ${label}`,
            state: 'reading',
            brief: `📖 正在分析 ${label}`,
            status: 'running',
            progress: 25,
            zOrder: maxZ + 1
          });
        }
        this.scene.setSessions(nextList, sid);
        this.setState('reading', { message: `${mode === 'new' ? '启动新会话' : '当前会话继续'}！正在研读 ${label}~`, _manual: true });
      };

      if (btnNew) btnNew.addEventListener('click', () => submitDrop('new'));
      if (btnCont) btnCont.addEventListener('click', () => submitDrop('continue'));
      if (btnCancel) btnCancel.addEventListener('click', closeCard);

      global.addEventListener('keydown', (e) => {
        if (!this.pendingDrop) return;
        if (e.key === 'Escape') {
          e.preventDefault();
          closeCard();
        } else if (e.key === 'Enter') {
          e.preventDefault();
          submitDrop(e.shiftKey ? 'continue' : 'new');
        }
      });

      let dragDepth = 0;
      stage.addEventListener('dragenter', (e) => {
        if (this.config.modules && !this.config.modules.fileDrop) return;
        e.preventDefault();
        dragDepth += 1;
        this.scene.setFileDragHover(true);
      });
      stage.addEventListener('dragover', (e) => {
        if (this.config.modules && !this.config.modules.fileDrop) return;
        e.preventDefault();
        if (e.dataTransfer) e.dataTransfer.dropEffect = 'copy';
      });
      stage.addEventListener('dragleave', () => {
        dragDepth = Math.max(0, dragDepth - 1);
        if (dragDepth === 0) this.scene.setFileDragHover(false);
      });
      stage.addEventListener('drop', (e) => {
        e.preventDefault();
        dragDepth = 0;
        this.scene.setFileDragHover(false);
        if (this.config.modules && !this.config.modules.fileDrop) return;

        const dt = e.dataTransfer;
        if (!dt) return;
        const files = Array.from(dt.files || []);
        if (files.length > 0) {
          const names = files.map((f) => f.name);
          setTimeout(() => {
            if (!this.pendingDrop) {
              this.triggerReaction('catch_file');
              openCard({ files: names, names });
            }
          }, 140);
          return;
        }
        const droppedText = dt.getData('text/plain');
        if (droppedText && droppedText.trim()) {
          this.triggerReaction('catch_file');
          openCard({ files: [], names: [], text: droppedText.trim() });
        }
      });

      global.addEventListener('paste', (e) => {
        if (this.config.modules && !this.config.modules.fileDrop) return;
        if (e.target && (e.target.tagName === 'INPUT' || e.target.tagName === 'TEXTAREA')) return;
        const txt = (e.clipboardData && e.clipboardData.getData('text/plain')) || '';
        if (txt.trim()) {
          this.triggerReaction('catch_file');
          openCard({ files: [], names: [], text: txt.trim() });
        }
      });
    }

    _initSessionContextMenu() {
      const menu = document.getElementById('session-context-menu');
      if (!menu) return;
      document.addEventListener('pointerdown', (e) => {
        if (!menu.classList.contains('open')) return;
        if (!menu.contains(e.target)) {
          this._closeSessionContextMenu();
        }
      });
      global.addEventListener('keydown', (e) => {
        if (e.key === 'Escape' && menu.classList.contains('open')) {
          this._closeSessionContextMenu();
        }
      });
      global.addEventListener('blur', () => this._closeSessionContextMenu());
      global.addEventListener('resize', () => this._closeSessionContextMenu());
    }

    _closeSessionContextMenu() {
      const menu = document.getElementById('session-context-menu');
      if (!menu) return;
      menu.classList.remove('open');
      menu.setAttribute('aria-hidden', 'true');
      this._ctxMenuSession = null;
    }

    _openSessionContextMenu(session, clientX, clientY) {
      const menu = document.getElementById('session-context-menu');
      const stage = document.querySelector('.stage-card');
      if (!menu || !stage || !session) return;

      this._ctxMenuSession = session;
      const isQueued = session.status === 'queued' || !!session.queued;
      const isCompleted = session.status === 'completed';
      const isError = session.status === 'error';
      const isActive = session.id === this.scene.activeSessionId;
      const queuedCount = (this.scene.sessions || []).filter((s) => s.status === 'queued' || !!s.queued).length;
      const completedCount = (this.scene.sessions || []).filter((s) => s.status === 'completed').length;

      const badgeClass = isQueued ? 'is-queued' : isCompleted ? 'is-completed' : isError ? 'is-error' : 'is-running';
      const badgeLabel = isQueued ? '排队中' : isCompleted ? '已完成' : isError ? '报错' : '进行中';

      menu.innerHTML = '';
      const head = document.createElement('div');
      head.className = 'session-ctx-head';
      const titleEl = document.createElement('span');
      titleEl.className = 'session-ctx-title';
      titleEl.textContent = session.title || '任务会话';
      const badgeEl = document.createElement('span');
      badgeEl.className = `session-ctx-badge ${badgeClass}`;
      badgeEl.textContent = badgeLabel;
      head.appendChild(titleEl);
      head.appendChild(badgeEl);
      menu.appendChild(head);

      const addItem = (label, onClick, isDanger = false) => {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = `session-ctx-item${isDanger ? ' danger' : ''}`;
        btn.setAttribute('role', 'menuitem');
        btn.textContent = label;
        btn.addEventListener('click', (ev) => {
          ev.stopPropagation();
          this._closeSessionContextMenu();
          onClick();
        });
        menu.appendChild(btn);
      };

      const addSep = () => {
        const sep = document.createElement('div');
        sep.className = 'session-ctx-sep';
        menu.appendChild(sep);
      };

      if (isQueued) {
        addItem('⛔ 取消该入队任务', () => this.cancelSessionTask(session), true);
        if (queuedCount >= 2) {
          addItem(`🗑️ 清空全部排队 (${queuedCount})`, () => this.cancelAllQueuedTasks(), true);
        }
      } else if (isCompleted) {
        addItem('✅ 收起此完成气泡', () => this._handleSessionCloudClick(session), false);
        if (completedCount >= 2) {
          addItem(`🧹 清空全部已完成 (${completedCount})`, () => this.clearCompletedSessions(), false);
        }
      } else {
        if (!isActive) {
          addItem('🎯 聚焦查看此任务', () => this._handleSessionCloudClick(session), false);
        }
        const cancelLabel = isError ? '⛔ 移出此报错气泡' : '⛔ 立即停止此会话';
        addItem(cancelLabel, () => this.cancelSessionTask(session), true);
        if (queuedCount >= 1) {
          addSep();
          addItem(`🗑️ 清空全部排队 (${queuedCount})`, () => this.cancelAllQueuedTasks(), true);
        }
      }

      // Reset position before measuring so edge wrapping never distorts menuW/menuH!
      menu.style.left = '0px';
      menu.style.top = '0px';
      menu.classList.add('open');
      menu.setAttribute('aria-hidden', 'false');
      const stageRect = stage.getBoundingClientRect();
      const menuW = menu.offsetWidth || 184;
      const menuH = menu.offsetHeight || 96;
      const relX = clientX - stageRect.left;
      const relY = clientY - stageRect.top;
      const clampedX = Math.max(8, Math.min(relX, stageRect.width - menuW - 8));
      const clampedY = Math.max(8, Math.min(relY, stageRect.height - menuH - 8));
      menu.style.left = `${Math.round(clampedX)}px`;
      menu.style.top = `${Math.round(clampedY)}px`;
    }

    _resetStylizeForCancelledTask(sessionId, packId = null, reason = 'cancelled', customMsg = '') {
      let changed = false;
      const waitingKinds = ['char', 'scene'].filter((k) => this.customStylize[k] && this.customStylize[k].status === 'waiting');
      ['char', 'scene'].forEach((kind) => {
        const st = this.customStylize[kind];
        if (!st || st.status !== 'waiting') return;
        const match =
          (sessionId && st.packId === sessionId) ||
          (packId && st.packId === packId) ||
          (!st.packId && (String(sessionId || '').startsWith(kind === 'scene' ? 'scene-' : 'avatar-'))) ||
          (reason === 'failed' && waitingKinds.length === 1);
        if (match) {
          this.customStylize[kind] = {
            status: 'idle',
            packId: null,
            refPreview: null,
            resultUrl: null,
            resultName: '',
            startedAt: 0,
            justRevealed: false
          };
          const statusEl = document.getElementById(kind === 'scene' ? 'ob-scene-status' : 'ob-char-status');
          if (statusEl) {
            statusEl.textContent =
              reason === 'failed'
                ? (customMsg || '⚠️ 本次定制生成未完成（生图工具不可用或已终止），随时可重新上传~')
                : '⛔ 已取消本次定制任务，随时可重新上传图片~';
          }
          this._renderCarousel(kind, { forceCustomRefresh: true });
          changed = true;
        }
      });
      if (changed) this._stopStylizeTimersIfIdle();
      return changed;
    }

    async cancelSessionTask(session) {
      const sid = typeof session === 'string' ? session : (session && session.id);
      if (!sid) return false;
      const title = (session && session.title) || '任务';
      const packId = (session && session.packId) || sid;

      if (this.hubOrigin) {
        try {
          const res = await fetch(`${this.hubOrigin}/api/sessions/cancel`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ sessionId: sid })
          });
          const data = await res.json();
          if (data && data.ok) {
            this._resetStylizeForCancelledTask(sid, packId, 'cancelled');
            if (typeof this.showToast === 'function') {
              if (data.instantStopped) {
                this.showToast(`⛔ 已立即停止「${title}」`);
              } else if (data.pauseRequested) {
                this.showToast(`⏸ 已发送停止/暂停指令「${title}」`);
              } else {
                this.showToast(`⛔ 已取消「${title}」`);
              }
            }
            return true;
          }
        } catch (_) {}
        this.showToast('⚠️ 桌伴未确认取消，请重试');
        return false;
      }

      this.scene.popSessionCloud(sid, 'cancel');
      this._resetStylizeForCancelledTask(sid, packId, 'cancelled');
      const remain = this.scene.sessions.filter((s) => s.id !== sid);
      const top = remain.length ? remain[remain.length - 1] : null;
      this.scene.setSessions(remain, top ? top.id : null);
      this.setState(top ? top.state : 'idle', { message: `⛔ 已取消任务「${title}」`, _manual: true });
      if (typeof this.showToast === 'function') {
        this.showToast(`⛔ 已取消「${title}」`);
      }
      return true;
    }

    async cancelAllQueuedTasks() {
      const queued = (this.scene.sessions || []).filter((s) => s.status === 'queued' || !!s.queued);
      queued.forEach((s) => {
        this.scene.popSessionCloud(s.id, 'cancel');
        this._resetStylizeForCancelledTask(s.id, s.packId || s.id);
      });
      if (this.hubOrigin) {
        try {
          const res = await fetch(`${this.hubOrigin}/api/sessions/cancel_queued`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: '{}'
          });
          const data = await res.json();
          if (data && data.ok) {
            if (typeof this.showToast === 'function') {
              this.showToast(`⛔ 已清空 ${data.count || queued.length} 个排队任务`);
            }
            return true;
          }
        } catch (_) {}
      }
      const remain = this.scene.sessions.filter((s) => !(s.status === 'queued' || !!s.queued));
      this.scene.setSessions(remain, remain.length ? remain[remain.length - 1].id : null);
      if (typeof this.showToast === 'function') {
        this.showToast('⛔ 已清空所有排队任务');
      }
      return true;
    }

    async _handleSessionCloudClick(session) {
      this._closeSessionContextMenu();
      if (!session) return;
      if (session.status === 'completed') {
        if (this.hubOrigin) {
          fetch(`${this.hubOrigin}/api/sessions/dismiss`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ sessionId: session.id, turnId: session.turnId })
          }).catch(() => {});
          return;
        }
        const remain = this.scene.sessions.filter((s) => s.id !== session.id);
        this.scene.popSessionCloud(session.id);
        const live = remain.filter(s => s.status === 'running' && !s.queued);
        const top = live.find(s => s.id === this.scene.activeSessionId) || live[live.length - 1];
        this.scene.setSessions(remain, top ? top.id : null);
        this.setState(top ? top.state : 'idle', { message: `「${session.title}」已完成收起~`, _manual: true });
        return;
      }

      if (this.hubOrigin) {
        try {
          const res = await fetch(`${this.hubOrigin}/api/sessions/focus`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ sessionId: session.id })
          });
          const data = await res.json().catch(() => null);
          if (data && !data.sameSession) {
            if (data.hostSwitchMethod === 'codex_deeplink' && data.hostSwitched) {
              this.showToast(`🔀 已切换 ChatGPT Desktop 至「${session.title || '目标会话'}」`);
            }
          }
        } catch (_) {}
        return;
      }
      const maxZ = this.scene.sessions.reduce((m, s) => Math.max(m, s.zOrder || 0), 1);
      session.zOrder = maxZ + 1;
      this.scene.setSessions(this.scene.sessions, session.id);
      this.setState(session.state, { message: session.message || session.brief, _manual: true });
    }

    async syncRealSessions() {
      if (this.hubOrigin) {
        try {
          const res = await fetch(`${this.hubOrigin}/api/sessions/sync`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: '{}'
          });
          const data = await res.json();
          if (data && Array.isArray(data.sessions) && data.sessions.length === 0) {
            this.setMessage('暂无近期活跃会话，去打开一个 Agent 对话试试吧~', 3.5, true);
          }
          return;
        } catch (_) {}
      }
      const binName = this.hostOs === 'win' ? 'DeskMate.exe' : 'DeskMate';
      this.setMessage(`请先启动本地 ${binName} 以自动读取本机真实会话记录~`, 4.0, true);
    }

    _initLiveHubBridge() {
      const params = new URLSearchParams(global.location.search);
      const explicitHub = params.get('hub');
      let hubOrigin = '';
      if (explicitHub) {
        hubOrigin = explicitHub.replace(/\/+$/, '');
      } else if (global.location.protocol === 'http:' || global.location.protocol === 'https:') {
        hubOrigin = global.location.origin;
      } else {
        return;
      }
      this.hubOrigin = hubOrigin;

      if (typeof global.EventSource === 'undefined') return;
      const statusEl = document.getElementById('hub-status-pill');
      let activeEs = null;
      let reconnectTimer = null;
      let retryDelay = 1500;
      let unloaded = false;

      global.addEventListener('beforeunload', () => {
        unloaded = true;
        if (reconnectTimer) clearTimeout(reconnectTimer);
        if (activeEs) {
          try { activeEs.close(); } catch (_) {}
          activeEs = null;
        }
      });

      const connect = () => {
        if (unloaded) return;
        const es = new global.EventSource(`${hubOrigin}/api/events`);
        activeEs = es;
        es.onopen = () => {
          retryDelay = 1500;
          if (statusEl) {
            statusEl.textContent = '🟢 Hub 已连接';
            statusEl.classList.add('connected');
          }
        };
        es.addEventListener('packs', (ev) => {
          try {
            const payload = JSON.parse(ev.data);
            if (payload && Array.isArray(payload.packs)) {
              this.applyPacks(payload.packs);
            }
          } catch (_) {}
        });
        es.addEventListener('pack_installed', (ev) => {
          try {
            const payload = JSON.parse(ev.data);
            if (payload && payload.pack) {
              this._syncStylizeResultFromPack(payload.pack);
              const pkName = payload.pack.name || payload.pack.id;
              if (typeof this.showToast === 'function') {
                this.showToast(`✨「${pkName}」已直接生效`);
              }
              if (this.sfx && typeof this.sfx.playPetChime === 'function') {
                this.sfx.playPetChime();
              }
              if (this.appMode === 'work' && this.scene) {
                this.scene.triggerReaction('confetti');
              }
            }
          } catch (_) {}
        });
        es.addEventListener('ephemeral_session_cleaned', (ev) => {
          try {
            const payload = JSON.parse(ev.data);
            if (payload && payload.conversationId) {
              this.scene.popSessionCloud(payload.conversationId, payload.reason === 'cancelled' ? 'cancel' : 'complete');
            }
            if (payload && payload.reason === 'completed' && typeof this.showToast === 'function') {
              this.showToast('🧹 已自动清理临时生图会话');
            }
          } catch (_) {}
        });
        es.addEventListener('custom_animation', (ev) => {
          try {
            const anim = JSON.parse(ev.data);
            if (anim) this.playCustomAnimation(anim);
          } catch (_) {}
        });
        es.addEventListener('config', (ev) => {
          try {
            const cfg = JSON.parse(ev.data);
            this.applyConfig(cfg, true);
          } catch (_) {}
        });
        es.addEventListener('open_onboarding', () => {
          this.openOnboarding(0);
        });
        es.addEventListener('state', (ev) => {
          try {
            const payload = JSON.parse(ev.data);
            if (payload && payload.state && global.AVATAR_STATES[payload.state]) {
              this.setState(payload.state, {
                message: payload.message !== null ? payload.message : undefined,
                progress: payload.progress,
                intensity: payload.intensity,
                silent: !!payload.silent || this.appMode === 'snake'
              });
              if (this.appMode === 'snake' && !payload.silent && (payload.state === 'success' || payload.state === 'error' || payload.state === 'waiting')) {
                const label = payload.state === 'error'
                  ? '🚨 后台遇到报错 · 点击切回'
                  : payload.state === 'waiting'
                  ? '🔔 有权限待批准 · 点此查看'
                  : '🎉 后台任务已完成 · 点击查看';
                this._showSnakeWorkAlert(payload.state, label);
              }
            }
          } catch (err) {
            console.warn('[DeskMate] Bad SSE state payload:', err);
          }
        });
        es.addEventListener('sessions', (ev) => {
          try {
            const payload = JSON.parse(ev.data);
            if (payload && Array.isArray(payload.sessions)) {
              this.scene.setSessions(payload.sessions, payload.activeSessionId);
            }
          } catch (err) {
            console.warn('[DeskMate] Bad SSE sessions payload:', err);
          }
        });
        es.addEventListener('session_dismissed', (ev) => {
          try {
            const payload = JSON.parse(ev.data);
            if (payload && payload.sessionId) {
              const isCancelStyle = ['cancelled', 'paused', 'failed', 'archived'].includes(payload.reason);
              this.scene.popSessionCloud(payload.sessionId, isCancelStyle ? 'cancel' : 'complete');
            }
          } catch (_) {}
        });
        es.addEventListener('task_cancelled', (ev) => {
          try {
            const payload = JSON.parse(ev.data);
            if (payload && (payload.sessionId || payload.packId)) {
              const reason = payload.reason || 'cancelled';
              const reset = this._resetStylizeForCancelledTask(payload.sessionId, payload.packId, reason, payload.message || '');
              if (reason === 'failed' && reset && typeof this.showToast === 'function') {
                this.showToast(payload.message || '⚠️ 定制生成未完成，已停止等待');
              }
            }
          } catch (_) {}
        });
        es.addEventListener('pending_drop', (ev) => {
          try {
            const payload = JSON.parse(ev.data);
            if (payload && this._openDropCard) {
              this._openDropCard(payload);
            }
          } catch (_) {}
        });
        es.addEventListener('message', (ev) => {
          try {
            const payload = JSON.parse(ev.data);
            if (payload && payload.text) {
              this.setMessage(payload.text, payload.duration || 5.5);
            }
          } catch (err) {
            console.warn('[DeskMate] Bad SSE message payload:', err);
          }
        });
        es.addEventListener('reaction', (ev) => {
          try {
            const payload = JSON.parse(ev.data);
            if (payload && payload.reaction) {
              this.triggerReaction(payload.reaction);
            }
          } catch (err) {
            console.warn('[DeskMate] Bad SSE reaction payload:', err);
          }
        });
        es.onerror = () => {
          if (statusEl) {
            statusEl.textContent = '⚪ 离线预览';
            statusEl.classList.remove('connected');
          }
          es.close();
          if (activeEs === es) activeEs = null;
          if (!unloaded) {
            const delay = retryDelay;
            retryDelay = Math.min(12000, Math.round(retryDelay * 1.8));
            reconnectTimer = setTimeout(connect, delay);
          }
        };
      };

      connect();
    }
  }

  document.addEventListener('DOMContentLoaded', () => {
    let controller = null;
    try {
      controller = new AgentAvatarController();
    } catch (err) {
      console.error('[DeskMate] Boot error:', err);
      if (document.documentElement.classList.contains('boot-desktop')) {
        document.body.classList.add('desktop-app');
      }
      return;
    }
    const api = {
      setState: (state, options) => controller.setState(state, options),
      setMessage: (text, durationSec) => controller.setMessage(text, durationSec, true),
      triggerReaction: (type) => controller.triggerReaction(type),
      triggerSceneProp: (propId) => controller.scene.triggerSceneProp(propId),
      playCustomAnimation: (spec) => controller.playCustomAnimation(spec),
      getState: () => controller.getState(),
      listStates: () => controller.listStates(),
      setCompactMode: (enabled) => controller.setCompactMode(enabled),
      setAppMode: (mode) => controller.setAppMode(mode, true),
      toggleAppMode: () => controller.toggleAppMode(),
      setSoundEnabled: (enabled) => controller.setSoundEnabled(enabled),
      startDemo: () => controller.startDemo(),
      stopDemo: () => controller.stopDemo(),
      syncRealSessions: () => controller.syncRealSessions(),
      clearCompletedSessions: () => controller.clearCompletedSessions(),
      cancelSessionTask: (session) => controller.cancelSessionTask(session),
      cancelAllQueuedTasks: () => controller.cancelAllQueuedTasks(),
      togglePomodoro: () => controller._togglePomodoro(),
      openOnboarding: (step) => controller.openOnboarding(step),
      saveConfig: (patch) => controller.saveConfig(patch),
      takeSnapshot: () => controller.takeSnapshot(),
      on: (fn) => controller.on(fn)
    };
    global.DeskMate = api;
    global.DeskBuddy = api;
    global.AgentAvatar = api;
  });
})(window);

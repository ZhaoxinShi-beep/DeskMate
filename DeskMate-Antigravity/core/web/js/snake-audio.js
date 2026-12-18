/**
 * DeskMate Pet Snake - Original Procedural BGM & Sound Effects Engine (Web Audio API)
 * Zero external audio assets: 4 original scene-themed musical loops + 14 tactile game SFX.
 */
(function (global) {
  'use strict';

  // MIDI note number -> Hz helper
  function midiToHz(midi) {
    return 440 * Math.pow(2, (midi - 69) / 12);
  }

  // 4 Original 32-step (eighth-note) scene compositions (0 = rest)
  const SCENE_TRACKS = {
    // 🌿 Sunny Meadow: Cheerful F-major pentatonic marimba & acoustic bass stroll (116 BPM)
    meadow: {
      bpm: 116,
      leadWave: 'triangle',
      leadFilter: 2400,
      leadDecay: 0.24,
      bassWave: 'sine',
      melody: [
        65, 0, 69, 72, 74, 0, 72, 69,
        67, 0, 69, 72, 69, 0, 65, 0,
        72, 0, 74, 77, 79, 0, 77, 74,
        72, 74, 72, 69, 67, 0, 0, 0
      ],
      harmony: [
        60, 0, 65, 0, 69, 0, 65, 0,
        62, 0, 67, 0, 65, 0, 60, 0,
        65, 0, 69, 0, 70, 0, 69, 0,
        67, 0, 64, 0, 60, 0, 64, 0
      ],
      bass: [
        53, 0, 0, 53, 57, 0, 60, 0,
        55, 0, 0, 55, 53, 0, 48, 0,
        53, 0, 0, 57, 58, 0, 58, 0,
        60, 0, 55, 0, 53, 0, 48, 0
      ],
      perc: [
        1, 0, 2, 0, 3, 0, 2, 0,
        1, 0, 2, 2, 3, 0, 2, 0,
        1, 0, 2, 0, 3, 0, 2, 0,
        1, 2, 3, 0, 2, 0, 3, 0
      ]
    },

    // 🌸 Sakura Courtyard: Delicate D-major pentatonic koto & wind-chime garden (104 BPM)
    sakura: {
      bpm: 104,
      leadWave: 'sine',
      leadFilter: 3200,
      leadDecay: 0.34,
      bassWave: 'triangle',
      melody: [
        74, 0, 78, 81, 83, 0, 81, 0,
        78, 0, 76, 74, 71, 0, 0, 0,
        76, 0, 78, 81, 86, 0, 83, 81,
        78, 0, 76, 74, 74, 0, 0, 0
      ],
      harmony: [
        62, 66, 69, 0, 71, 69, 66, 0,
        59, 62, 66, 0, 69, 66, 62, 0,
        64, 67, 71, 0, 74, 71, 67, 0,
        69, 66, 64, 0, 62, 66, 69, 0
      ],
      bass: [
        50, 0, 0, 0, 54, 0, 57, 0,
        47, 0, 0, 0, 50, 0, 54, 0,
        52, 0, 0, 0, 55, 0, 59, 0,
        57, 0, 52, 0, 50, 0, 0, 0
      ],
      perc: [
        3, 0, 0, 2, 0, 0, 2, 0,
        3, 0, 0, 2, 0, 2, 0, 0,
        3, 0, 0, 2, 0, 0, 2, 0,
        3, 0, 2, 0, 0, 0, 2, 0
      ]
    },

    // 🌌 Starry Dreamland: Dreamy Eb-major celesta music-box & plush space pulse (106 BPM)
    starry: {
      bpm: 106,
      leadWave: 'sine',
      leadFilter: 3600,
      leadDecay: 0.42,
      bassWave: 'sine',
      melody: [
        75, 0, 79, 82, 84, 0, 82, 79,
        77, 0, 79, 75, 72, 0, 0, 0,
        82, 0, 84, 87, 86, 0, 82, 79,
        77, 79, 75, 0, 75, 0, 0, 0
      ],
      harmony: [
        63, 67, 70, 74, 67, 70, 74, 0,
        60, 63, 67, 70, 63, 67, 70, 0,
        65, 68, 72, 75, 68, 72, 75, 0,
        67, 70, 74, 70, 63, 67, 70, 0
      ],
      bass: [
        51, 0, 0, 51, 55, 0, 0, 0,
        48, 0, 0, 48, 51, 0, 0, 0,
        53, 0, 0, 53, 56, 0, 0, 0,
        58, 0, 55, 0, 51, 0, 0, 0
      ],
      perc: [
        1, 0, 0, 2, 0, 0, 2, 0,
        1, 0, 2, 0, 0, 0, 2, 0,
        1, 0, 0, 2, 0, 0, 2, 0,
        1, 0, 2, 0, 3, 0, 2, 0
      ]
    },

    // 🍬 Candy Wonderland: Upbeat C-major toy-piano & bouncy pop parade (124 BPM)
    candy: {
      bpm: 124,
      leadWave: 'triangle',
      leadFilter: 2900,
      leadDecay: 0.19,
      bassWave: 'triangle',
      melody: [
        72, 76, 79, 0, 81, 79, 76, 72,
        74, 0, 79, 77, 76, 0, 72, 0,
        76, 79, 84, 0, 81, 79, 76, 74,
        76, 74, 72, 74, 72, 0, 0, 0
      ],
      harmony: [
        64, 0, 67, 0, 69, 0, 67, 0,
        65, 0, 69, 0, 64, 0, 67, 0,
        69, 0, 72, 0, 69, 0, 65, 0,
        67, 0, 65, 0, 64, 0, 67, 0
      ],
      bass: [
        48, 0, 55, 0, 57, 0, 52, 0,
        53, 0, 55, 0, 48, 0, 52, 0,
        57, 0, 52, 0, 53, 0, 57, 0,
        55, 0, 50, 0, 48, 0, 55, 0
      ],
      perc: [
        1, 2, 3, 2, 1, 2, 3, 0,
        1, 2, 3, 2, 1, 3, 2, 0,
        1, 2, 3, 2, 1, 2, 3, 2,
        1, 3, 2, 3, 1, 0, 3, 0
      ]
    }
  };

  class PetSnakeAudio {
    constructor() {
      this.ctx = null;
      this.masterBus = null;
      this.bgmBus = null;
      this.bgmFilter = null;
      this.sfxBus = null;
      this.noiseBuf = null;

      this.masterVol = 0.80;
      this.bgmVol = 0.45;
      this.sfxVol = 0.65;
      this.muted = false;
      this.globalEnabled = true;

      this.sceneId = 'meadow';
      this.active = false;
      this.paused = false;
      this.fever = false;

      this._schedTimer = null;
      this._step = 0;
      this._nextStepTime = 0;
    }

    _ensureGraph() {
      if (!this.globalEnabled) return null;
      if (!this.ctx) {
        const AudioCtx = global.AudioContext || global.webkitAudioContext;
        if (!AudioCtx) return null;
        try {
          this.ctx = new AudioCtx();

          const comp = this.ctx.createDynamicsCompressor();
          comp.threshold.value = -14;
          comp.knee.value = 18;
          comp.ratio.value = 4;
          comp.attack.value = 0.008;
          comp.release.value = 0.14;

          this.masterBus = this.ctx.createGain();
          this.bgmBus = this.ctx.createGain();
          this.bgmFilter = this.ctx.createBiquadFilter();
          this.bgmFilter.type = 'lowpass';
          this.bgmFilter.frequency.value = 4800;
          this.bgmFilter.Q.value = 0.7;

          this.sfxBus = this.ctx.createGain();

          this.bgmBus.connect(this.bgmFilter);
          this.bgmFilter.connect(this.masterBus);
          this.sfxBus.connect(this.masterBus);
          this.masterBus.connect(comp);
          comp.connect(this.ctx.destination);

          // Reusable short white-noise buffer for percussive shakers & swoosh SFX
          const sr = this.ctx.sampleRate || 44100;
          const len = Math.floor(sr * 0.4);
          this.noiseBuf = this.ctx.createBuffer(1, len, sr);
          const ch = this.noiseBuf.getChannelData(0);
          for (let i = 0; i < len; i++) {
            ch[i] = Math.random() * 2 - 1;
          }

          this._applyGainTargets(true);
        } catch (_) {
          this.ctx = null;
          this.masterBus = null;
          this.bgmBus = null;
          this.bgmFilter = null;
          this.sfxBus = null;
          this.noiseBuf = null;
          return null;
        }
      }
      if (this.ctx && this.ctx.state === 'suspended') {
        this.ctx.resume().catch(() => {});
      }
      return this.ctx;
    }

    unlock() {
      const ctx = this._ensureGraph();
      if (ctx && ctx.state === 'suspended') {
        ctx.resume().catch(() => {});
      }
      if (this.active && !this._schedTimer) {
        this._startScheduler();
      }
    }

    _applyGainTargets(immediate = false) {
      if (!this.ctx || !this.masterBus) return;
      const now = this.ctx.currentTime;
      const effMaster = (this.muted || !this.globalEnabled) ? 0.0001 : Math.max(0.0001, this.masterVol);
      const duck = this.paused ? 0.44 : 1.0;
      const effBgm = this.active ? Math.max(0.0001, this.bgmVol * 0.36 * duck) : 0.0001;
      const effSfx = Math.max(0.0001, this.sfxVol * 0.56);
      const cutHz = this.paused ? 680 : 4800;

      if (immediate) {
        this.masterBus.gain.setValueAtTime(effMaster, now);
        this.bgmBus.gain.setValueAtTime(effBgm, now);
        this.sfxBus.gain.setValueAtTime(effSfx, now);
        this.bgmFilter.frequency.setValueAtTime(cutHz, now);
      } else {
        this.masterBus.gain.setTargetAtTime(effMaster, now, 0.04);
        this.bgmBus.gain.setTargetAtTime(effBgm, now, 0.06);
        this.sfxBus.gain.setTargetAtTime(effSfx, now, 0.03);
        this.bgmFilter.frequency.setTargetAtTime(cutHz, now, 0.08);
      }
    }

    setGlobalEnabled(enabled) {
      this.globalEnabled = !!enabled;
      if (this.globalEnabled && this.active) {
        this._ensureGraph();
        if (!this._schedTimer) this._startScheduler();
      }
      this._applyGainTargets(false);
    }

    setVolumes(opts = {}) {
      if (typeof opts.master === 'number' && !Number.isNaN(opts.master)) {
        this.masterVol = Math.max(0, Math.min(1, opts.master));
      }
      if (typeof opts.bgm === 'number' && !Number.isNaN(opts.bgm)) {
        this.bgmVol = Math.max(0, Math.min(1, opts.bgm));
      }
      if (typeof opts.sfx === 'number' && !Number.isNaN(opts.sfx)) {
        this.sfxVol = Math.max(0, Math.min(1, opts.sfx));
      }
      if (typeof opts.muted === 'boolean') {
        this.muted = opts.muted;
      }
      this._applyGainTargets(false);
    }

    setScene(sceneId) {
      const next = SCENE_TRACKS[sceneId] ? sceneId : 'meadow';
      if (this.sceneId !== next) {
        this.sceneId = next;
        this._step = 0;
      }
    }

    setFever(isFever) {
      this.fever = !!isFever;
    }

    setPaused(isPaused) {
      this.paused = !!isPaused;
      this._applyGainTargets(false);
    }

    setActive(isActive) {
      const next = !!isActive;
      this.active = next;
      if (next) {
        this._ensureGraph();
        this._applyGainTargets(false);
        this._startScheduler();
      } else {
        this._stopScheduler();
        this._applyGainTargets(false);
      }
    }

    _startScheduler() {
      if (this._schedTimer) return;
      const ctx = this._ensureGraph();
      if (!ctx) return;
      this._nextStepTime = ctx.currentTime + 0.06;
      this._schedTimer = setInterval(() => this._schedulerTick(), 36);
    }

    _stopScheduler() {
      if (this._schedTimer) {
        clearInterval(this._schedTimer);
        this._schedTimer = null;
      }
    }

    _schedulerTick() {
      if (!this.active || !this.ctx || this.ctx.state !== 'running') return;
      if (this.muted || !this.globalEnabled || this.bgmVol <= 0.005 || this.masterVol <= 0.005) {
        // Keep phase fresh without scheduling silent oscillators
        this._nextStepTime = this.ctx.currentTime + 0.08;
        return;
      }
      const track = SCENE_TRACKS[this.sceneId] || SCENE_TRACKS.meadow;
      const bpm = track.bpm * (this.fever ? 1.07 : 1.0);
      const stepDur = (60 / bpm) * 0.5; // eighth-note step

      // Guard against tab backgrounding time jumps
      if (this._nextStepTime < this.ctx.currentTime - 0.25) {
        this._nextStepTime = this.ctx.currentTime + 0.04;
      }

      const lookAhead = 0.14;
      while (this._nextStepTime < this.ctx.currentTime + lookAhead) {
        this._scheduleStep(track, this._step, this._nextStepTime, stepDur);
        this._nextStepTime += stepDur;
        this._step = (this._step + 1) % 32;
      }
    }

    _scheduleStep(track, stepIdx, t, stepDur) {
      const mel = track.melody[stepIdx];
      const harm = track.harmony[stepIdx];
      const bass = track.bass[stepIdx];
      const perc = track.perc[stepIdx];

      if (mel > 0) {
        this._bgmNote(midiToHz(mel), t, track.leadDecay, track.leadWave, 0.24, track.leadFilter);
        // Subtle bell/marimba upper overtone sparkle
        this._bgmNote(midiToHz(mel + 12), t, track.leadDecay * 0.52, 'sine', this.fever ? 0.12 : 0.065, 4200);
      }
      if (harm > 0) {
        this._bgmNote(midiToHz(harm), t, stepDur * 1.45, 'sine', 0.11, 2000);
      }
      if (bass > 0) {
        this._bgmNote(midiToHz(bass), t, stepDur * 1.65, track.bassWave, 0.22, 620);
      }
      if (perc === 1) {
        this._bgmKick(t);
      } else if (perc === 2) {
        this._bgmShaker(t);
      } else if (perc === 3) {
        this._bgmWoodblock(t);
      }
    }

    _bgmNote(freq, startTime, dur, wave, gainPeak, filterHz) {
      try {
        const ctx = this.ctx;
        const osc = ctx.createOscillator();
        const filt = ctx.createBiquadFilter();
        const g = ctx.createGain();

        osc.type = wave;
        osc.frequency.setValueAtTime(freq, startTime);
        filt.type = 'lowpass';
        filt.frequency.setValueAtTime(filterHz, startTime);

        g.gain.setValueAtTime(0.0001, startTime);
        g.gain.linearRampToValueAtTime(gainPeak, startTime + 0.012);
        g.gain.exponentialRampToValueAtTime(0.0001, startTime + dur);

        osc.connect(filt);
        filt.connect(g);
        g.connect(this.bgmBus);

        osc.start(startTime);
        osc.stop(startTime + dur + 0.02);
        osc.onended = () => {
          try { osc.disconnect(); filt.disconnect(); g.disconnect(); } catch (_) {}
        };
      } catch (_) {}
    }

    _bgmKick(t) {
      try {
        const ctx = this.ctx;
        const osc = ctx.createOscillator();
        const g = ctx.createGain();
        osc.type = 'sine';
        osc.frequency.setValueAtTime(118, t);
        osc.frequency.exponentialRampToValueAtTime(46, t + 0.085);
        g.gain.setValueAtTime(0.20, t);
        g.gain.exponentialRampToValueAtTime(0.0001, t + 0.11);
        osc.connect(g);
        g.connect(this.bgmBus);
        osc.start(t);
        osc.stop(t + 0.12);
        osc.onended = () => { try { osc.disconnect(); g.disconnect(); } catch (_) {} };
      } catch (_) {}
    }

    _bgmWoodblock(t) {
      try {
        const ctx = this.ctx;
        const osc = ctx.createOscillator();
        const g = ctx.createGain();
        osc.type = 'triangle';
        osc.frequency.setValueAtTime(760, t);
        osc.frequency.exponentialRampToValueAtTime(520, t + 0.038);
        g.gain.setValueAtTime(0.09, t);
        g.gain.exponentialRampToValueAtTime(0.0001, t + 0.048);
        osc.connect(g);
        g.connect(this.bgmBus);
        osc.start(t);
        osc.stop(t + 0.055);
        osc.onended = () => { try { osc.disconnect(); g.disconnect(); } catch (_) {} };
      } catch (_) {}
    }

    _bgmShaker(t) {
      try {
        if (!this.noiseBuf) return;
        const ctx = this.ctx;
        const src = ctx.createBufferSource();
        src.buffer = this.noiseBuf;
        const filt = ctx.createBiquadFilter();
        filt.type = 'highpass';
        filt.frequency.setValueAtTime(5600, t);
        const g = ctx.createGain();
        g.gain.setValueAtTime(0.032, t);
        g.gain.exponentialRampToValueAtTime(0.0001, t + 0.035);
        src.connect(filt);
        filt.connect(g);
        g.connect(this.bgmBus);
        src.start(t, Math.random() * 0.15, 0.04);
        src.onended = () => { try { src.disconnect(); filt.disconnect(); g.disconnect(); } catch (_) {} };
      } catch (_) {}
    }

    // =========================================================================
    // Tactile, Musical Game Sound Effects (14 Original Synthesized SFX)
    // =========================================================================

    _sfxTone(freq, endFreq, dur, wave = 'sine', gainScale = 0.5, delay = 0, filterHz = 3600) {
      if (this.muted || !this.globalEnabled || this.sfxVol <= 0.005 || this.masterVol <= 0.005) return;
      const ctx = this._ensureGraph();
      if (!ctx || ctx.state !== 'running') return;
      try {
        const safeDur = Math.max(0.015, dur);
        const atk = Math.min(0.01, safeDur * 0.4);
        const t = ctx.currentTime + delay;
        const osc = ctx.createOscillator();
        const filt = ctx.createBiquadFilter();
        const g = ctx.createGain();
        osc.type = wave;
        osc.frequency.setValueAtTime(Math.max(28, freq), t);
        if (endFreq !== freq) {
          osc.frequency.exponentialRampToValueAtTime(Math.max(28, endFreq), t + safeDur);
        }
        filt.type = 'lowpass';
        filt.frequency.setValueAtTime(filterHz, t);

        g.gain.setValueAtTime(0.0001, t);
        g.gain.linearRampToValueAtTime(Math.max(0.001, gainScale), t + atk);
        g.gain.exponentialRampToValueAtTime(0.0001, t + safeDur);

        osc.connect(filt);
        filt.connect(g);
        g.connect(this.sfxBus);
        osc.start(t);
        osc.stop(t + safeDur + 0.025);
        osc.onended = () => { try { osc.disconnect(); filt.disconnect(); g.disconnect(); } catch (_) {} };
      } catch (_) {}
    }

    _sfxNoise(dur = 0.08, gainScale = 0.18, filterHz = 1800, delay = 0) {
      if (this.muted || !this.globalEnabled || this.sfxVol <= 0.005 || this.masterVol <= 0.005) return;
      const ctx = this._ensureGraph();
      if (!ctx || ctx.state !== 'running' || !this.noiseBuf) return;
      try {
        const t = ctx.currentTime + delay;
        const src = ctx.createBufferSource();
        src.buffer = this.noiseBuf;
        const filt = ctx.createBiquadFilter();
        filt.type = 'bandpass';
        filt.frequency.setValueAtTime(filterHz, t);
        filt.Q.setValueAtTime(1.2, t);
        const g = ctx.createGain();
        g.gain.setValueAtTime(Math.max(0.0001, gainScale), t);
        g.gain.exponentialRampToValueAtTime(0.0001, t + dur);
        src.connect(filt);
        filt.connect(g);
        g.connect(this.sfxBus);
        src.start(t, 0, Math.min(0.38, dur + 0.02));
        src.onended = () => { try { src.disconnect(); filt.disconnect(); g.disconnect(); } catch (_) {} };
      } catch (_) {}
    }

    playEat(combo = 1) {
      // Musical pentatonic pitch climb with combo!
      const scale = [65, 67, 69, 72, 74, 77, 79, 81, 84];
      const idx = Math.min(scale.length - 1, Math.max(0, combo - 1));
      const baseHz = midiToHz(scale[idx]);
      this._sfxTone(baseHz * 0.85, baseHz * 1.15, 0.085, 'triangle', 0.42, 0, 2800);
      this._sfxTone(baseHz * 1.5, baseHz * 2.0, 0.11, 'sine', 0.24, 0.04, 3800);
    }

    playGoldenEat() {
      const notes = [72, 76, 79, 84, 88];
      notes.forEach((m, i) => {
        this._sfxTone(midiToHz(m), midiToHz(m) * 1.02, 0.16, 'sine', 0.34, i * 0.045, 4200);
      });
    }

    playPowerup(type) {
      if (type === 'speed') {
        this._sfxTone(420, 980, 0.18, 'triangle', 0.40, 0, 3200);
        this._sfxTone(660, 1320, 0.20, 'sine', 0.32, 0.07, 4200);
      } else if (type === 'magnet') {
        this._sfxTone(340, 680, 0.14, 'sine', 0.38, 0);
        this._sfxTone(680, 520, 0.12, 'triangle', 0.30, 0.08);
        this._sfxTone(520, 1040, 0.18, 'sine', 0.36, 0.16);
      } else if (type === 'shield') {
        this._sfxTone(523.25, 659.25, 0.16, 'sine', 0.38, 0);
        this._sfxTone(783.99, 1046.5, 0.24, 'sine', 0.36, 0.08, 4400);
      } else {
        // double score
        [69, 73, 76, 81].forEach((m, i) => {
          this._sfxTone(midiToHz(m), midiToHz(m), 0.14, 'triangle', 0.36, i * 0.055);
        });
      }
    }

    playMagic(type) {
      if (type === 'ghost') {
        this._sfxTone(740, 1180, 0.26, 'sine', 0.34, 0, 4200);
        this._sfxTone(1180, 880, 0.28, 'sine', 0.26, 0.11, 3800);
        this._sfxTone(1480, 1760, 0.24, 'sine', 0.20, 0.18, 4600);
      } else if (type === 'freeze') {
        // Crystalline ice chimes
        [88, 84, 91, 96].forEach((m, i) => {
          this._sfxTone(midiToHz(m), midiToHz(m) * 0.99, 0.22, 'sine', 0.28, i * 0.05, 5200);
        });
        this._sfxNoise(0.16, 0.10, 4600, 0.02);
      } else if (type === 'rainbow') {
        // Radiant harp arpeggio
        [67, 71, 74, 79, 83, 86, 91].forEach((m, i) => {
          this._sfxTone(midiToHz(m), midiToHz(m) * 1.01, 0.20, 'triangle', 0.32, i * 0.038, 4600);
        });
      } else {
        // shrink elixir bubbly pop
        this._sfxTone(820, 440, 0.09, 'sine', 0.36, 0);
        this._sfxTone(640, 960, 0.12, 'sine', 0.34, 0.07);
        this._sfxTone(960, 1280, 0.14, 'triangle', 0.28, 0.14);
      }
    }

    playChaseSpawn() {
      this._sfxTone(880, 1174.66, 0.10, 'sine', 0.24, 0, 3800);
      this._sfxTone(1174.66, 1567.98, 0.14, 'sine', 0.22, 0.08, 4200);
    }

    playChaseCatch() {
      const fanfare = [72, 76, 79, 84, 88, 91];
      fanfare.forEach((m, i) => {
        this._sfxTone(midiToHz(m), midiToHz(m), 0.18, i % 2 === 0 ? 'triangle' : 'sine', 0.40, i * 0.055, 4400);
      });
    }

    playBoostStart() {
      this._sfxNoise(0.11, 0.14, 1400, 0);
      this._sfxTone(260, 560, 0.11, 'triangle', 0.26, 0, 2200);
    }

    playBounce() {
      this._sfxTone(210, 620, 0.11, 'sine', 0.44, 0, 2600);
      this._sfxTone(620, 340, 0.12, 'sine', 0.34, 0.07, 2400);
    }

    playShieldBreak() {
      this._sfxNoise(0.14, 0.22, 3400, 0);
      this._sfxTone(1046.5, 523.25, 0.18, 'triangle', 0.42, 0, 3600);
      this._sfxTone(659.25, 880.0, 0.18, 'sine', 0.30, 0.08, 3200);
    }

    playBonk() {
      this._sfxTone(210, 68, 0.20, 'triangle', 0.56, 0, 1200);
      this._sfxTone(360, 150, 0.26, 'sawtooth', 0.20, 0.06, 1100);
      this._sfxTone(240, 110, 0.32, 'triangle', 0.28, 0.20, 1000);
    }

    playPause(isPaused) {
      if (isPaused) {
        this._sfxTone(659.25, 523.25, 0.09, 'sine', 0.30, 0);
        this._sfxTone(523.25, 392.0, 0.12, 'sine', 0.26, 0.055);
      } else {
        this._sfxTone(392.0, 523.25, 0.09, 'sine', 0.30, 0);
        this._sfxTone(523.25, 659.25, 0.12, 'sine', 0.28, 0.055);
      }
    }

    playGameStart() {
      [60, 64, 67, 72].forEach((m, i) => {
        this._sfxTone(midiToHz(m), midiToHz(m), 0.14, 'triangle', 0.36, i * 0.065, 3600);
      });
    }

    playSkinChirp(skinId) {
      this.playPetCry(skinId);
    }

    playUiTick() {
      this._sfxTone(980, 740, 0.018, 'sine', 0.14, 0, 2400);
    }

    // =========================================================================
    // Tail-Bomb Drop, Fuse, Wall-Shatter Kaboom & Expressive Species Pet Cries
    // =========================================================================

    playBombDrop() {
      this._sfxTone(420, 220, 0.085, 'triangle', 0.34, 0, 1800);
      this._sfxTone(220, 320, 0.075, 'sine', 0.24, 0.05, 2200);
    }

    playBombExplode(shatteredCount = 0) {
      // Punchy cartoon bass thump + warm crackling burst + cheerful brick-pop sparkle!
      this._sfxTone(175, 38, 0.28, 'triangle', 0.65, 0, 950);
      this._sfxTone(115, 32, 0.32, 'sine', 0.55, 0, 620);
      this._sfxNoise(0.24, 0.38, 920, 0);
      this._sfxNoise(0.18, 0.24, 2400, 0.03);
      if (shatteredCount > 0) {
        const notes = [67, 72, 76, 79];
        const cnt = Math.min(4, shatteredCount + 1);
        for (let i = 0; i < cnt; i++) {
          this._sfxTone(midiToHz(notes[i]), midiToHz(notes[i]) * 1.04, 0.11, 'triangle', 0.26, 0.06 + i * 0.045, 3600);
        }
      }
    }

    playSteelClink() {
      this._sfxTone(1380, 1120, 0.09, 'triangle', 0.22, 0, 4200);
      this._sfxTone(2160, 1920, 0.07, 'sine', 0.14, 0.015, 5000);
    }

    /**
     * Expressive, stylized animal vocalizations triggered on Left-Click Tail-Bomb!
     * Crafted with formant bandpass filtering + natural pitch inflection per species.
     */
    playPetCry(skinId) {
      if (this.muted || !this.globalEnabled || this.sfxVol <= 0.005 || this.masterVol <= 0.005) return;
      const ctx = this._ensureGraph();
      if (!ctx || ctx.state !== 'running') return;
      try {
        const now = ctx.currentTime;

        const synthVoice = (opts) => {
          const osc = ctx.createOscillator();
          const osc2 = ctx.createOscillator();
          const formant = ctx.createBiquadFilter();
          const lp = ctx.createBiquadFilter();
          const g = ctx.createGain();
          const subG = ctx.createGain();

          osc.type = opts.wave || 'sawtooth';
          osc2.type = opts.wave2 || 'triangle';
          subG.gain.value = opts.subMix ?? 0.45;

          const t0 = now + (opts.delay || 0);
          const dur = opts.dur || 0.24;

          osc.frequency.setValueAtTime(opts.f0, t0);
          osc2.frequency.setValueAtTime(opts.f0 * (opts.ratio2 || 2.0), t0);
          if (opts.fMid && opts.midFrac) {
            osc.frequency.exponentialRampToValueAtTime(opts.fMid, t0 + dur * opts.midFrac);
            osc2.frequency.exponentialRampToValueAtTime(opts.fMid * (opts.ratio2 || 2.0), t0 + dur * opts.midFrac);
          }
          osc.frequency.exponentialRampToValueAtTime(Math.max(40, opts.fEnd), t0 + dur);
          osc2.frequency.exponentialRampToValueAtTime(Math.max(40, opts.fEnd * (opts.ratio2 || 2.0)), t0 + dur);

          formant.type = 'bandpass';
          formant.Q.setValueAtTime(opts.q || 2.6, t0);
          formant.frequency.setValueAtTime(opts.fmt0 || 1200, t0);
          if (opts.fmtEnd) {
            formant.frequency.exponentialRampToValueAtTime(opts.fmtEnd, t0 + dur);
          }

          lp.type = 'lowpass';
          lp.frequency.setValueAtTime(opts.lp || 3200, t0);

          const peak = opts.gain || 0.45;
          g.gain.setValueAtTime(0.0001, t0);
          g.gain.linearRampToValueAtTime(peak, t0 + Math.min(0.035, dur * 0.22));
          g.gain.setValueAtTime(peak * 0.85, t0 + dur * 0.65);
          g.gain.exponentialRampToValueAtTime(0.0001, t0 + dur);

          osc.connect(formant);
          osc2.connect(subG);
          subG.connect(formant);
          formant.connect(lp);
          lp.connect(g);
          g.connect(this.sfxBus);

          osc.start(t0);
          osc2.start(t0);
          osc.stop(t0 + dur + 0.03);
          osc2.stop(t0 + dur + 0.03);
          osc.onended = () => {
            try { osc.disconnect(); osc2.disconnect(); subG.disconnect(); formant.disconnect(); lp.disconnect(); g.disconnect(); } catch (_) {}
          };
        };

        if (skinId === 'cat') {
          // 🐱 Adorable "Mee-ow~" — rising nasal 'ee' formant sweeping smoothly into warm 'ow'
          synthVoice({
            wave: 'sawtooth', wave2: 'triangle', ratio2: 2.0, subMix: 0.4,
            f0: 540, fMid: 860, midFrac: 0.36, fEnd: 460,
            fmt0: 1900, fmtEnd: 920, q: 3.1, lp: 3400, dur: 0.29, gain: 0.44
          });
        } else if (skinId === 'dog') {
          // 🐶 Playful Shiba "Woof!" — punchy resonant bark + tiny chest puff
          synthVoice({
            wave: 'sawtooth', wave2: 'triangle', ratio2: 1.5, subMix: 0.55,
            f0: 290, fMid: 470, midFrac: 0.25, fEnd: 175,
            fmt0: 820, fmtEnd: 520, q: 2.2, lp: 2100, dur: 0.145, gain: 0.54
          });
          this._sfxNoise(0.06, 0.18, 950, 0.01);
        } else if (skinId === 'rabbit') {
          // 🐰 Cute Mochi Bunny "Pui-pui~" — soft high bubbly double squeak!
          synthVoice({
            wave: 'sine', wave2: 'triangle', ratio2: 2.0, subMix: 0.35,
            f0: 780, fMid: 1320, midFrac: 0.52, fEnd: 980,
            fmt0: 1850, fmtEnd: 2300, q: 2.0, lp: 4200, dur: 0.105, gain: 0.42
          });
          synthVoice({
            wave: 'sine', wave2: 'triangle', ratio2: 2.0, subMix: 0.3,
            f0: 920, fMid: 1460, midFrac: 0.5, fEnd: 1120,
            fmt0: 2050, fmtEnd: 2450, q: 2.0, lp: 4400, dur: 0.095, delay: 0.105, gain: 0.36
          });
        } else if (skinId === 'red_panda') {
          // 🦊 Red Panda "Chirp-trill!" — authentic sweet birdlike melodic twitter
          synthVoice({
            wave: 'triangle', wave2: 'sine', ratio2: 2.0, subMix: 0.5,
            f0: 680, fMid: 1180, midFrac: 0.45, fEnd: 880,
            fmt0: 1650, fmtEnd: 2200, q: 2.4, lp: 4000, dur: 0.12, gain: 0.42
          });
          synthVoice({
            wave: 'triangle', wave2: 'sine', ratio2: 2.0, subMix: 0.45,
            f0: 860, fMid: 1420, midFrac: 0.55, fEnd: 1020,
            fmt0: 1900, fmtEnd: 2500, q: 2.6, lp: 4400, dur: 0.14, delay: 0.10, gain: 0.38
          });
        } else {
          // 🐼 Giant Panda "Mmm-baa~" — warm cute plush nasal bleat-coo
          synthVoice({
            wave: 'sawtooth', wave2: 'sine', ratio2: 1.5, subMix: 0.6,
            f0: 320, fMid: 445, midFrac: 0.42, fEnd: 285,
            fmt0: 980, fmtEnd: 740, q: 2.8, lp: 2200, dur: 0.24, gain: 0.46
          });
        }
      } catch (_) {}
    }
  }

  global.PetSnakeAudio = PetSnakeAudio;
})(window);

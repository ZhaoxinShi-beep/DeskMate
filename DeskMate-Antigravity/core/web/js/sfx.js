/**
 * DeskMate - Studio-Grade Procedural Cartoon Sound Engine (Web Audio API)
 * Warm, musical, tactile cartoon foley with zero external audio files.
 */
(function (global) {
  'use strict';

  class CartoonSFX {
    constructor() {
      this.ctx = null;
      this.enabled = true;
      this.volume = 0.24;
    }

    _ensureCtx() {
      if (!this.enabled) return null;
      if (!this.ctx) {
        const AudioCtx = global.AudioContext || global.webkitAudioContext;
        if (!AudioCtx) return null;
        try {
          this.ctx = new AudioCtx();
        } catch (_) {
          this.ctx = null;
          return null;
        }
      }
      if (this.ctx.state === 'suspended') {
        this.ctx.resume().catch(() => {});
      }
      return this.ctx;
    }

    unlock() {
      this._ensureCtx();
    }

    setEnabled(val) {
      this.enabled = !!val;
    }

    _tone(freq, endFreq, duration, type = 'sine', gainScale = 1, delay = 0, filterHz = 3600) {
      try {
        const ctx = this._ensureCtx();
        if (!ctx || ctx.state !== 'running') return;
        const safeDur = Math.max(0.014, duration);
        const atk = Math.min(0.01, safeDur * 0.4);
        const now = ctx.currentTime + delay;
        const osc = ctx.createOscillator();
        const filter = ctx.createBiquadFilter();
        const gain = ctx.createGain();

        osc.type = type;
        osc.frequency.setValueAtTime(Math.max(24, freq), now);
        if (endFreq !== freq) {
          osc.frequency.exponentialRampToValueAtTime(Math.max(24, endFreq), now + safeDur);
        }

        filter.type = 'lowpass';
        filter.frequency.setValueAtTime(filterHz, now);

        gain.gain.setValueAtTime(0.0001, now);
        gain.gain.linearRampToValueAtTime(Math.max(0.001, this.volume * gainScale), now + atk);
        gain.gain.exponentialRampToValueAtTime(0.0001, now + safeDur);

        osc.connect(filter);
        filter.connect(gain);
        gain.connect(ctx.destination);

        osc.start(now);
        osc.stop(now + safeDur + 0.025);
        osc.onended = () => {
          try {
            osc.disconnect();
            filter.disconnect();
            gain.disconnect();
          } catch (_) {}
        };
      } catch (_) {}
    }

    _noiseBurst(duration = 0.015, gainScale = 0.06, filterHz = 2000, delay = 0) {
      try {
        const ctx = this._ensureCtx();
        if (!ctx || ctx.state !== 'running') return;
        const now = ctx.currentTime + delay;
        const len = Math.max(64, Math.floor(ctx.sampleRate * duration));
        const buf = ctx.createBuffer(1, len, ctx.sampleRate);
        const data = buf.getChannelData(0);
        for (let i = 0; i < len; i++) {
          data[i] = (Math.random() * 2 - 1) * (1 - i / len);
        }
        const src = ctx.createBufferSource();
        src.buffer = buf;
        const filt = ctx.createBiquadFilter();
        filt.type = 'bandpass';
        filt.frequency.setValueAtTime(filterHz, now);
        filt.Q.setValueAtTime(1.4, now);
        const gain = ctx.createGain();
        gain.gain.setValueAtTime(Math.max(0.0001, this.volume * gainScale), now);
        gain.gain.exponentialRampToValueAtTime(0.0001, now + duration);
        src.connect(filt);
        filt.connect(gain);
        gain.connect(ctx.destination);
        src.start(now);
        src.stop(now + duration + 0.01);
        src.onended = () => {
          try {
            src.disconnect();
            filt.disconnect();
            gain.disconnect();
          } catch (_) {}
        };
      } catch (_) {}
    }

    playSwitch(state) {
      switch (state) {
        case 'idle':
          this._tone(440, 523.25, 0.12, 'sine', 0.35);
          break;
        case 'listening':
          this._tone(523.25, 659.25, 0.1, 'triangle', 0.45, 0);
          this._tone(659.25, 783.99, 0.12, 'sine', 0.4, 0.08);
          break;
        case 'thinking':
          this._tone(587.33, 880, 0.14, 'sine', 0.4, 0);
          this._tone(1174.66, 1318.5, 0.2, 'sine', 0.28, 0.12);
          break;
        case 'searching':
          this._tone(520, 410, 0.08, 'triangle', 0.38, 0);
          this._tone(410, 680, 0.12, 'triangle', 0.38, 0.07);
          break;
        case 'reading':
          this._tone(620, 780, 0.07, 'sine', 0.3, 0);
          this._tone(780, 660, 0.08, 'triangle', 0.25, 0.06);
          break;
        case 'coding':
          this._tone(310, 520, 0.08, 'triangle', 0.32, 0, 2200);
          this._tone(520, 740, 0.09, 'triangle', 0.28, 0.06, 2600);
          break;
        case 'debugging':
          this._tone(200, 95, 0.12, 'triangle', 0.45, 0, 1400);
          this._tone(340, 160, 0.12, 'sawtooth', 0.22, 0.09, 1500);
          break;
        case 'running':
          this._tone(240, 520, 0.22, 'triangle', 0.32, 0, 2000);
          this._tone(480, 760, 0.2, 'sine', 0.3, 0.1);
          break;
        case 'speaking':
          this._tone(493.88, 587.33, 0.08, 'sine', 0.36, 0);
          this._tone(587.33, 523.25, 0.08, 'sine', 0.32, 0.07);
          break;
        case 'waiting': {
          const nowMs = Date.now();
          if (this._lastWaitingChimeAt && nowMs - this._lastWaitingChimeAt < 2500) break;
          this._lastWaitingChimeAt = nowMs;
          // Warm friendly double-tone bell chime ("叮咚~") for permission requests
          this._tone(783.99, 783.99, 0.16, 'sine', 0.36, 0.0);
          this._tone(1567.98, 1567.98, 0.12, 'sine', 0.12, 0.0);
          this._tone(1046.5, 1046.5, 0.26, 'sine', 0.42, 0.11);
          this._tone(2093.0, 2093.0, 0.18, 'sine', 0.14, 0.11);
          break;
        }
        case 'success':
          this._tone(523.25, 523.25, 0.13, 'triangle', 0.5, 0.0);
          this._tone(659.25, 659.25, 0.13, 'triangle', 0.5, 0.09);
          this._tone(783.99, 783.99, 0.15, 'triangle', 0.52, 0.18);
          this._tone(1046.5, 1046.5, 0.34, 'sine', 0.6, 0.27);
          break;
        case 'error':
          this._tone(520, 280, 0.16, 'sawtooth', 0.32, 0.0, 1600);
          this._tone(420, 190, 0.24, 'sawtooth', 0.32, 0.15, 1400);
          break;
        case 'sleeping':
          this._tone(440, 293.66, 0.32, 'sine', 0.32);
          break;
        default:
          this._tone(480, 560, 0.09, 'sine', 0.32);
      }
    }

    playKeyClick() {
      // Soft tactile mechanical switch thock (warm woodblock/cherry-brown feel)
      const base = 640 + Math.random() * 420;
      this._tone(base, base * 0.42, 0.026, 'triangle', 0.14, 0, 1900);
    }

    playDuckSqueak() {
      this._tone(920, 1520, 0.075, 'sine', 0.48, 0);
      this._tone(1520, 960, 0.105, 'sine', 0.42, 0.065);
    }

    playPokeBoing() {
      this._tone(240, 620, 0.1, 'sine', 0.48, 0);
      this._tone(620, 320, 0.13, 'sine', 0.4, 0.08);
      this._tone(320, 480, 0.11, 'sine', 0.28, 0.18);
    }

    playSlurp() {
      this._tone(280, 720, 0.15, 'sine', 0.34, 0);
      this._tone(720, 460, 0.12, 'triangle', 0.28, 0.13);
    }

    playKick() {
      // Punchy cartoon thud + comedic spring recoil
      this._tone(155, 42, 0.16, 'triangle', 0.65, 0, 800);
      this._tone(220, 68, 0.12, 'sawtooth', 0.28, 0.01, 1100);
      this._tone(440, 680, 0.11, 'sine', 0.28, 0.11);
    }

    playSlap() {
      this._tone(460, 150, 0.065, 'triangle', 0.45, 0, 1800);
      this._tone(240, 95, 0.08, 'sawtooth', 0.22, 0.015, 1300);
    }

    playPop() {
      this._tone(520, 980, 0.065, 'sine', 0.4);
    }

    playPageFlip() {
      this._tone(680, 1180, 0.04, 'sine', 0.14, 0, 2200);
    }

    playPetChime() {
      this._tone(587.33, 783.99, 0.11, 'sine', 0.34, 0);
      this._tone(783.99, 1046.5, 0.15, 'sine', 0.32, 0.08);
      this._tone(1046.5, 1318.5, 0.18, 'sine', 0.24, 0.16);
    }

    playDiscoBeat() {
      // Warm funky synth groove arpeggio
      const notes = [261.63, 329.63, 392.0, 523.25, 392.0, 587.33];
      notes.forEach((n, idx) => {
        this._tone(n, n * 1.02, 0.11, 'triangle', 0.36, idx * 0.11, 2400);
      });
    }

    playStretchChime() {
      this._tone(392.0, 523.25, 0.2, 'sine', 0.36, 0);
      this._tone(523.25, 659.25, 0.22, 'sine', 0.36, 0.16);
      this._tone(659.25, 783.99, 0.28, 'sine', 0.34, 0.32);
    }

    playCloudPop() {
      this._tone(540, 1160, 0.055, 'sine', 0.46, 0);
      this._tone(980, 1520, 0.075, 'triangle', 0.36, 0.045);
    }

    playModeSwitch(toSnake) {
      if (toSnake) {
        this._tone(440.0, 587.33, 0.11, 'triangle', 0.24, 0, 2600);
        this._tone(587.33, 880.0, 0.15, 'sine', 0.22, 0.07, 2800);
      } else {
        this._tone(587.33, 440.0, 0.12, 'triangle', 0.22, 0, 2200);
        this._tone(440.0, 523.25, 0.12, 'sine', 0.20, 0.07, 2400);
      }
    }

    /**
     * Refined studio tactile micro-feedback sounds (damped ceramic/wood/glass detents).
     * Never harsh or loud — gives every button, tab, toggle, and slider a crisp physical feel.
     */
    playUiClick(kind = 'soft') {
      if (!this.enabled) return;
      const nowMs = performance.now();
      if (kind === 'tick') {
        if (this._lastTickMs && nowMs - this._lastTickMs < 52) return;
        this._lastTickMs = nowMs;
        this._tone(1180, 920, 0.014, 'sine', 0.075, 0, 2400);
        return;
      }
      if (this._lastClickMs && nowMs - this._lastClickMs < 35) return;
      this._lastClickMs = nowMs;

      if (kind === 'tab') {
        this._tone(460, 560, 0.028, 'sine', 0.13, 0, 1800);
        this._noiseBurst(0.014, 0.05, 1900, 0);
      } else if (kind === 'toggle') {
        this._tone(520, 680, 0.036, 'sine', 0.14, 0, 2100);
        this._tone(780, 960, 0.032, 'sine', 0.08, 0.018, 2500);
      } else {
        // 'soft': crisp damped keycap/ceramic tap
        this._tone(720, 340, 0.022, 'triangle', 0.13, 0, 1600);
        this._noiseBurst(0.012, 0.055, 2200, 0);
      }
    }
  }

  global.CartoonSFX = CartoonSFX;
})(window);

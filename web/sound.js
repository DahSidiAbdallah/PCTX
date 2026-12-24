// UI sounds for Big Picture, synthesized with Web Audio -- no audio files, so
// nothing to license and nothing to load. Each sound is a few milliseconds of
// shaped oscillators/noise through one master gain (the volume setting) and a
// gentle low-pass so nothing is harsh on TV speakers or headphones.
//
// Sounds follow console-launcher conventions: a soft tick when focus moves, a
// brighter rising pair to confirm, a falling pair to go back, a whoosh for tab
// switches, a muted bump at the end of a row, a low buzz for errors, and a
// short chord when a game launches.

export class Sounds {
  constructor() {
    this.enabled = true;
    this.volume = 0.5;
    this._ctx = null;
    this._last = {};
  }

  _audio() {
    if (!this._ctx) {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return null;
      this._ctx = new AC();
      this._master = this._ctx.createGain();
      const tone = this._ctx.createBiquadFilter();
      tone.type = 'lowpass';
      tone.frequency.value = 7000;
      this._master.connect(tone);
      tone.connect(this._ctx.destination);
      this._noise = this._ctx.createBuffer(1, this._ctx.sampleRate * 0.3, this._ctx.sampleRate);
      const d = this._noise.getChannelData(0);
      for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1;
      // A soft hall for the startup chime: a generated, decaying stereo tail.
      const len = Math.floor(this._ctx.sampleRate * 2.4);
      const ir = this._ctx.createBuffer(2, len, this._ctx.sampleRate);
      for (let ch = 0; ch < 2; ch++) {
        const x = ir.getChannelData(ch);
        for (let i = 0; i < len; i++) x[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / len, 3.2);
      }
      this._hall = this._ctx.createConvolver();
      this._hall.buffer = ir;
      const wet = this._ctx.createGain();
      wet.gain.value = 0.55;
      this._hall.connect(wet); wet.connect(this._master);
      // A small, short room for UI sounds: just enough air that they don't sound dry and digital.
      const rlen = Math.floor(this._ctx.sampleRate * 0.45);
      const rir = this._ctx.createBuffer(2, rlen, this._ctx.sampleRate);
      for (let ch = 0; ch < 2; ch++) {
        const x = rir.getChannelData(ch);
        for (let i = 0; i < rlen; i++) x[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / rlen, 5);
      }
      this._room = this._ctx.createConvolver();
      this._room.buffer = rir;
      const rwet = this._ctx.createGain();
      rwet.gain.value = 0.35;
      this._room.connect(rwet); rwet.connect(this._master);
    }
    if (this._ctx.state === 'suspended') this._ctx.resume();
    this._master.gain.value = this.volume * 0.9;
    return this._ctx;
  }

  // One enveloped oscillator: freq can glide from f0 to f1.
  _tone(type, f0, f1, start, dur, peak) {
    const c = this._ctx, o = c.createOscillator(), g = c.createGain();
    o.type = type;
    o.frequency.setValueAtTime(f0, start);
    if (f1 && f1 !== f0) o.frequency.exponentialRampToValueAtTime(f1, start + dur);
    g.gain.setValueAtTime(0.0001, start);
    g.gain.exponentialRampToValueAtTime(peak, start + Math.min(0.008, dur / 4));
    g.gain.exponentialRampToValueAtTime(0.0001, start + dur);
    o.connect(g); g.connect(this._master);
    o.start(start); o.stop(start + dur + 0.02);
  }

  // A voice with its own attack and release, sent dry and/or into the hall.
  _voice(type, freq, start, attack, dur, peak, { dry = 1, wet = 0, detune = 0 } = {}) {
    const c = this._ctx, o = c.createOscillator(), g = c.createGain();
    o.type = type; o.frequency.value = freq; o.detune.value = detune;
    g.gain.setValueAtTime(0.0001, start);
    g.gain.exponentialRampToValueAtTime(peak, start + attack);
    g.gain.exponentialRampToValueAtTime(0.0001, start + dur);
    o.connect(g);
    if (dry) { const d = c.createGain(); d.gain.value = dry; g.connect(d); d.connect(this._master); }
    if (wet) { const w = c.createGain(); w.gain.value = wet; g.connect(w); w.connect(this._hall); }
    o.start(start); o.stop(start + dur + 0.05);
  }

  // The startup chime: a deep swell rising out of a breath of air, a glassy
  // shimmer on top, and a long soft tail. About 1.5 s with the tail.
  _boot(t) {
    const c = this._ctx;
    // the low swell: a fifth, slightly detuned for width
    [[73.4, -6], [73.4, 7], [110, -4], [146.8, 5]].forEach(([f, dt], i) =>
      this._voice(i < 2 ? 'sine' : 'triangle', f, t, 0.32, 1.45, i < 2 ? 0.16 : 0.06, { dry: 1, wet: 0.5, detune: dt }));
    // a breath of air sweeping up underneath
    const s = c.createBufferSource(), f = c.createBiquadFilter(), g = c.createGain();
    s.buffer = this._noise; s.loop = true;
    f.type = 'bandpass'; f.Q.value = 0.9;
    f.frequency.setValueAtTime(260, t); f.frequency.exponentialRampToValueAtTime(2600, t + 0.9);
    g.gain.setValueAtTime(0.0001, t); g.gain.exponentialRampToValueAtTime(0.05, t + 0.35); g.gain.exponentialRampToValueAtTime(0.0001, t + 1.1);
    s.connect(f); f.connect(g); g.connect(this._hall); g.connect(this._master);
    s.start(t); s.stop(t + 1.15);
    // the shimmer: bell-like partials that bloom as the logo lands
    [[587.3, 0.12], [880, 0.2], [1174.7, 0.28], [1760, 0.36]].forEach(([fr, d], i) => {
      this._voice('sine', fr, t + d, 0.012, 1.1 - i * 0.12, 0.055, { dry: 0.6, wet: 1 });
      this._voice('sine', fr * 2.76, t + d, 0.006, 0.35, 0.012, { dry: 0.4, wet: 1 });   // inharmonic glint
    });
  }

  // A soft mallet note: a sine with a quick FM "strike" that fades into a pure
  // tone, low-passed as it decays. Sounds like a small marimba or glass key.
  _mallet(freq, start, dur, peak, { pan = 0, room = 0.25, bright = 2.0 } = {}) {
    const c = this._ctx, o = c.createOscillator(), m = c.createOscillator(), mg = c.createGain();
    const g = c.createGain(), f = c.createBiquadFilter(), p = c.createStereoPanner ? c.createStereoPanner() : null;
    o.type = 'sine'; o.frequency.value = freq;
    m.type = 'sine'; m.frequency.value = freq * 3.5;
    mg.gain.setValueAtTime(freq * bright, start);
    mg.gain.exponentialRampToValueAtTime(0.01, start + Math.min(0.09, dur * 0.6));
    m.connect(mg); mg.connect(o.frequency);
    f.type = 'lowpass';
    f.frequency.setValueAtTime(Math.min(16000, freq * 8), start);
    f.frequency.exponentialRampToValueAtTime(Math.max(400, freq * 1.5), start + dur);
    g.gain.setValueAtTime(0.0001, start);
    g.gain.exponentialRampToValueAtTime(peak, start + 0.004);
    g.gain.exponentialRampToValueAtTime(0.0001, start + dur);
    o.connect(f); f.connect(g);
    let out = g;
    if (p) { p.pan.value = pan; g.connect(p); out = p; }
    out.connect(this._master);
    if (room) { const r = c.createGain(); r.gain.value = room; out.connect(r); r.connect(this._room); }
    o.start(start); m.start(start); o.stop(start + dur + 0.03); m.stop(start + dur + 0.03);
  }

  // A tiny noise transient: the "click" of a physical key.
  _click(start, peak, freq = 4200, dur = 0.012) {
    const c = this._ctx, s = c.createBufferSource(), f = c.createBiquadFilter(), g = c.createGain();
    s.buffer = this._noise;
    f.type = 'bandpass'; f.frequency.value = freq; f.Q.value = 1.2;
    g.gain.setValueAtTime(peak, start);
    g.gain.exponentialRampToValueAtTime(0.0001, start + dur);
    s.connect(f); f.connect(g); g.connect(this._master);
    s.start(start, Math.random() * 0.2); s.stop(start + dur + 0.01);
  }

  // A low, padded thump for "you can't go further".
  _thud(start, peak) {
    const c = this._ctx, o = c.createOscillator(), g = c.createGain();
    o.type = 'sine';
    o.frequency.setValueAtTime(150, start); o.frequency.exponentialRampToValueAtTime(70, start + 0.12);
    g.gain.setValueAtTime(0.0001, start);
    g.gain.exponentialRampToValueAtTime(peak, start + 0.006);
    g.gain.exponentialRampToValueAtTime(0.0001, start + 0.14);
    o.connect(g); g.connect(this._master);
    o.start(start); o.stop(start + 0.16);
    this._click(start, peak * 0.25, 900, 0.03);
  }

  _whoosh(start, dur, peak, from, to) {
    const c = this._ctx, s = c.createBufferSource(), f = c.createBiquadFilter(), g = c.createGain();
    s.buffer = this._noise;
    f.type = 'bandpass'; f.Q.value = 1.4;
    f.frequency.setValueAtTime(from, start);
    f.frequency.exponentialRampToValueAtTime(to, start + dur);
    g.gain.setValueAtTime(0.0001, start);
    g.gain.exponentialRampToValueAtTime(peak, start + dur * 0.35);
    g.gain.exponentialRampToValueAtTime(0.0001, start + dur);
    s.connect(f); f.connect(g); g.connect(this._master);
    s.start(start); s.stop(start + dur + 0.02);
  }

  play(name) {
    if (!this.enabled || this.volume <= 0) return;
    // Rapid repeats (holding a direction) shouldn't machine-gun the same sound.
    const nowMs = performance.now();
    if (nowMs - (this._last[name] || 0) < 45) return;
    this._last[name] = nowMs;
    const c = this._audio();
    if (!c) return;
    const t = c.currentTime + 0.005;
    switch (name) {
      case 'move': {
        // a soft key tick; a hair of pitch variation keeps fast scrolling from sounding robotic
        const v = 1 + (Math.random() - 0.5) * 0.03;
        this._click(t, 0.05, 5200);
        this._mallet(1568 * v, t, 0.07, 0.07, { room: 0.12, bright: 1.2 });
        break;
      }
      case 'select':
        this._click(t, 0.06, 3800);
        this._mallet(784, t, 0.16, 0.14, { pan: -0.08 });
        this._mallet(1175, t + 0.055, 0.22, 0.12, { pan: 0.08 });
        break;
      case 'back':
        this._click(t, 0.04, 3000);
        this._mallet(1047, t, 0.12, 0.1, { pan: 0.08 });
        this._mallet(698, t + 0.05, 0.18, 0.1, { pan: -0.08 });
        break;
      case 'tab':
        this._whoosh(t, 0.18, 0.06, 700, 3600);
        this._mallet(1319, t + 0.03, 0.12, 0.07, { room: 0.3 });
        break;
      case 'toggle':
        this._click(t, 0.08, 2600, 0.018);
        this._mallet(1397, t + 0.012, 0.09, 0.08, { room: 0.1, bright: 0.8 });
        break;
      case 'bump':
        this._thud(t, 0.22);
        break;
      case 'error':
        this._mallet(311, t, 0.2, 0.13, { bright: 3.2, room: 0.2 });
        this._mallet(294, t + 0.12, 0.28, 0.12, { bright: 3.2, room: 0.2 });
        break;
      case 'open':
        this._whoosh(t, 0.24, 0.045, 500, 2600);
        this._mallet(880, t + 0.02, 0.18, 0.08, { pan: -0.1, room: 0.35 });
        this._mallet(1319, t + 0.07, 0.24, 0.07, { pan: 0.1, room: 0.35 });
        break;
      case 'close':
        this._whoosh(t, 0.2, 0.04, 2600, 600);
        this._mallet(988, t, 0.14, 0.06, { room: 0.25 });
        break;
      case 'success':
        [784, 988, 1175, 1568].forEach((f, i) =>
          this._mallet(f, t + i * 0.065, 0.42 - i * 0.05, 0.11, { pan: -0.15 + i * 0.1, room: 0.45 }));
        break;
      case 'launch':
        // a rising arpeggio that blooms into the hall as the game starts
        [523, 659, 784, 1047, 1319].forEach((f, i) =>
          this._mallet(f, t + i * 0.055, 0.7 - i * 0.07, 0.11, { pan: -0.2 + i * 0.1, room: 0.5 }));
        this._voice('sine', 261.6, t, 0.08, 1.0, 0.07, { dry: 0.7, wet: 0.8 });
        this._voice('sine', 392, t + 0.05, 0.08, 0.9, 0.05, { dry: 0.6, wet: 0.8 });
        this._whoosh(t + 0.05, 0.6, 0.045, 400, 6000);
        break;
      case 'boot':
        this._boot(t);
        break;
      default:
        break;
    }
  }
}

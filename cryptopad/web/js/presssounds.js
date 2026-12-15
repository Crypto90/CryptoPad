// Controller press sounds: the presses of the controller in the overlay, heard in the stream. Word for word
// ControlTogether's web/js/presssounds.js (the same author, GNU AGPL 3.0;
// https://github.com/Crypto90/ControlTogether), so both apps sound alike; only this note is CryptoPad's.
// The recordings are ../sounds/presses/presses.mp3 (real controllers, CC0, listed in SOURCES.md there);
// tests/js/press-vectors.json holds the rules to ControlTogether's desktop ones. CryptoPad plays them in the
// OBS overlay (overlay.js) only; the panel stays silent.
//
// - Only the others' presses (ownSlot): in CryptoPad nobody's, as on a stream: the streamer's presses are the content.
// - The edges of the controller as the overlay draws it: down a press, up its release (7 dB softer);
//   L2 and R2 by their travel (pressed from 64 of 255, released under 32).
// - Each kind its own recordings, PlayStation and Xbox controllers each their own; never the same twice in a row,
//   each time a little pitch and loudness of its own.
// - Mashing is a rattle: quieter the faster (half from 14 a second), at most 3 sounds of a player and 8 in all.
// - Each player from where their controller is drawn (CryptoPad's one controller: the middle).

export const KINDS = ['face', 'dpad', 'shoulder', 'trigger', 'stick', 'touchpad', 'system'];
export const SETS = ['ps', 'xb'];
export const FACE = 0, DPAD = 1, SHOULDER = 2, TRIGGER = 3, STICK = 4, TOUCHPAD = 5, SYSTEM = 6;
export const DOWN = 0, UP = 1;

export const TRIGGER_ON = 64;
export const TRIGGER_OFF = 32;
export const RELEASE_DB = -7.0;
export const RATE_WINDOW = 0.5;
export const RATE_FULL = 4.0;
export const RATE_HALF = 14.0;
export const VOICES_PLAYER = 3;
export const VOICES_ALL = 8;
export const NEW_PER_LOOK = 2;
export const SPREAD = 0.008;
export const PITCH_SEMITONES = 0.6;
export const GAIN_DB = 1.5;
export const PAN_WIDTH = 1.5;
export const PAN_MAX = 0.8;
/** The setting's level when nobody chose one: quiet, under the game. */
export const DEFAULT_VOLUME = 50;

/** The kind of a button of the controller state (Cross is bit 0, PS bit 15). */
export function kindOfBit(bit) {
  if (bit <= 3) return FACE;
  if (bit <= 7) return DPAD;
  if (bit <= 9) return SHOULDER;
  if (bit <= 11) return STICK;
  if (bit === 14) return TOUCHPAD;
  return SYSTEM;
}

/** The setting's level 0..100 as a factor, as the app's other sounds: half way is about -12 dB. */
export function levelGain(volume) {
  const v = Math.min(100, Math.max(0, Number(volume) || 0)) / 100;
  return v * v;
}

export function rateGain(rate) {
  if (rate <= RATE_FULL) return 1.0;
  return Math.max(0.5, 1.0 - 0.5 * (rate - RATE_FULL) / (RATE_HALF - RATE_FULL));
}

export function panOf(place) {
  return Math.min(PAN_MAX, Math.max(-PAN_MAX, PAN_WIDTH * place));
}

/** The sound set of a controller kind (1 DualSense, 4 DualShock 4, 2 Xbox; others are drawn as a DualSense). */
export function setOfKind(kind) {
  return kind === 2 ? 1 : 0;
}

/** xorshift32, as the desktop's: the same numbers for the same answers in the tests. */
export class Random {
  constructor(seed) {
    this.s = (seed >>> 0) || 1;
  }

  next() {
    let s = this.s;
    s ^= s << 13; s >>>= 0;
    s ^= s >>> 17;
    s ^= s << 5; s >>>= 0;
    this.s = s;
    return s;
  }

  /** 0 <= x < 1 */
  unit() {
    return this.next() / 4294967296;
  }

  below(n) {
    return this.next() % n;
  }
}

function newPlayer() {
  return { buttons: 0, l2: false, r2: false, presses: [], last: KINDS.map(() => [-1, -1]) };
}

/** When and how: feed it looks at everybody's controller, it says what to play. */
export class PressRules {
  constructor(seed = 0x5eed1234) {
    this.rng = new Random(seed);
    /** counts[set][kind][edge]: how many recordings there are. */
    this.counts = SETS.map(() => KINDS.map(() => [0, 0]));
    this.players = new Map();
  }

  setCounts(counts) {
    this.counts = counts;
  }

  /**
   * @param {number} now seconds
   * @param {Array<{slot, pad: {buttons, l2, r2}, set, place}>} seen everybody's controller as drawn now
   * @param {number} ownSlot whose presses never sound
   * @returns {Array<{slot, set, kind, edge, pick, gain, pitch, pan, delay}>}
   */
  look(now, seen, ownSlot) {
    const out = [];
    const next = new Map();
    for (const s of seen) {
      const known = this.players.get(s.slot);
      const p = known ? { ...known, presses: known.presses.slice(), last: known.last.map((e) => e.slice()) } : newPlayer();
      const buttons = (s.pad.buttons >>> 0) & 0xffff;
      const l2 = p.l2 ? s.pad.l2 >= TRIGGER_OFF : s.pad.l2 >= TRIGGER_ON;
      const r2 = p.r2 ? s.pad.r2 >= TRIGGER_OFF : s.pad.r2 >= TRIGGER_ON;
      if (!known || s.slot === ownSlot) {
        p.buttons = buttons;
        p.l2 = l2;
        p.r2 = r2;
        next.set(s.slot, p);
        continue;
      }
      const changes = [];
      const down = buttons & ~p.buttons;
      const up = p.buttons & ~buttons;
      for (let bit = 0; bit < 16; bit++) if ((down >> bit) & 1) changes.push([kindOfBit(bit), DOWN]);
      if (l2 && !p.l2) changes.push([TRIGGER, DOWN]);
      if (r2 && !p.r2) changes.push([TRIGGER, DOWN]);
      for (let bit = 0; bit < 16; bit++) if ((up >> bit) & 1) changes.push([kindOfBit(bit), UP]);
      if (!l2 && p.l2) changes.push([TRIGGER, UP]);
      if (!r2 && p.r2) changes.push([TRIGGER, UP]);
      p.buttons = buttons;
      p.l2 = l2;
      p.r2 = r2;

      const take = Math.min(changes.length, NEW_PER_LOOK);
      for (let i = 0; i < take; i++) {
        const [kind, edge] = changes[i];
        const delay = i === 0 ? 0.0 : SPREAD * (0.5 + this.rng.unit());
        const at = now + delay;
        if (edge === DOWN) p.presses.push(at);
        p.presses = p.presses.filter((t) => !(at - t >= RATE_WINDOW));
        const rate = p.presses.length / RATE_WINDOW;
        const n = this.counts[s.set][kind][edge];
        if (!(n > 0)) continue;
        let pick = this.rng.below(n);
        if (n > 1 && pick === p.last[kind][edge]) pick = (pick + 1 + this.rng.below(n - 1)) % n;
        p.last[kind][edge] = pick;
        const db = (this.rng.unit() * 2.0 - 1.0) * GAIN_DB + (edge === UP ? RELEASE_DB : 0.0);
        const pitch = Math.pow(2.0, (this.rng.unit() * 2.0 - 1.0) * PITCH_SEMITONES / 12.0);
        out.push({ slot: s.slot, set: s.set, kind, edge, pick, gain: Math.pow(10.0, db / 20.0) * rateGain(rate), pitch,
          pan: panOf(s.place), delay });
      }
      next.set(s.slot, p);
    }
    this.players = next;
    return out;
  }

  /** The next look starts afresh (the controllers shown again, another session). */
  forget() {
    this.players = new Map();
  }
}

/** At most VOICES_PLAYER sounds of a player at once and VOICES_ALL in all: the oldest gives way. */
export class PressVoices {
  constructor() {
    this.playing = [];
    this.lastId = 0;
  }

  /** A sound of `slot` from `start` for `length` seconds: {id, gone (the ids giving way, the oldest first)}. */
  admit(slot, start, length) {
    const gone = [];
    this.playing = this.playing.filter((v) => v.end > start);
    const oldest = (onlySlot) => {
      let at = -1;
      this.playing.forEach((v, i) => {
        if ((!onlySlot || v.slot === slot) && (at < 0 || v.start < this.playing[at].start)) at = i;
      });
      if (at >= 0) gone.push(this.playing.splice(at, 1)[0].id);
    };
    while (this.playing.filter((v) => v.slot === slot).length >= VOICES_PLAYER) oldest(true);
    while (this.playing.length >= VOICES_ALL) oldest(false);
    const id = ++this.lastId;
    this.playing.push({ slot, start, end: start + length, id });
    return { id, gone };
  }

  clear() {
    this.playing = [];
  }
}

/** presses.json's counts in the rules' shape. */
export function countsOf(bank) {
  return SETS.map((set) => KINDS.map((kind) => {
    const k = (bank.sets[set] || {})[kind] || {};
    return [(k.down || []).length, (k.up || []).length];
  }));
}

/**
 * Plays them in a page with Web Audio. Hand it the AudioContext to play in (the page's own, the overlay's), or it
 * makes one; it fetches the recordings the first time it is switched on.
 *
 *   const presses = new PressSounds({ base: new URL('../sounds/presses/', import.meta.url) });
 *   presses.configure({ on: true, volume: 50 });
 *   presses.look(states, players, ownSlot, placeOf)   at every new state the display draws
 */
export class PressSounds {
  constructor({ base, context = null, destination = null, seed } = {}) {
    this.base = String(base || new URL('../sounds/presses/', import.meta.url));
    this.context = context;
    this.destination = destination;
    this.rules = new PressRules(seed !== undefined ? seed : (Math.random() * 4294967296) >>> 0);
    this.voices = new PressVoices();
    this.nodes = new Map();   // voice id -> {source, gain}
    this.on = false;
    this.volume = DEFAULT_VOLUME;
    this.bank = null;
    this.buffer = null;
    this.loading = null;
  }

  /** {on, volume (0..100)}: from the settings. Off forgets what it saw, so switching on again starts silent. */
  configure({ on, volume } = {}) {
    if (volume !== undefined) this.volume = Math.min(100, Math.max(0, Number(volume) || 0));
    if (on !== undefined && !!on !== this.on) {
      this.on = !!on;
      this.rules.forget();
      if (this.on) this.load();
    }
    if (this.master) this.master.gain.value = levelGain(this.volume);
  }

  /** Another AudioContext to play in (the page made its own once sound started). */
  useContext(context, destination = null) {
    if (context === this.context) return;
    this.context = context;
    this.destination = destination;
    this.master = null;
    this.buffer = null;
    this.loading = null;
    if (this.on) this.load();
  }

  load() {
    if (this.loading) return this.loading;
    this.loading = (async () => {
      try {
        if (!this.bank) {
          const r = await fetch(new URL('presses.json', this.base));
          this.bank = await r.json();
          this.rules.setCounts(countsOf(this.bank));
        }
        const ctx = this.ensureContext();
        if (!ctx) return;
        const r = await fetch(new URL('presses.mp3', this.base));
        const bytes = await r.arrayBuffer();
        this.buffer = await new Promise((resolve, reject) => {
          const p = ctx.decodeAudioData(bytes, resolve, reject);
          if (p && p.then) p.then(resolve, reject);
        });
      } catch (e) {
        this.loading = null;   // asked again later
      }
    })();
    return this.loading;
  }

  ensureContext() {
    if (!this.context) {
      const Ctx = globalThis.AudioContext || globalThis.webkitAudioContext;
      if (!Ctx) return null;
      this.context = new Ctx({ latencyHint: 'interactive' });
    }
    if (!this.master) {
      this.master = this.context.createGain();
      this.master.gain.value = levelGain(this.volume);
      this.master.connect(this.destination || this.context.destination);
    }
    return this.context;
  }

  /**
   * A look at everybody's controller, as the display draws it now.
   * @param {object} states slot (as a string) -> {buttons or b, l2, r2}
   * @param {Array<{slot, controller}>} players who plays (controller: the kind drawn, padshapes.js)
   * @param {number} ownSlot ours (-1: none of them is ours, as on a stream)
   * @param {function(number): number} placeOf a slot's place in the picture, -1 (left) .. 1 (right)
   */
  look(states, players, ownSlot, placeOf) {
    if (!this.on) return;
    const seen = [];
    for (const p of players || []) {
      const pad = states && states[String(p.slot)];
      if (!pad) continue;
      const buttons = pad.buttons !== undefined ? pad.buttons : (pad.b || 0);
      seen.push({ slot: p.slot, pad: { buttons, l2: pad.l2 || 0, r2: pad.r2 || 0 }, set: setOfKind(p.controller),
        place: placeOf ? placeOf(p.slot) : 0 });
    }
    const now = (globalThis.performance ? performance.now() : Date.now()) / 1000;
    const sounds = this.rules.look(now, seen, ownSlot);
    // A sound of its own may start held back (the phone and TV apps' web view allows it without a tap)
    if (this.context && this.context.state === 'suspended' && this.context.resume && now - (this.woken || 0) > 1) {
      this.woken = now;
      this.context.resume().catch(() => {});
    }
    if (!sounds.length || !this.buffer || !this.context || this.context.state !== 'running') return;
    for (const s of sounds) this.play(s);
  }

  /** The controllers are no longer drawn: the next look starts afresh. */
  forget() {
    this.rules.forget();
  }

  /**
   * Also hand what plays to `tap(pcm, rate)`: the phone and TV apps while live, for their stream's mix
   * (CT_LIVE_PRESSES), the stream hearing what is heard here. Pieces with sound in them, every 20 ms, interleaved
   * stereo 16 bit at the sound's rate, at their level; null stops it.
   */
  setTap(tap) {
    this.tap = tap || null;
    clearInterval(this.tapTimer);
    this.tapTimer = null;
    this.tapRing = null;
    if (this.tap) this.tapTimer = setInterval(() => this.tapFlush(), 20);
  }

  /** One sound into the tap's timeline (two seconds ahead at most), as it plays here. */
  tapRender(clip, s, at) {
    const rate = this.buffer.sampleRate;
    if (!this.tapRing || this.tapRate !== rate) {
      this.tapRate = rate;
      this.tapRing = new Float32Array(rate * 2 * 2);
      this.tapStart = this.context.currentTime;
      this.tapRead = 0;
    }
    const cap = this.tapRing.length / 2;
    const src = this.buffer.getChannelData(0);
    const from = clip[0] * rate;
    const n = Math.min(cap, Math.floor(clip[1] * rate / s.pitch));
    const start = Math.max(this.tapRead, Math.round((at - this.tapStart) * rate));
    const angle = (s.pan + 1) * Math.PI / 4;
    const level = s.gain * levelGain(this.volume);
    const gl = level * Math.cos(angle);
    const gr = level * Math.sin(angle);
    for (let j = 0; j < n; j++) {
      const p = from + j * s.pitch;
      const i = Math.floor(p);
      const f = p - i;
      const v = (src[i] || 0) * (1 - f) + (src[i + 1] || 0) * f;
      const k = ((start + j) % cap) * 2;
      this.tapRing[k] += v * gl;
      this.tapRing[k + 1] += v * gr;
    }
  }

  tapFlush() {
    if (!this.tap || !this.tapRing || !this.context) return;
    const rate = this.tapRate;
    const cap = this.tapRing.length / 2;
    const now = Math.floor((this.context.currentTime - this.tapStart) * rate);
    if (now - this.tapRead > cap) this.tapRead = now - cap;
    if (now <= this.tapRead) return;
    const n = now - this.tapRead;
    const out = new Int16Array(n * 2);
    let sound = false;
    for (let j = 0; j < n; j++) {
      const k = ((this.tapRead + j) % cap) * 2;
      for (let c = 0; c < 2; c++) {
        const v = this.tapRing[k + c];
        this.tapRing[k + c] = 0;
        if (v !== 0) sound = true;
        out[j * 2 + c] = Math.max(-32768, Math.min(32767, Math.round(v * 32767)));
      }
    }
    this.tapRead = now;
    if (sound) this.tap(out, rate);
  }

  play(s) {
    const set = this.bank.sets[SETS[s.set]] || {};
    const list = ((set[KINDS[s.kind]] || {})[s.edge === UP ? 'up' : 'down']) || [];
    const clip = this.bank.clips[list[s.pick]];
    if (!clip) return;
    const ctx = this.context;
    const at = ctx.currentTime + s.delay;
    const length = clip[1] / s.pitch;
    const { id, gone } = this.voices.admit(s.slot, at, length);
    for (const g of gone) this.fade(g, at);
    const source = ctx.createBufferSource();
    source.buffer = this.buffer;
    source.playbackRate.value = s.pitch;
    const gain = ctx.createGain();
    gain.gain.value = s.gain;
    let node = gain;
    if (ctx.createStereoPanner) {
      const pan = ctx.createStereoPanner();
      pan.pan.value = s.pan;
      gain.connect(pan);
      node = pan;
    }
    source.connect(gain);
    node.connect(this.master);
    source.start(at, clip[0], clip[1]);
    if (this.tap) this.tapRender(clip, s, at);
    this.nodes.set(id, { source, gain });
    source.onended = () => {
      this.nodes.delete(id);
      try { node.disconnect(); } catch (e) { /* gone already */ }
    };
  }

  /** A sound giving way: faded out in 4 ms. */
  fade(id, at) {
    const n = this.nodes.get(id);
    if (!n) return;
    try {
      n.gain.gain.setValueAtTime(n.gain.gain.value, at);
      n.gain.gain.linearRampToValueAtTime(0, at + 0.004);
      n.source.stop(at + 0.005);
    } catch (e) { /* ended already */ }
    this.nodes.delete(id);
  }
}

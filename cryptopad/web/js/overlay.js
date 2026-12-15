// The overlay for OBS: the controller in your look, fitted into the browser source.
//
// The address may choose for this one source (each scene can have its own):
//   ?shape=ds|ds4|xb|auto    the controller drawn (default: CryptoPad's setting)
//   ?look=colour:PS5 (nova pink) | colour:Xbox (blue) | skin:<id>   a free colour, or a skin of yours
//   ?skin=<name>             CryptoPad 0.2's skin names ("Xbox (blue)", "PS5 (black)")
//   ?hide=0|1                hide the controller while none is connected
//   ?margin=<px>             room around the controller
//   ?sound=0                 this source silent (the button sounds play in one source of a scene)
//
// The button sounds: the presses of the controller drawn here, heard in the stream (presssounds.js, as
// ControlTogether plays them), in time with the picture. On by default, how loud under Setup › Button sounds;
// OBS takes them into the stream with "Control audio via OBS".

import { Pad, fetchDrawing, listen, shapeFor } from './pad.js';
import { PressSounds } from './presssounds.js';

const params = new URLSearchParams(location.search);
const forced = { shape: params.get('shape'), look: params.get('look'), hide: params.get('hide') };
// CryptoPad 0.2's skin names are colours of their controller now: "Xbox (blue)" is the Xbox one in blue
const legacy = params.get('skin');
if (legacy && /^(PS4|PS5|Xbox)( \([a-z0-9 ]+\))?$/.test(legacy)) {
  forced.look = forced.look || 'colour:' + legacy;
  if (!forced.shape && !legacy.startsWith('PS5')) forced.shape = legacy.startsWith('PS4') ? 'ds4' : 'xb';
}
const margin = Math.max(0, Math.min(400, Number(params.get('margin')) || 12));
const silent = params.get('sound') === '0';

const stage = document.getElementById('stage');
let settings = { shape: '', look: 'colours', hideIdle: true, sound: { on: true, volume: 50 } };
let state = null;
let pad = null;
let shown = '';
let building = 0;
let kind = 0;        // the controller last held: kept while none is connected
let frame = 0;

// The controller kind each drawing sounds as (presssounds.js: 1 DualSense, 4 DualShock 4, 2 Xbox)
const SOUNDS_AS = { ds: 1, ds4: 4, xb: 2 };
const presses = new PressSounds();
window.cryptopadPresses = presses;  // for a look from the browser's console

function configureSound(sound) {
  settings.sound = sound || settings.sound;
  presses.configure({ on: !silent && !!(settings.sound && settings.sound.on), volume: settings.sound && settings.sound.volume });
}

/** Every state the overlay draws: its presses and releases heard. Nobody's presses are left out (-1), as on a stream. */
function hear(p) {
  if (!presses.on) return;
  if (!p || !p.connected) {
    presses.forget();  // put away: what it holds when it comes back makes no sound
    return;
  }
  presses.look({ 0: p }, [{ slot: 0, controller: SOUNDS_AS[chosenShape()] }], -1, () => 0);
}

function chosenShape() {
  const s = forced.shape && forced.shape !== 'auto' ? forced.shape : (forced.shape === 'auto' ? '' : settings.shape);
  return shapeFor(s, kind);
}

function look() {
  return forced.look || settings.look;
}

function fit() {
  if (pad) pad.fit(Math.max(1, innerWidth - 2 * margin), Math.max(1, innerHeight - 2 * margin));
}

async function build() {
  const shape = chosenShape();
  const want = shape + '|' + look();
  if (want === shown) return;
  const mine = ++building;
  let drawing;
  try {
    drawing = await fetchDrawing(shape, look());
  } catch (e) {
    return;
  }
  if (mine !== building) return;
  shown = want;
  const next = new Pad(drawing);
  next.update(state);
  stage.replaceChildren(next.el);
  pad = next;
  fit();
}

function idle() {
  const hide = forced.hide !== null ? forced.hide === '1' : settings.hideIdle;
  stage.classList.toggle('idle', !!hide && !(state && state.connected));
}

async function loadSettings() {
  try {
    const r = await fetch('/api/overlay', { cache: 'no-store' });
    const s = await r.json();
    settings = s;
    configureSound(s.sound);
    if (!state) state = s.pad;
    if (state && state.kind) kind = state.kind;
  } catch (e) {
    /* CryptoPad is starting; the events bring it */
  }
  shown = '';
  await build();
  idle();
}

addEventListener('resize', fit);
listen({
  pad(p) {
    state = p;
    if (p.kind && p.kind !== kind) {
      kind = p.kind;
      build();
    }
    hear(p);  // at once, the picture follows at the next frame
    if (!frame) {
      frame = requestAnimationFrame(() => {
        frame = 0;
        if (pad) pad.update(state);
      });
    }
    idle();
  },
  look() {
    loadSettings();
  },
  sound(s) {
    configureSound(s);
  },
});
loadSettings();

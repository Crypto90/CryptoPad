// The overlay for OBS: the controller in your look, fitted into the browser source.
//
// The address may choose for this one source (each scene can have its own):
//   ?shape=ds|ds4|xb|auto    the controller drawn (default: CryptoPad's setting)
//   ?look=colour:PS5 (nova pink) | skin:<id>   a free colour, or a skin of yours
//   ?skin=<name>             CryptoPad 0.2's skin names ("Xbox (blue)") or a colour's ("PS5 (black)")
//   ?hide=0|1                hide the controller while none is connected
//   ?margin=<px>             room around the controller

import { Pad, fetchDrawing, listen, shapeFor } from './pad.js';

const OLD = {
  'PS4': ['ds4', 'PS5 (black)'], 'PS4 (blue)': ['ds4', 'PS5 (cobalt blue)'], 'PS4 (dracula)': ['ds4', 'PS5 (galactic purple)'],
  'PS4 (red)': ['ds4', 'PS5 (cosmic red)'], 'PS4 (white)': ['ds4', 'PS5'], 'Xbox': ['xb', 'PS5 (black)'],
  'Xbox (blue)': ['xb', 'PS5 (cobalt blue)'], 'Xbox (dracula)': ['xb', 'PS5 (galactic purple)'], 'Xbox (white)': ['xb', 'PS5'],
};

const params = new URLSearchParams(location.search);
const forced = { shape: params.get('shape'), look: params.get('look'), hide: params.get('hide') };
const legacy = params.get('skin');
if (legacy) {
  if (OLD[legacy]) {
    forced.shape = forced.shape || OLD[legacy][0];
    forced.look = forced.look || 'colour:' + OLD[legacy][1];
  } else if (legacy.startsWith('PS5')) forced.look = forced.look || 'colour:' + legacy;
}
const margin = Math.max(0, Math.min(400, Number(params.get('margin')) || 12));

const stage = document.getElementById('stage');
let settings = { shape: '', look: 'colour:PS5', hideIdle: true };
let state = null;
let pad = null;
let shown = '';
let building = 0;

function chosenShape() {
  const s = forced.shape && forced.shape !== 'auto' ? forced.shape : (forced.shape === 'auto' ? '' : settings.shape);
  return shapeFor(s, state ? state.kind : 0);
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
    if (!state) state = s.pad;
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
    const kindChanged = !state || state.kind !== p.kind;
    state = p;
    if (pad) pad.update(p);
    if (kindChanged) build();
    idle();
  },
  look() {
    loadSettings();
  },
});
loadSettings();

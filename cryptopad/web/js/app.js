// CryptoPad's panel: your controller on the stage, the free colours, the skins, purchases, OBS.

import { Pad, SHAPE_NAMES, fetchDrawing, listen, shapeFor } from './pad.js';

const TOKEN = document.querySelector('meta[name="cryptopad-token"]').content;
const $ = (id) => document.getElementById(id);

const FAMILIES = [
  { key: 'look', title: 'From our looks', note: 'Each in the spirit of one of ControlTogether\'s stream looks, out on the same day as its look. A new one comes every Monday.' },
  { key: 'classic', title: 'Inspired by classics', note: 'Real controllers and colours of their time, never copied: our own names, no logos.' },
  { key: 'own', title: 'Our own', note: 'Materials no controller is made of.' },
];

let S = null;              // the state from /api/state
let padState = null;       // the controller's live state
let trying = '';           // a skin tried on (not yours), on the stage only
let weeklyShown = '';      // the new skin of the week shown in this panel already (the server keeps it for good)
let stagePad = null;
let stageKey = '';
let lastKind = 0;
let padFrame = 0;

// ------------------------------------------------------------------ small helpers

function h(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === 'class') node.className = v;
    else if (k === 'text') node.textContent = v;
    else if (k.startsWith('on')) node.addEventListener(k.slice(2), v);
    else if (k === 'style') Object.assign(node.style, v);
    else node.setAttribute(k, v === true ? '' : v);
  }
  for (const c of children.flat()) if (c !== null && c !== undefined && c !== false) node.append(c);
  return node;
}

async function api(path, body) {
  const r = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-CryptoPad': TOKEN },
    body: JSON.stringify(body || {}),
  });
  try {
    return await r.json();
  } catch (e) {
    return { ok: false, text: 'CryptoPad gave no answer (HTTP ' + r.status + ').' };
  }
}

let toastTimer = 0;
function toast(text) {
  const t = $('toast');
  t.textContent = text;
  t.hidden = false;
  t.classList.add('on');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    t.classList.remove('on');
    setTimeout(() => { t.hidden = true; }, 250);
  }, 2600);
}

async function copy(text) {
  try {
    await navigator.clipboard.writeText(text);
  } catch (e) {
    const area = h('textarea', { style: { position: 'fixed', opacity: '0' } });
    area.value = text;
    document.body.append(area);
    area.select();
    document.execCommand('copy');
    area.remove();
  }
  toast('Copied: ' + text);
}

function confirmBox({ kicker = '', title, text, yes = 'Yes', no = 'Not now', danger = false }) {
  const d = $('confirm');
  $('confirm-kicker').textContent = kicker;
  $('confirm-title').textContent = title;
  $('confirm-text').textContent = text;
  $('confirm-yes').textContent = yes;
  $('confirm-no').textContent = no;
  $('confirm-yes').classList.toggle('danger', danger);
  $('confirm-yes').classList.toggle('primary', !danger);
  return new Promise((resolve) => {
    d.addEventListener('close', () => resolve(d.returnValue === 'yes'), { once: true });
    d.showModal();
  });
}

function shapeNow() {
  return shapeFor(S ? S.shape : '', lastKind);
}

function skinById(id) {
  return S ? S.skins.find((s) => s.id === id) : null;
}

// ------------------------------------------------------------------ the stage

function fitStage() {
  if (!stagePad) return;
  const box = $('stage-pad');
  stagePad.fit(box.clientWidth - 48, box.clientHeight - 40);
}

async function drawStage() {
  if (!S) return;
  const shape = shapeNow();
  const look = trying ? 'skin:' + trying : S.look;
  // Everything the drawing depends on: a new colour of this controller, or a skin's file arriving, redraws it
  const skin = look.startsWith('skin:') ? skinById(look.slice(5)) : null;
  const colour = look === 'colours' ? S.colourNow[shape].folder : '';
  const key = [shape, look, colour, skin ? skin.version : '', skin ? skin.here : ''].join('|');
  if (key === stageKey) return;
  stageKey = key;
  const drawing = await fetchDrawing(shape, look, trying ? TOKEN : '');
  if (key !== stageKey) return;
  const pad = new Pad(drawing);
  pad.update(padState);
  $('stage-pad').replaceChildren(pad.el);
  stagePad = pad;
  fitStage();
}

function renderTrying() {
  const box = $('trying');
  const skin = trying ? skinById(trying) : null;
  box.hidden = !skin;
  $('stage').classList.toggle('is-trying', !!skin);
  if (!skin) return;
  $('trying-title').textContent = 'Trying on ' + skin.name;
  $('trying-text').textContent = 'Not yours yet: OBS keeps showing your own look.';
  const actions = [h('a', { class: 'button kofi', href: skin.kofiUrl, target: '_blank', rel: 'noopener', text: '3 € on Ko-fi' })];
  if (skin.lookKofiUrl) actions.push(h('a', { class: 'button', href: skin.lookKofiUrl, target: '_blank', rel: 'noopener', text: 'With its look 5 €' }));
  const credit = S.credits[0];
  if (credit) actions.push(h('button', { class: 'button primary', type: 'button', text: 'Choose with your code', onclick: () => chooseSkin(skin) }));
  actions.push(h('button', { class: 'button ghost', type: 'button', text: 'Back to mine', onclick: () => tryOn('') }));
  $('trying-actions').replaceChildren(...actions);
}

function tryOn(id) {
  trying = id;
  renderTrying();
  drawStage();
  renderSkins();
}

function renderNow() {
  const look = S.look;
  let title;
  let sub;
  let badge;
  if (look.startsWith('skin:')) {
    const skin = skinById(look.slice(5));
    title = skin ? skin.name : look.slice(5);
    sub = skin && skin.lookName ? 'Skin from the look ' + skin.lookName : 'Controller skin';
    badge = S.supporter.valid && !(skin && skin.bought) ? 'Supporter' : 'Yours';
  } else {
    const now = S.colourNow[shapeNow()];
    title = colourOf(now.folder).name;
    sub = now.follows ? 'Free colour, the nearest to your PS5 colour' : 'Free colour';
    badge = 'Free';
  }
  const shape = shapeNow();
  $('now').replaceChildren(
    h('div', { class: 'now-text' },
      h('span', { class: 'now-kicker', text: 'In OBS now' }),
      h('strong', { text: title }),
      h('span', { class: 'now-sub', text: sub + ' · on the ' + SHAPE_NAMES[shape] + ' controller' })),
    h('span', { class: 'pill ' + (badge === 'Free' ? 'pill-free' : 'pill-own'), text: badge }));
}

function renderShape() {
  for (const b of $('shape').querySelectorAll('button')) {
    const on = b.dataset.shape === S.shape;
    b.classList.toggle('on', on);
    b.setAttribute('aria-checked', on ? 'true' : 'false');
  }
  const held = padState && padState.connected ? SHAPE_NAMES[shapeFor('', padState.kind)] : '';
  $('shape-note').textContent = S.shape
    ? `Always the ${SHAPE_NAMES[S.shape]} controller, whatever you hold.`
    : held ? `Automatic: the controller you hold, now the ${held} one. Any other is drawn as a PS5 one.`
      : 'Automatic: the controller you hold. Any other is drawn as a PS5 one.';
}

// ------------------------------------------------------------------ header and status

function renderStatus() {
  const box = $('status');
  const p = padState || {};
  let text;
  let mode;
  if (S && S.demo) {
    text = 'Demo: the controller plays by itself';
    mode = 'demo';
  } else if (S && S.error) {
    text = S.error;
    mode = 'error';
  } else if (p.connected) {
    text = p.name || 'Controller';
    mode = 'on';
  } else {
    text = 'No controller connected';
    mode = 'off';
  }
  box.dataset.mode = mode;
  box.querySelector('.status-text').textContent = text;
}

// ------------------------------------------------------------------ free colours

const COLOUR_SECTIONS = [
  { shape: 'ds', title: 'PS5 controller', note: 'Fourteen colours of the PS5 controller.' },
  { shape: 'ds4', title: 'PS4 controller', note: 'Fifteen colours of the PS4 controller.' },
  { shape: 'xb', title: 'Xbox controller', note: 'Seventeen colours of the Xbox controller, the Elite among them.' },
];

function colourOf(folder) {
  for (const list of Object.values(S.palette)) {
    const c = list.find((x) => x.folder === folder);
    if (c) return c;
  }
  return { folder, name: folder };
}

function colourCard(shape, colour) {
  const now = S.colourNow[shape];
  const inUse = S.look === 'colours' && now.folder === colour.folder;
  const pad = new Pad({ kind: 'colour', shape, folder: colour.folder });
  const pic = h('div', { class: 'card-pic' }, pad.el);
  requestAnimationFrame(() => pad.fit(pic.clientWidth - 16, pic.clientHeight - 12));
  const tag = inUse ? (now.follows ? 'In use · nearest' : 'In use') : 'Use · free';
  return h('button', {
    class: 'pick' + (inUse ? ' in-use' : ''), type: 'button', 'aria-pressed': inUse ? 'true' : 'false',
    title: `${SHAPE_NAMES[shape]} controller: ${colour.name}`,
    onclick: () => pickColour(shape, colour.folder),
  }, pic, h('div', { class: 'card-foot column' },
    h('span', { class: 'card-name', text: colour.name }),
    h('span', { class: 'card-tag', text: tag })));
}

function renderColours() {
  const shapeHere = shapeNow();
  const ordered = [...COLOUR_SECTIONS].sort((a, b) => (b.shape === shapeHere) - (a.shape === shapeHere));
  const sections = ordered.map((sec) => {
    const now = S.colourNow[sec.shape];
    let note = sec.note;
    let follow = null;
    if (sec.shape !== 'ds') {
      if (now.follows) note += ` Until you pick one, it is the one nearest to your PS5 colour: now ${colourOf(now.folder).name}.`;
      else {
        note += ' Your own pick.';
        follow = h('button', { class: 'link-small as-link', type: 'button', text: 'Follow my PS5 colour instead',
          onclick: () => pickColour(sec.shape, '') });
      }
    }
    return h('section', { class: 'family colour-family' + (sec.shape === shapeHere ? ' here' : '') },
      h('div', { class: 'section-head' },
        h('h2', {}, sec.title, sec.shape === shapeHere ? h('span', { class: 'count', text: 'drawn now' }) : null),
        h('p', {}, note, follow ? ' ' : '', follow)),
      h('div', { class: 'grid colours' }, S.palette[sec.shape].map((c) => colourCard(sec.shape, c))));
  });
  $('colours').replaceChildren(...sections);
}

async function pickColour(shape, folder) {
  if (trying) {
    trying = '';
    renderTrying();
  }
  const r = await api('/api/settings', { colour: { shape, folder } });
  if (r.ok === false) toast(r.text);
}

// ------------------------------------------------------------------ skins

function teaserCard(n) {
  return h('div', { class: 'pick teaser', 'aria-label': `A skin with next week's look, ${n.date}. A hint: ${n.hint}` },
    h('div', { class: 'card-pic' },
      h('div', { class: 'tease', style: { backgroundImage: `url("${n.tease}")` } }),
      h('span', { class: 'ribbon', text: 'Coming ' + n.weekday }),
      h('span', { class: 'question', text: '?' })),
    h('div', { class: 'card-foot column' },
      h('span', { class: 'card-name', text: 'With next week\'s look' }),
      h('span', { class: 'hint', text: n.hint }),
      h('span', { class: 'card-tag', text: n.date + ' · ' + (S.supporter.valid ? 'yours ' + n.when : n.when) })));
}

function skinCard(skin, shape) {
  const look = 'skin:' + skin.id;
  const inUse = S.look === look;
  const credit = S.credits[0];
  const pic = h('div', { class: 'card-pic' });
  if (skin.here) {
    pic.append(h('img', { src: `/sprite/${encodeURIComponent(skin.id)}/${skin.version}/${shape}/rest.svg`, alt: '', loading: 'lazy', decoding: 'async' }));
  } else pic.append(h('span', { class: 'fetching', text: 'Fetching…' }));
  if (skin.new) pic.append(h('span', { class: 'ribbon new', text: 'New' }));
  if (trying === skin.id) pic.append(h('span', { class: 'ribbon trying', text: 'On the stage' }));
  let actions;
  if (skin.owned) {
    actions = h('button', { class: 'button small' + (inUse ? ' on' : ' primary'), type: 'button', disabled: inUse || !skin.here,
      text: inUse ? 'In use' : 'Use', onclick: (e) => { e.stopPropagation(); useLook(look); } });
  } else if (credit) {
    actions = h('button', { class: 'button small primary', type: 'button', text: 'Choose with your code',
      onclick: (e) => { e.stopPropagation(); chooseSkin(skin); } });
  } else {
    actions = h('span', { class: 'buy' },
      h('a', { class: 'button small kofi', href: skin.kofiUrl, target: '_blank', rel: 'noopener', text: '3 € on Ko-fi', onclick: (e) => e.stopPropagation() }),
      skin.lookKofiUrl ? h('a', { class: 'link-small', href: skin.lookKofiUrl, target: '_blank', rel: 'noopener', text: 'with its look 5 €',
        title: `The look ${skin.lookName} and this skin together for 5 €: the look's item on Ko-fi, "With its controller skin".`,
        onclick: (e) => e.stopPropagation() }) : null);
  }
  const sub = skin.family === 'look' && skin.lookName ? 'From ' + skin.lookName : (skin.about || '');
  return h('div', {
    class: 'pick skin' + (inUse ? ' in-use' : '') + (skin.owned ? ' owned' : ''),
    tabindex: '0', role: 'button', title: skin.about || skin.name,
    'aria-label': skin.name + (skin.owned ? (inUse ? ', in use' : ', yours') : ', try it on'),
    onclick: () => (skin.owned ? useLook(look) : tryOn(trying === skin.id ? '' : skin.id)),
    onkeydown: (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); e.currentTarget.click(); } },
  }, pic, h('div', { class: 'card-foot column' },
    h('div', { class: 'card-line' }, h('span', { class: 'card-name', text: skin.name }),
      skin.owned ? h('span', { class: 'pill pill-own small', text: skin.bought ? 'Yours' : 'Supporter' }) : null),
    h('span', { class: 'card-sub', text: sub }),
    actions));
}

function renderOffer() {
  const box = $('offer');
  if (S.supporter.valid) {
    box.replaceChildren(h('div', { class: 'offer-text' },
      h('h2', { text: 'Every skin is yours' }),
      h('p', { text: `Thank you for supporting the project! Your key runs until ${S.supporter.until}: every skin, also each new Monday's, is yours in CryptoPad and in ControlTogether.` })));
    box.classList.add('supporter');
    return;
  }
  box.classList.remove('supporter');
  box.replaceChildren(
    h('div', { class: 'offer-text' },
      h('h2', { text: 'Controller skins' }),
      h('p', { text: 'Every skin covers the PS5, the PS4 and the Xbox controller. 3 € each on Ko-fi and yours for good, any four of your choice 9 €, or every one while you\'re a supporter. Bought one for ControlTogether? The same code works here.' })),
    h('div', { class: 'offer-actions' },
      h('button', { class: 'button primary', type: 'button', text: 'Redeem a code', onclick: () => showTab('purchases', 'code') }),
      h('a', { class: 'button', href: S.links.anyFour, target: '_blank', rel: 'noopener', text: 'Any 4 for 9 €' }),
      h('a', { class: 'button ghost', href: S.links.support, target: '_blank', rel: 'noopener', text: 'Become a supporter' })));
}

function renderCredits() {
  $('credits').replaceChildren(...S.credits.map((c) => h('div', { class: 'credit' },
    h('strong', { text: c.left === 1 ? 'One skin to choose' : c.left + ' skins to choose' }),
    h('span', { text: `From your code ending in ${c.code}. Pick any skin below that is not yours yet: try it on first, then "Choose with your code". A choice is for good, in both apps.` }))));
}

function renderSkins() {
  if (!S) return;
  const shape = shapeNow();
  const blocks = [];
  for (const fam of FAMILIES) {
    const list = S.skins.filter((s) => s.family === fam.key);
    const cards = list.map((s) => skinCard(s, shape));
    if (fam.key === 'look' && S.next) cards.unshift(teaserCard(S.next));
    if (!cards.length) continue;
    const owned = list.filter((s) => s.owned).length;
    blocks.push(h('section', { class: 'family' },
      h('div', { class: 'section-head' },
        h('h2', {}, fam.title, h('span', { class: 'count', text: S.supporter.valid ? `${list.length}, all yours` : `${owned} of ${list.length} yours` })),
        h('p', { text: fam.note })),
      h('div', { class: 'grid skins' }, cards)));
  }
  if (!blocks.length) {
    blocks.push(h('div', { class: 'empty' },
      h('h2', { text: S.fetching ? 'Fetching the skins…' : 'No skins here yet' }),
      h('p', { text: S.fetching ? 'They come from ControlTogether\'s server, once, and then work offline too.' : 'CryptoPad fetches them from ControlTogether\'s server when it can reach it.' })));
  }
  $('skins').replaceChildren(...blocks);
  const p = $('skins-problem');
  p.hidden = !S.problem;
  p.replaceChildren(S.problem ? S.problem + ' ' : '', S.problem ? h('button', { class: 'button small', type: 'button', text: 'Try again', onclick: () => api('/api/refresh') }) : '');
  const fresh = S.skins.filter((s) => s.new).length;
  $('skins-badge').hidden = !fresh;
  $('skins-badge').textContent = fresh ? fresh + ' new' : '';
}

async function useLook(look) {
  if (trying) {
    trying = '';
    renderTrying();
  }
  const r = await api('/api/settings', { look });
  if (r.ok === false) toast(r.text);
}

async function chooseSkin(skin) {
  const credit = S.credits[0];
  if (!credit) return;
  const yes = await confirmBox({
    kicker: 'Skins to choose', title: `Choose ${skin.name}?`, yes: 'Choose it',
    text: `It takes one of the skins to choose of your code ending in ${credit.code}, and becomes yours for good, on all the computers of that code, in ControlTogether too. This can't be changed.`,
  });
  if (!yes) return;
  const r = await api('/api/choose', { code: credit.code, skin: skin.id });
  toast(r.text);
  if (r.ok) {
    trying = '';
    renderTrying();
    await api('/api/settings', { look: 'skin:' + skin.id });
  }
}

// ------------------------------------------------------------------ purchases

function renderPurchases() {
  const k = S.supporter;
  const res = $('key-result');
  if (!res.dataset.fresh) {
    res.textContent = k.state === 'none' ? 'No supporter key on this computer.' : k.text + (S.supporterFromCode && k.valid ? ' It renews by itself while your membership runs.' : '');
    res.className = 'result ' + (k.valid ? 'good' : k.state === 'none' ? '' : 'bad');
  }
  $('key').placeholder = k.state === 'none' ? 'psrpt-s1.…' : 'A key is saved · paste another to replace it';
  $('support-link').href = S.links.support;
  $('codes-here').textContent = S.codes.length ? 'Codes on this computer: ' + S.codes.map((c) => '…' + c).join(', ') : '';
  for (const b of document.querySelectorAll('.form-card button[type="submit"], #release')) b.disabled = !!S.busy;
}

function bindForm(formId, path, fields, resultId, after) {
  $(formId).addEventListener('submit', async (e) => {
    e.preventDefault();
    const body = {};
    for (const [name, id] of Object.entries(fields)) body[name] = $(id).value;
    const out = $(resultId);
    out.textContent = 'One moment…';
    out.className = 'result';
    const r = await api(path, body);
    out.textContent = r.text || (r.ok ? 'Done.' : 'That did not work.');
    out.className = 'result ' + (r.ok ? 'good' : 'bad');
    out.dataset.fresh = '1';
    setTimeout(() => { delete out.dataset.fresh; }, 15000);
    if (after) after(r);
  });
}

// ------------------------------------------------------------------ playing on the console

const TARGET_NAMES = { ps5: 'PS5', ps4: 'PS4' };
const LINK_HOW = {
  ps5: 'On the PS5, open Settings › System › Remote Play › Link Device, and enter the 8 digits it shows here.',
  ps4: 'On the PS4, open Settings › Remote Play Connection Settings › Add Device, and enter the 8 digits it shows here.',
};
const GC_KINDS = { steamdeck: 'Steam Deck', steammachine: 'Steam Machine', tower: 'Tower PC', minipc: 'Mini PC',
  laptop: 'Laptop', macmini: 'Mac mini', macbook: 'MacBook', imac: 'iMac', macstudio: 'Mac Studio', pc: 'PC' };
const GC_MARKS = { steamdeck: 'DECK', steammachine: 'STEAM', tower: 'PC', minipc: 'MINI', laptop: 'PC', macmini: 'MAC',
  macbook: 'MAC', imac: 'MAC', macstudio: 'MAC', pc: 'PC' };
const SYSTEMS = { linux: 'Linux', windows: 'Windows', macos: 'macOS' };
// A Steam Deck or Steam Machine says "linux": that is SteamOS
const systemName = (c) => (c.system === 'linux' && /^steam/.test(c.kind) ? 'SteamOS' : SYSTEMS[c.system] || titled(c.system));
const titled = (w) => (w ? w.charAt(0).toUpperCase() + w.slice(1) : '');
let linking = null;        // the console whose PIN is asked
let psnAgain = false;      // signing in with another account
let endedSeen = '';        // the end of playing you put away
let pairSeen = '';         // the pairing result already shown

function gcRow(c) {
  const C = S.console;
  const idle = C.status === 'idle' && !C.busy;
  const here = C.playing === c.key && C.status !== 'idle';
  const kind = GC_KINDS[c.kind] || titled(c.kind) || 'Game computer';
  const system = systemName(c);
  const stateText = { ready: c.game ? `Ready · ${c.game}` : 'Ready', busy: `Busy: ${c.busyWith || 'another app'} plays there`,
    app_only: 'Only the ControlTogether app is open: set it up as a game computer there first',
    unseen: 'Not seen just now' }[c.state] || 'Not ready to play: update CryptoPad, or try again later';
  const playable = ['ready', 'busy', 'unseen'].includes(c.state);
  const actions = [];
  if (!c.linked) {
    actions.push(h('button', {
      class: 'button small primary', type: 'button', text: 'Pair', disabled: !idle || c.state === 'unseen' || !playable,
      title: 'Pair it once: it shows a PIN on its own screen', onclick: () => consoleAct('pair', { key: c.key }, `Asking ${c.name} to show a PIN…`),
    }));
  } else {
    if (c.state === 'unseen' && c.canWake) {
      actions.push(h('button', { class: 'button small', type: 'button', text: 'Wake', disabled: !idle,
        title: 'Wake it over the network (Wake-on-LAN)', onclick: () => consoleAct('wake', { key: c.key }, `Waking ${c.name}…`) }));
    }
    actions.push(h('button', { class: 'button small primary', type: 'button', text: here ? 'Playing' : 'Play', disabled: !idle || !playable,
      title: c.state === 'busy' ? 'Another app plays there: you can take over' : 'Your controller plays on it',
      onclick: () => consoleAct('play', { key: c.key }) }));
    if (!here) actions.push(h('button', { class: 'link-small as-link', type: 'button', text: 'Forget', onclick: () => forgetConsole(c) }));
  }
  return h('div', { class: 'console-row' + (here ? ' here' : '') + (playable ? '' : ' off-row') },
    h('span', { class: 'console-mark gc', text: GC_MARKS[c.kind] || 'PC' }),
    h('div', { class: 'console-info' },
      h('strong', { text: c.name }),
      h('span', { class: 'console-kind', text: [kind, system].filter(Boolean).join(' · ') }),
      h('span', {}, h('span', { class: 'console-state ' + c.state, text: stateText }),
        c.host ? ' · ' + c.host : '', c.linked ? ' · paired' : '')),
    h('div', { class: 'console-actions' }, actions));
}

function renderPairing(C) {
  const p = C.pairing;
  $('gc-pair-card').hidden = !p;
  if (p) {
    $('gc-pair-title').textContent = `Pair with ${p.name}`;
    const where = p.onScreen === false
      ? `${p.name} has no screen to show it on: run controltogether-host pair in a terminal there, and enter the PIN it shows.`
      : `Enter the 8-digit PIN shown on ${p.name}'s screen.`;
    $('gc-pair-text').textContent = { asking: p.wrong ? 'That PIN was not right. Asking again…' : `Asking ${p.name} to show a PIN on its screen…`,
      pin: (p.wrong ? 'That PIN was not right: the same one stays up for a few tries. ' : '') + where
        + (p.seconds ? ` It works for ${Math.round(p.seconds / 60)} minutes.` : ''),
      checking: 'Checking the PIN…' }[p.stage] || '';
    const asked = p.stage === 'pin';
    $('gc-pair-pin').disabled = !asked;
    $('gc-pair-send').disabled = !asked;
    if (asked && document.activeElement !== $('gc-pair-pin') && !$('gc-pair-pin').value) $('gc-pair-pin').focus();
  } else $('gc-pair-pin').value = '';
  const result = C.pairResult ? JSON.stringify(C.pairResult) : '';
  if (result && result !== pairSeen) {
    pairSeen = result;
    $('console-result').textContent = C.pairResult.text;
    $('console-result').className = 'result ' + (C.pairResult.ok ? 'good' : 'bad');
  }
}

function consoleRow(c) {
  if (c.target === 'gc') return gcRow(c);
  const C = S.console;
  const idle = C.status === 'idle' && !C.busy;
  const here = C.playing === c.key && C.status !== 'idle';
  const stateText = { ready: 'Ready', standby: 'In rest mode', unknown: 'Found', unseen: 'Not seen just now' }[c.state] || c.state;
  const actions = [];
  if (!c.linked) {
    actions.push(h('button', {
      class: 'button small primary', type: 'button', text: 'Link', disabled: !C.account || !idle || c.state === 'unseen',
      title: C.account ? 'Link it once: the console shows a PIN' : 'Link your PlayStation account first',
      onclick: () => openLink(c),
    }));
  } else {
    if (c.state === 'standby') {
      actions.push(h('button', { class: 'button small', type: 'button', text: 'Wake', disabled: !idle,
        title: 'Wake it from rest mode', onclick: () => consoleAct('wake', { key: c.key }, `Waking ${c.name}…`) }));
    }
    actions.push(h('button', { class: 'button small primary', type: 'button', text: here ? 'Playing' : 'Play', disabled: !idle,
      title: c.state === 'standby' ? 'Wake it and play' : 'Your controller plays on it', onclick: () => consoleAct('play', { key: c.key }) }));
    if (!here) actions.push(h('button', { class: 'link-small as-link', type: 'button', text: 'Forget', onclick: () => forgetConsole(c) }));
  }
  return h('div', { class: 'console-row' + (here ? ' here' : '') },
    h('span', { class: 'console-mark ' + c.target, text: TARGET_NAMES[c.target] || 'PS' }),
    h('div', { class: 'console-info' },
      h('strong', { text: c.name }),
      h('span', {}, h('span', { class: 'console-state ' + c.state, text: stateText }),
        c.host ? ' · ' + c.host : '', c.linked ? ' · linked' : '')),
    h('div', { class: 'console-actions' }, actions));
}

function renderConsoleNow(C) {
  const now = $('console-now');
  const gc = (C.consoles.find((c) => c.key === C.playing) || {}).target === 'gc';
  const name = C.playingName || (gc ? 'the game computer' : 'the console');
  if (C.status !== 'idle' && C.busyWith) {
    now.className = 'console-now ended';
    now.replaceChildren(
      h('div', { class: 'console-now-text' }, h('h3', { text: `${name} is busy` }),
        h('p', { text: `${C.busyWith} plays there. Take over, and their session ends; or leave it to them.` })),
      h('div', { class: 'console-now-actions' },
        h('button', { class: 'button primary', type: 'button', text: 'Take over', onclick: () => consoleAct('take-over') }),
        h('button', { class: 'button', type: 'button', text: 'Leave it', onclick: () => consoleAct('stop') })));
    now.hidden = false;
  } else if (C.status !== 'idle') {
    const playing = C.status === 'playing';
    const noPads = playing && C.pads && C.pads.count === 0;
    const waiting = { choice: `Somebody at ${name} has to choose on its screen what to share (up to 3 minutes): walk over and choose.`,
      mode_switch: `${name} switches between Game Mode and Desktop Mode.`, picture: `${name} starts.` }[C.waitingFor];
    now.className = 'console-now' + (noPads ? ' ended' : playing ? ' live' : ' waiting');
    now.replaceChildren(
      h('div', { class: 'console-now-text' },
        h('h3', {}, playing ? h('span', { class: 'live-dot' }) : h('span', { class: 'spinner' }),
          playing ? `Playing on ${name}${C.game ? ' · ' + C.game : ''}` : C.status === 'waking' ? `Waking ${name}…` : `Connecting to ${name}…`),
        h('p', { text: noPads ? `It runs, but ${name} could not plug in a controller: ${C.pads.problem || 'no game there sees one'}.`
          : playing ? `Your controller plays on ${gc ? 'it' : 'the console'}, and OBS keeps showing it.`
          : C.pinWanted ? 'The console waits for your passcode, below.'
          : waiting || (C.status === 'waking' ? (gc ? 'A sleeping computer takes up to a minute and a half.' : 'A console in rest mode takes 10 to 30 seconds.')
            : 'This takes a few seconds.') })),
      h('div', { class: 'console-now-actions' },
        playing && !gc ? h('button', { class: 'button', type: 'button', text: 'Rest mode', title: 'Put the console into rest mode, and stop',
          onclick: () => consoleAct('rest') }) : null,
        h('button', { class: 'button' + (playing ? ' danger' : ''), type: 'button', text: playing ? 'Stop playing' : 'Cancel',
          onclick: () => consoleAct('stop') })));
    now.hidden = false;
  } else if (C.ended && C.ended !== endedSeen) {
    now.className = 'console-now ended';
    now.replaceChildren(
      h('div', { class: 'console-now-text' }, h('h3', { text: 'Not playing' }), h('p', { text: C.ended })),
      h('button', { class: 'button', type: 'button', text: 'OK', onclick: () => { endedSeen = C.ended; renderConsole(); } }));
    now.hidden = false;
  } else now.hidden = true;
}

function renderConsole() {
  const C = S.console;
  $('console-badge').hidden = !C || C.status !== 'playing';
  if (!C) return;
  $('console-missing').hidden = C.helper;
  if (C.helperState === 'unusable') {
    $('console-missing-title').textContent = 'Remote Play does not work here';
    $('console-missing-text').textContent = C.helperText;
  }
  $('console-passcode-card').hidden = !C.pinWanted;
  $('console-passcode-text').textContent = C.pinIncorrect
    ? 'That passcode was not right. Enter the one you use to sign in on the console.'
    : 'The user signed in on the console has a passcode. Enter it here, as you would on the console.';
  const note = { darwin: 'The first time, macOS asks whether CryptoPad may find devices on your local network: allow it.',
    win32: 'The first time, Windows may ask about its firewall for controltogether-pad: allow private networks.' }[C.system];
  $('console-system-note').hidden = !note;
  $('console-system-note').textContent = note || '';
  $('psn-card').classList.toggle('off', !C.helper);
  $('consoles-card').classList.toggle('off', !C.helper);
  renderConsoleNow(C);
  renderPairing(C);
  // The account
  $('psn-login').href = C.loginUrl;
  $('psn-done').hidden = !C.account || psnAgain;
  $('psn-steps').hidden = C.account && !psnAgain;
  $('psn-text').textContent = C.account && !psnAgain
    ? 'Linked: PlayStations can be linked to it. Kept on this computer only.'
    : 'For PlayStations only, once: sign in on PlayStation\'s page, then paste the address the page ends on. Game computers don\'t need it.';
  // The consoles
  const idle = C.status === 'idle' && !C.busy;
  $('console-find').disabled = !C.helper || !idle;
  $('console-find').textContent = C.busy.startsWith('looking') ? 'Looking…' : 'Find on this network';
  const rows = C.consoles.map(consoleRow);
  $('console-list').replaceChildren(...(rows.length ? rows
    : [h('p', { class: 'fine', text: 'Nothing yet. Turn the console on (or put it in rest mode), or start the game computer, then find it here.' })]));
  // Linking
  if (linking && !C.consoles.some((c) => c.key === linking.key && !c.linked)) linking = null;
  $('console-link-card').hidden = !linking;
  if (linking) {
    $('console-link-title').textContent = `Link ${linking.name}`;
    $('console-link-text').textContent = LINK_HOW[linking.target] || LINK_HOW.ps5;
  }
  const about = $('console-about');
  about.replaceChildren(`The connection comes from controltogether-pad${C.helperVersion ? ' ' + C.helperVersion : ''}, a separate program from ControlTogether (AGPL-3.0) that CryptoPad starts. `,
    h('a', { href: C.source, target: '_blank', rel: 'noopener', text: 'Its source' }), '.');
}

async function consoleAct(action, body, waiting) {
  const out = $('console-result');
  const quiet = ['stop', 'play', 'rest', 'take-over'].includes(action);  // their news shows in the card above
  if (!quiet) {
    out.textContent = waiting || 'One moment…';
    out.className = 'result';
  }
  const r = await api('/api/console/' + action, body);
  if (quiet) {
    if (r.text && !r.ok) toast(r.text);
    return r;
  }
  out.textContent = r.text || (r.ok ? 'Done.' : 'That did not work.');
  out.className = 'result ' + (r.ok ? 'good' : 'bad');
  return r;
}

function openLink(c) {
  linking = { key: c.key, name: c.name, target: c.target };
  $('console-pin').value = '';
  $('console-link-result').textContent = '';
  renderConsole();
  $('console-link-card').scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  $('console-pin').focus();
}

async function forgetConsole(c) {
  const gc = c.target === 'gc';
  const yes = await confirmBox({
    kicker: 'Play on the console', title: `Forget ${c.name}?`, danger: true, yes: 'Forget it',
    text: gc ? `Its pairing leaves this computer. To play on it again, pair it again with a new PIN from its screen. ${c.name} lists this computer until you remove it there.`
      : 'Its keys leave this computer. To play on it again, link it again with a new PIN from the console.',
  });
  if (yes) consoleAct('forget', { key: c.key });
}

// ------------------------------------------------------------------ OBS

function renderObs() {
  $('top-url').textContent = S.urls.local;
  $('url-local').textContent = S.urls.local;
  $('lan-card').hidden = !S.urls.lan;
  if (S.urls.lan) $('url-lan').textContent = S.urls.lan;
  $('hide-idle').checked = S.hideIdle;
  $('demo').checked = S.demo;
  const devices = (S.pad && S.pad.devices) || [];
  $('devices-card').hidden = devices.length < 2;
  if (devices.length > 1) {
    const sel = $('device');
    sel.replaceChildren(...devices.map((d) => h('option', { value: String(d.id), text: d.name, selected: d.id === S.pad.device })));
  }
}

// ------------------------------------------------------------------ updates

function renderUpdate() {
  const u = S.update;
  const bar = $('update-bar');
  if (!u) {
    bar.hidden = true;
    $('updates-card').hidden = true;
    return;
  }
  const r = u.release;
  bar.hidden = !r && u.phase !== 'failed';
  bar.classList.toggle('failed', u.phase === 'failed');
  const prog = $('update-progress');
  prog.hidden = !(u.phase === 'downloading' || u.phase === 'installing');
  prog.firstElementChild.style.width = Math.round((u.progress || 0) * 100) + '%';
  const actions = [];
  if (r) {
    $('update-title').textContent = `CryptoPad ${r.version} is out`;
    let sub = `You have ${u.current}.`;
    if (u.phase === 'downloading') sub = `Downloading ${Math.round((u.progress || 0) * 100)}%…`;
    else if (u.phase === 'installing') sub = 'Putting it in place…';
    else if (u.phase === 'restarting') sub = 'Starting the new version…';
    else if (u.phase === 'failed') sub = u.problem;
    else if (!u.oneClick) sub += ' ' + u.whyNot;
    else sub += ' One click updates it and starts it again; OBS reconnects by itself.';
    $('update-sub').textContent = sub;
    if (r.notes) actions.push(h('button', { class: 'button ghost small', type: 'button', text: "What's new", onclick: () => showNotes(r) }));
    const busy = ['downloading', 'installing', 'restarting'].includes(u.phase);
    if (u.oneClick && r.download) {
      actions.push(h('button', { class: 'button primary small', type: 'button', disabled: busy, text: u.phase === 'failed' ? 'Try again' : 'Update now', onclick: installUpdate }));
    } else actions.push(h('a', { class: 'button primary small', href: r.url, target: '_blank', rel: 'noopener', text: 'Download' }));
  }
  $('update-actions').replaceChildren(...actions);
  $('update-auto').checked = u.auto;
  let text = `This is CryptoPad ${u.current}. `;
  if (u.checking) text += 'Looking for a new version…';
  else if (u.problem && u.phase !== 'failed') text += u.problem;
  else if (r) text += `Version ${r.version} is out: see the bar at the top.`;
  else if (u.checked) text += 'It is the newest version.';
  else text += u.auto ? 'It looks for new versions on GitHub every few hours.' : 'It looks for new versions only when you ask.';
  $('updates-text').textContent = text;
}

function showNotes(r) {
  $('notes-title').textContent = 'CryptoPad ' + r.version;
  $('notes').textContent = r.notes;
  $('notes-dialog').showModal();
}

async function installUpdate() {
  const r = await api('/api/update/install');
  if (!r.ok) toast(r.text);
}

// ------------------------------------------------------------------ tabs

function showTab(name, focus) {
  for (const b of document.querySelectorAll('.tabs button')) {
    const on = b.dataset.tab === name;
    b.classList.toggle('on', on);
    b.setAttribute('aria-selected', on ? 'true' : 'false');
  }
  for (const p of document.querySelectorAll('.panel')) p.hidden = p.dataset.panel !== name;
  if (focus) $(focus).focus();
  localStorage.setItem('cryptopad-tab', name);
}

// ------------------------------------------------------------------ the log

function addLog(line) {
  const row = h('div', { class: 'log-line ' + line.level }, h('time', { text: line.time }), h('span', { text: line.text }));
  const log = $('log');
  log.append(row);
  while (log.childNodes.length > 200) log.firstChild.remove();
  log.scrollTop = log.scrollHeight;
  $('activity-last').textContent = line.text;
  $('activity-toggle').dataset.level = line.level;
}

// ------------------------------------------------------------------ everything

async function load() {
  const r = await fetch('/api/state', { cache: 'no-store' });
  S = await r.json();
  if (trying && !skinById(trying)) trying = '';
  if (S.pad && S.pad.kind) lastKind = S.pad.kind;
  $('version').textContent = 'Version ' + S.version + ' · controller overlay for OBS';
  renderStatus();
  renderShape();
  renderNow();
  renderColours();
  renderOffer();
  renderCredits();
  renderSkins();
  renderPurchases();
  renderObs();
  renderConsole();
  renderTrying();
  renderUpdate();
  await drawStage();
  showWeekly();
}

/**
 * This week's new skin, once per skin (S.seenSkins): drawn big, with Try it on (or Use it when it is yours).
 * A look's skin is out on its look's day, so the list never has it before (the next one is only teased).
 */
function showWeekly() {
  if (weeklyShown || document.querySelector('dialog[open]')) return;
  const seen = new Set(S.seenSkins || []);
  const skin = (S.skins || []).filter((s) => s.new && s.here && !seen.has(s.id))
    .sort((a, b) => String(b.lookFrom || '').localeCompare(String(a.lookFrom || '')))[0];
  if (!skin) return;
  weeklyShown = skin.id;
  const supporter = !!(S.supporter && S.supporter.valid);
  $('weekly-title').textContent = skin.name;
  $('weekly-pic').replaceChildren(h('img', {
    src: `/sprite/${encodeURIComponent(skin.id)}/${skin.version}/${shapeNow()}/rest.svg`, alt: skin.name }));
  const from = skin.family === 'look' && skin.lookName
    ? `In the spirit of ${skin.lookName}, this week's new stream look in ControlTogether. ` : '';
  $('weekly-text').textContent = from + (skin.owned
    ? (supporter ? 'Included for you as a supporter.' : 'It is yours.')
    : 'Try it on here: OBS keeps your own look. 3 € on Ko-fi, or included for supporters.');
  $('weekly-yes').textContent = skin.owned ? 'Use it' : 'Try it on';
  const d = $('weekly-dialog');
  d.addEventListener('close', () => {
    api('/api/settings', { seenSkin: skin.id });
    if (d.returnValue !== 'yes') return;
    showTab('skins');
    if (skin.owned) useLook('skin:' + skin.id);
    else tryOn(skin.id);
  }, { once: true });
  d.showModal();
}

let loadTimer = 0;
function reload() {
  clearTimeout(loadTimer);
  loadTimer = setTimeout(load, 120);
}

function wire() {
  for (const b of document.querySelectorAll('.tabs button')) b.addEventListener('click', () => showTab(b.dataset.tab));
  for (const b of $('shape').querySelectorAll('button')) {
    b.addEventListener('click', () => api('/api/settings', { shape: b.dataset.shape }));
  }
  $('demo').addEventListener('change', (e) => api('/api/settings', { demo: e.target.checked }));
  $('hide-idle').addEventListener('change', (e) => api('/api/settings', { hideIdle: e.target.checked }));
  $('device').addEventListener('change', (e) => api('/api/settings', { device: Number(e.target.value) }));
  $('copy-top').addEventListener('click', () => copy(S.urls.local));
  for (const b of document.querySelectorAll('[data-copy]')) b.addEventListener('click', () => copy($(b.dataset.copy).textContent));
  $('activity-toggle').addEventListener('click', () => {
    const log = $('log');
    log.hidden = !log.hidden;
    $('activity-toggle').setAttribute('aria-expanded', log.hidden ? 'false' : 'true');
    log.scrollTop = log.scrollHeight;
  });
  bindForm('key-form', '/api/supporter', { key: 'key' }, 'key-result', (r) => { if (r.ok) $('key').value = ''; });
  bindForm('redeem-form', '/api/redeem', { code: 'code' }, 'redeem-result', (r) => {
    if (r.ok) $('code').value = '';
    if (r.code === 'full') {
      $('move-card').open = true;
      $('move-code').value = $('code').value;
    }
  });
  bindForm('lost-form', '/api/lost', { email: 'lost-email' }, 'lost-result');
  bindForm('move-form', '/api/move', { code: 'move-code', email: 'move-email' }, 'move-result');
  bindForm('move-confirm-form', '/api/move_confirm', { code: 'move-code', number: 'move-number' }, 'move-result');
  $('release').addEventListener('click', async () => {
    const yes = await confirmBox({
      kicker: 'Supporter & purchases', title: 'Remove this computer from your purchases?', danger: true, yes: 'Remove it',
      text: 'Its places on your codes go free for another computer, and the skins you bought leave this one. You can redeem your codes again later, while they have a free place.',
    });
    if (!yes) return;
    const r = await api('/api/release');
    $('release-result').textContent = r.text;
    $('release-result').className = 'result ' + (r.ok ? 'good' : 'bad');
  });
  bindForm('psn-form', '/api/console/account', { pasted: 'psn-paste' }, 'psn-result', (r) => {
    if (r.ok) {
      $('psn-paste').value = '';
      psnAgain = false;
    }
  });
  $('psn-again').addEventListener('click', () => {
    psnAgain = true;
    renderConsole();
    $('psn-paste').focus();
  });
  $('console-find').addEventListener('click', () => consoleAct('find', {}, 'Looking for consoles on this network…'));
  $('console-address-form').addEventListener('submit', (e) => {
    e.preventDefault();
    consoleAct('find', { host: $('console-address').value }, 'Asking ' + $('console-address').value + '…');
  });
  $('console-pin-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    if (!linking) return;
    const out = $('console-link-result');
    out.textContent = 'Linking… keep the PIN on the console\'s screen.';
    out.className = 'result';
    const r = await api('/api/console/link', { key: linking.key, pin: $('console-pin').value });
    out.textContent = r.text;
    out.className = 'result ' + (r.ok ? 'good' : 'bad');
    if (r.ok) {
      linking = null;
      $('console-pin').value = '';
      toast(r.text);
      renderConsole();
    }
  });
  $('console-passcode-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const r = await api('/api/console/passcode', { pin: $('console-passcode').value });
    $('console-passcode').value = '';
    if (!r.ok) toast(r.text);
  });
  $('gc-pair-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const r = await api('/api/console/pair-pin', { pin: $('gc-pair-pin').value });
    if (!r.ok) toast(r.text);
    else $('gc-pair-pin').value = '';
  });
  $('gc-pair-cancel').addEventListener('click', () => api('/api/console/pair-cancel'));
  $('console-link-cancel').addEventListener('click', () => {
    linking = null;
    renderConsole();
  });
  $('update-check').addEventListener('click', () => api('/api/update/check'));
  $('update-auto').addEventListener('change', (e) => api('/api/update/auto', { on: e.target.checked }));
  new ResizeObserver(fitStage).observe($('stage-pad'));
}

wire();
showTab(localStorage.getItem('cryptopad-tab') || 'colours');
fetch('/api/log', { cache: 'no-store' }).then((r) => r.json()).then((lines) => lines.forEach(addLog)).catch(() => {});
listen({
  pad(p) {
    padState = p;
    if (!padFrame) {
      padFrame = requestAnimationFrame(() => {
        padFrame = 0;
        if (stagePad) stagePad.update(padState);
      });
    }
    if (p.kind && p.kind !== lastKind) {
      lastKind = p.kind;
      if (S && !S.shape) {
        drawStage();
        renderColours();
        renderSkins();
        renderNow();
        renderShape();
      }
    }
    renderStatus();
  },
  state: reload,
  look: reload,
  log: addLog,
});
load();

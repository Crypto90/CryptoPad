// CryptoPad's panel: your controller on the stage, the free colours, the skins, purchases, OBS.

import { BITS, Pad, SHAPE_NAMES, fetchDrawing, listen, shapeFor } from './pad.js';

const TOKEN = document.querySelector('meta[name="cryptopad-token"]').content;
const $ = (id) => document.getElementById(id);

const FAMILIES = [
  { key: 'look', title: 'From our looks', note: 'Each in the spirit of one of ControlTogether\'s stream looks, named like it and out on the same day. A new one comes every Friday.' },
  // As ControlTogether's Settings › Controller skins has them (gui/src/qml/settings/SkinsPage.qml)
  { key: 'friends', title: 'Earned with friends', note: 'Never sold, not even to supporters: the controller skin of the Kindred set, yours with all of the set once three friends you invited to ControlTogether have played with you.' },
  { key: 'matching', title: 'Matching, for friends', note: 'Sets of skins that belong together, for two or for four. One item brings a code for each of you, and every code holds the whole set: each picks a skin of it, and you match in every session.' },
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

/** A matching skin: one of a set, had only with its set (a code for each friend). */
function inSet(skin) {
  return !!skin && !!skin.set;
}

/** Earned, never sold (Kindred): no price, never chosen, a supporter's only by its code. */
function earned(skin) {
  return !!skin && skin.earned === true;
}

/** A skin the "any 4" credits may pick: neither a set's nor an earned one (the server refuses both). */
function choosable(skin) {
  return !!skin && !skin.owned && !inSet(skin) && !earned(skin);
}

/** A set's price on Ko-fi, as the shop has it: 5 € for two, 9 € for four. */
function setPrice(of) {
  return of === 4 ? '9 €' : '5 €';
}

/** The on-stage button of a set's item: both, or all four, of the set. */
function setBuyText(of) {
  return (of === 4 ? 'All four · ' : 'Both · ') + setPrice(of) + ' on Ko-fi';
}

const EARN_TEXT = 'Earned, never sold: invite three friends to ControlTogether, and once they have played with you, it is yours.';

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
  const actions = [];
  if (earned(skin)) {
    $('trying-text').textContent = 'Not yours yet: OBS keeps showing your own look. ' + EARN_TEXT;
  } else if (inSet(skin)) {
    $('trying-text').textContent = `Not yours yet: OBS keeps showing your own look. It comes with its set ${skin.setName}: `
      + (skin.setOf === 4 ? 'four codes, one for you and three to give.' : 'two codes, one for you and one to give.');
    actions.push(h('a', { class: 'button kofi', href: skin.kofiUrl, target: '_blank', rel: 'noopener', text: setBuyText(skin.setOf) }));
  } else {
    $('trying-text').textContent = 'Not yours yet: OBS keeps showing your own look.';
    actions.push(h('a', { class: 'button kofi', href: skin.kofiUrl, target: '_blank', rel: 'noopener', text: '3 € on Ko-fi' }));
    if (skin.lookKofiUrl) actions.push(h('a', { class: 'button', href: skin.lookKofiUrl, target: '_blank', rel: 'noopener', text: 'With its look 5 €' }));
  }
  const credit = S.credits[0];
  if (credit && choosable(skin)) actions.push(h('button', { class: 'button primary', type: 'button', text: 'Choose with your code', onclick: () => chooseSkin(skin) }));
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
    // A look's skin carries its look's name (one name for the whole set): the name once, then what it is
    sub = !skin || !skin.lookName ? 'Controller skin'
      : skin.lookName === skin.name ? 'Skin of the look of the same name' : 'Skin from the look ' + skin.lookName;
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
  } else if (earned(skin)) {
    // Never sold: no price, no choice; how it is earned
    actions = h('span', { class: 'card-tag earn', text: 'Try it on · bring 3 friends' });
  } else if (inSet(skin)) {
    // Only with its set: the set's item, a code for each friend
    actions = h('span', { class: 'buy' },
      h('a', { class: 'button small kofi', href: skin.kofiUrl, target: '_blank', rel: 'noopener', text: setBuyText(skin.setOf),
        title: `${skin.setName}: ${setPrice(skin.setOf)} on Ko-fi, a code for each of you, every code the whole set.`,
        onclick: (e) => e.stopPropagation() }));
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
  // Its look's name only where it differs from its own: a look's skin is called like its look
  const sub = skin.family === 'look' && skin.lookName && skin.lookName !== skin.name ? 'From ' + skin.lookName
    : (skin.about || (skin.family === 'look' ? 'Skin of the look of the same name' : inSet(skin) ? 'Of the set ' + skin.setName : ''));
  return h('div', {
    class: 'pick skin' + (inUse ? ' in-use' : '') + (skin.owned ? ' owned' : ''),
    tabindex: '0', role: 'button', title: skin.about || skin.name,
    'aria-label': skin.name + (skin.owned ? (inUse ? ', in use' : ', yours') : ', try it on'),
    onclick: () => (skin.owned ? useLook(look) : tryOn(trying === skin.id ? '' : skin.id)),
    onkeydown: (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); e.currentTarget.click(); } },
  }, pic, h('div', { class: 'card-foot column' },
    h('div', { class: 'card-line' }, h('span', { class: 'card-name', text: skin.name }),
      skin.owned ? h('span', { class: 'pill pill-own small', text: earned(skin) ? 'Earned' : skin.bought ? 'Yours' : 'Supporter' }) : null),
    h('span', { class: 'card-sub', text: sub }),
    actions));
}

/**
 * A set of matching skins, as ControlTogether's Controller skins draws it: its skins side by side, For two
 * or For four, and its one item on Ko-fi, a code for each friend (never a single skin's item).
 */
function setCard(set, shape) {
  const all = set.members.every((m) => m.owned);
  const pic = h('div', { class: 'card-pic set-pic' + (set.members.length > 2 ? ' four' : '') },
    ...set.members.map((m, i) => {
      if (!m.here) return null;
      const img = h('img', { src: `/sprite/${encodeURIComponent(m.id)}/${m.version}/${shape}/rest.svg`, alt: '', loading: 'lazy', decoding: 'async' });
      img.style.setProperty('--i', String(i - (set.members.length - 1) / 2));  // its place in the pair or the hand
      return img;
    }),
    h('span', { class: 'ribbon', text: set.of === 4 ? 'For four' : 'For two' }));
  const price = S.supporter.valid || all
    ? `Yours · to give: ${setPrice(set.of)} for ${set.of === 4 ? 'four' : 'two'} codes`
    : `${setPrice(set.of)} · a code for you, ${set.of === 4 ? 'three' : 'one'} to give`;
  return h('a', {
    class: 'pick set', href: set.url, target: '_blank', rel: 'noopener',
    title: `${set.name}: ${setPrice(set.of)} on Ko-fi. One item brings a code for each of you, every code the whole set.`,
  }, pic, h('div', { class: 'card-foot column' },
    h('div', { class: 'card-line' }, h('span', { class: 'card-name', text: set.name }),
      all ? h('span', { class: 'pill pill-own small', text: S.supporter.valid && !set.members.some((m) => m.bought) ? 'Supporter' : 'Yours' }) : null),
    h('span', { class: 'card-sub', text: set.about || set.members.map((m) => m.name).join(' · ') }),
    h('span', { class: 'button small kofi set-buy', text: price })));
}

/** The sets of a list of skins, in the list's order: [{set, name, of, url, about, members}]. */
function setsOf(list) {
  const out = new Map();
  for (const s of list) {
    if (!inSet(s)) continue;
    if (!out.has(s.set)) out.set(s.set, { set: s.set, name: s.setName || s.set, of: s.setOf || 2, url: s.kofiUrl, about: s.setAbout || '', members: [] });
    out.get(s.set).members.push(s);
  }
  return [...out.values()];
}

function renderOffer() {
  const box = $('offer');
  if (S.supporter.valid) {
    box.replaceChildren(h('div', { class: 'offer-text' },
      h('h2', { text: 'Every skin is yours' }),
      h('p', { text: `Thank you for supporting the project! Your key runs until ${S.supporter.until}: every skin, also each new Friday's, is yours in CryptoPad and in ControlTogether. Only Kindred is earned, with friends.` })));
    box.classList.add('supporter');
    return;
  }
  box.classList.remove('supporter');
  box.replaceChildren(
    h('div', { class: 'offer-text' },
      h('h2', { text: 'Controller skins' }),
      h('p', { text: 'Every skin covers the PS5, the PS4 and the Xbox controller. 3 € each on Ko-fi and yours for good, any four of your choice 9 €, matching sets for friends 5 € for two and 9 € for four, or every one while you\'re a supporter. Bought one for ControlTogether? The same code works here.' })),
    h('div', { class: 'offer-actions' },
      h('button', { class: 'button primary', type: 'button', text: 'Redeem a code', onclick: () => showTab('purchases', 'code') }),
      h('a', { class: 'button', href: S.links.anyFour, target: '_blank', rel: 'noopener', text: 'Any 4 for 9 €' }),
      h('a', { class: 'button ghost', href: S.links.support, target: '_blank', rel: 'noopener', text: 'Become a supporter' })));
}

function renderCredits() {
  $('credits').replaceChildren(...S.credits.map((c) => h('div', { class: 'credit' },
    h('strong', { text: c.left === 1 ? 'One skin to choose' : c.left + ' skins to choose' }),
    h('span', { text: `From your code ending in ${c.code}. Pick any skin below that is not yours yet: try it on first, then "Choose with your code". A choice is for good, in both apps. Matching skins come only with their set, and Kindred is earned.` }))));
}

function renderSkins() {
  if (!S) return;
  const shape = shapeNow();
  const blocks = [];
  for (const fam of FAMILIES) {
    const list = S.skins.filter((s) => s.family === fam.key);
    // Matching skins by their set, a row each: the set first (its item: a code for each friend), then its skins
    const grids = fam.key === 'matching'
      ? setsOf(list).map((set) => h('div', { class: 'grid skins set-row' }, setCard(set, shape), ...set.members.map((s) => skinCard(s, shape))))
      : [h('div', { class: 'grid skins' }, ...list.map((s) => skinCard(s, shape)))];
    if (fam.key === 'look' && S.next) grids[0].prepend(teaserCard(S.next));
    if (!grids.some((g) => g.children.length)) continue;
    const owned = list.filter((s) => s.owned).length;
    blocks.push(h('section', { class: 'family' },
      h('div', { class: 'section-head' },
        h('h2', {}, fam.title, h('span', { class: 'count', text: owned === list.length && list.length ? (list.length === 1 ? 'yours' : `${list.length}, all yours`) : `${owned} of ${list.length} yours` })),
        h('p', { text: fam.note })),
      ...grids));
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
  renderKofi();
  for (const b of document.querySelectorAll('.form-card button[type="submit"], #release')) b.disabled = !!S.busy;
}

// Your Ko-fi e-mail (ControlTogether's docs/kofi-link.md): the address once, a number, then the purchases
function renderKofi() {
  const k = S.kofi || { linked: false, purchases: [] };
  $('kofi-form').hidden = k.linked;
  $('kofi-linked-row').hidden = !k.linked;
  $('kofi-again').hidden = !k.waiting;
  $('kofi-input').placeholder = k.waiting ? 'Number from the e-mail' : 'Your Ko-fi e-mail address';
  $('kofi-input').inputMode = k.waiting ? 'numeric' : 'email';
  $('kofi-input').autocomplete = k.waiting ? 'one-time-code' : 'email';
  $('kofi-go').textContent = k.waiting ? 'Link' : 'Send a number';
  if (k.linked) {
    $('kofi-about').textContent = `Linked to ${k.email || 'your address'}. What you buy on Ko-fi with it shows up here by itself. Giving a purchase to a friend is in ControlTogether, in their chat.`;
  }
  $('kofi-purchases').replaceChildren(...(k.linked ? k.purchases : []).map((p) => h('div', { class: 'kofi-purchase' },
    h('div', { class: 'kofi-words' }, h('b', { text: (p.isNew ? '✨ ' : '') + p.name }), h('span', { text: p.state })),
    p.canUse ? h('button', { type: 'button', class: 'button primary', disabled: !!S.busy, onclick: async (e) => {
      e.target.disabled = true;
      const r = await api('/api/kofi/use', { ref: p.ref });
      $('kofi-result').textContent = r.text || '';
      $('kofi-result').className = 'result ' + (r.ok ? 'good' : 'bad');
    } }, 'Use it here') : null)));
  if (k.linked && k.new && !document.hidden && document.querySelector('[data-panel="purchases"]:not([hidden])')) api('/api/kofi/seen');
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
  renderSound();
  $('demo').checked = S.demo;
  renderPadCard();
}

// ------------------------------------------------------------------ the button sounds (played by the overlay)

let volumeHeld = 0;      // while the slider is moved, the saved level does not pull it back
let volumeTimer = 0;

function showVolume(v) {
  $('press-volume-value').textContent = `${Math.round(v)} %`;
  $('press-volume').style.setProperty('--fill', `${Math.round(v)}%`);
}

function renderSound() {
  const sound = S.sound || { on: true, volume: 50 };
  $('press-sounds').checked = sound.on;
  $('press-volume').disabled = !sound.on;
  $('press-volume-row').classList.toggle('off', !sound.on);
  if (Date.now() > volumeHeld) {
    $('press-volume').value = sound.volume;
    showVolume(sound.volume);
  }
}

function wireSound() {
  $('press-sounds').addEventListener('change', (e) => {
    $('press-volume').disabled = !e.target.checked;
    $('press-volume-row').classList.toggle('off', !e.target.checked);
    api('/api/settings', { pressSounds: e.target.checked });
  });
  const slider = $('press-volume');
  // OBS hears the level while it moves (at most every 150 ms), the last one when it is let go
  slider.addEventListener('input', () => {
    volumeHeld = Date.now() + 1500;
    showVolume(slider.value);
    if (!volumeTimer) {
      volumeTimer = setTimeout(() => {
        volumeTimer = 0;
        api('/api/settings', { pressVolume: Number(slider.value) });
      }, 150);
    }
  });
  slider.addEventListener('change', () => {
    volumeHeld = Date.now() + 1500;
    clearTimeout(volumeTimer);
    volumeTimer = 0;
    api('/api/settings', { pressVolume: Number(slider.value) });
  });
}

// ------------------------------------------------------------------ your controller: its layout, Map buttons

const HOW = {
  sdl: { pill: 'Known layout', cls: 'pill-free',
    text: 'CryptoPad knows this controller\'s buttons. If one still shows wrong in the picture, map them yourself.' },
  own: { pill: 'Your own buttons', cls: 'pill-own',
    text: 'Read with the buttons you mapped, for every controller of this model. Map them again, or go back to the standard ones.' },
  guess: { pill: 'Layout guessed', cls: 'pill-warn',
    text: 'CryptoPad doesn\'t know this controller, so it guesses where its buttons are. If the picture doesn\'t follow what you press, map its buttons once: CryptoPad remembers them for this controller.' },
};

/** The controller shown (S.pad.device) with its layout: {id, name, guid, how, counts}, or null. */
function padInUse() {
  const p = S && S.pad;
  return p && p.devices ? p.devices.find((d) => d.id === p.device) || null : null;
}

function renderPadCard() {
  const d = padInUse();
  const devices = (S.pad && S.pad.devices) || [];
  const how = d ? HOW[d.how] || HOW.sdl : null;
  $('pad-card-name').textContent = d ? d.name : 'No controller connected';
  $('pad-card-pill').hidden = !how;
  if (how) {
    $('pad-card-pill').textContent = how.pill;
    $('pad-card-pill').className = 'pill ' + how.cls;
  }
  $('pad-card-text').textContent = how ? how.text
    : 'Connect one by cable, Bluetooth or its own receiver. If CryptoPad doesn\'t see it, try its other mode (many controllers switch between Xbox and other modes).';
  $('map-open').disabled = !d;
  $('map-open').classList.toggle('primary', !!d && d.how === 'guess');
  $('map-forget').hidden = !d || d.how !== 'own';
  $('raw-toggle').disabled = !d;
  $('setup-badge').hidden = !d || d.how !== 'guess';
  $('device-row').hidden = devices.length < 2;
  if (devices.length > 1) {
    const count = {};
    for (const x of devices) count[x.name] = (count[x.name] || 0) + 1;
    const seen = {};
    const label = (x) => (count[x.name] > 1 ? `${x.name} (${(seen[x.name] = (seen[x.name] || 0) + 1)})` : x.name);
    const chosen = S.pad.chosen;
    $('device').replaceChildren(
      h('option', { value: '', text: d ? `The one in use: ${d.name}` : 'The one in use', selected: chosen === null || chosen === undefined }),
      ...devices.map((x) => h('option', { value: String(x.id), text: label(x), selected: x.id === chosen })));
  }
  if (!d && !$('raw').hidden) showRaw(false);
}

// What CryptoPad hears from the controller in use: its buttons, axes and hats by number
let rawTimer = 0;
let rawRest = null; // the first numbers seen: a trigger resting at -1 is at rest, not pressed
function showRaw(on) {
  rawRest = null;
  $('raw').hidden = !on;
  $('raw-toggle').setAttribute('aria-expanded', on ? 'true' : 'false');
  $('raw-toggle').classList.toggle('on', on);
  clearInterval(rawTimer);
  rawTimer = 0;
  if (on) {
    $('raw-grid').replaceChildren(h('span', { class: 'raw-wait', text: 'Press something on the controller…' }));
    api('/api/pad/raw', { on: true });
    rawTimer = setInterval(() => api('/api/pad/raw', { on: true }), 4000); // the input process stops after 6 s unasked
  } else {
    api('/api/pad/raw', { on: false });
  }
}

const HAT_NAMES = { '0,1': 'up', '1,1': 'up right', '1,0': 'right', '1,-1': 'down right', '0,-1': 'down',
  '-1,-1': 'down left', '-1,0': 'left', '-1,1': 'up left' };

function renderRaw(e) {
  if ($('raw').hidden) return;
  const d = padInUse();
  if (!d || e.device !== d.id) return;
  $('raw-guid').textContent = e.guid;
  const r = e.raw;
  if (!rawRest || rawRest.device !== e.device) rawRest = { device: e.device, a: r.a.slice() };
  const pressed = new Set(r.b);
  const buttons = Array.from({ length: d.counts[0] }, (_, i) => h('span', { class: 'raw-b' + (pressed.has(i) ? ' on' : ''), text: String(i) }));
  const axes = r.a.map((v, i) => {
    const bar = h('span', { class: 'raw-bar' }, h('span', { style: { left: `${50 + Math.min(0, v) * 50}%`, width: `${Math.min(1, Math.abs(v)) * 50}%` } }));
    return h('span', { class: 'raw-a' + (Math.abs(v - (rawRest.a[i] || 0)) > 0.5 ? ' on' : '') }, h('b', { text: String(i) }), bar, h('em', { text: v.toFixed(2) }));
  });
  const hats = r.h.map((xy, i) => h('span', { class: 'raw-h' + (HAT_NAMES[xy.join(',')] ? ' on' : '') },
    h('b', { text: 'Hat ' + i }), h('em', { text: HAT_NAMES[xy.join(',')] || 'centre' })));
  const group = (title, items) => (items.length ? h('div', { class: 'raw-group' }, h('span', { class: 'raw-title', text: title }), h('div', { class: 'raw-items' }, ...items)) : '');
  $('raw-grid').replaceChildren(...[group('Buttons', buttons), group('Axes', axes), group('Hats', hats)].filter(Boolean));
}

/** The Map buttons' steps: each control of the picture by its place, and what it is called on each controller. */
const MAP_STEPS = [
  { c: 'cross', want: 'button', title: 'The bottom face button', ps: 'Cross ✕', xb: 'A' },
  { c: 'circle', want: 'button', title: 'The right face button', ps: 'Circle ○', xb: 'B' },
  { c: 'square', want: 'button', title: 'The left face button', ps: 'Square □', xb: 'X' },
  { c: 'triangle', want: 'button', title: 'The top face button', ps: 'Triangle △', xb: 'Y' },
  { c: 'up', want: 'button', title: 'D-pad up' },
  { c: 'down', want: 'button', title: 'D-pad down' },
  { c: 'left', want: 'button', title: 'D-pad left' },
  { c: 'right', want: 'button', title: 'D-pad right' },
  { c: 'l1', want: 'button', title: 'The left shoulder button', ps: 'L1', xb: 'LB' },
  { c: 'r1', want: 'button', title: 'The right shoulder button', ps: 'R1', xb: 'RB' },
  { c: 'l2', want: 'trigger', title: 'The left trigger', ps: 'L2', xb: 'LT', hint: 'Pull it all the way, then let go.' },
  { c: 'r2', want: 'trigger', title: 'The right trigger', ps: 'R2', xb: 'RT', hint: 'Pull it all the way, then let go.' },
  { c: 'lx', want: 'stick', title: 'Left stick: push it right', hint: 'All the way, then let go.' },
  { c: 'ly', want: 'stick', title: 'Left stick: push it down', hint: 'All the way, then let go.' },
  { c: 'rx', want: 'stick', title: 'Right stick: push it right', hint: 'All the way, then let go.' },
  { c: 'ry', want: 'stick', title: 'Right stick: push it down', hint: 'All the way, then let go.' },
  { c: 'l3', want: 'button', title: 'Press the left stick in', ps: 'L3', xb: 'LS' },
  { c: 'r3', want: 'button', title: 'Press the right stick in', ps: 'R3', xb: 'RS' },
  { c: 'share', want: 'button', title: 'The left middle button', ps: 'Create (Share on a PS4)', xb: 'View' },
  { c: 'options', want: 'button', title: 'The right middle button', ps: 'Options', xb: 'Menu' },
  { c: 'home', want: 'button', title: 'The home button', ps: 'PS button', xb: 'Xbox button', hint: 'If your computer opens something of its own on it, close that and Skip.' },
  { c: 'touchpad', want: 'button', title: 'The touchpad: press it down', ps: 'Touchpad', hint: 'Only PlayStation controllers have one: Skip if yours has none.' },
];

/** The picture's state with one control lit: a button pressed, a trigger pulled, a stick pushed. */
function litState(c) {
  const p = { buttons: 0, l2: 0, r2: 0, lx: 0, ly: 0, rx: 0, ry: 0 };
  if (BITS[c]) p.buttons = BITS[c];
  else if (c === 'l2' || c === 'r2') p[c] = 255;
  else p[c] = 32767;
  return p;
}

function bindingName(b) {
  let m = /^b(\d+)$/.exec(b);
  if (m) return 'button ' + m[1];
  m = /^h(\d+)\.(\d)$/.exec(b);
  if (m) return `hat ${m[1]} ${{ 1: 'up', 2: 'right', 4: 'down', 8: 'left' }[m[2]]}`;
  m = /^([+-]?)a(\d+)(~?)$/.exec(b);
  if (m) return `axis ${m[2]}` + (m[1] === '+' ? ' (plus)' : m[1] === '-' ? ' (minus)' : '');
  return b;
}

const mapper = { open: false, device: null, guid: '', name: '', step: 0, map: {}, pad: null, pulse: 0, advance: 0, shape: 'ds' };

function controlName(step) {
  return MAP_STEPS.find((s) => s.c === step).ps || MAP_STEPS.find((s) => s.c === step).title;
}

async function openMapper() {
  const d = padInUse();
  if (!d) return;
  if (!$('raw').hidden) showRaw(false);
  Object.assign(mapper, { open: true, device: d.id, guid: d.guid, name: d.name, step: 0, map: {}, pad: null });
  mapper.shape = shapeNow();
  $('map-pad-name').textContent = ' · ' + d.name;
  $('map-pic').replaceChildren();
  showMapStep();
  $('map-dialog').showModal();
  const drawing = await fetchDrawing(mapper.shape, S.look);
  if (!mapper.open) return;
  mapper.pad = new Pad(drawing);
  $('map-pic').replaceChildren(mapper.pad.el);
  mapper.pad.fit($('map-pic').clientWidth - 28, $('map-pic').clientHeight - 24);
  showMapStep();
}

function endMapper() {
  if (!mapper.open) return;
  mapper.open = false;
  clearInterval(mapper.pulse);
  clearTimeout(mapper.advance);
  api('/api/pad/map', { step: 'end' });
  if ($('map-dialog').open) $('map-dialog').close();
}

function showMapStep() {
  clearInterval(mapper.pulse);
  clearTimeout(mapper.advance);
  const n = MAP_STEPS.length;
  const i = mapper.step;
  const done = Object.keys(mapper.map).length;
  $('map-heard').textContent = '';
  $('map-heard').className = 'map-heard';
  $('map-back').hidden = i === 0;
  $('map-skip').hidden = i === 0 || i > n;
  $('map-next').hidden = i > 0 && i <= n;
  $('map-bar').style.width = Math.round((Math.min(i, n) / n) * 100) + '%';
  if (i === 0) {
    $('map-count').textContent = `${n} steps, about a minute`;
    $('map-title').textContent = 'Show CryptoPad your buttons';
    $('map-names').textContent = '';
    $('map-hint').textContent = 'One control lights up at a time: press it on your controller once, and CryptoPad goes on by itself. Skip any your controller doesn\'t have. Leave the controller untouched for now, then Start.';
    $('map-next').textContent = 'Start';
    if (mapper.pad) mapper.pad.update(null);
    return;
  }
  if (i > n) {
    $('map-count').textContent = 'Done';
    $('map-title').textContent = done ? `${done} of ${n} mapped` : 'Nothing was mapped';
    $('map-names').textContent = '';
    const skipped = n - done;
    $('map-hint').textContent = done
      ? 'Save them, and CryptoPad reads every controller of this model this way, now and next time.'
        + (skipped ? ` The ${skipped === 1 ? 'one' : skipped} you skipped ${skipped === 1 ? 'stays' : 'stay'} still in the picture.` : '')
        + ' Map buttons again any time, or go back to the standard ones.'
      : 'Go back, or Cancel: the controller stays as it was.';
    $('map-next').textContent = 'Save';
    $('map-next').disabled = !done;
    if (mapper.pad) mapper.pad.update(null);
    return;
  }
  const step = MAP_STEPS[i - 1];
  $('map-next').disabled = false;
  $('map-count').textContent = `Step ${i} of ${n}`;
  $('map-title').textContent = step.title;
  $('map-names').textContent = step.ps && step.xb ? `${step.ps} on a PlayStation controller, ${step.xb} on an Xbox one`
    : step.ps ? `${step.ps} on a PlayStation controller` : '';
  $('map-hint').textContent = step.hint || 'Press it once.';
  if (mapper.pad) {
    let lit = true;
    mapper.pad.update(litState(step.c));
    mapper.pulse = setInterval(() => {
      lit = !lit;
      if (mapper.pad) mapper.pad.update(lit ? litState(step.c) : null);
    }, 520);
  }
  api('/api/pad/map', { step: 'listen', want: step.want });
}

function heard(e) {
  if (!mapper.open || e.device !== mapper.device) return;
  const i = mapper.step;
  if (i < 1 || i > MAP_STEPS.length) return;
  const step = MAP_STEPS[i - 1];
  const taken = Object.entries(mapper.map).find(([c, b]) => b === e.binding && c !== step.c);
  if (taken) {
    $('map-heard').textContent = `That one (${bindingName(e.binding)}) is already ${controlName(taken[0])}. Press another, or Skip.`;
    $('map-heard').className = 'map-heard bad';
    api('/api/pad/map', { step: 'listen', want: step.want });
    return;
  }
  mapper.map[step.c] = e.binding;
  $('map-heard').textContent = 'Heard: ' + bindingName(e.binding);
  $('map-heard').className = 'map-heard good';
  clearInterval(mapper.pulse);
  if (mapper.pad) mapper.pad.update(litState(step.c));
  mapper.advance = setTimeout(() => {
    mapper.step += 1;
    showMapStep();
  }, 450);
}

async function saveMapper() {
  const r = await api('/api/pad/save', { guid: mapper.guid, name: mapper.name, map: mapper.map });
  endMapper();
  toast(r.text || (r.ok ? 'Saved.' : 'Not saved.'));
}

function wireMapper() {
  $('map-open').addEventListener('click', openMapper);
  $('map-next').addEventListener('click', async () => {
    if (mapper.step === 0) {
      await api('/api/pad/map', { step: 'start', device: mapper.device }); // the controller untouched now: its rest
      mapper.step = 1;
      showMapStep();
    } else if (mapper.step > MAP_STEPS.length) {
      saveMapper();
    }
  });
  $('map-skip').addEventListener('click', () => {
    delete mapper.map[MAP_STEPS[mapper.step - 1].c];
    mapper.step += 1;
    showMapStep();
  });
  $('map-back').addEventListener('click', () => {
    mapper.step = Math.max(0, mapper.step - 1); // back to the start: Start takes the controller's rest again
    if (mapper.step > 0) delete mapper.map[MAP_STEPS[mapper.step - 1].c];
    showMapStep();
  });
  $('map-cancel').addEventListener('click', endMapper);
  $('map-dialog').addEventListener('close', endMapper);
  $('map-forget').addEventListener('click', async () => {
    const d = padInUse();
    if (!d) return;
    const yes = await confirmBox({
      kicker: 'Your controller', title: 'Back to the standard buttons?', yes: 'Standard buttons',
      text: `CryptoPad forgets the buttons you mapped for ${d.name} and reads it as it did before.`,
    });
    if (!yes) return;
    const r = await api('/api/pad/save', { guid: d.guid, forget: true });
    toast(r.text);
  });
  $('raw-toggle').addEventListener('click', () => showRaw($('raw').hidden));
  $('raw-copy').addEventListener('click', () => copy($('raw-guid').textContent));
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
  // Kindred's look is earned too, never a week's new look: no such words for it
  const from = skin.family !== 'look' || !skin.lookName || earned(skin) ? ''
    : skin.lookName === skin.name ? 'Made for this week\'s new stream look in ControlTogether, and named like it. '
      : `In the spirit of ${skin.lookName}, this week's new stream look in ControlTogether. `;
  $('weekly-text').textContent = from + (skin.owned
    ? (earned(skin) ? 'You earned it.' : supporter && !skin.bought ? 'Included for you as a supporter.' : 'It is yours.')
    : earned(skin) ? 'Try it on here: OBS keeps your own look. ' + EARN_TEXT + ' Its code from ControlTogether works here too.'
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
  wireSound();
  $('device').addEventListener('change', (e) => api('/api/settings', { device: e.target.value === '' ? null : Number(e.target.value) }));
  wireMapper();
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
  $('kofi-form').addEventListener('submit', async (e) => {
    e.preventDefault();
    const k = S.kofi || {};
    const value = $('kofi-input').value;
    $('kofi-result').textContent = 'One moment…';
    $('kofi-result').className = 'result';
    const r = k.waiting ? await api('/api/kofi/confirm', { number: value }) : await api('/api/kofi/link', { email: value });
    $('kofi-result').textContent = r.text || (r.ok ? 'Done.' : 'That did not work.');
    $('kofi-result').className = 'result ' + (r.ok ? 'good' : 'bad');
    if (r.ok) $('kofi-input').value = '';
  });
  $('kofi-again').addEventListener('click', () => {
    $('kofi-result').textContent = '';
    api('/api/kofi/restart');
  });
  $('kofi-unlink').addEventListener('click', async () => {
    const r = await api('/api/kofi/unlink');
    $('kofi-result').textContent = r.text || '';
    $('kofi-result').className = 'result ' + (r.ok ? 'good' : 'bad');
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
  captured: heard,
  raw: renderRaw,
  mapping(e) {
    // The controller being mapped went away
    if (mapper.open && mapper.step > 0 && e.device === null) {
      $('map-heard').textContent = 'The controller was disconnected. Connect it again and start over.';
      $('map-heard').className = 'map-heard bad';
      clearInterval(mapper.pulse);
    }
  },
});
load();

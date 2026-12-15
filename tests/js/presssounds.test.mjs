// The button sounds' rules (cryptopad/web/js/presssounds.js, word for word ControlTogether's) answer as
// ControlTogether's desktop (its gui/include/pressrules.h) to the same looks: press-vectors.json, made there by its
// test/web/press-vectors.cpp with the desktop's own code. Ported from its test/web/presssounds.test.mjs, plus
// CryptoPad's use: one controller, nobody's presses left out.
// Run: node --test tests/js/presssounds.test.mjs   (tests/test_press_sounds.py runs it with the Python tests)

import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import test from 'node:test';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const root = path.join(here, '..', '..');
const web = path.join(root, 'cryptopad', 'web');
// A copy as .mjs: any Node reads it as a module, without a package.json or a flag
const copy = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'cryptopad-presses-')), 'presssounds.mjs');
fs.copyFileSync(path.join(web, 'js', 'presssounds.js'), copy);
const P = await import(pathToFileURL(copy).href);
const V = JSON.parse(fs.readFileSync(path.join(here, 'press-vectors.json'), 'utf8'));
const BANK = JSON.parse(fs.readFileSync(path.join(web, 'sounds', 'presses', 'presses.json'), 'utf8'));

function run(c) {
  const rules = new P.PressRules(V.seed);
  rules.setCounts(c.counts);
  const out = [];
  c.looks.forEach((l, i) => {
    const seen = l.seen.map((s) => ({ slot: s.slot, pad: { buttons: s.b, l2: s.l2, r2: s.r2 }, set: s.set, place: s.place }));
    for (const s of rules.look(l.t, seen, c.own)) {
      out.push([i, s.slot, s.set, s.kind, s.edge, s.pick, s.gain, s.pitch, s.pan, s.delay]);
    }
  });
  return out;
}

function close(a, b) {
  return Math.abs(a - b) <= 1e-7 * Math.max(1, Math.abs(a), Math.abs(b));
}

for (const c of V.cases) {
  test(`as the desktop: ${c.name}`, () => {
    const got = run(c);
    assert.equal(got.length, c.sounds.length, `${got.length} sounds, the desktop ${c.sounds.length}`);
    got.forEach((g, i) => {
      const want = c.sounds[i];
      assert.deepEqual(g.slice(0, 6), want.slice(0, 6), `sound ${i}: look, slot, set, kind, edge, recording`);
      for (let k = 6; k < 10; k++) assert.ok(close(g[k], want[k]), `sound ${i} field ${k}: ${g[k]} vs ${want[k]}`);
    });
  });
}

test('the voices give way as the desktop\'s', () => {
  const voices = new P.PressVoices();
  V.voices.admits.forEach(([slot, start, length], i) => {
    const { id, gone } = voices.admit(slot, start, length);
    assert.equal(id, V.voices.ids[i]);
    assert.deepEqual(gone, V.voices.gone[i], `admit ${i}`);
  });
});

test('our own presses never sound', () => {
  const c = V.cases.find((x) => x.name === 'our own presses are silent');
  assert.equal(run(c).length, 0);
  // And in every case, nothing of the own slot
  for (const k of V.cases) for (const s of run(k)) assert.notEqual(s[1], k.own);
});

test('mashing gets quieter, down to half', () => {
  const c = V.cases.find((x) => x.name === 'mashing gets quieter');
  const downs = run(c).filter((s) => s[4] === P.DOWN);
  assert.ok(downs.length >= 10);
  const early = downs.slice(0, 2).map((s) => s[6]);
  const late = downs.slice(-4).map((s) => s[6]);
  // The loudness of its own is +-1.5 dB; the rate brings it down to -6 dB
  assert.ok(Math.max(...late) < Math.min(...early), `late ${late} under early ${early}`);
  for (const g of late) assert.ok(g >= 0.5 * Math.pow(10, -P.GAIN_DB / 20) - 1e-9);
});

test('never the same recording twice in a row for a kind', () => {
  const rules = new P.PressRules(7);
  rules.setCounts(P.SETS.map(() => P.KINDS.map(() => [5, 3])));
  const seen = (b) => [{ slot: 2, pad: { buttons: b, l2: 0, r2: 0 }, set: 0, place: 0 }];
  let last = -1;
  rules.look(0, seen(0), 1);
  for (let i = 1; i < 200; i++) {
    const t = i * 0.25;
    const [s] = rules.look(t, seen(1), 1);
    assert.ok(s, 'a press');
    assert.notEqual(s.pick, last);
    last = s.pick;
    rules.look(t + 0.1, seen(0), 1);
  }
});

test('a trigger only by its travel, with a margin', () => {
  const c = V.cases.find((x) => x.name === 'a trigger by its travel');
  const got = run(c);
  assert.deepEqual(got.map((s) => [s[3], s[4]]), [[P.TRIGGER, P.DOWN], [P.TRIGGER, P.UP]]);
});

test('each player from where their controller is drawn', () => {
  assert.equal(P.panOf(0), 0);
  assert.equal(P.panOf(-1), -P.PAN_MAX);
  assert.equal(P.panOf(1), P.PAN_MAX);
  assert.ok(Math.abs(P.panOf(0.2) - 0.3) < 1e-12);
});

test('the level as the app\'s other sounds', () => {
  assert.equal(P.levelGain(0), 0);
  assert.equal(P.levelGain(100), 1);
  assert.equal(P.levelGain(P.DEFAULT_VOLUME), 0.25);
  assert.equal(P.levelGain(250), 1);
});

test('the recordings: every kind of both sets, presses and releases, inside the file', () => {
  const mp3 = fs.statSync(path.join(web, 'sounds', 'presses', 'presses.mp3')).size;
  assert.ok(mp3 > 20000 && mp3 < 600000, `presses.mp3 is ${mp3} bytes`);
  const end = Math.max(...BANK.clips.map(([s, l]) => s + l));
  // 128 kbit/s: the file holds at least as long as the last clip
  assert.ok(end <= mp3 * 8 / 128000 + 0.2);
  for (const set of P.SETS) {
    for (const kind of P.KINDS) {
      const k = BANK.sets[set][kind];
      assert.ok(k && k.down.length >= 2, `${set} ${kind}: presses`);
      assert.ok(k.up && k.up.length >= 1, `${set} ${kind}: releases`);
      for (const id of [...k.down, ...k.up]) {
        const clip = BANK.clips[id];
        assert.ok(clip && clip[1] > 0.01 && clip[1] < 0.3, `${set} ${kind} clip ${id}`);
      }
    }
  }
  const counts = P.countsOf(BANK);
  assert.equal(counts.length, 2);
  assert.equal(counts[0].length, P.KINDS.length);
});

test('the sources are listed, CC0 each', () => {
  const sources = fs.readFileSync(path.join(web, 'sounds', 'presses', 'SOURCES.md'), 'utf8');
  const rows = sources.split('\n').filter((l) => l.startsWith('| effects/'));
  assert.ok(rows.length >= 10);
  for (const r of rows) assert.match(r, /Freesound #\d+ .* \| CC0 1\.0 \|/);
});

test('switched off: nothing, and switching on again starts silent', () => {
  const p = new P.PressSounds({ base: 'http://localhost/', seed: 3 });
  p.bank = BANK;
  p.rules.setCounts(P.countsOf(BANK));
  const played = [];
  p.play = (s) => played.push(s);
  p.buffer = {};
  p.context = { state: 'running', currentTime: 0 };
  p.load = () => {};
  const players = [{ slot: 2, controller: 1 }];
  p.look({ 2: { buttons: 1 } }, players, 1, () => 0);
  assert.equal(played.length, 0, 'off: nothing');
  p.configure({ on: true, volume: 40 });
  p.look({ 2: { buttons: 1 } }, players, 1, () => 0);
  assert.equal(played.length, 0, 'the first look on: what is held makes no sound');
  p.look({ 2: { buttons: 0 } }, players, 1, () => 0);
  p.look({ 2: { buttons: 2 } }, players, 1, () => 0);
  assert.ok(played.length >= 2, 'then the release and the next press');
  const before = played.length;
  p.configure({ on: false });
  p.look({ 2: { buttons: 0 } }, players, 1, () => 0);
  assert.equal(played.length, before);
});

test('CryptoPad: one controller, nobody left out, every press and release heard', () => {
  const p = new P.PressSounds({ base: 'http://localhost/', seed: 11 });
  p.bank = BANK;
  p.rules.setCounts(P.countsOf(BANK));
  const played = [];
  p.play = (s) => played.push(s);
  p.buffer = {};
  p.context = { state: 'running', currentTime: 0 };
  p.load = () => {};
  p.configure({ on: true, volume: P.DEFAULT_VOLUME });
  const pad = (buttons, l2 = 0, r2 = 0) => ({ 0: { connected: true, buttons, l2, r2 } });
  const as = (controller) => [{ slot: 0, controller }];
  p.look(pad(0), as(1), -1, () => 0);
  // Cross, then its release, on a DualSense: the PlayStation set, from the middle
  p.look(pad(1), as(1), -1, () => 0);
  p.look(pad(0), as(1), -1, () => 0);
  // L2 pulled on an Xbox drawing: the Xbox set
  p.look(pad(0, 200), as(2), -1, () => 0);
  assert.deepEqual(played.map((s) => [s.slot, s.set, s.kind, s.edge]),
    [[0, 0, P.FACE, P.DOWN], [0, 0, P.FACE, P.UP], [0, 1, P.TRIGGER, P.DOWN]]);
  for (const s of played) assert.equal(s.pan, 0);
  // The DualShock 4 sounds as a PlayStation controller too
  assert.equal(P.setOfKind(4), 0);
});

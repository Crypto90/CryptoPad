// CryptoPad's controller drawing, for the OBS overlay and the panel alike.
//
// A free colour is drawn from CryptoPad's pictures (/pad/<folder>/), placed as its old pages placed
// them; a skin is drawn from its pictures (/sprite/<id>/<version>/<shape>/<name>.svg), stacked bottom
// first. Both show what is pressed: buttons, the triggers as far as they are pulled, the sticks
// where they are.

export const BITS = {
  cross: 1 << 0, circle: 1 << 1, square: 1 << 2, triangle: 1 << 3,
  left: 1 << 4, right: 1 << 5, up: 1 << 6, down: 1 << 7,
  l1: 1 << 8, r1: 1 << 9, l3: 1 << 10, r3: 1 << 11,
  options: 1 << 12, share: 1 << 13, touchpad: 1 << 14, home: 1 << 15,
};

/** Colours whose folder brings every picture; the others borrow all but body and face buttons from the white one. */
const COMPLETE = new Set(['PS5', 'PS5 (black)', 'PS5 (cosmic red)']);

/** The nearest of the PS4's and the Xbox controller's own colours to each free colour. */
export const NEAREST = {
  'PS5': { ds4: 'PS4 (white)', xb: 'Xbox (white)' },
  'PS5 (30th anniversary)': { ds4: 'PS4 (white)', xb: 'Xbox (white)' },
  'PS5 (black)': { ds4: 'PS4', xb: 'Xbox' },
  'PS5 (chroma indigo)': { ds4: 'PS4 (blue)', xb: 'Xbox (dracula)' },
  'PS5 (chroma pearl)': { ds4: 'PS4 (white)', xb: 'Xbox (white)' },
  'PS5 (chroma teal)': { ds4: 'PS4 (blue)', xb: 'Xbox (blue)' },
  'PS5 (cobalt blue)': { ds4: 'PS4 (blue)', xb: 'Xbox (blue)' },
  'PS5 (cosmic red)': { ds4: 'PS4 (red)', xb: 'Xbox' },
  'PS5 (galactic purple)': { ds4: 'PS4 (dracula)', xb: 'Xbox (dracula)' },
  'PS5 (gray camouflage)': { ds4: 'PS4', xb: 'Xbox' },
  'PS5 (nova pink)': { ds4: 'PS4 (dracula)', xb: 'Xbox (dracula)' },
  'PS5 (starlight blue)': { ds4: 'PS4 (blue)', xb: 'Xbox (blue)' },
  'PS5 (sterling silver)': { ds4: 'PS4 (white)', xb: 'Xbox (white)' },
  'PS5 (volcanic red)': { ds4: 'PS4 (red)', xb: 'Xbox' },
};

/** A free colour's name for people: "PS5 (cosmic red)" is "Cosmic Red", "PS5" is "White". */
export function colourName(c) {
  if (c === 'PS5') return 'White';
  return String(c).replace('PS5 (', '').replace(')', '').split(' ')
    .map((w) => (w ? w[0].toUpperCase() + w.slice(1) : w)).join(' ');
}

export const SHAPE_NAMES = { ds: 'PS5', ds4: 'PS4', xb: 'Xbox' };

/** The shape a controller is drawn as: chosen, or the one held (1 DualSense, 2 Xbox, 4 DualShock 4). */
export function shapeFor(chosen, kind) {
  if (chosen === 'ds' || chosen === 'ds4' || chosen === 'xb') return chosen;
  return kind === 4 ? 'ds4' : kind === 2 ? 'xb' : 'ds';
}

// Where each piece of a picture-drawn controller stands (x, y, w, h in the drawing's own pixels),
// which part of its picture shows (cx, cy; px, py while pressed), and how it moves:
//   show  only while its control is pressed     press  always, the pressed part while pressed
//   fade  as far as its trigger is pulled       stick  moved with its stick, pressed part when pushed in
// flip mirrors it, fit draws the whole picture into its place. From CryptoPad's old style sheets.
const PS5 = {
  w: 807, h: 651, base: 'base.png', travel: 22,
  parts: [
    { file: 'trigger.png', x: 94, y: 0, w: 111, h: 108, cx: 0, cy: 0, how: 'fade', on: 'l2' },
    { file: 'trigger.png', x: 602, y: 0, w: 111, h: 108, cx: 113, cy: 0, how: 'fade', on: 'r2' },
    { file: 'bumper.png', x: 93, y: 114, w: 110, h: 35, cx: 0, cy: 0, how: 'show', on: 'l1' },
    { file: 'bumper.png', x: 603, y: 114, w: 110, h: 35, cx: 0, cy: 0, how: 'show', on: 'r1', flip: true },
    { file: 'touchpad.png', x: 237, y: 118, w: 333, h: 177, cx: 0, cy: 0, how: 'show', on: 'touchpad' },
    { file: 'meta.png', x: 378, y: 356, w: 51, h: 40, cx: 0, cy: 0, how: 'show', on: 'home' },
    { file: 'back_start.png', x: 195, y: 140, w: 27, h: 57, cx: 0, cy: 0, how: 'show', on: 'share' },
    { file: 'back_start.png', x: 584, y: 140, w: 27, h: 57, cx: 28, cy: 0, how: 'show', on: 'options' },
    { file: 'button.png', x: 634, y: 301, w: 58, h: 58, cx: 0, cy: 0, px: 0, py: 59, how: 'press', on: 'cross' },
    { file: 'button.png', x: 696, y: 240, w: 58, h: 58, cx: 59, cy: 0, px: 59, py: 59, how: 'press', on: 'circle' },
    { file: 'button.png', x: 573, y: 239, w: 58, h: 58, cx: 118, cy: 0, px: 118, py: 59, how: 'press', on: 'square' },
    { file: 'button.png', x: 634, y: 178, w: 58, h: 58, cx: 177, cy: 0, px: 177, py: 59, how: 'press', on: 'triangle' },
    { file: 'face.png', x: 117, y: 196, w: 52, h: 63, cx: 0, cy: 68, how: 'show', on: 'up' },
    { file: 'face.png', x: 117, y: 277, w: 52, h: 63, cx: 54, cy: 68, how: 'show', on: 'down' },
    { file: 'face.png', x: 70, y: 243, w: 64, h: 52, cx: 108, cy: 68, how: 'show', on: 'left' },
    { file: 'face.png', x: 152, y: 242, w: 63, h: 52, cx: 175, cy: 68, how: 'show', on: 'right' },
    { file: 'stick.png', x: 220, y: 333, w: 100, h: 100, cx: 0, cy: 0, px: 102, py: 0, how: 'stick', on: 'l' },
    { file: 'stick.png', x: 487, y: 333, w: 100, h: 100, cx: 0, cy: 0, px: 102, py: 0, how: 'stick', on: 'r' },
  ],
};

const PS4 = {
  w: 806, h: 599, base: 'base.svg', travel: 22,
  parts: [
    { file: 'triggers.svg', x: 109, y: 0, w: 99, h: 90, cx: 0, cy: 0, how: 'fade', on: 'l2' },
    { file: 'triggers.svg', x: 598, y: 0, w: 99, h: 90, cx: 100.9, cy: 0, how: 'fade', on: 'r2' },
    { file: 'bumper.svg', x: 109, y: 94, w: 99, h: 22, cx: 0, cy: 0, how: 'show', on: 'l1' },
    { file: 'bumper.svg', x: 598, y: 94, w: 99, h: 22, cx: 0, cy: 0, how: 'show', on: 'r1', flip: true },
    { file: 'start.svg', x: 227, y: 142, w: 28, h: 46, cx: 0, cy: 0, how: 'show', on: 'share' },
    { file: 'start.svg', x: 551, y: 142, w: 28, h: 46, cx: 0, cy: 0, how: 'show', on: 'options' },
    { file: 'touchpad.svg', x: 272, y: 122, w: 262, h: 151, how: 'show', on: 'touchpad', fit: true },
    { file: 'meta.svg', x: 382, y: 341, w: 42, h: 42, how: 'show', on: 'home', fit: true },
    { file: 'buttons.svg', x: 623, y: 267, w: 56, h: 55, cx: 0, cy: 0, px: 0, py: 56, how: 'press', on: 'cross' },
    { file: 'buttons.svg', x: 681, y: 215, w: 56, h: 55, cx: 56, cy: 0, px: 56, py: 56, how: 'press', on: 'circle' },
    { file: 'buttons.svg', x: 571, y: 215, w: 56, h: 55, cx: 112, cy: 0, px: 112, py: 56, how: 'press', on: 'square' },
    { file: 'buttons.svg', x: 623, y: 166, w: 56, h: 55, cx: 168, cy: 0, px: 168, py: 56, how: 'press', on: 'triangle' },
    { file: 'face.svg', x: 136, y: 181, w: 36, h: 52, cx: 37, cy: 0, px: 37, py: 52, how: 'press', on: 'up' },
    { file: 'face.svg', x: 136, y: 255, w: 36, h: 52, cx: 0, cy: 0, px: 0, py: 52, how: 'press', on: 'down' },
    { file: 'face.svg', x: 92, y: 225, w: 52, h: 36, cx: 74.5, cy: 0, px: 74.5, py: 52, how: 'press', on: 'left' },
    { file: 'face.svg', x: 165, y: 225, w: 52, h: 36, cx: 126.5, cy: 0, px: 126.5, py: 52, how: 'press', on: 'right' },
    { file: 'sticks.svg', x: 228, y: 308, w: 94, h: 94, cx: 0, cy: 0, px: 96, py: 0, how: 'stick', on: 'l' },
    { file: 'sticks.svg', x: 484, y: 308, w: 94, h: 94, cx: 0, cy: 0, px: 96, py: 0, how: 'stick', on: 'r' },
  ],
};

const XBOX = {
  w: 750, h: 630, base: 'base.svg', travel: 22,
  parts: [
    { file: 'trigger.svg', x: 152, y: 0, w: 88, h: 121, cx: 0, cy: 0, how: 'fade', on: 'l2' },
    { file: 'trigger.svg', x: 510, y: 0, w: 88, h: 121, cx: 0, cy: 0, how: 'fade', on: 'r2', flip: true },
    { file: 'bumper.svg', x: 107, y: 129, w: 170, h: 61, cx: 0, cy: 0, how: 'show', on: 'l1' },
    { file: 'bumper.svg', x: 473, y: 129, w: 170, h: 61, cx: 0, cy: 0, how: 'show', on: 'r1', flip: true },
    { file: 'start-select.svg', x: 306, y: 264, w: 33, h: 33, cx: 0, cy: 0, how: 'show', on: 'share' },
    { file: 'start-select.svg', x: 414, y: 264, w: 33, h: 33, cx: 34.409, cy: 0, how: 'show', on: 'options' },
    { file: 'abxy.svg', x: 543, y: 300, w: 48, h: 48, cx: 0, cy: 0, px: 0, py: 48, dy: 5, how: 'press', on: 'cross' },
    { file: 'abxy.svg', x: 593, y: 250, w: 48, h: 48, cx: 49, cy: 0, px: 49, py: 48, dy: 5, how: 'press', on: 'circle' },
    { file: 'abxy.svg', x: 492, y: 250, w: 48, h: 48, cx: 98, cy: 0, px: 98, py: 48, dy: 5, how: 'press', on: 'square' },
    { file: 'abxy.svg', x: 543, y: 199, w: 48, h: 48, cx: 147.574, cy: 0, px: 147.574, py: 48, dy: 5, how: 'press', on: 'triangle' },
    { file: 'dpad.svg', x: 261, y: 345, w: 34, h: 56, cx: 36.659, cy: 0, how: 'show', on: 'up' },
    { file: 'dpad.svg', x: 261, y: 400, w: 34, h: 56, cx: 0, cy: 0, how: 'show', on: 'down' },
    { file: 'dpad.svg', x: 223, y: 383, w: 55, h: 35, cx: 0, cy: 93, how: 'show', on: 'left' },
    { file: 'dpad.svg', x: 278, y: 383, w: 55, h: 35, cx: 0, cy: 57, how: 'show', on: 'right' },
    { file: 'stick.svg', x: 144, y: 239, w: 83, h: 83, cx: 85, cy: 0, px: 0, py: 0, how: 'stick', on: 'l' },
    { file: 'stick.svg', x: 432, y: 352, w: 83, h: 83, cx: 85, cy: 0, px: 0, py: 0, how: 'stick', on: 'r' },
  ],
};

const LAYOUTS = { ds: PS5, ds4: PS4, xb: XBOX };

/** The folder of pictures a free colour is drawn from on a shape. */
export function padFolder(shape, colour) {
  if (shape === 'ds4' || shape === 'xb') {
    const near = NEAREST[colour] ? NEAREST[colour][shape] : '';
    return near || (shape === 'ds4' ? 'PS4' : 'Xbox');
  }
  return NEAREST[colour] ? colour : 'PS5';
}

function pictureUrl(shape, folder, file) {
  const own = shape !== 'ds' || file === 'base.png' || file === 'button.png' || COMPLETE.has(folder);
  return `url("/pad/${encodeURIComponent(own ? folder : 'PS5')}/${file}")`;
}

const DEAD = 0.12;

function tilt(x, y) {
  const vx = Math.max(-1, Math.min(1, (x || 0) / 32767));
  const vy = Math.max(-1, Math.min(1, (y || 0) / 32767));
  return Math.sqrt(vx * vx + vy * vy) < DEAD ? null : [vx, vy];
}

function div(cls) {
  const d = document.createElement('div');
  d.className = cls;
  return d;
}

/** A controller drawn: `drawing` is the server's answer (/api/drawing). Its natural size is w x h. */
export class Pad {
  constructor(drawing) {
    this.drawing = drawing;
    this.el = div('pad');
    this.inner = div('pad-inner');
    this.el.append(this.inner);
    if (drawing.kind === 'skin') this.buildSkin(drawing);
    else this.buildColour(drawing);
    this.inner.style.width = this.w + 'px';
    this.inner.style.height = this.h + 'px';
    this.last = null;
    this.update(null);
  }

  buildColour(d) {
    const layout = LAYOUTS[d.shape] || PS5;
    const folder = padFolder(d.shape, d.colour);
    this.w = layout.w;
    this.h = layout.h;
    this.travel = layout.travel;
    const base = div('pad-piece');
    Object.assign(base.style, { left: '0px', top: '0px', width: this.w + 'px', height: this.h + 'px',
      backgroundImage: pictureUrl(d.shape, folder, layout.base), backgroundSize: '100% 100%' });
    this.inner.append(base);
    this.pieces = layout.parts.map((part) => {
      const node = div('pad-piece');
      Object.assign(node.style, { left: part.x + 'px', top: part.y + 'px', width: part.w + 'px', height: part.h + 'px',
        backgroundImage: pictureUrl(d.shape, folder, part.file) });
      if (part.fit) Object.assign(node.style, { backgroundSize: 'contain', backgroundPosition: 'center' });
      this.inner.append(node);
      return { part, node };
    });
  }

  buildSkin(d) {
    this.w = 807;
    this.h = Math.round(807 * d.vb[3] / d.vb[2]);
    this.unit = this.w / d.vb[2];
    this.travel = d.travel * this.unit;
    this.layers = d.names.map((name) => {
      const img = document.createElement('img');
      img.className = 'pad-layer';
      img.alt = '';
      img.draggable = false;
      img.decoding = 'async';
      img.src = `/sprite/${encodeURIComponent(d.id)}/${d.version}/${d.shape}/${encodeURIComponent(name)}.svg`;
      this.inner.append(img);
      return { name, img };
    });
  }

  /** @param {{buttons:number,l2:number,r2:number,lx:number,ly:number,rx:number,ry:number}|null} p */
  update(p) {
    p = p || { buttons: 0, l2: 0, r2: 0, lx: 0, ly: 0, rx: 0, ry: 0 };
    const l = this.last;
    if (l && l.buttons === p.buttons && l.l2 === p.l2 && l.r2 === p.r2 && l.lx === p.lx && l.ly === p.ly
      && l.rx === p.rx && l.ry === p.ry) return;
    this.last = { buttons: p.buttons, l2: p.l2, r2: p.r2, lx: p.lx, ly: p.ly, rx: p.rx, ry: p.ry };
    const down = (name) => (p.buttons & (BITS[name] || 0)) !== 0;
    const move = (x, y) => {
      const t = tilt(x, y);
      return t ? `translate(${(t[0] * this.travel).toFixed(1)}px, ${(t[1] * this.travel).toFixed(1)}px)` : '';
    };
    if (this.layers) {
      for (const { name, img } of this.layers) {
        let shown = true;
        let opacity = '';
        let transform = '';
        if (name === 'press.l2' || name === 'press.r2') {
          const v = (name === 'press.l2' ? p.l2 : p.r2) || 0;
          shown = v > 2;
          opacity = String(v / 255);
        } else if (name.startsWith('press.')) shown = down(name.slice(6));
        else if (name === 'cap0' || name === 'cap0on') {
          shown = (name === 'cap0on') === down('l3');
          transform = move(p.lx, p.ly);
        } else if (name === 'cap1' || name === 'cap1on') {
          shown = (name === 'cap1on') === down('r3');
          transform = move(p.rx, p.ry);
        }
        img.style.visibility = shown ? 'visible' : 'hidden';
        img.style.opacity = opacity;
        img.style.transform = transform;
      }
      return;
    }
    for (const { part, node } of this.pieces) {
      const stick = part.how === 'stick';
      const pressed = stick ? down(part.on === 'l' ? 'l3' : 'r3') : (part.how === 'show' || part.how === 'press') && down(part.on);
      if (part.how === 'show') node.style.visibility = pressed ? 'visible' : 'hidden';
      if (part.how === 'fade') node.style.opacity = String(((part.on === 'l2' ? p.l2 : p.r2) || 0) / 255);
      if (!part.fit) {
        const x = pressed && part.px !== undefined ? part.px : part.cx || 0;
        const y = pressed && part.py !== undefined ? part.py : part.cy || 0;
        node.style.backgroundPosition = `${-x}px ${-y}px`;
      }
      node.style.top = (part.y + (pressed && part.dy ? part.dy : 0)) + 'px';
      let transform = part.flip ? 'scaleX(-1)' : '';
      if (stick) transform = move(part.on === 'l' ? p.lx : p.rx, part.on === 'l' ? p.ly : p.ry) || transform;
      node.style.transform = transform;
    }
  }

  /** Scales the controller to fit a box of this size (its own size: the natural one). */
  fit(width, height) {
    const k = Math.min(width / this.w, height / this.h);
    this.el.style.width = Math.round(this.w * k) + 'px';
    this.el.style.height = Math.round(this.h * k) + 'px';
    this.inner.style.transform = `scale(${k})`;
  }
}

/** The look's drawing for a shape, from the server. */
export async function fetchDrawing(shape, look, tryToken = '') {
  const q = new URLSearchParams({ shape, look });
  if (tryToken) q.set('try', tryToken);
  const r = await fetch('/api/drawing?' + q.toString(), { cache: 'no-store' });
  return r.json();
}

/** Server-sent events with a fallback: (event name, data) for each. */
export function listen(handlers) {
  const source = new EventSource('/events');
  for (const [name, fn] of Object.entries(handlers)) {
    source.addEventListener(name, (e) => {
      try {
        fn(JSON.parse(e.data));
      } catch (err) {
        /* a damaged event is skipped */
      }
    });
  }
  return source;
}

/**
 * Shapes as numbers. Reads what the drawing put on the page (paths, boxes, ovals, thick lines)
 * and turns each into outlines the light can be worked out for.
 */
export type Poly = Float32Array; // x, y, x, y ...

const ARGS: Record<string, number> = { M: 2, L: 2, H: 1, V: 1, C: 6, S: 4, Q: 4, T: 2, A: 7, Z: 0 };
const TOKEN = /([a-zA-Z])|([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)/g;

/** The numbers of an arc command, whose two flags may be written with nothing between them. */
function arcNumbers(text: string): number[] {
  const out: number[] = [];
  const num = /[\s,]*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)/y;
  const flag = /[\s,]*([01])/y;
  let at = 0;
  for (;;) {
    const r = out.length % 7 === 3 || out.length % 7 === 4 ? flag : num;
    r.lastIndex = at;
    const m = r.exec(text);
    if (!m) return out;
    out.push(Number(m[1]));
    at = r.lastIndex;
  }
}

/** Every command of a path with its numbers. */
export function commands(d: string): Array<[string, number[]]> {
  const out: Array<[string, number[]]> = [];
  for (const [, letter, rest] of d.matchAll(/([a-zA-Z])([^a-zA-Z]*(?:[eE][-+]?\d[^a-zA-Z]*)*)/g)) {
    const nums = letter!.toUpperCase() === 'A' ? arcNumbers(rest!) : [...rest!.matchAll(TOKEN)].map((m) => Number(m[0]));
    out.push([letter!, nums]);
  }
  return out;
}

/** A path as straight runs of points. `fine` is the longest a curve's piece may be. */
export function flatten(d: string, fine: number): Poly[] {
  const out: Poly[] = [];
  let run: number[] = [];
  let [x, y, sx, sy] = [0, 0, 0, 0];
  let [cx, cy] = [0, 0]; // the last control point, for S and T
  let last = '';
  const end = () => {
    if (run.length >= 4) out.push(Float32Array.from(run));
    run = [];
  };
  const to = (px: number, py: number) => {
    if (!run.length) run.push(x, y);
    run.push(px, py);
    [x, y] = [px, py];
  };
  const pieces = (length: number) => Math.min(24, Math.max(3, Math.ceil(length / fine)));
  const cubic = (x1: number, y1: number, x2: number, y2: number, x3: number, y3: number) => {
    const [x0, y0] = [x, y];
    const n = pieces(Math.hypot(x1 - x0, y1 - y0) + Math.hypot(x2 - x1, y2 - y1) + Math.hypot(x3 - x2, y3 - y2));
    for (let i = 1; i <= n; i++) {
      const t = i / n;
      const u = 1 - t;
      const [a, b, c, e] = [u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t];
      to(a * x0 + b * x1 + c * x2 + e * x3, a * y0 + b * y1 + c * y2 + e * y3);
    }
    [cx, cy] = [x2, y2];
  };
  const quad = (x1: number, y1: number, x2: number, y2: number) => {
    cubic(x + (2 / 3) * (x1 - x), y + (2 / 3) * (y1 - y), x2 + (2 / 3) * (x1 - x2), y2 + (2 / 3) * (y1 - y2), x2, y2);
    [cx, cy] = [x1, y1];
  };
  const arc = (rx0: number, ry0: number, tilt: number, large: number, sweep: number, x2: number, y2: number) => {
    let [rx, ry] = [Math.abs(rx0), Math.abs(ry0)];
    if (!rx || !ry || (x === x2 && y === y2)) return to(x2, y2);
    const phi = (tilt * Math.PI) / 180;
    const [cos, sin] = [Math.cos(phi), Math.sin(phi)];
    const [dx, dy] = [(x - x2) / 2, (y - y2) / 2];
    const [px, py] = [cos * dx + sin * dy, -sin * dx + cos * dy];
    const grow = (px * px) / (rx * rx) + (py * py) / (ry * ry);
    if (grow > 1) [rx, ry] = [rx * Math.sqrt(grow), ry * Math.sqrt(grow)];
    const under = Math.max(0, (rx * rx * ry * ry - rx * rx * py * py - ry * ry * px * px) / (rx * rx * py * py + ry * ry * px * px));
    const k = (large === sweep ? -1 : 1) * Math.sqrt(under);
    const [ux, uy] = [(k * rx * py) / ry, (-k * ry * px) / rx];
    const [mx, my] = [cos * ux - sin * uy + (x + x2) / 2, sin * ux + cos * uy + (y + y2) / 2];
    const from = Math.atan2((py - uy) / ry, (px - ux) / rx);
    let turn = Math.atan2((-py - uy) / ry, (-px - ux) / rx) - from;
    if (sweep && turn < 0) turn += 2 * Math.PI;
    if (!sweep && turn > 0) turn -= 2 * Math.PI;
    const n = pieces(Math.abs(turn) * Math.max(rx, ry));
    for (let i = 1; i <= n; i++) {
      const a = from + (turn * i) / n;
      const [ex, ey] = [rx * Math.cos(a), ry * Math.sin(a)];
      to(i === n ? x2 : mx + cos * ex - sin * ey, i === n ? y2 : my + sin * ex + cos * ey);
    }
  };
  for (const [letter, nums] of commands(d)) {
    let c = letter.toUpperCase();
    const rel = letter !== c;
    const count = ARGS[c];
    if (count === undefined) continue;
    if (c === 'Z') {
      if (run.length) to(sx, sy);
      end();
      [x, y] = [sx, sy];
      last = 'Z';
      continue;
    }
    for (let i = 0; i + count <= nums.length; i += count) {
      const a = nums.slice(i, i + count);
      const [ox, oy] = rel ? [x, y] : [0, 0];
      if (c === 'M') {
        end();
        [x, y] = [ox + a[0]!, oy + a[1]!];
        [sx, sy] = [x, y];
        c = 'L'; // more pairs after a move are lines
        last = 'M';
        continue;
      }
      if (c === 'L') to(ox + a[0]!, oy + a[1]!);
      else if (c === 'H') to(ox + a[0]!, y);
      else if (c === 'V') to(x, oy + a[0]!);
      else if (c === 'C') cubic(ox + a[0]!, oy + a[1]!, ox + a[2]!, oy + a[3]!, ox + a[4]!, oy + a[5]!);
      else if (c === 'S') cubic(last === 'C' ? 2 * x - cx : x, last === 'C' ? 2 * y - cy : y, ox + a[0]!, oy + a[1]!, ox + a[2]!, oy + a[3]!);
      else if (c === 'Q') quad(ox + a[0]!, oy + a[1]!, ox + a[2]!, oy + a[3]!);
      else if (c === 'T') quad(last === 'Q' ? 2 * x - cx : x, last === 'Q' ? 2 * y - cy : y, ox + a[0]!, oy + a[1]!);
      else if (c === 'A') arc(a[0]!, a[1]!, a[2]!, a[3]!, a[4]!, ox + a[5]!, oy + a[6]!);
      last = c === 'S' ? 'C' : c === 'T' ? 'Q' : c;
    }
  }
  end();
  return out;
}

const oval = (x: number, y: number, rx: number, ry: number) => `M${x - rx} ${y}a${rx} ${ry} 0 1 0 ${2 * rx} 0a${rx} ${ry} 0 1 0 ${-2 * rx} 0Z`;

/** Any drawn element's outline as a path, or '' for what has none (words, pictures). */
export function pathOfElement(el: Element): string {
  const n = (name: string) => parseFloat(el.getAttribute(name) ?? '0') || 0;
  switch (el.tagName) {
    case 'path':
      return el.getAttribute('d') ?? '';
    case 'circle':
      return n('r') > 0 ? oval(n('cx'), n('cy'), n('r'), n('r')) : '';
    case 'ellipse':
      return n('rx') > 0 && n('ry') > 0 ? oval(n('cx'), n('cy'), n('rx'), n('ry')) : '';
    case 'rect': {
      const [x, y, w, h] = [n('x'), n('y'), n('width'), n('height')];
      if (w <= 0 || h <= 0) return '';
      const r = Math.min(n('rx') || n('ry'), w / 2, h / 2);
      return r > 0
        ? `M${x + r} ${y}H${x + w - r}A${r} ${r} 0 0 1 ${x + w} ${y + r}V${y + h - r}A${r} ${r} 0 0 1 ${x + w - r} ${y + h}H${x + r}A${r} ${r} 0 0 1 ${x} ${y + h - r}V${y + r}A${r} ${r} 0 0 1 ${x + r} ${y}Z`
        : `M${x} ${y}H${x + w}V${y + h}H${x}Z`;
    }
    case 'polygon':
      return `M${el.getAttribute('points') ?? ''}Z`;
    case 'polyline':
      return `M${el.getAttribute('points') ?? ''}`;
    case 'line':
      return `M${n('x1')} ${n('y1')}L${n('x2')} ${n('y2')}`;
    default:
      return '';
  }
}

export interface Box { x0: number; y0: number; x1: number; y1: number }
export function boxOf(polys: Poly[], pad = 0): Box {
  const b = { x0: Infinity, y0: Infinity, x1: -Infinity, y1: -Infinity };
  for (const p of polys)
    for (let i = 0; i < p.length; i += 2) {
      b.x0 = Math.min(b.x0, p[i]!);
      b.x1 = Math.max(b.x1, p[i]!);
      b.y0 = Math.min(b.y0, p[i + 1]!);
      b.y1 = Math.max(b.y1, p[i + 1]!);
    }
  return { x0: b.x0 - pad, y0: b.y0 - pad, x1: b.x1 + pad, y1: b.y1 + pad };
}

export interface Field {
  /** How deep inside the shape each cell's middle is, in the shape's own units; under 0 outside. */
  data: Float32Array;
  w: number;
  h: number;
  /** The cells' area: their outer edges. */
  box: Box;
  /** The deepest it gets. */
  most: number;
}

/**
 * How deep inside a shape every point is. Not the plain distance to the nearest edge, which
 * has a ridge down the middle like a roof: every edge counts, the near ones most (the integral
 * of 1/r^3 along them), which gives the smooth swell of something moulded. It is exact against
 * a straight edge.
 */
export function depthField(polys: Poly[], cell: number): Field {
  const box = boxOf(polys, cell * 1.5);
  const w = Math.max(3, Math.ceil((box.x1 - box.x0) / cell));
  const h = Math.max(3, Math.ceil((box.y1 - box.y0) / cell));
  box.x1 = box.x0 + w * cell;
  box.y1 = box.y0 + h * cell;
  const data = new Float32Array(w * h);
  const seg: number[] = [];
  for (const p of polys) {
    const n = p.length / 2;
    for (let i = 0; i < n; i++) {
      const j = (i + 1) % n;
      const [ax, ay, bx, by] = [p[2 * i]!, p[2 * i + 1]!, p[2 * j]!, p[2 * j + 1]!];
      const len = Math.hypot(bx - ax, by - ay);
      if (len > 1e-6) seg.push(ax, ay, bx, by, (bx - ax) / len, (by - ay) / len);
    }
  }
  const wound = (x: number, y: number): boolean => {
    let wind = 0;
    for (let k = 0; k < seg.length; k += 6) {
      const [ax, ay, bx, by] = [seg[k]! - x, seg[k + 1]! - y, seg[k + 2]! - x, seg[k + 3]! - y];
      if (ay <= 0 === by <= 0) continue;
      const cross = ax * by - bx * ay;
      if (by > ay ? cross > 0 : cross < 0) wind += by > ay ? 1 : -1;
    }
    return wind !== 0;
  };
  // Where an outline crosses itself (a bent elbow, a fist), the pieces inside are no edge.
  const inside: boolean[] = [];
  const step = cell * 0.2;
  for (let k = 0; k < seg.length; k += 6) {
    const [mx, my] = [(seg[k]! + seg[k + 2]!) / 2, (seg[k + 1]! + seg[k + 3]!) / 2];
    const [nx, ny] = [-seg[k + 5]! * step, seg[k + 4]! * step];
    inside.push(wound(mx + nx, my + ny) && wound(mx - nx, my - ny));
  }
  const tiny = cell * cell * 0.01;
  let most = 0;
  for (let r = 0; r < h; r++) {
    const y = box.y0 + (r + 0.5) * cell;
    for (let c = 0; c < w; c++) {
      const x = box.x0 + (c + 0.5) * cell;
      let sum = 0;
      let wind = 0;
      for (let k = 0; k < seg.length; k += 6) {
        const ax = seg[k]! - x;
        const ay = seg[k + 1]! - y;
        const bx = seg[k + 2]! - x;
        const by = seg[k + 3]! - y;
        const ux = seg[k + 4]!;
        const uy = seg[k + 5]!;
        const off = ax * uy - ay * ux;
        const d2 = Math.max(off * off, tiny);
        const s0 = ax * ux + ay * uy;
        const s1 = bx * ux + by * uy;
        if (!inside[k / 6]) sum += (s1 / Math.sqrt(d2 + s1 * s1) - s0 / Math.sqrt(d2 + s0 * s0)) / d2;
        if (ay <= 0 !== by <= 0) {
          const cross = ax * by - bx * ay;
          if (by > ay ? cross > 0 : cross < 0) wind += by > ay ? 1 : -1;
        }
      }
      const deep = Math.sqrt(2 / Math.max(sum, 1e-12));
      const v = wind !== 0 ? deep : -deep;
      data[r * w + c] = v;
      if (v > most) most = v;
    }
  }
  return { data, w, h, box, most };
}

/** A thick line (a pipe, a handle): how deep inside it every point is. */
export function lineField(polys: Poly[], width: number, cell: number): Field {
  const box = boxOf(polys, width / 2 + cell * 1.5);
  const w = Math.max(3, Math.ceil((box.x1 - box.x0) / cell));
  const h = Math.max(3, Math.ceil((box.y1 - box.y0) / cell));
  box.x1 = box.x0 + w * cell;
  box.y1 = box.y0 + h * cell;
  const data = new Float32Array(w * h);
  for (let r = 0; r < h; r++)
    for (let c = 0; c < w; c++) {
      const x = box.x0 + (c + 0.5) * cell;
      const y = box.y0 + (r + 0.5) * cell;
      let near = Infinity;
      for (const p of polys)
        for (let i = 0; i + 3 < p.length; i += 2) {
          const [ax, ay] = [p[i]!, p[i + 1]!];
          const [dx, dy] = [p[i + 2]! - ax, p[i + 3]! - ay];
          const l2 = dx * dx + dy * dy;
          const k = l2 ? Math.min(1, Math.max(0, ((x - ax) * dx + (y - ay) * dy) / l2)) : 0;
          near = Math.min(near, (x - ax - k * dx) ** 2 + (y - ay - k * dy) ** 2);
        }
      data[r * w + c] = width / 2 - Math.sqrt(near);
    }
  return { data, w, h, box, most: width / 2 };
}

/** The triangles that cover a thick line, joints and ends included, all wound the same way so
 * none cancels another where they overlap. */
export function lineTriangles(polys: Poly[], width: number): number[] {
  const out: number[] = [];
  const r = width / 2;
  for (const p of polys) {
    for (let i = 0; i + 3 < p.length; i += 2) {
      const [ax, ay, bx, by] = [p[i]!, p[i + 1]!, p[i + 2]!, p[i + 3]!];
      const len = Math.hypot(bx - ax, by - ay) || 1;
      const [nx, ny] = [(-(by - ay) / len) * r, ((bx - ax) / len) * r];
      out.push(ax + nx, ay + ny, ax - nx, ay - ny, bx + nx, by + ny, bx + nx, by + ny, ax - nx, ay - ny, bx - nx, by - ny);
    }
    for (let i = 0; i < p.length; i += 2)
      for (let a = 0; a < 12; a++) {
        const [t0, t1] = [(a * Math.PI) / 6, ((a + 1) * Math.PI) / 6];
        out.push(p[i]!, p[i + 1]!, p[i]! + r * Math.cos(t0), p[i + 1]! + r * Math.sin(t0), p[i]! + r * Math.cos(t1), p[i + 1]! + r * Math.sin(t1));
      }
  }
  return out;
}

/** Triangles whose windings add up to a filled shape, holes and all (counted in the stencil). */
export function fanTriangles(polys: Poly[]): number[] {
  const out: number[] = [];
  for (const p of polys)
    for (let i = 2; i + 3 < p.length; i += 2) out.push(p[0]!, p[1]!, p[i]!, p[i + 1]!, p[i + 2]!, p[i + 3]!);
  return out;
}

/** Numbers as the half-size floats a graphics chip can smooth between. */
const F = new Float32Array(1);
const I = new Uint32Array(F.buffer);
export function halves(from: Float32Array): Uint16Array {
  const out = new Uint16Array(from.length);
  for (let i = 0; i < from.length; i++) {
    F[0] = from[i]!;
    const x = I[0]!;
    const sign = (x >>> 16) & 0x8000;
    const e = ((x >>> 23) & 0xff) - 112;
    out[i] = e <= 0 ? sign : e >= 31 ? sign | 0x7bff : sign | (e << 10) | ((x >>> 13) & 0x3ff);
  }
  return out;
}

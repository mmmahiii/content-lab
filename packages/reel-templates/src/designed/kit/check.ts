/**
 * Tries a style's own parts without a browser, before anything is drawn or saved: every part at many
 * moments, on a canvas that only measures. Finds what fails, text off the screen, too small, on other
 * text or under the narrator's words. Widths are each font's average, so only clear cases count.
 */
import { play, ready } from './play';
import type { Drawn } from './pen';
import { tamed } from './safe';
import type { ReelKit } from './types';

type M = [number, number, number, number, number, number];
const times = (m: M, n: M): M => [
  m[0] * n[0] + m[2] * n[1], m[1] * n[0] + m[3] * n[1],
  m[0] * n[2] + m[2] * n[3], m[1] * n[2] + m[3] * n[3],
  m[0] * n[4] + m[2] * n[5] + m[4], m[1] * n[4] + m[3] * n[5] + m[5],
];

function blind(widths: Record<string, [number, number]>): CanvasRenderingContext2D {
  let m: M = [1, 0, 0, 1, 0, 0];
  const held: M[] = [];
  const state: Record<string, unknown> = { font: '', letterSpacing: '0px', globalAlpha: 1 };
  const gradient = { addColorStop: () => undefined };
  const own: Record<string, unknown> = {
    save: () => held.push(m),
    restore: () => (m = held.pop() ?? m),
    translate: (x: number, y: number) => (m = times(m, [1, 0, 0, 1, x, y])),
    scale: (x: number, y: number) => (m = times(m, [x, 0, 0, y, 0, 0])),
    rotate: (r: number) => (m = times(m, [Math.cos(r), Math.sin(r), -Math.sin(r), Math.cos(r), 0, 0])),
    setTransform: (...n: number[]) => (m = n as M),
    getTransform: () => ({ a: m[0], b: m[1], c: m[2], d: m[3], e: m[4], f: m[5] }),
    createRadialGradient: () => gradient,
    createLinearGradient: () => gradient,
    measureText: (s: string) => {
      const [, px, name] = /([\d.]+)px "cl-([a-z0-9-]+)"/.exec(String(state.font)) ?? ['', '60', 'inter'];
      const [low, high] = widths[name!] ?? [0.5, 0.58];
      const letters = [...s];
      const each = letters.reduce((sum, c) => sum + (/[A-Z0-9]/.test(c) ? high : c === ' ' ? 0.26 : low), 0);
      return { width: each * Number(px) + letters.length * parseFloat(String(state.letterSpacing)) };
    },
  };
  return new Proxy(own, {
    get: (_, k) => own[k as string] ?? state[k as string] ?? (() => undefined),
    set: (_, k, v) => {
      state[k as string] = v;
      return true;
    },
  }) as unknown as CanvasRenderingContext2D;
}

export interface Found {
  part: string;
  /** broken: it doesn't run. look: it runs, and something is where it shouldn't be. */
  kind: 'broken' | 'look';
  what: string;
}

/** Node has no canvas, so nothing that stands for a shape either. */
const shapes = globalThis as { Path2D?: unknown };
shapes.Path2D ??= class {};

/** `band` gets the rows that the narrator's words take. */
export function check(kit: ReelKit, seconds: number, widths: Record<string, [number, number]>, each = 0.25, band?: number[]): Found[] {
  const found = new Map<string, Found>();
  const add = (part: string, kind: Found['kind'], what: string) => {
    const key = `${part}|${what.replace(/[\d.]+/g, '#').slice(0, 70)}`;
    if (found.size < 24 && !found.has(key)) found.set(key, { part, kind, what });
  };
  // Alone first, so that whoever mends it knows which part is meant.
  for (const [part, code] of Object.entries({ ...kit.parts, ...kit.shapes })) {
    try {
      tamed(code);
    } catch (e) {
      add(part, 'broken', (e as Error).message);
    }
  }
  if (found.size) return [...found.values()];
  let made: ReturnType<typeof ready>;
  try {
    made = ready(kit);
    const parts = made.fresh();
    for (const name of ['back', 'words', ...Object.keys(kit.shapes)])
      if (!parts[name]) add(name, 'broken', `there is no function called ${name}`);
  } catch (e) {
    add('shared', 'broken', `the parts together: ${(e as Error).message}`);
    return [...found.values()];
  }
  // Every word on screen comes from the reel: none is the uploaded video's, left behind in the code.
  const given = JSON.stringify([kit.shows, kit.says, '@yourpage']).toLowerCase().replace(/\s+/g, ' ');
  const sentences = kit.says.map((s) => s.words.map((w) => w.t).join(' ').toLowerCase()).join(' | ');
  for (let t = 0.02; t < seconds; t += each) {
    const texts: Array<Drawn & { part: string }> = [];
    play(
      made,
      kit,
      { ctx: blind(widths), family: (f) => `"cl-${f}"`, weight: () => 400, fonts: kit.fonts },
      { t, seconds, handle: '@yourpage' },
      {
        text: (part, d) => d.alpha > 0.25 && texts.push({ ...d, part }),
        wrong: (part, e) => add(part, 'broken', `at ${t.toFixed(1)} s: ${e.message}`),
      },
    );
    for (const d of texts) {
      const short = d.text.slice(0, 30);
      if (d.x0 < 20 || d.x1 > 1060 || d.y0 < 60 || d.y1 > 1860)
        add(d.part, 'look', `"${short}" runs off the screen (x ${Math.round(d.x0)} to ${Math.round(d.x1)}, y ${Math.round(d.y0)} to ${Math.round(d.y1)})`);
      const says = d.text.toLowerCase().trim();
      if (/\p{L}{2}/u.test(says) && !given.includes(JSON.stringify(says).slice(1, -1)) && !sentences.includes(says))
        add(d.part, 'broken', `writes "${short}", which is in none of its boxes: no words in the code`);
      if (d.size < 24 && d.part !== 'page') add(d.part, 'look', `"${short}" is only ${Math.round(d.size)} px high`);
    }
    // What the pen couldn't move apart.
    texts.forEach((d, i) => {
      for (const o of texts.slice(0, i)) {
        if (o.text === d.text || o.part === 'words' || d.part === 'words' || Math.min(o.alpha, d.alpha) < 0.5) continue;
        const across = Math.min(o.x1, d.x1) - Math.max(o.x0, d.x0);
        const down = Math.min(o.y1, d.y1) - Math.max(o.y0, d.y0);
        if (across > 0.3 * Math.min(o.x1 - o.x0, d.x1 - d.x0) && down > 0.3 * Math.min(o.y1 - o.y0, d.y1 - d.y0))
          add(d.part, 'look', `"${d.text.slice(0, 30)}" is written on top of "${o.text.slice(0, 30)}"`);
      }
    });
    const said = texts.filter((d) => d.part === 'words');
    for (const w of band ? said : []) band!.splice(0, 2, Math.min(band![0] ?? w.y0, w.y0), Math.max(band![1] ?? w.y1, w.y1));
    for (const d of texts) {
      if (d.part === 'words') continue;
      const hit = said.find((w) => Math.min(w.x1, d.x1) - Math.max(w.x0, d.x0) > 24 && Math.min(w.y1, d.y1) - Math.max(w.y0, d.y0) > 10);
      if (hit) add(d.part, 'look', `"${d.text.slice(0, 30)}" lies under the narrator's words`);
    }
  }
  return [...found.values()];
}

import { describe, expect, it } from 'vitest';
import { check } from './check';
import { pen, said } from './pen';
import { compiled, tamed } from './safe';
import type { ReelKit } from './types';

const run = (code: string, ...args: unknown[]) => compiled(code, ['f']).fresh().f?.(...args);

describe('code written by an AI', () => {
  it('runs plain drawing code as it was meant', () => {
    const code = `const A = 2; const twice = ({ x, y = 1 }) => x * A + y;
      function f(list, o) { let s = 0; for (const x of list) { if (x > 2) continue; s += twice({ x }); }
      const { a: [first, ...rest], ...more } = o; const k = 'x'; const m = { [k]: 1, 'b c': 2, s };
      return \`\${s}|\${first}|\${rest.length}|\${Object.keys(more)}|\${m[k] + m['b c']}|\${[...list].map((v, i) => v * i).join(',')}|\${Math.max(1, 2)}\`; }`;
    expect(run(code, [1, 2, 3], { a: [7, 8, 9], z: 1 })).toBe('8|7|2|z|3|0,2,6|2');
  });

  it('can make its own lists, maps and sets', () => {
    expect(run(`function f() { return [new Array(3).fill(0).length, new Array(1, 2).length, new Set([1, 1, 2]).size, new Map([['a', 5]]).get('a')].join(); }`)).toBe('3,2,2,5');
  });

  it.each([
    'fetch("http://localhost:3000")',
    'window.location',
    'globalThis',
    'document.title',
    'process.exit()',
    'eval("1")',
    'Function("return 1")()',
    'k$key("x")',
  ])('cannot reach %s', (what) => {
    expect(() => run(`function f() { return ${what}; }`)).toThrow();
  });

  it.each([
    '(() => 1).constructor("return 1")()',
    '[]["constructor"]',
    '[]["const" + "ructor"]',
    '(() => { const { constructor: c } = []; return c; })()',
    '(() => { const k = ["constr", "uctor"].join(""); const { [k]: c } = []; return c; })()',
    '({}).__proto__',
    'f.call(null)',
    'this',
    'import("fs")',
    '/a/.test("a")',
    'new Date()',
    'class {}',
  ])('refuses %s', (what) => {
    expect(() => run(`function f() { return ${what}; }`)).toThrow();
  });

  it('never hangs', () => {
    for (const loop of ['while (true) {}', 'for (;;);', 'do { } while (1)', 'const g = () => g(); g()'])
      expect(() => run(`function f() { ${loop} }`)).toThrow();
  });

  it('keeps nothing from one frame to the next', () => {
    const made = compiled('let n = 0; function f() { return ++n; }', ['f']);
    expect([made.fresh().f!(), made.fresh().f!()]).toEqual([1, 1]);
  });

  it('says where it went wrong', () => {
    expect(() => tamed('const a = 1;\nconst b = class {};')).toThrow(/line 2/);
  });
});

it('counts a number up the way it is written', () => {
  expect(said('£1,234.50', 1000)).toBe('£1,000.00');
  expect(said('40%', 12.6)).toBe('13%');
  expect(said('many', 3)).toBe('many');
});

describe('the check before a style is saved', () => {
  const kit = (shape: string): ReelKit => ({
    parts: {
      shared: '',
      back: "function back(p) { p.rect(0, 0, 1080, 1920, { fill: '#000000' }); }",
      words: 'function words(p, t, w) { p.say(w, t, 540, 400, { size: 60 }); }',
      page: '',
    },
    shapes: { one: `function one(p, t, d) { ${shape} }` },
    fonts: ['inter'],
    shows: [
      { at: 0, until: 2, kind: 'one', d: { value: '12', num: 12, label: 'hours', note: '', also: '', items: [], hit: 1, seconds: 2, index: 0, seed: 1 } },
    ],
    says: [{ words: [{ t: 'Twelve hours.', at: 0, key: false }], also: '', at: 0, seconds: 2, first: true, last: true }],
  });
  it('gives every frame its own copy of the picture', () => {
    const one = kit("d.items.pop(); if (d.items.length !== 1) throw 0; p.text(d.value, 540, 900, { size: 200 });");
    one.shows[0].d.items = ['a', 'b'] as never;
    check(one, 2, { inter: [0.48, 0.59] });
    expect(one.shows[0].d.items).toHaveLength(2);
  });
  const found = (shape: string) => check(kit(shape), 2, { inter: [0.48, 0.59] });

  it('moves text apart that would just touch', () => {
    const tag = "p.text(d.also, 540, 900, { size: 50 }); p.text(d.label, 540, 944, { size: 26 });";
    const seen: Array<{ y0: number; y1: number }> = [];
    const ctx = new Proxy({} as Record<string, unknown>, {
      get: (o, k) =>
        o[k as string] ??
        (k === 'getTransform' ? () => ({ a: 1, b: 0, c: 0, d: 1, e: 0, f: 0 }) : k === 'measureText' ? () => ({ width: 100 }) : () => undefined),
    }) as unknown as CanvasRenderingContext2D;
    const p = pen({ ctx, family: (f) => f, weight: () => 400, fonts: ['inter'], seen: (d) => seen.push(d) });
    p.text('سجدة', 540, 900, { size: 50 });
    p.text('DAYS', 540, 944, { size: 26 });
    expect(seen[1]!.y0).toBeGreaterThan(seen[0]!.y1);
    // Two in a row: the one pushed down by the number doesn't land on the next.
    p.text('28', 540, 1400, { size: 200 });
    p.text('فبراير', 540, 1485, { size: 50 });
    p.text('FEBRUARY', 540, 1535, { size: 26 });
    expect(seen[3]!.y0).toBeGreaterThan(seen[2]!.y1);
    expect(seen[4]!.y0).toBeGreaterThan(seen[3]!.y1);
    // Far enough away already: it stays where it was put.
    p.text('FAR', 540, 1200, { size: 26 });
    expect(seen[5]!.y1).toBeCloseTo(1200 + 26 * 0.39);
    expect(found(tag)).toEqual([]);
  });

  it('says which rows the words take', () => {
    const band: number[] = [];
    check(kit(''), 2, { inter: [0.48, 0.59] }, 0.5, band);
    expect(band[0]).toBeGreaterThan(340);
    expect(band[1]).toBeLessThan(460);
  });

  it('has a current that closes in on itself', () => {
    const p = pen({ ctx: {} as CanvasRenderingContext2D, family: (f) => f, weight: () => 400, fonts: ['inter'] });
    // As much goes into a place as comes out of it: threads that follow it don't bundle up.
    const e = 0.5;
    const turn = (x: number, y: number) => p.flow(x, y, { scale: 200, seed: 3 });
    let [x, y] = [500, 900];
    for (let i = 0; i < 50; i++) [x, y] = [x + Math.cos(turn(x, y)) * e, y + Math.sin(turn(x, y)) * e];
    expect(Number.isFinite(x + y)).toBe(true);
    expect(turn(500, 900)).toBe(turn(500, 900));
    expect(Math.abs(turn(500, 900) - turn(501, 900))).toBeLessThan(0.3);
  });

  it('finds text on top of other text', () => {
    expect(found("p.text(d.value, 540, 900, { size: 60 }); p.text(d.label, 540, 900, { size: 60 });").map((f) => f.what).join()).toContain('on top of');
  });

  it('passes what is fine', () => {
    expect(found('p.text(p.count(d, t), 540, 1000, { size: 200 }); p.text(d.label, 540, 1200, { caps: true });')).toEqual([]);
  });
  it.each([
    ['p.text(d.label, 540, 400, { size: 60 });', /under the narrator/],
    ['p.text(d.label, 1060, 900, { size: 60 });', /off the screen/],
    ['p.text(d.label, 540, 900, { size: 12 });', /px high/],
    ["p.text('from the video', 540, 900, {});", /none of its boxes/],
    ['p.circle(d.nothing, 1, 1, {});', /not a number/],
    ["p.text(d.label, 540, 900, { font: 'comic' });", /kit's fonts/],
    ["p.rect(0, 0, 9, 9, { fill: 'url(http://x)' });", /isn't a colour/],
  ])('finds %s', (shape, what) => {
    expect(found(shape).map((f) => f.what).join()).toMatch(what);
  });
});

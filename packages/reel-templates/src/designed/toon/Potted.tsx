/**
 * Plants people keep, by name: a fern looks like a fern and an orchid like an orchid, because a
 * reel about one is nothing without it. Each stands in its pot, the pot is where a face goes, and
 * all of them hang when they are thirsty (`k.sag`, 0 fresh to 1 wilted) and stand up again after.
 */
import React from 'react';
import { blend, down, oval, up, type Kit, type Thing } from './kit';

type N = React.ReactNode;
type Pt = [number, number];
const GREEN = '#4fa65a';
const DRY = '#a98a45';
const RAD = Math.PI / 180;

/** Leaves lose their colour as they dry out. */
const alive = (k: Kit, c: string, by = 0.5) => blend(c, DRY, Math.max(0, k.sag) * by);

const T = (h: number, top: (k: Kit) => N, more: { w?: number; pot?: string; front?: (k: Kit) => N; small?: boolean } = {}): Thing => {
  const potted = (k: Kit) => {
    // The first colour named is the pot's when a second one is, or else the leaves'.
    const c = k.c(1, more.pot ?? '#e08a5b');
    return more.small ? <>{k.p('M-56 -112H56L42 0H-42Z', c)}{k.box(-64, -128, 128, 28, 8, up(c, 0.1))}{k.dk('M20 -100H54L42 0H16Z', 0.13)}</>
      : <>{k.p('M-74 -150H74L54 0H-54Z', c)}{k.box(-82, -166, 164, 34, 8, up(c, 0.1))}{k.dk('M26 -132H71L54 0H20Z', 0.13)}</>;
  };
  return {
    w: more.w ?? 260, h,
    draw: (k) => <>{top(k)}{potted(k)}{more.front?.(k) ?? null}</>,
    face: more.small ? { y: -62, size: 92, on: more.pot ?? '#e08a5b', half: 54, arm: 74 } : { y: -86, size: 124, on: more.pot ?? '#e08a5b', half: 74, arm: 100 },
    grip: [0, more.small ? -56 : -74],
  };
};

/** A stem that leaves at `a` degrees from upright and bends over by `bend` on its way. */
function stem(x: number, y: number, a: number, len: number, bend: number, n = 9): { pts: Pt[]; dir: number[] } {
  const pts: Pt[] = [[x, y]];
  const dir = [a];
  for (let i = 1; i <= n; i++) {
    const d = a + bend * (i / n) ** 1.3;
    const [px, py] = pts[i - 1]!;
    pts.push([px + Math.sin(d * RAD) * (len / n), py - Math.cos(d * RAD) * (len / n)]);
    dir.push(d);
  }
  return { pts, dir };
}
const along = (pts: Pt[]) => `M${pts.map((p) => `${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join('L')}`;

/** How far something hangs over: a little by nature, right over when it is thirsty. */
const over = (k: Kit, a: number, own: number, i = 0) => (a < 0 ? -1 : 1) * (own + k.sag * (165 - Math.abs(a) - own * 0.5)) + 2.2 * Math.sin(k.t * 1.3 + i * 1.9);

/** A strap of a leaf along a stem: fat in the middle, pointed at the end. */
function blade(k: Kit, key: React.Key, x: number, y: number, a: number, len: number, wide: number, bend: number, c: string, rib?: string): N {
  const { pts, dir } = stem(x, y, a, len, bend, 10);
  const side = (s: number) => pts.map(([px, py], i) => {
    const w = wide * Math.sin(Math.min(1, 0.18 + (i / 10) * 0.95) * Math.PI) ** 0.8 * (i === 10 ? 0 : 1);
    return [px + s * Math.cos(dir[i]! * RAD) * w, py + s * Math.sin(dir[i]! * RAD) * w] as Pt;
  });
  return <React.Fragment key={key}>{k.p(`${along(side(-1))}L${side(1).reverse().map((p) => `${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join('L')}Z`, c, 0.8)}{rib ? k.s(along(pts.slice(0, 9)), rib, 3.4) : null}</React.Fragment>;
}

/** A frond: a rib with leaflets down both sides, smaller towards the tip, browner there when dry. */
function frond(k: Kit, key: React.Key, a: number, len: number, bend: number, c: string): N {
  const n = 13;
  const { pts, dir } = stem(a * 0.32, -158, a, len, bend, n);
  const part = (from: number, to: number) => {
    let d = '';
    for (let i = from; i <= to; i++) {
      const [x, y] = pts[i]!;
      const l = 42 * Math.sin(Math.min(1, 0.3 + (i / n) * 0.72) * Math.PI) ** 0.7 + 7;
      for (const s of [-1, 1]) {
        const at = (dir[i]! + s * 62) * RAD;
        const ex = x + Math.sin(at) * l;
        const ey = y - Math.cos(at) * l;
        const nx = Math.cos(at) * l * 0.34;
        const ny = Math.sin(at) * l * 0.34;
        d += `M${x.toFixed(1)} ${y.toFixed(1)}Q${((x + ex) / 2 + nx).toFixed(1)} ${((y + ey) / 2 + ny).toFixed(1)} ${ex.toFixed(1)} ${ey.toFixed(1)}Q${((x + ex) / 2 - nx).toFixed(1)} ${((y + ey) / 2 - ny).toFixed(1)} ${x.toFixed(1)} ${y.toFixed(1)}Z`;
      }
    }
    return d;
  };
  const dry = Math.round(n * (1 - 0.45 * Math.max(0, k.sag)));
  return (
    <React.Fragment key={key}>
      {k.p(part(1, Math.min(n, dry)), c, 0.55)}
      {dry < n ? k.p(part(dry + 1, n), blend(c, '#a86f35', 0.75), 0.55) : null}
      {k.s(along(pts), down(c, 0.3), 5)}
    </React.Fragment>
  );
}

const PETALS = (k: Kit, x: number, y: number, n: number, r: number, wide: number, c: string, turn = 0): N => Array.from({ length: n }, (_, i) => (
  <g key={i} transform={`translate(${x.toFixed(1)} ${y.toFixed(1)}) rotate(${(turn + (i * 360) / n).toFixed(1)})`}>{k.e(0, -r * 0.62, wide, r * 0.5, i % 2 ? c : up(c, 0.1), 0.6)}</g>
));

/** Stems with a flower on each, and leaves at the foot of them. */
const flowers = (h: number, stems: Array<[number, number]>, head: (k: Kit, x: number, y: number, dir: number, i: number) => N, leaf: Array<[number, number, number]>, more: Parameters<typeof T>[2] = {}): Thing => T(h, (k) => {
  const g = alive(k, GREEN);
  return (
    <>
      {leaf.map(([a, len, wide], i) => blade(k, `l${i}`, a * 0.3, -152, a, len, wide, over(k, a, 24, i), i % 2 ? g : up(g, 0.13), down(g, 0.16)))}
      {stems.map(([a, len], i) => {
        const { pts, dir } = stem(a * 0.7, -152, a, len, over(k, a, 6, i) * (0.35 + 0.65 * k.sag), 9);
        const end = pts[9]!;
        return <React.Fragment key={i}>{k.s(along(pts), down(g, 0.08), 9)}{head(k, end[0], end[1], dir[9]!, i)}</React.Fragment>;
      })}
    </>
  );
}, more);

const round = (k: Kit, x: number, y: number, dir: number, body: N) => <g transform={`translate(${x.toFixed(1)} ${y.toFixed(1)}) rotate(${dir.toFixed(1)})`}>{body}</g>;

export const POTTED: Record<string, Thing> = {
  fern: T(470, (k) => {
    const g = alive(k, k.c(0, GREEN), 0.32);
    const all: Array<[number, number, number]> = [[-8, 300, 34], [30, 296, 40], [-40, 300, 44], [62, 280, 46], [-66, 276, 48], [14, 270, 60], [-22, 264, 66], [88, 236, 40], [-90, 232, 42], [46, 214, 76], [-50, 208, 78]];
    return all.map(([a, len, own], i) => frond(k, i, a, len, over(k, a, own, i), i % 3 === 0 ? down(g, 0.1) : i % 3 === 1 ? g : up(g, 0.14)));
  }, { w: 400 }),
  tulips: flowers(440, [[-20, 236], [4, 272], [26, 226]], (k, x, y, d, i) => {
    const c = k.c(0, '#ff5a5f');
    return round(k, x, y, d, <>{k.p('M-31 -8C-40 -44 -34 -66 -27 -76L-10 -56L0 -80L10 -56L27 -76C34 -66 40 -44 31 -8C20 12 -20 12 -31 -8Z', i === 1 ? up(c, 0.12) : c)}{k.s('M-10 -52C-15 -34 -13 -14 -8 -2M10 -52C15 -34 13 -14 8 -2', down(c, 0.18), 4)}</>);
  }, [[-34, 200, 17], [34, 206, 17], [-10, 170, 15], [14, 178, 15]]),
  orchid: flowers(470, [[-12, 290], [16, 262]], (k, _x, _y, _d, i) => {
    const c = k.c(0, '#e27ad0');
    const a = [-12, 16][i]!;
    const { pts } = stem(a * 0.7, -152, a, [290, 262][i]!, over(k, a, 6, i) * (0.35 + 0.65 * k.sag), 9);
    return <>{[5, 6, 7, 8, 9].map((n) => { const [px, py] = pts[n]!; const s = 1.16 - (n - 5) * 0.11; const at = px + (n % 2 ? 22 : -22) * s; return <g key={n} transform={`translate(${at.toFixed(1)} ${py.toFixed(1)}) scale(${s})`}>{PETALS(k, 0, 0, 5, 36, 15, c)}{k.e(0, 6, 9, 11, '#ffe08a', 0.5)}{k.p('M-9 8Q0 26 9 8Q0 14 -9 8Z', down(c, 0.3), 0.5)}</g>; })}</>;
  }, [[-74, 150, 25], [72, 156, 25], [-46, 120, 24], [44, 124, 24]]),
  sunflower: flowers(520, [[3, 290]], (k, x, y, d) => {
    const c = k.c(0, '#ffc93c');
    return round(k, x, y, d * 0.8, <>{PETALS(k, 0, 0, 14, 92, 15, c)}{k.e(0, 0, 42, 42, '#6b4226')}{k.e(0, 0, 25, 25, '#8a5a3b', 0.4)}</>);
  }, [[-62, 128, 30], [60, 134, 30]]),
  daisies: flowers(400, [[-26, 190], [-4, 236], [20, 204], [42, 160]], (k, x, y, d) => round(k, x, y, d, <>{PETALS(k, 0, 0, 10, 42, 9, k.c(0, '#fffdf6'))}{k.e(0, 0, 15, 15, '#ffc93c', 0.6)}</>), [[-58, 120, 14], [54, 124, 14], [-18, 110, 13], [16, 104, 13]]),
  roses: flowers(430, [[-24, 206], [2, 258], [28, 212]], (k, x, y, d) => {
    const c = k.c(0, '#d7263d');
    return round(k, x, y, d, <>{k.e(0, -20, 37, 33, c)}{k.p('M-35 -26C-24 -2 24 -2 35 -26C36 8 -36 8 -35 -26Z', up(c, 0.1), 0.7)}{k.s('M-4 -22c10 -8 18 4 6 9s-24 -5 -15 -17s31 -8 29 9', down(c, 0.28), 4.5)}</>);
  }, [[-64, 110, 22], [62, 112, 22], [-34, 150, 20], [36, 146, 20]]),
  daffodils: flowers(420, [[-20, 208], [4, 248], [26, 200]], (k, x, y, d) => round(k, x, y, d + 14, <>{PETALS(k, 0, 0, 6, 50, 17, k.c(0, '#ffd84d'))}{k.e(0, 0, 21, 21, '#ff9d3c', 0.8)}{k.e(0, 0, 12, 12, '#d9772a', 0.4)}</>), [[-30, 190, 11], [32, 196, 11], [-8, 176, 11], [12, 184, 11]]),
  lavender: flowers(420, [[-34, 196], [-18, 232], [0, 254], [18, 230], [34, 200]], (k, x, y, d) => round(k, x, y, d, <>{[0, 1, 2, 3, 4].map((n) => <React.Fragment key={n}>{k.e(n % 2 ? 7 : -7, 24 - n * 17, 12, 10, n % 2 ? k.c(0, '#8e6bd8') : up(k.c(0, '#8e6bd8'), 0.14), 0.5)}</React.Fragment>)}</>), [[-50, 130, 8], [48, 134, 8], [-22, 120, 8], [24, 124, 8]]),
  succulent: T(240, (k) => {
    const g = alive(k, k.c(0, '#7cc4a0'));
    const ring = (n: number, r: number, w: number, turn: number, c: string) => Array.from({ length: n }, (_, i) => { const a = -90 + (180 * i) / (n - 1) + turn; return <g key={`${n}${i}`} transform={`translate(0 -122) rotate(${(a * (1 + 0.25 * k.sag)).toFixed(1)})`}>{k.p(`M0 0C${-w} ${-r * 0.4} ${-w} ${-r * 0.8} 0 ${-r}C${w} ${-r * 0.8} ${w} ${-r * 0.4} 0 0Z`, c, 0.7)}</g>; });
    return <>{ring(7, 104, 30, 0, down(g, 0.12))}{ring(6, 84, 27, 0, g)}{ring(4, 60, 24, 0, up(g, 0.16))}</>;
  }, { w: 210, small: true }),
  aloe: T(330, (k) => {
    const g = alive(k, k.c(0, '#5fb287'));
    return ([[-58, 170, 16], [56, 176, 16], [-34, 206, 17], [32, 212, 17], [-10, 226, 18], [12, 196, 17]] as Array<[number, number, number]>).map(([a, len, w], i) => blade(k, i, a * 0.4, -116, a, len, w, over(k, a, -14, i) * 0.8, i % 2 ? g : up(g, 0.12), up(g, 0.3)));
  }, { w: 220, small: true }),
  'snake-plant': T(470, (k) => {
    const g = alive(k, k.c(0, '#3f8a5a'));
    return ([[-18, 260, 19], [14, 300, 20], [-4, 316, 20], [26, 236, 18], [-30, 208, 17], [6, 230, 19]] as Array<[number, number, number]>).map(([a, len, w], i) => <React.Fragment key={i}>{blade(k, 'e', a * 1.5, -152, a * 0.6, len, w, over(k, a, 0, i) * 0.75, '#d9d36a')}{blade(k, 'm', a * 1.5, -154, a * 0.6, len * 0.95, w * 0.64, over(k, a, 0, i) * 0.75, g, up(g, 0.25))}</React.Fragment>);
  }, { w: 230 }),
  'spider-plant': T(390, (k) => {
    const g = alive(k, k.c(0, '#6cb865'));
    return <>{([[-14, 250], [16, 256], [-38, 256], [40, 250], [-62, 240], [64, 244], [-84, 206], [86, 210], [2, 220], [-26, 200], [28, 196]] as Array<[number, number]>).map(([a, len], i) => blade(k, i, a * 0.3, -154, a, len, 11, over(k, a, 74, i), i % 2 ? g : up(g, 0.12), '#f2f6d8'))}</>;
  }, { w: 340 }),
  monstera: T(480, (k) => {
    const g = alive(k, k.c(0, '#2f8f5a'));
    return ([[-52, 200, 1], [50, 206, 1], [-20, 262, 1.1], [24, 268, 1.08], [-84, 150, 0.82], [82, 154, 0.84]] as Array<[number, number, number]>).map(([a, len, s], i) => {
      const { pts, dir } = stem(a * 0.3, -154, a, len, over(k, a, 18, i), 9);
      const [x, y] = pts[9]!;
      const c = i % 2 ? g : up(g, 0.12);
      return <React.Fragment key={i}>{k.s(along(pts), down(g, 0.12), 8)}<g transform={`translate(${x.toFixed(1)} ${y.toFixed(1)}) rotate(${(dir[9]! + (a < 0 ? -24 : 24)).toFixed(1)}) scale(${s})`}>{k.p('M0 14C-30 26 -66 6 -64 -26L-34 -30L-68 -42C-66 -64 -56 -80 -46 -90L-24 -62L-36 -100C-22 -114 -8 -120 0 -126C8 -120 22 -114 36 -100L24 -62L46 -90C56 -80 66 -64 68 -42L34 -30L64 -26C66 6 30 26 0 14Z', c)}{k.s('M0 12V-108M0 -20L-40 -34M0 -20L40 -34M0 -54L-28 -76M0 -54L28 -76', up(c, 0.24), 3.6)}</g></React.Fragment>;
    });
  }, { w: 460 }),
  ivy: T(300, (k) => {
    const g = alive(k, k.c(0, '#4a9a55'));
    const leaf = (x: number, y: number, a: number, s: number, n: number) => <g key={`f${n}`} transform={`translate(${x.toFixed(1)} ${y.toFixed(1)}) rotate(${a + 4 * Math.sin(k.t * 1.4 + n)}) scale(${s})`}>{k.p('M0 0C-30 -8 -34 -34 -18 -40C-12 -54 12 -54 18 -40C34 -34 30 -8 0 0Z', n % 2 ? g : up(g, 0.15), 0.8)}</g>;
    return <>{([[-60, -176, -40], [-24, -200, -12], [16, -206, 10], [56, -178, 44], [-6, -172, 0]] as Array<[number, number, number]>).map(([x, y, a], n) => leaf(x, y, a, 1.35, n))}</>;
  }, {
    w: 260, front: (k) => {
      const g = alive(k, k.c(0, '#4a9a55'));
      return ([[-84, -168, 176], [92, -168, 150]] as Array<[number, number, number]>).map(([x, y, len], j) => <React.Fragment key={j}>{k.s(`M${x * 0.8} ${y}Q${x * 1.25} ${y + 20} ${x * 1.08} ${y + len}`, down(g, 0.2), 6)}{[0.16, 0.36, 0.56, 0.76, 0.96].map((q, n) => <g key={n} transform={`translate(${(x * (1 + 0.22 * Math.sin(q * 3))).toFixed(1)} ${(y + len * q).toFixed(1)}) rotate(${(n % 2 ? 104 : -112) + 5 * Math.sin(k.t * 1.3 + n + j)}) scale(0.92)`}>{k.p('M0 0C-24 -6 -28 -28 -14 -34C-10 -46 10 -46 14 -34C28 -28 24 -6 0 0Z', n % 2 ? g : up(g, 0.15), 0.8)}</g>)}</React.Fragment>);
    },
  }),
  basil: T(330, (k) => {
    const g = alive(k, k.c(0, '#55ad4e'));
    const stems: Array<[number, number]> = [[-34, 150], [-14, 180], [8, 192], [30, 160], [50, 118], [-54, 112]];
    return stems.map(([a, len], i) => { const { pts } = stem(a * 0.4, -116, a, len, over(k, a, 8, i) * (0.3 + 0.7 * k.sag), 6); return <React.Fragment key={i}>{k.s(along(pts), down(g, 0.12), 6)}{[2, 4, 6].map((n) => { const [x, y] = pts[n]!; return [-1, 1].map((s) => <g key={`${n}${s}`} transform={`translate(${x.toFixed(1)} ${y.toFixed(1)}) rotate(${s * (58 + 40 * k.sag) - (n === 6 ? s * 26 : 0)}) scale(${0.72 + n * 0.05})`}>{k.p('M0 4C-24 -8 -26 -40 0 -58C26 -40 24 -8 0 4Z', (n + s) % 4 === 1 ? up(g, 0.16) : g, 0.8)}</g>); })}</React.Fragment>; });
  }, { w: 260, small: true }),
  bonsai: T(330, (k) => {
    const g = alive(k, k.c(0, '#3f8f55'));
    const puff = (x: number, y: number, s: number, i: number) => <g key={i} transform={`translate(${x} ${y + 26 * k.sag}) scale(${s})`}>{k.p('M-72 14C-96 4 -86 -30 -60 -30C-56 -58 -14 -62 -2 -44C16 -64 58 -54 58 -28C88 -30 94 6 70 14Z', i % 2 ? g : up(g, 0.12))}{k.f(oval(-22, -28, 20, 8), up(g, 0.3), 0.6)}</g>;
    return <>{k.p('M-22 -60C-30 -110 26 -122 6 -168C-2 -190 -40 -196 -64 -214L-56 -226C-26 -212 10 -212 24 -190C40 -214 62 -222 84 -232L92 -220C62 -206 44 -186 40 -160C44 -116 6 -106 22 -60Z', '#8a5a3b')}{puff(-78, -216, 0.86, 0)}{puff(92, -232, 0.8, 1)}{puff(8, -262, 1.02, 2)}</>;
  }, { w: 300, small: true }),
  'venus-flytrap': T(330, (k) => {
    const g = alive(k, '#6dbb58');
    const c = k.c(0, '#e8475c');
    return ([[-46, 134], [44, 142], [-14, 190], [16, 176]] as Array<[number, number]>).map(([a, len], i) => {
      const { pts, dir } = stem(a * 0.4, -116, a, len, over(k, a, 14, i), 7);
      const [x, y] = pts[7]!;
      const wide = 24 + 15 * Math.max(0, Math.sin(k.t * 2.1 + i * 1.7));
      const jaw = (s: number) => <g transform={`rotate(${s * wide})`}>{k.p(`M0 0C${s * 34} -10 ${s * 40} -52 ${s * 8} -66C${s * 2} -44 0 -22 0 0Z`, g)}{k.f(`M${s * 3} -8C${s * 20} -16 ${s * 24} -44 ${s * 8} -56C${s * 4} -40 ${s * 3} -24 ${s * 3} -8Z`, c)}{k.s([0, 1, 2, 3].map((n) => `M${s * (4 + n * 0.6)} ${-20 - n * 12}l${-s * 12} -7`).join(''), '#f2f6d8', 4)}</g>;
      return <React.Fragment key={i}>{k.s(along(pts), down(g, 0.1), 9)}<g transform={`translate(${x.toFixed(1)} ${y.toFixed(1)}) rotate(${dir[7]!.toFixed(1)}) scale(1.12)`}>{jaw(-1)}{jaw(1)}</g></React.Fragment>;
    });
  }, { w: 260, small: true }),
  bamboo: T(470, (k) => {
    const g = alive(k, k.c(0, '#6fb04e'));
    return <>{([[-34, 270, -3], [0, 316, 1], [32, 246, 4]] as Array<[number, number, number]>).map(([x, len, a], i) => <g key={i} transform={`translate(${x} -150) rotate(${a + k.sag * a * 5})`}>{Array.from({ length: 5 }, (_, n) => <React.Fragment key={n}>{k.box(-10, -(n + 1) * (len / 5), 20, len / 5 - 3, 6, n % 2 ? g : up(g, 0.12))}</React.Fragment>)}{[1, 2, 3, 4, 5].map((n) => <React.Fragment key={`l${n}`}>{blade(k, n, 0, -n * (len / 5) + 4, (n % 2 ? 1 : -1) * 52, 74, 9, over(k, n % 2 ? 52 : -52, 30, n + i), up(g, 0.1))}</React.Fragment>)}</g>)}</>;
  }, { w: 230 }),
  'money-plant': T(430, (k) => {
    const g = alive(k, '#5cb85c');
    return ([[-56, 170], [-30, 226], [-4, 254], [24, 232], [52, 176]] as Array<[number, number]>).map(([a, len], i) => { const { pts } = stem(a * 0.3, -152, a, len, over(k, a, 10, i) * (0.4 + 0.6 * k.sag), 8); return <React.Fragment key={i}>{k.s(along(pts), down(g, 0.1), 7)}{[3, 5, 8].map((n) => { const [x, y] = pts[n]!; const s = n === 8 ? 0 : n % 2 ? 24 : -24; return <React.Fragment key={n}>{k.e(x + s, y, 25, 25, k.c(0, '#ffc93c'))}{k.words('£', x + s - 16, y - 18, 32, 36, { max: 32, fill: '#a8690c', always: true })}</React.Fragment>; })}</React.Fragment>; });
  }, { w: 280 }),
};

/** A stall with buckets of cut flowers along its counter, and room in the middle to stand something. */
POTTED['flower-stall'] = {
  w: 700, h: 720, face: { y: -150, size: 220, on: '#8fb8a0', half: 300 },
  draw: (k) => {
    const bunch = (x: number, y: number, c: string, i: number, s = 1): N => (
      <g key={i} transform={`translate(${x} ${y}) scale(${s})`}>
        {([[-30, -96], [0, -118], [30, -98], [-15, -76], [16, -74]] as Pt[]).map(([a, b], n) => <React.Fragment key={n}>{k.s(`M${a} ${b}L${a * 0.3} -40`, '#4f9b43', 6)}{PETALS(k, a, b, 6, 25, 9, n % 2 ? up(c, 0.12) : c, i * 20)}{k.e(a, b, 8, 8, '#ffe08a', 0.5)}</React.Fragment>)}
        {k.p('M-36 -58H36L27 0H-27Z', '#b9c4cc')}{k.dk('M10 -58H36L27 0H8Z', 0.12)}
      </g>
    );
    const cs = ['#ff7aa8', '#ffc93c', '#b46be0', '#ff8a5a', '#fffdf6', '#e8475c'];
    return (
      <>
        {k.box(-320, -640, 22, 640, 5, '#a9743f')}{k.box(298, -640, 22, 640, 5, '#a9743f')}
        {[-262, -178, 178, 262].map((x, i) => bunch(x, -292, cs[i]!, i, 1.05))}
        {k.box(-330, -300, 660, 300, 8, k.c(1, '#8fb8a0'))}{k.f('M-330 -300H330V-276H-330Z', up(k.c(1, '#8fb8a0'), 0.25))}
        {[0, 1, 2, 3, 4, 5, 6].map((i) => <React.Fragment key={i}>{k.p(`M${-350 + i * 100} -720H${-250 + i * 100}V-600Q${-300 + i * 100} -552 ${-350 + i * 100} -600Z`, i % 2 ? '#fffdf6' : k.c(0, '#e27a9a'))}</React.Fragment>)}
        {k.words(k.says ?? 'FLOWERS', -200, -240, 400, 110, { font: 'permanent-marker', max: 84, fill: k.on_(k.c(1, '#8fb8a0')) })}
        {[-268, 268].map((x, i) => bunch(x, 0, cs[4 + i]!, 4 + i, 1.25))}
      </>
    );
  },
};

export const POTTED_ALSO: Record<string, string> = {
  'bouquet-of-roses': 'bouquet', 'bunch-of-roses': 'bouquet', 'bunch-of-flowers': 'bouquet', 'bunch-of-tulips': 'bouquet', 'bouquet-of-flowers': 'bouquet', 'bouquet-of-tulips': 'bouquet',
  'flower-shop-stall': 'flower-stall', 'plant-stall': 'flower-stall', 'florist-stall': 'flower-stall', 'flower-cart': 'flower-stall', 'flower-stand': 'flower-stall',
  tulip: 'tulips', 'pot-of-tulips': 'tulips', orchids: 'orchid', sunflowers: 'sunflower', daisy: 'daisies', chamomile: 'daisies', 'rose-bush': 'roses', 'potted-rose': 'roses', daffodil: 'daffodils',
  narcissus: 'daffodils', 'boston-fern': 'fern', bracken: 'fern', 'areca-palm': 'fern', succulents: 'succulent', echeveria: 'succulent', 'jade-plant': 'succulent', 'aloe-vera': 'aloe', agave: 'aloe', yucca: 'aloe',
  sansevieria: 'snake-plant', 'mother-in-laws-tongue': 'snake-plant', 'swiss-cheese-plant': 'monstera', 'cheese-plant': 'monstera', 'rubber-plant': 'monstera', philodendron: 'monstera', 'peace-lily': 'monstera',
  pothos: 'ivy', 'devils-ivy': 'ivy', 'trailing-plant': 'ivy', 'hanging-plant': 'ivy', vine: 'ivy', herbs: 'basil', herb: 'basil', mint: 'basil', parsley: 'basil', coriander: 'basil', 'herb-pot': 'basil', 'basil-plant': 'basil',
  'bonsai-tree': 'bonsai', flytrap: 'venus-flytrap', 'fly-trap': 'venus-flytrap', 'carnivorous-plant': 'venus-flytrap', 'lucky-bamboo': 'bamboo', 'money-tree': 'money-plant', hyacinth: 'lavender', hyacinths: 'lavender', bluebells: 'lavender', lily: 'daffodils', lilies: 'daffodils', geranium: 'roses', geraniums: 'roses', chrysanthemum: 'daisies', marigold: 'daisies', marigolds: 'daisies',
  'spiderplant': 'spider-plant', 'potted-plant': 'plant', 'pot-plant': 'plant', 'plant-in-a-pot': 'plant', 'potted-cactus': 'cactus',
};

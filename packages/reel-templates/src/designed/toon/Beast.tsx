/**
 * The animals, drawn with the same pen as the people. One skeleton for everything on four legs
 * (haunches and chest that sink when it sits, legs that find the ground by themselves), one for
 * birds, and a head that turns, blinks and feels like the cast's do. Sea creatures, insects and
 * made-up beings are in Oddities.tsx.
 */
import React from 'react';
import { clamp, joint, lerp, limbLine, mix, pathOf, shade, tintUp, tube, turn, type Pt } from './rig';
import { blend, down, oval, up, type Kit } from './kit';
import type { BeastPose, Bird, Creature, Face, Four } from './creatures';
import { Oddity } from './Oddities';
import { PLAIN_EYES, PlainEye } from './PlainEye';
import { useVisualStyle } from '../Style';

const TAU = Math.PI * 2;
const sin = Math.sin;
const cos = Math.cos;
const DEG = Math.PI / 180;

export interface BeastView {
  c: Creature;
  k: Kit;
  f: BeastPose;
  /** Its own colours: coat, pale parts. */
  coat?: string;
  accent?: string;
  /** Seconds since the scene began, for breathing, blinking and tails. */
  since: number;
  /** How far along the ground it has come, in its own units, so feet don't skate. */
  gone: number;
  seed: number;
}

export const Beast: React.FC<BeastView> = (v) => {
  const c = v.c;
  if (c.family === 'four') return <Quad {...v} c={c} />;
  if (c.family === 'bird') return <Fowl {...v} c={c} />;
  return <Oddity {...v} c={c} />;
};

/** A dyed coat: the usual colours moved to the colour asked for, pale parts still pale. */
export function coloursOf(usual: readonly [string, string, string, string], coat?: string, accent?: string): [string, string, string, string] {
  // An accent by itself is for what they have on: nobody asks for a rat with an orange chin.
  if (!coat) return [...usual];
  return [coat, accent ?? blend(usual[1], up(coat, 0.7), 0.25), blend(shade(coat, 0.42), usual[2], 0.2), usual[3]];
}

/** Shapes that belong together: one outline round the lot, no lines where they join. */
function united(k: Kit, parts: string[], fill: string, w = 1): React.ReactNode {
  const line = k.line(fill, 2 * w);
  return (
    <>
      {'stroke' in line ? parts.map((d, i) => <path key={`o${i}`} d={d} fill={k.lit(fill)} {...line} />) : null}
      {parts.map((d, i) => <path key={i} d={d} fill={k.lit(fill)} />)}
    </>
  );
}

/** Where a foot is in its step: planted and sliding back, then lifted and swung forward. */
function pace(phase: number, stride: number, lift: number): Pt {
  const q = ((phase % 1) + 1) % 1;
  if (q < 0.56) return [lerp(stride, -stride, q / 0.56), 0];
  const s = (q - 0.56) / 0.44;
  return [lerp(-stride, stride, s * s * (3 - 2 * s)), -lift * sin(s * Math.PI)];
}

const between = (a: Pt, b: Pt, q: number): Pt => [lerp(a[0], b[0], q), lerp(a[1], b[1], q)];

/** Where the haunches, the chest and the head are. */
function quadBones(c: Four, f: BeastPose, since: number, gone: number, seed: number) {
  const breath = 1 + 0.014 * sin(since * 2.3 + seed);
  const shiver = f.shiver * 2.2 * sin(since * 61);
  const R = 100 * c.face.size;

  // ---- the bones ----
  const L = c.leg;
  const stand = { h: [-c.len / 2, -(L + c.rh * 0.72)] as Pt, c: [c.len / 2, -(L + c.rc * 0.72)] as Pt };
  const sat = { h: [-c.len * 0.34 - c.rh * 0.1, -c.rh * 0.94] as Pt, c: [c.len * 0.2, -(L * 0.98 + c.rc * 0.92 + c.len * 0.12)] as Pt };
  const lain = { h: [-c.len * 0.48, -c.rh * 0.86] as Pt, c: [c.len * 0.5, -c.rc * 0.9] as Pt };
  const pt = between;
  let H = pt(pt(stand.h, sat.h, f.sit), lain.h, f.lie);
  let C = pt(pt(stand.c, sat.c, f.sit), lain.c, f.lie);
  const bob = f.stride && f.hz ? (f.gallop ? 0.12 * L * sin((gone / Math.max(1, stepOf(c, f))) * TAU) : 0.03 * L * sin((gone / Math.max(1, stepOf(c, f))) * TAU * 2)) : 0;
  C = [C[0] + shiver, C[1] + bob - Math.max(0, f.arch) * c.rc * 0.2 + Math.max(0, -f.arch) * L * 0.62];
  H = [H[0], H[1] - bob * 0.7 - Math.max(0, f.arch) * c.rh * 0.25];
  if (f.rear > 0.01) {
    // Up on the back legs: the whole spine turns about the hips.
    const to = turn(C, H, -72 * f.rear + (f.sit ? 18 * f.rear : 0));
    C = to;
  }
  const rc = c.rc * breath;
  const rh = c.rh * (1 + 0.1 * f.sit);

  const na = (c.neckA + 14 * f.sit - 26 * f.rear) * DEG;
  const n0: Pt = [C[0] + rc * 0.42, C[1] - rc * 0.42];
  let head: Pt = [n0[0] + (c.neck + R * 0.42) * cos(na), n0[1] - (c.neck + R * 0.42) * sin(na)];
  // Down to the ground to eat, or resting on the front paws asleep.
  const floor = -R * 0.62;
  const reach = Math.min(1, Math.max(0, f.hy) / 1000);
  if (f.hy > 100) head = pt(head, [C[0] + rc * 0.7 + Math.min(c.neck, L * 0.9 + rc) * 0.62 + R * 0.4, Math.max(floor, C[1] - rc)], reach);
  if (f.lie > 0 && f.hy <= 100) head = pt(head, [C[0] + rc * 0.74 + R * 0.3 + c.neck * 0.3, lerp(-R * 1.1 - c.neck * 0.62, floor, f.curl)], f.lie * (c.neck > 150 ? 0.55 : 0.9));
  head = [head[0] + f.hx * (R / 66) + shiver, head[1] + (f.hy <= 100 ? f.hy * (R / 66) : 0) + bob * 0.5];
  return { shiver, R, L, stand, H, C, rc, rh, n0, head };
}

const Quad: React.FC<BeastView & { c: Four }> = ({ c, k, f, coat, accent, since, gone, seed }) => {
  const [base, pale, dark, inner] = coloursOf(c.colours, coat, accent);
  const { shiver, R, L, stand, H, C, rc, rh, n0, head } = quadBones(c, f, since, gone, seed);
  const pt = between;

  // ---- body, neck and head ----
  const ang = Math.atan2(C[1] - H[1], C[0] - H[0]);
  const ux: Pt = [cos(ang), sin(ang)];
  const nx: Pt = [sin(ang), -cos(ang)]; // up from the spine
  const len = Math.hypot(C[0] - H[0], C[1] - H[1]);
  const on = (a: number, b: number): Pt => [H[0] + ux[0] * a + nx[0] * b, H[1] + ux[1] * a + nx[1] * b];
  const back = f.arch > 0 ? rh * 0.62 * f.arch : -rh * 0.05 + f.arch * rh * 0.4;
  const belly = -(c.coat === 'patches' || c.family !== 'four' ? 0.16 : 0.04) * rc;
  const P = (p: Pt) => pathOf(p[0], p[1]);
  const body = `M${P(on(0, rh))}C${P(on(len * 0.34, rh + back))} ${P(on(len * 0.66, rc + back))} ${P(on(len, rc))}C${P(on(len + rc * 0.62, rc))} ${P(on(len + rc * 1.02, rc * 0.52))} ${P(on(len + rc * 1.02, 0))}C${P(on(len + rc * 1.02, -rc * 0.58))} ${P(on(len + rc * 0.5, -rc))} ${P(on(len, -rc))}C${P(on(len * 0.66, -rc * 0.96 + belly))} ${P(on(len * 0.34, -rh * 0.8))} ${P(on(0, -rh))}C${P(on(-rh * 0.62, -rh))} ${P(on(-rh * 1.02, -rh * 0.5))} ${P(on(-rh * 1.02, 0))}C${P(on(-rh * 1.02, rh * 0.56))} ${P(on(-rh * 0.56, rh))} ${P(on(0, rh))}Z`;
  const nw = Math.min(rc * 1.5, R * (c.neck > 120 ? 1.02 : 1.36));
  const bendy: Pt = [lerp(n0[0], head[0], 0.55) + (c.neck > 120 ? c.neck * 0.1 : 0), lerp(n0[1], head[1], 0.45)];
  const neck = tube(limbLine(n0, bendy, head, 0.6), nw * (c.neck > 120 ? 1.2 : 1.05), nw * (c.neck > 120 ? 0.6 : 0.86), -1);

  // ---- legs ----
  const fw = c.legW;
  const cycle = gone / Math.max(1, stepOf(c, f));
  const phases = f.gallop ? [0, 0.12, 0.5, 0.62] : [0, 0.5, 0.75, 0.25]; // front near, front far, back near, back far
  const stride = f.stride * L * 0.42 * (f.gallop ? 1.25 : 1);
  const lift = f.lift * L;
  const airy = f.gallop && !f.hz;
  const foot = (i: number): Pt => {
    const front = i < 2;
    const far = i % 2 === 1;
    const gap = (front ? c.rc : c.rh) * 0.34 * (far ? 1 : -1);
    let p: Pt;
    if (front) {
      p = pt([stand.c[0] + gap + rc * 0.1, 0], [C[0] + rc * 0.34 + gap * 0.7, 0], f.sit);
      p = pt(p, [C[0] + rc * 0.9 + L * 0.42 + gap * 0.5, -2], f.lie);
      if (f.arch < 0) p = [p[0] - f.arch * L * 0.9, 0];
    } else {
      p = pt([stand.h[0] + gap - rh * 0.12, 0], [H[0] + rh * 0.95 + gap * 0.5, 0], f.sit);
      p = pt(p, [H[0] + rh * 1.02 + gap * 0.4, 0], f.lie);
    }
    if (f.stride && f.lie < 0.5) {
      if (airy) p = [p[0] + (front ? 1 : -1) * L * 0.5, -L * 0.3];
      else {
        const s = pace(cycle + phases[i]!, stride, lift);
        p = [p[0] + s[0], p[1] + s[1]];
      }
    } else if (f.stride) p = [p[0], p[1] - lift * 0.4 * (1 + sin(since * 9 + i * 1.7))];
    if (front && f.rear > 0.01) p = pt(p, [C[0] + rc * 1.1 + (far ? 14 : 0), C[1] + rc * 0.6], f.rear);
    // The front paw goes where it is wanted: a wave, a swipe, a push.
    if (front && f.pk > 0 && (!far || f.rear > 0.3)) p = pt(p, [C[0] + rc * 0.6 + f.px * L * 0.9 + (far ? 20 : 0), C[1] + rc * 0.4 + L * 0.5 - f.py * L * 0.9], f.pk);
    return p;
  };
  const legs = (i: number): { line: ReturnType<typeof limbLine>; end: Pt; knee: Pt } => {
    const front = i < 2;
    const p = foot(i);
    const root: Pt = front ? [C[0] + (i % 2 ? rc * 0.3 : -rc * 0.02), C[1] + rc * 0.28] : [H[0] + (i % 2 ? rh * 0.3 : -rh * 0.02), H[1] + rh * 0.2];
    const ankle: Pt = [p[0], p[1] - fw[1] * 0.42];
    const reachy = Math.max(L + (front ? rc : rh) * 0.5, 40) * 0.53;
    const q = joint(root, ankle, reachy, reachy, front ? (f.lie > 0.4 ? -1 : 1) : -1);
    return { line: limbLine(root, q.j, q.end, front ? 0.5 : 0.66), end: q.end, knee: q.j };
  };
  const drawLeg = (i: number) => {
    const far = i % 2 === 1;
    const front = i < 2;
    if (f.lie > 0.86 && f.curl > 0.8) return null;
    const { line, end } = legs(i);
    const own = legColour(c, base, pale, dark);
    const tone = far ? shade(own, 0.2) : own;
    const upper = far ? shade(front || c.coat !== 'panda' ? (c.coat === 'panda' ? dark : base) : dark, 0.2) : c.coat === 'panda' ? dark : base;
    const w0 = fw[0] * (front ? 1 : 1.12);
    const t = tube(line, w0, fw[1], k.L.from);
    const shoe = c.foot === 'hoof' ? 0.86 : 1.01;
    const fill = k.lit(upper);
    const sock = tube(line, w0, fw[1], k.L.from, 0.62, 1);
    const fx = end[0];
    const fy = end[1];
    return (
      <g key={i}>
        <path d={t.body} fill={fill} {...k.line(upper)} />
        {far ? null : <path d={tube(line, w0 + k.ink.w * 2.6, w0 + k.ink.w * 1.6, -1, 0, 0.3).body} fill={fill} />}
        {tone !== upper ? <path d={sock.body} fill={k.lit(tone)} /> : null}
        <path d={tube(line, w0, fw[1], k.L.from, far ? 0 : 0.46).dark} fill={shade(fill, 0.13)} />
        {c.coat === 'tiger' || c.coat === 'zebra' ? rungs(line, w0, fw[1], k.lit(dark)) : null}
        {shoe < 1 ? (
          k.p(pathOf('M', fx - fw[1] * 0.5, fy - fw[1] * 0.18, 'L', fx + fw[1] * 0.52, fy - fw[1] * 0.18, 'L', fx + fw[1] * 0.72, fy + fw[1] * 0.42, 'L', fx - fw[1] * 0.62, fy + fw[1] * 0.42, 'Z'), far ? shade('#4a3a3a', 0.2) : '#4a3a3a')
        ) : (
          <>
            {k.p(pathOf('M', fx - fw[1] * 0.56, fy + fw[1] * 0.42, 'C', fx - fw[1] * 0.72, fy - fw[1] * 0.4, fx + fw[1] * 0.5, fy - fw[1] * 0.62, fx + fw[1] * 0.96, fy + fw[1] * 0.06, 'Q', fx + fw[1] * 1.08, fy + fw[1] * 0.42, fx + fw[1] * 0.8, fy + fw[1] * 0.42, 'Z'), tone)}
            {c.foot === 'paw' && fw[1] > 16 ? <path d={pathOf('M', fx + fw[1] * 0.36, fy + fw[1] * 0.38, 'v', -fw[1] * 0.26, 'M', fx + fw[1] * 0.66, fy + fw[1] * 0.38, 'v', -fw[1] * 0.24)} stroke={shade(k.lit(tone), 0.36)} strokeWidth={Math.max(1.6, k.ink.w * 0.7)} strokeLinecap="round" fill="none" /> : null}
          </>
        )}
      </g>
    );
  };

  // ---- the tail ----
  const swing = f.tailW * sin(since * f.tailHz * TAU + seed) + (f.stride ? 4 * sin(since * 8) : 0);
  const root: Pt = on(-rh * 0.82, rh * 0.34);
  const tail = <Tail k={k} c={c} at={root} base={base} pale={pale} dark={dark} lift={f.tailA} swing={swing} since={since} seed={seed} wrap={Math.max(f.curl, f.sit * (c.tail === 'cat' || c.tail === 'bushy' ? 0.75 : 0))} low={-c.legW[1] * 0.4} />;

  const wide = `${body} ${neck.body}`;
  const wool = c.coat === 'wool';
  const spin = f.spin ? `rotate(${f.spin.toFixed(2)} 0 ${(-(L * (1 - f.lie) + c.rc) * (Math.abs(f.spin) > 40 ? 0.86 : 0.6)).toFixed(1)})` : undefined;
  const headTurn = f.pitch + (f.lie && f.curl ? 6 : 0);
  const thigh = f.sit > 0.05 || f.lie > 0.05 ? Math.max(f.sit, f.lie) : 0;
  const haunch: Pt = [H[0] + rh * 0.36, H[1] + rh * 0.14];
  const furry = c.coat === 'panda' ? dark : base;

  return (
    <g transform={`scale(${(1 - f.squash * 0.6).toFixed(4)} ${(1 + f.squash).toFixed(4)})`}>
      <g transform={spin}>
        {f.sit > 0.4 || f.curl > 0.3 ? null : tail}
        {c.wings ? <Wing k={k} at={[C[0] - rc * 0.1, C[1] - rc * 0.5]} size={rc * 2.3} flap={f.flap * sin(since * f.flapHz * TAU)} fill={shade(inner, 0.16)} bone={dark} far /> : null}
        {drawLeg(3)}
        {drawLeg(1)}
        {f.sit > 0.4 || f.curl > 0.3 ? tail : null}
        {c.neck > 150 && c.face.mane === 'horse' ? <Mane k={k} from={n0} to={head} bend={bendy} w={nw} fill={dark} since={since} blow={f.stride} /> : null}
        {united(k, wool ? [cloud(H, C, rh, rc), neck.body] : [body, neck.body], base)}
        {k.within(wool ? cloud(H, C, rh, rc) + neck.body : wide, (
          <>
            {marks(k, c, { on, len, rh, rc, base, pale, dark, n0, head, nw })}
            {/* pale underneath, and the shadow side of it all */}
            {wool || c.coat === 'panda' || c.coat === 'patches' || c.coat === 'zebra' ? null : <path d={`M${P(on(-rh * 0.3, -rh * 1.2))}C${P(on(len * 0.3, -rh * 0.5))} ${P(on(len * 0.8, -rc * 0.62))} ${P(on(len + rc * 0.62, -rc * 0.1))}L${P(on(len + rc * 0.86, rc * 0.5))}L${P(on(len + rc * 1.3, -rc * 1.4))}Z`} fill={k.lit(pale)} opacity={0.92} />}
            <path d={`M${P(on(-rh * 1.3, -rh * 0.28))}C${P(on(len * 0.3, -rh * 0.78))} ${P(on(len * 0.7, -rc * 0.72))} ${P(on(len + rc * 1.2, -rc * 0.36))}L${P(on(len + rc * 1.3, -rc * 1.6))}L${P(on(-rh * 1.3, -rh * 1.6))}Z`} fill="#1c1440" opacity={0.15} />
            <ellipse cx={head[0] - R * 0.05} cy={head[1] + R * 0.72} rx={R * 0.95} ry={R * 0.36} fill="#1c1440" opacity={c.neck > 150 ? 0 : 0.16} />
            <path d={`M${P(on(rh * 0.1, rh * 0.86))}C${P(on(len * 0.34, rh + back - rh * 0.14))} ${P(on(len * 0.6, rc + back - rc * 0.14))} ${P(on(len * 0.8, rc * 0.86))}`} stroke="#fffaf0" strokeWidth={Math.max(4, rc * 0.09)} strokeLinecap="round" fill="none" opacity={0.26} />
          </>
        ))}
        {thigh > 0 && !wool ? (
          <g opacity={clamp(thigh * 2, 0, 1)}>
            {k.p(oval(haunch[0], haunch[1], rh * 0.8, rh * 0.74), furry, 0.9)}
            <ellipse cx={haunch[0]} cy={haunch[1] - rh * 0.3} rx={rh * 0.86} ry={rh * 0.72} fill={k.lit(furry)} />
            {c.coat === 'tabby' || c.coat === 'tiger' ? k.within(oval(haunch[0], haunch[1], rh * 0.8, rh * 0.74), <path d={pathOf('M', haunch[0] - rh * 0.7, haunch[1] - rh * 0.1, 'q', rh * 0.3, -rh * 0.2, rh * 0.5, 0, 'M', haunch[0] - rh * 0.72, haunch[1] + rh * 0.24, 'q', rh * 0.3, -rh * 0.2, rh * 0.5, 0)} stroke={k.lit(dark)} strokeWidth={rh * 0.13} strokeLinecap="round" fill="none" />) : null}
          </g>
        ) : null}
        {drawLeg(2)}
        {f.sit > 0.9 && c.legW[0] < 60 ? null : null}
        {drawLeg(0)}
        {c.coat === 'spines' ? <Spines k={k} H={H} C={C} rh={rh} rc={rc} dark={dark} /> : null}
        {c.coat === 'shell' ? <Shell k={k} H={H} C={C} rh={rh} rc={rc} fill={dark} trim={pale} /> : null}
        {c.wings ? <Wing k={k} at={[C[0] - rc * 0.42, C[1] - rc * 0.34]} size={rc * 2.5} flap={f.flap * sin(since * f.flapHz * TAU)} fill={inner} bone={dark} /> : null}
        <BeastHead k={k} face={c.face} at={head} f={f} colours={[c.coat === 'wool' && c.face.muzzle === 'flat' ? dark : base, pale, dark, inner]} coat={c.coat} since={since} seed={seed} turned={headTurn} />
        {f.curl > 0.55 && (c.tail === 'cat' || c.tail === 'bushy') ? null : null}
      </g>
    </g>
  );
};

/** Ground covered by one whole step cycle. */
export function stepOf(c: Creature, f: { stride: number; gallop: number }): number {
  const leg = c.family === 'four' ? c.leg : c.family === 'bird' ? c.leg + 14 : 60;
  return Math.max(12, (f.stride || 1) * leg * 0.42 * (f.gallop ? 1.25 : 1) * 2 / 0.56);
}

const legColour = (c: Four, base: string, _pale: string, dark: string) =>
  c.coat === 'panda' || c.coat === 'mask' || c.coat === 'socks' || (c.coat === 'wool' && c.foot === 'hoof' && c.face.muzzle === 'flat') ? (c.coat === 'socks' ? blend(base, '#fff6ea', 0.86) : c.coat === 'mask' && c.foot === 'paw' && (c.leg > 100 || c.face.muzzle === 'dog') ? _pale : dark) : base;

function rungs(line: Array<{ p: Pt; k: number }>, w0: number, w1: number, color: string): React.ReactNode {
  return [0.42, 0.56, 0.7, 0.84].map((q) => {
    let i = 1;
    while (i < line.length - 1 && line[i]!.k < q) i++;
    const a = line[i - 1]!.p;
    const b = line[i]!.p;
    const l = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
    const n: Pt = [-(b[1] - a[1]) / l, (b[0] - a[0]) / l];
    const w = lerp(w0, w1, q) * 0.42;
    return <path key={q} d={pathOf('M', a[0] + n[0] * w, a[1] + n[1] * w, 'L', a[0] - n[0] * w * 0.3, a[1] - n[1] * w * 0.3)} stroke={color} strokeWidth={w1 * 0.24} strokeLinecap="round" />;
  });
}

/** Wool: a body made of puffs. */
function cloud(H: Pt, C: Pt, rh: number, rc: number): string {
  const n = 13;
  const cx = (H[0] + C[0]) / 2;
  const cy = (H[1] + C[1]) / 2;
  const len = Math.hypot(C[0] - H[0], C[1] - H[1]) / 2;
  const a = Math.atan2(C[1] - H[1], C[0] - H[0]);
  const at = (i: number): Pt => {
    const q = (i / n) * TAU;
    const x = cos(q) * (len + (rh + rc) * 0.42);
    const y = sin(q) * (rh + rc) * 0.42;
    return [cx + x * cos(a) - y * sin(a), cy + x * sin(a) + y * cos(a)];
  };
  let d = `M${pathOf(...at(0))}`;
  for (let i = 0; i < n; i++) {
    const p = at(i);
    const q = at(i + 1);
    const r = Math.hypot(q[0] - p[0], q[1] - p[1]) * 0.6;
    d += `A${r.toFixed(1)} ${r.toFixed(1)} 0 0 1 ${pathOf(...q)}`;
  }
  return `${d}Z`;
}

/** What the coat has on it, drawn inside the body. */
function marks(k: Kit, c: Four, b: { on: (a: number, y: number) => Pt; len: number; rh: number; rc: number; base: string; pale: string; dark: string; n0: Pt; head: Pt; nw: number }): React.ReactNode {
  const { on, len, rh, rc, dark, pale } = b;
  const P = (p: Pt) => pathOf(p[0], p[1]);
  const ink = k.lit(dark);
  const bar = (a: number, top: number, low: number, w: number, bend = 0.12) => <path key={`${a}${top}`} d={`M${P(on(a, top))}Q${P(on(a + len * bend, (top + low) / 2))} ${P(on(a, low))}`} stroke={ink} strokeWidth={w} strokeLinecap="round" fill="none" />;
  const blob = (a: number, y: number, r: number, i: number) => {
    const p = on(a, y);
    return <path key={i} d={pathOf('M', p[0] - r, p[1], 'C', p[0] - r * 1.1, p[1] - r * (0.8 + 0.4 * k.r(i)), p[0] + r * 0.7, p[1] - r * 1.1, p[0] + r * (0.9 + 0.3 * k.r(i + 9)), p[1] - r * 0.1, 'C', p[0] + r * 1.1, p[1] + r * 0.9, p[0] - r * 0.8, p[1] + r * (0.8 + 0.3 * k.r(i + 5)), p[0] - r, p[1], 'Z')} fill={ink} />;
  };
  switch (c.coat) {
    case 'tabby': return [0.02, 0.3, 0.58, 0.86].map((q) => bar(len * q, rh * 1.2, rh * 0.18, rh * 0.17));
    case 'tiger': return [-0.16, 0.04, 0.22, 0.4, 0.58, 0.76, 0.94, 1.1].map((q, i) => bar(len * q, rc * 1.3, rc * (i % 2 ? -0.05 : -0.45), rc * 0.13, 0.05));
    case 'zebra': return (
      <>
        {[-0.2, -0.06, 0.08, 0.22, 0.36, 0.5, 0.64, 0.78, 0.92, 1.06].map((q, i) => bar(len * q, rc * 1.3, -rc * (0.5 + 0.3 * (i % 2)), rc * 0.13, 0.04))}
        {[0.15, 0.32, 0.49, 0.66, 0.83].map((q) => {
          const x = lerp(b.n0[0], b.head[0], q);
          const y = lerp(b.n0[1], b.head[1], q);
          return <path key={`n${q}`} d={pathOf('M', x - b.nw * 0.6, y - b.nw * 0.1, 'L', x + b.nw * 0.5, y + b.nw * 0.34)} stroke={ink} strokeWidth={b.nw * 0.13} strokeLinecap="round" />;
        })}
      </>
    );
    case 'patches': return [blob(len * 0.08, rh * 0.45, rh * 0.62, 1), blob(len * 0.62, rc * 0.2, rc * 0.5, 2), blob(len * 1.12, rc * 0.75, rc * 0.44, 3), blob(len * 0.4, -rc * 0.7, rc * 0.3, 4)];
    case 'spots': return Array.from({ length: 13 }, (_, i) => {
      const p = on(len * (-0.1 + 1.2 * k.r(i + 2)), rc * (0.85 - 1.0 * k.r(i + 40)));
      const r = rc * (0.07 + 0.05 * k.r(i + 80));
      return <ellipse key={i} cx={p[0]} cy={p[1]} rx={r * 1.2} ry={r} fill={c.face.horns === 'antlers' ? k.lit(pale) : ink} />;
    });
    case 'giraffe': return (
      <>
        {Array.from({ length: 12 }, (_, i) => blob(len * (-0.12 + 0.25 * (i % 6)), rc * (i < 6 ? 0.5 : -0.22), rc * 0.2, i))}
        {Array.from({ length: 9 }, (_, i) => {
          const q = 0.1 + i * 0.1;
          return <ellipse key={`g${i}`} cx={lerp(b.n0[0], b.head[0], q) + (i % 2 ? 1 : -1) * b.nw * 0.2 * (1.2 - q)} cy={lerp(b.n0[1], b.head[1], q)} rx={b.nw * 0.2 * (1.15 - q * 0.5)} ry={b.nw * 0.17} fill={ink} />;
        })}
      </>
    );
    case 'saddle': return <path d={`M${P(on(-rh * 1.2, rh * 1.3))}L${P(on(len + rc * 0.4, rc * 1.4))}C${P(on(len * 0.95, rc * 0.1))} ${P(on(len * 0.5, rc * 0.32))} ${P(on(len * 0.3, rh * 0.04))}S${P(on(-rh * 0.7, rh * 0.1))} ${P(on(-rh * 1.2, rh * 0.5))}Z`} fill={ink} opacity={0.9} />;
    case 'panda': return <path d={`M${P(on(len * 0.66, rc * 1.4))}C${P(on(len * 0.8, 0))} ${P(on(len * 0.74, -rc * 0.4))} ${P(on(len * 0.7, -rc * 1.3))}H${pathOf(on(len + rc * 1.6, 0)[0])}V${pathOf(on(len + rc, rc * 1.6)[1])}Z`} fill={ink} />;
    case 'scales': return Array.from({ length: 16 }, (_, i) => {
      const p = on(len * (0.02 + 0.16 * (i % 7)) + (i > 6 ? len * 0.08 : 0), rc * (i > 6 ? 0.18 : 0.56));
      return <path key={i} d={pathOf('M', p[0] - rc * 0.11, p[1], 'a', rc * 0.11, rc * 0.11, 0, 0, 0, rc * 0.22, 0)} stroke={ink} strokeWidth={rc * 0.045} strokeLinecap="round" fill="none" opacity={0.6} />;
    });
    default: return null;
  }
}

const Spines: React.FC<{ k: Kit; H: Pt; C: Pt; rh: number; rc: number; dark: string }> = ({ k, H, C, rh, rc, dark }) => {
  const cx = (H[0] + C[0]) / 2 - rh * 0.1;
  const base = Math.max(H[1], C[1]) + rc * 0.5;
  const w = Math.abs(C[0] - H[0]) / 2 + rh * 1.14;
  const h = rc * 2.05;
  const cy = base - rc * 0.5;
  let d = '';
  const n = 19;
  for (let i = 0; i <= n; i++) {
    const a = Math.PI * (1.04 - (1.0 * i) / n);
    const r = i % 2 ? 1.17 : 0.98;
    d += `${i ? 'L' : 'M'}${pathOf(cx + cos(a) * w * r - (i % 2 ? 6 : 0), base - sin(a) * h * r)}`;
  }
  d += `Q${pathOf(cx, base + rc * 0.3, cx - w * 0.98, base + 4)}Z`;
  return (
    <>
      {k.p(d, dark)}
      {k.within(d, Array.from({ length: 22 }, (_, i) => {
        const x = cx + w * (-0.85 + 1.6 * k.r(i));
        const y = cy + rc * 0.5 - h * (0.05 + 0.85 * k.r(i + 30));
        return <path key={i} d={pathOf('M', x, y, 'l', -9, -13)} stroke={tintUp(k.lit(dark), 0.5)} strokeWidth={3.4} strokeLinecap="round" />;
      }))}
    </>
  );
};

const Shell: React.FC<{ k: Kit; H: Pt; C: Pt; rh: number; rc: number; fill: string; trim: string }> = ({ k, H, C, rh, rc, fill, trim }) => {
  const x0 = H[0] - rh * 1.16;
  const x1 = C[0] + rc * 0.98;
  const y = (H[1] + C[1]) / 2 + rc * 0.42;
  const h = (x1 - x0) * 0.56;
  const mid = (x0 + x1) / 2;
  const dome = pathOf('M', x0, y, 'C', x0 + 6, y - h * 1.28, x1 - 6, y - h * 1.28, x1, y, 'Z');
  return (
    <>
      {k.p(dome, fill)}
      {k.within(dome, (
        <>
          <path d={pathOf('M', mid - h * 0.42, y - h * 0.28, 'l', h * 0.2, -h * 0.36, 'h', h * 0.44, 'l', h * 0.2, h * 0.36, 'l', -h * 0.2, h * 0.34, 'h', -h * 0.44, 'Z')} fill={tintUp(k.lit(fill), 0.22)} stroke={shade(k.lit(fill), 0.3)} strokeWidth={4} strokeLinejoin="round" />
          <path d={pathOf('M', mid - h * 0.42, y - h * 0.28, 'H', x0, 'M', mid + h * 0.42, y - h * 0.28, 'H', x1, 'M', mid - h * 0.22, y - h * 0.64, 'l', -h * 0.24, -h * 0.3, 'M', mid + h * 0.22, y - h * 0.64, 'l', h * 0.24, -h * 0.3)} stroke={shade(k.lit(fill), 0.3)} strokeWidth={4} strokeLinecap="round" />
          <path d={pathOf('M', x0, y, 'C', x0 + 6, y - h * 1.28, x1 - 6, y - h * 1.28, x1, y, 'C', x1 - 30, y - h, x0 + 30, y - h, x0, y, 'Z')} fill="#fffaf0" opacity={0.18} />
        </>
      ))}
      {k.box(x0 - 5, y - 7, x1 - x0 + 10, 17, 8, trim)}
    </>
  );
};

const Wing: React.FC<{ k: Kit; at: Pt; size: number; flap: number; fill: string; bone: string; far?: boolean }> = ({ k, at, size, flap, fill, bone, far }) => {
  const a = -58 - 34 * flap + (far ? -10 : 0);
  const s = size;
  const d = pathOf('M', 0, 0, 'C', -s * 0.1, -s * 0.5, -s * 0.3, -s * 0.9, -s * 0.62, -s, 'Q', -s * 0.72, -s * 0.72, -s * 0.98, -s * 0.62, 'Q', -s * 0.84, -s * 0.42, -s * 0.96, -s * 0.16, 'Q', -s * 0.66, -s * 0.22, -s * 0.54, s * 0.06, 'Q', -s * 0.26, -s * 0.12, 0, 0, 'Z');
  return (
    <g transform={`translate(${pathOf(at[0], at[1])}) rotate(${(a + 58).toFixed(1)})`}>
      {k.p(d, fill)}
      {k.s(pathOf('M', 0, 0, 'C', -s * 0.1, -s * 0.5, -s * 0.3, -s * 0.9, -s * 0.62, -s, 'M', -s * 0.16, -s * 0.5, 'Q', -s * 0.5, -s * 0.5, -s * 0.98, -s * 0.62, 'M', -s * 0.16, -s * 0.5, 'Q', -s * 0.5, -s * 0.36, -s * 0.96, -s * 0.16), bone, s * 0.05)}
    </g>
  );
};

const Mane: React.FC<{ k: Kit; from: Pt; to: Pt; bend: Pt; w: number; fill: string; since: number; blow: number }> = ({ k, from, to, bend, w, fill, since, blow }) => {
  const n = 6;
  const at = (q: number): Pt => [lerp(lerp(from[0], bend[0], q), lerp(bend[0], to[0], q), q) - w * lerp(0.62, 0.2, q), lerp(lerp(from[1], bend[1], q), lerp(bend[1], to[1], q), q) - w * 0.1];
  let d = `M${pathOf(...at(1.04))}`;
  const tips: string[] = [];
  for (let i = 0; i <= n; i++) {
    const p = at(1 - i / n);
    const s = 8 * sin(since * 2.4 + i) + blow * 14;
    tips.push(`Q${pathOf(p[0] - w * 0.5 - s, p[1] - w * 0.05, p[0] - w * 0.44 - s, p[1] + w * 0.42)}Q${pathOf(p[0] - w * 0.2, p[1] + w * 0.2, p[0] - w * 0.12, p[1] + w * 0.24)}`);
  }
  d += tips.join('') + `L${pathOf(from[0], from[1])}L${pathOf(to[0], to[1])}Z`;
  return <>{k.p(d, fill)}</>;
};

const Tail: React.FC<{ k: Kit; c: Four; at: Pt; base: string; pale: string; dark: string; lift: number; swing: number; since: number; seed: number; wrap: number; low: number }> = ({ k, c, at, base, pale, dark, lift, swing, since, seed, wrap, low }) => {
  const L = c.tailLen;
  if (c.tail === 'none' || !L) return null;
  if (c.tail === 'puff') return <>{k.p(oval(at[0] - L * 0.2, at[1] - L * 0.1, L * 0.66, L * 0.6), c.coat === 'plain' && c.legW[0] < 40 ? pale : base)}</>;
  if (c.tail === 'curl') {
    const r = L * 0.3;
    if (L > 60) return <g transform={`rotate(${(swing * 0.4).toFixed(1)} ${at[0]} ${at[1]})`}>{k.p(pathOf('M', at[0] + 10, at[1] + 16, 'C', at[0] - r * 1.4, at[1] + 4, at[0] - r * 1.5, at[1] - r * 2.6, at[0] + r * 0.4, at[1] - r * 2.6, 'C', at[0] + r * 1.7, at[1] - r * 2.4, at[0] + r * 1.4, at[1] - r * 0.9, at[0] + r * 0.4, at[1] - r * 1.1, 'C', at[0] + r * 0.6, at[1] - r * 0.6, at[0] + r * 0.7, at[1] - r * 0.2, at[0] + 12, at[1], 'Z'), base)}{k.f(pathOf('M', at[0] + r * 0.4, at[1] - r * 1.1, 'C', at[0] - r * 0.6, at[1] - r * 1.3, at[0] - r * 0.3, at[1] - r * 2.2, at[0] + r * 0.5, at[1] - r * 2, 'C', at[0] + r * 1.3, at[1] - r * 1.9, at[0] + r * 1.2, at[1] - r, at[0] + r * 0.4, at[1] - r * 1.1, 'Z'), pale)}</g>;
    return <>{k.s(pathOf('M', at[0], at[1], 'q', -r * 1.4, 2, -r * 1.4, -r * 0.8, 't', r * 0.9, -r * 0.5, 't', -r * 0.2, r * 1.0, 't', -r * 1.5, -r * 1.2), down(base, 0.12), 8)}</>;
  }
  // A chain of joints, each a little later than the one before: a tail that follows through.
  const n = 9;
  const pts: Array<{ p: Pt; k: number }> = [{ p: at, k: 0 }];
  const start = c.tail === 'dog' || c.tail === 'up' ? 128 : c.tail === 'cat' ? 168 : c.tail === 'bushy' ? 196 : c.tail === 'thick' ? 200 : 232;
  let x = at[0];
  let y = at[1];
  for (let i = 1; i <= n; i++) {
    const q = i / n;
    const late = swing * q * cos(0.6 * q) + 7 * sin(since * 1.5 + seed - q * 2.2) * q;
    let a = start - lift * (0.5 + 0.5 * q) + late;
    if (c.tail === 'cat') a -= 58 * q * q;
    if (c.tail === 'dog') a -= 46 * q;
    if (c.tail === 'up') a = 150 - 108 * smoothstep(q * 1.25) + late * 0.5 + (q > 0.7 ? 160 * (q - 0.7) : 0);
    if (c.tail === 'bushy') a -= 36 * q;
    if (c.tail === 'thick') a -= 26 * q;
    if (c.tail === 'hair' || c.tail === 'tuft') a += 34 * q;
    if (wrap > 0) a = lerp(a, 178 + 170 * smoothstep(q * 1.12) + late * 0.4, wrap); // round the feet
    const step = L / n;
    x += cos(a * DEG) * step;
    y -= sin(a * DEG) * step;
    pts.push({ p: [x, Math.min(y, low)], k: q });
  }
  const w: [number, number] = c.tail === 'cat' ? [c.rh * 0.42, c.rh * 0.3] : c.tail === 'dog' ? [c.rh * 0.44, c.rh * 0.18] : c.tail === 'thick' ? [c.rh * 1.0, c.rh * 0.12] : c.tail === 'thin' ? [c.rh * 0.22, c.rh * 0.1] : [c.rh * 0.16, c.rh * 0.1];
  if (c.tail === 'bushy' || c.tail === 'up' || c.tail === 'hair') {
    const fat = c.tail === 'up' ? L * 0.21 : c.tail === 'hair' ? L * 0.11 : L * 0.17;
    const side = (s: 1 | -1) => pts.map((q, i) => {
      const a = pts[Math.max(0, i - 1)]!.p;
      const b = pts[Math.min(n, i + 1)]!.p;
      const l = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1;
      const r = fat * Math.pow(sin(Math.PI * Math.min(1, 0.1 + q.k * 0.9)), 0.62) * (0.5 + 0.62 * q.k) + 3;
      return [q.p[0] - (s * (b[1] - a[1]) * r) / l, q.p[1] + (s * (b[0] - a[0]) * r) / l] as Pt;
    });
    const curve = (list: Pt[]) => list.map((p, i) => (i === 0 ? pathOf(...p) : i === list.length - 1 ? `L${pathOf(...p)}` : `Q${pathOf(...p, (p[0] + list[i + 1]![0]) / 2, (p[1] + list[i + 1]![1]) / 2)}`)).join('');
    const l = side(1);
    const r = side(-1).reverse();
    const d = `M${curve(l)}L${curve(r)}Z`;
    const fill = c.tail === 'hair' ? dark : base;
    return (
      <>
        {k.p(d, fill)}
        {c.tail === 'bushy' ? k.within(d, c.coat === 'mask' && c.face.whiskers !== undefined && c.face.ear.kind === 'round' ? [2, 4, 6, 8].map((i) => <circle key={i} cx={pts[i]!.p[0]} cy={pts[i]!.p[1]} r={L * 0.055} fill="none" />) && [2, 4, 6, 8].map((i) => <path key={i} d={pathOf('M', l[i]![0], l[i]![1], 'L', r[n - i]![0], r[n - i]![1])} stroke={k.lit(dark)} strokeWidth={L * 0.075} />) : <circle cx={pts[n]!.p[0]} cy={pts[n]!.p[1]} r={L * 0.27} fill={k.lit(pale)} />) : null}
        {c.tail === 'hair' ? k.s(pts.map((q, i) => `${i ? 'L' : 'M'}${pathOf(...q.p)}`).join(''), up(dark, 0.2), 4, 0.6) : null}
      </>
    );
  }
  const t = tube(pts, w[0], w[1], k.L.from);
  return (
    <>
      {k.p(t.body, base)}
      {c.coat === 'tabby' || c.coat === 'tiger' ? k.within(t.body, [3, 5, 7, 9].map((i) => <circle key={i} cx={pts[i]!.p[0]} cy={pts[i]!.p[1]} r={w[1] * (i === 9 ? 0.9 : 0.34)} fill={k.lit(dark)} />)) : null}
      <path d={t.dark} fill="#1c1440" opacity={0.13} />
      {c.tail === 'tuft' ? k.p(oval(pts[n]!.p[0], pts[n]!.p[1] + 6, L * 0.07 + 6, L * 0.1 + 6), dark) : null}
      {c.coat === 'scales' ? [1, 2, 3, 4, 5, 6, 7].map((i) => <path key={i} d={pathOf('M', pts[i]!.p[0] - 9, pts[i]!.p[1] - (w[0] * (1 - i / 9)) / 2, 'l', 9, -15, 'l', 10, 14, 'Z')} fill={k.lit(dark)} />) : null}
    </>
  );
};
const smoothstep = (x: number) => {
  const t = clamp(x, 0, 1);
  return t * t * (3 - 2 * t);
};

// ---- heads -------------------------------------------------------------------------------

const skullPath = ([ht, wt, wc, yc, hb]: Face['skull']): string =>
  pathOf('M', 0, -ht, 'C', wt * 0.54, -ht, wt, -ht * 0.62, wt, -ht * 0.1, 'C', wt * 1.02, yc * 0.4, wc, yc * 0.4, wc, yc, 'C', wc * 0.98, lerp(yc, hb, 0.62), wc * 0.54, hb, 0, hb, 'C', -wc * 0.54, hb, -wc * 0.98, lerp(yc, hb, 0.62), -wc, yc, 'C', -wc, yc * 0.4, -wt * 1.02, yc * 0.4, -wt, -ht * 0.1, 'C', -wt, -ht * 0.62, -wt * 0.54, -ht, 0, -ht, 'Z');

export const BeastHead: React.FC<{ k: Kit; face: Face; at: Pt; f: BeastPose; colours: [string, string, string, string]; coat: Four['coat']; since: number; seed: number; turned?: number; crest?: Bird['crest'] }> = ({ k, face, at, f, colours: [base, pale, dark, inner], coat, since, seed, turned = 0, crest }) => {
  const yaw = clamp(f.yaw, -1, 1);
  const ink = mix('#1b1420', k.ink.edge(k.lit(base)), 0.25);
  const lw = Math.max(3.4, k.ink.w * 1.1) / face.size;
  const fx = (x: number, deep = 0) => x * (1 - 0.1 * Math.abs(yaw)) + yaw * (20 + deep);
  const nod = clamp(f.pitch / 40, -1, 1);
  const fy = (y: number, deep = 0) => y + nod * (8 + deep);
  const skull = skullPath(face.skull);
  const panda = coat === 'panda';
  const eyes = useVisualStyle().face;
  const lines = { stroke: ink, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const, fill: 'none' };
  // Blinks now and then, never all together.
  const blink = (since + 1.1 + seed * 0.61) % 3.7;
  const shut = Math.max(f.lid, blink < 0.15 ? sin((blink / 0.15) * Math.PI) : 0);
  const K = { ...k } as unknown as Kit; // same pen, thicker line for the smaller head
  Object.setPrototypeOf(K, Object.getPrototypeOf(k));
  (K as unknown as { ink: Kit['ink'] }).ink = { ...k.ink, w: k.ink.w / Math.max(0.5, face.size) };

  const ear = (s: 1 | -1) => {
    const e = face.ear;
    if (e.kind === 'none') return null;
    const flick = (since * 0.9 + seed + (s > 0 ? 0.4 : 0)) % 4.3 < 0.16 ? 9 : 0;
    const drop = e.kind === 'flop' || e.kind === 'fold' || e.kind === 'fan' ? 0.35 : 1;
    const a = s * (e.a + drop * (f.ears > 0 ? 46 * f.ears : 14 * f.ears) + flick) + (e.kind === 'long' ? s * 3 * sin(since * 2) : 0);
    const x = s * e.x * (1 - 0.13 * yaw * s) + yaw * -6;
    const w = e.w * (1 - 0.18 * yaw * s);
    const L = e.len;
    const h = w / 2;
    const swing = f.stride ? 10 * sin(since * 16) : 3 * sin(since * 1.7 + seed);
    const outer = panda ? dark : e.kind === 'fold' || coat === 'mask' ? (coat === 'mask' && e.kind === 'point' && face.size < 0.72 ? dark : base) : base;
    let shape: React.ReactNode;
    switch (e.kind) {
      case 'point':
        shape = <>{K.p(pathOf('M', -h, 12, 'C', -h * 0.86, -L * 0.5, -h * 0.2, -L, s * 3, -L, 'C', h * 0.36, -L, h * 0.9, -L * 0.46, h, 12, 'Z'), outer)}{K.f(pathOf('M', -h * 0.52, 8, 'C', -h * 0.44, -L * 0.42, -h * 0.1, -L * 0.74, s * 2, -L * 0.74, 'C', h * 0.2, -L * 0.72, h * 0.5, -L * 0.38, h * 0.56, 8, 'Z'), inner)}</>;
        break;
      case 'long': case 'leaf':
        shape = <>{K.p(pathOf('M', -h * 0.6, 12, 'C', -h * 1.3, -L * 0.42, -h * 0.7, -L, 0, -L, 'C', h * 0.7, -L, h * 1.3, -L * 0.42, h * 0.6, 12, 'Z'), outer)}{K.f(pathOf('M', -h * 0.3, 4, 'C', -h * 0.74, -L * 0.4, -h * 0.4, -L * 0.84, 0, -L * 0.84, 'C', h * 0.4, -L * 0.84, h * 0.74, -L * 0.4, h * 0.3, 4, 'Z'), inner)}</>;
        break;
      case 'round': case 'tuft':
        shape = <>{K.p(oval(0, -L * 0.42, h, L * 0.56), outer)}{K.f(oval(0, -L * 0.38, h * 0.6, L * 0.34), panda ? up(dark, 0.12) : inner)}</>;
        break;
      case 'fan': // an elephant's: big, hanging, and they wave
        shape = <g transform={`rotate(${s * (-90 + swing)})`}>{K.p(pathOf('M', -s * 26, -44, 'C', s * L * 0.3, -L * 0.86, s * L, -L * 0.7, s * L, -L * 0.05, 'C', s * L, L * 0.5, s * L * 0.52, L * 0.86, s * L * 0.3, L * 0.74, 'C', s * 4, L * 0.6, -s * 20, 40, -s * 26, 20, 'Z'), outer)}{K.f(pathOf('M', s * 4, -34, 'C', s * L * 0.4, -L * 0.62, s * L * 0.82, -L * 0.5, s * L * 0.8, -L * 0.02, 'C', s * L * 0.8, L * 0.4, s * L * 0.46, L * 0.62, s * L * 0.3, L * 0.5, 'C', s * 16, L * 0.4, s * 4, 20, s * 4, -10, 'Z'), inner, 0.75)}</g>;
        break;
      case 'fold':
        shape = <g transform={`scale(${s} 1)`}>{K.p(pathOf('M', -h, 14, 'C', -h, -L * 0.6, -h * 0.1, -L * 0.98, h * 0.6, -L * 0.86, 'C', h * 1.1, -L * 0.7, h * 1.36, -L * 0.3, h * 1.3, -L * 0.02, 'C', h * 1.1, 4, h * 0.9, 10, h * 0.7, 16, 'Z'), outer)}{K.dk(pathOf('M', h * 0.6, -L * 0.86, 'C', h * 1.1, -L * 0.7, h * 1.36, -L * 0.3, h * 1.3, -L * 0.02, 'Q', h * 0.4, -L * 0.1, -h * 0.05, -L * 0.42, 'Q', h * 0.2, -L * 0.7, h * 0.6, -L * 0.86, 'Z'), 0.16)}</g>;
        break;
      default: // flop
        shape = <g transform={`rotate(${s * (138 + swing * 0.8 - 40 * Math.max(0, -f.ears))})`}>{K.p(pathOf('M', -h * 0.5, 14, 'C', -h * 1.2, -L * 0.5, -h * 0.9, -L, 0, -L, 'C', h * 0.9, -L, h * 1.2, -L * 0.5, h * 0.5, 14, 'Z'), coat === 'saddle' ? dark : down(base, 0.1))}</g>;
    }
    return <g key={`ear${s}`} transform={`translate(${pathOf(x, e.y + nod * -6)}) rotate(${a.toFixed(1)})`}>{shape}</g>;
  };

  const front = face.ear.kind === 'flop'; // hangs over the side of the head

  const eye = (s: 1 | -1) => {
    const e = face.eyes;
    const near = 1 - 0.2 * Math.max(0, yaw * s);
    const x = fx(s * e.x, 2);
    const y = fy(e.y, 2);
    const w = e.r * near;
    const open = clamp(1 - shut, 0, 1) * (1 + 0.22 * f.wide);
    const h = e.r * 1.16 * open;
    const cheek = clamp(f.smile - 0.55, 0, 1) * 0.9;
    if (open < 0.3) return <path key={`eye${s}`} d={f.smile > 0.6 && f.lid < 0.9 ? pathOf('M', x - w, y + 6, 'Q', x, y - 14, x + w, y + 6) : pathOf('M', x - w, y, 'Q', x, y + 12, x + w, y)} {...lines} strokeWidth={lw * 1.6} />;
    const gx = f.gx * w * 0.24;
    const gy = f.gy * 5;
    if (eyes && PLAIN_EYES.has(eyes)) {
      // The reel's own way of drawing eyes, the same for the animals as for the people.
      const around = panda || coat === 'mask' ? dark : base;
      return <g key={`eye${s}`} data-ink>{panda ? <ellipse cx={x + s * 5} cy={y + 6} rx={w * 2} ry={w * 2.3} fill={k.lit(dark)} transform={`rotate(${s * 24} ${x} ${y})`} /> : null}<PlainEye look={eyes} x={x} y={y} r={e.r * 0.86} s={s} open={open} gx={f.gx} gy={f.gy} ink={lumOf(around) < 0.22 ? '#fff6e6' : ink} skin={k.lit(around)} w={lw} /></g>;
    }
    const shape = pathOf('M', x - w, y + 1, 'C', x - w * 0.8, y - h * 1.32, x + w * 0.8, y - h * 1.32, x + w, y + 1, 'C', x + w * 0.76, y + h * (1.24 - cheek), x - w * 0.76, y + h * (1.24 - cheek), x - w, y + 1, 'Z');
    const dot = e.r < 21 && lumOf(e.iris) < 0.3;
    return (
      <g key={`eye${s}`} data-ink>
        {panda ? <ellipse cx={x + s * 5} cy={y + 6} rx={w * 2} ry={w * 2.3} fill={k.lit(dark)} transform={`rotate(${s * 24} ${x} ${y})`} /> : null}
        {k.within(shape, (
          <>
            <path d={shape} fill={dot ? k.lit(e.iris) : k.lit('#ffffff')} />
            {dot ? null : <circle cx={x + gx} cy={y + gy} r={e.r * 0.92} fill={k.lit(e.iris)} />}
            {dot ? <circle cx={x + gx} cy={y + gy} r={e.r * 0.8} fill="#170d12" /> : e.slit && f.wide < 0.5 ? <ellipse cx={x + gx} cy={y + gy} rx={e.r * (0.3 + 0.24 * f.wide)} ry={e.r * 0.78} fill="#140d12" /> : <circle cx={x + gx} cy={y + gy} r={e.r * 0.56} fill="#140d12" />}
            <path d={pathOf('M', x - w - 4, y - h - 20, 'H', x + w + 4, 'V', y - h * 0.5, 'Q', x, y - h * 0.94, x - w - 4, y - h * 0.5, 'Z')} fill="#1c1030" opacity={0.22} />
            <circle cx={x + gx + e.r * 0.34} cy={y + gy - e.r * 0.4} r={e.r * 0.27} fill="#fff" />
            <circle cx={x + gx - e.r * 0.34} cy={y + gy + e.r * 0.36} r={e.r * 0.13} fill="#fff" opacity={0.85} />
          </>
        ))}
        <path d={shape} {...lines} strokeWidth={lw * 0.9} />
        <path d={pathOf('M', x - w, y + 1, 'C', x - w * 0.8, y - h * 1.32, x + w * 0.8, y - h * 1.32, x + w, y + 1)} {...lines} strokeWidth={lw * 1.35} />
      </g>
    );
  };
  const brow = (s: 1 | -1) => {
    if (Math.abs(f.knit) < 0.15 && f.brow < 0.15) return null;
    const e = face.eyes;
    const x = fx(s * e.x, 3);
    const y = fy(e.y, 2) - e.r * 1.5 - f.brow * 9 - 3;
    return <path key={`brow${s}`} d={pathOf('M', x - s * e.r * 0.85, y - f.knit * 9 + (f.knit < 0 ? 5 : 0), 'Q', x, y - 5, x + s * e.r * 0.85, y + f.knit * 7)} {...lines} stroke={mix(k.lit(dark), ink, 0.5)} strokeWidth={lw * 1.7} />;
  };

  const maw = (x: number, y: number, w: number, tongue = f.tongue) => {
    const o = f.open;
    const c = f.smile * 7;
    if (o < 0.07) return <path d={pathOf('M', x - w, y - c, 'Q', x - w * 0.5, y + 7 + c * 0.7, x, y - 1, 'Q', x + w * 0.5, y + 7 + c * 0.7, x + w, y - c)} {...lines} strokeWidth={lw * 1.1} />;
    const low = y + 8 + 42 * o;
    const d = pathOf('M', x - w, y - c, 'Q', x - w * 0.5, y + 6, x, y - 1, 'Q', x + w * 0.5, y + 6, x + w, y - c, 'C', x + w * 0.96, lerp(y, low, 0.7), x + w * 0.5, low, x, low, 'C', x - w * 0.5, low, x - w * 0.96, lerp(y, low, 0.7), x - w, y - c, 'Z');
    return (
      <>
        <path d={d} fill="#4a1220" />
        {k.within(d, <ellipse cx={x} cy={low + 1} rx={w * 0.66} ry={6 + 16 * o} fill="#f0697a" />)}
        <path d={d} {...lines} strokeWidth={lw * 0.95} />
        {tongue > 0.3 && o < 0.6 ? K.p(pathOf('M', x - w * 0.34, low - 7, 'C', x - w * 0.42, low + 18 * tongue, x + w * 0.42, low + 18 * tongue, x + w * 0.34, low - 7, 'Z'), '#f0697a', 0.7) : null}
      </>
    );
  };
  const fangs = (x: number, y: number, w: number) => (f.open > 0.3 || f.knit < -0.6) && f.smile < 0.3 ? <path d={pathOf('M', x - w * 0.62, y, 'l', 5, 13, 'l', 6, -11, 'M', x + w * 0.62, y, 'l', -5, 13, 'l', -6, -11)} fill="#fff" stroke={ink} strokeWidth={lw * 0.4} strokeLinejoin="round" /> : null;

  const muzzle = () => {
    const deep = { cat: 10, dog: 22, fox: 20, long: 15, pig: 20, rodent: 10, trunk: 16, monkey: 8, koala: 14, snout: 26, beak: 14, bill: 18, hook: 14, flat: 10 }[face.muzzle];
    const x = fx(0, deep);
    const nosy = k.lit(face.nose);
    const shine = (cx: number, cy: number, r: number) => <ellipse cx={cx + k.L.from * r * 0.4} cy={cy - r * 0.4} rx={r * 0.34} ry={r * 0.2} fill="#fff" opacity={0.6} />;
    switch (face.muzzle) {
      case 'cat': {
        const y = fy(22, 6);
        return (
          <>
            <path d={oval(x - 15, y + 16, 23, 18)} fill={k.lit(pale)} />
            <path d={oval(x + 15, y + 16, 23, 18)} fill={k.lit(pale)} />
            <path d={oval(x, y + 28, 17, 15)} fill={k.lit(pale)} />
            {maw(x, y + 21, 21)}
            {fangs(x, y + 22, 21)}
            <path d={pathOf('M', x, y + 7, 'v', 13)} {...lines} strokeWidth={lw} />
            <path d={pathOf('M', x - 12, y - 5, 'Q', x, y - 10, x + 12, y - 5, 'Q', x + 5, y + 9, x, y + 9, 'Q', x - 5, y + 9, x - 12, y - 5, 'Z')} fill={nosy} stroke={ink} strokeWidth={lw * 0.7} strokeLinejoin="round" />
          </>
        );
      }
      case 'dog': {
        const y = fy(20, 10);
        const big = face.size > 1 ? 0.92 : 1;
        return (
          <>
            {K.p(pathOf('M', x - 40 * big, y + 12, 'C', x - 40 * big, y - 20, x + 40 * big, y - 20, x + 40 * big, y + 12, 'C', x + 40 * big, y + 44, x - 40 * big, y + 44, x - 40 * big, y + 12, 'Z'), pale, 0.75)}
            {maw(x, y + 22, 25 * big)}
            {fangs(x, y + 23, 25 * big)}
            <path d={pathOf('M', x, y + 4, 'v', 17)} {...lines} strokeWidth={lw} />
            <path d={pathOf('M', x - 20, y - 11, 'C', x - 20, y - 24, x + 20, y - 24, x + 20, y - 11, 'C', x + 18, y + 2, x + 7, y + 8, x, y + 8, 'C', x - 7, y + 8, x - 18, y + 2, x - 20, y - 11, 'Z')} fill={nosy} />
            {shine(x, y - 9, 16)}
          </>
        );
      }
      case 'fox': {
        const y = fy(26, 10);
        return (
          <>
            <path d={pathOf('M', x - 26, y + 6, 'C', x - 22, y - 20, x + 22, y - 20, x + 26, y + 6, 'C', x + 22, y + 34, x - 22, y + 34, x - 26, y + 6, 'Z')} fill={k.lit(pale)} />
            {maw(x, y + 16, 19)}
            {fangs(x, y + 17, 19)}
            <path d={pathOf('M', x, y + 4, 'v', 11)} {...lines} strokeWidth={lw} />
            <path d={oval(x, y - 5, 13, 10)} fill={nosy} />
            {shine(x, y - 5, 12)}
          </>
        );
      }
      case 'long': {
        const y = fy(0, 12);
        const drop = 1 + f.open * 0.16;
        return (
          <>
            {f.open > 0.07 ? <>{K.p(pathOf('M', x - 32, y + 64, 'C', x - 32, y + 122 * drop, x + 32, y + 122 * drop, x + 32, y + 64, 'Z'), down(pale, 0.1), 0.8)}{k.f(pathOf('M', x - 24, y + 70, 'C', x - 22, y + 104 * drop, x + 22, y + 104 * drop, x + 24, y + 70, 'Z'), '#4a1220')}<path d={pathOf('M', x - 16, y + 76, 'h', 32, 'v', 11, 'h', -32, 'Z')} fill="#fff" /></> : null}
            {K.p(pathOf('M', x - 27, y - 8, 'C', x - 28, y + 30, x - 46, y + 46, x - 44, y + 70, 'C', x - 42, y + 98, x + 42, y + 98, x + 44, y + 70, 'C', x + 46, y + 46, x + 28, y + 30, x + 27, y - 8, 'Z'), base, 0.8)}
            <path d={pathOf('M', x - 34, y - 16, 'C', x - 30, y + 14, x - 29, y + 30, x - 38, y + 50, 'L', x + 38, y + 50, 'C', x + 29, y + 30, x + 30, y + 14, x + 34, y - 16, 'Z')} fill={k.lit(base)} />
            {coat === 'socks' ? <path d={pathOf('M', fx(-12, 12), y - 30, 'C', x - 12, y + 10, x - 16, y + 30, x - 20, y + 56, 'H', x + 20, 'C', x + 16, y + 30, x + 12, y + 10, fx(12, 12), y - 30, 'Z')} fill="#fffaf0" /> : null}
            <path d={pathOf('M', x - 43, y + 62, 'C', x - 40, y + 40, x + 40, y + 40, x + 43, y + 62, 'C', x + 48, y + 98, x - 48, y + 98, x - 43, y + 62, 'Z')} fill={k.lit(pale)} />
            <ellipse cx={x - 19} cy={y + 62} rx={6.5} ry={9} fill={nosy} transform={`rotate(16 ${x - 19} ${y + 62})`} />
            <ellipse cx={x + 19} cy={y + 62} rx={6.5} ry={9} fill={nosy} transform={`rotate(-16 ${x + 19} ${y + 62})`} />
            {f.open < 0.07 ? <path d={pathOf('M', x - 26, y + 82 - f.smile * 7, 'Q', x, y + 84 + f.smile * 7, x + 26, y + 82 - f.smile * 7)} {...lines} strokeWidth={lw} /> : null}
          </>
        );
      }
      case 'pig': {
        const y = fy(24, 10);
        return (
          <>
            {maw(x, y + 30, 24)}
            {K.p(oval(x, y, 38, 26), dark, 0.8)}
            {K.hi(oval(x + k.L.from * 12, y - 12, 14, 5), 0.35)}
            <ellipse cx={x - 13} cy={y} rx={6} ry={9} fill={shade(nosy, 0.45)} />
            <ellipse cx={x + 13} cy={y} rx={6} ry={9} fill={shade(nosy, 0.45)} />
          </>
        );
      }
      case 'rodent': {
        const y = fy(24, 6);
        return (
          <>
            <path d={oval(x - 14, y + 15, 21, 17)} fill={k.lit(pale)} />
            <path d={oval(x + 14, y + 15, 21, 17)} fill={k.lit(pale)} />
            {f.open > 0.3 ? maw(x, y + 18, 17, 0) : null}
            <path d={pathOf('M', x - 9, y + 19, 'h', 18, 'v', 15, 'q', -9, 6, -18, 0, 'Z')} fill="#fff" stroke={ink} strokeWidth={lw * 0.6} strokeLinejoin="round" />
            <path d={pathOf('M', x, y + 20, 'v', 14)} {...lines} strokeWidth={lw * 0.5} />
            <path d={pathOf('M', x - 17, y + 15 - f.smile * 4, 'Q', x - 8, y + 25, x, y + 17, 'Q', x + 8, y + 25, x + 17, y + 15 - f.smile * 4, 'M', x, y + 8, 'v', 9)} {...lines} strokeWidth={lw} />
            <path d={pathOf('M', x - 9, y + 0, 'Q', x, y - 6, x + 9, y, 'Q', x + 3, y + 10, x, y + 10, 'Q', x - 3, y + 10, x - 9, y, 'Z')} fill={nosy} stroke={ink} strokeWidth={lw * 0.6} strokeLinejoin="round" />
          </>
        );
      }
      case 'trunk': {
        const y = fy(8, 8);
        const wave = 12 * sin(since * 1.6 + seed) + f.open * 60;
        const line: Array<{ p: Pt; k: number }> = [];
        for (let i = 0; i <= 10; i++) {
          const q = i / 10;
          line.push({ p: [x + 10 * q + wave * 0.5 * q * q + 36 * q * q * q, y + 146 * q - (f.open * 160 + 8) * q * q * q], k: q });
        }
        const t = tube(line, 60, 30, k.L.from);
        return (
          <>
            <path d={pathOf('M', x - 34, y + 46 - f.smile * 6, 'q', 8, 16 + 20 * f.open, 24, 14)} {...lines} strokeWidth={lw * 1.1} />
            {K.p(t.body, base, 0.85)}
            <path d={t.dark} fill="#1c1440" opacity={0.13} />
            {[2, 3, 4, 5, 6, 7, 8].map((i) => <path key={i} d={pathOf('M', line[i]!.p[0] - (30 - i * 1.7) * 0.8, line[i]!.p[1], 'q', (30 - i * 1.7) * 0.8, 7, (30 - i * 1.7) * 1.6, 0)} {...lines} stroke={shade(k.lit(base), 0.24)} strokeWidth={lw * 0.7} />)}
            <path d={pathOf('M', x - 44, y - 12, 'C', x - 20, y - 30, x + 20, y - 30, x + 44, y - 12, 'L', x + 27, y + 18, 'H', x - 27, 'Z')} fill={k.lit(base)} />
          </>
        );
      }
      case 'monkey': {
        const y = fy(26, 8);
        return (
          <>
            {maw(x, y + 19, 25)}
            <ellipse cx={x - 7} cy={y - 2} rx={3.6} ry={5} fill={nosy} transform={`rotate(20 ${x - 7} ${y})`} />
            <ellipse cx={x + 7} cy={y - 2} rx={3.6} ry={5} fill={nosy} transform={`rotate(-20 ${x + 7} ${y})`} />
          </>
        );
      }
      case 'koala': {
        const y = fy(10, 8);
        return (
          <>
            {maw(x, y + 48, 18)}
            <path d={pathOf('M', x, y - 24, 'C', x + 24, y - 24, x + 25, y + 34, x, y + 36, 'C', x - 25, y + 34, x - 24, y - 24, x, y - 24, 'Z')} fill={k.lit('#33303a')} />
            {shine(x, y - 4, 20)}
          </>
        );
      }
      case 'snout': {
        const y = fy(26, 12);
        const j = f.open * 34;
        return (
          <>
            {j > 3 ? <>{K.p(pathOf('M', x - 50, y + 12, 'C', x - 52, y + 48 + j, x + 52, y + 48 + j, x + 50, y + 12, 'Z'), down(base, 0.1), 0.85)}{k.f(pathOf('M', x - 42, y + 14, 'C', x - 40, y + 38 + j, x + 40, y + 38 + j, x + 42, y + 14, 'Z'), '#4a1220')}<ellipse cx={x} cy={y + 34 + j * 0.7} rx={22} ry={10} fill="#f0697a" /></> : null}
            {K.p(pathOf('M', x - 46, y - 14, 'C', x - 66, y + 4, x - 62, y + 40, x - 40, y + 38, 'Q', x, y + 46, x + 40, y + 38, 'C', x + 62, y + 40, x + 66, y + 4, x + 46, y - 14, 'C', x + 26, y - 30, x - 26, y - 30, x - 46, y - 14, 'Z'), base, 0.85)}
            <path d={pathOf('M', x - 48, y - 14, 'C', x - 26, y - 34, x + 26, y - 34, x + 48, y - 14, 'L', x + 40, y + 4, 'Q', x, y - 10, x - 40, y + 4, 'Z')} fill={k.lit(base)} />
            <ellipse cx={x - 18} cy={y - 4} rx={5} ry={6.5} fill={nosy} />
            <ellipse cx={x + 18} cy={y - 4} rx={5} ry={6.5} fill={nosy} />
            {j > 3 || coat === 'scales' ? <path d={pathOf('M', x - 38, y + 36, 'l', 6, 13, 'l', 7, -12, 'M', x + 38, y + 36, 'l', -6, 13, 'l', -7, -12, ...(face.eyes.slit ? ['M', x - 16, y + 39, 'l', 6, 11, 'l', 6, -10, 'M', x + 16, y + 39, 'l', -6, 11, 'l', -6, -10] : []))} fill="#fff" stroke={ink} strokeWidth={lw * 0.4} strokeLinejoin="round" /> : null}
            <path d={pathOf('M', x - 56, y + 18 - f.smile * 9, 'Q', x - 42, y + 38, x, y + 40, 'Q', x + 42, y + 38, x + 56, y + 18 - f.smile * 9)} {...lines} strokeWidth={lw} />
          </>
        );
      }
      case 'bill': case 'beak': case 'hook': {
        const y = fy(16, 8);
        const o = f.open * 22;
        const w = face.muzzle === 'bill' ? 44 : face.muzzle === 'hook' ? 26 : 27;
        const h = face.muzzle === 'bill' ? 22 : 30;
        const c1 = face.nose;
        const lean = yaw * (face.muzzle === 'bill' ? 22 : 16);
        return (
          <>
            {o > 1.5 ? <>{K.p(pathOf('M', x - w * 0.8, y + 6, 'Q', x + lean, y + h + o * 1.7, x + w * 0.8, y + 6, 'Z'), down(c1, 0.12), 0.8)}{k.f(pathOf('M', x - w * 0.56, y + 6, 'Q', x + lean, y + h * 0.6 + o * 1.4, x + w * 0.56, y + 6, 'Z'), '#4a1220')}</> : null}
            {face.muzzle === 'bill'
              ? K.p(pathOf('M', x - w, y + 4, 'C', x - w * 0.8, y - 22, x + w * 0.8, y - 22, x + w + lean * 0.4, y + 4, 'C', x + w * 0.9 + lean, y + 24, x - w * 0.4 + lean, y + 24, x - w, y + 4, 'Z'), c1, 0.85)
              : face.muzzle === 'hook'
                ? K.p(pathOf('M', x - w, y - 10, 'C', x - w * 0.5, y - 30, x + w * 0.5, y - 30, x + w, y - 10, 'C', x + w + lean * 0.6, y + 14, x + 8 + lean, y + 26, x + 2 + lean, y + 42, 'C', x - 4 + lean * 0.5, y + 24, x - w, y + 16, x - w, y - 10, 'Z'), c1, 0.85)
                : K.p(pathOf('M', x - w, y, 'Q', x - w * 0.3, y - 21, x + w * 0.4, y - 17, 'Q', x + w, y - 12, x + w, y, 'Q', x + w * 0.5 + lean, y + 9, x + lean, y + h, 'Q', x - w * 0.5 + lean * 0.4, y + 9, x - w, y, 'Z'), c1, 0.85)}
            {K.hi(pathOf('M', x - w * 0.5, y - 7, 'Q', x, y - 15, x + w * 0.4, y - 9, 'Q', x, y - 10, x - w * 0.5, y - 7, 'Z'), 0.5)}
          </>
        );
      }
      default: { // flat: a turtle, a sheep
        const y = fy(28, 6);
        return (
          <>
            {maw(x, y + 16, 24)}
            <path d={pathOf('M', x - 11, y - 4, 'q', 4, 6, 9, 5, 'M', x + 11, y - 4, 'q', -4, 6, -9, 5)} {...lines} stroke={lumOf(k.lit(base)) < 0.35 ? '#e9b0aa' : ink} strokeWidth={lw * 1.1} />
          </>
        );
      }
    }
  };

  const horns = (behind: boolean) => {
    const horn = '#e9dcc0';
    switch (face.horns) {
      case 'cow': return behind ? [-1, 1].map((s) => <React.Fragment key={s}>{K.p(pathOf('M', s * 44, -58, 'C', s * 84, -64, s * 104, -92, s * 92, -124, 'C', s * 84, -96, s * 64, -88, s * 34, -78, 'Z'), horn)}</React.Fragment>) : null;
      case 'goat': return behind ? [-1, 1].map((s) => <React.Fragment key={s}>{K.p(pathOf('M', s * 14, -62, 'C', s * 14, -120, s * 40, -156, s * 84, -158, 'C', s * 60, -138, s * 46, -108, s * 44, -60, 'Z'), '#8d7a68')}</React.Fragment>) : null;
      case 'antlers': return behind ? [-1, 1].map((s) => <React.Fragment key={s}>{K.s(pathOf('M', s * 26, -64, 'C', s * 34, -118, s * 84, -120, s * 88, -196, 'M', s * 62, -124, 'C', s * 50, -150, s * 46, -168, s * 50, -192, 'M', s * 76, -138, 'C', s * 104, -142, s * 116, -156, s * 122, -178), '#4a2f1c', 19)}{K.s(pathOf('M', s * 26, -64, 'C', s * 34, -118, s * 84, -120, s * 88, -196, 'M', s * 62, -124, 'C', s * 50, -150, s * 46, -168, s * 50, -192, 'M', s * 76, -138, 'C', s * 104, -142, s * 116, -156, s * 122, -178), '#c9a374', 11)}</React.Fragment>) : null;
      case 'giraffe': return behind ? [-1, 1].map((s) => <React.Fragment key={s}>{K.s(pathOf('M', s * 22, -66, 'L', s * 28, -112), down(base, 0.1), 13)}{K.p(oval(s * 29, -116, 13, 12), dark)}</React.Fragment>) : null;
      case 'dragon': return behind ? [-1, 1].map((s) => <React.Fragment key={s}>{K.p(pathOf('M', s * 24, -62, 'C', s * 30, -110, s * 50, -138, s * 86, -150, 'C', s * 72, -120, s * 66, -90, s * 56, -52, 'Z'), '#ffe2b0')}</React.Fragment>) : null;
      case 'unicorn': return behind ? null : <>{K.p(pathOf('M', fx(-13, 4), -60, 'L', fx(6, 10), -164, 'L', fx(17, 4), -62, 'Z'), '#ffd76a')}{K.s(pathOf('M', fx(-7, 5), -84, 'l', 20, -10, 'M', fx(-3, 7), -108, 'l', 14, -8), '#e0a53a', 5)}</>;
      case 'tusks': return behind ? null : [-1, 1].map((s) => <React.Fragment key={s}>{K.p(pathOf('M', fx(s * 40, 8), fy(34, 8), 'C', fx(s * 46, 10), fy(76, 8), fx(s * 58, 14), fy(86, 8), fx(s * 72, 18), fy(84, 8), 'C', fx(s * 68, 16), fy(70, 8), fx(s * 62, 10), fy(54, 8), fx(s * 56, 8), fy(30, 8), 'Z'), '#fffaf0', 0.7)}</React.Fragment>);
      default: return null;
    }
  };

  const facePaint = () => {
    if (face.muzzle === 'monkey') return <path d={pathOf('M', fx(0, 6), fy(-34), 'C', fx(18, 6), fy(-56), fx(62, 4), fy(-46), fx(56, 4), fy(-6), 'C', fx(86, 4), fy(20), fx(60, 4), fy(78), fx(0, 4), fy(76), 'C', fx(-60, 4), fy(78), fx(-86, 4), fy(20), fx(-56, 4), fy(-6), 'C', fx(-62, 4), fy(-46), fx(-18, 6), fy(-56), fx(0, 6), fy(-34), 'Z')} fill={k.lit(pale)} />;
    if (coat === 'mask') {
      const round = face.ear.kind === 'round';
      return (
        <>
          <path d={pathOf('M', fx(-120), fy(round ? 6 : 14), 'C', fx(-70), fy(round ? 12 : -4), fx(-34), fy(0), fx(0, 12), fy(round ? 4 : -14), 'C', fx(34), fy(0), fx(70), fy(round ? 12 : -4), fx(120), fy(round ? 6 : 14), 'V', 120, 'H', -120, 'Z')} fill={k.lit(pale)} />
          {round ? <path d={pathOf('M', fx(-92), fy(-16), 'C', fx(-50), fy(-38), fx(-14), fy(-24), fx(0, 6), fy(-10), 'C', fx(14), fy(-24), fx(50), fy(-38), fx(92), fy(-16), 'C', fx(80), fy(26), fx(34), fy(28), fx(14, 6), fy(8), 'H', fx(-14, 6), 'C', fx(-34), fy(28), fx(-80), fy(26), fx(-92), fy(-16), 'Z')} fill={k.lit(dark)} /> : null}
        </>
      );
    }
    if (coat === 'tabby' || coat === 'tiger') return <path d={pathOf('M', fx(0, 4), -90, 'V', fy(-48), 'M', fx(-22, 4), -90, 'Q', fx(-20, 4), fy(-66), fx(-15, 4), fy(-54), 'M', fx(22, 4), -90, 'Q', fx(20, 4), fy(-66), fx(15, 4), fy(-54), 'M', -108, fy(16), 'l', 28, 3, 'M', -106, fy(36), 'l', 26, -4, 'M', 108, fy(16), 'l', -28, 3, 'M', 106, fy(36), 'l', -26, -4)} {...lines} stroke={k.lit(dark)} strokeWidth={10} />;
    if (coat === 'zebra') return <path d={pathOf('M', fx(0, 4), -90, 'V', -46, 'M', fx(-16, 4), -90, 'L', fx(-10, 4), -40, 'M', fx(16, 4), -90, 'L', fx(10, 4), -40, 'M', -80, 6, 'l', 26, 8, 'M', 80, 6, 'l', -26, 8)} {...lines} stroke={k.lit(dark)} strokeWidth={7} />;
    if (coat === 'socks') return <path d={pathOf('M', fx(0, 8), -58, 'C', fx(16, 8), -40, fx(13, 14), 10, fx(18, 18), 50, 'H', fx(-18, 18), 'C', fx(-13, 14), 10, fx(-16, 8), -40, fx(0, 8), -58, 'Z')} fill="#fffaf0" />;
    if (coat === 'patches') return <path d={pathOf('M', -120, -120, 'H', fx(-6, 4), 'C', fx(-4, 4), -40, fx(-10, 4), fy(26), fx(-62, 2), fy(26), 'L', -120, 40, 'Z')} fill={k.lit(dark)} />;
    if (coat === 'saddle') return <path d={pathOf('M', fx(0, 8), fy(-54), 'C', fx(12, 8), fy(-40), fx(12, 12), fy(-10), fx(24, 14), fy(14), 'H', fx(-24, 14), 'C', fx(-12, 12), fy(-10), fx(-12, 8), fy(-40), fx(0, 8), fy(-54), 'Z')} fill={k.lit(pale)} />;
    if (coat === 'spots' && face.horns !== 'antlers') return [[-52, -52], [-22, -66], [16, -64], [48, -54], [-70, -20], [70, -22], [-4, -46]].map(([x, y], i) => <ellipse key={i} cx={fx(x!, 2)} cy={fy(y!)} rx={6.5} ry={5.4} fill={k.lit(dark)} />);
    return null;
  };

  return (
    <g transform={`translate(${pathOf(at[0], at[1])}) rotate(${(f.tilt + turned * 0.55).toFixed(2)}) scale(${face.size})`}>
      {face.mane === 'lion' ? (
        <>
          {K.p(petals(0, 6, 128 + 3 * sin(since * 2), 15, since), dark)}
          {K.f(petals(0, 6, 108, 13, since + 2), up(dark, 0.12))}
        </>
      ) : null}
      {horns(true)}
      {crest === 'cock' ? K.p(pathOf('M', -34, -74, 'C', -58, -118, -26, -132, -16, -106, 'C', -14, -144, 20, -146, 20, -108, 'C', 34, -132, 62, -112, 40, -72, 'Z'), '#e8433f') : null}
      {crest === 'parrot' ? [-26, -6, 14].map((x, i) => <React.Fragment key={i}>{K.p(pathOf('M', x - 6, -74, 'C', x - 40 - i * 4, -112, x - 44, -140 - i * 8, x - 34, -160 - i * 6, 'C', x - 8, -140, x + 8, -110, x + 14, -76, 'Z'), i % 2 ? pale : base)}</React.Fragment>) : null}
      {front ? null : ear(-1)}
      {front ? null : ear(1)}
      {K.p(skull, coat === 'plain' && face.muzzle === 'beak' ? base : base, 1.15)}
      {k.within(skull, (
        <>
          {facePaint()}
          <path data-shade d={k.L.from < 0 ? 'M120 -100 L120 120 L-30 120 C52 96 78 40 62 -100Z' : 'M-120 -100 L-120 120 L30 120 C-52 96 -78 40 -62 -100Z'} fill="#1c1440" opacity={0.13} />
          {k.L.rim ? <path data-shade d={k.L.from < 0 ? 'M-120 -100 V110 H-74 C-88 60 -90 0 -80 -60Z' : 'M120 -100 V110 H74 C88 60 90 0 80 -60Z'} fill={k.L.rim} opacity={0.6} /> : null}
          <g fill="#ff6f6f" opacity={0.14 + 0.2 * clamp(f.smile, 0, 1)}>
            <ellipse cx={fx(-face.skull[2] * 0.72, 2)} cy={fy(28)} rx={17} ry={11} />
            <ellipse cx={fx(face.skull[2] * 0.72, 2)} cy={fy(28)} rx={17} ry={11} />
          </g>
        </>
      ))}
      {coat === 'wool' ? K.p(petals(0, -66, 46, 8, 0), pale) : null}
      {face.mane === 'horse' ? K.p(pathOf('M', -24, -84, 'C', 4, -96, 34, -82, 28, -30, 'C', 22, -44, 14, -48, 8, -30, 'C', 0, -50, -8, -46, -14, -28, 'C', -28, -48, -34, -70, -24, -84, 'Z'), dark, 0.8) : null}
      {front ? ear(-1) : null}
      {front ? ear(1) : null}
      {face.muzzle === 'long' ? muzzle() : null}
      {eye(-1)}
      {eye(1)}
      {face.muzzle === 'long' ? null : muzzle()}
      {horns(false)}
      {crest === 'cock' ? K.p(pathOf('M', fx(-8, 12), fy(46, 6), 'C', fx(-26, 12), fy(86, 6), fx(6, 12), fy(92, 6), fx(4, 12), fy(50, 6), 'C', fx(12, 12), fy(92, 6), fx(36, 12), fy(80, 6), fx(16, 12), fy(46, 6), 'Z'), '#e8433f', 0.8) : null}
      {brow(-1)}
      {brow(1)}
      {face.whiskers ? <path d={[-1, 1].map((s) => [0, 1, 2].map((i) => pathOf('M', fx(s * 40, 10), fy(38 + i * 5, 6), 'Q', fx(s * 78, 8), fy(28 + i * 11 + 2 * sin(since * 3 + i), 6), fx(s * 112, 6), fy(24 + i * 17, 6))).join('')).join('')} {...lines} strokeWidth={lw * 0.55} opacity={0.75} /> : null}
      {f.lid > 0.9 || f.knit < 0.7 || f.shiver < 0.4 ? null : <path d={pathOf('M', fx(74), fy(-60), 'c', -10, 16, -8, 24, 0, 24, 's', 10, -8, 0, -24, 'Z')} fill="#8fd6ff" stroke="#4a9fd0" strokeWidth={3} />}
    </g>
  );
};

/** A ruffled ring: a lion's mane, a tuft of wool. */
function petals(x: number, y: number, r: number, n: number, t: number): string {
  let d = '';
  for (let i = 0; i < n; i++) {
    const a = (i / n) * TAU;
    const b = ((i + 1) / n) * TAU;
    const p: Pt = [x + cos(a) * r * 0.86, y + sin(a) * r * 0.86];
    const q: Pt = [x + cos(b) * r * 0.86, y + sin(b) * r * 0.86];
    const m = (a + b) / 2 + 0.03 * sin(t * 2 + i);
    if (!i) d += `M${pathOf(...p)}`;
    d += `Q${pathOf(x + cos(m) * r * 1.3, y + sin(m) * r * 1.3, ...q)}`;
  }
  return `${d}Z`;
}
const lumOf = (c: string) => {
  const n = parseInt(c.slice(1, 7), 16);
  return (0.2126 * (n >> 16) + 0.7152 * ((n >> 8) & 255) + 0.0722 * (n & 255)) / 255;
};

// ---- birds -------------------------------------------------------------------------------

function birdBones(c: Bird, f: BeastPose, since: number, gone: number, seed: number) {
  const R = 100 * c.face.size;
  const flying = f.flap > 0.8;
  const down_ = Math.max(f.sit * 0.8, f.lie);
  const L = c.leg * (1 - 0.86 * down_);
  const upA = lerp(c.up, 8, flying ? 1 : 0) * DEG;
  const step = Math.max(1, stepOf(c, f));
  const cyc = gone / step;
  const waddle = c.up > 70 && f.stride ? 7 * sin(cyc * TAU) : 0;
  const breath = 1 + 0.015 * sin(since * 2.6 + seed);
  const hipY = -(L + c.ry * (0.9 - 0.1 * sin(upA)));
  const rise = (c.rx - c.ry) * sin(upA);
  const B: Pt = [0, hipY - rise + (f.stride ? 3 * sin(cyc * TAU * 2) : 0)];
  const along: Pt = [cos(upA), -sin(upA)];
  const on = (a: number, b: number): Pt => [B[0] + along[0] * a * c.rx + along[1] * b * c.ry, B[1] + along[1] * a * c.rx - along[0] * b * c.ry];
  const n0 = on(0.62, 0.38);
  let head: Pt = [n0[0] + (c.neck > 100 ? c.neck * 0.22 : c.neck * 0.62 + R * 0.12), n0[1] - c.neck - R * 0.34];
  if (f.hy > 100) head = [lerp(head[0], n0[0] + c.neck * 0.7 + R * 0.7, f.hy / 1000), lerp(head[1], -R * 0.7, f.hy / 1000)];
  else head = [head[0] + f.hx * (R / 66) + (f.stride ? 6 * sin(cyc * TAU * 2) : 0), head[1] + f.hy * (R / 66)];
  if (f.lie > 0.5 && f.lid > 0.5) head = [head[0] - R * 0.3, head[1] + R * 0.4];
  return { R, flying, cyc, waddle, breath, rise, B, on, n0, head };
}

/** The middle of its head and how big that is, in its own units: what people look at and stroke. */
export function headOf(c: Creature, f: BeastPose, since: number, gone: number, seed: number): { at: Pt; r: number } {
  if (c.family === 'four') return { at: quadBones(c, f, since, gone, seed).head, r: 88 * c.face.size };
  if (c.family === 'bird') return { at: birdBones(c, f, since, gone, seed).head, r: 92 * c.face.size };
  const high = { fish: 0.5, shark: 0.5, whale: 0.5, octopus: 0.62, jellyfish: 0.66, crab: 0.6, bee: 0.5, butterfly: 0.55, ladybird: 0.4, spider: 0.46, snail: 0.55, snake: 0.8, frog: 0.6, ghost: 0.72, robot: 0.78, alien: 0.7, monster: 0.62 }[c.family];
  const fore = { fish: 0.24, shark: 0.34, whale: 0.32, ladybird: 0.3, snail: 0.38, snake: 0.3, frog: 0.2, bee: 0.18 }[c.family as string] ?? 0;
  return { at: [c.w * fore, -c.h * high], r: { whale: 0.22, shark: 0.2, robot: 0.3, alien: 0.32, snake: 0.16 }[c.family as string] !== undefined ? c.w * ({ whale: 0.22, shark: 0.2, robot: 0.3, alien: 0.38, snake: 0.16 }[c.family as string] ?? 0.3) : c.h * 0.34 };
}

const Fowl: React.FC<BeastView & { c: Bird }> = ({ c, k, f, coat, accent, since, gone, seed }) => {
  const [base, front, wing, legs] = coloursOf(c.colours, coat, accent);
  const own: typeof c.colours = coat ? [base, front, wing, c.colours[3]] : [base, front, wing, legs];
  const { R, flying, cyc, waddle, breath, rise, B, on, n0, head } = birdBones(c, f, since, gone, seed);
  const P = (p: Pt) => pathOf(p[0], p[1]);
  const body = `M${P(on(-1, 0.1))}C${P(on(-0.86, 0.9))} ${P(on(-0.1, 1.12 * breath))} ${P(on(0.5, 0.9 * breath))}C${P(on(0.96, 0.68))} ${P(on(1.06, 0.1))} ${P(on(0.94, -0.24))}C${P(on(0.8, -0.86 * breath))} ${P(on(0.16, -1.08 * breath))} ${P(on(-0.34, -0.8))}C${P(on(-0.72, -0.58))} ${P(on(-0.96, -0.2))} ${P(on(-1, 0.1))}Z`;
  const swan = c.neck > 100;
  const bend: Pt = swan ? [n0[0] + c.neck * 0.34, n0[1] - c.neck * 0.24] : [(n0[0] + head[0]) / 2, (n0[1] + head[1]) / 2];
  const nw = swan ? R * 0.92 : Math.min(c.ry * 1.5, R * 1.5);
  const line = swan
    ? Array.from({ length: 13 }, (_, i) => {
        const q = i / 12;
        const a = [n0, [n0[0] + c.neck * 0.5, n0[1] - c.neck * 0.16] as Pt, [n0[0] - c.neck * 0.26, n0[1] - c.neck * 0.62] as Pt, head];
        const w = [(1 - q) ** 3, 3 * q * (1 - q) ** 2, 3 * q * q * (1 - q), q ** 3];
        return { p: [0, 1].map((x) => a.reduce((sum, p, j) => sum + p[x]! * w[j]!, 0)) as unknown as Pt, k: q };
      })
    : limbLine(n0, bend, head, 0.6);
  const neck = tube(line, nw * (swan ? 1.3 : 1.12), nw * (swan ? 0.72 : 0.9), -1);
  const leg = (far: boolean) => {
    if (flying) return <g key={`${far}`}>{k.s(pathOf('M', on(-0.3, -0.7)[0] + (far ? 10 : 0), on(-0.3, -0.7)[1], 'l', -26, 14), far ? down(own[3], 0.2) : own[3], 7)}</g>;
    const s = f.stride ? pace(cyc + (far ? 0.5 : 0), f.stride * (c.leg + 14) * 0.42, f.lift * (c.leg + 14)) : ([0, 0] as Pt);
    const hip: Pt = [B[0] + (far ? 15 : -11) * (c.rx / 70), Math.min(-4, B[1] + c.ry * 0.62 + rise * 0.7)];
    const to: Pt = [hip[0] + s[0] + 5, Math.min(-4, s[1] - 4)];
    const q = joint(hip, to, c.leg * 0.56 + 4, c.leg * 0.56 + 4, -1);
    const colour = far ? down(own[3], 0.2) : own[3];
    const w = c.up > 70 ? 11 : 7 + c.leg * 0.02;
    return (
      <g key={`${far}`}>
        {k.s(pathOf('M', ...hip, 'L', ...q.j, 'L', ...q.end), k.ink.edge(colour), w + k.ink.w * 1.6)}
        {k.s(pathOf('M', ...hip, 'L', ...q.j, 'L', ...q.end), colour, w)}
        {k.p(pathOf('M', q.end[0] - 9, q.end[1] + 4, 'L', q.end[0] + 6, q.end[1] - 6, 'Q', q.end[0] + 27, q.end[1] - 4, q.end[0] + 30, q.end[1] + 4, 'Z'), colour, 0.8)}
      </g>
    );
  };
  const beat = f.flap * sin(since * f.flapHz * TAU);
  const wingAt = on(0.3, 0.42);
  const W = c.rx * (c.flightless ? 1.1 : 1.24);
  const feather = (far: boolean) => {
    const a = f.flap > 0.05 ? -40 - 70 * beat * Math.min(1, f.flap) - 30 * f.flap : 0;
    const lift = Math.min(1, f.flap * 1.3);
    const fold = c.flightless ? 98 + (f.pk ? -120 * f.pk * (0.6 + 0.4 * sin(since * 13)) : 0) - 60 * f.flap * (0.6 + 0.4 * beat) + (f.stride ? -26 + 8 * sin(cyc * TAU) : 0) : lerp((c.up - 14) * 0.85, a, lift);
    const len = W * (1 + 0.5 * lift);
    const hh = c.ry * (c.flightless ? 0.42 : 0.78 + 0.3 * lift);
    const d = c.flightless
      ? pathOf('M', -6, -hh * 0.8, 'C', len * 0.5, -hh * 1.3, len * 0.96, -hh * 0.5, len, 0, 'C', len * 0.8, hh * 0.7, len * 0.3, hh, -6, hh * 0.8, 'Z')
      : pathOf('M', hh * 0.2, -hh * 0.62, 'C', -len * 0.3, -hh * 0.96, -len * 0.8, -hh * 0.5, -len * 1.04, hh * 0.06, 'Q', -len * 0.86, hh * 0.24, -len * 0.74, hh * 0.18, 'Q', -len * 0.72, hh * 0.54, -len * 0.48, hh * 0.44, 'Q', -len * 0.44, hh * 0.82, -len * 0.18, hh * 0.66, 'C', hh * 0.2, hh * 0.7, hh * 0.6, -hh * 0.2, hh * 0.2, -hh * 0.62, 'Z');
    const p: Pt = [wingAt[0] + (far ? 14 : 0), wingAt[1] - (far ? 4 : 0)];
    return (
      <g key={`w${far}`} transform={`translate(${P(p)}) rotate(${(c.flightless ? fold : -fold).toFixed(1)}) ${!c.flightless && lift > 0.05 ? `scale(1 ${lerp(1, -1, clamp(lift, 0, 1) * 0) })` : ''}`}>
        {k.p(d, far ? down(wing, 0.2) : wing)}
        {c.flightless ? null : k.s(pathOf('M', -len * 0.7, hh * 0.14, 'Q', -len * 0.4, hh * 0.1, -len * 0.2, -hh * 0.16, 'M', -len * 0.46, hh * 0.38, 'Q', -len * 0.24, hh * 0.3, -len * 0.06, 0), down(wing, 0.2), 4)}
      </g>
    );
  };
  const tl = c.tailLen;
  const ta = on(-0.86, 0.18);
  const wag = f.tailW * 0.3 * sin(since * f.tailHz * TAU) + f.tailA * 0.4;
  const tail = c.tail === 'cock'
    ? <g transform={`rotate(${(wag * 0.5).toFixed(1)} ${P(ta)})`}>{[0, 1, 2].map((i) => <React.Fragment key={i}>{k.p(pathOf('M', ta[0] + 16, ta[1] - 4 + i * 8, 'C', ta[0] - tl * 0.3, ta[1] - tl * (1.0 - i * 0.2), ta[0] - tl * (0.7 + i * 0.12), ta[1] - tl * (1.0 - i * 0.3), ta[0] - tl * (0.9 + 0.06 * i), ta[1] - tl * (0.5 - i * 0.36), 'C', ta[0] - tl * 0.62, ta[1] - tl * (0.6 - i * 0.3), ta[0] - tl * 0.3, ta[1] - tl * 0.2, ta[0] + 14, ta[1] + 22, 'Z'), i % 2 ? wing : base)}</React.Fragment>)}</g>
    : <g transform={`rotate(${(-c.up * 0.7 + wag).toFixed(1)} ${P(ta)})`}>{k.p(pathOf('M', ta[0] + 22, ta[1] - 13, 'L', ta[0] - tl, ta[1] - 15, 'Q', ta[0] - tl * 1.06, ta[1] + 3, ta[0] - tl * 0.96, ta[1] + 14, 'L', ta[0] + 22, ta[1] + 18, 'Z'), wing)}{tl > 50 ? k.s(pathOf('M', ta[0] - tl * 0.9, ta[1], 'H', ta[0]), down(wing, 0.2), 4) : null}</g>;
  const pale = c.up > 70
    ? <ellipse cx={on(0, 0)[0] + c.ry * 0.36} cy={on(-0.12, 0)[1]} rx={c.ry * 0.86} ry={c.rx * 0.94} fill={k.lit(front)} />
    : <path d={`M${P(on(1.2, 0.5))}C${P(on(0.5, 0.2))} ${P(on(0.3, -0.5))} ${P(on(-0.6, -0.66))}L${P(on(-0.2, -1.6))}L${P(on(1.4, -1.2))}Z`} fill={k.lit(front)} />;
  return (
    <g transform={`rotate(${(f.spin + waddle).toFixed(2)}) scale(${(1 - f.squash * 0.6).toFixed(4)} ${(1 + f.squash).toFixed(4)})`}>
      {feather(true)}
      {leg(true)}
      {tail}
      {united(k, [body, neck.body], base)}
      {k.within(`${body} ${neck.body}`, (
        <>
          {swan ? null : pale}
          <path d={`M${P(on(-1.2, -0.2))}C${P(on(-0.4, -0.72))} ${P(on(0.4, -0.7))} ${P(on(1.2, -0.3))}L${P(on(1.2, -1.6))}L${P(on(-1.2, -1.6))}Z`} fill="#1c1440" opacity={0.13} />
          <ellipse cx={head[0]} cy={head[1] + R * 0.8} rx={R * 0.95} ry={R * 0.3} fill="#1c1440" opacity={swan ? 0 : 0.14} />
        </>
      ))}
      {leg(false)}
      {feather(false)}
      <BeastHead k={k} face={c.face} at={head} f={f} colours={[base, front, wing, front]} coat={c.up > 80 && c.face.eyes.r > 28 ? 'mask' : c.flightless ? 'mask' : 'plain'} since={since} seed={seed} turned={f.pitch} crest={c.crest} />
    </g>
  );
};

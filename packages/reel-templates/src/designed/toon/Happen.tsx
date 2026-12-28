/**
 * What happens to things and people by itself: the toast burns, the laptop sparks, the pipe
 * leaks, the phone rings, the boss lets off steam, a question mark pops up over the cat. Drawn
 * over whatever it happens to, in the scene's own px, worked out from the time.
 */
import React from 'react';
import { clamp, lerp, smooth, type Pt } from './rig';

/** How long each goes on by itself, seconds; what isn't here goes on until the scene ends. */
const LASTS: Record<string, number> = { spark: 1.1, explode: 1.3, ring: 1.6, confetti: 2.2, hearts: 2.4, question: 1.7, exclaim: 1.3, idea: 1.8, dizzy: 2.4, splash: 0.8 };
export const HAPPENS = ['spark', 'smoke', 'steam', 'burn', 'leak', 'ring', 'sparkle', 'explode', 'stink', 'music', 'hearts', 'confetti', 'splash', 'question', 'exclaim', 'idea', 'dizzy', 'crumble'];
const KNOWN = new Set(HAPPENS);
export const happens = (what: string): boolean => KNOWN.has(what);
/** Over somebody's head, not all round them. */
export const OVERHEAD = new Set(['steam', 'smoke', 'burn', 'question', 'exclaim', 'idea', 'dizzy', 'hearts', 'music', 'spark', 'ring']);

export interface Happening {
  what: string;
  /** Seconds since it started, and until it stops. */
  u: number;
  left: number;
  /** Base middle, width and height of what it happens to, and where the floor is, px. */
  x: number;
  y: number;
  w: number;
  h: number;
  floor: number;
  /** px per figure unit. */
  k: number;
  ink: string;
  lw: number;
  /** Out of somebody's ears and off their hair, not off a lid. */
  head?: boolean;
  seed: number;
}

const TAU = Math.PI * 2;
const s = Math.sin;
const c = Math.cos;
const rnd = (n: number) => { const x = Math.sin(n * 91.3 + 7.1) * 43758.5453; return x - Math.floor(x); };
/** `n` bits let go one after another, each `life` seconds long: which one, and how far through it is. */
const stream = (u: number, n: number, life: number) => Array.from({ length: n }, (_, i) => { const at = u / life - i / n; return { i, on: at >= 0, turn: Math.floor(at), q: at - Math.floor(at) }; }).filter((b) => b.on);
const star = (r: number) => `M0 ${-r}Q${r * 0.12} ${-r * 0.12} ${r} 0Q${r * 0.12} ${r * 0.12} 0 ${r}Q${-r * 0.12} ${r * 0.12} ${-r} 0Q${-r * 0.12} ${-r * 0.12} 0 ${-r}Z`;
const burst = (r: number, n: number, seed: number) => Array.from({ length: n * 2 }, (_, i) => { const a = (i / (n * 2)) * TAU; const d = i % 2 ? r * 0.56 : r * (0.84 + 0.3 * rnd(i + seed)); return `${i ? 'L' : 'M'}${(c(a) * d).toFixed(1)} ${(s(a) * d).toFixed(1)}`; }).join('') + 'Z';
const HEART = 'M0 16C-26 -4 -20 -26 -7 -24C-2 -23 0 -18 0 -14C0 -18 2 -23 7 -24C20 -26 26 -4 0 16Z';
const NOTES = ['M-7 8a8 6 0 1 0 1 2V-22L16 -28V-4a8 6 0 1 0 5 5V-40L-12 -31V0Z', 'M-4 6a9 7 0 1 0 3 4V-24Q12 -20 10 -4Q22 -22 2 -40H-4Z'];
const flame = (w: number, h: number, lick: number) => `M${-w / 2} 0Q${-w * 0.66} ${-h * 0.42} ${-w * 0.12 + lick * 0.4} ${-h * 0.66}Q${lick * 0.5} ${-h * 0.84} ${lick} ${-h}Q${w * 0.24 + lick * 0.6} ${-h * 0.7} ${w * 0.36} ${-h * 0.5}Q${w * 0.72} ${-h * 0.24} ${w / 2} 0Q0 ${h * 0.1} ${-w / 2} 0Z`;
const bolt = (len: number, seed: number): string => { let d = 'M0 0'; for (let i = 1; i <= 4; i++) d += `L${((len * i) / 4).toFixed(1)} ${(i === 4 ? 0 : (i % 2 ? -1 : 1) * len * (0.1 + 0.12 * rnd(seed + i))).toFixed(1)}`; return d; };

/** Tied to when it goes on and stops, 0..1. */
const life = (d: Happening, on = 0.25, off = 0.25) => smooth(d.u / on) * smooth(d.left / off);

function draw(d: Happening): React.ReactNode {
  const { what, u, x, y, w, h, k, floor, ink, lw, seed } = d;
  const pen = (by = 1) => (lw > 0 ? { stroke: ink, strokeWidth: 4 * lw * k * by, strokeLinejoin: 'round' as const, strokeLinecap: 'round' as const } : {});
  const top = y - h;
  const a = life(d);
  // Small things still smoke like things you can see smoke.
  const big = clamp(w, 90 * k, 520 * k);
  switch (what) {
    case 'burn': {
      const n = clamp(Math.round(big / (62 * k)), 2, 7);
      const tall = clamp(h * 0.55, 110 * k, 260 * k) * a;
      const base = top + Math.min(h * 0.3, 60 * k);
      const row = (fill: string, by: number, edge: boolean, phase: number) => Array.from({ length: n }, (_, i) => {
        const at = n === 1 ? 0 : (i / (n - 1) - 0.5) * big * 0.82;
        const arch = 1 - 0.42 * Math.abs(at / (big * 0.5 || 1));
        const t = u * (7 + 2 * rnd(i + seed)) + i * 2.1 + phase;
        return <path key={`${fill}${i}`} transform={`translate(${(x + at).toFixed(1)} ${base.toFixed(1)})`} d={flame((big / n) * 1.5 * by, tall * arch * by * (0.82 + 0.2 * s(t)), 16 * k * s(t * 0.7) * by)} fill={fill} {...(edge ? pen(0.8) : {})} />;
      });
      return <g>
        {stream(u, 7, 1.7).map(({ i, turn, q }) => <circle key={`s${i}`} cx={x + (rnd(i + turn * 3) - 0.5) * big * 0.6 + 40 * k * s(q * 4 + i)} cy={base - tall * 0.8 - 300 * k * q} r={(20 + 46 * q) * k} fill="#4a4652" opacity={0.42 * (1 - q) * a} />)}
        <ellipse cx={x} cy={base - tall * 0.35} rx={big * 0.95} ry={tall * 1.1} fill="#ff9a2e" opacity={0.16 * a} />
        {row('#f0562b', 1, true, 0)}{row('#ffa52e', 0.68, false, 1)}{row('#ffe37a', 0.38, false, 2)}
        {stream(u, 6, 1).map(({ i, turn, q }) => <circle key={`e${i}`} cx={x + (rnd(i * 3 + turn) - 0.5) * big + 20 * k * s(q * 9)} cy={base - tall * 0.6 - 200 * k * q} r={4.5 * k * (1 - q)} fill="#ffd15c" />)}
      </g>;
    }
    case 'smoke':
      return <g>{stream(u, 9, 2.1).map(({ i, turn, q }) => <circle key={i} cx={x + (rnd(i + turn * 5) - 0.5) * big * 0.4 + 54 * k * q * s(q * 4 + i * 1.3)} cy={top + 10 * k - 340 * k * q} r={(18 + 56 * Math.sqrt(q)) * k} fill={i % 2 ? '#7d7a88' : '#615e6c'} opacity={0.62 * (1 - q) ** 1.2 * a} />)}</g>;
    case 'steam': {
      if (d.head) {
        // Both ears, like a kettle.
        return <g>{[-1, 1].map((side) => <g key={side} transform={`translate(${x + side * w * 0.5} ${y - h * 0.44})`}>{stream(u, 7, 0.62).map(({ i, turn, q }) => <circle key={i} cx={side * (14 + 170 * q) * k} cy={(-26 * q + 22 * (rnd(i + turn * 3) - 0.5)) * k} r={(10 + 26 * q) * k} fill="#ffffff" {...pen(0.55)} strokeOpacity={0.5} opacity={0.95 * (1 - q) * a} />)}</g>)}</g>;
      }
      return <g fill="none" strokeLinecap="round">{[-0.28, 0, 0.28].map((off, i) => {
        const q = ((u * 0.62 + i * 0.37) % 1);
        const x0 = x + off * big;
        const y0 = top - 10 * k - 130 * k * q;
        const wig = 22 * k * (i % 2 ? -1 : 1);
        return <path key={i} d={`M${x0} ${y0}q${wig} ${-34 * k} 0 ${-66 * k}q${-wig} ${-34 * k} 0 ${-66 * k}`} stroke="#ffffff" strokeWidth={15 * k} opacity={0.8 * a * s(q * Math.PI)} />;
      })}</g>;
    }
    case 'spark': {
      const n = Math.floor(u / 0.16);
      const q = (u % 0.16) / 0.16;
      const from: Pt = [x + (rnd(n + seed) - 0.5) * w * 0.7, top + h * 0.3 * rnd(n * 3 + seed)];
      return <g opacity={smooth(d.left / 0.1)}>
        <path transform={`translate(${from[0]} ${from[1]}) scale(${(0.7 + 0.5 * q).toFixed(2)})`} d={burst(54 * k, 7, n)} fill="#fff6b8" opacity={0.95 - 0.5 * q} />
        {[0, 1, 2, 3].map((i) => <path key={i} transform={`translate(${from[0]} ${from[1]}) rotate(${(i * 90 + 70 * rnd(n + i) - 20).toFixed(0)})`} d={bolt((90 + 60 * rnd(n * 5 + i)) * k, n + i)} fill="none" stroke={i % 2 ? '#6fd3ff' : '#ffd83b'} strokeWidth={9 * k} strokeLinejoin="round" strokeLinecap="round" />)}
        {stream(u, 10, 0.55).map(({ i, turn, q: v }) => { const ang = rnd(i + turn * 7) * Math.PI; const far = (120 + 90 * rnd(i)) * k * v; return <circle key={i} cx={x + c(ang) * far} cy={top - s(ang) * far + 260 * k * v * v} r={6 * k * (1 - v * 0.6)} fill="#ffd83b" />; })}
      </g>;
    }
    case 'leak': case 'splash': {
      const wet = '#6fc4f2';
      const from = y - Math.min(h * 0.3, 90 * k);
      const drop = Math.max(40 * k, floor - from);
      if (what === 'splash') return <g>{Array.from({ length: 16 }, (_, i) => { const ang = -Math.PI * (0.08 + 0.84 * (i / 15)); const v = (240 + 260 * rnd(i + seed)) * k; return <ellipse key={i} cx={x + c(ang) * v * u} cy={top + s(ang) * v * u * 1.5 + 900 * k * u * u} rx={8 * k} ry={12 * k} fill={wet} opacity={1 - smooth((u - 0.45) / 0.3)} />; })}</g>;
      return <g>
        <ellipse cx={x} cy={floor + 6 * k} rx={big * (0.3 + 0.8 * smooth(u / 2.4)) * a} ry={18 * k * a} fill={wet} opacity={0.8} {...pen(0.4)} strokeOpacity={0.4} />
        {[-0.3, 0.12, 0.36].map((off, i) => stream(u + i * 0.13, 3, 0.52).map(({ i: j, q }) => <path key={`${i}${j}`} transform={`translate(${x + off * w} ${from + drop * q * q})`} d={`M0 ${-16 * k}Q${10 * k} 0 0 ${7 * k}Q${-10 * k} 0 0 ${-16 * k}Z`} fill={wet} {...pen(0.4)} strokeOpacity={0.5} />))}
      </g>;
    }
    case 'ring':
      return <g fill="none" stroke={lw > 0 ? ink : '#fff'} strokeWidth={9 * k} strokeLinecap="round">{[-1, 1].map((side) => [0, 1, 2].map((i) => {
        const r = (46 + i * 34) * k;
        const cx = x + side * (w * 0.5 + 6 * k);
        const cy = y - h * 0.62;
        return <path key={`${side}${i}`} d={`M${cx + side * r * 0.72} ${cy - r * 0.7}Q${cx + side * r * 1.24} ${cy} ${cx + side * r * 0.72} ${cy + r * 0.7}`} opacity={a * clamp(1.2 - Math.abs(((u * 4) % 3.6) - i), 0, 1)} />;
      }))}</g>;
    case 'sparkle':
      return <g opacity={a}>{Array.from({ length: 7 }, (_, i) => {
        const v = (u * 0.9 + i / 7) % 1;
        const n = Math.floor(u * 0.9 + i / 7) * 7 + i;
        return <path key={i} transform={`translate(${x + (rnd(n + seed) - 0.5) * (w + 90 * k)} ${y - rnd(n * 3 + seed) * (h + 60 * k)}) scale(${s(v * Math.PI).toFixed(3)})`} d={star((26 + 22 * rnd(n * 5)) * k)} fill="#fff7c9" stroke="#ffcf3d" strokeWidth={4 * k} />;
      })}</g>;
    case 'explode': {
      const r = clamp(Math.max(w, h) * 0.8, 170 * k, 520 * k);
      const cy = y - h / 2;
      const go = 1 - (1 - clamp(u / 0.18, 0, 1)) ** 3;
      const fade = 1 - smooth((u - 0.3) / 0.25);
      return <g>
        {Array.from({ length: 12 }, (_, i) => { const ang = (i / 12) * TAU; const q = clamp((u - 0.08) / 1.1, 0, 1); return <circle key={i} cx={x + c(ang) * r * (0.35 + 0.75 * Math.sqrt(q))} cy={cy + s(ang) * r * (0.3 + 0.6 * Math.sqrt(q)) - 90 * k * q} r={r * (0.2 + 0.16 * rnd(i)) * (1 - 0.35 * q)} fill={i % 3 ? '#6b6776' : '#8b8797'} opacity={u > 0.08 ? 0.75 * (1 - q) : 0} />; })}
        {fade > 0 ? <g opacity={fade}><path transform={`translate(${x} ${cy}) scale(${go.toFixed(3)})`} d={burst(r, 11, seed)} fill="#f0562b" {...pen(1.2)} /><path transform={`translate(${x} ${cy}) scale(${go.toFixed(3)}) rotate(12)`} d={burst(r * 0.7, 10, seed + 3)} fill="#ffb52e" /><path transform={`translate(${x} ${cy}) scale(${go.toFixed(3)}) rotate(-9)`} d={burst(r * 0.4, 9, seed + 5)} fill="#fff3b0" /></g> : null}
        {Array.from({ length: 10 }, (_, i) => { const ang = rnd(i + seed) * TAU; const v = (380 + 420 * rnd(i * 3)) * k; return <rect key={i} x={-9 * k} y={-6 * k} width={(14 + 14 * rnd(i)) * k} height={12 * k} transform={`translate(${x + c(ang) * v * u} ${cy + s(ang) * v * u + 700 * k * u * u}) rotate(${(u * 700 * (rnd(i * 7) - 0.5)).toFixed(0)})`} fill={i % 2 ? '#3c3a46' : '#ffb52e'} opacity={1 - smooth((u - 0.8) / 0.4)} />; })}
      </g>;
    }
    case 'stink':
      return <g fill="none" strokeLinecap="round" opacity={a}>{[-0.4, 0, 0.4].map((off, i) => { const v = u * 1.4 + i; const x0 = x + off * big; const wig = 20 * k * s(v * 2); return <path key={i} d={`M${x0} ${top - 6 * k}q${wig + 16 * k} ${-28 * k} 0 ${-54 * k}q${wig - 32 * k} ${-28 * k} 0 ${-54 * k}`} stroke="#8fae3c" strokeWidth={10 * k} opacity={0.55 + 0.4 * s(v * 3)} />; })}{stream(u, 3, 1.6).map(({ i, q }) => <circle key={`f${i}`} cx={x + c(q * TAU + i * 2) * big * 0.6} cy={top - 60 * k + s(q * TAU * 2 + i) * 40 * k} r={5 * k} fill="#2c2a30" stroke="none" />)}</g>;
    case 'music': case 'hearts':
      return <g opacity={a}>{stream(u, 5, 1.7).map(({ i, turn, q }) => { const n = i + turn * 5; return <path key={i} transform={`translate(${x + (rnd(n + seed) - 0.5) * (big + 60 * k) + 26 * k * s(q * 7 + i)} ${top - 230 * k * q}) rotate(${(14 * s(q * 6 + i)).toFixed(1)}) scale(${(k * (what === 'hearts' ? 1.7 : 1.5) * smooth(q / 0.15) * (1 - smooth((q - 0.75) / 0.25))).toFixed(3)})`} d={what === 'hearts' ? HEART : NOTES[n % 2]} fill={what === 'hearts' ? (n % 2 ? '#ff6f91' : '#f2405f') : (['#4a6cf0', '#f0562b', '#2f9e6f'][n % 3])} {...(lw > 0 ? { stroke: ink, strokeWidth: 2.4 * lw } : {})} />; })}</g>;
    case 'confetti':
      return <g>{Array.from({ length: 34 }, (_, i) => { const ang = -Math.PI * (0.18 + 0.64 * rnd(i + seed)); const v = (420 + 520 * rnd(i * 3 + seed)) * k; const drag = (1 - Math.exp(-3.2 * u)) / 3.2; return <rect key={i} x={-8 * k} y={-5 * k} width={16 * k} height={10 * k} rx={2} transform={`translate(${x + c(ang) * v * drag * 1.5 + 16 * k * s(u * 6 + i)} ${top + s(ang) * v * drag * 2.1 + 170 * k * u * u}) rotate(${(u * 400 * (rnd(i * 5) - 0.5) + i * 40).toFixed(0)}) scale(1 ${(0.35 + 0.65 * Math.abs(c(u * 8 + i))).toFixed(2)})`} fill={['#ff5d5d', '#4a9df0', '#ffc93c', '#5cc48a', '#b06fe0'][i % 5]} opacity={smooth(d.left / 0.5)} />; })}</g>;
    case 'question': case 'exclaim': {
      const pop = u < 0.12 ? lerp(0, 1.25, u / 0.12) : lerp(1.25, 1, smooth((u - 0.12) / 0.14));
      const marks = what === 'question' ? [[-0.42, -18, 0.8], [0.06, 4, 1.15], [0.5, 20, 0.85]] : [[0, 0, 1.25]];
      return <g opacity={smooth(d.left / 0.18)}>{marks.map(([off, turn, size], i) => { const late = clamp((u - i * 0.12) / 0.12, 0, 1); return <g key={i} transform={`translate(${x + off! * big} ${top - 44 * k - Math.abs(off!) * -40 * k + 7 * k * s(u * 5 + i)}) rotate(${turn! + 5 * s(u * 4 + i)}) scale(${(k * size! * pop * late).toFixed(3)})`}>
        <path d={what === 'question' ? 'M-24 -72Q-22 -104 6 -104Q34 -102 32 -76Q30 -58 8 -46V-28' : 'M0 -112V-36'} fill="none" stroke={ink} strokeWidth={30} strokeLinecap="round" strokeLinejoin="round" /><circle cy={0} cx={what === 'question' ? 8 : 0} r={15} fill={ink} />
        <path d={what === 'question' ? 'M-24 -72Q-22 -104 6 -104Q34 -102 32 -76Q30 -58 8 -46V-28' : 'M0 -112V-36'} fill="none" stroke={what === 'question' ? '#ffffff' : '#ffd83b'} strokeWidth={17} strokeLinecap="round" strokeLinejoin="round" /><circle cy={0} cx={what === 'question' ? 8 : 0} r={9} fill={what === 'question' ? '#ffffff' : '#ffd83b'} />
      </g>; })}</g>;
    }
    case 'idea': {
      const pop = u < 0.14 ? lerp(0, 1.2, u / 0.14) : lerp(1.2, 1, smooth((u - 0.14) / 0.14));
      return <g opacity={smooth(d.left / 0.2)} transform={`translate(${x} ${top - 40 * k}) scale(${(k * pop).toFixed(3)})`}>
        {Array.from({ length: 7 }, (_, i) => { const ang = (-90 + (i - 3) * 38) * (Math.PI / 180); const r0 = 78 + 5 * s(u * 9 + i); return <path key={i} d={`M${c(ang) * r0} ${-62 + s(ang) * r0}L${c(ang) * (r0 + 28)} ${-62 + s(ang) * (r0 + 28)}`} stroke="#ffd83b" strokeWidth={9} strokeLinecap="round" />; })}
        <path d="M-20 -14Q-22 -30 -36 -44A44 44 0 1 1 36 -44Q22 -30 20 -14Z" fill="#ffe876" {...(lw > 0 ? { stroke: ink, strokeWidth: 5 * lw, strokeLinejoin: 'round' as const } : {})} />
        <path d="M-10 -20L-14 -58L0 -46L14 -58L10 -20" fill="none" stroke="#e08a1e" strokeWidth={5} strokeLinejoin="round" />
        <rect x={-18} y={-14} width={36} height={22} rx={7} fill="#b9bdc9" {...(lw > 0 ? { stroke: ink, strokeWidth: 5 * lw } : {})} />
      </g>;
    }
    case 'crumble': {
      // Blown away from the top down, and a low heap of it stays where it stood.
      const heap = smooth((u - 0.25) / 1);
      const wide = clamp(w * 0.62, 90 * k, 330 * k);
      return <g>
        <path transform={`translate(${x} ${Math.min(floor, y + 8 * k)}) scale(1 ${heap.toFixed(3)})`} d={`M${-wide} 0Q${-wide * 0.62} ${-26 * k} ${-wide * 0.3} ${-44 * k}Q${wide * 0.05} ${-84 * k} ${wide * 0.38} ${-40 * k}Q${wide * 0.7} ${-24 * k} ${wide} 0Z`} fill="#a39c96" {...pen(0.8)} />
        {u < 2.4 ? Array.from({ length: 46 }, (_, i) => {
          const down = rnd(i * 3 + seed);
          const q = clamp((u - down * 0.55) / 1.5, 0, 1);
          if (q <= 0 || q >= 1) return null;
          const r = (7 + 17 * rnd(i * 7 + seed)) * k * (1 - 0.7 * q);
          return <circle key={i} cx={x + (rnd(i + seed) - 0.5) * w + 330 * k * q * q + 24 * k * s(q * 7 + i)} cy={top + down * h - 150 * k * q * rnd(i * 5 + 1)} r={r} fill={i % 3 ? '#a39c96' : '#756e6b'} opacity={1 - q * 0.7} />;
        }) : null}
      </g>;
    }
    case 'dizzy':
      return <g opacity={a}>{Array.from({ length: 5 }, (_, i) => { const ang = u * 4.4 + (i / 5) * TAU; const back = s(ang) < 0; return <path key={i} transform={`translate(${x + c(ang) * (w * 0.62)} ${top - 4 * k + s(ang) * 26 * k}) scale(${(back ? 0.72 : 1).toFixed(2)}) rotate(${(ang * 40).toFixed(0)})`} d={star(34 * k)} fill="#ffd83b" {...pen(0.6)} opacity={back ? 0.7 : 1} />; })}</g>;
    default: return null;
  }
}

export const Happen: React.FC<{ it: Happening }> = ({ it }) => (
  <svg width={2} height={2} viewBox="0 0 2 2" style={{ position: 'absolute', left: 0, top: 0, overflow: 'visible' }}>{draw(it)}</svg>
);

type Told = ReadonlyArray<{ at: number; do: string; seconds?: number }> | undefined;

/** Everything that happens, of the moves told, and when: each until it runs out or something puts it out. */
export const spansOf = (told: Told): Array<{ what: string; from: number; until: number }> => (told ?? []).filter((m) => KNOWN.has(m.do)).map((m) => ({
  what: m.do, from: m.at, until: Math.min(...(told ?? []).filter((q) => q.at > m.at && (q.do === 'off' || (q.do === 'vanish' && m.do !== 'explode' && m.do !== 'crumble'))).map((q) => q.at), m.at + (m.seconds ?? LASTS[m.do] ?? 99)),
}));

/** What is going on at `t`. */
export const goingOn = (told: Told, t: number, seconds: number): Array<{ what: string; u: number; left: number }> =>
  spansOf(told).filter((q) => t >= q.from && t < q.until).map((q) => ({ what: q.what, u: t - q.from, left: q.until >= seconds ? 9 : q.until - t }));

/**
 * What work throws up: the stream from a jug, dust off a broom, sparks off a wand, the ball in
 * the air. Drawn over whoever is doing it, in the scene's own px, worked out from the time.
 */
import React from 'react';
import { clamp, lerp, mix, smooth, type Pt } from './rig';

export interface Doing {
  action: string;
  /** Seconds in. */
  u: number;
  /** What it is done with, and the colour of that. */
  kind?: string;
  color?: string;
  /** The working end of the tool, or the front hand when there is none. */
  tip: Pt;
  /** What it is done to. */
  work?: Pt;
  /** How wide what it is done to is, px. */
  wide?: number;
  mouth: Pt;
  hands: [Pt, Pt];
  hip: Pt;
  head: Pt;
  /** px per figure unit, which way they face, and where the floor is. */
  k: number;
  flip: number;
  floor: number;
  ink: string;
  lw: number;
}

const s = Math.sin;
const c = Math.cos;
const PAINTS = ['#ff5d5d', '#4a9df0', '#ffc93c', '#5cc48a'];
const rnd = (n: number) => { const x = Math.sin(n * 127.1 + 11.7) * 43758.5453; return x - Math.floor(x); };
/** `n` bits let go one after another, each `life` seconds long: which one, and how far through it is. */
const stream = (u: number, n: number, life: number) => Array.from({ length: n }, (_, i) => { const at = u / life - i / n; return { i, on: at >= 0, turn: Math.floor(at), q: at - Math.floor(at) }; }).filter((b) => b.on);
const star = (r: number) => `M0 ${-r}L${r * 0.22} ${-r * 0.22}L${r} 0L${r * 0.22} ${r * 0.22}L0 ${r}L${-r * 0.22} ${r * 0.22}L${-r} 0L${-r * 0.22} ${-r * 0.22}Z`;
const pow = (r: number) => Array.from({ length: 16 }, (_, i) => { const a = (i / 16) * Math.PI * 2; const d = i % 2 ? r * 0.52 : r * (0.86 + 0.24 * rnd(i)); return `${i ? 'L' : 'M'}${(c(a) * d).toFixed(1)} ${(s(a) * d).toFixed(1)}`; }).join('') + 'Z';
const NOTE = 'M-7 8a8 6 0 1 0 1 2V-22L16 -28V-4a8 6 0 1 0 5 5V-40L-12 -31V0Z';

const WET: Record<string, string> = { milk: '#fdfdf8', coffee: '#6b4327', mug: '#6b4327', 'tea-cup': '#a8672f', 'wine-bottle': '#8e1b3b', 'wine-glass': '#8e1b3b', juice: '#ffa53c', honey: '#f0a81e', potion: '#9b5de5', 'paint-bucket': '#4a9df0', 'flour-bag': '#fffaf0', salt: '#ffffff', popcorn: '#fff1b8', 'shopping-bag': '#f3dc9c', box: '#f3dc9c', toothpaste: '#e6fbff', pot: '#d8743c', bowl: '#d8743c', cauldron: '#6fd36b' };

/** Dust: soft puffs that swell and go. */
const puffs = (at: Pt, way: number, k: number, u: number, n: number, fill: string, far = 120, rise = 40): React.ReactNode =>
  stream(u, n, 0.8).map(({ i, turn, q }) => <circle key={i} cx={at[0] + way * far * k * q * (0.6 + 0.6 * rnd(i + turn * 7))} cy={at[1] - rise * k * q * rnd(i + turn * 3 + 5) - 8 * k} r={(9 + 24 * q) * k} fill={fill} opacity={0.5 * (1 - q)} />);

function draw(d: Doing): React.ReactNode {
  const { action, u, kind, tip, work, mouth, k, flip, floor, ink, lw } = d;
  const edge = lw > 0 ? { stroke: ink, strokeWidth: 3.2 * lw * k, strokeLinejoin: 'round' as const, strokeLinecap: 'round' as const } : {};
  switch (action) {
    case 'pour':
    case 'water': {
      const open = smooth((u - 0.4) / 0.2);
      if (open <= 0) return null;
      const end = work ? work[1] + 104 * k : floor;
      const col = WET[kind ?? ''] ?? '#7fcdf5';
      if (action === 'water' || kind === 'hose' || kind === 'salt' || kind === 'flour-bag' || kind === 'popcorn' || kind === 'shopping-bag' || kind === 'box') {
        const far = kind === 'hose' ? 190 : 46;
        return <g>{stream(u - 0.4, 26, 0.62).map(({ i, turn, q }) => { const a = (rnd(i + turn * 5) - 0.4) * far * k; return <ellipse key={i} cx={tip[0] + flip * (a * q + 18 * k * q)} cy={lerp(tip[1], end, q * q * 0.8 + q * 0.2)} rx={4.6 * k} ry={(kind === 'salt' || kind === 'flour-bag' ? 4.6 : 9) * k} fill={col} opacity={0.95} />; })}</g>;
      }
      if (kind === 'pan' || kind === 'tray' || kind === 'plate') {
        // What was cooked in it slides out in lumps.
        return <g>{stream(u - 0.4, 14, 0.7).map(({ i, turn, q }) => <ellipse key={i} cx={tip[0] + flip * ((rnd(i + turn * 5) - 0.3) * 60 + 14 * q) * k} cy={lerp(tip[1], end, q * q)} rx={(9 + 6 * rnd(i + 3)) * k} ry={(6 + 4 * rnd(i + 8)) * k} transform={`rotate(${Math.round(360 * q * rnd(i))} ${tip[0]} ${lerp(tip[1], end, q * q)})`} fill={['#2b211b', '#efdcb2', '#4a3527'][i % 3]} {...edge} strokeWidth={1.6 * lw * k} />)}</g>;
      }
      const w = 9 * k * open;
      const wob = 2.6 * k * s(u * 23);
      const x2 = tip[0] + flip * 20 * k;
      const low = lerp(tip[1], end, open);
      return (
        <g>
          <path d={`M${tip[0] - w} ${tip[1]}Q${x2 - w + wob} ${tip[1] + 6 * k} ${x2 - w * 0.7 + wob} ${low}H${x2 + w * 0.7 + wob}Q${x2 + w + wob} ${tip[1] - 6 * k} ${tip[0] + w * 0.6} ${tip[1] - w}Z`} fill={col} {...edge} strokeWidth={2 * lw * k} />
          <path d={`M${x2 - w * 0.2 + wob} ${tip[1] + 20 * k}V${low - 8 * k}`} stroke="#fff" strokeWidth={3 * k} opacity={0.55} strokeLinecap="round" />
          {open >= 1 ? stream(u, 6, 0.36).map(({ i, turn, q }) => { const a = (rnd(i + turn * 9) - 0.5) * 90 * k; return <circle key={i} cx={x2 + a * q} cy={end - 60 * k * q * (1 - q) * 2.6} r={4.6 * k * (1 - q * 0.5)} fill={col} />; }) : null}
        </g>
      );
    }
    case 'sprinkle': {
      const end = work ? work[1] + 100 * k : floor - 300 * k;
      return <g>{stream(u, 22, 0.55).map(({ i, turn, q }) => <circle key={i} cx={tip[0] + (rnd(i + turn * 5) - 0.5) * 70 * k * q} cy={lerp(tip[1] + 14 * k, end, q * q)} r={3.7 * k} fill={kind === 'salt' ? '#fff' : ['#7cc75a', '#fff6d8', '#5fae44'][i % 3]} stroke={ink} strokeWidth={0.9 * lw * k} />)}</g>;
    }
    case 'spray':
      if (kind === 'fire-extinguisher') {
        // Foam: a thick white cloud that piles up on whatever it hits.
        const far = work ? Math.max(120 * k, Math.abs(work[0] - tip[0]) * 0.86) : 260 * k;
        const drop = work ? work[1] - tip[1] : 60 * k;
        const wide = Math.max(120 * k, d.wide ?? 190 * k);
        const pile = work ? Math.min(1, u / 1.2) : 0;
        return (
          <g>
            {pile > 0 ? Array.from({ length: 13 }, (_, i) => <circle key={`p${i}`} cx={work![0] + (((i * 0.382) % 1) - 0.5) * 0.9 * wide} cy={work![1] + (0.34 - 0.5 * rnd(i + 21)) * wide * 0.7} r={(0.1 + 0.11 * rnd(i + 9)) * wide * smooth(pile * 1.6 - i * 0.05)} fill={i % 3 ? '#ffffff' : '#e6f1f6'} />) : null}
            {stream(u, 26, 0.42).map(({ i, turn, q }) => { const a = rnd(i + turn * 7) - 0.5; return <circle key={i} cx={tip[0] + flip * far * q} cy={tip[1] + drop * q + a * 120 * k * q} r={(7 + 30 * q) * k} fill={i % 4 ? '#ffffff' : '#dcebf2'} opacity={0.95 - 0.35 * q} />; })}
          </g>
        );
      }
      return <g>{[0, 1, 2].map((n) => { const v = u * 2 - n * 0.16; const q = v - Math.floor(v); if (v < 0 || q > 0.8) return null; return Array.from({ length: 9 }, (_, i) => { const a = (rnd(i + n * 13) - 0.5) * 0.9; const far = (40 + 170 * (q / 0.8)) * k * (0.6 + 0.5 * rnd(i + 40)); return <circle key={`${n}${i}`} cx={tip[0] + flip * c(a) * far} cy={tip[1] + s(a) * far + 26 * k * q * q} r={(3 + 5 * rnd(i)) * k} fill="#dff4ff" opacity={0.9 * (1 - q / 0.8)} />; }); })}</g>;
    case 'sweep':
    case 'vacuum':
      if (kind === 'mop') return <g>{[0, 1, 2].map((i) => <path key={i} d={star(16 * k * Math.abs(s(u * 3 + i * 2)))} transform={`translate(${tip[0] + (i - 1) * 96 * k} ${floor - 6 * k - (i % 2) * 26 * k})`} fill="#e9fbff" />)}</g>;
      return action === 'vacuum' ? null : <g>{puffs([tip[0], floor], flip, k, u, 7, '#e8dcc6', 150)}</g>;
    case 'dig': {
      const v = u % 1.7;
      const n = Math.floor(u / 1.7) + (v > 1 ? 1 : 0);
      const heap = Math.min(1, n * 0.34);
      const x = (work?.[0] ?? d.hip[0] + flip * 178 * k);
      const pile = d.hip[0] + flip * 330 * k;
      const q = clamp((v - 1.02) / 0.5, 0, 1);
      return (
        <g>
          <ellipse cx={x} cy={floor + 4 * k} rx={(56 + 26 * heap) * k} ry={13 * k} fill="#3c2a1e" />
          {heap > 0 ? <path d={`M${pile - 90 * k * heap} ${floor + 8 * k}Q${pile - 40 * k * heap} ${floor - 74 * k * heap} ${pile} ${floor - 80 * k * heap}T${pile + 96 * k * heap} ${floor + 8 * k}Z`} fill="#8a5a38" {...edge} /> : null}
          {v > 0.62 && v < 1.02 ? <path d={`M${tip[0] - 34 * k} ${tip[1] - 4 * k}Q${tip[0]} ${tip[1] - 46 * k} ${tip[0] + 34 * k} ${tip[1] - 4 * k}Z`} fill="#8a5a38" {...edge} /> : null}
          {q > 0 && q < 1 ? Array.from({ length: 9 }, (_, i) => { const far = q * (0.7 + 0.5 * rnd(i)); return <circle key={i} cx={lerp(tip[0], pile, far)} cy={lerp(tip[1], floor - 40 * k, far * far) - 170 * k * far * (1 - far) * (0.7 + rnd(i + 9))} r={(6 + 9 * rnd(i + 3)) * k} fill="#8a5a38" {...edge} strokeWidth={1.6 * lw * k} />; }) : null}
        </g>
      );
    }
    case 'paint': {
      if (!work) return null;
      // The strokes stay: a patch that grows from one side to the other.
      const w = clamp(d.wide ?? 200 * k, 90 * k, 330 * k) * 0.66;
      const done = clamp(u / 3.2, 0, 1);
      const rows = Math.max(1, Math.ceil(done * 9));
      const col = d.color ?? PAINTS[0]!;
      let path = '';
      for (let i = 0; i <= rows; i++) { const x = work[0] - flip * (w / 2) + flip * w * (i / 9); path += `${i ? 'L' : 'M'}${x.toFixed(1)} ${(work[1] + (i % 2 ? 1 : -1) * 66 * k).toFixed(1)}`; }
      return <path d={path} fill="none" stroke={col} strokeWidth={(kind === 'paint-roller' ? 46 : 27) * k} strokeLinecap="round" strokeLinejoin="round" opacity={0.95} />;
    }
    case 'wipe':
      return <g>{[0, 1, 2, 3].map((i) => { const q = (u * 0.9 + i / 4) % 1; const a = i * 1.9 + Math.floor(u * 0.9 + i / 4) * 2.3; const o = work ?? tip; return <path key={i} d={star(24 * k * s(q * Math.PI))} transform={`translate(${o[0] + c(a) * 84 * k} ${o[1] + s(a) * 54 * k})`} fill="#fff" stroke="#8fd3f0" strokeWidth={1.6 * k} />; })}</g>;
    case 'iron':
      return <g>{stream(u, 6, 1).map(({ i, q }) => <path key={i} d={`M${tip[0] + (i - 2.5) * 24 * k} ${tip[1] - (100 + 90 * q) * k}q${11 * k} ${-14 * k} 0 ${-28 * k}q${-11 * k} ${-14 * k} 0 ${-28 * k}`} stroke="#fff" strokeWidth={7 * k} fill="none" strokeLinecap="round" opacity={0.7 * s(q * Math.PI)} />)}</g>;
    case 'hammer':
    case 'punch': {
      if (action === 'punch' && !work) return null;
      const hz = action === 'hammer' ? 1.7 : 1.9;
      const v = ((action === 'hammer' ? u + 0.22 : u) * hz) % 1;
      const q = clamp((v - 0.24) / 0.3, 0, 1);
      const at = action === 'punch' ? work! : tip;
      // Into the wall it goes, a bit further with each blow.
      const sticks = action === 'hammer' && work && d.wide === undefined ? Math.max(14, 46 - 9 * Math.floor((u + 0.22) * hz + 0.74)) * k : 0;
      const nail = sticks ? <path d={`M${work![0] + flip * 6 * k} ${work![1]}h${-flip * sticks}m0 ${-9 * k}v${18 * k}`} fill="none" stroke="#8d95a6" strokeWidth={7 * k} strokeLinecap="round" /> : null;
      if (v < 0.24 || q >= 1) return nail;
      return <>{nail}<g transform={`translate(${at[0]} ${at[1]}) scale(${(0.5 + 0.7 * smooth(q * 2)) * k}) rotate(${Math.floor(u * hz) * 37})`} opacity={1 - q * q}><path d={pow(56)} fill="#ffd23f" stroke={ink} strokeWidth={4 * lw} strokeLinejoin="round" /><path d={pow(30)} fill="#fffdf6" /></g></>;
    }
    case 'saw':
    case 'drill':
      return <g>{stream(u, 12, 0.5).map(({ i, turn, q }) => { const a = (rnd(i + turn * 3) - 0.7) * 110 * k; return <circle key={i} cx={tip[0] + flip * (a * q - 10 * k)} cy={tip[1] + (170 * q * q - 60 * q) * k} r={4.4 * k} fill={kind === 'drill' ? '#d9d0c0' : '#e8c48c'} opacity={1 - q * 0.5} />; })}</g>;
    case 'chop': {
      const v = (u * 3.4) % 1;
      const n = Math.floor(u * 3.4);
      if (v < 0.24) return null;
      const q = (v - 0.24) / 0.76;
      const o = work ?? tip;
      return <g>{[0, 1, 2].map((i) => { const a = (rnd(n * 3 + i) - 0.4) * 130 * k; return <circle key={i} cx={o[0] + flip * a * q} cy={o[1] - 150 * k * q * (1 - q) * (0.6 + rnd(n + i)) - 4 * k} r={6.5 * k} fill={['#7cc75a', '#ff8f3f', '#fff3c9'][(n + i) % 3]} stroke={ink} strokeWidth={1.4 * lw * k} opacity={1 - q ** 4} />; })}</g>;
    }
    case 'decorate': {
      // One rosette after another along the top, and they stay on.
      if (!work) return null;
      const w = clamp(d.wide ?? 160 * k, 60 * k, 300 * k) * 0.8;
      const n = Math.max(3, Math.round(w / (34 * k)));
      const col = d.color ?? '#ff9ec4';
      return <g>{Array.from({ length: Math.min(n, Math.floor(u * 3.2) + 1) }, (_, i) => { const q = smooth((u * 3.2 - i) / 0.6); const x = work[0] - flip * (w / 2) + flip * w * ((i + 0.5) / n); return <path key={i} d="M-17 0C-20 -14 -8 -16 -8 -20C-8 -28 0 -28 1 -34C4 -28 10 -26 9 -20C18 -16 20 -8 17 0Z" transform={`translate(${x} ${work[1] + 8 * k}) scale(${k * q})`} fill={col} stroke={ink} strokeWidth={2.4 * lw} strokeLinejoin="round" />; })}</g>;
    }
    case 'whisk':
    case 'stir': {
      const o = work ?? tip;
      return action === 'stir' ? <g>{stream(u, 4, 1.5).map(({ i, q }) => <path key={i} d={`M${o[0] + (i - 1.5) * 30 * k} ${o[1] - (20 + 110 * q) * k}q${11 * k} ${-15 * k} 0 ${-30 * k}q${-11 * k} ${-15 * k} 0 ${-30 * k}`} stroke="#fff" strokeWidth={7 * k} fill="none" strokeLinecap="round" opacity={0.55 * s(q * Math.PI)} />)}</g>
        : <g>{stream(u, 6, 0.5).map(({ i, turn, q }) => { const a = (rnd(i + turn * 7) - 0.5) * 170 * k; return <circle key={i} cx={o[0] + a * q} cy={o[1] - 120 * k * q * (1 - q) * 2 - 6 * k} r={5 * k} fill="#fff6d8" stroke={ink} strokeWidth={1.2 * lw * k} opacity={1 - q ** 3} />; })}</g>;
    }
    case 'knead':
    case 'roll-out':
      return <g>{puffs(work ? [work[0], work[1] + 14 * k] : tip, (Math.floor(u * 2) % 2 ? 1 : -1), k * 0.8, u, 5, '#fffaf0', 130, 70)}</g>;
    case 'flip': {
      const v = (u % 1.5) - 0.28;
      const q = clamp(v / 0.72, 0, 1);
      const up = 4 * q * (1 - q);
      return <g transform={`translate(${tip[0]} ${tip[1] - 330 * k * up - 10 * k}) rotate(${flip * 540 * q})`}><ellipse rx={74 * k} ry={(17 + 24 * up * Math.abs(s(q * 9))) * k} fill="#e0a24e" {...edge} /><ellipse cy={-4 * k} rx={56 * k} ry={(9 + 15 * up * Math.abs(s(q * 9))) * k} fill="#f4c878" /></g>;
    }
    case 'brush-teeth':
      return <g>{[0, 1, 2, 3, 4].map((i) => <circle key={i} cx={mouth[0] + flip * (i - 1.6) * 11 * k + 2 * s(u * 17 + i) * k} cy={mouth[1] + (9 + 5 * (i % 2)) * k} r={(7 + 4 * rnd(i) + 1.6 * s(u * 13 + i * 2)) * k} fill="#fff" stroke="#bfe3f0" strokeWidth={1.6 * k} />)}</g>;
    case 'dry-hair':
      return <g stroke="#fff" strokeWidth={6 * k} strokeLinecap="round" fill="none">{[-1, 0, 1].map((i) => { const q = (u * 2.4 + i * 0.3 + 1) % 1; return <path key={i} d={`M${tip[0] - flip * (12 + 40 * q) * k} ${tip[1] + i * 21 * k}q${-flip * 16 * k} ${-9 * k} ${-flip * 32 * k} 0t${-flip * 32 * k} 0`} opacity={0.85 * s(q * Math.PI)} />; })}</g>;
    case 'play':
    case 'sing':
    case 'conduct': {
      if (kind === 'game-controller') return null;
      const o: Pt = action === 'sing' ? [mouth[0] + flip * 90 * k, mouth[1] - 60 * k] : action === 'conduct' ? [d.head[0], d.head[1] - 60 * k] : [tip[0] + flip * 40 * k, tip[1] - 90 * k];
      const sticks = kind === 'drum' ? d.hands.map((p, i) => <path key={`d${i}`} d={`M${p[0]} ${p[1]}L${p[0] + (i ? -1 : 1) * flip * 48 * k} ${p[1] + 62 * k}`} stroke="#e6bd84" strokeWidth={10 * k} strokeLinecap="round" />) : null;
      const bow = kind === 'violin' ? <path d={`M${d.hands[0][0] - flip * 96 * k} ${d.hands[0][1] + 40 * k}L${d.hands[0][0] + flip * 100 * k} ${d.hands[0][1] - 112 * k}`} stroke="#6d3a1c" strokeWidth={6 * k} strokeLinecap="round" /> : null;
      return (
        <g>
          {sticks}
          {bow}
          {stream(u + 0.5, 4, 1.7).map(({ i, turn, q }) => <path key={i} d={NOTE} transform={`translate(${o[0] + flip * (30 + 120 * rnd(i + turn * 5)) * k * q + 16 * k * s(q * 9 + i)} ${o[1] - 190 * k * q}) rotate(${12 * s(q * 7 + i)}) scale(${(0.8 + 0.5 * rnd(i + turn)) * k * smooth(q * 6)})`} fill={PAINTS[(i + turn) % 4]} stroke={ink} strokeWidth={2.4 * lw} strokeLinejoin="round" opacity={1 - q ** 3} />)}
        </g>
      );
    }
    case 'cast': {
      const v = u % 2;
      const q = clamp((v - 0.6) / 0.5, 0, 1);
      const to: Pt = work ?? [tip[0] + flip * 420 * k, tip[1] + 30 * k];
      const trail = Array.from({ length: 9 }, (_, i) => { const a = u * 9 - i * 0.24; return <path key={`t${i}`} d={star((15 - i) * k)} transform={`translate(${tip[0] - flip * i * 8 * k + 13 * c(a * 2) * k} ${tip[1] + 13 * s(a * 3) * k + i * 5 * k})`} fill={i % 2 ? '#ffe27a' : '#fff'} opacity={1 - i / 10} />; });
      return (
        <g>
          {trail}
          {q > 0 && q < 1 ? Array.from({ length: 12 }, (_, i) => { const p = clamp(q * 1.5 - i * 0.045, 0, 1); return <path key={i} d={star((13 + 12 * rnd(i)) * k)} transform={`translate(${lerp(tip[0], to[0], p)} ${lerp(tip[1], to[1], p) + 42 * k * s(p * 9 + i)}) rotate(${i * 31 + 200 * q})`} fill={['#ffe27a', '#c59bff', '#fff', '#7fe3ff'][i % 4]} opacity={p >= 1 ? 0 : 1} />; }) : null}
          {v > 0.95 && v < 1.6 ? Array.from({ length: 12 }, (_, i) => { const b = (v - 0.95) / 0.65; const a = (i / 12) * 6.283; return <path key={`b${i}`} d={star(22 * k * (1 - b))} transform={`translate(${to[0] + c(a) * 190 * k * smooth(b)} ${to[1] + s(a) * 190 * k * smooth(b)})`} fill={['#ffe27a', '#c59bff', '#fff', '#7fe3ff'][i % 4]} />; }) : null}
        </g>
      );
    }
    case 'juggle': {
      const [l, r] = d.hands;
      const x0 = (l[0] + r[0]) / 2;
      const half = Math.abs(r[0] - l[0]) / 2;
      const y0 = (l[1] + r[1]) / 2;
      return <g>{[0, 1, 2].map((i) => { const q = (u * 1.19 + i / 3) % 1; const way = Math.floor(u * 1.19 + i / 3) % 2 ? -1 : 1; return <circle key={i} cx={x0 + way * half * (1 - 2 * q)} cy={y0 - 34 * k - 1560 * k * q * (1 - q)} r={29 * k} fill={PAINTS[i]} {...edge} />; })}</g>;
    }
    case 'blow': {
      const out = (u - 0.5) % 2.4;
      if (u < 0.5) return null;
      if (kind === 'bubble-wand') return <g>{stream(u - 0.5, 9, 2).map(({ i, turn, q }) => { const r = (13 + 25 * rnd(i + turn * 3)) * k * smooth(q * 5); return <g key={i} transform={`translate(${tip[0] + flip * (50 + 360 * q * (0.5 + rnd(i))) * k} ${tip[1] - (190 * q * rnd(i + 5) - 20 * s(q * 8 + i)) * k})`} opacity={q > 0.94 ? 0 : 1}><circle r={r} fill="#cdeeff" fillOpacity={0.4} stroke="#fff" strokeWidth={3.4 * k} /><ellipse cx={-r * 0.35} cy={-r * 0.4} rx={r * 0.2} ry={r * 0.13} fill="#fff" /></g>; })}</g>;
      return out > 1.5 ? null : <g stroke="#fff" strokeWidth={7 * k} strokeLinecap="round" fill="none">{[-1, 0, 1].map((i) => { const q = (u * 2.7 + i * 0.31 + 1) % 1; return <path key={i} d={`M${mouth[0] + flip * (46 + 90 * q) * k} ${mouth[1] + i * 24 * k * (1 + q)}q${flip * 20 * k} ${-10 * k} ${flip * 40 * k} 0t${flip * 40 * k} 0`} opacity={0.9 * s(q * Math.PI)} />; })}</g>;
    }
    case 'photograph':
    case 'selfie': {
      const v = (u - 0.75) % 1.9;
      if (u < 0.75 || v > 0.3) return null;
      const q = v / 0.3;
      return <g transform={`translate(${tip[0]} ${tip[1]}) scale(${k * (0.6 + 0.8 * smooth(q * 3))})`} opacity={1 - q * q}><circle r={150} fill="#fff" opacity={0.35} /><path d={star(150)} fill="#fff" /><path d={star(86)} transform="rotate(45)" fill="#fff6c9" /></g>;
    }
    case 'blow-kiss': {
      const v = u % 2.1;
      const q = clamp((v - 0.62) / 1.1, 0, 1);
      if (q <= 0 || q >= 1) return null;
      return <path d="M0 26C-48 -10 -36 -52 -8 -44Q0 -40 0 -30Q0 -40 8 -44C36 -52 48 -10 0 26Z" transform={`translate(${d.hands[1][0] + flip * (30 + 250 * q) * k} ${d.hands[1][1] - (30 * s(q * 8) + 60 * q) * k}) rotate(${10 * s(q * 8)}) scale(${(0.4 + 0.9 * smooth(q * 2.4)) * k})`} fill="#ff5d7a" stroke={ink} strokeWidth={4 * lw} strokeLinejoin="round" opacity={1 - q ** 4} />;
    }
    case 'chef-kiss': {
      const v = (u % 2) - 0.6;
      if (v < 0 || v > 0.7) return null;
      return <g>{[0, 1, 2, 3, 4].map((i) => { const a = -2.4 + i * 0.6; const q = v / 0.7; return <path key={i} d={star(24 * k * (1 - q))} transform={`translate(${d.hands[1][0] + c(a) * (30 + 90 * q) * k} ${d.hands[1][1] + s(a) * (30 + 90 * q) * k})`} fill="#ffe27a" />; })}</g>;
    }
    case 'sneeze': {
      const v = (u % 2.1) - 0.78;
      if (v < 0 || v > 0.6) return null;
      const q = v / 0.6;
      return <g>{Array.from({ length: 16 }, (_, i) => { const a = (rnd(i) - 0.5) * 1.1; const far = (60 + 270 * rnd(i + 20)) * k * (1 - (1 - q) ** 2); return <circle key={i} cx={mouth[0] + flip * (20 * k + c(a) * far)} cy={mouth[1] + s(a) * far + 70 * k * q * q} r={(4 + 6 * rnd(i + 3)) * k} fill="#cfefff" stroke="#8fc9e6" strokeWidth={1.4 * k} opacity={1 - q * q} />; })}</g>;
    }
    case 'skip-rope': {
      const a = u * 1.7 * Math.PI * 2 - 1.2;
      const [l, r] = d.hands;
      const y = (l[1] + r[1]) / 2 + c(a) * 470 * k;
      return <path d={`M${l[0]} ${l[1]}C${l[0] - 60 * k} ${y} ${r[0] + 60 * k} ${y} ${r[0]} ${r[1]}`} fill="none" stroke={d.color ?? '#ff5a8f'} strokeWidth={9 * k} strokeLinecap="round" opacity={0.96} />;
    }
    case 'stomp': {
      const v = (u * 1.7) % 1;
      const n = Math.floor(u * 1.7) % 2;
      if (v < 0.66) return null;
      const q = (v - 0.66) / 0.34;
      const x = d.hip[0] + flip * (n ? -34 : 40) * k;
      return <g stroke="#fff" strokeWidth={8 * k} strokeLinecap="round" opacity={1 - q}>{[-1, 1].map((i) => <path key={i} d={`M${x + i * (60 + 40 * q) * k} ${floor - 10 * k}l${i * 34 * k} ${-14 * k}M${x + i * (46 + 40 * q) * k} ${floor - 40 * k}l${i * 26 * k} ${-26 * k}`} />)}</g>;
    }
    case 'swim':
      return <g>{stream(u, 7, 1.2).map(({ i, turn, q }) => <circle key={i} cx={mouth[0] + (14 * s(q * 9 + i) - flip * 90 * q) * k} cy={mouth[1] - (30 + 210 * q) * k} r={(5 + 11 * rnd(i + turn)) * k} fill="#fff" fillOpacity={0.25} stroke="#fff" strokeWidth={3 * k} opacity={1 - q} />)}</g>;
    case 'phone-call':
      return <g stroke="#fff" strokeWidth={6 * k} strokeLinecap="round" fill="none">{[0, 1].map((i) => { const q = (u * 1.1 + i / 2) % 1; const r = (26 + 40 * q) * k; return <path key={i} d={`M${tip[0] + flip * r * 0.5} ${tip[1] - r}A${r} ${r} 0 0 ${flip > 0 ? 1 : 0} ${tip[0] + flip * r} ${tip[1] - r * 0.2}`} opacity={0.85 * s(q * Math.PI)} />; })}</g>;
    case 'light': {
      if (u < 0.45 || !work) return null;
      return <circle cx={work[0]} cy={work[1]} r={120 * k} fill={mix('#ffb545', '#ffffff', 0.2)} opacity={0.18 + 0.04 * s(u * 9)} />;
    }
    default:
      return null;
  }
}

/** Things that show under the hands: what has been painted, the hole that has been dug. */
const BENEATH = new Set(['paint', 'dig', 'hula']);
export const fxBeneath = (action: string) => BENEATH.has(action);
export const FX = new Set(['pour', 'water', 'sprinkle', 'spray', 'sweep', 'vacuum', 'dig', 'paint', 'wipe', 'iron', 'hammer', 'punch', 'saw', 'drill', 'chop', 'decorate', 'whisk', 'stir', 'knead', 'roll-out', 'flip', 'brush-teeth', 'dry-hair', 'play', 'sing', 'conduct', 'cast', 'juggle', 'blow', 'photograph', 'selfie', 'blow-kiss', 'chef-kiss', 'sneeze', 'skip-rope', 'stomp', 'swim', 'phone-call', 'light', 'hula']);

export const Fx: React.FC<{ doing: Doing }> = ({ doing }) => {
  const node = doing.action === 'hula' ? <Hoop d={doing} /> : draw(doing);
  if (!node) return null;
  return <svg width={2} height={2} viewBox="0 0 2 2" style={{ position: 'absolute', left: 0, top: 0, overflow: 'visible', display: 'block' }}>{node}</svg>;
};

const Hoop: React.FC<{ d: Doing }> = ({ d }) => (
  <ellipse cx={d.hip[0] + 24 * d.k * s(d.u * 8 + 1.2)} cy={d.hip[1] - 20 * d.k} rx={170 * d.k} ry={42 * d.k} fill="none" stroke={d.color ?? '#ff5a8f'} strokeWidth={13 * d.k} transform={`rotate(${6 * s(d.u * 8)} ${d.hip[0]} ${d.hip[1]})`} />
);

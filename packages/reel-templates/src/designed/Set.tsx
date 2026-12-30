/**
 * What a style puts round its pictures (reels/sets.py): a room for every scene, a figure of its own
 * that comes back and reacts, titles and captions printed on torn paper.
 *
 * Everything here is built from a few choices, so a style copied from any cartoon reel gets a room and
 * a figure of the same kind, never that reel's own.
 */
import React from 'react';
import { backOut, clamp01, easeInOut, easeOut } from './motion';
import type { Around, StyleSet } from './schema';
import { fitWords } from './toon/kit';
import { lerp, lum, mix } from './toon/rig';

const FONT = '"cl-archivo-black", "cl-inter", sans-serif';
/** Where the wall meets the floor, and where feet are. */
export const FLOOR = 1215;
export const FEET = 1290;

const dark = (c: string, k: number) => mix(c, '#0d0a14', k);
const pale = (c: string, k: number) => mix(c, '#fff8ea', k);
/** Always the same number for the same question. */
const rnd = (n: number) => { const v = Math.sin(n * 127.1 + 311.7) * 43758.5453; return v - Math.floor(v); };

/** A strip of paper torn by hand: its edges wander a few pixels. */
export function torn(x: number, y: number, w: number, h: number, seed: number, rough = 7): string {
  const pts: string[] = [];
  const side = (x0: number, y0: number, x1: number, y1: number, k: number) => {
    const n = Math.max(2, Math.round(Math.hypot(x1 - x0, y1 - y0) / 17));
    for (let i = 0; i < n; i++) {
      const off = (rnd(seed * 31 + k * 97 + i) - 0.5) * 2 * rough;
      pts.push(`${(lerp(x0, x1, i / n) + (y0 === y1 ? 0 : off)).toFixed(1)} ${(lerp(y0, y1, i / n) + (y0 === y1 ? off : 0)).toFixed(1)}`);
    }
  };
  side(x, y, x + w, y, 1);
  side(x + w, y, x + w, y + h, 2);
  side(x + w, y + h, x, y + h, 3);
  side(x, y + h, x, y, 4);
  return `M${pts.join('L')}Z`;
}

const range = (n: number) => Array.from({ length: n }, (_, i) => i);

/** What is on the wall, in the wall's own colour and paper blocks. */
const WALLS: Record<string, (c: string) => React.ReactNode> = {
  stripes: (c) => range(9).map((i) => <rect key={i} x={i * 120} y={0} width={60} height={FLOOR} fill={dark(c, 0.09)} />),
  grid: (c) => (
    <>
      <path d={range(10).map((i) => `M${i * 120} 0V${FLOOR}`).join('') + range(11).map((i) => `M0 ${i * 120}H1080`).join('')} stroke={pale(c, 0.3)} strokeWidth={3} opacity={0.55} />
      {[[40, 300], [790, 250]].map(([x, y], i) => (
        <g key={i} transform={`translate(${x} ${y})`}>
          <rect x={8} y={12} width={250} height={350} fill={dark(c, 0.5)} opacity={0.4} />
          <rect width={250} height={350} fill={pale(c, 0.22)} />
          <path d="M30 60H220M30 125H190M30 190H220M30 255H160" stroke={pale(c, 0.75)} strokeWidth={10} />
        </g>
      ))}
    </>
  ),
  shelves: (c) => [330, 640, 950].map((y, r) => (
    <g key={y}>
      {range(9).map((i) => {
        const h = 70 + 90 * rnd(r * 20 + i);
        return <rect key={i} x={62 + i * 108} y={y - h} width={84} height={h} fill={[mix(c, '#e5583f', 0.75), mix(c, '#f3c23f', 0.75), pale(c, 0.75), mix(c, '#4f78cf', 0.7), dark(c, 0.35)][Math.floor(rnd(r * 9 + i * 3) * 5)]} />;
      })}
      <rect x={30} y={y + 14} width={1020} height={16} fill={dark(c, 0.6)} opacity={0.3} />
      <rect x={30} y={y} width={1020} height={24} fill={mix(dark(c, 0.35), '#8a5a35', 0.6)} />
    </g>
  )),
  drawers: (c) => {
    const wood = mix(dark(c, 0.3), '#7d4c2c', 0.6);
    return [0, 750].map((x) => (
      <g key={x}>
        <rect x={x} y={210} width={330} height={FLOOR - 210} fill={dark(wood, 0.35)} />
        {range(21).map((i) => <g key={i} transform={`translate(${x + 14 + (i % 3) * 104} ${226 + Math.floor(i / 3) * 140})`}><rect width={92} height={124} fill={wood} /><rect x={22} y={30} width={48} height={26} fill={pale(wood, 0.6)} /><rect x={34} y={82} width={24} height={10} fill="#e0b657" /></g>)}
      </g>
    ));
  },
  blinds: (c) => (
    <>
      <rect x={600} y={210} width={420} height={560} fill={dark(c, 0.55)} />
      {range(13).map((i) => <rect key={i} x={620} y={232 + i * 41} width={380} height={22} fill={pale(c, 0.62)} />)}
      <path d={range(7).map((i) => `M-60 ${560 + i * 95}L600 ${250 + i * 95}v34L-60 ${594 + i * 95}Z`).join('')} fill={pale(c, 0.5)} opacity={0.14} />
    </>
  ),
  board: (c) => (
    <>
      <rect x={120} y={260} width={840} height={560} fill="#8a5b35" />
      <rect x={146} y={286} width={788} height={508} fill="#2f6b52" />
      <path d="M200 370H470M200 440H400M640 380l70 -50l70 50v90h-140ZM200 720H330" stroke="#dfeee4" strokeWidth={9} fill="none" opacity={0.75} strokeLinecap="round" />
      <rect x={120} y={818} width={840} height={22} fill={dark('#8a5b35', 0.25)} />
      <circle cx={960} cy={150} r={66} fill="#fffaf0" stroke={dark(c, 0.6)} strokeWidth={12} /><path d="M960 150V108M960 150L990 164" stroke="#222" strokeWidth={8} strokeLinecap="round" />
    </>
  ),
  curtain: (c) => (
    <>
      {range(14).map((i) => <path key={i} d={`M${i * 80} 0h40v${FLOOR}h-40Z`} fill={dark(c, 0.2)} />)}
      <path d={`M0 0H1080V120${range(9).map((i) => `Q${1020 - i * 120} 230 ${960 - i * 120} 120`).join('')}Z`} fill={dark(c, 0.36)} />
      <path d={`M470 150L250 ${FLOOR}H830L610 150Z`} fill="#fff2c4" opacity={0.17} />
    </>
  ),
  frames: (c) => (
    <>
      <rect y={FLOOR - 330} width={1080} height={330} fill={dark(c, 0.2)} />
      <rect y={FLOOR - 346} width={1080} height={20} fill={pale(c, 0.35)} />
      {[[50, 260, 230, 290], [800, 230, 230, 230], [810, 540, 200, 270], [60, 620, 190, 190]].map(([x, y, w, h], i) => (
        <g key={i} transform={`translate(${x} ${y})`}><rect x={8} y={12} width={w} height={h} fill={dark(c, 0.6)} opacity={0.35} /><rect width={w} height={h} fill="#d9a441" /><rect x={20} y={20} width={w! - 40} height={h! - 40} fill={[pale(c, 0.6), mix(c, '#4f78cf', 0.6), mix(c, '#5aa36d', 0.6), pale(c, 0.8)][i]} /><path d={`M20 ${h! - 20}L${w! * 0.4} ${h! * 0.5}L${w! * 0.62} ${h! * 0.72}L${w! * 0.75} ${h! * 0.6}L${w! - 20} ${h! - 20}Z`} fill={dark(c, 0.25)} /></g>
      ))}
    </>
  ),
  tiles: (c) => <path d={range(8).map((i) => `M${i * 154} 0V${FLOOR}`).join('') + range(9).map((i) => `M0 ${i * 154}H1080`).join('')} stroke={dark(c, 0.18)} strokeWidth={9} />,
  vault: (c) => (
    <>
      {range(30).map((i) => <circle key={i} cx={60 + (i % 5) * 240} cy={90 + Math.floor(i / 5) * 210} r={11} fill={pale(c, 0.3)} />)}
      <circle cx={548} cy={634} r={390} fill={dark(c, 0.5)} opacity={0.5} /><circle cx={540} cy={620} r={390} fill={pale(c, 0.22)} /><circle cx={540} cy={620} r={320} fill={pale(c, 0.34)} />
      <path d={range(3).map((i) => { const a = (i * Math.PI) / 3; const [x, y] = [Math.cos(a) * 210, Math.sin(a) * 210]; return `M${540 - x} ${620 - y}L${540 + x} ${620 + y}`; }).join('')} stroke={dark(c, 0.25)} strokeWidth={34} strokeLinecap="round" /><circle cx={540} cy={620} r={64} fill={dark(c, 0.3)} />
    </>
  ),
  hills: (c) => (
    <>
      <circle cx={860} cy={300} r={105} fill="#ffe08a" />
      <path d="M90 330q50 -90 130 -50q70 -60 120 20q80 0 70 70H70q-20 -30 20 -40Z" fill={pale(c, 0.75)} />
      <path d={`M0 860Q270 640 560 840T1080 760V${FLOOR}H0Z`} fill={mix(c, '#6fae6a', 0.7)} />
      <path d={`M0 1040Q300 860 640 1010T1080 960V${FLOOR}H0Z`} fill={mix(c, '#3f8155', 0.75)} />
    </>
  ),
  skyline: (c) => range(8).map((i) => {
    const h = 380 + 430 * rnd(i + 4);
    return <g key={i}><rect x={i * 138 - 10} y={FLOOR - h} width={132} height={h} fill={dark(c, 0.22 + 0.2 * rnd(i))} />{range(Math.floor(h / 105)).map((j) => <path key={j} d={`M${i * 138 + 14} ${FLOOR - h + 40 + j * 100}h32v44h-32ZM${i * 138 + 66} ${FLOOR - h + 40 + j * 100}h32v44h-32Z`} fill={rnd(i * 9 + j) > 0.4 ? '#ffe08a' : pale(c, 0.25)} />)}</g>;
  }),
};

const Wall: React.FC<{ wall: string; tone: string; floor: string }> = ({ wall, tone, floor }) => {
  // On a pale wall the floor stays wood; on a night-dark one it goes dark with it.
  const wood = lum(tone) < 0.06 ? dark(floor, 0.4) : floor;
  return (
    <g data-plain="">
      <rect width={1080} height={1920} fill={tone} />
      {(WALLS[wall] ?? WALLS.stripes!)(tone)}
      <rect y={FLOOR} width={1080} height={1920 - FLOOR} fill={wood} />
      <path d={range(6).map((i) => `M0 ${FLOOR + 130 + i * 118}H1080`).join('') + range(12).map((i) => `M${(i * 397) % 1080} ${FLOOR + 12 + (i % 6) * 118}v118`).join('')} stroke={dark(wood, 0.28)} strokeWidth={5} opacity={0.6} />
      <rect y={FLOOR - 8} width={1080} height={20} fill={dark(wood, 0.45)} />
    </g>
  );
};

/** The room of a scene. The first moments of a new one are torn open from the last. */
export const RoomView: React.FC<{ around: Around; set: StyleSet; t: number; index: number }> = ({ around, set, t, index }) => {
  const k = around.before ? easeInOut(clamp01(t / 0.42)) : 1;
  const id = `tear${index}`;
  const edge = -60 + 1220 * k;
  const line = range(34).map((i) => `${(edge + (rnd(i + index * 50) - 0.5) * 70).toFixed(0)} ${i * 60 - 20}`);
  return (
    <svg width={1080} height={1920} viewBox="0 0 1080 1920" style={{ position: 'absolute', inset: 0 }}>
      {k < 1 ? (
        <>
          <Wall wall={around.before!.wall} tone={around.before!.tone} floor={set.floor} />
          <clipPath id={id}><path d={`M-200 -40L${line.join('L')}L-200 1980Z`} /></clipPath>
          <path d={`M-200 -40L${line.join('L')}L-200 1980Z`} fill={set.paper} transform="translate(30 0)" />
          <g clipPath={`url(#${id})`}><Wall wall={around.wall!} tone={around.tone!} floor={set.floor} /></g>
        </>
      ) : <Wall wall={around.wall!} tone={around.tone!} floor={set.floor} />}
    </svg>
  );
};

// ---- the figure ----------------------------------------------------------------------------------

/** Whether a point is in the body: 200 wide and 200 high, its middle at 0,0. */
const INSIDE: Record<string, (x: number, y: number) => boolean> = {
  block: (x, y) => Math.abs(x) < 100 && Math.abs(y) < 88 && Math.abs(x) + Math.abs(y) < 170,
  round: (x, y) => Math.hypot(x, y) < 98,
  tall: (x, y) => Math.abs(x) < 64 && (Math.abs(y) < 46 || Math.hypot(x, Math.abs(y) - 40) < 64),
  egg: (x, y) => Math.hypot(x / (y < 10 ? 0.8 - 0.1 * ((10 - y) / 110) : 0.86), y - 5) < 98,
  drop: (x, y) => (y > 15 ? Math.hypot(x, y - 15) < 84 : Math.abs(x) < 84 * Math.sin((clamp01((y + 100) / 115) * Math.PI) / 2) ** 1.4),
  ghost: (x, y) => Math.abs(x) < 84 && y < 88 - 12 * Math.abs(Math.sin((x / 84) * Math.PI * 1.5)) && (y > -14 || Math.hypot(x, y + 14) < 84),
};
const PIXEL = 12.5;

/** The body's outline: worked out once from the shape, smooth or in square steps. */
const bodies = new Map<string, { all: string; low: string }>();
function bodyOf(shape: string, pixels: boolean): { all: string; low: string } {
  const key = `${shape}${pixels}`;
  const known = bodies.get(key);
  if (known) return known;
  const inside = INSIDE[shape] ?? INSIDE.block!;
  const rows = pixels ? range(16).map((i) => -100 + (i + 0.5) * PIXEL) : range(81).map((i) => -100 + i * 2.5);
  const spans = rows.map((y) => {
    let w = 0;
    for (let x = pixels ? PIXEL / 2 : 0; x <= 104; x += pixels ? PIXEL : 0.5) if (inside(x, y)) w = pixels ? x + PIXEL / 2 : x;
    return [y, w] as const;
  }).filter(([, w]) => w > 0);
  const draw = (cut: (w: number) => number) => {
    const edge = pixels ? spans.flatMap(([y, w]) => [[w, y - PIXEL / 2], [w, y + PIXEL / 2]]) : spans.map(([y, w]) => [w, y]);
    return `M${edge.map(([w, y]) => `${w!.toFixed(1)} ${y!.toFixed(1)}`).join('L')}L${edge.slice().reverse().map(([w, y]) => `${cut(w!).toFixed(1)} ${y!.toFixed(1)}`).join('L')}Z`;
  };
  const out = { all: draw((w) => -w), low: draw((w) => (pixels ? Math.round((w * 0.6) / PIXEL) * PIXEL : w * 0.62)) };
  bodies.set(key, out);
  return out;
}

const HATS: Record<string, React.ReactNode> = {
  'hard-hat': <><path d="M-72 0Q-72 -66 0 -68Q72 -66 72 0Z" fill="#f7c331" /><path d="M-16 -68H16V0H-16Z" fill="#ffdb6b" /><rect x={-92} y={-8} width={184} height={18} fill="#dca51c" /></>,
  'top-hat': <><rect x={-54} y={-92} width={108} height={92} fill="#27242e" /><rect x={-54} y={-32} width={108} height={22} fill="#c8283a" /><rect x={-90} y={-10} width={180} height={18} fill="#27242e" /></>,
  cap: <><path d="M-70 0Q-70 -56 0 -58Q70 -56 70 0Z" fill="#2f56b3" /><rect x={10} y={-10} width={104} height={16} fill="#20407f" /><rect x={-14} y={-42} width={28} height={22} fill="#fffaf0" /></>,
  beret: <><ellipse cx={-8} cy={-20} rx={88} ry={30} fill="#c8283a" /><rect x={-12} y={-62} width={12} height={20} fill="#8f1a28" /></>,
  crown: <path d="M-64 6V-62L-32 -30L0 -74L32 -30L64 -62V6Z" fill="#f5c22f" />,
  graduation: <><rect x={-52} y={-30} width={104} height={36} fill="#23222b" /><path d="M0 -76L112 -42L0 -8L-112 -42Z" fill="#34323f" /><path d="M84 -40V18" stroke="#f5c22f" strokeWidth={9} /></>,
  cowboy: <><path d="M-52 -8Q-52 -80 -20 -72Q0 -60 20 -72Q52 -80 52 -8Z" fill="#a9713c" /><path d="M-118 -26Q0 34 118 -26Q90 24 0 20Q-90 24 -118 -26Z" fill="#8a5829" /></>,
  chef: <><path d="M-56 0V-40Q-96 -50 -70 -86Q-40 -118 0 -98Q40 -118 70 -86Q96 -50 56 -40V0Z" fill="#fffdf6" /><rect x={-58} y={-18} width={116} height={24} fill="#e4dfd2" /></>,
  headband: <><rect x={-92} y={12} width={184} height={24} fill="#c8283a" /><path d="M88 20l46 -14l-8 30ZM88 28l40 26l-26 8Z" fill="#a51c2c" /></>,
};

/** How it feels, in brows, eyes and mouth: brow tilt, brow height, eyes, mouth opening, mouth curve. */
const FEELS: Record<string, { tilt: number; brow: number; eyes: 'open' | 'happy' | 'wide'; open: number; curve: number }> = {
  talk: { tilt: 0, brow: 0, eyes: 'open', open: 0.5, curve: 4 },
  point: { tilt: 0, brow: -6, eyes: 'open', open: 0.5, curve: 6 },
  wave: { tilt: -6, brow: -6, eyes: 'happy', open: 0.6, curve: 12 },
  cheer: { tilt: -8, brow: -10, eyes: 'happy', open: 0.9, curve: 14 },
  shocked: { tilt: -10, brow: -18, eyes: 'wide', open: 1, curve: 0 },
  worried: { tilt: -16, brow: -6, eyes: 'open', open: 0.35, curve: -8 },
  angry: { tilt: 18, brow: 4, eyes: 'open', open: 0.6, curve: -6 },
  think: { tilt: 8, brow: -8, eyes: 'open', open: 0, curve: 0 },
  sad: { tilt: -18, brow: 0, eyes: 'open', open: 0.2, curve: -12 },
};

/** The style's own creature, 200 wide in its own measure, feet at 0,0. */
export const Creature: React.FC<{ host: NonNullable<StyleSet['host']>; act: string; since: number; hat?: string; t: number }> = ({ host, act, since, hat, t }) => {
  const c = host.color;
  const px = host.pixels;
  const f = FEELS[act] ?? FEELS.talk!;
  const body = bodyOf(host.shape, px);
  const half = host.shape === 'tall' ? 64 : host.shape === 'block' ? 100 : 86;
  const high = host.shape === 'block' ? 88 : 98;
  const legs = host.limbs === 'none' ? 0 : host.limbs === 'stubs' ? 40 : 70;
  const float = host.limbs === 'none' && host.shape === 'ghost' ? 26 + 8 * Math.sin(t * 2.6) : 0;
  const line = lum(c) > 0.1 ? '#26202b' : '#fffaf0';
  const beat = Math.sin(t * 11);
  // Reactions land with a jump and a squash; talking is a small steady bob.
  const land = clamp01(since / 0.32);
  const hop = act === 'cheer' ? 34 * Math.abs(Math.sin(t * 6)) : ['shocked', 'angry'].includes(act) ? 46 * Math.sin(land * Math.PI) : 14 * Math.sin(land * Math.PI);
  const squash = 1 + 0.03 * Math.sin(t * 7) + 0.1 * Math.sin(land * Math.PI);
  const lean = act === 'think' ? 6 : act === 'angry' ? 2 * Math.sin(t * 34) : act === 'sad' ? -4 : 2.4 * Math.sin(t * 2.3);
  const blink = Math.sin(t * 1.9 + 1) > 0.985;
  const mouth = act === 'think' ? 0 : f.open * (0.45 + 0.55 * Math.abs(Math.sin(t * 9.3) * Math.sin(t * 4.1 + 1)));
  const up = act === 'cheer' ? [70, 70] : act === 'wave' ? [66 + 16 * beat, -18] : act === 'point' ? [14, -18] : ['shocked', 'worried'].includes(act) ? [58, 58] : act === 'think' ? [38, -22] : [-18 + 9 * beat, -18 - 9 * beat];
  const arm = (side: 1 | -1, a: number) => {
    const long = act === 'point' && side === 1 ? 78 : host.limbs === 'sticks' ? 70 : 34;
    const at = `translate(${side * (half - 6)} 14) rotate(${-side * a})`;
    return host.limbs === 'none' ? null : px || host.limbs === 'stubs'
      ? <g key={`arm${side}`} transform={at}><rect x={side > 0 ? 0 : -long} y={-15} width={long} height={30} rx={px ? 0 : 14} fill={dark(c, side > 0 ? 0.2 : 0.06)} /></g>
      : <g key={`arm${side}`} transform={at}><path d={`M0 0H${side * long}`} stroke={line} strokeWidth={13} strokeLinecap="round" /><circle cx={side * long} r={15} fill={c} stroke={line} strokeWidth={5} /></g>;
  };
  const eye = (side: 1 | -1) => {
    const x = side * half * 0.4;
    if (f.eyes === 'happy' || blink) return <path key={`eye${side}`} d={f.eyes === 'happy' ? `M${x - 15} -8L${x} -24L${x + 15} -8` : `M${x - 14} -14H${x + 14}`} stroke={line} strokeWidth={9} fill="none" strokeLinecap={px ? 'butt' : 'round'} strokeLinejoin={px ? 'miter' : 'round'} />;
    const wide = f.eyes === 'wide' ? 1.35 : 1;
    if (host.eyes === 'bars') return <g key={`eye${side}`}><rect x={x - 10 * wide} y={-36 * wide + 2} width={20 * wide} height={44 * wide} fill={line} /><rect x={x - 6} y={-28 * wide} width={8} height={10} fill={mix(line, c, 0.02) === line ? '#ffffff' : pale(c, 0.8)} /></g>;
    if (host.eyes === 'round') return <g key={`eye${side}`}><circle cx={x} cy={-16} r={24 * wide} fill="#ffffff" stroke={line} strokeWidth={5} /><circle cx={x + (act === 'think' ? 7 : 3)} cy={-16 + (act === 'think' ? -8 : 2)} r={11} fill="#1b1820" /></g>;
    return <ellipse key={`eye${side}`} cx={x} cy={-14} rx={10 * wide} ry={14 * wide} fill={line} />;
  };
  const top = -high;
  const tops: Record<string, React.ReactNode> = {
    ears: [-1, 1].map((s) => <path key={s} d={`M${s * half * 0.8} ${top + 34}L${s * half * 0.72} ${top - 34}L${s * half * 0.2} ${top + 6}Z`} fill={dark(c, 0.08)} />),
    horns: [-1, 1].map((s) => <path key={s} d={`M${s * half * 0.66} ${top + 22}Q${s * half * 0.95} ${top - 12} ${s * half * 0.62} ${top - 40}Q${s * half * 0.62} ${top - 8} ${s * half * 0.3} ${top + 8}Z`} fill="#f7ead0" />),
    antenna: <><path d={`M0 ${top + 8}Q${8 * beat} ${top - 26} ${5 * beat} ${top - 46}`} stroke={line} strokeWidth={8} fill="none" /><circle cx={5 * beat} cy={top - 52} r={14} fill={pale(c, 0.5)} /></>,
    leaf: <path d={`M0 ${top + 8}V${top - 20}Q6 ${top - 58} 52 ${top - 50}Q44 ${top - 12} 0 ${top - 20}`} fill="#5aa84f" stroke="#33702f" strokeWidth={6} />,
  };
  const wears = hat && hat !== 'none';
  return (
    <g data-plain="">
      <g transform={`translate(0 ${-hop - float}) rotate(${lean.toFixed(2)}) scale(${(1 / squash).toFixed(4)} ${squash.toFixed(4)})`}>
        {legs ? [-1, 1].map((s) => <rect key={s} x={s * half * 0.42 - (host.limbs === 'sticks' ? 7 : 16)} y={-legs - 14} width={host.limbs === 'sticks' ? 14 : 32} height={legs + 14} rx={px ? 0 : 7} fill={host.limbs === 'sticks' ? line : dark(c, 0.16)} />) : null}
        <g transform={`translate(0 ${-legs - high})`}>
          {wears && host.top !== 'ears' ? null : tops[host.top]}
          {arm(-1, up[1]!)}
          <path d={body.all} fill={c} />
          <path d={body.low} fill={dark(c, 0.13)} />
          {px ? <rect x={-half * 0.7} y={top + 24} width={PIXEL * 3} height={PIXEL} fill={pale(c, 0.35)} /> : <ellipse cx={-half * 0.5} cy={top + 38} rx={17} ry={10} fill={pale(c, 0.55)} transform={`rotate(-28 ${-half * 0.5} ${top + 38})`} />}
          {eye(-1)}{eye(1)}
          {[-1, 1].map((s) => <rect key={s} x={s * half * 0.4 - 17} y={-54 + f.brow} width={34} height={9} fill={line} transform={`rotate(${s * f.tilt} ${s * half * 0.4} ${-50 + f.brow})`} />)}
          {mouth > 0.12
            ? px ? <g><rect x={-18} y={22} width={36} height={10 + 26 * mouth} fill="#5c1a22" /><rect x={-10} y={22 + 4 + 18 * mouth} width={20} height={6} fill="#e8747c" /></g> : <path d={`M-22 24Q0 ${24 + f.curve} 22 24Q18 ${32 + 40 * mouth} 0 ${32 + 40 * mouth}Q-18 ${32 + 40 * mouth} -22 24Z`} fill="#5c1a22" />
            : <path d={`M-16 30Q0 ${30 + f.curve} 16 30`} stroke={line} strokeWidth={8} fill="none" strokeLinecap={px ? 'butt' : 'round'} />}
          {hat === 'glasses' ? <g stroke="#2a2430" strokeWidth={8} fill="#ffffff" fillOpacity={0.25}><rect x={-half * 0.4 - 28} y={-42} width={56} height={52} rx={px ? 0 : 20} /><rect x={half * 0.4 - 28} y={-42} width={56} height={52} rx={px ? 0 : 20} /><path d={`M${-half * 0.4 + 28} -18H${half * 0.4 - 28}`} /></g> : null}
          {arm(1, up[0]!)}
          {wears && HATS[hat!] ? <g transform={`translate(0 ${top + 8}) scale(${((half / 92) * (host.shape === 'drop' || host.shape === 'egg' ? 0.8 : 1)).toFixed(3)})`}>{HATS[hat!]}</g> : null}
        </g>
      </g>
    </g>
  );
};

/** What it is doing now, and for how long already. */
export function doing(acts: Around['acts'], t: number): { act: string; since: number } {
  const now = [...(acts ?? [])].reverse().find((a) => t >= a.at) ?? acts?.[0];
  return now ? { act: now.act, since: Math.max(0, t - now.at) } : { act: 'talk', since: 9 };
}

/** Words printed on a piece of paper that is pinned up, as big as its box allows. */
export const PaperCard: React.FC<{ text: string; box: { x: number; y: number; w: number; h: number }; set: StyleSet; loud: boolean; seed: number; lines: number }> = ({ text, box, set, loud, seed, lines }) => {
  const { size, lines: rows } = fitWords(text, box.w - 90, box.h - 70, 'archivo-black', loud ? 250 : 130, lines);
  const wide = Math.max(...rows.map((l) => [...l].reduce((q, c) => q + (/[MWmw]/.test(c) ? 0.98 : /[Iil1 .,']/.test(c) ? 0.42 : /[A-Z0-9£$%]/.test(c) ? 0.76 : 0.66), 0))) * size;
  const [w, h] = [Math.min(box.w, wide + 100), rows.length * size * 1.08 + 70];
  const [cx, cy] = [box.x + box.w / 2, box.y + box.h / 2];
  return (
    <g data-plain="" transform={`rotate(${seed % 2 ? 2.2 : -2.2} ${cx} ${cy})`}>
      <path d={set.words === 'torn' ? torn(cx - w / 2, cy - h / 2, w, h, seed + 5, 8) : `M${cx - w / 2} ${cy - h / 2}h${w}v${h}h${-w}Z`} fill={set.paper} />
      <text textAnchor="middle" fontFamily={FONT} fontWeight={900} fontSize={size} fill={loud ? set.lit : set.print}>
        {rows.map((l, i) => <tspan key={i} x={cx} y={cy - h / 2 + 35 + size * 0.88 + i * size * 1.08}>{l}</tspan>)}
      </text>
    </g>
  );
};

/** The number and name of a new point, on a torn label at the top. */
export const Heading: React.FC<{ around: Around; set: StyleSet; t: number; index: number }> = ({ around, set, t, index }) => {
  if (!around.heading) return null;
  const k = backOut(clamp01((t - 0.12) / 0.3));
  const no = around.number ? String(around.number).padStart(2, '0') : '';
  const { size } = fitWords(`${no} ${around.heading}`, 720, 84, 'archivo-black', 66, 1);
  const width = (s: string) => [...s].reduce((q, c) => q + (/[MW]/.test(c) ? 0.98 : /[I1 .,']/.test(c) ? 0.42 : 0.76), 0) * size;
  const [a, b] = [no ? width(no) + size * 0.4 : 0, width(around.heading)];
  const w = a + b + 76;
  return (
    <g data-plain="" transform={`translate(540 ${lerp(20, 178, k)}) rotate(-1.4)`} fontFamily={FONT} fontWeight={900} fontSize={size}>
      <path d={set.words === 'torn' ? torn(-w / 2, -58, w, 116, index + 3) : `M${-w / 2} -58h${w}v116h${-w}Z`} fill={set.paper} />
      {no ? <text x={-w / 2 + 38} y={size * 0.36} fill={set.lit}>{no}</text> : null}
      <text x={-w / 2 + 38 + a} y={size * 0.36} fill={set.print}>{around.heading}</text>
    </g>
  );
};

/** The band the words being said are printed on. */
export const PaperStrip: React.FC<{ torn: boolean; paper: string; seed: number; children: React.ReactNode }> = ({ torn: ripped, paper, seed, children }) => (
  <div style={{ position: 'relative', padding: '22px 44px 26px', maxWidth: 980 }}>
    <svg width="100%" height="100%" viewBox="0 0 1000 200" preserveAspectRatio="none" style={{ position: 'absolute', inset: 0, overflow: 'visible', filter: 'drop-shadow(0 8px 5px rgba(20,10,8,0.4))' }}>
      <path d={ripped ? torn(4, 6, 992, 188, seed, 8) : 'M0 0H1000V200H0Z'} fill={paper} />
    </svg>
    <div style={{ position: 'relative' }}>{children}</div>
  </div>
);

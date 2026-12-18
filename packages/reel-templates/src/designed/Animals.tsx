import React from 'react';
import { combine, enter, exit, lifecycle, toStyle } from './motion';
import type { AnimalLayer } from './schema';

/* Drawn, animated pets: a cat, a dog and a bird, side on, choreographed like characters.
 * Drawn in a 400x320 box, feet on the bottom edge. */

type P = {
  bob: number;
  lean: number;
  legA: number; // front pair swing (deg)
  legB: number; // back pair swing
  tail: number; // tail angle
  head: number; // head tilt
  mouth: number;
  eyes: number;
  sit: number; // 0 standing .. 1 sitting
  lie: number; // 0 .. 1 lying down
  wing: number; // bird wings
  x: number;
};

const REST: P = { bob: 0, lean: 0, legA: 0, legB: 0, tail: 0, head: 0, mouth: 0, eyes: 1, sit: 0, lie: 0, wing: 0, x: 0 };
const s = Math.sin;

function pose(action: string, u: number): Partial<P> {
  switch (action) {
    case 'walk':
      return { legA: 22 * s(u * 8), legB: -22 * s(u * 8), bob: -4 * Math.abs(s(u * 8)), tail: 10 * s(u * 4), x: u * 120, wing: 0.1 };
    case 'run':
      return { legA: 40 * s(u * 15), legB: 40 * s(u * 15 + 1.4), bob: -16 * Math.abs(s(u * 15)), lean: -6, tail: 25, x: u * 360 };
    case 'jump': {
      const k = (u % 1) / 1;
      const air = Math.max(0, s(k * Math.PI));
      return { bob: -150 * air, legA: -30 * air, legB: 30 * air, tail: 30 * air, wing: air };
    }
    case 'sit':
      return { sit: Math.min(1, u * 3), tail: 6 * s(u * 1.5) };
    case 'sleep':
      return { lie: Math.min(1, u * 2), eyes: 0, bob: 2 * s(u * 1.6), tail: 2 * s(u) };
    case 'wag':
      return { tail: 35 * s(u * 18), head: 4 * s(u * 3), mouth: 0.3, bob: -2 * Math.abs(s(u * 9)) };
    case 'speak':
      return { mouth: 0.2 + 0.8 * Math.max(0, s(u * 7)), head: -8 * Math.max(0, s(u * 7)), tail: 12 * s(u * 5) };
    case 'look':
      return { head: 14 * s(u * 1.3), tail: 8 * s(u * 2) };
    case 'eat':
      return { head: 26 + 6 * s(u * 9), mouth: Math.max(0, s(u * 9)) * 0.5, tail: 10 * s(u * 3) };
    case 'fly':
      return { wing: 0.5 + 0.5 * s(u * 18), bob: -120 - 14 * s(u * 3), x: u * 220, legA: 30, legB: 30 };
    case 'hop': {
      const k = (u % 0.5) / 0.5;
      return { bob: -40 * Math.max(0, s(k * Math.PI)), x: Math.floor(u / 0.5) * 50 + k * 50, wing: 0.2 * Math.max(0, s(k * Math.PI)) };
    }
    default:
      return { bob: 2 * s(u * 1.8), tail: 8 * s(u * 1.6), head: 2 * s(u * 0.9) };
  }
}

const INK = '#1b1b1b';

const Leg: React.FC<{ x: number; y: number; len: number; a: number; c: string; w: number }> = ({ x, y, len, a, c, w }) => (
  <g transform={`rotate(${a} ${x} ${y})`}>
    <line x1={x} y1={y} x2={x} y2={y + len} stroke={INK} strokeWidth={w + 8} strokeLinecap="round" />
    <line x1={x} y1={y} x2={x} y2={y + len} stroke={c} strokeWidth={w} strokeLinecap="round" />
  </g>
);

function Quad({ p, c, accent, dog }: { p: P; c: string; accent: string; dog: boolean }) {
  const lie = p.lie;
  const sit = p.sit * (1 - lie);
  const legLen = 86 * (1 - 0.75 * lie);
  const bodyY = 170 + 60 * lie + 80 * sit;
  const tilt = -28 * sit;
  const blink = p.eyes;
  return (
    <g>
      {/* tail */}
      <g transform={`rotate(${p.tail - 20} 96 ${bodyY - 6})`}>
        {dog ? (
          <path d={`M96 ${bodyY - 6} C70 ${bodyY - 40} 60 ${bodyY - 60} 66 ${bodyY - 84}`} stroke={INK} strokeWidth={26} fill="none" strokeLinecap="round" />
        ) : (
          <path d={`M96 ${bodyY - 6} C50 ${bodyY - 10} 40 ${bodyY - 80} 74 ${bodyY - 110}`} stroke={INK} strokeWidth={22} fill="none" strokeLinecap="round" />
        )}
        {dog ? (
          <path d={`M96 ${bodyY - 6} C70 ${bodyY - 40} 60 ${bodyY - 60} 66 ${bodyY - 84}`} stroke={c} strokeWidth={16} fill="none" strokeLinecap="round" />
        ) : (
          <path d={`M96 ${bodyY - 6} C50 ${bodyY - 10} 40 ${bodyY - 80} 74 ${bodyY - 110}`} stroke={c} strokeWidth={13} fill="none" strokeLinecap="round" />
        )}
      </g>
      <g transform={`rotate(${tilt} 110 ${bodyY + 30})`}>
        {/* back legs */}
        <Leg x={122} y={bodyY + 14} len={legLen * (1 - 0.55 * sit)} a={p.legB - 60 * sit} c={c} w={dog ? 26 : 22} />
        <Leg x={140} y={bodyY + 14} len={legLen * (1 - 0.55 * sit)} a={-p.legB - 60 * sit} c={c} w={dog ? 26 : 22} />
        {/* front legs */}
        <Leg x={240} y={bodyY + 14} len={legLen + 20 * sit} a={p.legA + 22 * sit} c={c} w={dog ? 26 : 22} />
        <Leg x={258} y={bodyY + 14} len={legLen + 20 * sit} a={-p.legA + 22 * sit} c={c} w={dog ? 26 : 22} />
        {/* body */}
        <ellipse cx={190} cy={bodyY} rx={dog ? 110 : 100} ry={dog ? 52 : 46} fill={c} stroke={INK} strokeWidth={8} />
        <ellipse cx={170} cy={bodyY - 14} rx={40} ry={22} fill={accent} opacity={0.9} />
      </g>
      {/* head */}
      <g transform={`translate(${-30 * sit} ${-74 * sit}) rotate(${p.head} 285 ${bodyY - 60})`}>
        {dog ? (
          <>
            <ellipse cx={330} cy={bodyY - 50} rx={44} ry={30} fill={c} stroke={INK} strokeWidth={8} />
            <circle cx={290} cy={bodyY - 72} r={52} fill={c} stroke={INK} strokeWidth={8} />
            <path d={`M262 ${bodyY - 116} C236 ${bodyY - 110} 230 ${bodyY - 60} 252 ${bodyY - 40} C266 ${bodyY - 60} 270 ${bodyY - 90} 262 ${bodyY - 116} Z`} fill={accent} stroke={INK} strokeWidth={7} transform={`rotate(${p.tail * 0.15} 262 ${bodyY - 112})`} />
            <circle cx={370} cy={bodyY - 58} r={12} fill={INK} />
            <path d={`M332 ${bodyY - 34} Q350 ${bodyY - 30 + 26 * p.mouth} 368 ${bodyY - 36}`} fill={p.mouth > 0.15 ? '#ff6b81' : 'none'} stroke={INK} strokeWidth={6} strokeLinecap="round" />
          </>
        ) : (
          <>
            <path d={`M258 ${bodyY - 104} L266 ${bodyY - 150} L292 ${bodyY - 116} Z M312 ${bodyY - 116} L338 ${bodyY - 150} L340 ${bodyY - 102} Z`} fill={c} stroke={INK} strokeWidth={7} strokeLinejoin="round" />
            <circle cx={298} cy={bodyY - 74} r={50} fill={c} stroke={INK} strokeWidth={8} />
            <path d={`M322 ${bodyY - 58} l-6 6 l12 0 z`} fill="#ff8fa3" />
            <path d={`M316 ${bodyY - 50} Q322 ${bodyY - 44 + 18 * p.mouth} 330 ${bodyY - 50}`} fill={p.mouth > 0.15 ? '#ff6b81' : 'none'} stroke={INK} strokeWidth={5} strokeLinecap="round" />
            {[[-6, 0], [-2, 8]].map(([dy, r], i) => (
              <line key={i} x1={330} y1={bodyY - 56 + dy!} x2={372} y2={bodyY - 62 + dy! + r!} stroke={INK} strokeWidth={3} />
            ))}
          </>
        )}
        {/* eyes */}
        {[dog ? 296 : 290, dog ? 320 : 318].map((ex, i) => (
          <ellipse key={i} cx={ex} cy={bodyY - 84} rx={dog ? 8 : 9} ry={Math.max(1.5, (dog ? 10 : 12) * blink)} fill={INK} />
        ))}
      </g>
      {lie > 0.8 && p.eyes === 0 && (
        <text x={340} y={bodyY - 150} fontSize={44} fontWeight={900} fill={INK} fontFamily="cl-bungee, sans-serif" opacity={0.7}>
          z
        </text>
      )}
    </g>
  );
}

function Bird({ p, c, accent }: { p: P; c: string; accent: string }) {
  const flap = p.wing;
  return (
    <g>
      <line x1={190} y1={232} x2={182} y2={300} stroke="#f08c00" strokeWidth={7} transform={`rotate(${p.legA * 0.5} 190 232)`} />
      <line x1={214} y1={232} x2={210} y2={300} stroke="#f08c00" strokeWidth={7} transform={`rotate(${-p.legB * 0.5} 214 232)`} />
      <path d="M120 190 L70 170 L84 206 Z" fill={accent} stroke={INK} strokeWidth={7} strokeLinejoin="round" transform={`rotate(${p.tail * 0.5} 120 190)`} />
      <ellipse cx={200} cy={190} rx={90} ry={60} fill={c} stroke={INK} strokeWidth={8} />
      <circle cx={268} cy={140} r={44} fill={c} stroke={INK} strokeWidth={8} transform={`rotate(${p.head} 250 160)`} />
      <path d={`M306 134 L346 ${144 - 8 * p.mouth} L308 ${150} Z M308 150 L342 ${150 + 10 * p.mouth} L306 156 Z`} fill="#f59f00" stroke={INK} strokeWidth={5} strokeLinejoin="round" />
      <ellipse cx={282} cy={132} rx={8} ry={Math.max(1.5, 11 * p.eyes)} fill={INK} />
      <path d={`M170 180 C200 ${180 - 120 * flap} 250 ${180 - 110 * flap} 240 ${190 - 40 * flap} Z`} fill={accent} stroke={INK} strokeWidth={7} strokeLinejoin="round" />
    </g>
  );
}

export const AnimalView: React.FC<{ layer: AnimalLayer; t: number; sceneSeconds: number; index: number }> = ({ layer, t, sceneSeconds, index }) => {
  const life = lifecycle(t, sceneSeconds, layer);
  if (!life.visible) return null;
  const look = combine(enter(layer.effect ?? 'pop', life.p, 0, index), exit(layer.exit, life.exitP));
  const since = Math.max(0, life.since);
  const actions = [...(layer.actions ?? [{ at: 0, action: 'idle' }])].sort((a, b) => a.at - b.at);
  let cur = actions[0]!;
  for (const a of actions) if (since >= a.at) cur = a;
  const u = since - cur.at;
  const p: P = { ...REST, ...pose(cur.action, u) };
  let travel = 0;
  for (const a of actions) {
    if (a.at > since) break;
    const end = actions.find((b) => b.at > a.at)?.at ?? since;
    if (['walk', 'run', 'fly', 'hop'].includes(a.action)) travel += pose(a.action, Math.min(since, end) - a.at).x ?? 0;
  }
  const blinkPhase = (since + index * 0.9) % 3.6;
  if (blinkPhase < 0.12) p.eyes *= Math.abs(blinkPhase - 0.06) / 0.06;
  const left = layer.facing === 'left';
  const w = layer.w ?? 400;
  const h = w * 0.8;
  const species = layer.species ?? 'cat';
  const c = layer.color ?? (species === 'dog' ? '#d9a066' : species === 'bird' ? '#4dabf7' : '#ff922b');
  const accent = layer.accent ?? (species === 'dog' ? '#8b5a2b' : species === 'bird' ? '#ffd43b' : '#ffffff');
  return (
    <div style={{ position: 'absolute', left: layer.x + travel * (left ? -1 : 1), top: layer.y, width: w, height: h, ...toStyle(look) }}>
      <svg width={w} height={h} viewBox="0 0 400 320" style={{ overflow: 'visible', transform: left ? 'scaleX(-1)' : undefined }}>
        <ellipse cx={200} cy={312} rx={130 * (1 + p.bob / 400)} ry={10} fill="rgba(0,0,0,0.18)" />
        <g transform={`translate(0 ${p.bob}) rotate(${p.lean} 200 200)`}>{species === 'bird' ? <Bird p={p} c={c} accent={accent} /> : <Quad p={p} c={c} accent={accent} dog={species === 'dog'} />}</g>
      </svg>
    </div>
  );
};

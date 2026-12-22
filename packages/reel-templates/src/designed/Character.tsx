import React from 'react';
import { backOut, combine, enter, exit, idle, lifecycle, toStyle } from './motion';
import type { CharacterLayer } from './schema';
import { BODIES, lineWeight, useVisualStyle } from './Style';

/**
 * A drawn, animated person. Everything is code: the body is a jointed SVG figure whose limbs,
 * head, eyes and mouth are driven by time, so the character really moves (blinks, talks,
 * waves, walks, jumps, shrugs, laughs...). The designer choreographs it with a list of
 * actions over the scene and picks a look (skin, hair, clothes, accessory, expression).
 */

type Pose = {
  bob: number; // body vertical offset
  lean: number; // body rotation (deg)
  armL: number; // shoulder angles (deg, 0 = down, positive = forward/up)
  armR: number;
  foreL: number; // elbow bend
  foreR: number;
  legL: number;
  legR: number;
  head: number; // head tilt
  nod: number; // head vertical
  mouth: number; // 0 closed .. 1 open
  eyes: number; // 1 open .. 0 shut
  brow: number; // -1 angry .. 1 raised
  smile: number; // -1 frown .. 1 grin
  x: number; // travel across the frame
  scaleY: number; // squash / stretch
};

const REST: Pose = { bob: 0, lean: 0, armL: 8, armR: -8, foreL: 6, foreR: -6, legL: 0, legR: 0, head: 0, nod: 0, mouth: 0, eyes: 1, brow: 0, smile: 0.3, x: 0, scaleY: 1 };

const EXPRESSIONS: Record<string, Partial<Pose>> = {
  neutral: { smile: 0.1, brow: 0 },
  happy: { smile: 0.9, brow: 0.3 },
  sad: { smile: -0.7, brow: 0.5, head: -6 },
  surprised: { smile: 0, brow: 1, mouth: 0.8 },
  angry: { smile: -0.5, brow: -1 },
  smug: { smile: 0.6, brow: -0.3, head: 6 },
  tired: { smile: -0.2, eyes: 0.45, brow: 0.2 },
  love: { smile: 1, brow: 0.6 },
};

const s = Math.sin;

// Arm geometry (figure units): shoulders at (+-58, 330); the upper arm reaches its elbow
// UPPER below the shoulder, the forearm reaches the hand FORE below the elbow.
const SHOULDER_Y = 330;
const UPPER = 104 - 32 / 3;
const FORE = 104 * 0.95;
const deg = (r: number) => (r * 180) / Math.PI;
/** Rotation (deg) that turns "straight down" toward (dx, dy). */
const aim = (dx: number, dy: number) => deg(Math.atan2(-dx, dy));

/** Two-joint reach: shoulder and elbow angles that put the hand on (tx, ty), elbow out to the
 * side, so hands land on the face, chin, hips or each other instead of guessing angles. */
function reach(side: -1 | 1, tx: number, ty: number, elbow: 'out' | 'down' = 'out'): { arm: number; fore: number } {
  const sx = 58 * side;
  const dx = tx - sx;
  const dy = ty - SHOULDER_Y;
  const d = Math.min(UPPER + FORE - 1, Math.max(Math.abs(UPPER - FORE) + 1, Math.hypot(dx, dy)));
  const toward = aim(dx, dy);
  const bend = deg(Math.acos((UPPER * UPPER + d * d - FORE * FORE) / (2 * UPPER * d)));
  let best = { arm: toward, fore: 0, out: -Infinity };
  for (const sign of [-1, 1]) {
    const arm = toward + sign * bend;
    const ex = sx - UPPER * Math.sin((arm * Math.PI) / 180);
    const ey = SHOULDER_Y + UPPER * Math.cos((arm * Math.PI) / 180);
    const out = elbow === 'down' ? ey : ex * side;
    if (out > best.out) best = { arm, fore: aim(tx - ex, ty - ey) - arm, out };
  }
  const wrap = (a: number) => ((((a + 180) % 360) + 360) % 360) - 180;
  return { arm: best.arm, fore: wrap(best.fore) };
}

/** Pose fields for hands placed at points: back hand (L) and/or front hand (R). */
function hands(l?: [number, number], r?: [number, number], elbow: 'out' | 'down' = 'out'): Partial<Pose> {
  const out: Partial<Pose> = {};
  if (l) {
    const k = reach(-1, l[0], l[1], elbow);
    out.armL = k.arm;
    out.foreL = k.fore;
  }
  if (r) {
    const k = reach(1, r[0], r[1], elbow);
    out.armR = k.arm;
    out.foreR = k.fore;
  }
  return out;
}

/** Pose for one action at local time u (seconds since the action began). */
function act(action: string, u: number): Partial<Pose> {
  switch (action) {
    case 'talk':
      return { mouth: 0.25 + 0.6 * Math.abs(s(u * 13) * s(u * 5.3)), head: 2 * s(u * 3), armR: -10 + 14 * Math.max(0, s(u * 2.4)), foreR: -30 };
    case 'wave':
      return { armR: -160, foreR: -20 + 28 * s(u * 12), smile: 0.9, head: -4 };
    case 'walk':
      return { legL: 26 * s(u * 8), legR: -26 * s(u * 8), armL: -22 * s(u * 8), armR: 22 * s(u * 8), bob: -8 * Math.abs(s(u * 8)), x: u * 140 };
    case 'run':
      return { legL: 45 * s(u * 13), legR: -45 * s(u * 13), armL: -50 * s(u * 13), armR: 50 * s(u * 13), foreL: 60, foreR: -60, bob: -16 * Math.abs(s(u * 13)), lean: 10, x: u * 380 };
    case 'jump': {
      const k = (u % 0.9) / 0.9;
      const air = Math.max(0, s(k * Math.PI));
      return { bob: -160 * air, scaleY: k < 0.12 ? 0.9 : 1.04, armL: 150 * air, armR: -150 * air, legL: 18 * air, legR: -18 * air, smile: 1 };
    }
    case 'nod':
      return { nod: 10 * Math.max(0, s(u * 9)), smile: 0.5 };
    case 'shake-head':
      return { head: 10 * s(u * 12), smile: -0.4 };
    case 'shrug': {
      // Elbows in, forearms out to the sides, palms up, shoulders raised.
      const k = Math.min(1, u / 0.3);
      const up = hands([-165, 340], [165, 340], 'down');
      return { armL: 8 + ((up.armL ?? 0) - 8) * k, armR: -8 + ((up.armR ?? 0) + 8) * k, foreL: 6 + ((up.foreL ?? 0) - 6) * k, foreR: -6 + ((up.foreR ?? 0) + 6) * k, bob: -10 * k, head: 8 * k, brow: 0.8, smile: -0.1 };
    }
    case 'point':
      return { armR: -95, foreR: 0, head: -5, brow: 0.4 };
    case 'laugh':
      // Holding the belly while laughing.
      return { bob: -6 * Math.abs(s(u * 14)), mouth: 0.6 + 0.3 * Math.abs(s(u * 14)), eyes: 0.15, smile: 1, lean: -4 + 3 * s(u * 14), ...hands([-6, 448 + 6 * s(u * 14)], [12, 446 + 6 * s(u * 14)], 'down') };
    case 'shock': {
      const k = Math.min(1, u / 0.15);
      return { bob: -30 * k * Math.max(0, 1 - u * 2), armL: 120 * k, armR: -120 * k, foreL: 40, foreR: -40, mouth: 0.9, brow: 1, smile: 0, lean: -8 * k };
    }
    case 'think':
      // Hand on the chin.
      return { ...hands(undefined, [26, 300]), head: 8 + 2 * s(u * 1.5), eyes: 0.85, smile: 0, brow: 0.5 };
    case 'cry':
      // Hands up to the eyes.
      return { head: -10, eyes: 0.2, smile: -0.9, bob: 2 * s(u * 18), ...hands([-34, 226], [34, 226]) };
    case 'dance':
      return { bob: -14 * Math.abs(s(u * 7)), lean: 10 * s(u * 3.5), armL: 120 + 40 * s(u * 7), armR: -120 + 40 * s(u * 7), legL: 18 * s(u * 7), legR: -18 * s(u * 7), smile: 1, head: 8 * s(u * 3.5) };
    case 'type':
      // Hands out in front at desk height, fingers tapping.
      return { ...hands([98, 452 - 10 * Math.abs(s(u * 22))], [132, 452 - 10 * Math.abs(s(u * 19))], 'down'), head: -6, nod: 2 * s(u * 3), smile: 0 };
    case 'sigh':
      return { bob: 8 * Math.min(1, u), head: -8, eyes: 0.4, smile: -0.4, armL: 4, armR: -4 };
    case 'facepalm':
      // Palm on the forehead.
      return { ...hands(undefined, [24, 186]), head: -12, smile: -0.5, eyes: 0 };
    case 'handshake': {
      // The front hand meets the other person's halfway between them, and pumps.
      const k = Math.min(1, u / 0.3);
      const pump = 12 * s(u * 11) * k;
      return { ...hands(undefined, [150, 432 + pump], 'down'), lean: 3 * k, smile: 0.9, brow: 0.3 };
    }
    case 'high-five': {
      // Wind up, slap at head height, hold the palm there with a little recoil.
      const hit = Math.min(1, u / 0.28);
      const recoil = u > 0.28 ? 16 * Math.exp(-(u - 0.28) * 7) * Math.abs(s((u - 0.28) * 18)) : 0;
      return { ...hands(undefined, [70 + 80 * hit - recoil, 190 + 30 * (1 - hit)]), bob: -26 * s(Math.min(1, u / 0.5) * Math.PI), smile: 1, brow: 0.7, mouth: 0.4 };
    }
    case 'hug':
      return { ...hands([128, 400], [150, 372], 'down'), lean: 4, eyes: 0, smile: 1, head: 8 + 2 * s(u * 2) };
    case 'cheer':
      return { ...hands([-120, 150 + 14 * s(u * 10)], [120, 150 - 14 * s(u * 10)]), bob: -34 * Math.abs(s(u * 6)), mouth: 0.55, smile: 1, brow: 0.7 };
    case 'sleep':
      return { head: 20 + 2 * s(u * 1.6), nod: 16 + 4 * s(u * 1.6), eyes: 0, smile: 0, armL: 4, armR: -4, scaleY: 1 + 0.012 * s(u * 1.6) };
    case 'drink': {
      const k = Math.min(1, u / 0.5);
      return { ...hands(undefined, [30 + 40 * (1 - k), 268 + 120 * (1 - k)]), head: -8 * k, eyes: 1 - 0.6 * k, smile: 0.3 };
    }
    case 'clap': {
      // Hands meet in front of the chest.
      const c = Math.abs(s(u * 10));
      return { ...hands([92 - 22 * c, 392], [112 + 22 * c, 392], 'down'), smile: 0.9 };
    }
    case 'idle':
    default:
      return { bob: 3 * s(u * 2.2), head: 1.5 * s(u * 1.1) };
  }
}

/** Something held in the front hand, drawn in the hand's own frame (pointing down the arm). */
function propShape(prop: string, ink: string, accent: string, t: number, lw: number): React.ReactNode {
  switch (prop) {
    case 'phone':
      return (
        <g>
          <rect x={-22} y={-74} width={44} height={84} rx={8} fill="#222" stroke={ink} strokeWidth={4 * lw} />
          <rect x={-17} y={-68} width={34} height={66} rx={4} fill={accent} opacity={0.7 + 0.3 * Math.sin(t * 4)} />
        </g>
      );
    case 'mug':
      return (
        <g>
          <rect x={-24} y={-46} width={48} height={52} rx={8} fill="#fff" stroke={ink} strokeWidth={4 * lw} />
          <path d="M24 -34 q20 4 0 24" stroke={ink} strokeWidth={5 * lw} fill="none" />
          {[0, 1].map((k) => {
            const p = (t * 0.7 + k / 2) % 1;
            return <path key={k} d={`M${-8 + k * 14} ${-54 - p * 50} q8 -10 0 -20`} stroke="#fff" strokeWidth={4} fill="none" opacity={1 - p} />;
          })}
        </g>
      );
    case 'pan':
      return (
        <g>
          <rect x={0} y={-7} width={70} height={14} rx={6} fill="#333" />
          <ellipse cx={116} cy={0} rx={54} ry={16} fill="#444" stroke={ink} strokeWidth={4 * lw} />
          {[0, 1, 2].map((k) => <circle key={k} cx={98 + k * 18} cy={-12 - 18 * Math.abs(Math.sin(t * 6 + k))} r={7} fill="#f2c14e" />)}
        </g>
      );
    case 'laptop':
      return (
        <g>
          <rect x={-70} y={-6} width={140} height={14} rx={4} fill="#b0bec5" stroke={ink} strokeWidth={4 * lw} />
          <rect x={-62} y={-86} width={124} height={80} rx={6} fill="#cfd8dc" stroke={ink} strokeWidth={4 * lw} transform="skewX(-8)" />
        </g>
      );
    case 'book':
      return (
        <g>
          <rect x={-36} y={-86} width={72} height={94} rx={4} fill={accent} stroke={ink} strokeWidth={4 * lw} />
          <rect x={-26} y={-70} width={52} height={10} fill="#fff" opacity={0.7} />
        </g>
      );
    case 'sign':
      return (
        <g>
          <rect x={-5} y={-200} width={10} height={210} fill="#8d6e63" />
          <rect x={-80} y={-300} width={160} height={100} rx={6} fill="#fff" stroke={ink} strokeWidth={5 * lw} />
        </g>
      );
    case 'flower':
      return (
        <g>
          <path d="M0 0 V-90" stroke="#43a047" strokeWidth={6} />
          {[0, 72, 144, 216, 288].map((a) => <ellipse key={a} cx={0} cy={-118} rx={10} ry={20} fill={accent} transform={`rotate(${a + Math.sin(t * 2) * 8} 0 -100)`} />)}
          <circle cx={0} cy={-100} r={11} fill="#ffeb3b" />
        </g>
      );
    case 'microphone':
      return (
        <g>
          <rect x={-8} y={-70} width={16} height={76} rx={6} fill="#333" />
          <circle cx={0} cy={-84} r={20} fill="#9e9e9e" stroke={ink} strokeWidth={4 * lw} />
        </g>
      );
    default:
      return null;
  }
}

const HAIR = ['short', 'long', 'bun', 'curly', 'bald', 'cap', 'ponytail', 'buzz', 'afro', 'bob'] as const;

function hairShape(style: string, color: string): React.ReactNode {
  switch (style) {
    case 'bald':
      return null;
    case 'buzz':
      return <path d="M-62 -20 Q-60 -82 0 -86 Q60 -82 62 -20 Q40 -60 0 -62 Q-40 -60 -62 -20Z" fill={color} opacity={0.85} />;
    case 'long':
      return (
        <g fill={color}>
          <path d="M-70 -10 Q-74 -96 0 -98 Q74 -96 70 -10 L76 110 Q40 120 40 60 L40 -40 Q0 -66 -40 -40 L-40 60 Q-40 120 -76 110Z" />
        </g>
      );
    case 'bun':
      return (
        <g fill={color}>
          <circle cx={0} cy={-104} r={30} />
          <path d="M-66 -14 Q-66 -92 0 -92 Q66 -92 66 -14 Q50 -54 0 -58 Q-50 -54 -66 -14Z" />
        </g>
      );
    case 'curly':
      // A full cap (like short hair) with curls along its edge: no bald gaps between curls.
      return (
        <g fill={color}>
          <path d="M-68 -14 Q-72 -98 0 -98 Q72 -98 68 -14 Q56 -56 0 -60 Q-56 -56 -68 -14Z" />
          {[
            [-60, -40], [-62, -66], [-44, -86], [-18, -96], [10, -98], [36, -90], [56, -72], [64, -46],
            [-34, -64], [0, -70], [32, -62],
          ].map(([cx, cy], i) => (
            <circle key={i} cx={cx} cy={cy} r={i > 7 ? 16 : 22} />
          ))}
        </g>
      );
    case 'afro':
      return <circle cx={0} cy={-46} r={98} fill={color} />;
    case 'cap':
      return (
        <g>
          <path d="M-66 -30 Q-64 -98 0 -98 Q64 -98 66 -30Z" fill={color} />
          <path d="M20 -38 L110 -30 Q96 -18 20 -24Z" fill={color} />
        </g>
      );
    case 'ponytail':
      return (
        <g fill={color}>
          <path d="M-66 -14 Q-66 -94 0 -94 Q66 -94 66 -14 Q46 -58 0 -60 Q-46 -58 -66 -14Z" />
          <path d="M60 -60 Q120 -40 96 40 Q86 -10 52 -30Z" />
        </g>
      );
    case 'bob':
      return <path d="M-74 30 Q-80 -96 0 -96 Q80 -96 74 30 L52 30 L52 -40 Q0 -64 -52 -40 L-52 30Z" fill={color} />;
    case 'short':
    default:
      return <path d="M-66 -18 Q-70 -96 0 -96 Q70 -96 66 -18 Q52 -62 10 -64 Q-30 -70 -66 -18Z" fill={color} />;
  }
}

function limb(x: number, y: number, a1: number, a2: number, len: number, w: number, color: string, end: React.ReactNode | ((angle: number) => React.ReactNode), ink: string, lw: number) {
  // One bent limb with a single outline: the ink pass draws both segments a little wider,
  // the colour pass covers the inside, so the elbow/knee is a smooth bend, not two pills.
  const pass = (width: number, fill: string, key: string, tip: boolean) => (
    <g key={key} transform={`translate(${x} ${y}) rotate(${a1})`}>
      <rect x={-width / 2} y={-(width - w) / 2} width={width} height={len + (width - w)} rx={width / 2} fill={fill} />
      <g transform={`translate(0 ${len - w / 3}) rotate(${a2})`}>
        <circle r={width / 2} fill={fill} />
        <rect x={-width / 2 + 2} y={-(width - w) / 2} width={width - 4} height={len * 0.95 + (width - w)} rx={(width - 4) / 2} fill={fill} />
        {tip ? <g transform={`translate(0 ${len * 0.95})`}>{typeof end === 'function' ? end(a1 + a2) : end}</g> : null}
      </g>
    </g>
  );
  return (
    <g>
      {lw ? pass(w + 10 * lw, ink, 'o', false) : null}
      {pass(w, color, 'f', true)}
    </g>
  );
}

export const CharacterView: React.FC<{ layer: CharacterLayer; t: number; sceneSeconds: number; index: number }> = ({ layer, t, sceneSeconds, index }) => {
  const drawn = useVisualStyle();
  const lw = lineWeight(drawn);
  const fw = Math.min(1.25, Math.max(0.75, lw)); // a face keeps its lines in every style
  const build = BODIES[drawn.body ?? 'natural'] ?? BODIES.natural!;
  const face = drawn.face ?? 'dots';
  const life = lifecycle(t, sceneSeconds, layer);
  if (!life.visible) return null;
  const look = combine(enter(layer.effect ?? 'rise', life.p, 0, index), idle('none', life.since, index), exit(layer.exit, life.exitP));
  const since = Math.max(0, life.since);

  // Current action (the last one that has started), with a short blend from the previous.
  const actions = [...(layer.actions ?? [{ at: 0, action: 'idle' }])].sort((a, b) => a.at - b.at);
  let cur = actions[0];
  let prev: typeof cur | undefined;
  for (const a of actions) {
    if (since >= a.at) {
      prev = cur === a ? prev : cur;
      cur = a;
    }
  }
  const u = Math.max(0, since - cur.at);
  // Moves settle with a little overshoot (follow-through) instead of sliding linearly.
  const blend = prev ? backOut(Math.min(1, u / 0.32)) : 1;
  const expr = EXPRESSIONS[cur.expression ?? layer.expression ?? 'neutral'] ?? {};
  const target: Pose = { ...REST, ...expr, ...act(cur.action, u) };
  const before: Pose = prev ? { ...REST, ...expr, ...act(prev.action, since - prev.at) } : target;
  const pose = Object.fromEntries(
    (Object.keys(REST) as Array<keyof Pose>).map((k) => [k, before[k] + (target[k] - before[k]) * blend]),
  ) as Pose;
  // Travel carries over between actions so walking doesn't snap back.
  let travel = 0;
  for (const a of actions) {
    if (a.at > since) break;
    const end = actions.find((b) => b.at > a.at)?.at ?? since;
    const dur = Math.min(since, end) - a.at;
    if (a.action === 'walk' || a.action === 'run') travel += (act(a.action, dur).x ?? 0);
  }
  if (cur.action === 'hug') travel += 66 * Math.min(1, u / 0.35); // step in close
  pose.x = travel * (layer.facing === 'left' ? -1 : 1);

  // Alive between moves: breathing, a slow weight shift, and the head lagging the body.
  pose.scaleY *= 1 + 0.014 * Math.sin(since * 2.3 + index);
  pose.lean += 1.2 * Math.sin(since * 0.9 + index * 1.7);
  pose.armL += 2.5 * Math.sin(since * 2.3 + index);
  pose.armR -= 2.5 * Math.sin(since * 2.3 + index + 0.6);
  pose.head += -0.35 * pose.lean + 1.5 * Math.sin(since * 1.1 + index);
  // Anticipation: a quick crouch as each new move starts, so actions read with energy.
  if (prev && u < 0.2) pose.scaleY *= 1 - 0.07 * Math.sin(Math.PI * (u / 0.2));

  // Lip sync: the mouth follows the narrator's voice, with a small head and hand beat on
  // the louder syllables, so the character is really the one speaking.
  if (layer.voice && layer.voice.length) {
    const f = Math.max(0, Math.min(layer.voice.length - 1, Math.floor(t * 30)));
    const v = layer.voice[f] ?? 0;
    const near = ((layer.voice[f - 2] ?? 0) + (layer.voice[f + 2] ?? 0)) / 2;
    pose.mouth = Math.max(pose.mouth * 0.25, 0.12 + 0.8 * v);
    if (v < 0.05 && near < 0.05) pose.mouth = Math.min(pose.mouth, expr.mouth ?? 0);
    pose.head += 2.5 * v * Math.sin(t * 7);
    pose.nod += 3 * v;
    pose.armR += -10 * near;
    pose.foreR += -18 * near;
  }

  // Blinks: every ~3.2s, unless eyes are already shut.
  const blinkPhase = (since + index * 0.7) % 3.2;
  const blink = blinkPhase < 0.12 ? Math.abs(blinkPhase - 0.06) / 0.06 : 1;
  const eyes = pose.eyes * blink;
  // Eyes glance around now and then instead of staring straight ahead.
  const glance = Math.sin(since * 0.7 + index * 2.1);
  const gaze = Math.abs(glance) > 0.8 ? Math.sign(glance) * 5 : 0;

  const skin = layer.skin ?? '#f1c27d';
  const hair = layer.hair_color ?? '#2b1d14';
  const top = layer.top_color ?? '#3d5afe';
  const bottom = layer.bottom_color ?? '#263238';
  const ink = layer.line_color ?? '#1b1b1b';
  const style = layer.hair ?? 'short';
  const outfit = layer.outfit ?? 'tee';
  const flip = layer.facing === 'left' ? -1 : 1;
  const scale = layer.h / 820;
  const hand = <circle r={15} fill={skin} stroke={ink} strokeWidth={4 * lw} />;
  const held = layer.prop && layer.prop !== 'none'
    ? (angle: number) => (
        <g>
          {/* the object stays upright whatever the arm is doing */}
          <g transform={`rotate(${-angle})`}>{propShape(layer.prop as string, ink, layer.accent ?? '#ffd43b', since, lw)}</g>
          {hand}
        </g>
      )
    : hand;
  const shoe = <ellipse cx={10 * flip} cy={4} rx={26} ry={13} fill={ink} />;
  const mouthOpen = Math.max(0, pose.mouth);
  const smileCurve = pose.smile * 16;

  return (
    <div style={{ position: 'absolute', left: layer.x + pose.x, top: layer.y, width: layer.w, height: layer.h, ...toStyle(look) }}>
      <svg width={layer.w} height={layer.h} viewBox={`${-layer.w / 2 / scale} 0 ${layer.w / scale} 820`} style={{ overflow: 'visible' }}>
        {layer.shadow !== false && <ellipse cx={0} cy={800} rx={110 - Math.min(60, -pose.bob * 0.3)} ry={16} fill="rgba(0,0,0,0.25)" />}
        <g transform={`translate(0 ${pose.bob}) scale(${flip} ${pose.scaleY}) rotate(${pose.lean} 0 560)`} style={{ transformOrigin: '0px 800px' }}>
          {/* legs */}
          {limb(-26, 520, pose.legL, Math.max(0, -pose.legL) * 0.6, 128, 40 * build.girth, bottom, shoe, ink, lw)}
          {limb(26, 520, pose.legR, Math.max(0, -pose.legR) * 0.6, 128, 40 * build.girth, bottom, shoe, ink, lw)}
          {/* back arm */}
          {limb(-58, 330, pose.armL, pose.foreL, 104, 32 * build.girth, top, hand, ink, lw)}
          {/* torso, by build and outfit */}
          <g transform={`scale(${(layer.build === 'broad' ? 1.18 : layer.build === 'slim' ? 0.86 : 1) * (0.35 + 0.65 * build.girth)} 1)`}>
            {outfit === 'hoodie' && <path d="M-46 300 Q0 250 46 300 Q0 330 -46 300Z" fill={top} stroke={ink} strokeWidth={5 * lw} />}
            {outfit === 'dress' ? (
              <path d="M-62 320 Q-70 420 -58 470 L-96 640 L96 640 L58 470 Q70 420 62 320 Q0 292 -62 320Z" fill={top} stroke={ink} strokeWidth={6 * lw} />
            ) : (
              <path d="M-70 320 Q-78 470 -60 540 L60 540 Q78 470 70 320 Q0 290 -70 320Z" fill={top} stroke={ink} strokeWidth={6 * lw} />
            )}
            <path d="M-70 320 Q-78 470 -60 540 L-28 540 Q-44 470 -36 312 Q-56 314 -70 320Z" fill="rgba(0,0,0,0.12)" />
            {outfit === 'hoodie' && <path d="M-40 450 h80 v50 h-80z" fill="none" stroke={ink} strokeWidth={4 * lw} opacity={0.5} />}
            {outfit === 'suit' && (
              <g>
                <path d="M-30 304 L0 380 L30 304 L18 300 L0 340 L-18 300Z" fill="#fff" />
                <path d="M0 340 L-12 360 L0 450 L12 360Z" fill={layer.accent ?? '#c92a2a'} stroke={ink} strokeWidth={3 * lw} />
                <path d="M-30 304 L-6 400 M30 304 L6 400" stroke={ink} strokeWidth={5 * lw} />
              </g>
            )}
            {outfit === 'apron' && <path d="M-46 360 h92 v170 h-92z M-46 360 L-60 320 M46 360 L60 320" fill="#f8f9fa" stroke={ink} strokeWidth={5 * lw} />}
            {outfit === 'jacket' && <path d="M-6 300 V540 M-70 330 L-20 420 M70 330 L20 420" stroke={ink} strokeWidth={5 * lw} fill="none" />}
            {outfit === 'stripes' && [0, 1, 2, 3].map((k) => <rect key={k} x={-70} y={350 + k * 46} width={140} height={14} fill="#fff" opacity={0.6} />)}
          </g>
          {layer.accessory === 'scarf' && <path d="M-50 318 Q0 350 50 318 L46 300 Q0 324 -46 300Z" fill={layer.accent ?? '#e53935'} />}
          {/* neck + head */}
          <rect x={-16} y={284} width={32} height={38} fill={skin} />
          <rect x={-16} y={284} width={32} height={14} fill="rgba(0,0,0,0.12)" />
          <g transform={`translate(0 ${292 - 78 * build.head + pose.nod}) rotate(${pose.head}) scale(${build.head})`}>
            {style === 'long' || style === 'bob' || style === 'afro' ? hairShape(style, hair) : null}
            <ellipse cx={0} cy={0} rx={66} ry={78} fill={skin} />
            <clipPath id={`face${index}`}><ellipse cx={0} cy={0} rx={66} ry={78} /></clipPath>
            <g clipPath={`url(#face${index})`}>
              <ellipse cx={-74} cy={6} rx={70} ry={86} fill="rgba(0,0,0,0.09)" />
            </g>
            <ellipse cx={0} cy={0} rx={66} ry={78} fill="none" stroke={ink} strokeWidth={6 * lw} />
            <ellipse cx={-66} cy={8} rx={10} ry={16} fill={skin} />
            {style !== 'long' && style !== 'bob' && style !== 'afro' && hairShape(style, hair)}
            {style === 'afro' ? <path d="M-62 -24 Q-60 -90 0 -92 Q60 -90 62 -24 Q30 -50 0 -52 Q-30 -50 -62 -24Z" fill={hair} /> : null}
            {style === 'long' || style === 'bob' ? <path d="M-60 -30 Q-50 -80 0 -82 Q50 -80 60 -30 Q20 -56 -60 -30Z" fill={hair} /> : null}
            {/* brows */}
            <path d={`M10 ${-34 - pose.brow * 8} l30 ${-pose.brow * 3 + (pose.brow < 0 ? 6 : 0)}`} stroke={ink} strokeWidth={6 * fw} strokeLinecap="round" />
            <path d={`M-40 ${-34 - pose.brow * 8 + (pose.brow < 0 ? 6 : 0)} l30 ${pose.brow * 3 - (pose.brow < 0 ? 6 : 0)}`} stroke={ink} strokeWidth={6 * fw} strokeLinecap="round" />
            {/* eyes */}
            {eyes < 0.25 ? (
              <>
                <path d="M-36 -8 q10 6 20 0" stroke={ink} strokeWidth={5 * fw} fill="none" strokeLinecap="round" />
                <path d="M16 -8 q10 6 20 0" stroke={ink} strokeWidth={5 * fw} fill="none" strokeLinecap="round" />
              </>
            ) : (
              <>
                {face === 'big' && [-26, 26].map((ex) => <ellipse key={ex} cx={ex} cy={-8} rx={19} ry={23 * eyes} fill="#fff" stroke={ink} strokeWidth={3} />)}
                <ellipse cx={-26 + gaze} cy={-8} rx={face === 'simple' ? 6.5 : 9} ry={(face === 'simple' ? 7.5 : 12) * eyes} fill={ink} />
                <ellipse cx={26 + gaze} cy={-8} rx={face === 'simple' ? 6.5 : 9} ry={(face === 'simple' ? 7.5 : 12) * eyes} fill={ink} />
                {eyes > 0.6 && face !== 'simple' && (
                  <>
                    <circle cx={-23 + gaze} cy={-13} r={3.4} fill="#fff" />
                    <circle cx={29 + gaze} cy={-13} r={3.4} fill="#fff" />
                  </>
                )}
              </>
            )}
            {layer.accessory === 'glasses' && (
              <g stroke={ink} strokeWidth={4 * fw} fill="none">
                <circle cx={-26} cy={-8} r={20} />
                <circle cx={26} cy={-8} r={20} />
                <path d="M-6 -8 h12" />
              </g>
            )}
            {(layer.blush ?? true) && <><ellipse cx={-40} cy={18} rx={12} ry={7} fill="#ff8a80" opacity={0.45} /><ellipse cx={40} cy={18} rx={12} ry={7} fill="#ff8a80" opacity={0.45} /></>}
            {/* mouth */}
            {mouthOpen > 0.08 ? (
              <ellipse cx={0} cy={36} rx={14 + 6 * pose.smile} ry={4 + 16 * mouthOpen} fill="#5d1a1a" />
            ) : (
              <path d={`M-18 ${34 - smileCurve * 0.3} Q0 ${34 + smileCurve} 18 ${34 - smileCurve * 0.3}`} stroke={ink} strokeWidth={5 * fw} fill="none" strokeLinecap="round" />
            )}
            {layer.accessory === 'headphones' && (
              <g>
                <path d="M-70 0 Q-72 -100 0 -102 Q72 -100 70 0" stroke={ink} strokeWidth={10 * fw} fill="none" />
                <rect x={-84} y={-14} width={24} height={44} rx={10} fill={layer.accent ?? '#e53935'} />
                <rect x={60} y={-14} width={24} height={44} rx={10} fill={layer.accent ?? '#e53935'} />
              </g>
            )}
            {cur.action === 'cry' && <path d={`M-28 ${6 + (u * 120) % 60} q-4 10 0 14 q4 -4 0 -14`} fill="#4fc3f7" />}
          </g>
          {/* front arm */}
          {limb(58, 330, pose.armR, pose.foreR, 104, 32 * build.girth, top, held, ink, lw)}
        </g>
      </svg>
    </div>
  );
};

export const CHARACTER_PROPS = ['none', 'phone', 'mug', 'pan', 'laptop', 'book', 'sign', 'flower', 'microphone'];
export const CHARACTER_ACTIONS = ['idle', 'talk', 'wave', 'walk', 'run', 'jump', 'nod', 'shake-head', 'shrug', 'point', 'laugh', 'shock', 'think', 'cry', 'dance', 'type', 'sigh', 'facepalm', 'clap', 'handshake', 'high-five', 'hug', 'cheer', 'sleep', 'drink'];
export const CHARACTER_HAIR = HAIR;
export const CHARACTER_EXPRESSIONS = Object.keys(EXPRESSIONS);

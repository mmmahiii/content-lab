/**
 * From choreography to bones: which action is on, how one move flows into the next, where the
 * person has walked to, and where every joint ends up. Shared by the drawing (Actor.tsx) and by
 * anything that has to meet a hand (objects, the camera).
 */
import type { CharacterLayer } from '../schema';
import { bonesAlive, type Alive } from './alive';
import { MOUNTS } from './mounts';
import { ACTIONS, AFTER, between, FLAT_OUT, framed, getsOff, IN_BED, ON_FEET, PACE, REST, settled, type Frame, type HandShape, type Posture } from './poses';
import { angleOf, clamp, joint, lerp, settle, smooth, turn, type Pt } from './rig';
import { SKILLS } from './skills';

export type Act = NonNullable<CharacterLayer['actions']>[number];

/** Actions whose hand goes out to a thing in the scene. */
/** Doing these, the voice we hear is theirs. */
export const SAYING = new Set(['talk', 'shout', 'whisper', 'speak', 'sing']);
export const REACHING = new Set(['reach', 'pick-up', 'take', 'peel', 'press', 'open', 'point', 'put-down', 'give', 'knock', 'pet']);
const CUT_IN = 0.3; // a scene opens with its first move already under way

export interface Moment {
  cur: Act;
  prev?: Act;
  /** Seconds into the current action, and how long it runs. */
  u: number;
  dur: number;
  /** Seconds into the previous action when this one took over. */
  before: number;
  beforeDur: number;
  /** px moved along the ground so far. */
  moved: number;
  flip: number;
  walking: boolean;
  /** px off the ground: on a ladder, on a table. */
  up: number;
  posture: Posture;
  prevPosture: Posture;
}

export function sorted(layer: CharacterLayer): Act[] {
  const list = [...(layer.actions?.length ? layer.actions : [{ at: 0, action: 'idle' }])].sort((a, b) => a.at - b.at);
  return list;
}

/** What nobody does flat on their back. */
const SITS_UP = new Set(['sit', 'shock', 'shout', 'wave', 'look-around', 'look-back', 'eat', 'drink', 'stretch', 'clap', 'shrug', 'facepalm', 'scratch-head', 'point', 'crossed-arms']);
/** Under the car they go on lying there, spanner and all. */
export const worksLying = (layer: CharacterLayer, a: Act): boolean => !!layer.perch?.under && !PACE[a.action] && !SITS_UP.has(a.action) && a.action in SKILLS;
/** Sitting down lasts until something gets them on their feet; so does being in bed. */
function postureOf(layer: CharacterLayer, a: Act, was: Posture | undefined): Posture {
  if (was === 'lie' && (a.still || worksLying(layer, a))) return 'lie';
  if (was === 'ride' && layer.perch?.mount && !getsOff(a.action)) return 'ride';
  if (ON_FEET.has(a.action)) return 'stand';
  if (a.action === 'ride' || was === 'ride') return layer.perch?.mount ? 'ride' : 'stand';
  if (layer.perch?.bed && was !== 'stand') return a.action === 'sleep' || a.action === 'lie' ? 'lie' : 'bed';
  if (layer.perch?.ground && (was === 'lie' || a.action === 'lie' || a.action === 'sleep')) return SITS_UP.has(a.action) ? 'sit' : 'lie';
  if (a.action === 'sit' || was === 'sit') return 'sit';
  return 'stand';
}

const sizeOf = (layer: CharacterLayer) => layer.h / 820;
/** Figure units a second over the ground doing this; nothing if it is done on the spot. */
export const paceOf = (layer: CharacterLayer, action: string): number | undefined => (action === 'ride' ? MOUNTS[layer.perch?.mount ?? '']?.pace : PACE[action]);

/** Where a walk to `to` (frame px, the feet) ends, seen from `from`. */
function stroll(layer: CharacterLayer, a: Act, scale: number, from: number, dur: number, way: number): { dist: number; dir: number; pace: number; time: number } | null {
  const pace = paceOf(layer, a.action);
  if (!pace || a.still) return null;
  // Nobody wanders out of the picture by accident: without a mark to walk to, they stop in frame.
  const to = a.to ?? clamp(from + way * pace * scale * dur, Math.min(from, 150), Math.max(from, 930));
  const dist = Math.abs(to - from);
  if (a.to === undefined && dist < pace * scale * dur * 0.98 && dist > pace * scale * dur * 0.55) {
    return { dist, dir: way, pace: dist / dur, time: dur }; // a shorter way: stroll it
  }
  // Hurry rather than be cut off half way there.
  const quick = Math.max(pace * scale, dist / Math.max(0.3, dur * 0.94));
  return { dist, dir: Math.sign(to - from) || way, pace: quick, time: dist / quick };
}

export function momentOf(layer: CharacterLayer, since: number, sceneSeconds: number): Moment {
  const list = sorted(layer);
  const scale = sizeOf(layer);
  const home = layer.x + layer.w / 2;
  let flip = layer.facing === 'left' ? -1 : 1;
  let moved = 0;
  let high = 0; // how far up the last move left them
  let trip: { start: number; from: number; dist: number; dir: number; pace: number; time: number } | undefined;
  let out: Moment | undefined;
  for (let i = 0; i < list.length; i++) {
    const a = list[i]!;
    if (i > 0 && a.at > since) break;
    const start = i === 0 ? Math.min(a.at, 0) : a.at;
    const end = list[i + 1]?.at ?? Math.max(sceneSeconds, start + 0.5);
    const dur = Math.max(0.05, end - start);
    const u = clamp(since, start, end) - start;
    const posture = postureOf(layer, a, out?.posture);
    if (a.facing) flip = a.facing === 'left' ? -1 : 1;
    if (posture === 'lie') flip = layer.facing === 'left' ? -1 : 1; // the pillow decides
    const back = a.action === 'back-away';
    const riding = posture === 'ride' && !layer.perch?.lead;
    // Waving from the bike doesn't stop it: the journey lasts until they get off.
    const off = a.action === 'ride' ? list.findIndex((b, n) => n > i && (b.action === 'ride' || getsOff(b.action))) : -1;
    const long = a.action === 'ride' ? Math.max(0.05, (off < 0 ? Math.max(sceneSeconds, start + 0.5) : list[off]!.at) - start) : dur;
    const way = layer.perch?.lead && a.action === 'ride' ? null : stroll(layer, a, scale, home + moved, long, back ? -flip : flip);
    if (a.action === 'ride') trip = way ? { start, from: moved, ...way } : undefined;
    else if (!riding) trip = undefined;
    let walking = !!a.still && a.action !== 'ride';
    if (way) {
      flip = back ? -way.dir : way.dir;
      walking = u < way.time;
      moved += way.dir * Math.min(way.dist, way.pace * u);
    }
    if (trip && a.action !== 'ride') {
      moved = trip.from + trip.dir * Math.min(trip.dist, trip.pace * (start + u - trip.start));
      flip = trip.dir;
      walking = start + u - trip.start < trip.time;
    }
    let up = 0;
    if (a.rise) {
      // Hand over hand up it, then a step across onto the top.
      const time = Math.min(dur * 0.9, Math.max(0.5, a.rise / (420 * scale)));
      up = a.rise * clamp(u / time, 0, 1);
      walking = u < time;
      if (a.shift) moved += a.shift * smooth((u / time - 0.7) / 0.3);
    } else if (high > 0) {
      const down = way || ['jump', 'fall', 'slip', 'trip'].includes(a.action);
      up = down ? high * (1 - clamp(u / 0.34, 0, 1) ** 2) : high;
    }
    high = up;
    const last = out;
    out = { up, posture, prevPosture: last?.posture ?? 'stand', cur: a, prev: last?.cur, u, dur, before: last?.u ?? 0, beforeDur: last?.dur ?? 0, moved, flip, walking };
    if (a.action === 'hug') out.moved += flip * 26 * scale * smooth(u / 0.35);
    if (a.action === 'kiss') out.moved += flip * 22 * scale * smooth(u / 0.4) * (1 - smooth((u - 1.05) / 0.4));
  }
  const lead = layer.perch?.lead;
  if (lead && out!.posture === 'ride') {
    // Along for the ride.
    const late = Math.max(0, layer.delay ?? 0) - Math.max(0, lead.delay ?? 0);
    const now = momentOf(lead, Math.max(0, since + late), sceneSeconds);
    const then = momentOf(lead, Math.max(0, (list.find((a) => a.action === 'ride')?.at ?? 0) + late), sceneSeconds);
    out!.moved += now.moved - then.moved;
    out!.flip = now.flip;
    out!.walking = now.walking;
  }
  if (layer.carried) {
    const [x, y] = layer.carried(since + Math.max(0, layer.delay ?? 0));
    out!.moved = x;
    out!.up = -y;
    out!.walking = false;
  }
  return out!;
}

/** The pose of one action, standing still once a walk has arrived. */
function poseOf(layer: CharacterLayer, a: Act, u: number, dur: number, going: boolean, how: Posture, high: number): Frame {
  // 'flail' is what somebody else's grip does to you (Explain.tsx): nobody is asked to do it.
  const known = ACTIONS.includes(a.action) || a.action === 'flail' ? a.action : 'idle';
  const done = (PACE[known] || a.rise) && !going;
  const action = done ? AFTER[known] ?? 'idle' : known;
  const f = framed(action, a.expression ?? layer.expression, done && known === 'crawl' ? 0.253 : u, dur);
  f.x = 0;
  const busy = !['ride', 'idle', 'nod', 'shake-head', 'look-around', 'look-up', 'look-down', 'look-back', 'laugh', 'sleep', 'talk', 'shout'].includes(action);
  return settled(f, how, high, layer.perch?.mount ? { kind: layer.perch.mount, k: layer.perch.size ?? 1, u, going: going && !!paceOf(layer, 'ride'), busy } : undefined, layer.perch?.ground);
}

export interface Aim {
  /** Where the front hand has to go, in figure units, and how firmly (0..1). */
  to: Pt;
  k: number;
  /** The other hand, for things that take two. */
  left?: Pt;
  /** The other hand's own errand (pressing, writing) while the front one holds on, and how firmly. */
  free?: Pt;
  kf?: number;
  /** The shape of the front hand while it is there. */
  hand?: HandShape;
  /** What the other hand does with `left`: hold on, or lie flat. */
  leftHand?: HandShape;
  /** Exactly there, wherever the chest is leaning (0..1). */
  fix?: number;
  /** The front hand is full: the gesture is made with the other one. */
  swap?: boolean;
  /** What the eyes are on, and how firmly. */
  look?: Pt;
  lk?: number;
}

export function frameAt(layer: CharacterLayer, since: number, sceneSeconds: number, index: number, aim?: Aim, holding?: boolean): Frame & { moment: Moment } {
  const at = (t: number): Frame => {
    const m = momentOf(layer, t, sceneSeconds);
    const first = !m.prev;
    const high = layer.perch?.seat ?? (layer.perch?.ground ? 40 : 0);
    const now = poseOf(layer, m.cur, m.u + (first ? CUT_IN : 0), m.dur, m.walking || m.u < 0.02, m.posture, high || 140);
    if (m.prev === undefined) return now;
    const k = settle(m.u, m.cur.action === 'shock' || m.cur.action === 'jump' ? 1.9 : 1.15);
    if (m.u > 0.75) return now;
    const list = sorted(layer);
    const second = list.indexOf(m.prev) === 0;
    const was = poseOf(layer, m.prev, m.before + m.u + (second ? CUT_IN : 0), m.beforeDur, PACE[m.prev.action] !== undefined || !!m.prev.rise, m.prevPosture, high || 140);
    const f = between(was, now, k);
    // Anticipation: a small dip the other way before the move goes.
    f.drop += 11 * Math.sin(clamp(m.u / 0.2, 0, 1) * Math.PI);
    f.lid = Math.max(f.lid, 0.9 * Math.sin(clamp(m.u / 0.16, 0, 1) * Math.PI)); // we blink as we turn to something
    return f;
  };
  // The body leads, the head follows, the hands arrive last: nothing starts on the same frame.
  const body = at(since);
  const head = at(Math.max(0, since - 0.045));
  const arms = at(Math.max(0, since - 0.07));
  const f: Frame & { moment: Moment } = { ...body, moment: momentOf(layer, since, sceneSeconds) };
  for (const k of ['tilt', 'yaw', 'pitch', 'neck'] as const) f[k] = head[k];
  for (const k of ['hLx', 'hLy', 'hRx', 'hRy', 'wL', 'wR', 'oL', 'oR', 'kL', 'kR'] as const) f[k] = arms[k];

  // Alive between moves: breath, weight, and eyes that settle on things.
  const b = Math.sin(since * 2.2 + index);
  f.curl += 1.8 * b;
  f.shL += 1.6 * b;
  f.shR += 1.6 * b;
  f.lean += 2.2 * Math.sin(since * 0.83 + index * 1.7);
  f.tilt += 1.2 * Math.sin(since * 1.07 + index);
  const blink = (since + 1.3 + index * 0.77) % 3.1;
  const twice = Math.floor((since + 1.3 + index * 0.77) / 3.1) % 3 === 1;
  const shut = (x: number) => (x > 0 && x < 0.15 ? Math.sin((x / 0.15) * Math.PI) : 0);
  f.lid = Math.max(f.lid, shut(blink), twice ? shut(blink - 0.24) : 0);
  // Little saccades: the eyes jump and hold, they never drift.
  const n = Math.floor((since + index * 1.3) / 0.85);
  const dart = [0, 0.18, -0.12, 0, 0.1, -0.2][((n * 7) % 6 + 6) % 6]!;
  f.gx = clamp(f.gx + dart, -1, 1);

  if (f.moment.cur.target === 'camera') {
    // To us: the face square on and the eyes on the lens, whatever the hands are doing.
    const k = smooth(f.moment.u / 0.3);
    f.yaw = lerp(f.yaw, 0.12 * Math.sin(since * 1.3), k);
    f.pitch = lerp(f.pitch, 0, k);
    f.gx = lerp(f.gx, 0.14 * dart - 0.1 * Math.sin(since * 1.3), k);
    f.gy = lerp(f.gy, 0, k);
  }

  // Whoever is talking says the narrator's words; for everybody else it is a voice over the picture.
  if (layer.voice?.length && (SAYING.has(f.moment.cur.action) || (layer.speaks && f.moment.cur.action !== 'sleep'))) {
    const i = clamp(Math.floor(since * 30), 0, layer.voice.length - 1);
    const v = layer.voice[i] ?? 0;
    const near = Math.max(layer.voice[i - 2] ?? 0, layer.voice[i + 2] ?? 0, v);
    const sound = Math.sin(Math.floor(since * 7.5) * 12.9898) * 43758.5453;
    const r = sound - Math.floor(sound);
    if (near > 0.05) {
      f.open = clamp(0.1 + 0.75 * v, 0, 0.9);
      f.round = lerp(0.15, 0.95, r);
      f.pitch += -0.12 * v;
      f.tilt += 2.4 * v * Math.sin(since * 6);
      f.brow += 0.35 * Math.max(0, v - 0.45);
      if (f.moment.cur.expression !== 'asleep') f.lid = Math.min(f.lid, 0.6); // sleep-talking is done with the eyes shut
    } else if (SAYING.has(f.moment.cur.action)) f.open = Math.min(f.open, 0.05);
  }
  if (aim?.swap) {
    const q = clamp(aim.k / 0.9, 0, 1);
    const was = { ...f };
    f.hLx = lerp(was.hLx, -was.hRx, q);
    f.hLy = lerp(was.hLy, was.hRy, q);
    f.oL = -was.oR;
    f.kL = was.kR * q;
    f.wL = -was.wR * q;
    f.eL = was.eR;
    f.shL = was.shR;
    f.handL = was.handR;
    f.front = true;
  }
  if (aim) {
    // The hand goes to the thing itself, wherever it is, and the body leans to help.
    const far = clamp((Math.hypot(aim.to[0] - 60, aim.to[1] - 345) - 190) / 120, 0, 1);
    f.lean += aim.k * far * clamp(aim.to[0] - 60, -90, 90) * 0.7;
    f.drop += aim.k * clamp((aim.to[1] - 590) * 0.55, 0, 150);
    // Hands are counted from the chest, and the chest has moved.
    const bent: Pt = aim.fix ? [aim.fix * (f.hip * 0.35 + f.lean), aim.fix * (f.drop + f.curl)] : [0, 0];
    if (layer.being) {
      // Its shoulders are not where a person's are: the skeleton sends the hand there itself.
      f.toR = [aim.to[0], aim.to[1], aim.k];
      if (aim.left) f.toL = [aim.left[0], aim.left[1], aim.k];
      else if (aim.free) f.toL = [aim.free[0], aim.free[1], aim.kf ?? 0];
    } else {
      f.hRx = lerp(f.hRx, aim.to[0] - bent[0], aim.k);
      f.hRy = lerp(f.hRy, aim.to[1] - bent[1], aim.k);
    }
    if (aim.left) {
      if (!layer.being) {
        f.hLx = lerp(f.hLx, aim.left[0] - bent[0], aim.k);
        f.hLy = lerp(f.hLy, aim.left[1] - bent[1], aim.k);
      }
      f.front = f.front || aim.k > 0.5;
      if (aim.k > 0.5) f.handL = aim.leftHand ?? 'grip';
    }
    if (aim.free) {
      if (!layer.being) {
        f.hLx = lerp(f.hLx, aim.free[0], aim.kf ?? 0);
        f.hLy = lerp(f.hLy, aim.free[1], aim.kf ?? 0);
      }
      f.front = f.front || (aim.kf ?? 0) > 0.3;
      f.lean += (aim.kf ?? 0) * clamp(aim.free[0] - 40, 0, 90) * 0.5;
    }
    const look = aim.look ?? aim.to;
    const lk = aim.lk ?? aim.k;
    f.gx = lerp(f.gx, clamp((look[0] - 20) / 160, -1, 1), lk);
    f.gy = lerp(f.gy, clamp((look[1] - 240) / 220, -1, 1), lk);
    f.yaw = lerp(f.yaw, clamp((look[0] - 10) / 260, -0.9, 0.9), lk * 0.6);
    f.pitch = lerp(f.pitch, clamp((look[1] - 300) / 420, -0.8, 0.8), lk * 0.8);
  }
  if (aim?.hand && aim.k > 0.4) f.handR = aim.hand;
  if (holding) f.handR = 'grip';
  if (layer.being && layer.limbs && layer.limbs !== 'all' && f.moment.walking) {
    // Nothing to walk on: it gets there in hops.
    const hop = Math.abs(Math.sin(f.moment.u * 8.4));
    f.air += 46 * hop;
    f.squash += 0.1 * hop - 0.07;
    f.tilt += 5 * Math.sin(f.moment.u * 8.4);
  }
  return f;
}

// ---- the skeleton ------------------------------------------------------------------------

export interface Shape {
  head: number; // head size
  girth: number; // thickness of body and limbs
  shoulder: number;
  belly: number;
  /** Overall height against a grown-up. */
  tall: number;
  /** Not a person but a living thing: its drawing is the body. */
  being?: Alive;
}

export interface Bones {
  pelvis: Pt; chest: Pt;
  sL: Pt; sR: Pt; eL: Pt; eR: Pt; pL: Pt; pR: Pt;
  hipL: Pt; hipR: Pt; kL: Pt; kR: Pt; aL: Pt; aR: Pt;
  neck: Pt; head: Pt; tilt: number;
  side: number;
}

const UPPER = 100;
const FORE = 104;
const THIGH = 124;
const SHIN = 118;

/** The elbow that looks natural: out to the side from the front, behind the body from the side. */
function arm(s: Pt, to: Pt, side: -1 | 1, turned: number, want: number): { j: Pt; end: Pt } {
  const a = joint(s, to, UPPER, FORE, 1);
  const b = joint(s, to, UPPER, FORE, -1);
  const score = (q: Pt) => (q[0] - s[0]) * side * (1 - turned) * 1.2 - (q[0] - s[0]) * turned * 1.1 + (q[1] - s[1]) * 0.8 * want;
  return score(a.j) >= score(b.j) ? a : b;
}

export function bonesOf(f: Frame, m: Shape): Bones {
  if (m.being) return bonesAlive(f, m, m.being);
  const t = clamp(f.turned, 0, 1);
  const pelvis: Pt = [f.hip, 534 + f.drop];
  const chest: Pt = [f.hip * 0.35 + f.lean, 345 + f.drop + f.curl];
  const sw = 58 * m.shoulder * (1 - 0.42 * t);
  const hw = 30 * (0.55 + 0.45 * m.girth) * (1 - 0.35 * t);
  // Hips and shoulders lean against each other when the weight is on one leg.
  const sway = f.hip * 0.28;
  const sL: Pt = [chest[0] - sw, chest[1] - f.shL + sway];
  const sR: Pt = [chest[0] + sw, chest[1] - f.shR - sway];
  const move = (x: number, y: number): Pt => [x + chest[0], y + chest[1] - 345];
  const l = arm(sL, move(f.hLx, f.hLy), -1, t, f.eL);
  const r = arm(sR, move(f.hRx, f.hRy), 1, t, f.eR);
  const hipL: Pt = [pelvis[0] - hw, pelvis[1] - f.hip * 0.12];
  const hipR: Pt = [pelvis[0] + hw, pelvis[1] + f.hip * 0.12];
  const front = t < 0.5;
  const legL = joint(hipL, [f.fLx, 776 + f.fLy], THIGH, SHIN, front ? 1 : -1);
  const legR = joint(hipR, [f.fRx, 776 + f.fRy], THIGH, SHIN, -1);
  const neck: Pt = [chest[0] + 5 * t + f.neck * 0.4, chest[1] - 20 - (f.shL + f.shR) * 0.12];
  const up = turn([neck[0] + f.neck + 6 * t + f.lean * 0.12, neck[1] - 30 - 80 * m.head], neck, f.tilt * 0.8 + f.lean * 0.1);
  return {
    pelvis, chest, sL, sR, eL: l.j, pL: l.end, eR: r.j, pR: r.end, hipL, hipR,
    kL: legL.j, aL: legL.end, kR: legR.j, aR: legR.end, neck, head: up, tilt: f.tilt + f.lean * 0.08, side: t,
  };
}

/** The front palm: where a held thing sits, and the angle of the hand. */
export function palmOf(b: Bones, f: Frame): { at: Pt; angle: number } {
  const dir = angleOf(b.eR, b.pR);
  const wrist: Pt = [b.pR[0] - Math.cos((dir * Math.PI) / 180) * 21, b.pR[1] - Math.sin((dir * Math.PI) / 180) * 21];
  const loose = dir - 90 + f.wR;
  const angle = loose + ((((f.oR - loose) % 360) + 540) % 360 - 180) * f.kR;
  return { at: turn([wrist[0], wrist[1] + 20], wrist, angle), angle };
}

/** A point in the figure's own units, in frame px. */
export function onScreen(layer: CharacterLayer, f: Frame & { moment: Moment }, p: Pt, tall = 1): Pt {
  const k = sizeOf(layer) * tall;
  const spun = turn([p[0], p[1] - f.air], [0, 520 - f.air], f.spin);
  return [layer.x + layer.w / 2 + f.moment.moved + spun[0] * k * f.moment.flip, layer.y + 800 * sizeOf(layer) - f.moment.up + (spun[1] - 800) * k];
}

/** The other way round: a point in the frame, in the figure's units. */
export function inFigure(layer: CharacterLayer, m: Moment, p: Pt, tall = 1): Pt {
  const k = sizeOf(layer) * tall;
  const at: Pt = [((p[0] - layer.x - layer.w / 2 - m.moved) / k) * m.flip, (p[1] - layer.y - 800 * sizeOf(layer) + m.up) / k + 800];
  if (m.posture !== 'lie') return at;
  // Lying down, up is along the floor.
  const air = layer.perch?.ground ? FLAT_OUT : IN_BED;
  const back = turn(at, [0, 520 - air], 90);
  return [back[0], back[1] + air];
}

export { REST };

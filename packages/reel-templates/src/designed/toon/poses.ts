/**
 * How the drawn cast acts. A pose is a set of numbers (where the hips, chest, hands, feet and
 * head are, and what the face is doing); an action is a pose that changes with time. Hands and
 * feet are placed at points and the limbs work out their own bends, so a hand really lands on
 * a chin, a desk or an object.
 *
 * Figure units: 820 tall, feet on y 800, facing +x. Hand points are given for a body standing
 * at rest and travel with the chest.
 */
import { mounted, MOUNTS } from './mounts';
import { clamp, lerp, settle, smooth } from './rig';
import { SKILLS } from './skills';

export interface Pose {
  x: number; // the whole body along the ground
  air: number; // the whole body off the ground
  drop: number; // hips down (crouch, sit)
  hip: number; // hips to the side (weight on one leg)
  lean: number; // chest forward (+) or back (-), in px
  curl: number; // chest down towards the hips: a slump (+) or a stretch (-)
  turned: number; // 0 facing us .. 1 side on
  shL: number; // shoulders raised
  shR: number;
  hLx: number; hLy: number; // hands
  hRx: number; hRy: number;
  eL: number; eR: number; // elbows: 1 out/down, -1 up/in
  wL: number; wR: number; // wrists, degrees
  oL: number; oR: number; // fingers held at this angle whatever the arm does (180 = up)...
  kL: number; kR: number; // ...and how firmly (0..1)
  fLx: number; fLy: number; aL: number; // feet and ankle angles
  fRx: number; fRy: number; aR: number;
  tilt: number; // head
  yaw: number;
  pitch: number;
  neck: number; // head pushed forward
  lid: number; // 0 open .. 1 shut
  wide: number; // eyes widened
  cheek: number; // lower lids pushed up by a smile
  brow: number; // up / down
  knit: number; // + worried (inner ends up), - angry (inner ends down)
  smile: number;
  open: number; // mouth
  round: number; // 0 wide .. 1 an "o"
  teeth: number;
  gx: number; gy: number; // where the eyes look, -1..1
  spin: number; // the whole figure, degrees
  twirl: number; // turned about its own upright, degrees
  wink: number; // one eye shut
  puff: number; // cheeks full of air
  squash: number;
  sat: number; // 0 on its feet .. 1 sitting
}
export type HandShape = 'relax' | 'open' | 'fist' | 'point' | 'grip' | 'flat' | 'thumb' | 'pinch' | 'two' | 'three' | 'four';
export interface Frame extends Pose {
  handL: HandShape;
  handR: HandShape;
  /** The far arm crosses in front of the body. */
  front?: boolean;
  tears?: boolean;
  sweat?: boolean;
  /** Sitting on something: a stool is drawn if the place has nothing there. */
  seat?: boolean;
  /** Legs under a blanket. */
  tucked?: boolean;
  zzz?: boolean;
  /** Living things only: where a hand really has to be (figure units), and how firmly. */
  toR?: [number, number, number];
  toL?: [number, number, number];
}

export const REST: Frame = {
  x: 0, air: 0, drop: 0, hip: 0, lean: 0, curl: 0, turned: 0.25, shL: 0, shR: 0,
  hLx: -74, hLy: 543, hRx: 78, hRy: 542, eL: 1, eR: 1, wL: 0, wR: 0, oL: 180, oR: 180, kL: 0, kR: 0,
  fLx: -34, fLy: 0, aL: 0, fRx: 40, fRy: 0, aR: 0,
  tilt: 0, yaw: 0.35, pitch: 0, neck: 0,
  lid: 0.17, wide: 0, cheek: 0, brow: 0, knit: 0, smile: 0.25, open: 0, round: 0.3, teeth: 0.3,
  gx: 0.2, gy: 0, spin: 0, twirl: 0, wink: 0, puff: 0, squash: 0, sat: 0, handL: 'relax', handR: 'relax',
};

/** What a feeling does to the whole person: the face, and how they carry themselves. */
export const FEELINGS: Record<string, Partial<Frame>> = {
  neutral: { smile: 0.12 },
  happy: { smile: 0.85, cheek: 0.45, brow: 0.35, curl: -5 },
  sad: { smile: -0.7, knit: 0.9, brow: 0.1, lid: 0.3, pitch: 0.35, curl: 16, shL: -8, shR: -8, gy: 0.35 },
  surprised: { smile: 0, wide: 0.9, brow: 1, open: 0.55, round: 0.9, lean: -8, curl: -6 },
  angry: { smile: -0.55, knit: -1, brow: -0.5, lid: 0.12, lean: 10, shL: 8, shR: 8, teeth: 1 },
  smug: { smile: 0.65, lid: 0.38, brow: 0.2, tilt: 5, pitch: -0.2, lean: -8 },
  tired: { smile: -0.25, lid: 0.55, knit: 0.35, pitch: 0.25, curl: 18, shL: -10, shR: -10 },
  asleep: { smile: 0.15, lid: 1, curl: 14, tilt: 5, pitch: 0.2 },
  love: { smile: 1, cheek: 0.7, brow: 0.6, tilt: 7, knit: 0.35 },
  scared: { smile: -0.5, wide: 1, brow: 0.8, knit: 0.9, shL: 18, shR: 18, curl: 10, lean: -14, open: 0.25, teeth: 1 },
  proud: { smile: 0.6, lid: 0.25, cheek: 0.3, pitch: -0.35, curl: -14, lean: -6 },
  confused: { smile: -0.15, brow: 0.4, knit: 0.4, tilt: 9, round: 0.5 },
  bored: { smile: -0.15, lid: 0.5, curl: 12, tilt: -5, gx: 0.8, gy: -0.3 },
  excited: { smile: 1, cheek: 0.5, brow: 0.9, wide: 0.4, open: 0.4, round: 0.1, curl: -10 },
  worried: { smile: -0.4, knit: 0.9, brow: 0.35, shL: 6, shR: 6, gx: 0.6 },
  determined: { smile: 0.05, knit: -0.7, brow: -0.25, lid: 0.15, pitch: 0.1, lean: 8 },
  embarrassed: { smile: 0.35, knit: 0.7, lid: 0.25, tilt: -7, pitch: 0.2, gx: -0.7, gy: 0.4, shL: 12, shR: 12 },
};

/** How people stand when they are not doing anything in particular. */
const STANCE: Record<string, Partial<Frame>> = {
  happy: { hLx: -10, hLy: 498, hRx: 16, hRy: 494, handL: 'grip', handR: 'flat', front: true },
  sad: { hLx: 50, hLy: 446, handL: 'grip', front: true, hRx: 80, hRy: 540 },
  worried: { hLx: 2, hLy: 414, hRx: 26, hRy: 404, handL: 'grip', handR: 'flat', front: true },
  proud: { hLx: -62, hLy: 532, hRx: 66, hRy: 532, handL: 'fist', handR: 'fist' },
  smug: { hLx: 56, hLy: 424, hRx: -52, hRy: 412, handL: 'flat', handR: 'fist', front: true, eL: 1, eR: 1 },
  bored: { hLx: 56, hLy: 424, hRx: -52, hRy: 412, handL: 'flat', handR: 'fist', front: true, eL: 1, eR: 1 },
  tired: { hLx: -50, hLy: 548, hRx: 66, hRy: 548 },
  love: { hLx: 4, hLy: 380, hRx: 22, hRy: 370, handL: 'flat', handR: 'flat', front: true },
  confused: { hLx: -62, hLy: 532, handL: 'fist', hRx: 128, hRy: 424, handR: 'open', wR: -58 },
  excited: { hLx: -42, hLy: 392, hRx: 60, hRy: 386, handL: 'fist', handR: 'fist' },
  scared: { hLx: -16, hLy: 300, hRx: 28, hRy: 296, handL: 'fist', handR: 'fist', front: true },
  angry: { hLx: -108, hLy: 508, hRx: 112, hRy: 506, handL: 'fist', handR: 'fist' },
  determined: { hLx: -62, hLy: 532, handL: 'fist', hRx: 92, hRy: 520, handR: 'fist' },
  embarrassed: { hRx: 68, hRy: 252, handR: 'flat', eR: -0.4, hLx: -72, hLy: 540 },
  surprised: { hLx: -112, hLy: 430, hRx: 116, hRy: 426, handL: 'open', handR: 'open', wL: 30, wR: -30 },
};

const s = Math.sin;
const c = Math.cos;
const TAU = Math.PI * 2;
/** 0..1..0 pulses of a beat, sharp on the way out and soft on the way back. */
const beat = (u: number, hz: number) => {
  const k = (u * hz) % 1;
  return k < 0.3 ? smooth(k / 0.3) : 1 - smooth((k - 0.3) / 0.7);
};

/** One leg of a walk: planted and sliding back for half the cycle, lifted and swung for the rest. */
function step(phase: number, stride: number, lift: number): { x: number; y: number; a: number } {
  const k = ((phase % 1) + 1) % 1;
  if (k < 0.5) {
    const q = k / 0.5;
    return { x: lerp(stride, -stride, q), y: 0, a: q < 0.2 ? -18 * (1 - q / 0.2) : q > 0.7 ? 26 * ((q - 0.7) / 0.3) : 0 };
  }
  const q = (k - 0.5) / 0.5;
  return { x: lerp(-stride, stride, smooth(q)), y: -lift * s(q * Math.PI), a: lerp(34, -20, smooth(q)) };
}

/** Both arms straight, swung out from the body: 0 hanging, 90 level, 170 overhead. */
const arms = (degrees: number, len = 188) => {
  const a = (degrees * Math.PI) / 180;
  return { hLx: -54 - len * s(a), hLy: 345 + len * c(a), hRx: 54 + len * s(a), hRy: 345 + len * c(a) };
};

/** px a second along the ground, matched to the stride so feet don't skate. */
export const PACE: Record<string, number> = { walk: 190, run: 520, sneak: 80, 'walk-sad': 110, march: 200, swim: 210, fly: 460, crawl: 120, 'back-away': 120 };
/** What they do once there: the moves that don't end in standing about. */
export const AFTER: Record<string, string> = { swim: 'swim', fly: 'fly', crawl: 'crawl' };
/** Strides a second: each foot comes down once in every one. */
export const STEPS: Record<string, number> = { walk: 1.12, run: 2.15, sneak: 0.62, 'walk-sad': 0.82, march: 1.25 };

function gait(u: number, pace: number, hz: number, lift: number, extra: Partial<Frame>): Partial<Frame> {
  // While planted (half a cycle) a foot moves back 2 strides, exactly as far as the body moves on.
  const stride = pace / hz / 4;
  const a = step(u * hz, stride, lift);
  const b = step(u * hz + 0.5, stride, lift);
  const sw = s(u * hz * TAU + 0.6);
  return {
    turned: 0.85, yaw: 0.8, x: u * pace, drop: 7 + 7 * c(u * hz * TAU * 2),
    fLx: 4 + a.x, fLy: a.y, aL: a.a, fRx: 4 + b.x, fRy: b.y, aR: b.a,
    hLx: -8 - 72 * sw, hLy: 518 - 26 * Math.abs(sw), hRx: 8 + 72 * sw, hRy: 518 - 26 * Math.abs(sw),
    tilt: 1.5 * s(u * hz * TAU * 2), gx: 0.5, handL: 'relax', handR: 'relax', ...extra,
  };
}

/** The pose of an action `u` seconds after it started (`dur` = how long it has in all). */
export function act(action: string, u: number, dur = 3): Partial<Frame> {
  const k = settle(u);
  switch (action) {
    case 'talk': {
      // Gestures that change side and size, not one arm on a loop.
      const n = Math.floor(u / 1.15);
      const q = settle((u % 1.15) * 1.1);
      const big = [1, 0.5, 0.8, 0.35][n % 4]!;
      const both = n % 3 === 0;
      const right = both || n % 2 === 1;
      return {
        hRx: right ? 88 + 42 * big * q : 88, hRy: right ? 530 - 120 * big * q : 530, wR: right ? -20 * q : 0,
        hLx: both || !right ? -84 - 34 * big * q : -84, hLy: both || !right ? 532 - 104 * big * q : 532, wL: both || !right ? 20 * q : 0,
        handR: right ? 'open' : 'relax', handL: both || !right ? 'open' : 'relax',
        tilt: 4 * s(u * 1.9) + (n % 2 ? 2 : -2) * q, yaw: 0.3 + 0.12 * s(u * 1.3), hip: 6 * s(u * 1.1), lean: 5 * s(u * 1.7), brow: 0.3 * Math.max(0, s(u * 2.3)),
      };
    }
    case 'wave':
      return { hRx: 122 + 26 * s(u * 11), hRy: 172, eR: 1, wR: 20 * s(u * 11 - 0.6), handR: 'open', smile: 0.9, cheek: 0.4, brow: 0.5, tilt: -5, hip: -8, shR: 10 };
    case 'walk':
      return gait(u, PACE.walk!, STEPS.walk!, 34, {});
    case 'walk-sad':
      return gait(u, PACE['walk-sad']!, STEPS['walk-sad']!, 14, { curl: 22, pitch: 0.7, lean: 16, hLx: -20, hRx: 22 });
    case 'march':
      return gait(u, PACE.march!, STEPS.march!, 62, { curl: -10, pitch: -0.2, handL: 'fist', handR: 'fist' });
    case 'sneak':
      return { ...gait(u, PACE.sneak!, STEPS.sneak!, 60, { curl: 26, lean: 30, hLx: 40, hLy: 400, hRx: 90, hRy: 390, handL: 'flat', handR: 'flat', wR: 40, wL: 40 }), drop: 34 + 8 * c(u * 11), gx: 0.8 * s(u * 1.7) };
    case 'run': {
      const f = gait(u, PACE.run!, STEPS.run!, 104, {});
      const sw = s(u * 2.15 * TAU + 0.6);
      return {
        ...f, turned: 1, lean: 42, air: 20 * Math.abs(s(u * 2.15 * TAU)), drop: 10,
        hLx: 20 - 84 * sw, hLy: 430 - 44 * Math.abs(sw), hRx: 30 + 84 * sw, hRy: 430 - 44 * Math.abs(sw),
        handL: 'fist', handR: 'fist', open: 0.25, pitch: -0.1,
      };
    }
    case 'jump': {
      const p = (u % 1.05) / 1.05;
      const up = p > 0.22 && p < 0.82 ? s(((p - 0.22) / 0.6) * Math.PI) : 0;
      const dip = p < 0.22 ? s((p / 0.22) * Math.PI) : p > 0.82 ? s(((p - 0.82) / 0.18) * Math.PI) : 0;
      return {
        air: 175 * up, drop: 52 * dip, curl: 18 * dip - 12 * up, squash: 0.05 * up - 0.05 * dip,
        ...arms(18 + 30 * dip + 132 * up),
        handL: 'open', handR: 'open', fLy: -46 * up, fRy: -26 * up, aL: 30 * up, aR: 22 * up, smile: 1, cheek: 0.4, open: 0.55 * up, round: 0.1, brow: 0.7,
      };
    }
    case 'nod':
      return { pitch: 0.55 * beat(u, 1.9), smile: 0.5, cheek: 0.2, curl: 4 * beat(u, 1.9) };
    case 'shake-head':
      return { yaw: 0.75 * s(u * 9), tilt: 2 * s(u * 9), smile: -0.4, lid: 0.5, brow: -0.1, knit: 0.3 };
    case 'shrug':
      return { hLx: -160 * k, hLy: 402, hRx: 168 * k, hRy: 402, wL: 62, wR: -62, handL: 'open', handR: 'open', shL: 26 * k, shR: 26 * k, tilt: 9 * k, brow: 0.9, knit: 0.35, smile: -0.15, lid: 0.15, gx: -0.4 };
    case 'point':
      return { hRx: 88 + 120 * k, hRy: 352 + 3 * s(u * 5), handR: 'point', shR: 6, lean: 12 * k, yaw: 0.75, gx: 0.8, brow: 0.35, hLx: -96, hLy: 520, hip: -6 };
    case 'point-up':
      return { hRx: 128, hRy: 166, oR: 180, kR: 1, handR: 'point', gy: -0.8, pitch: -0.35, brow: 0.6, hip: -8 };
    case 'raise-hand':
      return { hRx: 92, hRy: 78 + 5 * s(u * 5), eR: 1, handR: 'open', wR: 5 * s(u * 5), shR: 16, gy: -0.25, brow: 0.7, lean: -5, hip: -6 };
    case 'snap': {
      // Finger and thumb together, a beat, and off they go.
      const k = smooth((u - 0.42) / 0.09);
      return { hRx: 128 + 10 * k, hRy: 262 - 6 * k, eR: 1, handR: k < 0.5 ? 'pinch' : 'fist', wR: -14 + 34 * k, front: true, shR: 12, yaw: 0.35, brow: 0.5, lean: -4, hip: -5 };
    }
    case 'point-self':
      return { hRx: 14, hRy: 408, handR: 'thumb', wR: -30, front: true, brow: 0.6, tilt: 4 };
    case 'laugh': {
      const h = Math.abs(s(u * 13));
      return { curl: 14 + 8 * h, lean: -10 + 16 * s(u * 2.1), hLx: -22, hLy: 466 + 5 * h, hRx: 30, hRy: 470 + 5 * h, front: true, handL: 'flat', handR: 'flat', lid: 0.86, cheek: 0.9, smile: 1, open: 0.65 + 0.3 * h, round: 0.12, teeth: 1, pitch: -0.4 + 0.4 * s(u * 2.1), shL: 8 * h, shR: 8 * h, brow: 0.5, drop: 6 * h };
    }
    case 'shock': {
      const q = Math.min(1, u / 0.09);
      return { lean: -26 * q, curl: -12, hLx: -128, hLy: 268, hRx: 132, hRy: 262, handL: 'open', handR: 'open', wide: 1, brow: 1, open: 0.95, round: 0.85, teeth: 0, smile: 0, air: 34 * Math.max(0, s(Math.min(1, u / 0.26) * Math.PI)), shL: 20, shR: 20, squash: 0.05 * Math.exp(-u * 6) * c(u * 30), lid: 0 };
    }
    case 'think':
      return { hRx: 20, hRy: 330, eR: 2, oR: 172, kR: 1, handR: 'pinch', hLx: 44, hLy: 456, handL: 'flat', front: true, tilt: 6 + 2 * s(u * 1.4), pitch: -0.25, gx: 0.6 * s(u * 0.9), gy: -0.75, brow: 0.35, knit: -0.15, smile: -0.05, hip: 9 };
    case 'scratch-head':
      return { hLx: -108, hLy: 128 + 9 * s(u * 14), handL: 'pinch', eL: 1, oL: 240, kL: 1, tilt: 8, brow: 0.4, knit: 0.5, smile: -0.2, gy: -0.6, gx: -0.4 };
    case 'cry': {
      const h = s(u * 15);
      return { hLx: -36, hLy: 224, hRx: 42, hRy: 224, oL: 160, oR: 200, kL: 0.7, kR: 0.7, handL: 'fist', handR: 'fist', front: true, curl: 26 + 3 * h, pitch: 0.55, lid: 1, knit: 1, smile: -1, open: 0.5, round: 0.2, shL: 12 + 5 * h, shR: 12 + 5 * h, tears: true };
    }
    case 'dance': {
      const b = u * 2.1 * Math.PI;
      return { hip: 24 * s(b), lean: -16 * s(b), drop: 12 + 12 * c(b * 2), hLx: -112 + 30 * s(b), hLy: 270 - 90 * s(b), hRx: 116 + 30 * s(b), hRy: 270 + 90 * s(b), handL: 'fist', handR: 'fist', tilt: 11 * s(b + 0.5), smile: 1, cheek: 0.5, lid: 0.4, fRy: -24 * Math.max(0, s(b)), aR: 18 * Math.max(0, s(b)), fLy: -24 * Math.max(0, -s(b)), aL: 18 * Math.max(0, -s(b)), yaw: 0.4 * c(b * 0.5) };
    }
    case 'type':
      return { lean: 14, curl: 10, hLx: 74, hLy: 456 - 9 * Math.abs(s(u * 21)), hRx: 132, hRy: 456 - 9 * Math.abs(s(u * 17 + 1)), handL: 'flat', handR: 'flat', wL: 40, wR: 40, front: true, pitch: 0.4, yaw: 0.55, gx: 0.5 + 0.35 * s(u * 3.1), gy: 0.6, smile: 0, knit: -0.2, turned: 0.45 };
    case 'write':
      return { lean: 18, curl: 16, hRx: 104 + 26 * ((u * 0.9) % 1) + 4 * s(u * 26), hRy: 458 + 4 * c(u * 26), handR: 'pinch', hLx: 52, hLy: 462, handL: 'flat', front: true, wR: 30, pitch: 0.55, gx: 0.6, gy: 0.8, smile: 0, turned: 0.45, yaw: 0.5 };
    case 'scroll':
      return { hRx: 92, hRy: 372, handR: 'grip', wR: -30, pitch: 0.4, gx: 0.45 + 0.2 * s(u * 2.4), gy: 0.65, smile: 0.05, turned: 0.45, hip: -8, tilt: 3 };
    case 'read':
      return { hRx: 84, hRy: 404, handR: 'grip', wR: -46, hLx: 58, hLy: 420, handL: 'grip', front: true, pitch: 0.45, gx: 0.5 + 0.2 * s(u * 2.4), gy: 0.7, smile: 0.05, turned: 0.4 };
    case 'peer':
      return { lean: 40 * k, drop: 12 * k, curl: 14, neck: 16 * k, pitch: 0.3, yaw: 0.7, gx: 0.75, gy: 0.35, hRx: 74, hRy: 520, handR: 'flat', hLx: -70, hLy: 520, handL: 'fist', turned: 0.6, brow: 0.25, hip: -10, lid: 0.1 };
    case 'sigh': {
      const q = smooth(u / 0.7);
      const out = smooth((u - 0.6) / 0.9);
      return { curl: -12 * q + 34 * out, shL: 16 * q - 28 * out, shR: 16 * q - 28 * out, pitch: -0.2 * q + 0.7 * out, lid: 0.3 + 0.55 * out, open: 0.28 * out * (1 - smooth((u - 1.6) / 0.6)), round: 0.9, smile: -0.4, knit: 0.5 };
    }
    case 'yawn': {
      const q = s(Math.min(1, u / 1.9) * Math.PI);
      return { hRx: 34 + 30 * (1 - q), hRy: 290 + 160 * (1 - q), handR: 'flat', open: q, round: 0.7, lid: 0.3 + 0.7 * q, brow: 0.8 * q, pitch: -0.4 * q, curl: -14 * q, hLx: -110 * q - 60 * (1 - q), hLy: 520 - 60 * q };
    }
    case 'stretch':
      return { hLx: -118 - 6 * s(u * 2), hLy: 96, hRx: 122 + 6 * s(u * 2), hRy: 92, handL: 'fist', handR: 'fist', curl: -22 * k, lean: 12 * s(u * 1.6), lid: 0.9, smile: 0.4, open: 0.2, pitch: -0.3 };
    case 'facepalm':
      return { hRx: 22, hRy: 196, handR: 'flat', wR: -24, pitch: 0.6, tilt: -8, lid: 1, knit: 0.4, smile: -0.5, curl: 16, shR: 8, tears: false };
    case 'clap': {
      const q = Math.abs(s(u * 10));
      return { hLx: 26 - 26 * q, hLy: 392, hRx: 44 + 32 * q, hRy: 388, handL: 'flat', handR: 'flat', eL: 2.4, eR: 2.4, oL: 200, oR: 160, kL: 0.8, kR: 0.8, front: true, smile: 0.95, cheek: 0.5, brow: 0.4, drop: 3 * q };
    }
    case 'handshake': {
      const pump = 12 * s(u * 11) * Math.min(1, k);
      return { hRx: 88 + 72 * k, hRy: 440 + pump, handR: 'grip', lean: 12 * k, smile: 0.85, cheek: 0.4, brow: 0.35, yaw: 0.8, turned: 0.6, hLx: -76, hLy: 524 };
    }
    case 'high-five': {
      const hit = Math.min(1, u / 0.26);
      const recoil = u > 0.26 ? 18 * Math.exp(-(u - 0.26) * 7) * Math.abs(s((u - 0.26) * 18)) : 0;
      return { hRx: 60 + 100 * hit - recoil, hRy: 240 - 48 * hit, handR: 'open', air: 34 * s(Math.min(1, u / 0.5) * Math.PI), smile: 1, cheek: 0.5, open: 0.45, round: 0.1, brow: 0.8, yaw: 0.8, turned: 0.6, shR: 14, hLx: -110, hLy: 470, handL: 'fist' };
    }
    case 'hug':
      return { hLx: 116, hLy: 420, hRx: 148, hRy: 376, handL: 'flat', handR: 'flat', front: true, lean: 9, lid: 1, smile: 1, cheek: 0.6, tilt: 10 + 2 * s(u * 2), pitch: 0.2, yaw: 0.8, turned: 0.8, hip: 5 * s(u * 2) };
    case 'kiss': {
      // In to the cheek, there for a moment, and back with a smile.
      const q = smooth(u / 0.4) * (1 - 0.7 * smooth((u - 1.05) / 0.4));
      return { hLx: 96, hLy: 420, hRx: 146, hRy: 350, handL: 'flat', handR: 'flat', front: true, lean: 10 * q, tilt: 9 * q, yaw: 0.95, turned: 0.8, pitch: 0.05, lid: q, cheek: 0.5, smile: lerp(0.9, 0.1, q), open: 0.16 * q, round: q };
    }
    case 'cuddle':
      return { hLx: 88, hLy: 446, hRx: 140, hRy: 402, handL: 'flat', handR: 'flat', front: true, lean: 5 + s(u * 1.6), tilt: 12 + 1.5 * s(u * 1.6), yaw: 0.5, turned: 0.5, pitch: 0.12, lid: 0.8, cheek: 0.7, smile: 0.9 };
    case 'cheer': {
      const b = Math.abs(s(u * 6));
      return { hLx: -108 - 8 * s(u * 12), hLy: 128, hRx: 112 + 8 * s(u * 12), hRy: 122, handL: 'fist', handR: 'fist', air: 44 * b, drop: 20 * (1 - b), smile: 1, cheek: 0.4, open: 0.7, round: 0.1, teeth: 1, brow: 0.9, curl: -14, pitch: -0.3, aL: 24 * b, aR: 24 * b };
    }
    case 'celebrate':
      return { hRx: 96, hRy: 160 + 70 * beat(u, 1.8), handR: 'fist', hLx: -100, hLy: 440, handL: 'fist', drop: 26 * beat(u, 1.8), smile: 1, open: 0.5, round: 0.1, teeth: 1, knit: -0.3, lid: 0.45, cheek: 0.6, pitch: -0.2 };
    case 'sleep':
      return { curl: 24 + 5 * s(u * 1.6), pitch: 0.75, tilt: 12 + 2 * s(u * 1.6), lid: 1, smile: 0.1, open: 0.12 + 0.1 * s(u * 1.6), round: 0.9, shL: -8, shR: -8, zzz: true, brow: 0.2 };
    case 'pet': case 'stroke':
      return { hRx: 140, hRy: 470, handR: 'flat', drop: 24, lean: 14, turned: 0.6, smile: 0.7, pitch: 0.4, cheek: 0.4 };
    case 'lie':
      return { lid: 0.05, gy: -0.3, gx: 0.2, pitch: -0.1, smile: -0.05 };
    case 'drink': {
      const q = smooth(u / 0.55);
      return { hRx: lerp(104, 52, q), hRy: lerp(440, 268, q), handR: 'grip', wR: -90 - 10 * q, pitch: -0.32 * q, lid: 0.15 + 0.6 * q, smile: 0.3, hLx: -84 };
    }
    case 'eat': {
      const q = beat(u, 0.85);
      return { hRx: lerp(108, 44, q), hRy: lerp(440, 276, q), handR: 'pinch', wR: -80, open: q > 0.75 ? 0.5 : 0.1 + 0.14 * Math.abs(s(u * 12)), smile: 0.4, cheek: 0.4, brow: 0.3, pitch: 0.12 };
    }
    case 'crossed-arms':
      return { hLx: 56, hLy: 424, hRx: -52, hRy: 412, handL: 'flat', handR: 'fist', front: true, eL: 1, eR: 1, hip: 10, tilt: -4, lid: 0.25, curl: -4 };
    case 'hands-on-hips':
      return { hLx: -62, hLy: 532, hRx: 66, hRy: 532, handL: 'fist', handR: 'fist', curl: -10, hip: 6, pitch: -0.1 };
    case 'hold-out':
      return { hRx: 88 + 92 * k, hRy: 420 - 6 * s(u * 2), handR: 'grip', wR: -60, lean: 12 * k, yaw: 0.65, brow: 0.4 };
    case 'give': {
      // Handed over, and the arm comes back.
      const q = 1 - smooth((u - 1.05) / 0.45);
      return { hRx: lerp(REST.hRx, 88 + 92 * k, q), hRy: lerp(REST.hRy, 420, q), handR: q > 0.5 ? 'grip' : REST.handR, wR: -60 * q, lean: 12 * k * q, yaw: 0.65, brow: 0.4 };
    }
    case 'reach':
    case 'pick-up':
    case 'take':
    case 'peel':
    case 'press':
    case 'open':
      return { hRx: 88 + 104 * k, hRy: 392, handR: action === 'press' ? 'point' : 'pinch', lean: 16 * k, yaw: 0.7, gx: 0.8, smile: 0.05, knit: -0.15 };
    case 'put-down':
    case 'drop':
      return { hRx: 150, hRy: 500, handR: 'open', lean: 16 * k, pitch: 0.4, gy: 0.7, gx: 0.6 };
    case 'throw': {
      const wind = smooth(u / 0.3);
      const go = smooth((u - 0.32) / 0.14);
      return { hRx: lerp(lerp(88, -66, wind), 190, go), hRy: lerp(lerp(530, 226, wind), 318, go), handR: go > 0.5 ? 'open' : 'grip', lean: -22 * wind + 58 * go, hip: -14 * wind + 22 * go, hLx: lerp(-84, 70, wind) - 150 * go, hLy: lerp(532, 380, wind) + 80 * go, turned: 0.7, yaw: 0.75, knit: -0.7, teeth: 1, open: 0.2, fLy: -26 * go, aL: 30 * go };
    }
    case 'catch':
      return { hLx: 74, hLy: 392, hRx: 118, hRy: 372, handL: 'open', handR: 'open', front: true, lean: -14 * Math.exp(-u * 4), wide: 0.4, brow: 0.6, drop: 14 * Math.exp(-u * 4) };
    case 'carry':
      return { eL: 2, eR: 3, hLx: 62, hLy: 452, hRx: 104, hRy: 452, handL: 'grip', handR: 'grip', front: true, lean: -10, curl: 6, wL: -60, wR: -60 };
    case 'lift': {
      const q = smooth(u / Math.min(1.2, dur * 0.5));
      return { hLx: 30, hLy: lerp(640, 120, q), hRx: 92, hRy: lerp(640, 116, q), handL: 'grip', handR: 'grip', front: q < 0.6, drop: 70 * (1 - q), lean: 26 * (1 - q), teeth: 1, open: 0.2, knit: -0.8, sweat: true, hip: 2 * s(u * 24) * q };
    }
    case 'flail': {
      // In somebody's grip: arms and the free leg everywhere.
      return { hLx: -118 + 34 * s(u * 13), hLy: 236 + 70 * s(u * 13 + 1), hRx: 122 + 34 * s(u * 11 + 2), hRy: 240 + 74 * s(u * 11), handL: 'open', handR: 'open', fLx: -54 + 26 * s(u * 10), fLy: -34 + 30 * s(u * 10 + 1), aL: 20, fRx: 18, fRy: 0, aR: 24, wide: 1, brow: 1, knit: 0.6, open: 0.75 + 0.15 * s(u * 9), round: 0.5, smile: -0.4 };
    }
    case 'push':
      return { hLx: 150, hLy: 380, hRx: 172, hRy: 402, handL: 'flat', handR: 'flat', wL: -70, wR: -70, front: true, lean: 62 + 4 * s(u * 5), drop: 26, turned: 1, yaw: 0.9, fLx: -118, aL: 24, fRx: 20, knit: -0.9, teeth: 1, open: 0.15, sweat: true };
    case 'pull':
      return { hLx: 116, hLy: 420, hRx: 150, hRy: 420, handL: 'grip', handR: 'grip', front: true, lean: -46 + 5 * s(u * 5), drop: 30, turned: 0.9, yaw: 0.9, fRx: 96, aR: -14, fLx: -30, knit: -0.9, teeth: 1, open: 0.15, sweat: true };
    case 'shake':
      // A pan, a box, a bottle: both weight and wrist.
      return { hRx: 130 + 18 * s(u * 17), hRy: 432 + 10 * c(u * 17), handR: 'grip', wR: 20 * s(u * 17), lean: 10, shR: 6, hip: 3 * s(u * 17), pitch: 0.3, gx: 0.6, gy: 0.5, smile: 0.4 };
    case 'knock':
      return { hRx: 176 - 22 * (1 - beat(u, 3.2)), hRy: 330, handR: 'fist', lean: 14, yaw: 0.85, turned: 0.6, gx: 0.8 };
    case 'look-around':
      return { yaw: 0.95 * s(u * 1.7), gx: 0.8 * s(u * 1.7 + 0.5), brow: 0.35, tilt: 3 * s(u * 1.7) };
    case 'look-up':
      return { pitch: -0.85 * k, gy: -0.9, brow: 0.6, smile: 0.2, open: 0.12, lean: -10 * k };
    case 'look-down':
      return { pitch: 0.75 * k, gy: 0.9, lid: 0.3, curl: 8 };
    case 'look-back':
      return { yaw: -0.95 * k, gx: -0.8, turned: 0.6, brow: 0.3 };
    case 'whisper':
      return { hRx: 106, hRy: 258, handR: 'flat', oR: 172, kR: 1, lean: 26 * k, tilt: 8, gx: 0.9, lid: 0.25, open: 0.14 + 0.1 * Math.abs(s(u * 11)), round: 0.6, yaw: 0.7 };
    case 'shout':
      // At somebody, not across a valley: hands cupped round the mouth looked like covered ears.
      return { hLx: -118, hLy: 452 - 14 * Math.abs(s(u * 5)) * Math.exp(-u), hRx: 132 - 14 * k, hRy: 404 + 26 * Math.abs(s(u * 5)) * Math.exp(-u), handL: 'fist', handR: 'fist', open: 0.75 + 0.25 * Math.abs(s(u * 9)), round: 0.35, teeth: 1, lid: 0.35, knit: -0.5, lean: 26, pitch: -0.25 };
    case 'hide':
      return { drop: 60 * k, curl: 40, pitch: 0.5, hLx: -30, hLy: 214, hRx: 44, hRy: 214, handL: 'flat', handR: 'flat', front: true, shL: 20, shR: 20, lid: 1, knit: 1, hip: 2 * s(u * 30) };
    case 'shiver':
      return { hip: 3 * s(u * 46), hLx: 48, hLy: 420, hRx: -44, hRy: 410, front: true, shL: 24, shR: 24, curl: 16, knit: 0.8, teeth: 1, open: 0.2 + 0.1 * Math.abs(s(u * 40)), round: 0, smile: -0.3 };
    case 'flex':
      return { hLx: -120, hLy: 246, hRx: 124, hRy: 244, eL: -1, eR: -1, handL: 'fist', handR: 'fist', smile: 0.7, teeth: 1, open: 0.25, round: 0, curl: -14, brow: 0.3, lid: 0.3 };
    case 'thumbs-up':
      return { hRx: 122, hRy: 360, handR: 'thumb', wR: 0, smile: 0.9, cheek: 0.5, lid: 0.1, brow: 0.5, tilt: 5, lean: 6 * k };
    case 'salute':
      return { hRx: 66, hRy: 150, handR: 'flat', wR: -60, curl: -14, smile: 0.2, knit: -0.4, hLx: -72, hLy: 540 };
    case 'pray':
      return { hLx: 2, hLy: 376, hRx: 18, hRy: 376, handL: 'flat', handR: 'flat', eL: 2, eR: 2, oL: 184, oR: 178, kL: 1, kR: 1, front: true, lid: 0.95, pitch: 0.3, knit: 0.6 };
    case 'bow':
      return { lean: 90 * k, curl: 60 * k, pitch: 0.8 * k, hRx: 20, hRy: 440, front: true, handR: 'flat', lid: 0.9, smile: 0.5, hLx: -90 };
    case 'trip': {
      // A foot catches, the arms go out, flat on the floor, and then the head comes up.
      const q = clamp((u - 0.1) / 0.46, 0, 1) ** 1.6;
      const land = u > 0.56 ? Math.exp(-(u - 0.56) * 8) * Math.abs(s((u - 0.56) * 15)) : 0;
      const up = smooth((u - 1.05) / 0.4);
      return { spin: 16 * smooth(u / 0.16) + 68 * q - 5 * land, air: -226 * q + 14 * land, turned: 0.8, yaw: 0.7, tilt: -34 * q - 16 * up, hLx: lerp(96, 58, q), hLy: lerp(250, 158, q), hRx: lerp(160, 88, q), hRy: lerp(230, 168, q), handL: 'open', handR: 'open', wide: 1 - 0.5 * up, brow: 1 - 0.7 * up, open: 0.8 - 0.6 * up, round: 0.8, knit: 0.8 * up, smile: -0.5 * up, fLx: lerp(-90, -14, q), fRx: lerp(30, 14, q), fLy: -90 * s(clamp(u / 0.56, 0, 1) * Math.PI), aL: 40, aR: 40 * q };
    }
    case 'collapse': {
      const q = smooth(u / 0.8);
      return { drop: 190 * q, curl: 34 * q, pitch: 0.8 * q, fLx: -60, fRx: 120 * q + 40, hLx: -120, hLy: 640, hRx: 130, hRy: 640, handL: 'flat', handR: 'flat', lid: 0.7, smile: -0.5, knit: 0.6 };
    }
    case 'sit':
      return { drop: 118 * smooth(u / 0.4), turned: 0.6, fLx: 92, fRx: 130, hLx: 40, hLy: 520, hRx: 92, hRy: 516, front: true, lean: -4, curl: 6, seat: true };
    case 'kneel':
      return { drop: 122 * smooth(u / 0.45), fRx: 96, fLx: -84, aL: 58, fLy: -10, hRx: 90, hRy: 520, turned: 0.6, lean: 8 };
    case 'float':
      return { air: 90 + 22 * s(u * 1.6), fLy: -36 + 10 * s(u * 1.6), fRy: -14, aL: 34, aR: 26, hLx: -132, hLy: 400 + 22 * s(u * 1.6), hRx: 134, hRy: 396 + 22 * s(u * 1.6 + 1), handL: 'open', handR: 'open', spin: 5 * s(u * 1.1), pitch: -0.2 };
    case 'fall': {
      return { hLx: -120 + 20 * s(u * 14), hLy: 170, hRx: 124 + 20 * s(u * 13), hRy: 164, handL: 'open', handR: 'open', fLx: -60 + 26 * s(u * 12), fRx: 70 + 26 * s(u * 11), fLy: -60, fRy: -30, wide: 1, open: 0.9, brow: 1, spin: 10 * s(u * 3) };
    }
    case 'meditate':
      return { lid: 1, smile: 0.35, hLx: -112, hLy: 480, hRx: 116, hRy: 480, handL: 'pinch', handR: 'pinch', wL: 100, wR: -100, curl: -8 + 4 * s(u * 1.4), air: 8 + 6 * s(u * 1.4) };
    case 'check-watch':
      return { hLx: 48, hLy: 412, handL: 'fist', front: true, hRx: 84, hRy: 452, eR: 3, handR: 'relax', pitch: 0.45, gx: 0.3, gy: 0.8, knit: -0.3 };
    case 'ride':
      return { smile: 0.6, cheek: 0.2, brow: 0.2, gx: 0.5, yaw: 0.6 };
    case 'idle':
      return { hip: 5 * s(u * 0.9), tilt: 1.5 * s(u * 0.8) };
    default:
      return SKILLS[action]?.pose(u, dur) ?? act('idle', u);
  }
}

/** Down on the floor, and whatever was in their hands is not in them any more. */
export const FALLS = new Set(['trip', 'faint', 'slip', 'collapse', 'fall']);
/** Moves nobody makes sitting down. */
export const ON_FEET = new Set(['walk', 'walk-sad', 'march', 'sneak', 'run', 'jump', 'dance', 'cheer', 'celebrate', 'push', 'pull', 'lift', 'kneel', 'float', 'fall', 'trip', 'collapse', 'bow', 'hide', 'handshake', 'high-five', 'hug', ...Object.keys(SKILLS).filter((k) => SKILLS[k]!.up)]);
/** Of those, what nobody gets off a bike or out of a car for: they cheer at the wheel. */
const ABOARD = new Set(['cheer', 'celebrate', 'dance', 'push', 'pull', 'lift', 'high-five']);
export const getsOff = (action: string): boolean => ON_FEET.has(action) && !ABOARD.has(action);
export type Posture = 'stand' | 'sit' | 'bed' | 'lie' | 'ride';

/** How far the body drops as it goes over backwards: onto the ground, or onto a mattress. */
export const FLAT_OUT = -226;
export const IN_BED = 32;

/** The same acting, sitting on something `high` units off the floor, or in bed. */
export function settled(f: Frame, how: Posture, high: number, ride?: { kind: string; k: number; u: number; going: boolean; busy: boolean }, ground = false): Frame {
  if (how === 'stand') return f;
  if (how === 'ride') return ride && MOUNTS[ride.kind] ? mounted(f, MOUNTS[ride.kind]!, ride.k, ride.u, ride.going, ride.busy) : f;
  if (how === 'sit') {
    const drop = 258 - high;
    return { ...f, drop, sat: 1, fLx: 84, fRx: 122, fLy: 0, fRy: 0, aL: 0, aR: 0, turned: Math.max(0.5, Math.min(0.7, f.turned)), hip: 0, air: 0, spin: 0, seat: high === 140, ...(f.hLy > 500 && f.hRy > 500 ? { hLx: 46, hLy: 512, hRx: 88, hRy: 508, front: true } : {}) };
  }
  if (how === 'bed') return { ...f, drop: 0, hip: 0, air: 0, spin: 0, tucked: true, ...(f.hLy > 480 && f.hRy > 480 ? { hLx: 34, hLy: 478, hRx: 82, hRy: 474, handL: 'flat' as const, handR: 'flat' as const, front: true } : {}) };
  // Flat on the grass, one knee up, hands behind the head or on whatever they are doing.
  if (ground) return { ...f, drop: 0, hip: 0, lean: 0, curl: 0, tilt: 0, neck: 0, yaw: 0.35, air: FLAT_OUT, spin: -90, pitch: 0, turned: 0.5, fLx: -24, fLy: 0, fRx: 96, fRy: -150, aL: 0, aR: 0, ...(f.hLy > 380 && f.hRy > 380 ? { hLx: -96, hLy: 150, hRx: 60, hRy: 500, front: true } : {}) };
  return { ...f, drop: 0, hip: 0, lean: 0, curl: 0, tilt: 4, neck: 0, yaw: 0.45, air: IN_BED, spin: -90, tucked: true, pitch: 0, turned: 0.4, ...(f.hLy > 380 && f.hRy > 380 ? { hLx: -30, hLy: 520, hRx: 50, hRy: 520 } : {}) };
}

export const ACTIONS = [
  'idle', 'talk', 'wave', 'walk', 'walk-sad', 'march', 'sneak', 'run', 'jump', 'nod', 'shake-head', 'shrug', 'point', 'point-up',
  'raise-hand', 'snap', 'point-self', 'laugh', 'shock', 'think', 'scratch-head', 'cry', 'dance', 'type', 'write', 'read', 'peer', 'scroll', 'sigh', 'yawn',
  'stretch', 'facepalm', 'clap', 'handshake', 'high-five', 'hug', 'kiss', 'cuddle', 'cheer', 'celebrate', 'sleep', 'drink', 'eat', 'crossed-arms',
  'hands-on-hips', 'hold-out', 'give', 'reach', 'pick-up', 'take', 'peel', 'press', 'open', 'put-down', 'drop', 'throw', 'catch',
  'carry', 'lift', 'push', 'pull', 'stir', 'chop', 'shake', 'knock', 'look-around', 'look-up', 'look-down', 'look-back', 'whisper',
  'shout', 'hide', 'shiver', 'flex', 'thumbs-up', 'salute', 'pray', 'bow', 'trip', 'collapse', 'sit', 'kneel', 'float', 'fall',
  'meditate', 'check-watch', 'lie', 'pet', 'ride',
  ...Object.keys(SKILLS).filter((k) => k !== 'stir' && k !== 'chop'),
];

const KEYS = Object.keys(REST).filter((k) => typeof REST[k as keyof Frame] === 'number') as Array<keyof Pose>;

/** Two poses in between. Hands travel on an arc, not a ruler line. */
export function between(a: Frame, b: Frame, k: number): Frame {
  if (k === 1) return b;
  const out = { ...(k > 0.35 ? b : a) } as Frame;
  for (const key of KEYS) out[key] = lerp(a[key], b[key], k);
  const arc = Math.sin(Math.min(1, Math.max(0, k)) * Math.PI);
  for (const [x, y] of [['hLx', 'hLy'], ['hRx', 'hRy']] as const) {
    const dx = b[x] - a[x];
    const dy = b[y] - a[y];
    // A hand going past the shoulder swings wide, or the elbow would fold up like a wing.
    const past = Math.max(0, Math.min(a[y], b[y]) < 330 && Math.max(a[y], b[y]) > 360 ? 1 : 0);
    out[x] += (x === 'hLx' ? -1 : 1) * Math.abs(dy) * arc * (past ? 0.34 : 0.13);
    out[y] -= Math.abs(dx) * arc * 0.05;
  }
  return out;
}

export function framed(action: string, feeling: string | undefined, u: number, dur?: number): Frame {
  const f = { ...REST, ...(FEELINGS[feeling ?? 'neutral'] ?? {}) };
  const a = act(action, u, dur);
  // An asked-for feeling shows through whatever the body is doing.
  const felt = feeling && feeling !== 'neutral' ? FEELINGS[feeling] ?? {} : {};
  const free = a.hLx === undefined && a.hRx === undefined && a.hLy === undefined && a.hRy === undefined && !a.zzz;
  const out = { ...f, ...(free ? STANCE[feeling ?? ''] ?? {} : {}), ...a } as Frame;
  for (const k of ['smile', 'knit', 'brow'] as const) if (felt[k] !== undefined) out[k] = lerp(a[k] ?? felt[k]!, felt[k]!, 0.6);
  for (const k of ['curl', 'lean', 'pitch', 'tilt'] as const) if (felt[k] !== undefined && a[k] !== undefined) out[k] = a[k]! + felt[k]! * 0.6;
  return out;
}

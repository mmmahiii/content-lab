/**
 * What people do beyond the everyday moves in poses.ts: jobs with a tool, instruments, sport,
 * getting ready, tricks. A skill says how the body moves, what is in the hand and how it is
 * held, and which end of it does the work; the stage manager (director.ts) finds the tool,
 * puts it in the hand and lands its working end on the thing it is used on.
 */
import type { Frame } from './poses';
import { clamp, lerp, smooth, type Pt } from './rig';

const s = Math.sin;
const c = Math.cos;
const TAU = Math.PI * 2;
/** 0..1..0 pulses, quick out and slow back. */
const beat = (u: number, hz: number) => {
  const k = (((u * hz) % 1) + 1) % 1;
  return k < 0.3 ? smooth(k / 0.3) : 1 - smooth((k - 0.3) / 0.7);
};
/** 0..1..0..1 back and forth, evenly. */
const swing = (u: number, hz: number) => 0.5 - 0.5 * c(u * hz * TAU);

/** How a tool is held at one moment, in its own units (base middle 0,0, up is negative). */
export interface Use {
  /** The point of it that sits in the front hand, or at `at`. */
  grip: Pt;
  /** Its lean, degrees clockwise for somebody facing right. */
  angle: number;
  mirror?: boolean;
  /** Worn or rested on the body instead of following the hand: where, on a body at rest. */
  at?: Pt;
  /** Drawn behind both hands. */
  under?: boolean;
  /** Where the hands go on it. */
  r?: Pt;
  l?: Pt;
  /** The end that does the work. */
  tip?: Pt;
}

export interface Skill {
  pose: (u: number, dur: number) => Partial<Frame>;
  /** What it is done with, when the scene doesn't say, and what else will do. */
  tool?: string;
  like?: string[];
  /** `k` is how big the tool is next to the person, `kind` what it is in the library. */
  use?: (u: number, k: number, kind: string) => Use;
  /** Done to a thing: which part of it, and how the working end moves about it. */
  on?: 'top' | 'over' | 'middle' | 'foot';
  path?: (u: number) => Pt;
  /** Where the working end is when there is nothing to do it to. */
  rest?: Pt;
  /** How far from the thing people stand, figure units. */
  gap?: number;
  /** The other hand steadies the thing. */
  steady?: Pt;
  /** It lands blows, `hit` seconds in the first one: the hand is where it has to be for that. */
  hit?: number;
  /** Needs the whole body in shot, or a look at the hands. */
  shot?: 'whole' | 'touch' | 'gesture' | 'strong';
  /** Both feet needed. */
  up?: boolean;
}

/** Hands and feet on the floor when the body is tipped over by `deg` about the hips. */
function tipped(deg: number, air: number): { hand: (dx: number, lift?: number) => Pt; foot: (dx: number, lift?: number) => Pt } {
  const a = (deg * Math.PI) / 180;
  // A point of the frame (feet line 800, x from the hips) as the tipped body sees it.
  const see = (x: number, y: number): Pt => {
    const dx = x;
    const dy = y - (520 - air);
    return [dx * c(a) + dy * s(a), 520 - dx * s(a) + dy * c(a)];
  };
  return { hand: (dx, lift = 0) => see(dx, 792 - lift), foot: (dx, lift = 0) => { const p = see(dx, 778 - lift); return [p[0], p[1] - 776]; } };
}

/** On hands and knees, or flat out on straight arms. */
function onAllFours(u: number, moving: number): Partial<Frame> {
  const deg = 72;
  const air = -122;
  const { hand, foot } = tipped(deg, air);
  const chest = 175 * s((deg * Math.PI) / 180);
  const w = s(u * 6.2) * moving;
  const l = c(u * 6.2) * moving;
  const hr = hand(chest + 30 + 46 * w, 26 * Math.max(0, l));
  const hl = hand(chest + 14 - 46 * w, 26 * Math.max(0, -l));
  const fr = foot(-126 - 40 * w, 6);
  const fl = foot(-112 + 40 * w, 6);
  return { spin: deg + 2 * s(u * 12.4) * moving, air: air + 5 * Math.abs(w), turned: 1, hRx: hr[0], hRy: hr[1], hLx: hl[0], hLy: hl[1], front: false, fRx: fr[0], fRy: fr[1], fLx: fl[0], fLy: fl[1], aR: 62, aL: 62, tilt: -64, yaw: 0.8, gx: 0.6, handL: 'flat', handR: 'flat', eR: -1, eL: -1 };
}

const FISTS: Partial<Frame> = { handL: 'fist', handR: 'fist' };

/** Long-handled things pushed over the floor, with both hands. */
function broomUse(u: number, k: number, long: number, reach: number, hz: number): Use {
  const q = s(u * hz * TAU);
  const angle = -(reach + 13 * q);
  const g = clamp(368 / c((angle * Math.PI) / 180) / k, 60, long - 60);
  return { grip: [0, -g], angle, l: [0, -Math.min(long - 8, g + 118 / k)], tip: [0, 0] };
}
/** Things poured out of: by the neck, or by the handle with the spout in front. */
const NECKED = new Set(['shopping-bag', 'box', 'bottle', 'wine-bottle', 'milk', 'juice', 'potion', 'flask', 'test-tube', 'can', 'tin', 'glass', 'wine-glass', 'mug', 'coffee', 'tea-cup', 'flour-bag', 'salt', 'jar', 'honey', 'perfume', 'pill-bottle', 'cocktail', 'popcorn', 'bowl', 'pot', 'pan', 'bucket', 'cauldron', 'blender', 'pet-bowl', 'paint-bucket', 'box', 'toothpaste']);
const SIZE: Record<string, [number, number]> = { 'shopping-bag': [160, 230], bottle: [64, 210], 'wine-bottle': [68, 260], milk: [96, 200], juice: [84, 150], potion: [110, 150], flask: [120, 170], 'test-tube': [40, 150], can: [70, 130], tin: [90, 90], glass: [70, 116], 'wine-glass': [84, 170], mug: [80, 100], coffee: [80, 150], 'tea-cup': [100, 70], 'flour-bag': [140, 190], salt: [50, 100], jar: [100, 130], honey: [90, 130], bowl: [170, 92], pot: [230, 170], pan: [230, 74], bucket: [150, 160], cauldron: [240, 200], blender: [130, 240], 'pet-bowl': [140, 60], 'paint-bucket': [140, 150], box: [220, 160] };

function pourUse(u: number, _k: number, kind: string): Use {
  const q = smooth(u / 0.55);
  if (NECKED.has(kind)) {
    const [w, h] = SIZE[kind] ?? [80, 150];
    return { grip: [0, -h * 0.42], angle: 118 * q + 3 * s(u * 5), tip: [w * 0.12, -h] };
  }
  if (kind === 'watering-can') return { grip: [-10, -150], angle: 40 * q + 3 * s(u * 4), tip: [104, -112] };
  if (kind === 'measuring-jug') return { grip: [56, -70], angle: 66 * q, mirror: true, tip: [-60, -146] };
  if (kind === 'hose') return { grip: [70, -84], angle: 34, tip: [108, -98] };
  return { grip: [0, -158], angle: 48 * q, tip: [88, -128] };
}

type Play = (u: number, k: number) => Use;
const strum = (u: number) => s(u * 15);
/** Instruments: where each sits on the body and where the hands go. */
const PLAYED: Record<string, Play> = {
  guitar: (u) => ({ at: [-26, 488], grip: [0, -74], angle: 62 + 2 * s(u * 3.8), under: true, r: [0, -286 + 26 * Math.sign(s(u * 2.1))], l: [16 * strum(u), -84] }),
  violin: (u) => ({ at: [34, 292], grip: [0, -14], angle: 80, under: true, r: [6, -226 + 10 * s(u * 5)], l: [70 + 54 * s(u * 5.2), -110] }),
  trumpet: (u) => ({ at: [56, 262 - 6 * Math.abs(s(u * 3))], grip: [-112, -56], angle: -8 + 4 * s(u * 3), r: [-8, -64], l: [-40, -20] }),
  saxophone: (u) => ({ at: [52, 262], grip: [-104, -318], angle: -4 + 5 * s(u * 3), under: true, r: [14, -130 + 6 * s(u * 13)], l: [-8, -216 + 6 * c(u * 11)] }),
  flute: (u) => ({ at: [40, 266], grip: [-126, -20], angle: 10 + 2 * s(u * 3), under: true, r: [44 + 4 * s(u * 13), -14], l: [-58 + 4 * c(u * 11), -14] }),
  harmonica: (u) => ({ at: [42 + 16 * s(u * 5), 268], grip: [0, -24], angle: 0, under: true, r: [66, -18], l: [-66, -18] }),
  accordion: (u) => ({ at: [10, 520], grip: [0, 0], angle: 3 * s(u * 3.2), under: true, r: [106 + 14 * s(u * 3.2), -96], l: [-106 - 14 * s(u * 3.2), -96] }),
  drum: (u) => ({ at: [30, 610], grip: [0, 0], angle: 0, under: true, r: [58, -214 - 46 * Math.max(0, s(u * 19))], l: [-52, -214 - 46 * Math.max(0, -s(u * 19))] }),
  tambourine: (u) => ({ grip: [0, -12], angle: 16 * s(u * 19) }),
  maracas: (u) => ({ grip: [0, -20], angle: 14 * s(u * 19) }),
  'game-controller': (u) => ({ at: [62, 452 + 4 * s(u * 9)], grip: [0, -50], angle: 7 * s(u * 4.4), under: true, r: [62, -40], l: [-62, -40] }),
};
export const playable = (kind: string): boolean => kind in PLAYED;

const slash = (u: number, period = 1.5) => {
  const v = u % period;
  const wind = smooth(v / 0.34);
  const go = smooth((v - 0.38) / 0.16);
  const back = smooth((v - 0.8) / (period - 0.84));
  return { wind: wind * (1 - back), go: go * (1 - back), hit: v > 0.38 && v < 0.6 };
};

export const SKILLS: Record<string, Skill> = {
  // ---- on their feet, nothing in hand ----
  kick: {
    up: true, shot: 'whole', gap: 150,
    pose: (u) => {
      const wind = smooth(u / 0.26);
      const go = smooth((u - 0.29) / 0.12);
      const back = smooth((u - 0.62) / 0.34);
      const p = (a: number, b: number, e: number) => lerp(lerp(lerp(a, b, wind), e, go), a, back);
      return { turned: 0.9, yaw: 0.8, gx: 0.7, gy: p(0.2, 0.7, 0.1), fRx: p(40, -96, 176), fRy: p(0, -76, -152), aR: p(0, 44, -34), fLx: p(-34, 0, -6), lean: p(0, 18, -36), drop: p(0, 16, 4), hLx: p(-74, 96, -110), hLy: p(543, 410, 420), hRx: p(78, -70, 96), hRy: p(542, 430, 480), ...FISTS, knit: -0.5, open: 0.25 * go * (1 - back), teeth: 1 };
    },
  },
  punch: {
    up: true, shot: 'whole', gap: 190,
    pose: (u) => {
      const n = Math.floor(u * 1.9) % 2;
      const jab = beat(u, 1.9);
      return { turned: 0.55, yaw: 0.75, gx: 0.8, drop: 16 + 6 * c(u * 12), fLx: -78, fRx: 84, lean: 8 + 22 * jab, hRx: 92 + (n ? 0 : 150 * jab), hRy: 292 + (n ? 0 : 30 * jab), hLx: 54 + (n ? 172 * jab : 0), hLy: 296 + (n ? 26 * jab : 0), front: true, ...FISTS, knit: -0.9, teeth: 1, open: 0.12 + 0.12 * jab, eR: 1.4, eL: 1.4 };
    },
  },
  twirl: {
    up: true, shot: 'whole',
    pose: (u) => ({ twirl: ((((u * 470) % 360) + 540) % 360) - 180, hLx: -176, hLy: 300, hRx: 180, hRy: 296, handL: 'open', handR: 'open', fRy: -30, fRx: 24, aR: 26, air: 8 + 8 * Math.abs(s(u * 8)), smile: 1, cheek: 0.6, open: 0.3, round: 0.1, curl: -10, tilt: 5 * s(u * 5) }),
  },
  backflip: {
    up: true, shot: 'whole',
    pose: (u) => {
      const v = u % 1.7;
      const dip = v < 0.32 ? s((v / 0.32) * Math.PI * 0.5) : v > 1.02 ? s(clamp((v - 1.02) / 0.3, 0, 1) * Math.PI) : 0;
      const q = clamp((v - 0.32) / 0.7, 0, 1);
      const tuck = s(q * Math.PI);
      return { spin: q > 0 && q < 1 ? -360 * smooth(q) : 0, air: 300 * tuck, drop: 70 * dip, turned: 0.8, fLy: -110 * tuck, fRy: -96 * tuck, fLx: -34 + 70 * tuck, fRx: 40 + 46 * tuck, hLx: lerp(-90, 60, tuck), hLy: lerp(q > 0 ? 160 : 470, 470, tuck), hRx: lerp(100, 110, tuck), hRy: lerp(q > 0 ? 150 : 470, 470, tuck), front: tuck > 0.4, smile: 0.9, open: 0.4 * tuck, ...FISTS };
    },
  },
  swim: {
    up: true, shot: 'whole',
    pose: (u) => {
      const a = u * 5.4;
      return { spin: 78 + 4 * s(a), air: 120 + 14 * s(u * 2.3), turned: 1, tilt: -44, yaw: 0.8, hRx: 40 + 178 * s(a), hRy: 345 - 178 * c(a), hLx: 20 - 178 * s(a), hLy: 345 + 178 * c(a), fRx: 30 + 34 * s(u * 13), fRy: -6, fLx: 4 - 34 * s(u * 13), fLy: -10, aL: 50, aR: 50, handL: 'flat', handR: 'flat', puff: 0.7, smile: 0.4, open: 0.05, gx: 0.6 };
    },
  },
  fly: {
    up: true, shot: 'whole',
    pose: (u) => ({ spin: 64 + 3 * s(u * 2.2), air: 330 + 24 * s(u * 2), turned: 1, tilt: -46, yaw: 0.85, hRx: 60, hRy: 146, handR: 'fist', hLx: -34, hLy: 500, handL: 'fist', fRx: 10, fRy: 8, fLx: 20 + 5 * s(u * 5), fLy: -46, aL: 50, aR: 52, curl: -12, gx: 0.8, knit: -0.3, smile: 0.6 }),
  },
  crawl: { up: true, shot: 'whole', pose: (u) => ({ ...onAllFours(u, 1), smile: 0, brow: 0.2 }) },
  'push-up': {
    up: true, shot: 'whole',
    pose: (u) => {
      const q = swing(u, 0.75);
      const deg = lerp(63, 79, q);
      const a = (deg * Math.PI) / 180;
      const air = -(280 - 280 * c(a) - 6);
      const { hand } = tipped(deg, air);
      const h = hand(175 * s(a) + 18);
      return { spin: deg, air, turned: 1, tilt: -52, yaw: 0.8, hRx: h[0], hRy: h[1], hLx: h[0] - 12, hLy: h[1], front: false, fRx: 14, fLx: -6, fRy: 0, fLy: 0, aR: -56, aL: -56, handL: 'flat', handR: 'flat', eR: -1, eL: -1, knit: -0.6, teeth: 1, open: 0.16 + 0.16 * q, sweat: true, gy: 0.4 };
    },
  },
  squat: {
    up: true, shot: 'whole',
    pose: (u) => { const q = swing(u, 0.6); return { drop: 118 * q, lean: 26 * q, turned: 0.6, fLx: -52, fRx: 70, hRx: 176, hRy: 350, hLx: 140, hLy: 356, front: true, handL: 'fist', handR: 'fist', knit: -0.5, teeth: 1, open: 0.2 * q, puff: 0.5 * (1 - q), sweat: true }; },
  },
  'star-jump': {
    up: true, shot: 'whole',
    pose: (u) => { const q = swing(u, 1.25); const a = (18 + 146 * q) * (Math.PI / 180); return { air: 46 * s(clamp(((u * 1.25) % 0.5) / 0.5, 0, 1) * Math.PI), hLx: -54 - 188 * s(a), hLy: 345 + 188 * c(a), hRx: 54 + 188 * s(a), hRy: 345 + 188 * c(a), fLx: -30 - 74 * q, fRx: 34 + 74 * q, handL: 'open', handR: 'open', smile: 0.7, open: 0.3, turned: 0, yaw: 0.1, sweat: true }; },
  },
  stomp: {
    up: true, shot: 'whole',
    pose: (u) => { const n = Math.floor(u * 1.7) % 2; const v = (u * 1.7) % 1; const up = v < 0.55 ? smooth(v / 0.4) : 1 - smooth((v - 0.55) / 0.12); const hit = v > 0.66 ? Math.exp(-(v - 0.66) * 14) : 0; return { fRy: n ? 0 : -120 * up, fLy: n ? -120 * up : 0, aR: n ? 0 : 10 * up, aL: n ? 10 * up : 0, drop: 8 * up + 16 * hit, squash: -0.03 * hit, hLx: -112, hLy: 500 - 40 * up, hRx: 116, hRy: 500 - 40 * up, ...FISTS, knit: -1, teeth: 1, smile: -0.7, open: 0.3, shL: 14, shR: 14, lean: 10 }; },
  },
  climb: {
    up: true, shot: 'whole', gap: 74,
    pose: (u) => { const a = s(u * 7); return { turned: 1, yaw: 0.6, pitch: -0.5, gy: -0.7, lean: 14, hRx: 104, hRy: 322 - 58 * a, hLx: 100, hLy: 322 + 58 * a, front: true, handL: 'grip', handR: 'grip', fRx: 74, fRy: -74 + 46 * a, fLx: 66, fLy: -74 - 46 * a, aR: -8, aL: -8, knit: -0.4, smile: 0.1 }; },
  },
  faint: {
    up: true, shot: 'whole',
    pose: (u) => {
      const sway = smooth(u / 0.45);
      const q = clamp((u - 0.45) / 0.55, 0, 1) ** 2;
      const land = u > 1 ? Math.exp(-(u - 1) * 9) * Math.abs(s((u - 1) * 16)) : 0;
      return { spin: -9 * sway - 80 * q + 5 * land, air: -232 * q + 10 * land, turned: 0.6, lid: 0.6 + 0.4 * sway, brow: 0.5, knit: 0.6, open: 0.25, round: 0.9, hRx: lerp(44, 74, q), hRy: lerp(168, 178, q), handR: 'flat', wR: -30, hLx: lerp(-120, -130, q), hLy: lerp(430, 380, q), handL: 'relax', fRx: lerp(40, 34, q), fLx: lerp(-30, -14, q) };
    },
  },
  slip: {
    up: true, shot: 'whole',
    pose: (u) => {
      const q = clamp(u / 0.48, 0, 1);
      const land = u > 0.48 ? Math.exp(-(u - 0.48) * 7) * Math.abs(s((u - 0.48) * 14)) : 0;
      return { spin: -86 * smooth(q), air: 200 * s(q * Math.PI) - 234 * q ** 2 + 16 * land, turned: 0.8, fRx: 150 * (1 - q * 0.7), fRy: -60 * (1 - q), fLx: 40 * (1 - q), hLx: -150, hLy: 250, hRx: 150, hRy: 210, handL: 'open', handR: 'open', wide: 1, brow: 1, open: 0.85, round: 0.7, lid: 0 };
    },
  },
  'back-away': {
    up: true, shot: 'whole',
    pose: (u) => { const a = u * 5.2; return { turned: 0.8, yaw: 0.85, gx: 0.9, lean: -22, hRx: 150, hRy: 350, hLx: 116, hLy: 366, front: true, handL: 'open', handR: 'open', oL: 180, oR: 180, kL: 1, kR: 1, fRx: 20 - 58 * s(a), fRy: -22 * Math.max(0, c(a)), fLx: -4 + 58 * s(a), fLy: -22 * Math.max(0, -c(a)), wide: 0.8, knit: 0.8, brow: 0.7, open: 0.2, teeth: 1, smile: -0.3, shL: 14, shR: 14 }; },
  },
  dab: { shot: 'gesture', pose: (u) => { const k = smooth(u / 0.2); return { hLx: lerp(-74, -206, k), hLy: lerp(540, 226, k), hRx: lerp(78, -58, k), hRy: lerp(540, 236, k), handL: 'flat', handR: 'fist', pitch: 0.7 * k, tilt: -16 * k, lean: -16 * k, lid: 0.8, front: false, drop: 10 * k + 5 * Math.abs(s(u * 6)), smile: 0.6 }; } },
  floss: { up: true, shot: 'whole', pose: (u) => { const a = u * 8.6; return { hip: -34 * s(a), hLx: -40 + 120 * s(a), hLy: 500, hRx: 40 + 120 * s(a), hRy: 500, front: s(a * 0.5) > 0, ...FISTS, drop: 10, smile: 0.8, lid: 0.3, tilt: 4 * s(a), eL: 0.6, eR: 0.6 }; } },

  // ---- faces and hands ----
  'blow-kiss': { shot: 'gesture', pose: (u) => { const v = u % 2.1; const q = smooth((v - 0.42) / 0.3) * (1 - smooth((v - 1.5) / 0.5)); return { hRx: lerp(30, 176, q), hRy: lerp(268, 268, q), handR: 'flat', oR: lerp(180, 110, q), kR: 1, wR: 0, lid: 0.35 + 0.4 * (1 - q), round: 1, open: 0.12, smile: 0.5, cheek: 0.4, tilt: 7, brow: 0.5, lean: 8 * q, hLx: -62, hLy: 532, handL: 'fist' }; } },
  wink: { shot: 'strong', pose: (u) => ({ wink: s(clamp(((u % 1.8) - 0.2) / 0.55, 0, 1) * Math.PI) ** 0.5, smile: 0.95, cheek: 0.35, tilt: 8, brow: 0.35, hRx: 120, hRy: 372, handR: 'point', oR: 150, kR: 0.6, hLx: -62, hLy: 532, handL: 'fist', yaw: 0.2 }) },
  'roll-eyes': { shot: 'strong', pose: (u) => { const a = clamp(((u % 1.9) - 0.1) / 1, 0, 1) * Math.PI; return { gx: -0.95 * c(a), gy: -1 * s(a), lid: 0.24, brow: 0.35 * s(a), pitch: -0.3 * s(a), tilt: 6 * c(a), smile: -0.45, hLx: 56, hLy: 424, hRx: -52, hRy: 412, handL: 'flat', handR: 'fist', front: true, shL: -6, shR: -6 }; } },
  'cover-ears': { shot: 'strong', pose: (u) => ({ hLx: -72, hLy: 214, hRx: 82, hRy: 212, handL: 'flat', handR: 'flat', oL: 172, oR: 188, kL: 1, kR: 1, lid: 0.95, knit: 0.8, teeth: 1, open: 0.2, smile: -0.7, shL: 22, shR: 22, curl: 12, tilt: 4 * s(u * 9), front: true }) },
  'cover-mouth': { shot: 'strong', pose: (u) => ({ hLx: -4, hLy: 272, hRx: 44, hRy: 268, handL: 'flat', handR: 'flat', oL: 200, oR: 160, kL: 0.8, kR: 0.8, front: true, wide: 0.9, brow: 0.9, lid: 0, knit: 0.4, shL: 14, shR: 14, lean: -8, air: 0, pitch: 0.05 * s(u * 5) }) },
  'cover-eyes': { shot: 'strong', pose: (u) => { const peek = smooth(((u % 2.6) - 1.1) / 0.25) * (1 - smooth(((u % 2.6) - 2.1) / 0.25)); return { hLx: -30, hLy: 214, hRx: 44 + 26 * peek, hRy: 212 + 34 * peek, handL: 'flat', handR: 'flat', oL: 186, oR: 172, kL: 1, kR: 1, front: true, knit: 0.7, smile: -0.4, teeth: 1, open: 0.16, shL: 18, shR: 18, curl: 12, lid: 0.2, gx: 0.5 }; } },
  beckon: { shot: 'gesture', pose: (u) => ({ hRx: 138, hRy: 346, handR: 'point', oR: 150 + 46 * s(u * 8), kR: 1, smile: 0.6, lid: 0.3, brow: 0.4, tilt: 6, lean: 6, hLx: -62, hLy: 532, handL: 'fist', gx: 0.7 }) },
  stop: { shot: 'gesture', pose: (u) => { const k = smooth(u / 0.16); return { hRx: lerp(90, 206, k), hRy: lerp(420, 290, k), handR: 'open', oR: 180, kR: 1, knit: -0.8, brow: -0.2, smile: -0.5, lean: 10 * k, hLx: -62, hLy: 532, handL: 'fist', yaw: 0.5, shR: 8 }; } },
  'wipe-sweat': { shot: 'strong', pose: (u) => { const q = swing(u, 0.55); return { hRx: lerp(-18, 86, q), hRy: 164 + 8 * q, handR: 'flat', wR: -50, sweat: true, lid: 0.55, open: 0.22, round: 0.8, smile: -0.1, curl: 10, knit: 0.4, tilt: 4, hLx: -62, hLy: 532, handL: 'fist' }; } },
  count: { shot: 'gesture', pose: (u) => { const n = Math.floor(u / 0.62); const v = (u % 0.62) / 0.62; return { hRx: 126, hRy: 236 - 14 * s(clamp(v / 0.4, 0, 1) * Math.PI), handR: (['point', 'two', 'three', 'four', 'open'] as const)[Math.min(4, n)], oR: 180, kR: 1, brow: 0.4, smile: 0.4, gx: 0.5, open: 0.1 + 0.16 * s(clamp(v / 0.5, 0, 1) * Math.PI), pitch: 0.12 * s(v * Math.PI), hLx: -62, hLy: 532, handL: 'fist' }; } },
  'tap-foot': { shot: 'whole', pose: (u) => ({ hLx: 56, hLy: 424, hRx: -52, hRy: 412, handL: 'flat', handR: 'fist', front: true, aR: -24 * beat(u, 2.6), fRx: 58, lid: 0.36, smile: -0.45, knit: -0.45, gx: 0.7 * s(u * 0.9), hip: -10, tilt: 4 }) },
  'bite-nails': { shot: 'strong', pose: (u) => ({ hRx: 48, hRy: 276 + 3 * s(u * 24), hLx: 2, hLy: 280 + 3 * s(u * 21), handL: 'pinch', handR: 'pinch', oL: 170, oR: 190, kL: 1, kR: 1, front: true, knit: 1, brow: 0.5, teeth: 1, open: 0.2 + 0.06 * s(u * 24), smile: -0.2, gx: 0.8 * Math.sign(s(u * 2.3)), shL: 18, shR: 18, curl: 10, wide: 0.3 }) },
  'hold-nose': { shot: 'strong', pose: (u) => ({ hRx: 38, hRy: 236, handR: 'pinch', oR: 175, kR: 1, hLx: -118 + 40 * s(u * 13), hLy: 280, handL: 'flat', oL: 180, kL: 0.8, lid: 0.55, knit: 0.6, smile: -0.9, lean: -18, puff: 0.7, tilt: -6 }) },
  listen: { shot: 'gesture', pose: (u) => ({ hRx: 94, hRy: 214, handR: 'flat', oR: 196, kR: 1, tilt: 9, lean: 22, gx: 0.95, brow: 0.5, open: 0.08, smile: 0, yaw: 0.35, hLx: -62, hLy: 532, handL: 'fist', hip: 3 * s(u) }) },
  shush: { shot: 'strong', pose: (u) => ({ hRx: 40, hRy: 292, handR: 'point', oR: 184, kR: 1, round: 1, open: 0.09, brow: 0.35, knit: -0.2, lean: 12, tilt: 4 * s(u * 1.6), gx: 0.3, lid: 0.12, eR: 2 }) },
  'rub-hands': { shot: 'gesture', pose: (u) => { const q = s(u * 11); return { hLx: 14 + 9 * q, hLy: 412 + 7 * q, hRx: 40 - 9 * q, hRy: 408 - 7 * q, handL: 'flat', handR: 'flat', oL: 200, oR: 160, kL: 0.7, kR: 0.7, front: true, eL: 2, eR: 2, smile: 0.9, lid: 0.32, knit: -0.6, brow: 0.1, teeth: 1, open: 0.16, curl: 14, lean: 8, shL: 10, shR: 10 }; } },
  'rub-belly': { shot: 'gesture', pose: (u) => ({ hRx: 14 + 24 * c(u * 5), hRy: 474 + 16 * s(u * 5), handR: 'flat', front: false, smile: 1, cheek: 0.6, lid: 0.75, tilt: 5, lean: -8, curl: -4, hLx: -84 }) },
  'chef-kiss': { shot: 'strong', pose: (u) => { const v = u % 2; const q = smooth((v - 0.5) / 0.18); return { hRx: lerp(44, 150, q), hRy: lerp(272, 250, q), handR: q > 0.3 ? 'open' : 'pinch', oR: lerp(170, 200, q), kR: 1, lid: 1, cheek: 0.5, round: q < 0.4 ? 1 : 0.2, open: 0.12 + 0.2 * q, smile: 0.9, brow: 0.6, tilt: 4 + 5 * q, pitch: -0.2 * q, lean: -6 * q }; } },
  'air-quotes': { shot: 'gesture', pose: (u) => { const q = beat(u, 2.2); return { hLx: -112, hLy: 236, hRx: 118, hRy: 234, handL: 'two', handR: 'two', oL: 180 - 34 * q, oR: 180 + 34 * q, kL: 1, kR: 1, smile: -0.1, lid: 0.36, brow: 0.5, tilt: 5 * s(u * 2), open: 0.14 + 0.1 * q }; } },
  peace: { shot: 'gesture', pose: (u) => ({ hRx: 108, hRy: 214, handR: 'two', oR: 190 + 5 * s(u * 6), kR: 1, smile: 1, cheek: 0.4, tilt: 7, hip: -8, wink: s(clamp(((u % 2.4) - 0.5) / 0.6, 0, 1) * Math.PI) ** 0.5, hLx: -62, hLy: 532, handL: 'fist', yaw: 0.2 }) },
  sneeze: { shot: 'strong', pose: (u) => { const v = u % 2.1; const build = smooth(v / 0.7) * (v < 0.78 ? 1 : 0); const out = v > 0.76 ? Math.exp(-(v - 0.76) * 3.4) : 0; return { pitch: -0.7 * build + 0.8 * out, lean: -18 * build + 46 * out, curl: -12 * build + 24 * out, lid: 0.35 + 0.4 * build + 0.65 * out, open: 0.5 * build + 0.7 * out, round: 0.8, teeth: out, knit: 0.5, brow: 0.6 * build, hRx: lerp(84, 46, out), hRy: lerp(500, 262, out), handR: 'flat', hLx: lerp(-60, -6, build * 0.4 + out * 0.6), hLy: lerp(500, 272, build * 0.4 + out * 0.6), handL: 'flat', front: true, shL: 16 * build, shR: 16 * build }; } },
  cough: { shot: 'strong', pose: (u) => { const q = beat(u, 1.9); return { hRx: 46, hRy: 276, handR: 'fist', oR: 190, kR: 0.7, curl: 10 + 16 * q, pitch: 0.2 + 0.4 * q, lid: 0.5 + 0.5 * q, open: 0.4 * q, round: 0.6, knit: 0.6, smile: -0.4, hLx: -20, hLy: 420, handL: 'flat', front: true, shL: 10 * q, shR: 10 * q }; } },
  'hands-on-head': { shot: 'strong', pose: (u) => ({ hLx: -66, hLy: 136, hRx: 76, hRy: 134, handL: 'flat', handR: 'flat', oL: 200, oR: 160, kL: 0.9, kR: 0.9, eL: 1, eR: 1, knit: 0.8, brow: 0.9, wide: 0.7, open: 0.45, round: 0.6, smile: -0.3, tilt: 5 * s(u * 1.8), hip: 6 * s(u * 1.8), lid: 0 }) },
  'pull-hair': { shot: 'strong', pose: (u) => ({ hLx: -70 + 5 * s(u * 27), hLy: 122, hRx: 80 + 5 * s(u * 27), hRy: 120, ...FISTS, knit: -1, teeth: 1, open: 0.55, round: 0.1, smile: -0.8, lid: 0.7, curl: 14, tilt: 7 * s(u * 7), shL: 16, shR: 16 }) },
  'bang-head': { shot: 'strong', gap: 150, pose: (u) => { const q = beat(u, 1.3); return { lean: 40 + 26 * q, curl: 34 + 44 * q, pitch: 0.9, lid: 1, knit: 0.7, smile: -0.7, hRx: 128, hRy: 440, hLx: 70, hLy: 444, front: true, ...FISTS, turned: 0.6 }; } },
  juggle: { shot: 'whole', pose: (u) => ({ hLx: -74 + 12 * c(u * 7.5), hLy: 446 + 26 * s(u * 7.5), hRx: 84 - 12 * c(u * 7.5), hRy: 446 - 26 * s(u * 7.5), handL: 'open', handR: 'open', oL: 90, oR: 270, kL: 0.6, kR: 0.6, front: true, pitch: -0.35, gy: -0.8, gx: 0.6 * s(u * 7.5), brow: 0.6, smile: 0.7, open: 0.15, yaw: 0 }) },
  blow: { shot: 'strong', gap: 190, like: ['bubble-wand', 'party-popper'], pose: (u) => { const inn = smooth(u / 0.4); const out = smooth((u - 0.42) / 0.16); return { lean: -14 * inn + 44 * out, pitch: -0.25 * inn + 0.45 * out, puff: inn, round: 1, open: 0.02 + 0.13 * out, lid: 0.25 + 0.3 * out, brow: 0.5, curl: -8 * inn + 14 * out, hLx: -70, hLy: 540, turned: 0.6, yaw: 0.8, gx: 0.7, smile: 0 }; }, use: () => ({ grip: [0, -24], angle: -6, tip: [0, -146] }) },
  'skip-rope': { up: true, shot: 'whole', pose: (u) => { const v = (u * 1.7) % 1; return { air: 60 * s(clamp((v - 0.25) / 0.6, 0, 1) * Math.PI), drop: 10 * (v < 0.25 ? s((v / 0.25) * Math.PI) : 0), hLx: -138, hLy: 480 + 8 * s(u * 10.7), hRx: 142, hRy: 478 + 8 * s(u * 10.7), ...FISTS, smile: 0.8, cheek: 0.3, turned: 0, yaw: 0.1 }; } },
  hula: { up: true, shot: 'whole', pose: (u) => ({ hip: 30 * s(u * 8), lean: -12 * s(u * 8), hLx: -150, hLy: 300, hRx: 154, hRy: 296, handL: 'open', handR: 'open', smile: 0.9, cheek: 0.4, drop: 8, tilt: 5 * s(u * 8), turned: 0 }) },

  // ---- phones and cameras ----
  'phone-call': { tool: 'phone', like: ['old-phone'], shot: 'gesture', pose: (u) => { const on = s(u * 1.3) > -0.35; return { hRx: 92, hRy: 238, handR: 'grip', eR: 1, tilt: 7, hLx: on ? -110 - 14 * s(u * 3) : -62, hLy: on ? 440 - 20 * s(u * 3) : 532, handL: on ? 'open' : 'fist', wL: on ? 30 : 0, open: on ? 0.08 + 0.26 * Math.abs(s(u * 9.4)) : 0, round: 0.4, brow: 0.3 + 0.2 * s(u * 1.3), gx: -0.4 + 0.4 * s(u * 0.8), yaw: 0.1, hip: 6 * s(u * 0.9) }; }, use: () => ({ grip: [0, -52], angle: -8, tip: [0, -130] }) },
  selfie: { tool: 'phone', like: ['camera'], shot: 'gesture', pose: (u) => ({ hRx: 208 + 3 * s(u * 3), hRy: 214, handR: 'grip', oR: 170, kR: 0.6, lean: -14, tilt: 9, smile: 1, cheek: 0.45, brow: 0.4, gx: 0.8, gy: -0.2, yaw: 0.45, hLx: -92, hLy: 226, handL: 'two', oL: 172, kL: 1, hip: -10, open: 0.1, teeth: 1 }), use: () => ({ grip: [0, -44], angle: 10, tip: [0, -120] }) },
  photograph: { tool: 'camera', like: ['phone'], shot: 'gesture', pose: (u) => ({ hRx: 126, hRy: 284, hLx: 34, hLy: 296, handL: 'grip', handR: 'grip', front: true, wink: 1, smile: 0.2, yaw: 0.7, gx: 0.7, turned: 0.5, lean: 8, drop: 8 + 4 * s(u * 2), eL: 1.4, eR: 1.4, oL: 180, kL: 0.6 }), use: (_u, _k, kind) => (kind === 'camera' ? { grip: [46, -44], angle: 0, under: true, l: [-52, -34], tip: [0, -120] } : { grip: [0, -20], angle: 0, under: true, tip: [0, -120] }) },
  film: { tool: 'phone', like: ['camera'], shot: 'gesture', pose: (u) => ({ hRx: 172, hRy: 306, hLx: 58, hLy: 322, handL: 'grip', handR: 'grip', front: true, smile: 0.35, gx: 0.6, yaw: 0.6, turned: 0.4, lean: 5 * s(u * 1.1), brow: 0.25 }), use: (_u, _k, kind) => (kind === 'phone' ? { grip: [30, -10], angle: -90, under: true, l: [30, -124], tip: [0, -69] } : { grip: [46, -44], angle: 0, under: true, l: [-52, -34], tip: [0, -120] }) },

  // ---- round the house ----
  sweep: { tool: 'broom', like: ['mop', 'rake'], shot: 'whole', pose: (u) => { const q = s(u * 0.95 * TAU); return { hRx: 88 + 26 * q, hRy: 432, handR: 'grip', handL: 'grip', front: true, lean: 14 + 10 * q, hip: 8 * q, pitch: 0.45, gx: 0.5, gy: 0.8, turned: 0.45, smile: 0.1, fRx: 62, fLx: -40, eR: 1.6 }; }, use: (u, k, kind) => broomUse(u, k, kind === 'stick' ? 300 : 500, 20, 0.95) },
  vacuum: { tool: 'vacuum', shot: 'whole', pose: (u) => { const q = s(u * 0.7 * TAU); return { hRx: 128 + 44 * q, hRy: 444, handR: 'grip', lean: 14 + 14 * q, pitch: 0.4, gx: 0.6, gy: 0.8, turned: 0.6, hLx: -84, fRx: 70 + 10 * q, fLx: -44 }; }, use: () => ({ grip: [58, -356], angle: 0, tip: [90, 0] }) },
  dig: {
    tool: 'shovel', shot: 'whole', gap: 170, on: 'foot',
    pose: (u) => { const v = u % 1.7; const down = smooth(v / 0.4); const lift = smooth((v - 0.62) / 0.35); const toss = smooth((v - 0.98) / 0.2) * (1 - smooth((v - 1.3) / 0.38)); return { hRx: lerp(lerp(116, 146, down), 128, lift) + 50 * toss, hRy: lerp(lerp(420, 500, down), 420, lift) - 60 * toss, handR: 'grip', handL: 'grip', front: true, drop: 30 * down * (1 - lift), lean: 34 * down - 26 * lift, curl: 14, pitch: 0.5, gy: 0.8, gx: 0.7, turned: 0.75, knit: -0.5, teeth: 1, open: 0.12, sweat: true, fRx: 82, fLx: -50, eR: 1.4 }; },
    use: (u, k) => { const v = u % 1.7; const down = smooth(v / 0.4); const lift = smooth((v - 0.62) / 0.35); const toss = smooth((v - 0.98) / 0.2) * (1 - smooth((v - 1.3) / 0.38)); return { grip: [0, -206 / Math.max(0.7, k)], angle: lerp(lerp(-20, -14, down), -72, lift) - 34 * toss, l: [0, -338], tip: [0, 0] }; },
  },
  paint: { tool: 'paintbrush', like: ['paint-roller', 'crayons', 'pencil', 'pen'], shot: 'touch', gap: 214, on: 'middle', rest: [246, 262], path: (u) => [16 * s(u * 1.1) + 30 * s(u * 0.55), 62 * s(u * 4.4)], pose: () => ({ hRx: 176, hRy: 340, handR: 'grip', lean: 10, yaw: 0.75, gx: 0.7, smile: 0.35, brow: 0.2, turned: 0.45, hLx: -62, hLy: 532, handL: 'fist' }), use: (u, _k, kind) => (kind === 'paint-roller' ? { grip: [0, -44], angle: 64 + 9 * s(u * 4.4), tip: [0, -236] } : { grip: [0, -128], angle: -78 + 15 * s(u * 4.4), tip: [0, 0] }) },
  wipe: { tool: 'cloth', like: ['sponge', 'feather-duster', 'toilet-roll'], shot: 'touch', gap: 128, on: 'middle', rest: [196, 420], path: (u) => [44 * c(u * 6.4), 30 * s(u * 6.4)], pose: () => ({ hRx: 170, hRy: 400, handR: 'flat', lean: 14, gx: 0.7, gy: 0.4, pitch: 0.2, turned: 0.45, smile: 0.2 }), use: (u, _k, kind) => (kind === 'feather-duster' ? { grip: [0, -40], angle: 58 + 14 * s(u * 13), tip: [0, -200] } : { grip: [0, kind === 'sponge' ? -58 : -66], angle: 12 * c(u * 6.4), tip: [0, -40] }) },
  spray: { tool: 'spray-bottle', like: ['perfume', 'hose', 'fire-extinguisher'], shot: 'touch', gap: 236, on: 'middle', rest: [210, 330], pose: (u) => ({ hRx: 150, hRy: 372, handR: 'grip', lean: 8 + 4 * beat(u, 2), knit: -0.2, gx: 0.8, turned: 0.45, hLx: -62, hLy: 532, handL: 'fist' }), use: (u, _k, kind) => (kind === 'hose' ? { grip: [70, -84], angle: 20, tip: [108, -98] } : kind === 'fire-extinguisher' ? { grip: [2, -214], angle: -16 + 4 * beat(u, 3), tip: [50, -100] } : { grip: [2, -126], angle: -6 + 5 * beat(u, 2), tip: [60, -172] }) },
  iron: { tool: 'iron', shot: 'touch', gap: 140, on: 'top', rest: [170, 520], path: (u) => [62 * s(u * 2.7), 0], pose: () => ({ hRx: 140, hRy: 452, handR: 'grip', pitch: 0.4, gy: 0.8, gx: 0.6, lean: 14, turned: 0.45, hLx: 40, hLy: 470, handL: 'flat', front: true }), use: () => ({ grip: [10, -98], angle: 0, mirror: true, tip: [0, 0] }) },

  // ---- making and mending ----
  hammer: { tool: 'hammer', like: ['axe', 'spanner', 'drum-stick'], shot: 'touch', hit: 0.544, gap: 190, on: 'top', rest: [226, 500], pose: () => ({ hRx: 130, hRy: 420, handR: 'grip', lean: 12, gx: 0.7, gy: 0.6, pitch: 0.3, knit: -0.4, turned: 0.5, hLx: -40, hLy: 470, handL: 'fist' }), use: (u, _k, kind) => ({ grip: [0, kind === 'axe' ? -50 : -34], angle: 84 - 78 * (1 - beat(u + 0.22, 1.7)), tip: kind === 'axe' ? [30, -220] : [44, -168] }) },
  saw: { tool: 'saw', like: ['knife'], shot: 'touch', gap: 176, on: 'top', rest: [220, 500], path: (u) => [46 * s(u * 9), 8 * s(u * 0.8)], pose: (u) => ({ hRx: 130, hRy: 440, handR: 'grip', lean: 18 + 6 * s(u * 9), gx: 0.7, gy: 0.8, pitch: 0.4, turned: 0.5, knit: -0.5, teeth: 1, open: 0.08, hLx: 60, hLy: 460, handL: 'flat', front: true }), use: () => ({ grip: [-122, -50], angle: 14, tip: [40, -22] }) },
  drill: { tool: 'drill', like: ['screwdriver', 'spanner'], shot: 'touch', gap: 236, on: 'middle', rest: [260, 380], path: (u) => [2 * s(u * 60), 2 * c(u * 53)], pose: (u) => ({ hRx: 150, hRy: 380 + 1.5 * s(u * 60), handR: 'grip', lean: 20, knit: -0.6, teeth: 1, open: 0.1, gx: 0.8, turned: 0.6, hLx: 90, hLy: 410, handL: 'fist', front: true }), use: (u, _k, kind) => (kind === 'drill' ? { grip: [-52, -70], angle: 0, tip: [98, -112] } : { grip: [0, -44], angle: 90 + 10 * s(u * 5), tip: [0, -205] }) },
  fix: { tool: 'spanner', like: ['screwdriver', 'hammer', 'drill', 'sewing-needle'], shot: 'touch', gap: 170, on: 'middle', rest: [214, 430], pose: (u) => ({ hRx: 130, hRy: 430, handR: 'grip', lean: 20, knit: -0.4, gx: 0.7, gy: 0.5, turned: 0.5, tilt: 5 * s(u * 1.7), hLx: 70, hLy: 440, handL: 'flat', front: true, drop: 14 }), use: (u) => ({ grip: [0, -36], angle: 66 + 26 * s(u * 5), tip: [0, -170] }) },
  sew: { tool: 'sewing-needle', like: ['knitting-needles'], shot: 'touch', gap: 150, on: 'middle', rest: [206, 420], path: (u) => [30 * s(u * 1.6), 34 * s(u * 4.6)], pose: (u) => ({ hRx: 130, hRy: 420, handR: 'pinch', lean: 14, gx: 0.7, gy: 0.5, pitch: 0.3, turned: 0.45, tilt: 3 * s(u * 1.6), hLx: 66, hLy: 430, handL: 'pinch', front: true }), use: (u) => ({ grip: [0, -110], angle: 118 + 16 * s(u * 4.6), tip: [0, -2] }) },
  cut: { tool: 'scissors', like: ['knife'], shot: 'touch', gap: 160, on: 'middle', rest: [206, 420], path: (u) => [-24 + ((u * 26) % 60), 3 * s(u * 14)], pose: () => ({ hRx: 130, hRy: 420, handR: 'grip', lean: 10, gx: 0.7, gy: 0.5, pitch: 0.3, turned: 0.45, hLx: 66, hLy: 430, handL: 'pinch', front: true }), use: (u) => ({ grip: [0, -34], angle: 84 + 7 * s(u * 14), tip: [0, -170] }) },

  // ---- in the kitchen ----
  stir: { tool: 'spoon', like: ['whisk', 'ladle', 'spatula', 'chopsticks', 'paddle'], shot: 'touch', gap: 142, on: 'top', rest: [168, 520], path: (u) => [34 * c(u * 5.5), 22 + 7 * s(u * 5.5)], pose: (u) => ({ hRx: 146 + 24 * c(u * 5.5), hRy: 404 + 9 * s(u * 5.5), handR: 'grip', hLx: -84, pitch: 0.4, gx: 0.6, gy: 0.7, lean: 12, hip: 4 * s(u * 5.5), smile: 0.4, tilt: 3 * s(u * 2.7) }), use: (u) => ({ grip: [0, -34], angle: 178 + 13 * c(u * 5.5), tip: [0, -176] }) },
  whisk: { tool: 'whisk', like: ['spoon'], shot: 'touch', gap: 142, on: 'top', rest: [168, 520], path: (u) => [26 * c(u * 17), 26 + 7 * s(u * 17)], steady: [-74, 30], pose: (u) => ({ hRx: 146, hRy: 400, handR: 'grip', pitch: 0.4, gx: 0.6, gy: 0.7, lean: 14, shR: 3 * s(u * 17), smile: 0.2, knit: -0.2, handL: 'flat', hLx: 84, hLy: 450, front: true }), use: (u) => ({ grip: [0, -44], angle: 176 + 12 * c(u * 17), tip: [0, -190] }) },
  chop: { tool: 'knife', like: ['pizza-cutter', 'axe', 'scissors'], shot: 'touch', gap: 138, on: 'top', rest: [186, 520], steady: [-58, -4], path: (u) => [-26 + 20 * s(u * 0.9), 6 - 40 * (1 - beat(u, 3.4))], pose: () => ({ hRx: 132, hRy: 440, handR: 'grip', hLx: 66, hLy: 462, handL: 'fist', front: true, pitch: 0.55, gx: 0.6, gy: 0.8, lean: 14, turned: 0.45 }), use: (u, _k, kind) => (kind === 'pizza-cutter' ? { grip: [0, -150], angle: -18, tip: [0, 0] } : { grip: [0, -36], angle: 84 + 14 * (1 - beat(u, 3.4)) * -1, mirror: true, tip: [-16, -110] }) },
  decorate: { tool: 'piping-bag', like: ['paintbrush'], shot: 'touch', gap: 152, on: 'top', rest: [176, 500], path: (u) => [-40 + 80 * swing(u, 0.32), -8 + 5 * s(u * 9)], pose: () => ({ hRx: 146, hRy: 400, handR: 'grip', pitch: 0.5, gx: 0.6, gy: 0.8, lean: 16, drop: 8, turned: 0.45, hLx: 78, hLy: 440, handL: 'flat', front: true, smile: 0.25, lid: 0.15 }), use: (u) => ({ grip: [0, -150], angle: -20 + 5 * s(u * 2), tip: [0, 0] }) },
  spread: { tool: 'knife', like: ['spatula', 'spoon', 'paintbrush'], shot: 'touch', gap: 142, on: 'top', rest: [168, 520], path: (u) => [34 * s(u * 5), -6], pose: (u) => ({ hRx: 146, hRy: 420, handR: 'grip', pitch: 0.45, gx: 0.6, gy: 0.8, lean: 14, turned: 0.45, hLx: 74, hLy: 456, handL: 'pinch', front: true, smile: 0.3, tilt: 3 * s(u * 2.5) }), use: (u) => ({ grip: [0, -36], angle: 104 + 6 * s(u * 5), mirror: true, tip: [0, -150] }) },
  pour: { tool: 'measuring-jug', like: ['kettle', 'bottle', 'wine-bottle', 'milk', 'juice', 'watering-can', 'bucket', 'potion', 'flask', 'coffee', 'bowl', 'pot', 'mug', 'glass', 'tea-cup', 'wine-glass', 'jar', 'vase', 'pan', 'oil', 'honey', 'ketchup', 'salt', 'teapot', 'cocktail', 'shopping-bag', 'flour-bag', 'popcorn', 'box'], shot: 'touch', gap: 206, on: 'over', rest: [210, 420], pose: (u) => ({ hRx: 150, hRy: lerp(420, 356, smooth(u / 0.4)), handR: 'grip', pitch: 0.4, gx: 0.7, gy: 0.7, lean: 8, shR: 8, turned: 0.45, hLx: -84, smile: 0.2 }), use: pourUse },
  water: { tool: 'watering-can', like: ['hose', 'bottle', 'measuring-jug'], shot: 'touch', gap: 216, on: 'over', rest: [226, 420], path: (u) => [16 * s(u * 1.8), 0], pose: () => ({ hRx: 150, hRy: 380, handR: 'grip', pitch: 0.35, gx: 0.7, gy: 0.6, lean: 8, turned: 0.45, hLx: -84, smile: 0.5, cheek: 0.2 }), use: pourUse },
  sprinkle: { like: ['salt'], shot: 'touch', gap: 168, on: 'over', rest: [184, 380], path: (u) => [22 * s(u * 3), 7 * s(u * 17)], pose: (u) => ({ hRx: 170 + 20 * s(u * 3), hRy: 340 + 7 * s(u * 17), handR: 'pinch', oR: 350, kR: 0.9, pitch: 0.35, gx: 0.7, gy: 0.6, smile: 0.5, brow: 0.3, tilt: 5, turned: 0.45 }), use: (u) => ({ grip: [0, -40], angle: 152 + 10 * s(u * 17), tip: [0, -98] }) },
  knead: { shot: 'touch', gap: 134, on: 'top', rest: [150, 520], pose: (u) => { const q = s(u * 5); return { hRx: 160, hRy: 470 + 10 * q, hLx: 110, hLy: 472 - 10 * q, handL: 'fist', handR: 'fist', front: true, lean: 24 + 10 * q, curl: 10, drop: 6 + 6 * q, pitch: 0.5, gx: 0.6, gy: 0.8, turned: 0.45, knit: -0.2, smile: 0.2 }; } },
  'roll-out': { tool: 'rolling-pin', shot: 'touch', gap: 150, on: 'top', rest: [150, 520], path: (u) => [30 * s(u * 3.6), -4], pose: (u) => ({ hRx: 180, hRy: 470, hLx: 60, hLy: 474, handL: 'grip', handR: 'grip', front: true, lean: 18 + 12 * s(u * 3.6), curl: 8, pitch: 0.45, gx: 0.5, gy: 0.8, turned: 0.35 }), use: () => ({ grip: [104, -23], angle: 0, under: true, l: [-104, -23], tip: [0, 0] }) },
  taste: { tool: 'spoon', like: ['ladle', 'fork', 'chopsticks'], shot: 'strong', pose: (u) => { const v = u % 2.6; const q = smooth(v / 0.5) * (1 - smooth((v - 1.5) / 0.6)); return { hRx: lerp(132, 126, q), hRy: lerp(450, 320, q), handR: 'grip', open: q > 0.9 && v < 0.75 ? 0.35 : 0.04, round: 0.6, lid: q > 0.9 ? 0.8 : 0.2, brow: 0.5 * q, tilt: 6 * q, smile: v > 0.9 ? 0.9 : 0.2, cheek: v > 0.9 ? 0.5 : 0, lean: 6 }; }, use: (u) => { const v = u % 2.6; const q = smooth(v / 0.5) * (1 - smooth((v - 1.5) / 0.6)); return { grip: [0, -44], angle: lerp(150, -56, q), tip: [0, -160] }; } },
  flip: { tool: 'pan', like: ['fried-egg-pan', 'baking-tray'], shot: 'whole', pose: (u) => { const v = u % 1.5; const q = v < 0.2 ? -smooth(v / 0.2) * 0.4 : beat((v - 0.2) / 1.3, 1); return { hRx: 128, hRy: 446 - 60 * q, handR: 'grip', lean: 6, gy: -0.5 * (v > 0.25 && v < 1 ? 1 : -1), pitch: v > 0.25 && v < 1 ? -0.3 : 0.25, brow: 0.5, smile: 0.6, open: 0.15, turned: 0.35, hLx: -62, hLy: 532, handL: 'fist', drop: 6 * Math.max(0, -q) }; }, use: (u) => { const v = u % 1.5; const q = v < 0.2 ? -0.3 * smooth(v / 0.2) : beat((v - 0.2) / 1.3, 1); return { grip: [140, -50], angle: -9 * q, mirror: true, tip: [-30, -60] }; } },

  // ---- getting ready ----
  'brush-teeth': { tool: 'toothbrush', shot: 'strong', pose: (u) => ({ hRx: 166 + 9 * s(u * 21), hRy: 300, handR: 'grip', teeth: 1, open: 0.26, round: 0, smile: 0.4, lid: 0.3, tilt: 3 * s(u * 3), eR: 0.4, hLx: -62, hLy: 532, handL: 'fist', gx: 0 }), use: (u) => ({ grip: [0, -30], angle: -72 + 4 * s(u * 21), tip: [0, -150] }) },
  'comb-hair': { tool: 'comb', like: ['hairbrush'], shot: 'strong', pose: (u) => { const q = swing(u, 0.8); return { hRx: 122 - 10 * q, hRy: lerp(142, 250, q), handR: 'grip', tilt: -8 + 4 * q, lid: 0.35, smile: 0.4, gx: 0.3, hLx: -62, hLy: 532, handL: 'fist', eR: 1 }; }, use: (u, _k, kind) => ({ grip: [kind === 'comb' ? -14 : 0, -34], angle: -26 - 10 * s(u * 5), mirror: true, tip: [0, -120] }) },
  shave: { tool: 'razor', shot: 'strong', pose: (u) => ({ hRx: 118, hRy: lerp(300, 336, swing(u, 0.9)), handR: 'grip', tilt: -8, pitch: -0.3, puff: 0.3, smile: -0.1, gx: 0.4, hLx: -62, hLy: 532, handL: 'fist' }), use: () => ({ grip: [2, -40], angle: -48, mirror: true, tip: [4, -140] }) },
  'make-up': { tool: 'lipstick', like: ['hand-mirror'], shot: 'strong', pose: (u) => ({ hRx: 104 + 9 * s(u * 5), hRy: 318, handR: 'grip', round: 0.9, open: 0.14, lid: 0.3, brow: 0.5, tilt: 4, smile: 0.2, hLx: -62, hLy: 532, handL: 'fist', yaw: 0.1 }), use: () => ({ grip: [0, -36], angle: -46, tip: [0, -128] }) },
  'dry-hair': { tool: 'hairdryer', shot: 'strong', pose: (u) => ({ hRx: 176 + 8 * s(u * 4), hRy: 190 + 14 * s(u * 3), handR: 'grip', lid: 0.6, tilt: -10, smile: 0.3, hLx: -80, hLy: 150, handL: 'open', eR: 1 }), use: () => ({ grip: [4, -34], angle: 0, mirror: true, tip: [96, -116] }) },

  // ---- music and tricks ----
  play: { tool: 'guitar', like: Object.keys(PLAYED), shot: 'gesture', pose: (u) => ({ hRx: 150, hRy: 380 + 12 * s(u * 15), hLx: -30, hLy: 470, front: true, handL: 'grip', handR: 'grip', lid: 0.45, smile: 0.6, tilt: 6 * s(u * 3.8), hip: 9 * s(u * 3.8), drop: 6 * Math.abs(s(u * 3.8)), pitch: 0.12 + 0.1 * s(u * 7.6), brow: 0.2 }), use: (u, k, kind) => (PLAYED[kind] ?? PLAYED.guitar!)(u, k) },
  sing: { tool: 'microphone', like: ['hairbrush'], shot: 'gesture', pose: (u) => ({ hRx: 116, hRy: 352, handR: 'grip', open: 0.3 + 0.4 * Math.abs(s(u * 4.7)), round: 0.55, lid: 0.55 + 0.3 * s(u * 1.3), brow: 0.6, knit: 0.4, tilt: 7 * s(u * 2.1), hip: 12 * s(u * 3.4), hLx: -150 - 14 * s(u * 1.7), hLy: 330 - 50 * s(u * 1.7), handL: 'open', wL: 30, curl: -8, smile: 0.4 }), use: () => ({ grip: [0, -54], angle: -34, tip: [0, -160] }) },
  conduct: { tool: 'baton', like: ['wand', 'stick'], shot: 'gesture', pose: (u) => ({ hRx: 146 + 54 * s(u * 4.4), hRy: 250 + 46 * s(u * 8.8), handR: 'pinch', hLx: -146 - 54 * s(u * 4.4), hLy: 260 + 46 * s(u * 8.8 + 0.4), handL: 'open', lid: 0.6, brow: 0.5, smile: 0.3, tilt: 6 * s(u * 4.4), hip: 6 * s(u * 4.4), curl: -8 }), use: (u) => ({ grip: [0, -16], angle: 22 + 24 * s(u * 4.4), tip: [0, -190] }) },
  cast: { tool: 'wand', like: ['baton', 'stick', 'sparkler', 'spoon', 'magic-lamp'], shot: 'whole', gap: 330, pose: (u) => { const v = u % 2; const go = smooth((v - 0.5) / 0.14) * (1 - smooth((v - 1.5) / 0.4)); return { hRx: lerp(110 + 40 * c(u * 9), 206, go), hRy: lerp(210 + 40 * s(u * 9), 318, go), handR: 'grip', lean: 22 * go - 6, knit: -0.5, brow: 0.3, open: 0.35 * go, round: 0.7, smile: 0.4, hLx: -130, hLy: lerp(420, 330, go), handL: 'open', wL: 30, turned: 0.45, yaw: 0.7, gx: 0.8 }; }, use: (u) => { const v = u % 2; const go = smooth((v - 0.5) / 0.14) * (1 - smooth((v - 1.5) / 0.4)); return { grip: [0, -24], angle: lerp(-10 + 24 * s(u * 9), 84, go), tip: [0, -190] }; } },
  toast: { tool: 'wine-glass', like: ['glass', 'cocktail', 'mug', 'bottle', 'juice', 'can', 'tea-cup', 'coffee'], shot: 'gesture', pose: (u) => ({ hRx: 168, hRy: 268 - 10 * beat(u, 0.9), handR: 'grip', smile: 1, cheek: 0.4, brow: 0.5, open: 0.25, round: 0.1, lean: 8, tilt: 5, hLx: -62, hLy: 532, handL: 'fist', gx: 0.5 }), use: (u, _k, kind) => { const h = (SIZE[kind] ?? [80, 130])[1]; return { grip: [0, -h * 0.42], angle: 8 + 5 * s(u * 3), tip: [0, -h] }; } },

  // ---- sport ----
  swing: {
    tool: 'baseball-bat', like: ['tennis-racket', 'golf-club', 'golf', 'sword', 'axe', 'hammer', 'stick', 'umbrella', 'walking-stick', 'net', 'paddle'], up: true, shot: 'whole', gap: 250,
    pose: (u) => { const { wind, go } = slash(u); const p = (a: number, b: number, e: number) => lerp(lerp(a, b, wind), e, go); return { hRx: p(70, -40, 190), hRy: p(410, 262, 330), hLx: p(48, -52, 172), hLy: p(424, 286, 348), handL: 'grip', handR: 'grip', front: true, turned: 0.7, yaw: 0.8, gx: 0.8, lean: p(0, -20, 34), hip: p(0, -16, 22), fRx: 86, fLx: -70, drop: 14, knit: -0.7, teeth: 1, open: 0.2 * go }; },
    use: (u, _k, kind) => { const { wind, go } = slash(u); if (kind === 'golf-club' || kind === 'golf') return { grip: [0, kind === 'golf' ? -150 : -372], angle: lerp(lerp(-22, 112, wind), -120, go), tip: [0, 0] }; const g = kind === 'sword' ? -34 : kind === 'tennis-racket' ? -40 : -40; return { grip: [0, g], angle: lerp(lerp(24, -58, wind), 104, go), tip: [0, -250] }; },
  },
  'work-out': { tool: 'dumbbell', like: ['kettlebell', 'barbell', 'bottle'], shot: 'whole', pose: (u) => { const q = swing(u, 0.62); return { hRx: lerp(112, 128, q), hRy: lerp(528, 330, q), handR: 'grip', eR: 2, knit: -0.7, teeth: 1, open: 0.14 + 0.1 * q, puff: 0.4 * (1 - q), hLx: -62, hLy: 532, handL: 'fist', sweat: true, lean: -8 * q, shR: 8 * q }; }, use: (_u, _k, kind) => (kind === 'kettlebell' ? { grip: [0, -110], angle: 0, tip: [0, 0] } : kind === 'bottle' ? { grip: [0, -90], angle: 90, tip: [0, 0] } : { grip: [0, kind === 'barbell' ? -75 : -35], angle: 0, tip: [0, 0] }) },
  fish: { tool: 'fishing-rod', like: ['net'], shot: 'whole', pose: (u) => { const tug = u % 3 > 2.2 ? s((u % 3) * 26) : 0; return { hRx: 134, hRy: 428 + 6 * tug, hLx: 88, hLy: 470, handL: 'grip', handR: 'grip', front: true, lean: -6 + 7 * tug, gx: 0.9, gy: 0.4, yaw: 0.75, turned: 0.6, lid: tug ? 0 : 0.35, wide: tug ? 0.7 : 0, brow: tug ? 0.8 : 0, smile: 0.2 }; }, use: (u) => ({ grip: [-120, -70], angle: 6 + 3 * s(u * 1.6) + (u % 3 > 2.2 ? 5 * s((u % 3) * 26) : 0), l: [-138, -24], tip: [160, -470] }) },
  row: { tool: 'paddle', like: ['stick'], shot: 'whole', pose: (u) => { const q = s(u * 3.4); return { hRx: 128 + 34 * q, hRy: 404 + 26 * c(u * 3.4), hLx: 60 + 30 * q, hLy: 330, handL: 'grip', handR: 'grip', front: true, lean: 14 * q, turned: 0.6, knit: -0.3, teeth: 1, open: 0.1 }; }, use: (u) => ({ grip: [0, -220], angle: -14 - 24 * s(u * 3.4), l: [0, -330], tip: [0, 0] }) },
  light: { tool: 'match', like: ['candle', 'torch'], shot: 'touch', gap: 190, on: 'top', rest: [220, 420], pose: () => ({ hRx: 150, hRy: 400, handR: 'pinch', lean: 8, gx: 0.7, gy: 0.5, pitch: 0.2, turned: 0.45, smile: 0.2, brow: 0.3 }), use: () => ({ grip: [0, -20], angle: 66, tip: [0, -140] }) },
};

/** What comes on a plate: cut with a knife, iced, buttered. */
export const FOOD = new Set(('pizza pizza-slice burger sandwich bread toast cake cupcake cookie donut ice-cream egg potato fries tomato onion garlic carrot lemon apple banana avocado cheese salad drumstick sausage bacon pancakes pie croissant pretzel butter orange strawberry grapes watermelon pineapple broccoli corn mushroom chilli pepper cucumber lettuce pumpkin sushi taco steak chocolate dough fish turkey kebab dumplings prawn pear plum kiwi coconut peas beans ginger jelly gingerbread-man easter-egg').split(' '));
/** What a kitchen knife is no use for. */
export const FELLED = new Set(['tree', 'pine', 'palm', 'christmas-tree', 'apple-tree', 'orange-tree', 'lemon-tree', 'cherry-tree', 'money-tree']);

/** Which skill a thing is for, when all the scene says is that they use it. */
export const USED_FOR: Record<string, string> = Object.fromEntries(Object.entries(SKILLS).filter(([, k]) => k.tool).map(([name, k]) => [k.tool!, name]).reverse());

/** Something in the hand will do for this. */
export const suits = (action: string, kind: string): boolean => {
  const k = SKILLS[action];
  return !!k && (k.tool === kind || !!k.like?.includes(kind));
};

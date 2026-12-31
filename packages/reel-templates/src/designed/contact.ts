/**
 * One of two doing something to the other: who holds whom, and where that puts them, at any moment.
 *
 * Side by side, "Hulk slams Loki" was somebody lifting nothing beside somebody falling over
 * (REEL_0093). Everything here is a pure function: the actor's hand goes to a point, and whoever is
 * held hangs from wherever that hand really is.
 */
import { clamp, lerp, smooth, type Pt } from './toon/rig';

export const CONTACTS = ['hit', 'kick', 'push', 'grab', 'grab-by-leg', 'lift', 'carry', 'catch', 'throw', 'slam', 'drag', 'hug'] as const;
export type ContactKind = (typeof CONTACTS)[number];

/** Where the other one is. Lengths in the actor's heights, y up from the floor, `lean` 0 upright, 90 flat with the head away from the actor. */
export interface Held {
  /** Hangs from the hand by this part (0 the ankles, 1 the top of the head). None: stands or flies by itself at x, y. */
  by?: number;
  /** How far the hand has really got hold of them (0..1): until then they are where they stood. */
  k: number;
  x: number;
  y: number;
  lean: number;
  /** Their own height above the hand: whoever is carried lies on the arms, not in them. */
  over?: number;
}
export interface Hold { to?: Pt; left?: Pt; k: number; them: Held; /** Seconds since the last blow landed, and where. */ blow?: { since: number; x: number; y: number }; gone?: boolean }

/** How far apart they stand before anything happens, in the actor's heights. */
const APART: Record<ContactKind, number> = { hit: 0.33, kick: 0.34, push: 0.29, grab: 0.27, 'grab-by-leg': 0.3, lift: 0.34, carry: 0.34, catch: 0.2, throw: 0.34, slam: 0.32, drag: 0.36, hug: 0.2 };
/** One swing, floor to floor. */
export const SWING = 0.9;
/** When the blow lands, after it starts. */
const LANDS: Partial<Record<ContactKind, number>> = { hit: 0.16, kick: 0.4, push: 0.22 };

/** How much room it takes, in the actor's heights: from the actor's middle back, forward, and up. `q` = their height beside the actor's. */
export function roomOf(kind: ContactKind, q: number, stays = false): { back: number; ahead: number; up: number } {
  if (kind === 'slam') return { back: 0.22 + q * 0.97, ahead: 0.22 + q * 0.97, up: Math.max(1.04, 0.78 + q) };
  if (LANDS[kind] !== undefined) return { back: 0.26, ahead: stays ? APART[kind] + 0.26 * q : APART[kind] + 0.16 + q * 1.05, up: Math.max(1.04, q * 1.04) };
  if (kind === 'lift' || kind === 'throw') return { back: Math.max(0.27, q * 0.55), ahead: Math.max(APART[kind] + 0.25 * q, q * 0.55), up: Math.max(1.02 + q * 0.2, q * 1.04) };
  if (kind === 'carry' || kind === 'catch') return { back: Math.max(0.26, q * 0.5 - 0.1), ahead: 0.16 + q * 0.55, up: kind === 'catch' ? 1.2 : Math.max(1.04, q * 1.04) };
  if (kind === 'drag') return { back: 0.3, ahead: 0.24 + q, up: Math.max(1.04, q * 1.04) };
  // Swung up by the ankle they pass right out to the side, and Loki's horns went off the screen (REEL_0093).
  return { back: 0.27, ahead: kind === 'grab-by-leg' ? 0.32 + 0.8 * q : APART[kind] + 0.27 * q, up: Math.max(1.04, q * 1.04) };
}

/** Until the blow has landed there is no need to show where the other one ends up: the camera is this close, and backs off as they fall. */
export function closeUp(kind: ContactKind, q: number, u: number, stays = false): { by: number; ahead: number } | undefined {
  const lands = LANDS[kind];
  if (lands === undefined || stays) return undefined;
  const wide = roomOf(kind, q);
  const near = { back: 0.3, ahead: APART[kind] + 0.42 * q };
  const k = smooth((u - lands - 0.1) / 0.5);
  return { by: lerp(Math.min(1.45, (wide.back + wide.ahead) / (near.back + near.ahead)), 1, k), ahead: lerp((near.ahead - near.back) / 2, (wide.ahead - wide.back) / 2, k) };
}

/** Figure units (toon/poses.ts): 820 tall, the floor at 800, the front shoulder at about 55, 345. */
const round = (degrees: number, far = 212): Pt => [20 + far * Math.cos((degrees * Math.PI) / 180), 345 - far * Math.sin((degrees * Math.PI) / 180)];

/** The two of them `u` seconds after it starts (before that `u` is negative). */
export function holdAt(kind: ContactKind, u: number, q: number, stays = false): Hold {
  const stood: Held = { k: 0, x: APART[kind], y: 0, lean: 0 };
  const flat = 0.09 * q;
  if (kind === 'hug') return { k: 0, them: { ...stood, x: lerp(0.4, APART.hug, smooth((u + 0.1) / 0.35)) } };
  const lands = LANDS[kind];
  if (lands !== undefined) {
    const s = u - lands;
    if (s < 0) return { k: 0, them: stood };
    const blow = kind === 'push' ? undefined : { since: s, x: APART[kind] - 0.04, y: Math.min(0.62, 0.72 * q) };
    if (stays) return { k: 0, them: { ...stood, x: stood.x + 0.012 * Math.sin(s * 60) * Math.exp(-s * 7), lean: 4 * Math.exp(-s * 6) }, blow };
    const go = clamp(s / 0.5, 0, 1);
    const hop = Math.sin(go * Math.PI) * 0.12 * q + (s > 0.5 && s < 0.72 ? 0.03 * Math.sin(((s - 0.5) / 0.22) * Math.PI) : 0);
    return { k: 0, them: { ...stood, x: stood.x + 0.16 * (1 - (1 - go) ** 2), y: hop + flat * go, lean: 90 * go ** 0.8 }, blow };
  }
  const got = smooth(u / 0.3);
  if (kind === 'grab') {
    const to: Pt = [172, clamp(800 - 820 * (0.72 * q + 0.07 * got), 190, 540)];
    return { to, k: smooth((u + 0.2) / 0.25), them: { ...stood, by: 0.72, k: got, lean: 7 * Math.sin(u * 7) } };
  }
  if (kind === 'grab-by-leg') {
    // As high as it takes to get their head off the floor.
    const top = 800 - 820 * clamp(q * 1.04 + 0.05, 0.6, 0.86);
    const up = smooth((u - 0.1) / 0.4);
    return { to: [lerp(200, 178, up), lerp(560, top, up)], k: smooth((u + 0.15) / 0.25), them: { ...stood, by: 0.06, k: got, lean: 170 * smooth((u - 0.02) / 0.42) + 8 * Math.sin(u * 4.6) * up } };
  }
  if (kind === 'slam') {
    // Up and over, down on one side and then the other. Fast into the floor, slow to come away from it.
    const n = Math.max(0, Math.floor(u / SWING));
    const p = clamp(u / SWING - n, 0, 1);
    const w = clamp((p - 0.12) / 0.66, 0, 1) ** 2.1;
    const angle = (a: number) => (n % 2 ? lerp(232, -52, a) : lerp(-52, 232, a));
    const lag = clamp((p - 0.15) / 0.65, 0, 1) ** 2.3;
    const down = n % 2 ? 1 : -1;
    const since = p > 0.8 ? (p - 0.8) * SWING : n ? (p + 0.2) * SWING : -1;
    const hand = round(angle(w)); // and the knees go with it, right down to the floor
    const side = p > 0.8 ? down : -down;
    return {
      to: [hand[0], hand[1] + 210 * Math.max(0, -Math.sin((angle(w) * Math.PI) / 180) - 0.2)], k: smooth((u + 0.2) / 0.25),
      them: { ...stood, by: 0.05, k: got, lean: lerp(0, 90 - angle(lag), got) },
      ...(since >= 0 ? { blow: { since, x: side * (0.24 + q * 0.6), y: 0 } } : {}),
    };
  }
  if (kind === 'drag') return { to: [188, 560], k: smooth((u + 0.2) / 0.25), them: { ...stood, by: 0.05, k: got, lean: 130 * smooth(u / 0.35) + 2 * Math.sin(u * 9) } };
  if (kind === 'carry' || kind === 'catch') {
    const dip = 60 * Math.exp(-Math.max(0, u) * 5) * smooth(u / 0.08);
    const to: Pt = [168, 440 + dip];
    if (kind === 'catch' && u < 0) return { to, left: [70, 450], k: 0.95, them: { k: 0, x: 0.16 - 0.5 * q, y: 0.45 + 2.6 * u * u + flat, lean: 90 } };
    return { to, left: [70, 450 + dip], k: smooth((u + 0.2) / 0.25), them: { ...stood, by: 0.5, k: kind === 'catch' ? 1 : smooth(u / 0.45), lean: 90 * (kind === 'catch' ? 1 : smooth(u / 0.4)) + 3 * Math.sin(u * 3), over: 0.07 } };
  }
  // Up over the head, and for a throw on from there.
  const up = smooth(u / 0.5);
  const away = kind === 'throw' ? clamp((u - 0.75) / 0.16, 0, 1) : 0;
  const wind = kind === 'throw' ? smooth((u - 0.5) / 0.22) * (1 - away) : 0;
  const to: Pt = [lerp(120, 64, up) - 50 * wind + 150 * away, lerp(520, 132, up) + 90 * away];
  const them: Held = { ...stood, by: 0.5, k: up, lean: 90 * up + 3 * Math.sin(u * 5) * up, over: 0.08 };
  if (kind === 'throw' && u > 0.88) {
    const s = u - 0.88;
    return { to, left: [to[0] - 80, to[1] + 6], k: 1 - smooth((s - 0.15) / 0.4), them: { k: 0, x: 0.25 - 0.5 * q + 2.6 * s, y: 0.85 + 0.9 * s - 1.6 * s * s, lean: 90 + 420 * s }, gone: s > 1.2 };
  }
  return { to, left: [to[0] - 80, to[1] + 6], k: smooth((u + 0.2) / 0.25), them };
}

/** How far they can lean before their head, or their feet, go through the floor: a body `long` hung `high` up by the part `by`. */
export function onFloor(lean: number, high: number, long: number, by: number, thick: number): number {
  const over = (1 - by) * long; // from the hand to the head
  if (over <= 0) return lean;
  const l = ((lean % 360) + 540) % 360 - 180;
  const most = 90 + (Math.asin(clamp((high - thick) / over, -1, 1)) * 180) / Math.PI;
  return Math.abs(l) > most ? Math.sign(l) * most : l;
}

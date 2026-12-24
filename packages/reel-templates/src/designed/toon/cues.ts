/**
 * What the drawing would sound like, and exactly when: a mug lands on the floor, a hand reaches
 * the door, a shoe comes down. The stage already knows each of these moments, so the sound
 * (reels/sound.py) can land on the frame it happens instead of guessing from the script.
 */
import type { DesignedReelProps, Scene } from '../schema';
import { momentOf, sorted } from './acting';
import { brokenFor, kindOf, reachOf, setStage, type Stage, type StageObject } from './director';
import { PACE, STEPS } from './poses';
import { isStaged } from './Stage';
import { stepOf } from './Beast';
import { beastAt } from './zoo';

export interface Cue {
  /** Seconds into the scene. */
  at: number;
  /** A sound word the sound director knows. */
  what: string;
  /** How loud beside the others, 0..1. */
  loud: number;
}

const SOFT_GROUND = new Set(['park', 'field', 'forest', 'garden', 'camp', 'farm', 'beach', 'desert', 'snow', 'underwater', 'space', 'sky', 'dream']);
const PAPER = new Set(['note', 'paper', 'letter', 'envelope', 'receipt', 'poster', 'newspaper', 'map', 'ticket', 'calendar', 'photo', 'list', 'money']);
const GLASSY = new Set(['mug', 'glass', 'plate', 'bowl', 'tea-cup', 'wine-glass', 'jar', 'bottle', 'vase', 'cocktail', 'juice', 'honey', 'fishbowl', 'flask', 'test-tube', 'potion', 'perfume', 'measuring-jug', 'crystal-ball']);
const SWITCHES = new Set(['lamp', 'floor-lamp', 'desk-lamp', 'light-switch', 'torch', 'lantern']);
const DOORS = new Set(['door', 'fridge', 'wardrobe', 'cupboard', 'window', 'cooker', 'microwave']);
const SCREENS = new Set(['phone', 'tablet', 'calculator', 'remote', 'till', 'button', 'doorbell']);
const COINS = new Set(['coin', 'coins', 'piggy-bank', 'money-bag']);
const SOFT = new Set(['egg', 'snowball', 'pumpkin', 'watermelon', 'tomato', 'pie', 'cake', 'ice-cream', 'pizza-slice', 'cupcake', 'pancakes', 'burger', 'noodles']);
const HEAVY = 260;

const put = (kind: string): string => (PAPER.has(kind) ? 'paper' : GLASSY.has(kind) ? 'glass' : COINS.has(kind) ? 'coin' : 'set down');

function things(stage: Stage, o: StageObject, out: Cue[]): void {
  const kind = kindOf(o.layer);
  const big = Math.max(o.thing.w, o.thing.h) * o.k;
  o.segs.forEach((s, i) => {
    if (s.t <= 0 || s.t > stage.seconds) return;
    const before = o.segs[i - 1];
    if (s.kind === 'fall') {
      const drop = s.to[1] - s.from[1];
      if (drop < 60) return;
      const hit = s.t + Math.sqrt((2 * drop) / 5200);
      const breaks = brokenFor(o, hit + 0.01) !== undefined;
      out.push(SOFT.has(kind) ? { at: hit, what: 'splat', loud: 0.8 } : breaks ? { at: hit, what: 'smash', loud: 1 } : PAPER.has(kind) ? { at: hit, what: 'paper', loud: 0.4 } : { at: hit, what: big > HEAVY ? 'crash' : 'thud', loud: clamp01(0.45 + drop / 1600) });
    } else if (s.kind === 'held') {
      // Out of the wall, off the table, or from somebody else's hands.
      if (before) out.push({ at: s.t, what: PAPER.has(kind) ? 'paper' : before.kind === 'held' ? 'rustle' : put(kind), loud: before.kind === 'held' ? 0.35 : 0.5 });
    } else if (s.kind === 'glide') {
      out.push({ at: s.t + s.dur * (before?.kind === 'held' ? 0.9 : 0.1), what: before?.kind === 'held' ? put(kind) : 'slide', loud: 0.6 });
    } else if (s.kind === 'fly') {
      out.push({ at: s.t, what: 'throw', loud: 0.5 });
      if (s.to[0] > -200 && s.to[0] < 1280) out.push({ at: s.t + s.dur, what: PAPER.has(kind) ? 'paper' : 'thud', loud: 0.55 });
    } else if (s.kind === 'roll') {
      // It hops along, less and less.
      const hops = Math.min(s.dur, stage.seconds - s.t);
      for (let n = 1; (n * Math.PI) / 6.4 < hops; n++) out.push({ at: s.t + (n * Math.PI) / 6.4, what: 'land', loud: 0.4 * (s.steady ? 0.7 : (1 - (n * Math.PI) / 6.4 / s.dur) ** 2) });
    } else if (s.kind === 'drive') out.push({ at: s.t, what: 'pass', loud: 0.6 });
  });
  for (const c of o.changes) {
    if (c.t <= 0 || c.t > stage.seconds) continue;
    if (c.what === 'on' && SWITCHES.has(kind)) out.push({ at: c.t, what: 'switch', loud: 0.75 });
    else if (c.what === 'on' && DOORS.has(kind)) out.push({ at: c.t, what: c.to > 0.5 ? 'door' : 'door shut', loud: 0.7 });
    else if (c.what === 'on' && c.to > 0.5 && ['box', 'parcel', 'suitcase', 'envelope', 'laptop'].includes(kind)) out.push({ at: c.t, what: 'box open', loud: 0.6 });
    else if (c.what === 'shake' && ['phone', 'alarm-clock'].includes(kind)) out.push({ at: c.t, what: kind === 'phone' ? 'phone buzz' : 'alarm', loud: 0.7 });
    else if (c.what === 'alpha' && c.t > 0.1 && big < 700 && !kind.endsWith('-pen')) out.push({ at: c.t, what: c.to > 0.5 ? 'pop' : 'poof', loud: 0.4 });
  }
}

const clamp01 = (x: number) => Math.min(1, Math.max(0, x));

/** Moves that make their own noise, and how long after they start it comes. */
const NOISES: Record<string, Array<[number, string, number]>> = {
  jump: [[0.62, 'land', 0.6]],
  fall: [[0.5, 'crash', 0.8]],
  trip: [[0.35, 'thud', 0.7]],
  collapse: [[0.7, 'crash', 0.7]],
  catch: [[0.42, 'slap', 0.5]],
  sit: [[0.4, 'rustle', 0.45]],
  hug: [[0.3, 'rustle', 0.55]],
  cuddle: [[0.25, 'rustle', 0.45]],
  kiss: [[0.2, 'rustle', 0.35]],
  facepalm: [[0.24, 'slap', 0.45]],
  'high-five': [[0.42, 'clap', 0.8]],
  clap: [[0.2, 'clap', 0.6], [0.55, 'clap', 0.6], [0.9, 'clap', 0.6], [1.25, 'clap', 0.6]],
  eat: [[0.55, 'crunch', 0.6]],
  drink: [[0.7, 'sip', 0.5]],
  chop: [[0.3, 'chop', 0.7], [0.65, 'chop', 0.7], [1, 'chop', 0.7]],
};

function people(stage: Stage, ground: string, out: Cue[]): void {
  stage.actors.forEach((a, who) => {
    const late = Math.max(0, a.layer.delay ?? 0);
    const list = sorted(a.layer);
    list.forEach((act, i) => {
      const from = act.at + late;
      const to = Math.min(stage.seconds, (list[i + 1]?.at ?? stage.seconds) + late);
      const reach = reachOf(stage, who, act);
      const kind = reach?.id ? kindOf(stage.objects.find((o) => o.id === reach.id)?.layer ?? ({ thing: '' } as never)) : '';
      for (const [after, what, loud] of NOISES[act.action] ?? []) if (from + after < to) out.push({ at: from + after, what, loud });
      if (act.action === 'knock') for (const d of [0, 0.17, 0.34]) out.push({ at: (reach?.touch ?? from + 0.4) + d, what: 'knock', loud: 0.8 });
      if (act.action === 'write') out.push({ at: reach?.touch ?? from + 0.3, what: kind === 'blackboard' ? 'chalk' : kind === 'whiteboard' ? 'marker' : 'writing', loud: 0.55 });
      if (act.action === 'type') out.push({ at: reach?.touch ?? from + 0.3, what: 'typing', loud: 0.55 });
      if (['press', 'scroll'].includes(act.action) && reach && !SWITCHES.has(kind) && !DOORS.has(kind)) out.push({ at: reach.touch, what: PAPER.has(kind) ? 'paper' : SCREENS.has(kind) ? 'tap' : 'press', loud: 0.5 });
      // Shoes: one sound for each foot that comes down, for as long as they really walk.
      const hz = STEPS[act.action];
      if (hz && PACE[act.action]) {
        const loud = act.action === 'run' ? 0.55 : act.action === 'sneak' ? 0.12 : act.action === 'march' ? 0.5 : 0.34;
        for (let n = 1; ; n++) {
          const at = from + n / (2 * hz);
          if (at >= to || !momentOf(a.layer, at - late, stage.seconds).walking) break;
          out.push({ at, what: ground, loud: loud * (n % 2 ? 1 : 0.86) });
        }
      }
    });
  });
}

function animals(stage: Stage, ground: string, out: Cue[]): void {
  for (const a of stage.animals) {
    for (const s of a.steps) {
      if (s.t <= 0 || s.t > stage.seconds) continue;
      if (s.kind === 'leap') out.push({ at: s.t + s.dur, what: 'land', loud: 0.35 });
      if (s.kind === 'fly') out.push({ at: s.t, what: 'flap', loud: 0.5 });
    }
    // Paws and hooves: heavier animals are heard, a cat is not.
    const heft = a.c.family === 'four' ? (a.c.len + a.c.rc) * a.k : 0;
    if (heft < 190) continue;
    let was = 0;
    let last = -1;
    for (let t = 0; t < stage.seconds; t += 0.02) {
      const m = beastAt(a, t, stage.seconds);
      if (!m.f.stride || !m.f.hz) continue;
      const foot = Math.floor((2 * m.gone) / stepOf(a.c, m.f));
      if (foot !== was && t - last > 0.13) {
        out.push({ at: t, what: ground, loud: clamp01(0.1 + heft / 1600) });
        last = t;
      }
      was = foot;
    }
  }
}

export function cuesOf(scene: Scene, body?: string): Cue[] {
  if (!isStaged(scene)) return [];
  const stage = setStage(scene, body);
  const out: Cue[] = [];
  stage.objects.forEach((o) => things(stage, o, out));
  const ground = SOFT_GROUND.has(scene.background.world ?? '') ? 'soft step' : 'step';
  people(stage, ground, out);
  animals(stage, ground, out);
  const heard: Cue[] = [];
  for (const c of out.filter((q) => q.at >= 0 && q.at < scene.seconds - 0.05).sort((a, b) => a.at - b.at || b.loud - a.loud)) {
    // Two people in step, or five stars thrown at once, are one sound and not five.
    if (!heard.some((h) => h.what === c.what && c.at - h.at < (c.what === 'throw' || c.what === 'pop' ? 0.24 : 0.06))) heard.push(c);
  }
  return heard
    .map((c) => ({ at: Math.round(c.at * 1000) / 1000, what: c.what, loud: Math.round(c.loud * 100) / 100 }));
}

export const cuesFor = (props: Pick<DesignedReelProps, 'scenes' | 'direction'>): Cue[][] => props.scenes.map((s) => cuesOf(s, props.direction.style?.body));

export interface FilmShot {
  /** Seconds into the scene, and how the camera gets there: cut, glide, snap or whip. */
  at: number;
  enter: string;
}

/** The camera's shots in each scene that has a place or people in it, for filming it, or null
 * for scenes made only of words and graphics, which are always drawn. */
export function shotsFor(props: DesignedReelProps): Array<FilmShot[] | null> {
  return props.scenes.map((scene: Scene) =>
    isStaged(scene) ? setStage(scene, props.direction.style?.body).shots.map((s, i) => ({ at: i ? s.at : 0, enter: s.enter ?? 'cut' })) : null,
  );
}

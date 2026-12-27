/**
 * Blocking, before the camera rolls. A scene says who does what to what ("mum takes the mug
 * off the table"); this puts every object somewhere real (on the table, on the wall, on the
 * floor), and walks people over so that the hand can actually get there.
 */
import type { CharacterLayer, ObjectLayer, Scene } from '../schema';
import { momentOf, paceOf, sorted, worksLying, type Act } from './acting';
import type { Thing } from './kit';
import { LIBRARY, nameOf } from './library';
import { MOUNTS } from './mounts';
import { FALLS, ON_FEET, PACE } from './poses';
import { FELLED, SKILLS, suits } from './skills';
import { clamp } from './rig';

export const FLOOR = 1580;
export interface Prop {
  layer: ObjectLayer;
  thing: Thing;
  k: number;
  id: string;
  /** Someone walks in holding it. */
  hand?: string;
  /** Already exactly where it goes (one of many). */
  fixed?: boolean;
  /** Somebody gets on it, and who drives. */
  ridden?: boolean;
  rider?: string;
  driver?: CharacterLayer;
  /** One of the cast, whose body this is, and how far up it others can stand. */
  being?: number;
  up?: number;
  /** What it was put on. */
  on?: Prop;
  /** In it rather than on it. */
  inside?: boolean;
  /** Lying down on a table until somebody picks it up. */
  flat?: boolean;
  /** One of a pile on a table: where it lies in the pile. */
  heap?: { of: Prop; dx: number; dy: number };
  /** How wide the pile is that starts with this one. */
  span?: number;
}

const key = (s: string | undefined) => (s ?? '').trim().toLowerCase().replace(/[\s_]+/g, '-');

/** Furniture that things stand on, and how far up its height the surface is. */
const SURFACES: Record<string, number> = { table: 1, 'round-table': 1, desk: 1, counter: 1, nightstand: 1, drawers: 1, shelf: 0.5, stool: 1, chair: 0.5, 'office-chair': 0.5, armchair: 0.5, sofa: 0.5, bed: 0.5, 'hospital-bed': 0.5, bench: 0.55, box: 1, podium: 1, bookshelf: 1, 'empty-shelf': 1, cooker: 1, 'washing-machine': 1, 'market-stall': 0.42, 'flower-stall': 0.42, car: 1, fridge: 1, trolley: 0.62, 'climbing-rope': 0.42 };
/** Nobody stands a phone on its edge. What has something to say is still shown upright. */
export const LIES = new Set(['phone', 'tablet', 'paper', 'notebook', 'receipt', 'map', 'remote', 'pen', 'pencil', 'key', 'credit-card', 'letter', 'passport', 'ticket', 'scissors', 'ruler', 'spanner', 'screwdriver', 'toast', 'pizza', 'pizza-slice', 'steak', 'cookie', 'pancakes']);
/** Tied or stuck to what it is on, not balanced on top of it. */
const HANGS = new Set(['price-tag', 'label', 'name-badge', 'medal', 'ribbon', 'bow', 'sticker', 'gift-tag']);
/** How tall it looks lying down. */
export const FLAT = 0.36;
/** Open-topped things, and how far up their height the edge is. */
const RIMS: Record<string, number> = { trolley: 0.8, bath: 0.78, box: 1, bin: 1, 'waste-basket': 1, basket: 0.7, 'laundry-basket': 1, bucket: 0.8, cauldron: 0.95, pram: 0.63, wheelbarrow: 0.85, boat: 0.6, suitcase: 1, sled: 0.5, sink: 0.9, washbasin: 0.66, 'paddling-pool': 0.9, fishbowl: 0.7 };
export const rimOf = (thing: string) => RIMS[nameOf(thing) ?? ''];
export const surfaceOf = (thing: string) => SURFACES[nameOf(thing) ?? ''];

export const idOf = (l: ObjectLayer) => key(l.id) || key(l.thing);

export function findProp(props: Prop[], name: string | undefined): Prop | undefined {
  const id = key(name);
  if (!id) return undefined;
  const kind = nameOf(name);
  return props.find((p) => p.id === id) ?? props.find((p) => key(p.layer.thing) === id) ?? props.find((p) => kind !== undefined && nameOf(p.layer.thing) === kind) ?? props.find((p) => p.id.includes(id) || id.includes(p.id));
}

/** Read where they are, not picked up like a letter. */
const SCREENS = new Set(['laptop', 'monitor', 'tv', 'computer', 'whiteboard', 'blackboard', 'billboard', 'calendar', 'poster', 'picture', 'clock', 'road-sign', 'open-sign', 'till', 'door', 'window']);
export const staysPut = (p: { layer: ObjectLayer; thing: Thing }): boolean => p.thing.sits === 'wall' || SCREENS.has(nameOf(p.layer.thing) ?? '') || p.thing.h > 330 || p.thing.w > 340;

/** Things made for sitting on. */
export const SEATS = new Set(['sofa', 'armchair', 'car-seat', 'chair', 'office-chair', 'stool', 'bench', 'bare-bed']);

/** What people stand and work at. */
const WORKTOPS = new Set(['table', 'round-table', 'desk', 'counter', 'cooker', 'nightstand', 'drawers', 'washing-machine', 'market-stall', 'flower-stall']);

/** Where the parts of a place put together from words go (Anywhere.tsx). */
export const SET_SPOTS: Record<string, number> = { 'far-left': 40, left: 220, centre: 540, center: 540, middle: 540, right: 860, 'far-right': 1040 };
/** What floats, and how far out it is when the scene is on dry land with the sea behind it. */
const AFLOAT = new Set(['boat', 'ship', 'sailing-ship', 'submarine', 'canoe', 'buoy', 'oil-rig', 'iceberg', 'whale']);
const seaBehind = (scene: Scene): number | undefined => {
  const { world, made } = scene.background;
  if (world === 'beach') return 1290;
  return made && !made.indoor && made.beyond?.includes('sea') && !['water', 'deck', 'ice'].includes(made.ground ?? '') ? 1376 : undefined;
};

/** Stuck to the front of something: a button on the laptop's screen, a note on the fridge's front. */
const ON_ITS_FRONT = /-(screen|front|face|crack)$/;

/** Put every object somewhere it could really be. */
export function dress(scene: Scene, props: Prop[], feet: number): void {
  const front = scene.background.front && scene.background.front !== 'none' ? scene.background.front_y : undefined;
  const lead = scene.layers.find((l): l is CharacterLayer => l.kind === 'character');
  const tall = lead ? lead.h / 820 : 1;
  const done = new Set<Prop>();
  const sea = seaBehind(scene);
  if (sea !== undefined) {
    // Seen from the beach, the headland or the harbour wall, a ship is out at sea.
    for (const p of props) {
      if (p.being !== undefined || p.ridden || p.fixed || !AFLOAT.has(nameOf(p.layer.thing) ?? '')) continue;
      if (scene.layers.some((q) => q.kind === 'character' && (findProp(props, q.place) === p || (q.actions ?? []).some((a) => findProp(props, a.target) === p && !['wave', 'point', 'look-up', 'look-down', 'peer', 'shout', 'talk', 'photograph', 'cheer', 'idle'].includes(a.action))))) continue;
      // In a gap, not behind the lighthouse or somebody's back.
      const taken = [
        ...props.filter((q) => q !== p && !q.hand).map((q) => q.layer.x),
        ...scene.layers.filter((q): q is CharacterLayer => q.kind === 'character').map((q) => q.x + q.w / 2),
        ...(scene.background.made?.set ?? []).map((q) => (typeof q.at === 'number' ? q.at : SET_SPOTS[key(q.at)])).filter((x): x is number => x !== undefined),
      ];
      const asked = Number.isFinite(p.layer.x) && p.layer.x ? p.layer.x : 540;
      const room = (x: number) => Math.min(260, ...taken.map((q) => Math.abs(q - x)));
      p.layer.x = [asked, 160, 300, 430, 540, 660, 780, 920].reduce((best, x) => (room(x) > room(best) + 40 ? x : best), asked);
      p.layer.y = sea;
      p.k *= Math.min(0.62, 470 / (p.thing.w * p.k));
      p.fixed = true;
    }
  }
  // Stirred, iced, chopped: whoever does it stands up to it, sees over the top of it and keeps
  // their hands below their chin. So what it stands on comes no higher than their waist.
  const people = scene.layers.filter((l): l is CharacterLayer => l.kind === 'character' && !l.being);
  const worked = new Set<Prop>();
  for (const q of people) for (const a of q.actions ?? []) {
    const p = ['top', 'over'].includes(SKILLS[a.action]?.on ?? '') || a.action === 'taste' ? findProp(props, a.target) : undefined;
    if (p) worked.add(p);
  }
  for (const p of worked) {
    let under = p;
    for (let i = 0; i < 4 && key(under.layer.place) && !['floor', 'ahead'].includes(key(under.layer.place)); i++) {
      const next = findProp(props.filter((q) => q !== under), key(under.layer.place).replace(/^(in|on)-/, ''));
      if (!next) break;
      under = next;
    }
    const top = under.thing.h * under.k * (under.up ?? surfaceOf(under.layer.thing) ?? 1);
    const sat = people.some((q) => (q.actions ?? []).some((a) => a.action === 'sit') || findProp(props, key(q.place)) === under);
    if (under !== p && !sat && WORKTOPS.has(nameOf(under.layer.thing) ?? '') && top > 292 * tall) under.k *= Math.max(0.76, (292 * tall) / top);
  }
  const settle = (p: Prop, depth: number): void => {
    if (done.has(p) || depth > 4) return;
    done.add(p);
    if (p.fixed) return;
    const l = p.layer;
    const wide = p.thing.w * p.k;
    let where = key(l.place);
    if (where.startsWith('hand')) {
      p.hand = where.replace(/^hand-?(of-)?/, '') || 'lead';
      // In the hand of a potted plant a card is no bigger than the plant is.
      // A big box in somebody's arms leaves room to see what stands on the table behind it.
      const shown = props.some((q) => q !== p && surfaceOf(q.layer.thing) === undefined && !/^(|floor|wall|air|ahead|front|hand.*)$/.test(key(q.layer.place)));
      if (shown && wide > 215 * tall && !/giant|huge|massive|enormous/.test(p.id)) p.k *= (215 * tall) / wide;
      const by = findProp(props.filter((q) => q.being !== undefined), p.hand);
      if (by) p.k *= Math.min(1, (by.thing.h * by.k * 0.52) / (p.thing.h * p.k), (by.thing.h * by.k * 0.6) / (p.thing.w * p.k));
      return;
    }
    const base = !where || ['floor', 'wall', 'front', 'desk-front', 'air', 'ahead'].includes(where) ? undefined : findProp(props.filter((q) => q !== p), where);
    if (!base && !where) {
      if (Number.isFinite(l.y) && l.y > 0) {
        if ((p.thing.sits ?? 'stand') !== 'stand' || Math.abs(l.y - feet) < 90) return;
        // Something heavy never hangs in mid-air.
        if (p.thing.h * p.k > 330 || p.thing.w * p.k > 420) where = 'floor';
        else {
          const under = props.find((q) => q !== p && surfaceOf(q.layer.thing) !== undefined && Math.abs(q.layer.x - l.x) < (q.thing.w * q.k) / 2);
          if (under) where = under.id;
          else if (front === undefined && l.y < feet - 90 && !(l.moves ?? []).length) where = 'floor';
          else return;
        }
      } else where = p.thing.sits === 'wall' ? 'wall' : p.thing.sits === 'float' ? 'air' : 'floor';
    }
    const on = base ?? (['floor', 'wall', 'front', 'air', 'ahead'].includes(where) ? undefined : findProp(props.filter((q) => q !== p), where));
    if (on && /^in(side)?-/.test(where) && rimOf(on.layer.thing) !== undefined) {
      // Down inside it, with its top showing over the edge; clear of whoever is sitting in there.
      settle(on, depth + 1);
      const half = Math.max(0, (on.thing.w * on.k - wide) / 2 - 40 * on.k);
      const seat = on.ridden ? (on.layer.flip ? 1 : -1) * Math.sign(MOUNTS[nameOf(on.layer.thing) ?? '']?.seat[0] || -1) * -0.55 * half : 0;
      l.x = clamp(seat ? on.layer.x + seat : !Number.isFinite(l.x) || !l.x ? on.layer.x : l.x, on.layer.x - half, on.layer.x + half);
      l.y = Math.min(on.layer.y - 6, on.layer.y - on.thing.h * on.k * rimOf(on.layer.thing)! + p.thing.h * p.k * 0.42);
      p.on = on;
      p.inside = true;
      return;
    }
    if (!on && where === 'floor' && nameOf(l.thing) === 'sink' && LIBRARY.washbasin) {
      // Nobody washes up on the floor: with no counter under it, it is one on a stand.
      p.layer = { ...l, id: p.id, thing: 'washbasin' };
      p.thing = LIBRARY.washbasin;
      l.x = p.layer.x;
      p.layer.y = feet - 10;
      return;
    }
    if (on?.being !== undefined && HANGS.has(nameOf(l.thing) ?? '')) {
      // A price tag on a plant hangs at the side of its pot, under its face.
      settle(on, depth + 1);
      p.k *= Math.min(1, (on.thing.h * on.k * 0.2) / (p.thing.h * p.k));
      const face = on.thing.face;
      l.x = on.layer.x + (face?.half ?? on.thing.w * 0.42) * on.k + p.thing.w * p.k * 0.2;
      l.y = on.layer.y - on.thing.h * on.k * 0.02;
      p.on = on;
      p.fixed = true;
      return;
    }
    if (on && on.being === undefined && ON_ITS_FRONT.test(where) && !ON_ITS_FRONT.test(nameOf(on.layer.thing) ?? '') && !LIES.has(nameOf(on.layer.thing) ?? '')) {
      // A button sewn on "the laptop screen" is on the screen, not balanced along its top edge.
      settle(on, depth + 1);
      const h = on.thing.h * on.k;
      p.k *= Math.min(1, (h * 0.3) / (p.thing.h * p.k), (on.thing.w * on.k * 0.5) / wide);
      l.x = on.layer.x;
      l.y = on.layer.y - h * 0.58 + (p.thing.h * p.k) / 2;
      p.on = on;
      p.fixed = true;
      return;
    }
    if (on) {
      settle(on, depth + 1);
      const room = 452 * tall - on.thing.h * on.k * (on.up ?? surfaceOf(on.layer.thing) ?? 1);
      if (worked.has(p) && room > 60 && p.thing.h * p.k > room) p.k *= Math.max(0.64, room / (p.thing.h * p.k));
      const half = Math.max(0, (on.thing.w * on.k - (p.span ?? p.thing.w * p.k)) / 2 - 14);
      if (!Number.isFinite(l.x) || !l.x) l.x = on.layer.x;
      l.x = clamp(l.x, on.layer.x - half, on.layer.x + half);
      l.y = on.layer.y - on.thing.h * on.k * (on.up ?? surfaceOf(on.layer.thing) ?? 1);
      p.on = on;
      const watched = scene.layers.some((q) => q.kind === 'character' && (q.actions ?? []).some((a) => ['peer', 'read', 'scroll', 'look-down'].includes(a.action) && findProp(props, a.target) === p));
      p.flat = LIES.has(nameOf(l.thing) ?? '') && !l.says && !watched && surfaceOf(on.layer.thing) !== undefined && on.being === undefined;
      if (p.flat) l.y += 8;
      return;
    }
    if (where === 'front' && front !== undefined) l.y = front + 8;
    else if (where === 'wall') l.y = Number.isFinite(l.y) && l.y > 0 && l.y < feet - 330 * tall ? l.y : feet - 470 * tall;
    else if (where === 'air') l.y = Number.isFinite(l.y) && l.y > 0 ? l.y : feet - 760 * tall;
    // Nearer to us than the people: a table over somebody's knees, a counter they stand behind.
    else if (where === 'ahead') l.y = feet + 34;
    else l.y = feet + (p.being !== undefined ? 0 : p.thing.w * p.k > 330 ? -26 : SEATS.has(nameOf(l.thing) ?? '') ? -12 : p.thing.h * p.k > 260 * tall ? -10 : 4);
  };
  props.forEach((p) => settle(p, 0));
  // What stands in front of somebody never comes up over their face: a heap of chips that did
  // left a cook with no head.
  for (const p of props) {
    if (p.hand || p.fixed || p.being !== undefined || key(p.layer.place) !== 'front') continue;
    for (const q of people) {
      if (Math.abs(q.x + q.w / 2 - p.layer.x) > (p.thing.w * p.k) / 2 + 70 * tall) continue;
      const room = p.layer.y - (q.y + 330 * (q.h / 820));
      if (room > 40) p.k *= Math.min(1, Math.max(0.35, room / (p.thing.h * p.k)));
    }
  }

  // What stands on it comes along.
  const nudge = (p: Prop, by: number): void => {
    if (!by) return;
    p.layer.x += by;
    for (const q of props) if (q.on === p) nudge(q, by);
  };
  const standsOn = (p: Prop, q: Prop): boolean => { for (let o = p.on, i = 0; o && i < 5; o = o.on, i++) if (o === q) return true; return false; };
  // Nothing stands inside its neighbour: spread what shares a surface, a wall or the floor.
  const rows = new Map<string, Prop[]>();
  for (const p of props) {
    if (p.hand || p.fixed || key(p.layer.place) === 'ahead' || (p.layer.moves ?? []).some((m) => ['fly', 'drive', 'roll'].includes(m.do))) continue;
    const row = `${p.thing.sits ?? 'stand'}:${Math.round(p.layer.y / 60)}`;
    rows.set(row, [...(rows.get(row) ?? []), p]);
  }
  for (const row of rows.values()) {
    row.sort((a, b) => a.layer.x - b.layer.x);
    for (let pass = 0; pass < 4; pass++) {
      for (let i = 1; i < row.length; i++) {
        const a = row[i - 1]!;
        const b = row[i]!;
        const need = (((a.span ?? a.thing.w * a.k) + (b.span ?? b.thing.w * b.k)) / 2) * 0.94 + 8;
        const lack = need - (b.layer.x - a.layer.x);
        if (lack <= 0 || standsOn(a, b) || standsOn(b, a)) continue; // the toast stays on its plate
        // The lighter one makes room.
        const heavy = (a.thing.w * a.k) / (a.thing.w * a.k + b.thing.w * b.k);
        nudge(a, -lack * (1 - heavy));
        nudge(b, lack * heavy);
      }
    }
    for (const p of row) nudge(p, clamp(p.layer.x, -120, 1200) - p.layer.x);
  }
}

/** How far from the middle of the body the thing should be, in figure units. */
const GAP: Record<string, number> = { drop: 124, 'pick-up': 122, take: 128, catch: 130, reach: 150, peel: 132, lift: 118, press: 138, open: 128, knock: 128, write: 124, peer: 168, 'put-down': 124, throw: 420, point: 0, give: 250, handshake: 262, 'high-five': 250, hug: 152, kiss: 176, cuddle: 150, whisper: 180, pet: 150, stroke: 150, push: 120, pull: 130, sit: 0, type: 112, ...Object.fromEntries(Object.entries(SKILLS).filter(([, q]) => q.gap).map(([name, q]) => [name, q.gap!])) };
const BUSY = new Set(Object.keys(GAP));
const WITH_PEOPLE = new Set(['give', 'handshake', 'high-five', 'hug', 'kiss', 'cuddle', 'whisper']);
const CLOSE = new Set(['kiss', 'cuddle']);

/** Work that is chest high is done at arm's length, or the arm is all there is to see. Both in figure units. */
export const stepBack = (up: number): number => 62 * clamp((up - 320) / 110, 0, 1);

/** Get somebody to a spot by the time their next move starts: on foot if there is time, else they begin there. */
function bring(layer: CharacterLayer, acts: Act[], i: number, goal: number, seconds: number, touched: boolean): number {
  const a = acts[i]!;
  const unit = layer.h / 820;
  const from = i > 0 ? momentOf({ ...layer, actions: acts.slice(0, i) }, a.at, seconds).moved : 0;
  const far = goal - (layer.x + layer.w / 2 + from);
  const prev = acts[i - 1];
  if (Math.abs(far) < 14 * unit) return i;
  if (prev && PACE[prev.action]) {
    prev.to = goal;
    delete prev.facing;
    return i;
  }
  const free = prev ? a.at - Math.max(0, prev.at) : 0;
  if (!touched && free < 0.6) {
    layer.x += far;
    return i;
  }
  const time = clamp(Math.abs(far) / (260 * unit), 0.3, Math.max(0.3, free * 0.6));
  acts.splice(i, 0, { at: Math.max((prev?.at ?? 0) + 0.05, a.at - time), action: Math.abs(far) / time / unit > 420 ? 'run' : 'walk', to: goal, expression: prev?.expression });
  return i + 1;
}

/** Onto the bike, into the car: where the seat is, facing the way they are going. */
function mount(layer: CharacterLayer, acts: Act[], i: number, props: Prop[], seconds: number, touched: boolean): void {
  const a = acts[i]!;
  const p = findProp(props, a.target);
  const kind = MOUNTS[layer.perch?.mount ?? ''];
  if (!p || !kind) return;
  const here = p.layer.x;
  const way = a.to !== undefined && Math.abs(a.to - here) > 40 ? Math.sign(a.to - here) : a.facing ? (a.facing === 'left' ? -1 : 1) : p.layer.flip !== undefined ? (p.layer.flip ? -1 : 1) : layer.facing === 'left' ? -1 : 1;
  const off = way * (kind.seat[0] + (layer.perch!.side ?? 0)) * p.k;
  p.layer.flip = way < 0;
  a.facing = way < 0 ? 'left' : 'right';
  // Both of them in one car get to the same place.
  if (a.to !== undefined) a.to += off;
  if (!paceOf(layer, 'ride')) delete a.to;
  bring(layer, acts, i, here + off, seconds, touched);
}

/** Up a ladder, or on top of a box: how high, and the step across at the top. */
function scale(layer: CharacterLayer, acts: Act[], i: number, props: Prop[], seconds: number, touched: boolean, unit: number): number {
  const a = acts[i]!;
  const p = findProp(props, a.target);
  if (!p) return i;
  const now = i > 0 ? momentOf({ ...layer, actions: acts.slice(0, i) }, a.at, seconds).moved : 0;
  const side = Math.sign(p.layer.x - (layer.x + layer.w / 2 + now)) || (layer.facing === 'left' ? -1 : 1);
  // Whatever is worked on up there is right above it.
  const next = acts.slice(i + 1).find((b) => b.target && !PACE[b.action]);
  const job = next && findProp(props.filter((q) => q !== p), next.target);
  const top = p.thing.h * p.k * (p.up ?? surfaceOf(p.layer.thing) ?? 1);
  // A ladder, a tree or a cliff is climbed part of the way: they stay in the picture.
  const rungs = ['ladder', 'rope', 'tree', 'pine', 'palm', 'mountain', 'cliff', 'lamp-post'].includes(nameOf(p.layer.thing) ?? '') || top > 440 * unit;
  a.rise = rungs ? Math.min(top * 0.56, 400 * unit) : top;
  const gap = rungs ? 74 * unit : (p.thing.w * p.k) / 2 + 40 * unit;
  a.shift = side * (rungs ? 46 * unit : gap);
  if (job && !job.hand && !job.on && (job.thing.sits ?? 'stand') !== 'stand') {
    const feet = layer.y + 800 * unit - a.rise;
    const past = side * (rungs ? 130 : 158) * unit;
    job.layer.y = clamp(job.layer.y, feet - 640 * unit, feet - 540 * unit);
    p.layer.x = clamp(job.layer.x - past, 150, 930);
    job.layer.x = p.layer.x + past;
  }
  const at = bring(layer, acts, i, p.layer.x - side * gap, seconds, touched);
  a.facing = side < 0 ? 'left' : 'right';
  return at;
}

/** The alarm clock is dealt with from the pillow. */
const outOfBlankets = (a: Act, props: Prop[], bed: Prop | undefined): boolean => {
  const it = bed && ['punch', 'hammer', 'push', 'knock'].includes(a.action) ? findProp(props, a.target) : undefined;
  return !!it && !!bed && nameOf(it.on?.layer.thing) === 'nightstand';
};
const seated = (m: CharacterLayer): boolean => !!m.perch?.seat || sorted(m).some((a) => a.action === 'sit');

/** Walk people to what they are about to touch, facing the right way. */
export function block(actors: CharacterLayer[], ids: string[], props: Prop[], seconds: number, animals: Array<{ id: string; x: number; half: number }> = [], still = false): void {
  const bed = actors.some((m) => m.perch?.bed) ? props.find((p) => nameOf(p.layer.thing) === 'bed') : undefined;
  if (bed) {
    // Visitors stand on the far side of the bed, not in it.
    const ill = actors.find((m) => m.perch?.bed)!;
    for (const m of actors) {
      if (m.perch?.bed || m.being || m.place || Math.abs(m.x + m.w / 2 - bed.layer.x) > (bed.thing.w * bed.k) / 2 + 40) continue;
      m.y -= 40;
      const from = ill.x + ill.w / 2;
      const side = Math.sign(m.x + m.w / 2 - from) || 1;
      m.x = clamp(from + side * Math.max(Math.abs(m.x + m.w / 2 - from), 320), 130, 950) - m.w / 2;
    }
  }
  for (const m of actors) {
    // Lying down, a person is as wide as a sofa: head and feet both stay in the picture.
    if (!m.perch?.ground) continue;
    const unit = m.h / 820;
    const over = findProp(props, m.perch.under);
    const mid = m.x + m.w / 2;
    if (over) {
      const half = (over.thing.w * over.k) / 2;
      const side = Math.sign(mid - over.layer.x) || -1;
      m.facing = side < 0 ? 'left' : 'right';
      over.layer.x = clamp(over.layer.x, side < 0 ? 330 * unit + half : half - 60, side < 0 ? 1140 - half : 1080 - 330 * unit - half);
      // Their legs stick out; under a table there is room for all of them.
      m.x = over.layer.x + side * (half > 300 * unit ? half - 20 * unit : 0) - m.w / 2;
    } else {
      const way = m.facing === 'left' ? -1 : 1;
      m.x = (way > 0 ? clamp(mid, 480 * unit, 780) : clamp(mid, 300, 1080 - 480 * unit)) - m.w / 2;
    }
  }
  const homes = actors.map((m) => m.x + m.w / 2);
  const close: Array<{ a: CharacterLayer; b: CharacterLayer; at: number; gap: number }> = [];
  actors.forEach((layer, who) => {
    const unit = layer.h / 820;
    const self = props.find((p) => p.being === who);
    const others = self ? props.filter((p) => p !== self) : props;
    // Wider than a person: it stops sooner, or it would stand inside what it came for.
    const wide = (p: Prop | undefined) => (p ? Math.max(0, (p.thing.w * p.k) / 2 - 58 * unit) : 0);
    const other = actors.length > 1 ? (who === 0 ? 1 : 0) : -1;
    const acts: Act[] = sorted(layer).map((a) => ({ ...a }));
    layer.actions = acts;
    let touched = false;
    // Up the ladder, the next job is done from up there.
    let aloft: Prop | undefined;
    let sat = false;
    let riding = false;
    for (let i = 0; i < acts.length; i++) {
      const a = acts[i]!;
      if (layer.perch?.ground && acts.slice(0, i + 1).some((b) => b.action === 'lie' || b.action === 'sleep') && !acts.slice(0, i + 1).some((b) => ON_FEET.has(b.action) && !worksLying(layer, b))) {
        touched = true;
        continue;
      }
      if (layer.perch?.bed && !acts.slice(0, i + 1).some((b) => ON_FEET.has(b.action) && !outOfBlankets(b, props, bed))) {
        // From under the blanket they turn to things, they don't walk to them.
        const it = findProp(props, a.target);
        const to = it?.layer.x;
        if (it && bed && Math.abs(to! - bed.layer.x) > (bed.thing.w * bed.k) / 2 && acts.slice(0, i).some((b) => b.action === 'sleep' || b.action === 'lie')) {
          // An arm out of the blankets.
          if (['punch', 'hammer', 'knock', 'push', 'press', 'open', 'reach', 'chop'].includes(a.action)) a.action = 'press';
          a.still = true;
        } else if (to !== undefined) a.facing = to < layer.x + layer.w / 2 ? 'left' : 'right';
        touched = true;
        continue;
      }
      // On the sofa together, neither a hug nor a nudge is a reason to stand up.
      if ((a.action === 'hug' || a.action === 'push') && sat && actors.some((m, n) => n !== who && seated(m) && (ids[n] === key(a.target) || actors.length === 2))) a.action = 'cuddle';
      if (ON_FEET.has(a.action)) {
        sat = false;
        riding = false;
        if (a.action !== 'climb') aloft = undefined;
      }
      if (a.action === 'sit' && layer.being) continue; // down where it is
      if (a.action === 'sit') {
        const seat = findProp(others, a.target) ?? props.filter((p) => SEATS.has(nameOf(p.layer.thing) ?? '')).sort((p, q) => Math.abs(p.layer.x - layer.x) - Math.abs(q.layer.x - layer.x))[0];
        if (seat && SEATS.has(nameOf(seat.layer.thing) ?? '')) {
          a.target = seat.id;
          layer.perch = { seat: nameOf(seat.layer.thing) === 'stool' ? 150 : 165 };
          // Whoever was put on the left sits on the left.
          const beside = actors.filter((m, n) => n !== who && (m.actions ?? []).some((b) => b.action === 'sit' && (n < who ? b.target === seat.id : findProp(props, b.target) === seat)));
          const roomy = seat.thing.w * seat.k > 480;
          const mates = beside.map((m) => actors.indexOf(m));
          const before = mates.filter((n) => homes[n]! < homes[who]! || (homes[n] === homes[who] && n < who)).length;
          const share = !roomy || actors.length < 2 ? 0 : mates.length ? (before / mates.length - 0.5) * 0.5 : homes[who]! < homes[other]! ? -0.25 : 0.25;
          const spot = seat.layer.x + share * seat.thing.w * seat.k;
          if (i === 0 || !touched) {
            const from = i > 0 ? momentOf({ ...layer, actions: acts.slice(0, i) }, a.at, seconds).moved : 0;
            const far = spot - (layer.x + layer.w / 2 + from);
            const prev = acts[i - 1];
            if (prev && Math.abs(far) > 60 && a.at - prev.at > 0.5) {
              const time = clamp(Math.abs(far) / 260, 0.4, a.at - prev.at);
              if (PACE[prev.action]) prev.to = spot;
              else {
                acts.splice(i, 0, { at: a.at - time, action: 'walk', to: spot, expression: prev.expression });
                i++;
              }
            } else layer.x += far;
          }
          touched = true;
          sat = true;
          continue;
        }
      }
      // A screen or a sign is read where it is: lean in and look.
      if (a.action === 'read' || a.action === 'scroll') {
        const what = findProp(props, a.target);
        const taken = acts.slice(0, i).some((b) => ['peel', 'pick-up', 'take', 'catch', 'lift'].includes(b.action) && findProp(props, b.target) === what);
        if (what && !taken && staysPut(what) && what.hand === undefined) a.action = 'peer';
      }
      if (a.action === 'ride') {
        mount(layer, acts, i, props, seconds, touched);
        i = acts.indexOf(a);
        touched = true;
        riding = true;
        continue;
      }
      // Nobody gets out of a moving car to point at the sky.
      if (riding) continue;
      if (PACE[a.action] && a.to !== undefined && !layer.being && a.to > 0 && a.to < 1080) {
        // "Walks to the middle", where somebody already stands: up to them, not into them.
        const me = layer.x + layer.w / 2 + (i > 0 ? momentOf({ ...layer, actions: acts.slice(0, i) }, a.at, seconds).moved : 0);
        const m = actors.find((q, n) => n !== who && !q.being && Math.abs(q.x + q.w / 2 - a.to!) < 300 * unit);
        const from = m ? Math.sign(me - (m.x + m.w / 2)) : 0;
        if (m && from) a.to = m.x + m.w / 2 + from * Math.min(300 * unit, Math.abs(me - (m.x + m.w / 2)));
      }
      if (a.action === 'climb') {
        i = scale(layer, acts, i, props, seconds, touched, unit);
        aloft = findProp(props, a.target);
        touched = true;
        continue;
      }
      if (still && !PACE[a.action]) {
        // In a car, or at its window: they turn to it, and nobody climbs over anybody.
        const m = ids.indexOf(key(a.target));
        const x = m >= 0 && m !== who ? actors[m]!.x + actors[m]!.w / 2 : findProp(others, a.target)?.layer.x;
        const me = layer.x + layer.w / 2;
        if (x !== undefined && Math.abs(x - me) > 60) a.facing = x < me ? 'left' : 'right';
        touched = true;
        continue;
      }
      const helps = a.action === 'hold-out' && ids.indexOf(key(a.target)) >= 0 && ids.indexOf(key(a.target)) !== who;
      const gap = helps ? (layer.prop && layer.prop !== 'none') || props.some((p) => p.hand === ids[who]) ? 330 : 250 : GAP[a.action];
      if (gap === undefined) continue;
      const beast = animals.find((q) => q.id === key(a.target));
      const prop = beast ? undefined : findProp(others, a.target);
      // The tool itself is no place to walk to: it comes to the hand.
      if (prop && SKILLS[a.action] && suits(a.action, nameOf(prop.layer.thing) ?? '')) continue;
      if (prop && self && prop.on === self) {
        // It stands on them already.
        if (gap) a.facing = prop.layer.x < layer.x + layer.w / 2 - 20 ? 'left' : 'right';
        touched = true;
        continue;
      }
      if (aloft || sat) {
        // From where they are, if an arm can get there: nobody climbs down or gets up for it.
        let to = beast?.x ?? prop?.layer.x;
        const me = layer.x + layer.w / 2 + (i > 0 ? momentOf({ ...layer, actions: acts.slice(0, i) }, a.at, seconds).moved : 0);
        if (sat && prop?.on && to !== undefined && !prop.hand && Math.abs(to - me) > 290 * unit && Math.abs(to - me) < 640 * unit && !staysPut(prop) && !actors.some((m, n) => n !== who && (m.actions ?? []).some((b) => findProp(props, b.target) === prop))) {
          // Set down within reach of whoever wants it.
          const half = (prop.on.thing.w * prop.on.k - prop.thing.w * prop.k) / 2;
          const way = Math.sign(to - me);
          const beside = prop.flat ? [] : props.filter((q) => q !== prop && q.on === prop.on && !q.flat);
          const clear = (x: number) => beside.every((q) => Math.abs(q.layer.x - x) > (q.thing.w * q.k + prop.thing.w * prop.k) / 2);
          const spot = [290, 250, 210, 170, 140, 330, 370, 410].map((d) => clamp(me + way * d * unit, prop.on!.layer.x - half, prop.on!.layer.x + half)).find(clear);
          if (spot !== undefined) prop.layer.x = to = spot;
        }
        if (to !== undefined && (aloft || Math.abs(to - me) < 340 * unit)) {
          a.facing = to < me ? 'left' : 'right';
          continue;
        }
      }
      if (a.action === 'drop' && prop && !prop.hand && props.some((p) => p.hand === ids[who]) && (surfaceOf(prop.layer.thing) !== undefined || prop.thing.w * prop.k > 120)) a.action = 'put-down'; // into the bowl, not beside it
      const mateId = ids.indexOf(key(a.target));
      if (sat && CLOSE.has(a.action)) {
        // Close enough to do it from where they sit.
        const n = mateId >= 0 && mateId !== who ? mateId : other;
        const m = actors[n];
        if (m && seated(m) && !m.being) {
          close.push({ a: layer, b: m, at: a.at, gap: (layer.wrap || m.wrap ? 250 : 190) * unit });
          a.facing = m.x + m.w / 2 < layer.x + layer.w / 2 ? 'left' : 'right';
          continue;
        }
      }
      const mate = mateId >= 0 && mateId !== who ? mateId : !prop && !beast && WITH_PEOPLE.has(a.action) ? other : -1;
      let tx: number;
      let want: number;
      if (prop && !prop.hand && !WITH_PEOPLE.has(a.action)) {
        const g = prop.thing.grip ?? [0, 0];
        tx = prop.layer.x + g[0] * prop.k * (prop.layer.flip ? -1 : 1);
        want = gap * unit;
        const big = (prop.thing.w * prop.k) / 2;
        const kind = nameOf(prop.layer.thing);
        // A button, a cord, a handle on the near side is the one they use.
        if (g[0] && ['press', 'open'].includes(a.action) && kind !== 'door' && prop.layer.flip === undefined) {
          const come = Math.sign(prop.layer.x - (layer.x + layer.w / 2)) || 1;
          prop.layer.flip = g[0] * come > 0;
        }
        if (gap && kind !== 'door' && kind !== 'fridge') {
          // They stand beside it, not inside it.
          tx = prop.layer.x;
          // What hangs at head height needs an arm's length, or the head covers it.
          want = a.action === 'peer' ? big + 172 * unit : prop.thing.sits === 'wall' && a.action !== 'point' && a.action !== 'throw' ? Math.min(big + 118 * unit, 250 * unit) : Math.min(Math.max(want, big + 66 * unit), 215 * unit + Math.abs(g[0]) * prop.k);
        }
        // Foam, water and air freshener cross the gap: from further off, so that both can be seen.
        if (a.action === 'spray') want = big + 215 * unit;
        if (['top', 'over'].includes(SKILLS[a.action]?.on ?? '')) want = a.action === 'hammer' && FELLED.has(kind ?? '') ? 236 * unit : want + stepBack((layer.y + 800 * unit - prop.layer.y + prop.thing.h * prop.k) / unit) * unit;
        // A can with a long spout is held well out, not in front of their own face.
        if (SKILLS[a.action]?.on === 'over' && ['watering-can', 'kettle', 'measuring-jug', 'bucket'].includes(nameOf(findProp(props, a.tool)?.layer.thing ?? props.find((p) => p.hand === ids[who])?.layer.thing) ?? '')) want += 74 * unit;
        if ((a.action === 'push' || a.action === 'pull') && big > 60) want = big + 70 * unit;
        // Beside the board, so that what it says can be read.
        const beside = a.action === 'write' && big > (prop.thing.sits === 'wall' ? 150 : 90) * unit;
        if (beside) want = big + 20 * unit;
        if (kind === 'fridge' && !beside) tx = prop.layer.x - 138 * prop.k;
        if (kind === 'door') tx = prop.layer.x + 128 * prop.k * (prop.layer.flip ? -1 : 1);
        // On a table the body stops at the edge; the arm does the rest.
        const g2 = prop.thing.h * prop.k;
        // Too high or too low on a wall for a hand: hang it where they can get it.
        if (prop.being === undefined && prop.thing.sits === 'wall' && gap && a.action !== 'point' && a.action !== 'throw') {
          const feet = layer.y + 800 * unit;
          prop.layer.y = clamp(prop.layer.y, feet - 610 * unit + g2 / 2, feet - 360 * unit + g2 / 2);
        }
      } else if (mate >= 0) {
        const m = actors[mate]!;
        const at = momentOf(m, Math.min(seconds, a.at + 0.4), seconds);
        tx = m.x + m.w / 2 + at.moved;
        // Looking at somebody is done from where you talk to them, not nose to nose over their face.
        want = (a.action === 'peer' ? 330 : gap) * unit + wide(props.find((p) => p.being === mate));
        if (m.perch?.bed) want = Math.max(want, 262 * unit);
        // Across the counter from whoever is behind it.
        const bar = props.find((p) => key(p.layer.place) === 'ahead' && p.thing.w * p.k > 300 && Math.abs(p.layer.x - tx) < (p.thing.w * p.k) / 2);
        const mine = layer.x + layer.w / 2 + (i > 0 ? momentOf({ ...layer, actions: acts.slice(0, i) }, a.at, seconds).moved : 0);
        if (bar && Math.abs(mine - bar.layer.x) > (bar.thing.w * bar.k) / 2) want = Math.max(want, Math.abs(tx - (bar.layer.x + (Math.sign(mine - bar.layer.x) * bar.thing.w * bar.k) / 2)) + 84 * unit);
        if (helps && (m.actions ?? []).some((b) => FALLS.has(b.action) && b.at <= a.at + 0.3)) {
          // Down beside whoever is lying there, by their head.
          a.action = 'kneel';
          tx += at.flip * 390 * unit;
          want = 175 * unit;
        }
      } else if (beast) {
        tx = beast.x;
        want = Math.max(gap * unit, beast.half + 84 * unit);
      } else continue;

      want += wide(self);
      const home = layer.x + layer.w / 2;
      const before = i > 0 ? momentOf({ ...layer, actions: acts.slice(0, i) }, a.at, seconds) : undefined;
      const cx = home + (before?.moved ?? 0);
      const comes = i > 0 && PACE[acts[i - 1]!.action] ? home + (i > 1 ? momentOf({ ...layer, actions: acts.slice(0, i - 1) }, acts[i - 1]!.at, seconds).moved : 0) : undefined;
      let side = Math.sign(tx - (comes ?? cx)) || (layer.facing === 'left' ? -1 : 1);
      if (a.action === 'point') {
        a.facing = side < 0 ? 'left' : 'right';
        continue;
      }
      if (a.action === 'throw') {
        a.facing = side < 0 ? 'left' : 'right';
        if (Math.abs(tx - cx) > 240 * unit) continue;
        want = 300 * unit;
      }
      const d = Math.abs(tx - cx);
      // A look at somebody across the room is a look, not a walk up to their face.
      if (['peer', 'hold-out'].includes(a.action) && mate >= 0 && (sat || (d < 720 * unit && d > 260 * unit))) {
        a.facing = side < 0 ? 'left' : 'right';
        touched = true;
        continue;
      }
      // Already standing right for it.
      if (gap && d > want * (a.action === 'write' || a.action === 'spray' ? 0.84 : beast ? 0.4 : 0.62) && d < want * 1.32) {
        a.facing = side < 0 ? 'left' : 'right';
        touched = true;
        continue;
      }
      let goal = tx - side * want;
      const spread = (p: Prop) => (p.thing.w * p.k) / 2;
      // Not on top of anybody, and not with their back to the camera's favourite on the desk.
      const blocked = (x: number) => x < 40 || x > 1040 || actors.some((m, n) => {
        if (n === who || n === mate) return false;
        const body = m.being ? props.find((p) => p.being === n) : undefined;
        return body ? Math.abs(body.layer.x - x) < (body.thing.w * body.k) / 2 + 84 * unit : Math.abs(m.x + m.w / 2 - x) < 150 * unit;
      });
      if (blocked(goal)) {
        if (!blocked(tx + side * want)) {
          side = -side;
          goal = tx - side * want;
        } else {
          // Room is made: whoever stands on the desk goes to the far end of it, what they came for to the near end.
          const n = actors.findIndex((m, i2) => i2 !== who && i2 !== mate && !!m.being && !(m.actions ?? []).some((b) => PACE[b.action]) && !!props.find((p) => p.being === i2)?.on);
          const body = props.find((p) => p.being === n);
          const on = body?.on;
          const shared = !!prop?.on && prop.on === on && !prop.hand && prop.being === undefined;
          for (const way of body && on ? [side, -side] : []) {
            const edge = spread(on!) - 6;
            const px = shared ? on!.layer.x - way * (edge - spread(prop!)) : tx;
            const spot = px - way * want;
            const clear = shared ? (spread(body!) + spread(prop!)) * 0.9 : 0;
            // On the other side of the thing if they share a table; clear of whoever comes, either way.
            const bx = shared ? px + way * clear : spot + (Math.sign(body!.layer.x - spot) || 1) * (spread(body!) + 88 * unit);
            const most = Math.max(0, spread(on!) - spread(body!) + 34);
            if (spot < 60 || spot > 1020 || Math.abs(bx - on!.layer.x) > most || Math.abs(bx - spot) < spread(body!) + 80 * unit) continue;
            if (shared) prop!.layer.x = tx = px;
            if (!shared || Math.sign(body!.layer.x - px) !== way || Math.abs(body!.layer.x - px) < clear) {
              actors[n]!.x += bx - body!.layer.x;
              body!.layer.x = bx;
            }
            side = way;
            goal = spot;
            break;
          }
        }
      }
      // Coming for a thing never ends shoulder to shoulder with whoever they are talking to: the arm does the rest.
      if (mate < 0 && !beast) for (const [n, m] of actors.entries()) {
        if (n === who || m.being || layer.being) continue;
        const mx = m.x + m.w / 2 + momentOf(m, Math.min(seconds, a.at + 0.4), seconds).moved;
        const from = Math.sign(cx - mx);
        const spot = mx + from * 450 * unit;
        if (from && (goal - mx) * from < 450 * unit && spot > 60 && spot < 1020) {
          goal = spot;
          side = Math.sign(tx - goal) || side;
        }
      }
      const far = Math.abs(goal - cx);
      const prev = acts[i - 1];
      const free = prev ? a.at - Math.max(0, prev.at) - (BUSY.has(prev.action) ? 0.75 : 0) : 0;
      if (gap) a.facing = side < 0 ? 'left' : 'right';
      if (prev && PACE[prev.action]) {
        prev.to = goal; // they were walking anyway: walk there
        delete prev.facing;
        // A flight across the street is more than a step.
        const short = 420 * unit - Math.abs(goal - (comes ?? goal));
        if (prev.action === 'fly' && i === 1 && !touched && short > 0) layer.x -= side * short;
      } else if (prev && free > 0.45 && far > 60 * unit) {
        const time = clamp(far / (PACE.walk! * 1.25 * unit), 0.4, free);
        const pace = far / time / unit;
        acts.splice(i, 0, { at: a.at - time, action: pace > 420 ? 'run' : 'walk', to: goal, expression: prev.expression });
        i++;
      } else if (!touched) layer.x += goal - cx; // no time to walk: start nearer
      else if (far > 60 * unit) {
        // Mid-job: hurry over, and the job waits for the feet.
        const time = clamp(far / (420 * unit), 0.3, 0.7);
        const next = acts[i + 1]?.at ?? seconds;
        acts.splice(i, 0, { at: a.at, action: 'walk', to: goal });
        a.at = Math.min(a.at + time, next - 0.3);
        i++;
      }
      touched = true;
    }
  });
  // Everybody has their seat now: those who cuddle shift up to each other on it.
  for (const { a, b, at, gap } of close) {
    const x = (m: CharacterLayer) => m.x + m.w / 2 + momentOf(m, at + 0.01, seconds).moved;
    const far = x(b) - x(a);
    if (Math.abs(far) <= gap) continue;
    const half = (Math.sign(far) * (Math.abs(far) - gap)) / 2;
    for (const [m, by] of [[a, half], [b, -half]] as const) {
      m.x += by;
      m.actions?.forEach((q) => { if (q.to !== undefined) q.to += by; });
    }
  }
  // What hangs on the wall to be looked at hangs clear of everybody's head.
  for (const p of props) {
    if (p.being !== undefined || p.hand || (p.thing.sits ?? 'stand') !== 'wall' || key(p.layer.place) !== 'wall' || p.thing.h * p.k > 620) continue;
    const used = actors.some((m) => (m.actions ?? []).some((a) => a.target && GAP[a.action] && findProp(props, a.target) === p));
    if (used) continue;
    const heads = actors.filter((m) => !m.being && Math.abs(m.x + m.w / 2 - p.layer.x) < (p.thing.w * p.k) / 2 + 84 * (m.h / 820));
    const low = Math.min(...heads.map((m) => m.y + (m.perch?.seat || m.perch?.bed ? 150 : 0) * (m.h / 820)));
    if (heads.length) p.layer.y = Math.max(Math.min(p.layer.y, low - 6), 190 + p.thing.h * p.k);
  }
}

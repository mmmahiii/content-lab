/**
 * Blocking, before the camera rolls. A scene says who does what to what ("mum takes the mug
 * off the table"); this puts every object somewhere real (on the table, on the wall, on the
 * floor), and walks people over so that the hand can actually get there.
 */
import type { CharacterLayer, ObjectLayer, Scene } from '../schema';
import { momentOf, sorted, type Act } from './acting';
import type { Thing } from './kit';
import { nameOf } from './library';
import { ON_FEET, PACE } from './poses';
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
  /** One of the cast, whose body this is, and how far up it others can stand. */
  being?: number;
  up?: number;
  /** What it was put on. */
  on?: Prop;
}

const key = (s: string | undefined) => (s ?? '').trim().toLowerCase().replace(/[\s_]+/g, '-');

/** Furniture that things stand on, and how far up its height the surface is. */
const SURFACES: Record<string, number> = { table: 1, 'round-table': 1, desk: 1, counter: 1, nightstand: 1, drawers: 1, shelf: 0.5, stool: 1, chair: 0.5, 'office-chair': 0.5, armchair: 0.5, sofa: 0.5, bed: 0.5, bench: 0.55, box: 1, podium: 1, bookshelf: 1, 'empty-shelf': 1, cooker: 1, 'washing-machine': 1, 'market-stall': 0.5, car: 1, fridge: 1, trolley: 0.62 };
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
export const SEATS = new Set(['sofa', 'armchair', 'chair', 'office-chair', 'stool', 'bench']);

/** Put every object somewhere it could really be. */
export function dress(scene: Scene, props: Prop[], feet: number): void {
  const front = scene.background.front && scene.background.front !== 'none' ? scene.background.front_y : undefined;
  const lead = scene.layers.find((l): l is CharacterLayer => l.kind === 'character');
  const tall = lead ? lead.h / 820 : 1;
  const done = new Set<Prop>();
  const settle = (p: Prop, depth: number): void => {
    if (done.has(p) || depth > 4) return;
    done.add(p);
    if (p.fixed) return;
    const l = p.layer;
    const wide = p.thing.w * p.k;
    let where = key(l.place);
    if (where.startsWith('hand')) {
      p.hand = where.replace(/^hand-?(of-)?/, '') || 'lead';
      return;
    }
    const base = !where || ['floor', 'wall', 'front', 'desk-front', 'air'].includes(where) ? undefined : findProp(props.filter((q) => q !== p), where);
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
    const on = base ?? (['floor', 'wall', 'front', 'air'].includes(where) ? undefined : findProp(props.filter((q) => q !== p), where));
    if (on) {
      settle(on, depth + 1);
      const half = Math.max(0, (on.thing.w * on.k - wide) / 2 - 14);
      if (!Number.isFinite(l.x) || !l.x) l.x = on.layer.x;
      l.x = clamp(l.x, on.layer.x - half, on.layer.x + half);
      l.y = on.layer.y - on.thing.h * on.k * (on.up ?? surfaceOf(on.layer.thing) ?? 1);
      p.on = on;
      return;
    }
    if (where === 'front' && front !== undefined) l.y = front + 8;
    else if (where === 'wall') l.y = Number.isFinite(l.y) && l.y > 0 && l.y < feet - 330 * tall ? l.y : feet - 470 * tall;
    else if (where === 'air') l.y = Number.isFinite(l.y) && l.y > 0 ? l.y : feet - 760 * tall;
    else l.y = feet + (p.being !== undefined ? 0 : p.thing.w * p.k > 330 ? -26 : 4);
  };
  props.forEach((p) => settle(p, 0));

  // What stands on it comes along.
  const nudge = (p: Prop, by: number): void => {
    if (!by) return;
    p.layer.x += by;
    for (const q of props) if (q.on === p) nudge(q, by);
  };
  // Nothing stands inside its neighbour: spread what shares a surface, a wall or the floor.
  const rows = new Map<string, Prop[]>();
  for (const p of props) {
    if (p.hand || p.fixed || (p.layer.moves ?? []).some((m) => ['fly', 'drive', 'roll'].includes(m.do))) continue;
    const row = `${p.thing.sits ?? 'stand'}:${Math.round(p.layer.y / 60)}`;
    rows.set(row, [...(rows.get(row) ?? []), p]);
  }
  for (const row of rows.values()) {
    row.sort((a, b) => a.layer.x - b.layer.x);
    for (let pass = 0; pass < 4; pass++) {
      for (let i = 1; i < row.length; i++) {
        const a = row[i - 1]!;
        const b = row[i]!;
        const need = ((a.thing.w * a.k + b.thing.w * b.k) / 2) * 0.94 + 8;
        const lack = need - (b.layer.x - a.layer.x);
        if (lack <= 0) continue;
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
const GAP: Record<string, number> = { 'pick-up': 122, take: 128, catch: 130, reach: 150, peel: 132, lift: 118, press: 138, open: 128, knock: 128, write: 124, peer: 168, 'put-down': 124, throw: 420, point: 0, give: 250, handshake: 262, 'high-five': 250, hug: 118, whisper: 180, pet: 150, stroke: 150, push: 120, pull: 130, stir: 112, chop: 112, sit: 0, type: 112 };
const BUSY = new Set(Object.keys(GAP));
const WITH_PEOPLE = new Set(['give', 'handshake', 'high-five', 'hug', 'whisper']);

/** Walk people to what they are about to touch, facing the right way. */
export function block(actors: CharacterLayer[], ids: string[], props: Prop[], seconds: number, animals: Array<{ id: string; x: number; half: number }> = []): void {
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
    for (let i = 0; i < acts.length; i++) {
      const a = acts[i]!;
      if (layer.perch?.bed && !acts.slice(0, i + 1).some((b) => ON_FEET.has(b.action))) {
        // From under the blanket they turn to things, they don't walk to them.
        const to = findProp(props, a.target)?.layer.x;
        if (to !== undefined) a.facing = to < layer.x + layer.w / 2 ? 'left' : 'right';
        touched = true;
        continue;
      }
      if (a.action === 'sit' && layer.being) continue; // down where it is
      if (a.action === 'sit') {
        const seat = findProp(others, a.target) ?? props.filter((p) => SEATS.has(nameOf(p.layer.thing) ?? '')).sort((p, q) => Math.abs(p.layer.x - layer.x) - Math.abs(q.layer.x - layer.x))[0];
        if (seat && SEATS.has(nameOf(seat.layer.thing) ?? '')) {
          a.target = seat.id;
          layer.perch = { seat: nameOf(seat.layer.thing) === 'stool' ? 150 : 165 };
          const taken = actors.findIndex((m, n) => n < who && m.perch?.seat && Math.abs(m.x + m.w / 2 - seat.layer.x) < 60);
          const roomy = seat.thing.w * seat.k > 480;
          const spot = roomy && actors.length > 1 ? seat.layer.x + (taken >= 0 || who > 0 ? 1 : -1) * 0.2 * seat.thing.w * seat.k * (layer.x + layer.w / 2 < (actors[1 - Math.min(1, who)]?.x ?? 0) + 210 ? -1 : 1) * (who > 0 ? 1 : -1) : seat.layer.x;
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
          continue;
        }
      }
      // A screen or a sign is read where it is: lean in and look.
      if (a.action === 'read' || a.action === 'scroll') {
        const what = findProp(props, a.target);
        const taken = acts.slice(0, i).some((b) => ['peel', 'pick-up', 'take', 'catch', 'lift'].includes(b.action) && findProp(props, b.target) === what);
        if (what && !taken && staysPut(what) && what.hand === undefined) a.action = 'peer';
      }
      const gap = GAP[a.action];
      if (gap === undefined) continue;
      const beast = animals.find((q) => q.id === key(a.target));
      const prop = beast ? undefined : findProp(others, a.target);
      if (prop && self && prop.on === self) {
        // It stands on them already.
        if (gap) a.facing = prop.layer.x < layer.x + layer.w / 2 - 20 ? 'left' : 'right';
        touched = true;
        continue;
      }
      const mateId = ids.indexOf(key(a.target));
      const mate = mateId >= 0 && mateId !== who ? mateId : !prop && WITH_PEOPLE.has(a.action) ? other : -1;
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
        if ((a.action === 'push' || a.action === 'pull') && big > 60) want = big + 70 * unit;
        if (kind === 'fridge') tx = prop.layer.x - 138 * prop.k;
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
        want = gap * unit + wide(props.find((p) => p.being === mate));
      } else if (beast) {
        tx = beast.x;
        want = Math.max(gap * unit, beast.half + 84 * unit);
      } else continue;

      want += wide(self);
      const home = layer.x + layer.w / 2;
      const before = i > 0 ? momentOf({ ...layer, actions: acts.slice(0, i) }, a.at, seconds) : undefined;
      const cx = home + (before?.moved ?? 0);
      let side = Math.sign(tx - cx) || (layer.facing === 'left' ? -1 : 1);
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
      // Already standing right for it.
      if (gap && d > want * 0.62 && d < want * 1.32) {
        a.facing = side < 0 ? 'left' : 'right';
        touched = true;
        continue;
      }
      let goal = tx - side * want;
      const blocked = (x: number) => x < 40 || x > 1040 || actors.some((m, n) => n !== who && n !== mate && Math.abs(m.x + m.w / 2 - x) < 150 * unit);
      if (blocked(goal) && !blocked(tx + side * want)) {
        side = -side;
        goal = tx - side * want;
      }
      const far = Math.abs(goal - cx);
      const prev = acts[i - 1];
      const free = prev ? a.at - Math.max(0, prev.at) - (BUSY.has(prev.action) ? 0.75 : 0) : 0;
      if (gap) a.facing = side < 0 ? 'left' : 'right';
      if (prev && PACE[prev.action]) {
        prev.to = goal; // they were walking anyway: walk there
        delete prev.facing;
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
}

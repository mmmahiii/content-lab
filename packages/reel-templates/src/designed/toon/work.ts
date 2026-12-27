/**
 * People at work: finding the tool for the job and putting it in the right hand, landing its
 * working end on what it is used on, and what that does to the thing (the ball flies off, the
 * candle goes out). Also who rides what. The moves themselves are in skills.ts and mounts.ts;
 * the stage manager (director.ts) asks here whenever somebody does one of them.
 */
import type { CharacterLayer, ObjectLayer } from '../schema';
import { bonesOf, frameAt, inFigure, momentOf, onScreen, palmOf, sorted, type Act, type Aim, type Moment } from './acting';
import { aimOf, faceOf, find, floorLine, ghostOf, heldBy, kindOf, markOf, mirrored, tipOf, type Stage, type StageObject } from './director';
import type { Doing } from './Fx';
import { FX } from './Fx';
import { LIBRARY, nameOf, thingFor } from './library';
import { MOUNTS } from './mounts';
import { ON_FEET, REST } from './poses';
import { findProp, idOf, SEATS, staysPut, type Prop, stepBack } from './rehearse';
import { clamp, lerp, smooth, turn, type Pt } from './rig';
import { FELLED, FOOD, playable, SKILLS, suits, type Use } from './skills';

/** One go at a skill: what it is done with and to. */
export interface Job {
  t: number;
  until: number;
  tool?: StageObject;
  target?: StageObject;
  who?: number;
  animal?: number;
}
const jobKey = (who: number, a: Act) => `${who}:${a.at}`;
export const jobOf = (stage: Stage, who: number, a: Act): Job | undefined => stage.jobs.get(jobKey(who, a));

const slug = (s: string | undefined) => (s ?? '').trim().toLowerCase().replace(/[\s_]+/g, '-');
/** Moves that leave the hands alone: whatever is in them stays there. */
const QUIET = new Set(['idle', 'walk', 'walk-sad', 'run', 'sneak', 'march', 'talk', 'nod', 'shake-head', 'look-around', 'look-up', 'look-down', 'look-back', 'laugh', 'shout', 'sigh', 'peer', 'ride', 'sit', 'shock', 'whisper', 'back-away', 'roll-eyes', 'tap-foot', 'wink']);
/** Moves that pass on whatever somebody had their hands on last. */
const HANDS_ON = new Set(['throw', 'put-down', 'drop', 'give']);
/** The front hand is free until then: nothing was picked up, held out or put to work. */
const unit = (stage: Stage, who: number) => { const a = stage.actors[who]!; return (a.layer.h / 820) * a.shape.tall; };
const sinceOf = (layer: CharacterLayer, t: number) => Math.max(0, t - Math.max(0, layer.delay ?? 0));
/** Seconds into the move as the pose sees it: a scene opens with its first move under way. */
const into = (m: Moment) => m.u + (m.prev ? 0 : 0.3);

/** A bulb is changed with bare hands. */
const bare = (action: string, on: { layer: ObjectLayer } | undefined): boolean => action === 'fix' && !!on && ['lamp', 'ceiling-lamp', 'floor-lamp', 'desk-lamp', 'bulb', 'picture', 'photo-frame'].includes(nameOf(on.layer.thing) ?? '');
/** Food that takes a spoon. */
const SPOONED = new Set(['pot', 'pan', 'bowl', 'soup', 'cauldron', 'jar', 'honey', 'measuring-jug', 'mug', 'coffee', 'tea-cup', 'ice-cream', 'salad', 'ramen']);
/** Things that lie flat while this is done to them. */
const LAID = new Set(['chop', 'roll-out', 'saw']);
// ---- before the scene is played ------------------------------------------------------------

/** Gives everybody the tool, the ladder or the bike their part needs and the scene forgot. */
/** Chips are spread out on a tray by hand: nobody butters it, and nobody dusts it either. */
const TRAYS = new Set(['baking-tray', 'chopping-board', 'pan', 'bowl', 'basket', 'box']);

export function equip(cast: CharacterLayer[], ids: string[], props: Array<Prop & { index: number }>, add: (l: ObjectLayer, index: number) => void): void {
  // Whoever drives gets in first; the others are passengers.
  const drives = cast.map((layer) => (layer.actions ?? []).some((a) => a.action === 'ride'));
  const order = cast.map((_, who) => who).sort((a, b) => Number(drives[b]) - Number(drives[a]));
  order.forEach((who) => {
    const layer = cast[who]!;
    const id = ids[who]!;
    const start = layer.being || /^(under-|ground$)/.test(slug(layer.place)) ? undefined : findProp(props, layer.place);
    const base = start ? nameOf(start.layer.thing) ?? '' : '';
    // In the car, in the bath: that is where the scene finds them.
    if (start && base in MOUNTS && !SEATS.has(base) && !ON_FEET.has(sorted(layer)[0]!.action) && sorted(layer)[0]!.action !== 'ride') {
      layer.actions = [{ at: -1, action: 'ride', still: true, target: start.id, expression: layer.actions?.[0]?.expression }, ...(layer.actions ?? [])];
    }
    onTheSpot(layer, props, start);
    // Flat on the grass, or under the car with their legs sticking out.
    const over = slug(layer.place).startsWith('under-') ? findProp(props, slug(layer.place).slice(6)) : undefined;
    if (!layer.being && (over || (slug(layer.place) === 'ground' && !ON_FEET.has(sorted(layer)[0]!.action)))) {
      layer.perch = { ground: true, under: over?.id };
      if (over) over.layer.place = 'ahead';
      layer.actions = [{ at: -1, action: 'lie', still: true, expression: layer.actions?.[0]?.expression }, ...(layer.actions ?? [])];
    }
    // On the sofa, at the table: they are sitting when we get there.
    if (start && SEATS.has(base) && !ON_FEET.has(sorted(layer)[0]!.action) && !(layer.actions ?? []).some((a) => a.action === 'sit' && a.at < 0.3)) {
      layer.actions = [{ at: -1, action: 'sit', target: start.id, expression: layer.actions?.[0]?.expression }, ...(layer.actions ?? [])];
    }
    // With the remote in hand nobody walks up to the television.
    const remote = props.some((p) => (p.hand === id || slug(p.layer.place).endsWith(id)) && nameOf(p.layer.thing) === 'remote') || layer.prop === 'remote';
    (layer.actions ?? []).forEach((a) => {
      const on = findProp(props, a.target);
      if (remote && a.action === 'press' && on && ['tv', 'monitor', 'speaker', 'radio'].includes(nameOf(on.layer.thing) ?? '')) {
        a.action = 'point';
        const lit = on.layer.on ?? on.thing.lit;
        if (!(on.layer.moves ?? []).some((m) => ['on', 'off'].includes(m.do))) on.layer.moves = [...(on.layer.moves ?? []), { at: a.at + 0.45, do: lit ? 'off' : 'on' }];
      }
      // What is solid is tasted by biting it.
      if (a.action === 'eat' && on && !on.hand && (on.thing.w * on.k > 190 || ['cake', 'pie', 'turkey'].includes(nameOf(on.layer.thing) ?? '')) && nameOf(on.layer.thing) !== 'pizza') {
        a.action = 'taste';
        if (!props.some((p) => ['fork', 'spoon'].includes(nameOf(p.layer.thing) ?? '') && (!p.hand || p.hand === id))) add({ kind: 'object', thing: 'fork', id: `${id}-fork`, x: 0, y: 1, place: `hand of ${id}` }, 965 + who);
      } else if (a.action === 'taste' && on && !on.hand && on.thing.w * on.k < 260 && !SPOONED.has(nameOf(on.layer.thing) ?? '')) a.action = 'eat';
    });
    if (base === 'bed' || slug(layer.place) === 'bed') layer.perch = { bed: true };
    const list = layer.actions ?? [];
    list.forEach((a) => {
      // A cake is cut with a knife and a ribbon with scissors; a Christmas tree isn't iced.
      const kind = nameOf(findProp(props, a.target)?.layer.thing) ?? '';
      if ((a.action === 'cut' && FOOD.has(kind)) || (['cut', 'chop'].includes(a.action) && FELLED.has(kind))) a.action = FELLED.has(kind) ? 'hammer' : 'chop';
      if (['cut', 'chop'].includes(a.action) && ['log', 'plank'].includes(kind)) {
        a.action = kind === 'log' ? 'hammer' : 'saw';
        // Split standing on its end, where an axe can get at it.
        const log = findProp(props, a.target)!;
        if (kind === 'log' && log.layer.rotate === undefined && !log.hand) log.layer.rotate = 90;
      }
      if (['decorate', 'spread'].includes(a.action) && kind && !FOOD.has(kind) && kind !== 'plate') a.action = a.action === 'decorate' ? 'put-down' : TRAYS.has(kind) ? 'reach' : 'wipe';
    });
    list.forEach((a) => {
      // A carrot is cut lying down.
      if (!LAID.has(a.action)) return;
      const food = findProp(props, a.target);
      if (food && !food.hand && food.layer.rotate === undefined && food.thing.h > food.thing.w * 1.3 && food.thing.h < 260) food.layer.rotate = 90;
    });
    list.forEach((a) => {
      const on = findProp(props, a.target);
      const kind = on ? nameOf(on.layer.thing) ?? '' : '';
      // "Sits in the bath", "swings on the swing", "drives": all of them are riding it.
      if ((a.action === 'sit' && kind in MOUNTS) || (a.action === 'swing' && kind === 'swing')) {
        // Only sitting in it: parked, until somebody drives.
        if (a.action === 'sit' && MOUNTS[kind]!.pace) a.still = true;
        a.action = 'ride';
      }
      if (a.action === 'ride') saddle(layer, a, id, on, props, add, who);
      if (a.action === 'climb' && !on) {
        add({ kind: 'object', thing: 'ladder', id: `${id}-ladder`, x: clamp(layer.x + layer.w / 2 + (layer.facing === 'left' ? -130 : 130), 160, 920), y: 0, place: 'floor' }, 945 + who);
        a.target = `${id}-ladder`;
      }
    });
    let busy = !!layer.prop && layer.prop !== 'none';
    const given = new Set<string>();
    sorted(layer).forEach((a) => {
      const skill = SKILLS[a.action];
      const on = findProp(props, a.target);
      if (a.action === 'paint') {
        // One colour for the brush and what it leaves behind.
        const brush = props.find((p) => suits('paint', nameOf(p.layer.thing) ?? ''));
        if (brush && !brush.layer.colors?.length) brush.layer.colors = [layer.accent ?? '#ff6b5e'];
      }
      if (bare(a.action, on)) busy = true;
      else if (skill?.tool && !suits(a.action, nameOf(findProp(props, a.tool)?.layer.thing) ?? '') && !props.some((p) => suits(a.action, nameOf(p.layer.thing) ?? '') && (!p.hand || p.hand === id) && !/-kit$/.test(p.id) && !staysPut(p)) && ![...given].some((g) => suits(a.action, g))) {
        const wood = nameOf(on?.layer.thing) ?? '';
        const tool = a.action === 'hammer' && (FELLED.has(wood) || wood === 'log') ? 'axe' : skill.tool;
        given.add(tool);
        const l: ObjectLayer = { kind: 'object', thing: tool, id: `${id}-${tool}-kit`, x: layer.x + layer.w / 2, y: 1, size: 1, ...(skill.tool === 'paintbrush' ? { colors: [layer.accent ?? '#ff6b5e'] } : layer.accent && ['cloth', 'umbrella', 'guitar'].includes(skill.tool) ? { colors: [layer.accent] } : {}) };
        // Hands free so far: they have had it all along. Otherwise it comes out when it is needed.
        if (!busy) add({ ...l, place: `hand of ${id}` }, 960 + who * 10 + given.size);
        else add({ ...l, x: -900, moves: [{ at: 99, do: 'appear' }] }, 960 + who * 10 + given.size);
        busy = true;
      } else if (skill?.tool || !QUIET.has(a.action)) busy = true;
    });
  });
}

const OPEN_TOP = new Set(['convertible', 'bare-car']);
function saddle(layer: CharacterLayer, a: Act, id: string, on: Prop | undefined, props: Array<Prop & { index: number }>, add: (l: ObjectLayer, index: number) => void, who: number): void {
  let p = on && (nameOf(on.layer.thing) ?? '') in MOUNTS ? on : props.find((q) => (nameOf(q.layer.thing) ?? '') in MOUNTS && MOUNTS[nameOf(q.layer.thing)!]!.pace);
  if (!p) {
    const asked = nameOf(a.target);
    add({ kind: 'object', thing: asked && asked in MOUNTS && thingFor(asked) ? asked : 'bicycle', id: `${id}-ride`, x: layer.x + layer.w / 2, y: 0, place: 'floor' }, 950 + who);
    p = props[props.length - 1]!;
  }
  let kind = nameOf(p.layer.thing)!;
  const better = MOUNTS[kind]!.as;
  if (better && better !== kind && LIBRARY[better]) {
    p.layer = { ...p.layer, id: p.id, thing: better };
    p.thing = LIBRARY[better]!;
    kind = better;
  }
  a.target = p.id;
  p.ridden = true;
  // A second one in the same car sits in the back.
  const taken = p.rider !== undefined && p.rider !== id;
  if (!taken) p.rider = id;
  layer.perch = { mount: kind, size: p.k / ((layer.h / 820) * (layer.age === 'kid' ? 0.72 : 1)), ...(taken ? { side: OPEN_TOP.has(kind) ? -215 : MOUNTS[kind]!.over ? -150 : -90, lead: p.driver } : {}) };
  if (!taken) p.driver = layer;
}

/** Running on a treadmill gets nobody anywhere: up on the belt, facing its handles. */
function onTheSpot(layer: CharacterLayer, props: Prop[], start: Prop | undefined): void {
  const strides = (layer.actions ?? []).filter((a) => ['run', 'walk', 'march', 'sneak', 'walk-sad'].includes(a.action));
  const belt = [start, ...strides.map((a) => findProp(props, a.target))].find((p) => p && nameOf(p.layer.thing) === 'treadmill');
  if (!belt) return;
  const way = belt.layer.flip ? -1 : 1;
  layer.x = belt.layer.x - way * 34 * belt.k - layer.w / 2;
  layer.y -= 58 * belt.k;
  layer.facing = way < 0 ? 'left' : 'right';
  layer.place = undefined;
  for (const a of strides) {
    if (a.target && findProp(props, a.target) !== belt) continue;
    if (!a.target && a.to !== undefined) continue;
    a.still = true;
    a.facing = layer.facing;
    delete a.target;
    delete a.to;
  }
}

/** Where a rider's hips go, seen from the middle of the thing, px. */
export const seatOf = (layer: CharacterLayer, k: number): number => ((MOUNTS[layer.perch?.mount ?? '']?.seat[0] ?? 0) + (layer.perch?.side ?? 0)) * k;

// ---- playing it ------------------------------------------------------------------------------

type Named = { obj?: StageObject; who?: number; animal?: number };

/** Somebody does one of the skills: tool in hand, and what it does to the thing. */
export function playSkill(stage: Stage, who: number, a: Act, t: number, until: number, named: Named, after: Act | undefined): void {
  const skill = SKILLS[a.action]!;
  const actor = stage.actors[who]!;
  const has = heldBy(stage, who, t + 1e-3);
  const fits = (o: StageObject | undefined): o is StageObject => !!o && suits(a.action, kindOf(o.layer));
  let target = named.obj;
  let tool: StageObject | undefined;
  // The jug they said, not the first thing in the kitchen that pours.
  const said = a.tool ? find(stage, a.tool, who).obj : undefined;
  if (fits(said) && !(lastSeg(said, t).kind === 'held' && lastSeg(said, t).by !== who)) {
    tool = said;
    if (target === said) target = undefined;
  } else if (fits(target) && !(has && has !== target && fits(has))) {
    tool = target;
    target = undefined;
  } else if (fits(has)) tool = has;
  else if ((skill.tool || skill.like) && !bare(a.action, target)) {
    const free = (o: StageObject) => {
      const s = lastSeg(o, t);
      return o !== target && !staysPut(o) && !(s.kind === 'held' && s.by !== who) && !/-kit$/.test(o.id);
    };
    tool = stage.objects.find((o) => fits(o) && free(o)) ?? stage.objects.find((o) => fits(o) && o.id.startsWith(`${actor.id}-`) && /-kit$/.test(o.id));
  }
  if (tool && tool !== has) {
    if (has && has === target) {
      // Stirring the cup they are holding: it goes to the other hand for as long as it takes.
      has.segs.push({ t, kind: 'held', from: [0, 0], to: [0, 0], dur: 0, by: who, off: true }, { t: until, kind: 'held', from: [0, 0], to: [0, 0], dur: 0, by: who });
      has.segs.sort((p, q) => p.t - q.t);
    } else if (has) stow(stage, has, t);
    const from = a.at <= 0.05 ? -1 : t;
    tool.segs.push({ t: from, kind: 'held', from: [0, 0], to: [0, 0], dur: 0, by: who });
    // Back out of the pocket, if that is where it was.
    if (/-kit$/.test(tool.id) || tool.changes.some((c) => c.what === 'alpha' && c.to === 0 && c.t <= from)) tool.changes.push({ t: from, what: 'alpha', to: 1, over: 0.01 });
    if (has && has === target) stow(stage, tool, until);
  }
  // Put away once the job is done, if what comes next needs the hand. A tool the scene put there
  // itself is only let go for another thing: chop the garlic, then throw the garlic, not the knife.
  if (tool && after && !(has && has === target) && !QUIET.has(after.action) && !suits(after.action, kindOf(tool.layer))) {
    const worked = target && target !== tool && !staysPut(target) && target.being === undefined;
    if (/-kit$/.test(tool.id) || (worked && HANDS_ON.has(after.action) && after.target && ![tool, target].includes(find(stage, after.target, who).obj))) stow(stage, tool, until);
  }
  const job: Job = { t, until, tool, target, who: named.who !== undefined && named.who !== who && named.who >= 0 ? named.who : undefined, animal: named.animal };
  stage.jobs.set(jobKey(who, a), job);
  if (target) consequences(stage, who, a.action, target, t, until);
}

function lastSeg(o: StageObject, t: number) {
  let out = o.segs[0]!;
  for (const s of o.segs) if (s.t <= t + 1e-6) out = s;
  return out;
}
/** Back where it was lying, or into a pocket, out of the picture: small, then gone. */
export function stow(stage: Stage, o: StageObject, t: number): void {
  const home = o.segs[0]!;
  if (!/-kit$/.test(o.id) && home.kind === 'rest' && lastSeg(o, t).kind === 'held') {
    const m = markOf(stage, o, t);
    o.segs.push({ ...home, t, kind: 'glide', from: [m.x, m.y], to: home.to, dur: 0.2 });
    return;
  }
  o.changes.push({ t, what: 'alpha', to: 0, over: 0.12 });
  o.segs.push({ t: t + 0.13, kind: 'rest', from: [-900, 0], to: [-900, 0], dur: 0 });
}

function consequences(stage: Stage, who: number, action: string, o: StageObject, t: number, until: number): void {
  const flip = momentOf(stage.actors[who]!.layer, sinceOf(stage.actors[who]!.layer, t), stage.seconds).flip;
  const told = (o.layer.moves ?? []).some((m) => m.at > t - 0.2 && m.at < until + 0.4);
  const change = (what: 'on' | 'shake' | 'bounce' | 'size' | 'spin', at: number, to: number, over: number) => at < until + 0.3 && o.changes.push({ t: at, what, to, over });
  const m = markOf(stage, o, t);
  const light = !staysPut(o) && m.by === undefined;
  const send = (at: number, rise: number) => {
    if (at < until + 0.2) o.segs.push({ t: at, kind: 'fly', from: [m.x, m.y], to: [m.x + flip * 1250, m.y - rise], dur: 0.8, rot: 0, turnTo: flip * 560 });
  };
  switch (action) {
    case 'kick':
      if (light && !told) send(t + 0.36, 260);
      else change('shake', t + 0.36, 1, 0.45);
      return;
    case 'swing':
      if (light && !told) send(t + 0.47, 520);
      else for (let at = t + 0.47; at < until; at += 1.5) change('shake', at, 1, 0.4);
      return;
    case 'punch': for (let at = t + 0.16; at < until; at += 1 / 1.9) change('shake', at, 1, 0.34); return;
    case 'bang-head': for (let at = t + 0.24; at < until; at += 1 / 1.3) change('shake', at, 0.5, 0.3); return;
    case 'hammer': for (let at = t + 0.05; at < until; at += 1 / 1.7) if (at > t + 0.2) change('bounce', at, 1, 0.12); return;
    case 'light': if (!told) change('on', t + 0.5, 1, 0.12); return;
    case 'blow': if (!told) change('on', t + 0.62, 0, 0.12); return;
    case 'knead': case 'pour': case 'dig': if (!told) change('on', t + 0.5, 1, 0.8); return;
    case 'water': if (!told) change('size', t + 0.8, 1.16, Math.max(0.5, until - t - 0.8)); return;
    case 'cast': if (!told) { change('spin', t + 0.95, 1, 0.5); change('bounce', t + 0.95, 1, 0.6); } return;
    case 'shake': change('shake', t, 1, until - t); return;
    default:
  }
}

// ---- how it is held ----------------------------------------------------------------------------

function during(o: StageObject, action: string, u: number, k: number): Use {
  const kind = kindOf(o.layer);
  if (suits(action, kind) && SKILLS[action]!.use) return SKILLS[action]!.use!(u, k, kind);
  // Between songs a guitar stays where it hangs.
  if (playable(kind) && QUIET.has(action)) return SKILLS.play!.use!(0.2, k, kind);
  return { grip: gripOf(o), angle: tipOf(action, u), mirror: mirrored(o.thing) };
}
const gripOf = (o: StageObject): Pt => (o.thing.grip as Pt | undefined) ?? [0, -Math.min(o.thing.h * 0.45, 90)];

/** A bowl up on a table: the whisk leans over instead of the hand going up in front of the face. */
function leant(stage: Stage, who: number, a: Act, use: Use, k: number, t: number): Use {
  const skill = SKILLS[a.action];
  if (skill?.on !== 'top' || !use.tip || use.at) return use;
  const job = jobOf(stage, who, a);
  if (a.action === 'hammer' && job && !job.target && job.who === undefined) return { ...use, angle: use.angle - 82 }; // a nail in the wall
  if (a.action === 'hammer' && job?.target && FELLED.has(kindOf(job.target.layer))) return { ...use, angle: use.angle - 34 };
  if (skill.hit) return use;
  const w = job?.target ? workAt(stage, who, a, job, t) : undefined;
  if (!w) return use;
  const { layer, shape } = stage.actors[who]!;
  const site = inFigure(layer, momentOf(layer, sinceOf(layer, t), stage.seconds), w, shape.tall);
  const d = along(use, k, use.tip);
  const long = Math.hypot(d[0], d[1]);
  const drop = site[1] - 396; // the hand no higher than the chest
  if (d[1] <= drop || long < 60) return use;
  const now = Math.atan2(d[0], d[1]);
  const want = Math.acos(clamp(drop / long, 0.3, 1));
  return want > now ? { ...use, angle: use.angle - ((want - now) * 180) / Math.PI } : use;
}

/** How a thing sits in somebody's hand at this moment; it turns over from one job to the next. */
export function holdOf(stage: Stage, who: number, o: StageObject, t: number): Use {
  const a = stage.actors[who]!;
  const m = momentOf(a.layer, sinceOf(a.layer, t), stage.seconds);
  const k = o.k / unit(stage, who);
  const now = leant(stage, who, m.cur, during(o, m.cur.action, into(m), k), k, t);
  if (!m.prev || m.u >= 0.3) return now;
  const was = leant(stage, who, m.prev, during(o, m.prev.action, m.before + m.u, k), k, t);
  const q = smooth(m.u / 0.3);
  if (!!was.at !== !!now.at) return now;
  const near = ((((now.angle - was.angle) % 360) + 540) % 360) - 180;
  const mid = (p: Pt, r: Pt): Pt => [lerp(p[0], r[0], q), lerp(p[1], r[1], q)];
  return { ...now, grip: !!was.mirror === !!now.mirror ? mid(was.grip, now.grip) : now.grip, angle: now.angle - near * (1 - q), at: now.at && was.at ? mid(was.at, now.at) : now.at };
}

/** From the hand to a point of the thing, in figure units. */
function along(use: Use, k: number, q: Pt): Pt {
  const s = use.mirror ? -k : k;
  return turn([(q[0] - use.grip[0]) * s, (q[1] - use.grip[1]) * k], [0, 0], use.angle);
}

/** A point of a held thing in frame px. */
export function onTool(stage: Stage, who: number, o: StageObject, t: number, q?: Pt, off = false): { p: Pt; angle: number; flip: number; mirror: boolean } {
  const a = stage.actors[who]!;
  const use: Use = off ? { grip: gripOf(o), angle: 0, mirror: mirrored(o.thing) } : holdOf(stage, who, o, t);
  const f = frameAt(a.layer, sinceOf(a.layer, t), stage.seconds, a.index, aimOf(stage, who, t), true);
  const b = bonesOf(f, a.shape);
  const hand: Pt = use.at ? [use.at[0] + b.chest[0], use.at[1] + b.chest[1] - 345] : off ? b.pL : palmOf(b, f).at;
  const d = along(use, o.k / unit(stage, who), q ?? use.tip ?? [0, 0]);
  return { p: onScreen(a.layer, f, [hand[0] + d[0], hand[1] + d[1]], a.shape.tall), angle: use.angle * f.moment.flip, flip: f.moment.flip, mirror: !!use.mirror };
}

// ---- where the hands go --------------------------------------------------------------------------

/** The spot on the thing where the work is done, frame px. */
/** Where somebody's work is being done at this moment, for the camera. */
export function siteOf(stage: Stage, who: number, a: Act, t: number): Pt | undefined {
  const job = SKILLS[a.action]?.on ? jobOf(stage, who, a) : undefined;
  return job && t >= job.t && t <= job.until ? workAt(stage, who, a, job, t) : undefined;
}
function workAt(stage: Stage, who: number, a: Act, job: Job, t: number): Pt | undefined {
  const skill = SKILLS[a.action]!;
  const u = unit(stage, who);
  const actor = stage.actors[who]!;
  if (job.who !== undefined) {
    const face = faceOf(stage, job.who, t);
    const body = ghostOf(stage, job.who);
    if (body && skill.on === 'middle') {
      const m = markOf(stage, body, t);
      return [m.x, m.y - (body.thing.h * m.k) / 2];
    }
    if (skill.on === 'over') return [face[0], face[1] - 190 * u];
    return skill.on === 'top' || !skill.on ? face : [face[0], face[1] + 190 * u];
  }
  if (job.animal !== undefined) return undefined;
  const o = job.target;
  if (!o) {
    // Nothing named: a spot on the wall in front of them, and it stays where it is.
    const rest = a.action === 'hammer' ? NAIL : skill.rest;
    if (!STAYS.has(a.action) || !rest) return undefined;
    const then = momentOf(actor.layer, sinceOf(actor.layer, job.t + 0.01), stage.seconds);
    const { layer } = actor;
    return [layer.x + layer.w / 2 + then.moved + then.flip * rest[0] * u, layer.y + (layer.h * 800) / 820 - then.up + (rest[1] - 800) * u];
  }
  // What has just been sent flying is where it was hit; what they have since picked up is where it lay.
  const mine = (at: number) => { const s = lastSeg(o, at); return s.kind === 'held' && s.by === who; };
  if (mine(job.t)) return undefined;
  const m = markOf(stage, o, ['kick', 'swing'].includes(a.action) || mine(t) ? job.t : t);
  const flat = Math.abs(Math.sin((m.rot * Math.PI) / 180));
  const half = (lerp(o.thing.w, o.thing.h, flat) * m.k) / 2;
  const at = momentOf(actor.layer, sinceOf(actor.layer, t), stage.seconds);
  const me = actor.layer.x + actor.layer.w / 2 + at.moved;
  // A tree is felled at the trunk, on the side they are on.
  if (FELLED.has(kindOf(o.layer)) && a.action === 'hammer') return [m.x - at.flip * 26 * m.k, Math.max(m.y - h_(o, m) * 0.4, floorLine(stage) - 470 * u)];
  // On something wide they work on the part in front of them.
  const x = half > 90 * u && a.action !== 'spray' ? clamp(me + at.flip * ((skill.gap ?? 150) + (skill.on === 'middle' ? 0 : stepBack((floorLine(stage) - m.y + h_(o, m)) / u))) * u, m.x - half * 0.78, m.x + half * 0.78) : m.x;
  const h = lerp(o.thing.h, o.thing.w, flat) * m.k;
  const top = m.y - h * (SOFT_TOP[kindOf(o.layer)] ?? 1);
  if (skill.on === 'foot') return [x, floorLine(stage)];
  // Something taller than they are, from the ground up: at a height they can work at.
  const low = m.y > floorLine(stage) - 300 * u;
  if (skill.on === 'over') return [x, Math.max(top - 104 * u, low ? floorLine(stage) - 440 * u : -1e4)];
  if (skill.on === 'middle') return [x, clamp(m.y - h / 2, floorLine(stage) - 610 * u, floorLine(stage) - 250 * u) * (h > 500 * u ? 1 : 0) + (m.y - h / 2) * (h > 500 * u ? 0 : 1)];
  return [x, Math.max(top, low ? floorLine(stage) - 470 * u : -1e4)];
}
/** How wide what they work on is, px. */
function girth(stage: Stage, job: Job): number {
  const o = job.target ?? (job.who === undefined ? undefined : ghostOf(stage, job.who));
  return o ? o.thing.w * o.k : job.who === undefined ? 0 : 200 * unit(stage, job.who);
}
const h_ = (o: StageObject, m: { k: number }): number => o.thing.h * m.k;
/** Things you work inside of, below the rim, or whose top is not their highest point. */
const SOFT_TOP: Record<string, number> = { bed: 0.5, sofa: 0.5, cooker: 1, plant: 0.62, flower: 0.8, cake: 0.6 };

/** Where both hands have to be for a skill, when the pose alone doesn't put them there. */
export function workAim(stage: Stage, who: number, a: Act, t: number): Aim | undefined {
  const skill = SKILLS[a.action];
  if (!skill) return undefined;
  const actor = stage.actors[who]!;
  const job = jobOf(stage, who, a);
  const layer = actor.layer;
  const m = momentOf(layer, sinceOf(layer, t), stage.seconds);
  const u = m.cur === a ? into(m) : t - (job?.t ?? t);
  const pose = skill.pose(u, m.dur);
  const tool = job?.tool;
  const k = tool ? tool.k / unit(stage, who) : 1;
  const use = tool ? leant(stage, who, a, during(tool, a.action, u, k), k, t) : undefined;
  const w = job ? workAt(stage, who, a, job, t) : undefined;
  const spot = w ? inFigure(layer, m, w, actor.shape.tall) : undefined;
  const eyes = spot ? { look: [spot[0], spot[1] + (skill.on === 'over' ? 120 : 0)] as Pt, lk: 0.8 * smooth(u / 0.25) } : { look: undefined, lk: 0 };
  const easy = smooth(u / 0.3);
  if (use?.at) {
    const put = (q: Pt | undefined): Pt | undefined => { if (!q) return undefined; const d = along(use, k, q); return [use.at![0] + d[0], use.at![1] + d[1]]; };
    return { to: put(use.r) ?? [pose.hRx ?? REST.hRx, pose.hRy ?? REST.hRy], left: put(use.l), k: easy, look: [200, 300], lk: 0 };
  }
  const site = spot ?? (skill.on ? skill.rest : undefined);
  let to: Pt = [pose.hRx ?? REST.hRx, pose.hRy ?? REST.hRy];
  let fix = 0;
  let firm = 0;
  if (site && (skill.on || !tool)) {
    const wander = skill.path?.(u) ?? [0, 0];
    // A blow: the hand stays where it lands from, and the hammer does the travelling.
    const lands = tool && use && skill.hit && suits(a.action, kindOf(tool.layer)) ? leant(stage, who, a, skill.use!(skill.hit, k, kindOf(tool.layer)), k, t) : use;
    const d = lands?.tip ? along(lands, k, lands.tip) : [0, 0];
    if (skill.on) {
      to = [site[0] + wander[0] - d[0]!, site[1] + wander[1] - d[1]!];
      // It is aimed at the thing from beside it, not held inside it.
      if (a.action === 'spray' && job && spot) to[0] = Math.max(112, to[0] - girth(stage, job) / 2 / unit(stage, who) - 74);
      firm = easy;
      fix = spot ? 1 : 0;
    }
  }
  const cup = heldOff(stage, who, t);
  const second = cup ? undefined : use?.l ? along(use, k, use.l) : undefined;
  const steady = skill.steady && site ? ([site[0] + skill.steady[0], site[1] + skill.steady[1]] as Pt) : undefined;
  const left: Pt | undefined = second ? [to[0] + second[0], to[1] + second[1]] : steady;
  if (!firm && !left) return spot ? { to: [0, 0], k: 0, ...eyes } : undefined;
  return { to, left, k: firm || easy, fix, leftHand: second ? 'grip' : pose.handL, ...eyes };
}

/** What the other hand is holding while the front one works on it. */
export function heldOff(stage: Stage, who: number, t: number): StageObject | undefined {
  return stage.objects.find((o) => {
    const s = lastSeg(o, t);
    return s.kind === 'held' && s.by === who && !!s.off;
  });
}

// ---- what it throws up ----------------------------------------------------------------------------

/** Paint stays on the wall, a hole stays dug. */
const STAYS = new Set(['paint', 'dig', 'hammer', 'decorate']);
/** Where a nail goes in a wall. */
const NAIL: Pt = [236, 296];

/** Everything flying about because of what somebody is doing (or has done) now. */
export function doingsOf(stage: Stage, who: number, t: number, ink: string, lw: number): Array<Doing & { over: boolean }> {
  const a = stage.actors[who]!;
  const since = sinceOf(a.layer, t);
  const m = momentOf(a.layer, since, stage.seconds);
  const k = unit(stage, who);
  const out: Array<Doing & { over: boolean }> = [];
  const f = frameAt(a.layer, since, stage.seconds, a.index, aimOf(stage, who, t), !!heldBy(stage, who, t));
  const b = bonesOf(f, a.shape);
  const at = (p: Pt) => onScreen(a.layer, f, p, a.shape.tall);
  const front = at(palmOf(b, f).at);
  const body = { mouth: at([b.head[0] + 22, b.head[1] + 46 * a.shape.head]), hands: [at(b.pL), front] as [Pt, Pt], hip: at(b.pelvis), head: at(b.head), k, flip: f.moment.flip, floor: floorLine(stage), ink, lw };
  for (const act of sorted(a.layer)) {
    if (!FX.has(act.action)) continue;
    const now = act.at === m.cur.at && act.action === m.cur.action;
    if (!now && !(STAYS.has(act.action) && act.at < m.cur.at)) continue;
    const job = jobOf(stage, who, act);
    if (!job || (m.walking && now && act.action !== 'swim' && m.posture !== 'ride')) continue;
    let work = workAt(stage, who, act, job, t);
    if (act.action === 'decorate' && job.target) { const o = markOf(stage, job.target, t); work = [o.x, o.y - job.target.thing.h * (kindOf(job.target.layer) === 'cake' ? 0.57 : 0.94) * o.k]; }
    const len = job.until - job.t;
    const tool = job.tool;
    const wide = job.target || job.who !== undefined ? girth(stage, job) : undefined;
    const u = now ? into(m) : act.action === 'dig' ? Math.floor(len / 1.7) * 1.7 + 0.01 : act.action === 'hammer' ? Math.floor(len * 1.7) / 1.7 - 0.21 : len;
    const tip = now && tool && heldBy(stage, who, t) === tool ? onTool(stage, who, tool, t).p : front;
    out.push({ ...body, action: act.action, u, tip, work, wide, kind: tool ? kindOf(tool.layer) : undefined, color: act.action === 'paint' ? tool?.layer.colors?.[0] ?? a.layer.accent : tool?.layer.colors?.[0], over: now });
  }
  return out;
}

/** The ids and props a scene's riders are on, for blocking. */
export const ridesOn = (props: Prop[], layer: CharacterLayer, a: Act): Prop | undefined => (layer.perch?.mount ? props.find((p) => p.id === slug(a.target) || idOf(p.layer) === slug(a.target)) : undefined);
export type { Named };

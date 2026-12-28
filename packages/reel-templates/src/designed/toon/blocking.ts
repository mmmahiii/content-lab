/**
 * The scene as positions instead of a drawing, for the modelled 3D level (packages/three-d):
 * who stands where doing what, where every object is and in whose hand, and where the camera is,
 * several times a second. The same stage that draws the reel is asked, so both tell one story.
 */
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { easeOut, lifecycle } from '../motion';
import type { AnimalLayer, Background, CharacterLayer, DesignedReelProps, Motion, ObjectLayer, Scene, SvgLayer } from '../schema';
import { momentOf, onScreen, frameAt, sorted, type Aim } from './acting';
import { aimOf, brokenFor, cameraAt, find, kindOf, lampsAt, lyingAt, markOf, mountOf, petAt, setStage } from './director';
import { Beast } from './Beast';
import { extentOf } from './creatures';
import { inkOf, Kit } from './kit';
import { homemade } from './Homemade';
import { drawPlace, placeFor, roofed } from './Places';
import { DAYLIGHT, type Light } from './rig';
import { isStaged } from './Stage';
import { nameOf } from './library';
import { MOUNTS, type Mount } from './mounts';

const r1 = (n: number) => Math.round(n * 10) / 10;
const r3 = (n: number) => Math.round(n * 1000) / 1000;

/** `here` in every track, per step: 0 before it arrives and once it has left, up to 1 as it comes and goes. */
export interface PersonTrack {
  id: string;
  look: Partial<CharacterLayer>;
  /** Frame px a figure unit is; a grown-up is about 800 units tall. */
  unit: number;
  delay: number;
  acts: Array<{ at: number; action: string; expression?: string; target?: string; camera?: boolean }>;
  here: number[];
  /** Per step: feet x, px off the ground, way (1 right, -1 left), going, posture. */
  steps: Array<[number, number, number, 0 | 1, string]>;
  /** Per step: where the front hand goes [x, y, how firmly], and the eyes. Frame px. */
  hands: Array<[number, number, number] | null>;
  eyes: Array<[number, number, number] | null>;
  /** Per step: which of the things they are riding or sitting in, or -1, and whether it is under way. */
  rides?: Array<[number, 0 | 1]>;
  /** The height of the seat, frame px. */
  seat: number;
  voice?: number[];
}
export interface ThingTrack {
  id: string;
  thing: string;
  /** Its size in frame px as it starts, before `grow`. */
  w: number;
  h: number;
  sits: string;
  place?: string;
  colors?: string[];
  says?: string;
  markup: boolean;
  being: number | null;
  /** Its drawing in its own units (base middle at 0,0), switched off and on, and frame px per unit.
   * Two more when it is ever turned round: drawn to be mirrored, so words on it still read. */
  art: string[];
  unit: number;
  /** Where a hand holds it, in its own units. */
  grip: [number, number];
  /** Where somebody sits on it, and their hands and feet go, in its own units. */
  mount?: Mount;
  /** Where its face is when it is somebody. */
  face?: { x: number; y: number; size: number };
  here: number[];
  /** Per step: 1, or -1 where it is turned round (mirrored). */
  flip: number[];
  /** Per step: base middle x and y, grow, degrees, on, alpha, who holds it (-1 nobody), lying flat, broken. */
  steps: Array<[number, number, number, number, number, number, number, 0 | 1, 0 | 1]>;
}
export interface PetTrack {
  here: number[];
  id: string;
  species: string;
  color?: string;
  accent?: string;
  w: number;
  h: number;
  /** Its drawings in its own units, one for every different pose, and frame px per unit. */
  art: string[];
  unit: number;
  /** Per step: which drawing. */
  drawn: number[];
  /** Per step: x, y of the feet, way, what it does, seconds into it, what it feels. */
  steps: Array<[number, number, number, string, number, string]>;
}
export interface Blocking {
  seconds: number;
  fps: number;
  feet: number;
  background: Background;
  palette: string[];
  lamps: number | null;
  /** The place as planes at their depth (1 is with the people, less is further away), drawn on the 1080x1920 frame. */
  planes: Array<{ depth: number; corner: number; art: string; again?: string; drift?: { by: number; round: number }; front?: true }>;
  indoor: boolean;
  /** The camera goes along with somebody, so the place repeats for as long as they go, every second time mirrored. */
  roams: boolean;
  weather: string[];
  people: PersonTrack[];
  things: ThingTrack[];
  pets: PetTrack[];
  /** Per step: the point of the scene in shot, where it is on the screen, zoom, roll, which shot. */
  camera: Array<[number, number, number, number, number, number, number]>;
}

const LOOKS = ['skin', 'hair', 'hair_color', 'top_color', 'bottom_color', 'accent', 'outfit', 'accessory', 'build', 'age', 'beard', 'eye_color', 'shoe_color', 'being', 'colors', 'size'] as const;

/** Plain colours without outlines, shadows or highlights: in 3D the light makes those. */
const PLAIN: Light = { ...DAYLIGHT, ambient: undefined, amount: 0, rim: undefined };
const flat = (node: React.ReactNode) => renderToStaticMarkup(React.createElement(React.Fragment, null, node));

function presence(l: Motion, t: number, seconds: number): number {
  const life = lifecycle(t, seconds, l);
  if (!life.visible) return 0;
  const come = (l.effect ?? 'none') === 'none' ? 1 : easeOut(Math.min(1, life.p));
  return r3(Math.max(0.05, come * (1 - Math.min(1, Math.max(0, life.exitP)))));
}

function blockScene(scene: Scene, props: DesignedReelProps, fps: number, index: number): Blocking {
  const style = { ...props.direction.style, medium: undefined, line: 'none', colours: undefined } as NonNullable<DesignedReelProps['direction']['style']>;
  const ink = inkOf(style);
  const stage = setStage(scene, props.direction.style?.body);
  const D = scene.seconds;
  const times = Array.from({ length: Math.ceil(D * fps) + 1 }, (_, i) => Math.min(i / fps, D));
  const people = stage.actors.map((a, who): PersonTrack => {
    const wait = Math.max(0, a.layer.delay ?? 0);
    const unit = (a.layer.h / 820) * a.shape.tall;
    const rides = times.map((t): [number, 0 | 1] => {
      const on = mountOf(stage, who, t) ?? (a.layer.perch?.lead ? stage.objects.find((o) => stage.actors.some((q, n) => q.layer === a.layer.perch!.lead && mountOf(stage, n, t) === o)) : undefined);
      return [on ? stage.objects.indexOf(on) : -1, momentOf(a.layer, Math.max(0, t - wait), D).walking ? 1 : 0];
    });
    const px = (t: number, p: Aim['to'] | undefined, k: number | undefined): [number, number, number] | null => {
      if (!p || !k || k < 0.02) return null;
      const f = frameAt(a.layer, Math.max(0, t - wait), D, a.index);
      const at = onScreen(a.layer, f, p, a.shape.tall);
      return [r1(at[0]), r1(at[1]), r3(k)];
    };
    return {
      id: a.id,
      look: Object.fromEntries(LOOKS.flatMap((k) => (a.layer[k] === undefined ? [] : [[k, a.layer[k]]]))),
      unit: r3(unit),
      delay: wait,
      here: times.map((t) => presence(a.layer, t, D)),
      acts: sorted(a.layer).map((q) => ({ at: q.at, action: q.action, expression: q.expression ?? a.layer.expression, target: find(stage, q.target, who).obj?.id ?? q.target, camera: q.target === 'camera' })),
      steps: times.map((t) => {
        const m = momentOf(a.layer, Math.max(0, t - wait), D);
        return [r1(a.layer.x + a.layer.w / 2 + m.moved), r1(m.up), m.flip, m.walking ? 1 : 0, m.posture];
      }),
      hands: times.map((t) => { const aim = aimOf(stage, who, t); return px(t, aim?.to, aim?.k); }),
      eyes: times.map((t) => { const aim = aimOf(stage, who, t); return px(t, aim?.look, aim?.lk); }),
      ...(rides.some(([on]) => on >= 0) ? { rides } : {}),
      seat: r1((a.layer.perch?.seat ?? 0) * unit),
      voice: a.layer.voice,
    };
  });
  const things = stage.objects.map((o): ThingTrack => {
    const l: ObjectLayer = o.layer;
    const flip = times.map((t) => {
      const m = markOf(stage, o, t);
      const holder = m.by === undefined ? undefined : stage.actors[m.by];
      if (holder) return momentOf(holder.layer, Math.max(0, t - Math.max(0, holder.layer.delay ?? 0)), D).flip;
      return m.flip ?? (l.flip ? -1 : 1);
    });
    const draw = (on: number, mirrored: boolean) => flat(o.thing.draw(new Kit({ t: 0, light: PLAIN, ink, colors: l.colors, on, says: l.says, seed: o.index, id: `s${index}o${o.index}${on}${mirrored ? 'm' : ''}`, mirrored })));
    return {
      id: o.id,
      thing: nameOf(l.thing) ?? kindOf(l),
      w: r1(o.thing.w * o.k),
      h: r1(o.thing.h * o.k),
      sits: o.thing.sits ?? 'stand',
      place: l.place,
      colors: l.colors,
      says: l.says,
      markup: !!l.markup,
      being: o.being ?? null,
      art: [draw(0, false), draw(1, false), ...(flip.some((f) => f < 0) ? [draw(0, true), draw(1, true)] : [])],
      flip,
      // In somebody's hand it is there whatever it was given.
      here: times.map((t) => (markOf(stage, o, t).by === undefined ? presence(l, t, D) : 1)),
      unit: r3(o.k),
      grip: (o.thing.grip ?? [0, -Math.min(o.thing.h * 0.45, 90)]) as [number, number],
      mount: MOUNTS[kindOf(l)],
      face: o.being === undefined ? undefined : stage.actors[o.being]?.shape.being?.face,
      steps: times.map((t) => {
        const m = markOf(stage, o, t);
        return [r1(m.x), r1(m.y), r3(m.k / o.k), r1(m.rot), r3(m.on), r3(m.alpha), m.by ?? -1, lyingAt(o, t) ? 1 : 0, brokenFor(o, t) === undefined ? 0 : 1];
      }),
    };
  });
  // A drawing made for this scene alone stands where it was put.
  scene.layers.forEach((layer, n) => {
    if (layer.kind !== 'svg') return;
    const l: SvgLayer = layer;
    const it = homemade({ markup: l.markup, w: l.w, h: l.h });
    const art = flat(it.draw(new Kit({ t: 0, light: PLAIN, ink, seed: n, id: `s${index}d${n}` })));
    things.push({
      id: `drawing-${n}`, thing: 'drawing', w: r1(l.w), h: r1(l.h), sits: 'stand', markup: true, being: null, art: [art, art], unit: r3(l.w / it.w), grip: [0, 0],
      here: times.map((t) => ((l.opacity ?? 1) < 0.05 ? 0 : presence(l, t, D))), flip: times.map(() => 1),
      steps: times.map(() => [r1(l.x + l.w / 2), r1(l.y + l.h), 1, r1(l.rotate ?? 0), 0, 1, -1, 0, 0]),
    });
  });
  const pets = stage.animals.map((a, i): PetTrack => {
    const l: AnimalLayer = a.layer;
    const e = extentOf(a.c);
    const art: string[] = [];
    const drawn = times.map((t) => {
      const m = petAt(stage, i, t);
      const k = new Kit({ t, light: PLAIN, ink, seed: a.index, id: `s${index}z${a.index}` });
      const now = flat(React.createElement(Beast, { c: a.c, k, f: m.f, coat: l.color, accent: l.accent, since: t + a.index * 0.37, gone: m.gone, seed: a.index }));
      const had = art.indexOf(now);
      return had >= 0 ? had : art.push(now) - 1;
    });
    return {
      art,
      here: times.map((t) => (petAt(stage, i, t).by === undefined ? presence(l, t, D) : 1)),
      drawn,
      unit: r3(a.k),
      id: a.id,
      species: String(l.species ?? 'cat'),
      color: l.color,
      accent: l.accent,
      w: r1(e.w * a.k),
      h: r1(e.h * a.k),
      steps: times.map((t) => { const m = petAt(stage, i, t); return [r1(m.x), r1(m.y), m.flip, m.act.action, r3(m.u), m.act.expression ?? '']; }),
    };
  });
  const bg = scene.background;
  const name = bg.kind === 'world' ? placeFor(bg.world) : undefined;
  const colors = bg.colors?.length ? bg.colors : props.direction.palette;
  const star = stage.actors[0]?.layer;
  const lamps = lampsAt(stage, 0);
  const drawn = (mirrored: boolean) => (name ? drawPlace(name, { mirrored, t: 0, palette: props.direction.palette, lead: star ? star.colors?.[0] ?? star.top_color : undefined, colors, time: bg.time, style, made: bg.made, seed: `s${bg.made?.name ?? bg.world}${colors[0]}`, speed: bg.speed, lamps: lamps ?? 1, decor: bg.decor, taken: stage.taken, mine: stage.mine, bare: true }) : null);
  const place = drawn(false);
  // The doors, the dashboard and the wheel of a car are between us and whoever sits in it.
  const inside = /^(moving-)?car(-open-door)?$/.test(name ?? '') ? place?.near ?? [] : [];
  // The same drawn to be mirrored, where that is different: a shop's name still reads.
  const other = stage.roams ? drawn(true) : null;
  return {
    planes: [...(place?.planes ?? []), ...inside].map((p, i) => {
      const [art, again] = [flat(p.node), other?.planes[i] ? flat(other.planes[i]!.node) : undefined];
      return { depth: p.depth, corner: p.corner ?? 0, art, ...(again?.includes('<text') ? { again } : {}), ...(p.drift ? { drift: p.drift } : {}), ...(inside.includes(p) ? { front: true as const } : {}) };
    }),
    roams: !!stage.roams,
    indoor: name ? roofed(bg.world, bg.made) : true,
    seconds: D,
    fps,
    feet: stage.feet,
    background: scene.background,
    palette: props.direction.palette,
    lamps: lamps ?? null,
    weather: (scene.atmosphere ?? []).map((a) => a.kind),
    people,
    things,
    pets,
    camera: times.map((t) => {
      const c = cameraAt(stage, t);
      const shot = stage.shots.reduce((last, s, n) => (s.at <= t + 1e-6 ? n : last), 0);
      return [r1(c.c[0]), r1(c.c[1]), r1(c.s[0]), r1(c.s[1]), r3(c.z), r3(c.roll), shot];
    }),
  };
}

/** One per scene; null for scenes of words alone. */
export const blockingFor = (props: DesignedReelProps, fps = 15): Array<Blocking | null> => props.scenes.map((s, i) => (isStaged(s) ? blockScene(s, props, fps, i) : null));

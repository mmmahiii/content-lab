/**
 * A drawn scene, put together: the place in planes behind and in front, everyone and
 * everything in between in the right order, one camera over all of it, and the light of the
 * hour on top. Words are not drawn here: they stay on the glass (DesignedReel.tsx).
 */
import React, { useMemo } from 'react';
import { AbsoluteFill } from 'remotion';
import { AnimalView } from '../Animals';
import { combine, enter, exit, lifecycle, toStyle } from '../motion';
import type { Background, Layer, ObjectLayer, Scene, VisualStyle } from '../schema';
import { artFilter, Medium, useVisualStyle } from '../Style';
import { ActorView } from './Actor';
import { momentOf } from './acting';
import { down, inkOf, Kit, up } from './kit';
import { drawPlace, lightIn, placeFor, type Plane } from './Places';
import { clamp, DAYLIGHT, lerp, LightContext, mix, type Light } from './rig';
import { aimOf, bedOf, cameraAt, heldBy, lampsAt, markOf, mirrored, planeAt, setStage, tipOf, type Cam, type Stage, type StageObject } from './director';

const box: React.CSSProperties = { position: 'absolute', inset: 0, overflow: 'visible' };

const Planes: React.FC<{ planes: Plane[]; cam: Cam }> = ({ planes, cam }) => (
  <svg width={1080} height={1920} viewBox="0 0 1080 1920" style={box}>
    {planes.map((p, i) => {
      const at = planeAt(cam, p.depth);
      return (
        <g key={i} transform={`translate(${at.x.toFixed(2)} ${at.y.toFixed(2)}) scale(${at.z.toFixed(4)})`}>
          {p.node}
        </g>
      );
    })}
  </svg>
);

/** One object where it stands, hangs, falls or flies. */
const Loose: React.FC<{ o: StageObject; stage: Stage; t: number; style: VisualStyle; light: Light; seconds: number }> = ({ o, stage, t, style, light, seconds }) => {
  const m = markOf(stage, o, t);
  const life = lifecycle(t, seconds, o.layer);
  if (!life.visible || m.alpha <= 0.01 || m.by !== undefined) return null;
  const look = combine(enter(o.layer.effect ?? 'none', life.p, 0, o.index), exit(o.layer.exit, life.exitP));
  const flip = o.layer.flip ? -1 : 1;
  const ink = inkOf(style);
  const kit = new Kit({ t, light: { ...light, from: (light.from * flip) as -1 | 1 }, ink: { ...ink, w: ink.w * Math.min(1.25, stage.scale / m.k) }, colors: o.layer.colors, on: m.on, says: o.layer.says, seed: o.index, id: `o${o.index}`, mirrored: flip < 0 });
  const stands = (o.thing.sits ?? 'stand') === 'stand' && Math.abs(m.rot) < 30;
  return (
    <div style={{ position: 'absolute', left: m.x - 1, top: m.y - 1, width: 2, height: 2, opacity: m.alpha, ...withAlpha(toStyle(look), m.alpha) }}>
      <svg width={2} height={2} viewBox="-1 -1 2 2" style={{ overflow: 'visible', display: 'block' }}>
        {stands ? <ellipse cx={-light.from * 10 * m.k} cy={1} rx={o.thing.w * 0.52 * m.k} ry={Math.min(24, 6 + o.thing.w * 0.03) * m.k} fill="#0b0620" opacity={0.2} /> : null}
        {/* turns about its own middle, and rests on its lowest edge when it has toppled */}
        <g transform={`translate(0 ${(-o.thing.h * m.k * 0.5 * Math.abs(Math.cos((m.rot * Math.PI) / 180)) - (o.thing.w * m.k * 0.5) * Math.abs(Math.sin((m.rot * Math.PI) / 180))).toFixed(1)}) rotate(${m.rot.toFixed(1)}) translate(0 ${(o.thing.h * m.k * 0.5).toFixed(1)}) scale(${(flip * m.k).toFixed(4)} ${m.k.toFixed(4)})`}>
          {o.thing.draw(kit)}
        </g>
      </svg>
    </div>
  );
};

/** The blanket over whoever is in bed: legs under it, and pulled up when they lie down. */
const Blanket: React.FC<{ bed: StageObject; flat: number; stage: Stage; t: number; style: VisualStyle; light: Light }> = ({ bed, flat, stage, t, style, light }) => {
  const m = markOf(stage, bed, t);
  const flip = bed.layer.flip ? -1 : 1;
  const ink = inkOf(style);
  const k = new Kit({ t, light: { ...light, from: (light.from * flip) as -1 | 1 }, ink, id: `bl${bed.index}` });
  const c = k.c(0, bed.layer.colors?.[0] ?? '#5f7fd9');
  const b = 5 * Math.sin(t * 1.7) * flat; // breathing
  const x = lerp(-96, -186, flat);
  const top = lerp(-286, -352, flat) - b;
  const shape = `M${x} -150C${x - 26} ${top + 60} ${x - 10} ${top + 6} ${x + 60} ${top}C${x + 190} ${top - 14} 130 -${lerp(318, 356, flat) + b} 250 -322C350 -300 402 -290 402 -230V-100H${x + 6}Q${x - 10} -120 ${x} -150Z`;
  return (
    <div style={{ position: 'absolute', left: m.x - 1, top: m.y - 1, width: 2, height: 2 }}>
      <svg width={2} height={2} viewBox="-1 -1 2 2" style={{ overflow: 'visible', display: 'block' }}>
        <g transform={`scale(${(flip * m.k).toFixed(4)} ${m.k.toFixed(4)})`}>
          {k.p(shape, c)}
          {k.p(`M${x} -150C${x - 26} ${top + 60} ${x - 10} ${top + 6} ${x + 60} ${top}C${x + 92} ${top + 2} ${x + 84} ${top + 60} ${x + 78} -100H${x + 6}Q${x - 10} -120 ${x} -150Z`, up(c, 0.34))}
          {k.s(`M120 ${top + 40}Q96 -220 122 -118M268 -300Q246 -200 272 -112M196 -330Q170 -280 178 -240`, down(c, 0.16), 6)}
        </g>
      </svg>
    </div>
  );
};
const withAlpha = (css: React.CSSProperties, alpha: number): React.CSSProperties => ({ ...css, opacity: Number(css.opacity ?? 1) * alpha });

/** The table, desk or counter people sit behind, with what is usually on it. */
function front(bg: Background, palette: string[], style: VisualStyle, light: Light, t: number): Plane | null {
  if (!bg.front || bg.front === 'none' || bg.front_y === undefined) return null;
  const y = bg.front_y;
  const wood = mix((bg.colors ?? palette)[2] ?? '#b07a4a', '#b07a4a', 0.6);
  const k = new Kit({ t, light, ink: inkOf(style), id: 'front', seed: 3 });
  return {
    depth: 1.03,
    node: (
      <>
        <rect x={-500} y={y - 26} width={2080} height={26} fill="#0b0620" opacity={0.16} />
        {k.box(-500, y + 30, 2080, 1100, 0, down(wood, 0.16))}
        {bg.front === 'counter'
          ? [0, 1, 2, 3, 4, 5].map((i) => <React.Fragment key={i}>{k.box(-330 + i * 300, y + 84, 270, 700, 10, down(wood, 0.06))}</React.Fragment>)
          : [-100, 330, 760].map((x) => <React.Fragment key={x}>{k.box(x, y + 90, 390, 190, 12, down(wood, 0.08))}{k.e(x + 195, y + 185, 17, 17, '#5c3a20')}</React.Fragment>)}
        {k.box(-500, y, 2080, 48, 8, up(wood, 0.12))}
      </>
    ),
  };
}

export const isStaged = (scene: Scene): boolean => !!placeFor(scene.background.world) || scene.layers.some((l) => l.kind === 'character' || l.kind === 'object' || l.kind === 'animal');
const LIVES_IN_THE_PLACE = new Set<string>(['character', 'object', 'animal', 'svg']);
export const inPlace = (l: Layer): boolean => LIVES_IN_THE_PLACE.has(l.kind);

export const StageView: React.FC<{
  scene: Scene;
  index: number;
  t: number;
  palette: string[];
  styleId: string;
  /** Backgrounds that are not places (gradients, patterns, skies). */
  backdrop: React.ReactNode;
  /** Weather and sparkle, over the drawing and under the words. */
  weather: React.ReactNode;
  /** Draws a designer's own SVG layer. */
  other: (layer: Layer, index: number) => React.ReactNode;
}> = ({ scene, index, t, palette, styleId, backdrop, weather, other }) => {
  const style = useVisualStyle();
  const stage = useMemo(() => setStage(scene, style.body), [scene, style.body]);
  const seconds = scene.seconds;
  const bg = scene.background;
  const name = bg.kind === 'world' ? placeFor(bg.world) : undefined;
  const cam = cameraAt(stage, t);
  const lamps = lampsAt(stage, t);
  const colors = bg.colors?.length ? bg.colors : palette;
  const place = name ? drawPlace(name, { t, colors, time: bg.time, style, keep: undefined, seed: `s${bg.world}${colors[0]}`, speed: bg.speed, lamps: lamps ?? 1, decor: bg.decor, taken: stage.taken, mine: stage.mine }) : null;
  const hour: Light = place?.light ?? (bg.time ? lightIn('outdoors', bg.time) : DAYLIGHT);
  // Someone turns the light off: colours sink into blue and the bright edges go.
  const gloom = lamps === undefined ? 0 : 1 - lamps;
  const light: Light = gloom > 0.01 ? { from: hour.from, ambient: mix(hour.ambient ?? '#2a2a66', '#1c1f55', gloom), amount: lerp(hour.amount ?? 0, 0.36, gloom), rim: gloom > 0.5 ? undefined : hour.rim } : hour;
  const people = planeAt(cam, 1);
  const desk = front(bg, palette, style, light, t);

  // Who is in front of whom: by where their feet are.
  const items: Array<{ z: number; node: React.ReactNode }> = [];
  const zOf = (o: StageObject): number => {
    const m = markOf(stage, o, t);
    if (o.thing.sits === 'wall') return -5000 + o.index;
    if (desk && Math.abs(m.y - (bg.front_y ?? 0)) < 40) return 20000 + o.index;
    const moving = Math.abs(m.y - o.layer.y) > 4 || Math.abs(m.x - o.layer.x) > 4;
    if (moving && m.y < o.layer.y - 20) return 9000;
    const under = stage.objects.find((q) => q !== o && q.thing.w * q.k > o.thing.w * o.k * 0.9 && Math.abs(q.layer.x - m.x) < (q.thing.w * q.k) / 2 + 20 && m.y < q.layer.y - 30 && m.y > q.layer.y - q.thing.h * q.k - 30);
    if (under) return zOf(under) + 0.5;
    return m.y;
  };
  stage.objects.forEach((o) => {
    if (o.index >= 900 && markOf(stage, o, t).by !== undefined) return;
    items.push({ z: zOf(o), node: <Loose key={`o${o.index}`} o={o} stage={stage} t={t} style={style} light={light} seconds={seconds} /> });
  });
  stage.actors.forEach((a, who) => {
    const has = heldBy(stage, who, t);
    const since = Math.max(0, t - Math.max(0, a.layer.delay ?? 0));
    const m = momentOf(a.layer, since, seconds);
    const hold = has
      ? () => {
          const mk = markOf(stage, has, t);
          const s = has.k / ((a.layer.h / 820) * a.shape.tall);
          const g = has.thing.grip ?? [0, -Math.min(has.thing.h * 0.45, 90)];
          const way = mirrored(has.thing) ? -1 : 1;
          const ink = inkOf(style);
          const kit = new Kit({ t, light: { ...light, from: (light.from * m.flip * way) as -1 | 1 }, ink: { ...ink, w: ink.w / Math.max(0.6, s) }, colors: has.layer.colors, on: mk.on, says: has.layer.says, seed: has.index, id: `h${index}${who}`, mirrored: way * m.flip < 0 });
          return <g transform={`rotate(${tipOf(m.cur.action, m.u).toFixed(1)}) scale(${(way * s).toFixed(3)} ${s.toFixed(3)}) translate(${-g[0]} ${-g[1]})`}>{has.thing.draw(kit)}</g>;
        }
      : undefined;
    items.push({ z: a.layer.y + (a.layer.h * 800) / 820, node: <ActorView key={`a${who}`} layer={a.layer} t={t} sceneSeconds={seconds} index={a.index + index * 31} aim={aimOf(stage, who, t)} held={hold} /> });
  });
  stage.actors.forEach((a, who) => {
    const at = bedOf(stage, who, t);
    if (at) items.push({ z: a.layer.y + (a.layer.h * 800) / 820 + 0.2, node: <Blanket key={`q${who}`} bed={at.bed} flat={at.flat} stage={stage} t={t} style={style} light={light} /> });
  });
  stage.animals.forEach((a) => items.push({ z: a.layer.y + (a.layer.w ?? 400) * 0.8, node: <AnimalView key={`b${a.index}`} layer={a.layer} t={t} sceneSeconds={seconds} index={a.index + index * 31} /> }));
  scene.layers.forEach((l, i) => {
    if (l.kind === 'svg') items.push({ z: l.y + l.h, node: <React.Fragment key={`s${i}`}>{other(l, i)}</React.Fragment> });
  });
  items.sort((a, b) => a.z - b.z);
  const behind = items.filter((i) => i.z < 15000);
  const onDesk = items.filter((i) => i.z >= 15000);
  const world: React.CSSProperties = { position: 'absolute', left: 0, top: 0, width: 1080, height: 1920, transformOrigin: '0 0', transform: `translate(${people.x.toFixed(2)}px, ${people.y.toFixed(2)}px) scale(${people.z.toFixed(4)})` };
  const far = planeAt(cam, 0.3);
  const night = (bg.time ?? '') === 'night' || (name && !bg.time && light.ambient && light.rim);

  return (
    <LightContext.Provider value={light}>
      <AbsoluteFill style={{ overflow: 'hidden', transform: cam.roll ? `rotate(${cam.roll.toFixed(2)}deg) scale(1.09)` : undefined }}>
        <AbsoluteFill style={{ filter: artFilter(styleId, style, false) }}>
          {place ? <Planes planes={place.planes} cam={cam} /> : <AbsoluteFill className={styleId} style={{ transformOrigin: '0 0', transform: `translate(${far.x.toFixed(2)}px, ${far.y.toFixed(2)}px) scale(${far.z.toFixed(4)})` }}>{backdrop}</AbsoluteFill>}
        </AbsoluteFill>
        {/* The closer the shot, the more the place falls back behind the people. */}
        {place && cam.z > 1.25 ? <AbsoluteFill style={{ background: light.ambient && light.amount ? mix('#1c1a3a', light.ambient, 0.3) : '#fff8ec', opacity: clamp((cam.z - 1.25) * 0.09, 0, 0.17) }} /> : null}
        <AbsoluteFill style={{ filter: artFilter(styleId, style, true) }}>
          <div style={world}>{behind.map((i) => i.node)}</div>
          {desk ? <Planes planes={[desk]} cam={cam} /> : null}
          {onDesk.length ? <div style={world}>{onDesk.map((i) => i.node)}</div> : null}
          {place?.near.length ? <Planes planes={place.near} cam={cam} /> : null}
        </AbsoluteFill>
        {night ? <AbsoluteFill style={{ background: 'radial-gradient(ellipse 80% 60% at 50% 52%, rgba(12,8,44,0) 30%, rgba(12,8,44,0.42) 100%)' }} /> : null}
        {gloom > 0.01 ? <AbsoluteFill style={{ background: `radial-gradient(ellipse 90% 70% at 60% 45%, rgba(14,14,58,${(0.34 * gloom).toFixed(3)}) 0%, rgba(8,8,40,${(0.74 * gloom).toFixed(3)}) 100%)` }} /> : null}
        <Medium style={style} />
        {weather}
        {scene.tint ? <AbsoluteFill style={{ background: scene.tint, mixBlendMode: 'soft-light' }} /> : null}
      </AbsoluteFill>
    </LightContext.Provider>
  );
};
export type { ObjectLayer };

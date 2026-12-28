/**
 * A drawn scene, put together: the place in planes behind and in front, everyone and
 * everything in between in the right order, one camera over all of it, and the light of the
 * hour on top. Words are not drawn here: they stay on the glass (DesignedReel.tsx).
 */
import React, { useMemo } from 'react';
import { AbsoluteFill } from 'remotion';
import { combine, enter, exit, lifecycle, toStyle } from '../motion';
import type { Background, CharacterLayer, Layer, ObjectLayer, Scene, VisualStyle } from '../schema';
import { Lit, useFinish } from '../light/Lit';
import { marksAt } from '../light/quality';
import { Drawn, lineWeight, Medium, useVisualStyle } from '../Style';
import { ActorView, shapeOf } from './Actor';
import { frameAt, momentOf, sorted } from './acting';
import { CarriedFace } from './Being';
import { Beast } from './Beast';
import { extentOf } from './creatures';
import { spins } from './zoo';
import { down, inkOf, Kit, up, sagging } from './kit';
import { nameOf } from './library';
import { drawPlace, lightIn, placeFor, type Plane } from './Places';
import { clamp, DAYLIGHT, lerp, LightContext, mix, shade, type Light } from './rig';
import { aimOf, bedOf, brokenFor, cameraAt, carrierOf, dustAt, faceOf, find, heldBy, hostOf, bearerOf, lampsAt, lyingAt, markOf, mirrored, mountOf, petAt, petBounds, petHead, planeAt, setStage, tipOf, type Cam, type Stage, type StageObject } from './director';
import { Fx, fxBeneath } from './Fx';
import { MOUNTS } from './mounts';
import { FLAT } from './rehearse';
import { SKILLS } from './skills';
import { goingOn, Happen, OVERHEAD } from './Happen';
import { doingsOf, heldOff, holdOf, jobOf } from './work';

const box: React.CSSProperties = { position: 'absolute', inset: 0, overflow: 'visible' };

/** A place is drawn from -300 to 1380. Past that it comes round again, mirrored so its edges meet. */
const [FROM, WIDE] = [-300, 1680];
const Planes: React.FC<{ planes: Plane[]; cam: Cam; again?: () => Plane[] }> = ({ planes, cam, again }) => (
  <svg width={1080} height={1920} viewBox="0 0 1080 1920" style={box}>
    {again ? <clipPath id="tile"><rect x={FROM - 1} y={-3000} width={WIDE + 2} height={8000} /></clipPath> : null}
    {planes.map((p, i) => {
      const at = planeAt(cam, p.depth);
      if (p.corner) {
        // It keeps to its corner wherever the camera looks, and gives a little as that moves.
        const edge = p.corner < 0 ? 0 : 1080;
        const give = clamp((at.x + 540 * at.z - 540) * 0.16, -46, 46);
        return <g key={i} transform={`translate(${(edge - edge * at.z + give).toFixed(2)} ${at.y.toFixed(2)}) scale(${at.z.toFixed(4)})`}>{p.node}</g>;
      }
      if (again) {
        const first = Math.floor((-at.x / at.z - FROM) / WIDE);
        const last = Math.floor(((1080 - at.x) / at.z - FROM) / WIDE);
        const tiles = Array.from({ length: Math.min(4, last - first + 1) }, (_, n) => first + n);
        return (
          <g key={i} data-plane={p.depth} transform={`translate(${at.x.toFixed(2)} ${at.y.toFixed(2)}) scale(${at.z.toFixed(4)})`}>
            {tiles.map((n) => (
              <g key={n} transform={n % 2 ? `translate(${1080 + WIDE * n} 0) scale(-1 1)` : `translate(${WIDE * n} 0)`} clipPath="url(#tile)">
                {n % 2 ? again()[i]?.node : p.node}
              </g>
            ))}
          </g>
        );
      }
      return (
        <g key={i} data-plane={p.depth} transform={`translate(${at.x.toFixed(2)} ${at.y.toFixed(2)}) scale(${at.z.toFixed(4)})`}>
          {p.node}
        </g>
      );
    })}
  </svg>
);

const WET: Record<string, string> = { mug: '#6b4327', coffee: '#6b4327', 'tea-cup': '#a8672f', glass: '#bfe3f2', 'wine-glass': '#8e1b3b', bottle: '#bfe3f2', jar: '#e0a43a', milk: '#fdfdf8', cocktail: '#ff9f5a', vase: '#bfe3f2', egg: '#ffc93c' };
/** What is left of a cup: two halves, the bits that jumped, and what was in it. */
const Broken: React.FC<{ o: StageObject; m: { x: number; y: number; k: number; alpha: number }; kit: Kit; since: number; flip: number; light: Light }> = ({ o, m, kit, since, flip, light }) => {
  const { w, h } = o.thing;
  const id = `bk${o.index}`.replace('.', '-');
  const p = 1 - (1 - clamp(since / 0.34, 0, 1)) ** 3;
  const zig = `L${-w * 0.02} ${-h * 0.72}L${w * 0.09} ${-h * 0.55}L${-w * 0.07} ${-h * 0.34}L${w * 0.05} ${-h * 0.16}L0 30`;
  const wet = WET[nameOf(o.layer.thing) ?? ''];
  const main = o.layer.colors?.[0] ?? (nameOf(o.layer.thing) === 'mug' ? '#ff6b5e' : '#e9eef2');
  const bits = [-1.25, -0.85, -0.4, 0.35, 0.8, 1.2, 1.5].map((s, i) => {
    const far = s * w * (0.62 + 0.13 * (i % 3)) * p;
    const up_ = h * (0.5 + 0.24 * ((i * 2) % 3)) * 4 * clamp(since / 0.42, 0, 1) * (1 - clamp(since / 0.42, 0, 1));
    const r = Math.min(w, h) * (0.09 + 0.035 * (i % 3));
    return <path key={i} d={`M${-r} 0L${r * 0.3} ${-r * 1.3}L${r} ${-r * 0.1}Z`} transform={`translate(${far.toFixed(1)} ${(-up_).toFixed(1)}) rotate(${(s * 130 * p).toFixed(0)})`} fill={i % 2 ? main : down(main, 0.16)} stroke={kit.ink.edge(main)} strokeWidth={kit.ink.w * 0.7} strokeLinejoin="round" />;
  });
  return (
    <div style={{ position: 'absolute', left: m.x - 1, top: m.y - 1, width: 2, height: 2, opacity: m.alpha }}>
      <svg width={2} height={2} viewBox="-1 -1 2 2" style={{ overflow: 'visible', display: 'block' }}>
        <defs>
          <clipPath id={`${id}a`}><path d={`M${-w * 2} ${-h * 2}H${w * 0.04}V${-h}${zig}H${-w * 2}Z`} /></clipPath>
          <clipPath id={`${id}b`}><path d={`M${w * 2} ${-h * 2}H${w * 0.04}V${-h}${zig}H${w * 2}Z`} /></clipPath>
        </defs>
        <g transform={`scale(${(flip * m.k).toFixed(4)} ${m.k.toFixed(4)})`}>
          {wet ? <path d={`M${-w * 0.9} 6C${-w * 0.7} -12 ${w * 0.2} -10 ${w * 0.75} -7C${w * 1.35} -4 ${w * 1.1} 16 ${w * 0.5} 15C${w * 0.1} 24 ${-w * 0.5} 17 ${-w * 0.9} 6Z`} transform={`scale(${(0.35 + 0.75 * p).toFixed(3)} ${(0.6 + 0.6 * p).toFixed(3)})`} fill={wet} opacity={0.9} /> : <ellipse cx={-light.from * 8} cy={2} rx={w * 0.8 * p} ry={9} fill="#0b0620" opacity={0.18} />}
          <g transform={`translate(${(-w * 0.2 * p).toFixed(1)} 0) rotate(${(-32 * p).toFixed(1)} ${-w * 0.4} 0)`}><g clipPath={`url(#${id}a)`}>{o.thing.draw(kit)}</g></g>
          <g transform={`translate(${(w * 0.24 * p).toFixed(1)} 0) rotate(${(38 * p).toFixed(1)} ${w * 0.4} 0)`}><g clipPath={`url(#${id}b)`}>{o.thing.draw(kit)}</g></g>
          {bits}
        </g>
      </svg>
    </div>
  );
};

/** All of an animal, or only its head. */
const beastBox = (stage: Stage, i: number, t: number, head: boolean): { x: number; y: number; w: number; h: number } => {
  if (head) {
    const { p, r } = petHead(stage, i, t);
    return { x: p[0], y: p[1] + r, w: r * 2, h: r * 2 };
  }
  const [x0, y0, x1, y1] = petBounds(stage, i, t);
  return { x: (x0 + x1) / 2, y: y1, w: x1 - x0, h: y1 - y0 };
};

/** One of the cast in somebody's hand: only its face acts (Being.tsx draws it). */
const Carried: React.FC<{ o: StageObject; t: number; seconds: number; style: VisualStyle; L: Light; flip: number }> = ({ o, t, seconds, style, L, flip }) => {
  const layer = { kind: 'character', id: `carried-${o.index}`, being: o.layer.thing, markup: o.layer.markup, mw: o.layer.w, mh: o.layer.h, limbs: 'none', x: 0, y: 0, w: 420, h: 820, facing: flip < 0 ? 'left' : 'right', actions: o.layer.acts } as CharacterLayer;
  const lw = lineWeight(style);
  const ink = style.ink ?? '#1b1b1b';
  return <CarriedFace layer={layer} m={shapeOf(layer, style.body)} f={frameAt(layer, t, seconds, o.index)} L={L} index={o.index} since={t} inks={{ edge: (fill) => (lw >= 1.4 ? ink : mix(shade(fill, 0.34), ink, 0.55)), w: 1.2 + 3.1 * lw }} />;
};

/** One object where it stands, hangs, falls or flies. */
const Loose: React.FC<{ o: StageObject; stage: Stage; t: number; style: VisualStyle; light: Light; seconds: number }> = ({ o, stage, t, style, light, seconds }) => {
  const m = markOf(stage, o, t);
  const life = lifecycle(t, seconds, o.layer);
  if (!life.visible || m.alpha <= 0.01 || m.by !== undefined) return null;
  const look = combine(enter(o.layer.effect ?? 'none', life.p, 0, o.index), exit(o.layer.exit, life.exitP));
  const flip = m.flip ?? (o.layer.flip ? -1 : 1);
  const ink = inkOf(style);
  const since = brokenFor(o, t);
  const kit = new Kit({ t, light: { ...light, from: (light.from * flip) as -1 | 1 }, ink: { ...ink, w: ink.w * Math.min(1.25, stage.scale / m.k) }, colors: o.layer.colors, on: since === undefined ? m.on : 0, says: o.layer.says, sag: sagging(o.layer, t), seed: o.index, id: `o${o.index}`, mirrored: flip < 0 });
  if (since !== undefined) return <Broken o={o} m={m} kit={kit} since={since} flip={flip} light={light} />;
  const stands = m.pet === undefined && (o.thing.sits ?? 'stand') === 'stand' && Math.abs(m.rot) < 30;
  return (
    <div style={{ position: 'absolute', left: m.x - 1, top: m.y - 1, width: 2, height: 2, opacity: m.alpha, ...withAlpha(toStyle(look), m.alpha) }}>
      <svg width={2} height={2} viewBox="-1 -1 2 2" style={{ overflow: 'visible', display: 'block' }}>
        {stands ? <ellipse cx={-light.from * 10 * m.k} cy={1} rx={o.thing.w * 0.52 * m.k} ry={Math.min(24, 6 + o.thing.w * 0.03) * m.k} fill="#0b0620" opacity={0.2} /> : null}
        {/* turns about its own middle, and rests on its lowest edge when it has toppled */}
        <g transform={lyingAt(o, t) ? `matrix(${(flip * m.k).toFixed(4)} 0 ${(-0.34 * m.k).toFixed(4)} ${(FLAT * m.k).toFixed(4)} 0 0)` : `translate(0 ${(-o.thing.h * m.k * 0.5 * Math.abs(Math.cos((m.rot * Math.PI) / 180)) - (o.thing.w * m.k * 0.5) * Math.abs(Math.sin((m.rot * Math.PI) / 180))).toFixed(1)}) rotate(${m.rot.toFixed(1)}) translate(0 ${(o.thing.h * m.k * 0.5).toFixed(1)}) scale(${(flip * m.k).toFixed(4)} ${m.k.toFixed(4)})`}>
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

/** An animal where it stands, with what it feels over its head. */
const Creature: React.FC<{ a: Stage['animals'][number]; m: ReturnType<typeof petAt>; t: number; style: VisualStyle; light: Light; seed: number; seconds: number; shadow: boolean }> = ({ a, m, t, style, light, seed, seconds, shadow }) => {
  const life = lifecycle(t, seconds, a.layer);
  if (!life.visible) return null;
  const look = combine(enter(a.layer.effect ?? 'none', life.p, 0, a.index), exit(a.layer.exit, life.exitP));
  const ink = inkOf(style);
  // Small animals are filmed closer: a full-weight outline would swallow them.
  const k = new Kit({ t, light: { ...light, from: (light.from * m.flip) as -1 | 1 }, ink: { ...ink, w: ink.w * clamp(0.62 + 0.3 * Math.min(1.2, extentOf(a.c).h / 420), 0.6, 1) }, seed, id: `z${a.index}x${seed}` });
  const e = extentOf(a.c);
  const low = Math.min(1, m.up / 320);
  return (
    <div style={{ position: 'absolute', left: m.x - 1, top: m.y - 1, width: 2, height: 2, ...toStyle(look) }}>
      <svg width={2} height={2} viewBox="-1 -1 2 2" style={{ overflow: 'visible', display: 'block' }}>
        {shadow && low < 1 ? <ellipse cx={-light.from * 8 * a.k} cy={m.up + 2} rx={e.w * (a.c.family === 'bird' ? 0.3 : 0.42) * a.k * (1 - 0.5 * low)} ry={Math.min(24, 8 + e.w * 0.03) * a.k} fill="#0b0620" opacity={0.22 * (1 - low)} /> : null}
        {m.hang > 3 && spins(a) ? <path d={`M0 ${-e.h * 0.5 * a.k}V-3000`} stroke={light.rim ?? '#f4f1ff'} strokeWidth={2.5} opacity={0.7} /> : null}
        <g transform={`scale(${(m.flip * a.k).toFixed(4)} ${a.k.toFixed(4)})`}>
          <Beast c={a.c} k={k} f={m.f} coat={a.layer.color} accent={a.layer.accent} since={t + seed * 0.37} gone={m.gone} seed={seed} />
        </g>
        <Mood m={m} t={t} top={-e.h * a.k * (m.f.lie > 0.5 ? 0.62 : 1)} x={m.flip * e.w * 0.3 * a.k} k={Math.max(0.6, a.k)} />
      </svg>
    </div>
  );
};
const Mood: React.FC<{ m: ReturnType<typeof petAt>; t: number; top: number; x: number; k: number }> = ({ m, t, top, x, k }) => {
  const feel = m.act.expression;
  const float = (n: number, draw: (q: number, i: number) => React.ReactNode) => Array.from({ length: n }, (_, i) => {
    const q = (t * 0.45 + i / n) % 1;
    return <g key={i} transform={`translate(${(x + (30 + 26 * i) * k * Math.sin(q * 5 + i * 2)).toFixed(1)} ${(top - 110 * q * k).toFixed(1)}) scale(${(k * (0.6 + 0.6 * q)).toFixed(3)})`} opacity={Math.sin(q * Math.PI)}>{draw(q, i)}</g>;
  });
  if (m.act.action === 'sleep' && m.u > 0.4) return <g fill="#fff" fontFamily="cl-bungee, sans-serif" fontWeight={900} fontSize={34} textAnchor="middle">{float(3, () => <text stroke="#1c1440" strokeWidth={5} paintOrder="stroke">z</text>)}</g>;
  if (feel === 'love') return <>{float(3, () => <path d="M0 14C-30 -8 -18 -32 0 -16C18 -32 30 -8 0 14Z" fill="#ff5d7d" />)}</>;
  if (feel === 'confused' || m.act.action === 'tilt') return <text x={x + 62 * k} y={top + 24 * k} fontFamily="cl-bungee, sans-serif" fontWeight={900} fontSize={74 * k * smoothUp(m.u)} fill="#ffd84a" stroke="#1c1440" strokeWidth={9 * k} paintOrder="stroke" textAnchor="middle">?</text>;
  if ((feel === 'surprised' || m.act.action === 'shock') && m.u < 1.1) return <text x={x + 40 * k} y={top - 8 * k} fontFamily="cl-bungee, sans-serif" fontWeight={900} fontSize={84 * k * smoothUp(m.u)} fill="#ff5d5d" stroke="#fff" strokeWidth={9 * k} paintOrder="stroke" textAnchor="middle">!</text>;
  if (['speak', 'howl', 'roar'].includes(m.act.action) && m.f.open > 0.35) return <g stroke="#fff" strokeWidth={8 * k} strokeLinecap="round" fill="none" opacity={0.9}>{[-28, 0, 28].map((d) => { const r = (d * Math.PI) / 180; const s = m.flip; const cx = x * 1.35; const cy = top * 0.62; return <path key={d} d={`M${cx + s * Math.cos(r) * 74 * k} ${cy + Math.sin(r) * 74 * k}L${cx + s * Math.cos(r) * 112 * k} ${cy + Math.sin(r) * 112 * k}`} />; })}</g>;
  return null;
};
const smoothUp = (u: number) => { const q = clamp(u / 0.16, 0, 1); return q * (1 + 0.25 * Math.sin(q * Math.PI)); };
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

/** Is this shot from far enough off to look past something? Settled per shot: nothing fades in while it lasts. */
function cornersAt(stage: Stage, t: number): number {
  const i = Math.max(0, stage.shots.reduce((last, s, n) => (s.at <= t + 1e-6 ? n : last), 0));
  const far = (n: number): number => {
    const shot = stage.shots[n];
    return cameraAt(stage, shot ? Math.min(shot.at + 0.7, (stage.shots[n + 1]?.at ?? stage.seconds) - 0.02) : t).z < 1.42 ? 1 : 0;
  };
  const enter = stage.shots[i]?.enter ?? 'cut';
  if (!i || enter === 'cut' || enter === 'whip') return far(i);
  return lerp(far(i - 1), far(i), clamp((t - stage.shots[i]!.at) / (enter === 'snap' ? 0.12 : 0.4), 0, 1));
}

export const isStaged = (scene: Scene): boolean => !!placeFor(scene.background.world) || scene.layers.some((l) => l.kind === 'character' || l.kind === 'object' || l.kind === 'animal');
const LIVES_IN_THE_PLACE = new Set<string>(['character', 'object', 'animal', 'svg']);
export const inPlace = (l: Layer): boolean => LIVES_IN_THE_PLACE.has(l.kind);

export const StageView: React.FC<{
  scene: Scene;
  index: number;
  t: number;
  palette: string[];
  /** Whoever the place's colours were first chosen around: the room stays that colour when they leave. */
  lead?: CharacterLayer;
  styleId: string;
  /** Backgrounds that are not places (gradients, patterns, skies). */
  backdrop: React.ReactNode;
  /** Weather and sparkle, over the drawing and under the words. */
  weather: React.ReactNode;
  /** Draws a designer's own SVG layer. */
  other: (layer: Layer, index: number) => React.ReactNode;
}> = ({ scene, index, t, palette, styleId, backdrop, weather, other, lead }) => {
  const style = useVisualStyle();
  const stage = useMemo(() => setStage(scene, style.body), [scene, style.body]);
  const seconds = scene.seconds;
  const bg = scene.background;
  const name = bg.kind === 'world' ? placeFor(bg.world) : undefined;
  const cam = cameraAt(stage, t);
  const lamps = lampsAt(stage, t);
  const colors = bg.colors?.length ? bg.colors : palette;
  const star = lead ?? stage.actors[0]?.layer;
  const how = { t, palette, lead: star ? star.colors?.[0] ?? star.top_color : undefined, colors, time: bg.time, style, keep: undefined, made: bg.made, seed: `s${bg.made?.name ?? bg.world}${colors[0]}`, speed: bg.speed, lamps: lamps ?? 1, decor: bg.decor, taken: stage.taken, mine: stage.mine, bare: (!!bg.front && bg.front !== 'none') || stage.actors.length > 0 || stage.objects.some((o) => o.layer.place === 'ahead' || o.layer.y > stage.feet + 20), outside: (['rain', 'snow'] as const).find((w) => scene.atmosphere?.some((a) => a.kind === w)) };
  const place = name ? drawPlace(name, how) : null;
  let twin: ReturnType<typeof drawPlace> | undefined;
  const mirror = () => (twin ??= drawPlace(name!, { ...how, mine: [], mirrored: true }));
  const hour: Light = place?.light ?? (bg.time ? lightIn('outdoors', bg.time) : DAYLIGHT);
  // Someone turns the light off: colours sink into blue and the bright edges go.
  const gloom = lamps === undefined ? 0 : 1 - lamps;
  const light: Light = gloom > 0.01 ? { from: hour.from, ambient: mix(hour.ambient ?? '#2a2a66', '#1c1f55', gloom), amount: lerp(hour.amount ?? 0, 0.26, gloom), rim: gloom > 0.5 ? '#8ea4ff' : hour.rim } : hour;
  const people = planeAt(cam, 1);
  const past = cornersAt(stage, t);
  const near = (place?.near ?? []).flatMap((p) => (!p.corner || past >= 1 ? [p] : past > 0 ? [{ ...p, node: <g opacity={past}>{p.node}</g> }] : []));
  const desk = front(bg, palette, style, light, t);

  // Who is in front of whom: by where their feet are.
  const items: Array<{ z: number; node: React.ReactNode }> = [];
  /** What somebody types on or waters is behind their hands, and so is the desk it stands on. */
  const working = (who: number): StageObject[] => sorted(stage.actors[who]!.layer).flatMap((act) => {
    const o = act.action === 'type' ? find(stage, act.target, who).obj : jobOf(stage, who, act)?.target;
    if (!o || (act.action !== 'type' && SKILLS[act.action]?.on === undefined)) return [];
    const under = stage.objects.find((q) => q !== o && q.being === undefined && Math.abs(q.layer.x - o.layer.x) < (q.thing.w * q.k) / 2 + 20 && o.layer.y < q.layer.y - 30 && o.layer.y > q.layer.y - q.thing.h * q.k - 30);
    return under ? [under] : [o];
  });
  const zActor = (who: number): number => {
    const a = stage.actors[who]!;
    const y = a.layer.y + (a.layer.h * 800) / 820;
    const host = bearerOf(stage, who);
    if (host >= 0) return zActor(host) + 0.45;
    if (a.layer.perch?.under) return y;
    if (!a.shape.being) return Math.max(y, ...[...working(who)].map((o) => (o.layer.y < 0 || Math.abs(o.layer.y - y) > 60 ? y : o.layer.y + 0.5)));
    if ( Math.abs(y - stage.feet) < 30) return y;
    if (a.layer.place === 'wall') return -4000 + who;
    if (desk && Math.abs(y - (bg.front_y ?? 0)) < 40) return 20500 + who;
    const under = stage.objects.find((q) => q.being !== who && Math.abs(q.layer.x - a.layer.x - a.layer.w / 2) < (q.thing.w * q.k) / 2 + 20 && y < q.layer.y - 30 && y > q.layer.y - q.thing.h * q.k - 30);
    return under ? zOf(under) + 0.6 : y;
  };
  const riding = new Map<StageObject, number>();
  stage.actors.forEach((_, who) => { const on = mountOf(stage, who, t); if (on) riding.set(on, who); });
  const zOf = (o: StageObject): number => {
    const m = markOf(stage, o, t);
    const rider = riding.get(o);
    if (rider !== undefined) return zActor(rider) + (MOUNTS[nameOf(o.layer.thing) ?? '']?.over ? 0.3 : -0.3);
    if (m.pet !== undefined) return petAt(stage, m.pet, t).y + 0.6;
    if (o.being !== undefined) return zActor(o.being);
    const host = hostOf(o, t);
    if (host !== undefined) return zActor(host) + 0.3;
    const carrier = carrierOf(o, t);
    if (carrier) return zOf(carrier) + (o.inside ? -0.25 : 0.5);
    if (o.thing.sits === 'wall') return -5000 + o.index;
    if (desk && Math.abs(m.y - (bg.front_y ?? 0)) < 40) return 20000 + o.index;
    const moving = Math.abs(m.y - o.layer.y) > 4 || Math.abs(m.x - o.layer.x) > 4;
    if (moving && m.y < o.layer.y - 20) return 9000;
    const under = stage.objects.find((q) => q !== o && q.thing.w * q.k > o.thing.w * o.k * 0.9 && Math.abs(q.layer.x - m.x) < (q.thing.w * q.k) / 2 + 20 && m.y < q.layer.y - 30 && m.y > q.layer.y - q.thing.h * q.k - 30);
    if (under) return zOf(under) + 0.5;
    return m.y;
  };
  stage.objects.forEach((o) => {
    if (o.being !== undefined) return; // drawn as itself
    if (o.index >= 900 && markOf(stage, o, t).by !== undefined) return;
    items.push({ z: zOf(o), node: <Loose key={`o${o.index}`} o={o} stage={stage} t={t} style={style} light={light} seconds={seconds} /> });
  });
  stage.actors.forEach((a, who) => {
    const has = heldBy(stage, who, t);
    const since = Math.max(0, t - Math.max(0, a.layer.delay ?? 0));
    const m = momentOf(a.layer, since, seconds);
    const other = has ? heldOff(stage, who, t) : undefined;
    const use = has && !has.layer.acts && !a.shape.being ? holdOf(stage, who, has, t) : undefined;
    const drawIn = (o: StageObject, tag: string, grip: readonly [number, number], angle: number, mirror: boolean) => () => {
      const mk = markOf(stage, o, t);
      if (mk.alpha < 0.02) return null;
      const s = o.k / ((a.layer.h / 820) * a.shape.tall);
      const way = mirror ? -1 : 1;
      const ink = inkOf(style);
      const kit = new Kit({ t, light: { ...light, from: (light.from * m.flip * way) as -1 | 1 }, ink: { ...ink, w: ink.w / Math.max(0.6, s) }, colors: o.layer.colors, on: mk.on, says: o.layer.says, sag: sagging(o.layer, t), seed: o.index, id: `h${index}${who}${tag}`, mirrored: way * m.flip < 0 });
      return <g transform={`rotate(${angle.toFixed(1)}) scale(${(way * s).toFixed(3)} ${s.toFixed(3)}) translate(${-grip[0]} ${-grip[1]})`} opacity={mk.alpha < 0.98 ? mk.alpha : undefined}>{o.thing.draw(kit)}{o.layer.acts ? <Carried o={o} t={t} seconds={seconds} style={style} L={kit.L} flip={way * m.flip} /> : null}</g>;
    };
    const plain = (o: StageObject) => {
      const grip = o.thing.grip ?? ([0, -Math.min(o.thing.h * 0.45, 90)] as const);
      // Somebody is carried with a hand at their side, not over their nose.
      return o.layer.acts ? ([-(o.thing.face?.half ?? o.thing.w * 0.4) * 0.9, grip[1]] as const) : grip;
    };
    const hold = !has ? undefined : use ? drawIn(has, '', use.grip, use.angle, !!use.mirror) : drawIn(has, '', plain(has), tipOf(m.cur.action, m.u), mirrored(has.thing));
    const gone = dustAt(a.layer, t);
    if (gone >= 1) return;
    items.push({ z: zActor(who), node: <div key={`a${who}`} style={gone ? { opacity: 1 - gone } : undefined}><ActorView layer={a.layer} t={t} sceneSeconds={seconds} index={a.index + index * 31} aim={aimOf(stage, who, t)} held={hold} under={use?.under} worn={use?.at} second={other ? drawIn(other, 'b', plain(other), 0, mirrored(other.thing)) : undefined} /></div> });
    // What the work throws up: water, crumbs, notes in the air.
    if (!a.shape.being) doingsOf(stage, who, t, style.ink ?? '#1b1b1b', lineWeight(style)).forEach((d, n) => items.push({ z: zActor(who) + (d.over && !fxBeneath(d.action) ? 0.35 : -0.15), node: <Fx key={`f${who}-${n}`} doing={d} /> }));
  });
  // What happens to somebody or something by itself: it burns, leaks, rings, sees stars.
  const inkNow = { ink: style.ink ?? '#1b1b1b', lw: lineWeight(style), floor: stage.feet };
  stage.objects.forEach((o) => {
    if (o.being !== undefined) return;
    const on = goingOn(o.layer.moves, t, seconds);
    if (!on.length) return;
    const mk = markOf(stage, o, t);
    const up = o.thing.sits === 'float' ? 0.5 : 0;
    on.forEach((q) => items.push({ z: q.what === 'explode' ? 9500 : zOf(o) + 0.2, node: <Happen key={`e${o.index}${q.what}`} it={{ ...q, ...inkNow, x: mk.x, y: mk.y + up * o.thing.h * mk.k, w: o.thing.w * mk.k, h: o.thing.h * mk.k, k: stage.scale, seed: o.index }} /> }));
  });
  stage.actors.forEach((a, who) => goingOn(a.layer.fx, t, seconds).forEach((q) => {
    const self = stage.objects.find((o) => o.being === who);
    const k = a.layer.h / 820;
    const z = q.what === 'explode' ? 9500 : zActor(who) + 0.36;
    if (self) {
      const mk = markOf(stage, self, t);
      items.push({ z, node: <Happen key={`e${who}a${q.what}`} it={{ ...q, ...inkNow, x: mk.x, y: mk.y, w: self.thing.w * mk.k, h: self.thing.h * mk.k, k, seed: who }} /> });
      return;
    }
    const face = faceOf(stage, who, t);
    const unit = k * a.shape.tall;
    const box = OVERHEAD.has(q.what) ? { y: face[1] + 96 * unit, w: 178 * unit, h: 226 * unit, head: true } : { y: stage.feet, w: 300 * unit, h: Math.max(200, stage.feet - face[1] + 110 * unit) };
    items.push({ z, node: <Happen key={`e${who}a${q.what}`} it={{ ...q, ...inkNow, x: face[0], k, seed: who, ...box }} /> });
  }));
  stage.actors.forEach((a, who) => {
    const at = bedOf(stage, who, t);
    if (at) items.push({ z: a.layer.y + (a.layer.h * 800) / 820 + 0.2, node: <Blanket key={`q${who}`} bed={at.bed} flat={at.flat} stage={stage} t={t} style={style} light={light} /> });
  });
  stage.animals.forEach((a, i) => {
    const m = petAt(stage, i, t);
    const box = a.inside ? stage.objects.find((o) => o.id === a.inside) : undefined;
    const settled = box && Math.abs(markOf(stage, box, t).x - m.x) < 50 && m.up < 5;
    const holder = m.by !== undefined ? stage.actors[m.by] : undefined;
    const under = stage.objects.find((o) => o.id !== a.inside && Math.abs(o.layer.x - m.x) < (o.thing.w * o.k) / 2 + 20 && m.y < o.layer.y - 24 && m.y > o.layer.y - o.thing.h * o.k - 40);
    // Flat out on the mat: in front of whoever stands beside it, not behind their legs.
    const mat = stage.objects.find((o) => o.thing.sits !== 'wall' && o.thing.h * o.k < 80 && o.thing.w * o.k > 200 && Math.abs(o.layer.x - m.x) < (o.thing.w * o.k) / 2 && Math.abs(o.layer.y - m.y) < 40);
    const z = settled ? zOf(box) - 0.2 : mat && !holder ? Math.max(zOf(mat), stage.feet) + 0.6 : holder ? holder.layer.y + (holder.layer.h * 800) / 820 + 0.1 : under ? zOf(under) + 0.3 : m.up > 60 && m.up < 900 ? 9000 : m.y + 0.4;
    goingOn(a.layer.fx, t, seconds).forEach((q) => items.push({ z: z + 0.2, node: <Happen key={`e${a.index}b${q.what}`} it={{ ...q, ...inkNow, ...beastBox(stage, i, t, OVERHEAD.has(q.what)), k: stage.scale, seed: a.index }} /> }));
    items.push({ z, node: <Creature key={`b${a.index}`} a={a} m={m} t={t} style={style} light={light} seed={a.index + index * 31} seconds={seconds} shadow={!settled && !holder} /> });
  });
  scene.layers.forEach((l, i) => {
    if (l.kind === 'svg') items.push({ z: l.y + l.h, node: <React.Fragment key={`s${i}`}>{other(l, i)}</React.Fragment> });
  });
  items.sort((a, b) => a.z - b.z);
  const behind = items.filter((i) => i.z < 15000);
  const onDesk = items.filter((i) => i.z >= 15000);
  const world: React.CSSProperties = { position: 'absolute', left: 0, top: 0, width: 1080, height: 1920, transformOrigin: '0 0', transform: `translate(${people.x.toFixed(2)}px, ${people.y.toFixed(2)}px) scale(${people.z.toFixed(4)})` };
  const far = planeAt(cam, 0.3);
  const finish = useFinish();
  const marks = marksAt(style, finish);
  /** Everyone and everything in turn, told apart for the light: whoever is in front throws a shadow. */
  const each = (all: typeof items, from: number) => all.map((i, n) => (finish ? <div key={`i${n}`} data-item={from + n}>{i.node}</div> : i.node));
  const night = (bg.time ?? '') === 'night' || (name && !bg.time && light.ambient && light.rim);

  return (
    <LightContext.Provider value={light}>
      <AbsoluteFill style={{ overflow: 'hidden' }}>
        <Lit light={light} night={!!night}>
          <AbsoluteFill style={{ overflow: 'hidden', transform: cam.roll ? `rotate(${cam.roll.toFixed(2)}deg) scale(1.09)` : undefined }}>
          <Drawn style={marks} t={t} part="place" soft={finish?.soft}>
            {place ? <Planes planes={place.planes} cam={cam} again={stage.roams ? () => mirror().planes : undefined} /> : <AbsoluteFill className={styleId} style={{ transformOrigin: '0 0', transform: `translate(${far.x.toFixed(2)}px, ${far.y.toFixed(2)}px) scale(${far.z.toFixed(4)})` }}>{backdrop}</AbsoluteFill>}
          </Drawn>
          {/* The closer the shot, the more the place falls back behind the people. */}
          {place && cam.z > 1.25 ? <AbsoluteFill style={{ background: style.colours && style.colours !== 'natural' && style.palette?.[0] ? style.palette[0] : light.ambient && light.amount ? mix('#1c1a3a', light.ambient, 0.3) : '#fff8ec', opacity: clamp((cam.z - 1.25) * 0.13, 0, 0.3) }} /> : null}
          <Drawn style={marks} t={t} part="piece">
            <div style={world}>{each(behind, 0)}</div>
            {desk ? <Planes planes={[desk]} cam={cam} /> : null}
            {onDesk.length ? <div style={world}>{each(onDesk, behind.length + 2)}</div> : null}
            {near.length ? <Planes planes={near} cam={cam} again={stage.roams ? () => mirror().near : undefined} /> : null}
          </Drawn>
          </AbsoluteFill>
        </Lit>
        {night ? <AbsoluteFill style={{ background: 'radial-gradient(ellipse 80% 60% at 50% 52%, rgba(12,8,44,0) 30%, rgba(12,8,44,0.42) 100%)' }} /> : null}
        {gloom > 0.01 ? <AbsoluteFill style={{ background: `radial-gradient(ellipse 90% 70% at 60% 45%, rgba(14,14,58,${(0.34 * gloom).toFixed(3)}) 0%, rgba(8,8,40,${(0.74 * gloom).toFixed(3)}) 100%)` }} /> : null}
        <Medium style={marks} />
        {weather}
        {scene.tint ? <AbsoluteFill style={{ background: scene.tint, mixBlendMode: 'soft-light' }} /> : null}
      </AbsoluteFill>
    </LightContext.Provider>
  );
};
export type { ObjectLayer };

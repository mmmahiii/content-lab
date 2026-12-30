/**
 * A drawn person who acts. Built from bones each frame: tapered limbs that bend, hands with
 * fingers, a face that turns, looks and feels, clothes with shape and shadow, hair that trails,
 * all lit by the place they stand in. The designer only says who they are and what they do.
 */
import React, { useMemo } from 'react';
import { combine, enter, exit, lifecycle, toStyle } from '../motion';
import type { CharacterLayer } from '../schema';
import { useFinish } from '../light/Lit';
import { PLAIN_EYES } from './PlainEye';
import { BODIES, lineWeight, useVisualStyle } from '../Style';
import { aliveBounds, aliveOf } from './alive';
import { BeingBody } from './Being';
import { bonesOf, frameAt, palmOf, type Aim, type Bones, type Shape } from './acting';
import { Cape, costume, COSTUMES, headgear, HEADGEAR, LONG_SLEEVED, TO_THE_FLOOR, wholeSuit } from './Costumes';
import { beardShape, hairBack, hairFront } from './Hair';
import { Hand } from './Hand';
import type { Frame } from './poses';
import { angleOf, clamp, lerp, limbLine, lit, lum, mix, pathOf, shade, smooth, tintUp, tube, turn, useLight, type Light, type Pt } from './rig';

/** A stable number 0..1 from what someone looks like, for the small things nobody specifies. */
function quirk(layer: CharacterLayer, salt: number): number {
  const key = `${layer.hair}${layer.skin}${layer.hair_color}${salt}`;
  let h = 7;
  for (let i = 0; i < key.length; i++) h = (h * 31 + key.charCodeAt(i)) >>> 0;
  return (h % 997) / 997;
}

export function shapeOf(layer: CharacterLayer, body: string | undefined): Shape {
  const alive = aliveOf(layer);
  if (alive) return { head: alive.being.face.size / 160, girth: 1, shoulder: 1, belly: 0, tall: alive.tall, being: alive.being };
  const b = BODIES[body ?? 'natural'] ?? BODIES.natural!;
  const broad = layer.build === 'broad';
  const slim = layer.build === 'slim';
  const mighty = layer.build === 'mighty'; // all chest and arms, and a small head on top
  const kid = layer.age === 'kid';
  return {
    head: b.head * (kid ? 1.22 : mighty ? 0.8 : 1),
    girth: (0.3 + 0.7 * b.girth) * (mighty ? 1.55 : broad ? 1.2 : slim ? 0.84 : 1),
    shoulder: (0.55 + 0.45 * b.girth) * (mighty ? 1.5 : broad ? 1.16 : slim ? 0.9 : 1) * (kid ? 0.9 : 1),
    belly: broad ? 0.5 : 0,
    tall: (kid ? 0.72 : 1) * (b.tall ?? 1),
  };
}

export interface Inks {
  /** Outline colour for a part of this colour, and its weight. */
  edge: (fill: string) => string;
  w: number;
}

/** What people can wear, for the art director's list. */
export const OUTFITS = ['tee', 'hoodie', 'sweater', 'dress', 'skirt', 'suit', 'apron', 'jacket', 'coat', 'lab-coat', 'chef', 'stripes', 'shorts', 'tank', 'crop', 'pyjamas', 'overalls', 'shirt', ...COSTUMES];
export const ACCESSORIES = ['none', 'glasses', 'sunglasses', 'headphones', 'scarf', 'earrings', 'backpack', 'medal', 'crown', 'chef-hat', 'party-hat', 'cape', ...HEADGEAR];
const LONG = new Set(['hoodie', 'suit', 'jacket', 'shirt', 'sweater', 'coat', 'chef', 'lab-coat', 'stripes', 'pyjamas', ...LONG_SLEEVED]);

export const ActorView: React.FC<{
  layer: CharacterLayer;
  t: number;
  sceneSeconds: number;
  index: number;
  aim?: Aim;
  /** What the front hand holds, drawn at the palm and upright. */
  held?: (angle: number) => React.ReactNode;
  /** Drawn behind both hands: at the front palm, or worn at a point of the body at rest. */
  under?: boolean;
  worn?: Pt;
  /** In the other hand. */
  second?: (angle: number) => React.ReactNode;
}> = ({ layer, t, sceneSeconds, index, aim, held, under, worn, second }) => {
  const drawn = useVisualStyle();
  const moulded = useFinish()?.moulded; // no outlines, but a face still has its brows and mouth
  const light = useLight();
  const life = lifecycle(t, sceneSeconds, layer);
  const lw = lineWeight(drawn);
  if (!life.visible) return null;
  const since = Math.max(0, life.since);
  const look = combine(enter(layer.effect ?? 'none', life.p, 0, index), exit(layer.exit, life.exitP));
  const m = shapeOf(layer, drawn.body);
  const f = frameAt(layer, since, sceneSeconds, index, aim, !!held);
  const b = bonesOf(f, m);
  const old = frameAt(layer, Math.max(0, since - 0.1), sceneSeconds, index, aim, !!held);
  const oldHead = bonesOf(old, m).head;
  const flip = f.moment.flip;
  // Loose ends trail behind whatever the head just did.
  const sway = clamp(((oldHead[0] - b.head[0]) + (old.moment.moved - f.moment.moved) * flip * 0.5) * 1.1, -34, 34) + 2.5 * Math.sin(since * 1.4 + index);

  const L: Light = { ...light, from: (light.from * flip) as -1 | 1 };
  const ink = (drawn.pen ? drawn.ink : layer.line_color ?? drawn.ink) ?? '#1b1b1b';
  const inks: Inks = {
    edge: (fill) => (lw >= 1.4 ? ink : mix(shade(fill, 0.34), ink, 0.55)),
    w: lw === 0 ? 0 : 1.2 + 3.1 * lw,
  };
  const scale = layer.h / 820;
  const bounce = f.squash;

  return (
    <div style={{ position: 'absolute', left: layer.x + f.moment.moved, top: layer.y - f.moment.up, width: layer.w, height: layer.h, ...toStyle(look) }}>
      <svg width={layer.w} height={layer.h} viewBox={`${-layer.w / 2 / scale} 0 ${layer.w / scale} 820`} style={{ overflow: 'visible' }}>
        {layer.shadow !== false && !f.tucked && f.moment.posture !== 'ride' && <GroundShadow f={f} b={m.being && m.being.limbs !== 'all' ? { ...b, aL: [b.pelvis[0] - m.being.w * 0.42, 0], aR: [b.pelvis[0] + m.being.w * 0.42, 0] } : b} light={light} flip={flip} tall={m.tall} />}
        <Trails f={f} since={since} flip={flip} />
        <g transform={`translate(0 800) scale(${flip * m.tall * (1 - bounce * 0.7) * turnOf(f.twirl)} ${m.tall * (1 + bounce)}) translate(0 ${-800 - f.air}) rotate(${f.spin} 0 520)`}>
          {m.being ? <BeingBody layer={layer} being={m.being} f={f} b={b} m={m} L={L} inks={inks} index={index} held={held} since={since} style={drawn} flip={flip} /> : <Body layer={layer} f={f} b={b} m={m} L={L} inks={inks} sway={sway} index={index} held={held} under={under} worn={worn} second={second} face={drawn.face} fw={clamp(lw || (moulded ? 1.1 : 0.7), 0.7, 1.3)} since={since} />}
        </g>
        <Marks layer={layer} f={f} b={m.being ? { ...b, head: [b.head[0], Math.min(b.head[1], aliveBounds(f, m.being)[1] + 96)] } : b} since={since} flip={flip} tall={m.tall} />
      </svg>
    </div>
  );
};

/** How wide somebody looks part way round a turn: never quite a line. */
const turnOf = (deg: number) => {
  if (Math.abs(deg) < 0.5) return 1;
  const c = Math.cos((deg * Math.PI) / 180);
  return Math.sign(c || 1) * Math.max(0.42, Math.abs(c));
};

const GroundShadow: React.FC<{ f: Frame; b: Bones; light: Light; flip: number; tall: number }> = ({ f, b, light, flip, tall }) => {
  const mid = ((b.aL[0] + b.aR[0]) / 2) * flip * tall;
  const w = (92 + Math.abs(b.aL[0] - b.aR[0]) * 0.42) * tall;
  const k = clamp(1 - f.air / 320, 0.35, 1);
  return (
    <g>
      <ellipse cx={mid - light.from * 26 * k} cy={802} rx={w * 1.35 * k} ry={17 * k} fill="#0b0620" opacity={0.13} />
      <ellipse cx={mid - light.from * 8 * k} cy={801} rx={w * k} ry={11 * k} fill="#0b0620" opacity={0.26} />
    </g>
  );
};

/** Dust and speed lines for the fast moves. */
const Trails: React.FC<{ f: Frame & { moment: { cur: { action: string }; u: number; walking: boolean } }; since: number; flip: number }> = ({ f, flip }) => {
  const a = f.moment.cur.action;
  const u = f.moment.u;
  if (a === 'run' && f.moment.walking) {
    return (
      <g>
        {[0, 1, 2].map((i) => {
          const k = (u * 2.6 + i / 3) % 1;
          return <circle key={i} cx={-flip * (60 + 150 * k)} cy={792 - 26 * k} r={10 + 22 * k} fill="#fff" opacity={0.42 * (1 - k)} />;
        })}
        {[0, 1, 2].map((i) => <path key={`l${i}`} d={`M${-flip * (130 + i * 26)} ${330 + i * 130} h${-flip * (110 + 40 * Math.sin(u * 20 + i))}`} stroke="#fff" strokeWidth={7} strokeLinecap="round" opacity={0.5} />)}
      </g>
    );
  }
  if (a === 'jump' || a === 'cheer') {
    const p = a === 'jump' ? ((u % 1.05) / 1.05 - 0.82) / 0.3 : -1;
    const k = p < 0 && u > 1 ? p + 1.05 / 0.3 - 0.1 : p;
    if (k > 0 && k < 1) return <g>{[-1, 1].map((d) => <ellipse key={d} cx={d * (60 + 90 * k)} cy={792 - 10 * k} rx={14 + 22 * k} ry={9 + 9 * k} fill="#fff" opacity={0.5 * (1 - k)} />)}</g>;
  }
  return null;
};

/** The little drawn signs of a feeling cartoonists put round a head. */
const Marks: React.FC<{ layer: CharacterLayer; f: Frame & { moment: { cur: { action: string; expression?: string }; u: number } }; b: Bones; since: number; flip: number; tall: number }> = ({ layer, f, b, since, flip, tall }) => {
  const { cur, u } = f.moment;
  const feel = cur.expression ?? layer.expression;
  const x = b.head[0] * flip * tall;
  const y = 800 + (b.head[1] - f.air - 800) * tall;
  const out: React.ReactNode[] = [];
  if ((cur.action === 'shock' || (feel === 'surprised' && cur.action !== 'talk')) && u < 0.55) {
    const k = smooth(u / 0.18);
    const o = 1 - smooth((u - 0.3) / 0.25);
    out.push(
      <g key="shock" stroke="#fff" strokeWidth={9} strokeLinecap="round" opacity={o}>
        {[-62, -36, -12, 12, 36, 62].map((a) => {
          const r = ((a - 90) * Math.PI) / 180;
          return <path key={a} d={`M${x + Math.cos(r) * (128 + 24 * k)} ${y + Math.sin(r) * (128 + 24 * k)} L${x + Math.cos(r) * (140 + 62 * k)} ${y + Math.sin(r) * (140 + 62 * k)}`} />;
        })}
      </g>,
    );
  }
  if (cur.action === 'snap' && u > 0.46 && u < 0.9) {
    const k = smooth((u - 0.46) / 0.2);
    const [px, py] = [b.pR[0] * flip * tall, 800 + (b.pR[1] - f.air - 800) * tall];
    out.push(
      <g key="snap" stroke="#ffe27a" strokeWidth={10} strokeLinecap="round" opacity={1 - smooth((u - 0.66) / 0.24)}>
        {[-150, -110, -70, -30, 10].map((a) => {
          const r = (a * Math.PI) / 180;
          return <path key={a} d={`M${px + Math.cos(r) * (44 + 34 * k)} ${py - 18 + Math.sin(r) * (44 + 34 * k)} L${px + Math.cos(r) * (58 + 78 * k)} ${py - 18 + Math.sin(r) * (58 + 78 * k)}`} />;
        })}
      </g>,
    );
  }
  if (f.zzz) {
    out.push(
      <g key="z" fill="#fff" fontFamily="cl-bungee, sans-serif" fontWeight={900}>
        {[0, 1, 2].map((i) => {
          const k = (since * 0.42 + i / 3) % 1;
          return <text key={i} x={x + flip * (70 + 60 * k) + 10 * Math.sin(k * 8)} y={y - 60 - 150 * k} fontSize={30 + 34 * k} opacity={Math.sin(k * Math.PI)} textAnchor="middle">z</text>;
        })}
      </g>,
    );
  }
  if (feel === 'love') {
    out.push(
      <g key="love">
        {[0, 1, 2].map((i) => {
          const k = (since * 0.5 + i / 3) % 1;
          const s = 0.55 + 0.4 * Math.sin(i * 2.4 + 1);
          return <path key={i} d="M0 14 C-26 -6 -20 -28 -4 -24 Q0 -22 0 -16 Q0 -22 4 -24 C20 -28 26 -6 0 14Z" fill="#ff5d7a" opacity={Math.sin(k * Math.PI)} transform={`translate(${x + (i - 1) * 74 + 10 * Math.sin(k * 7 + i)} ${y - 84 - 130 * k}) scale(${s + 0.4})`} />;
        })}
      </g>,
    );
  }
  if (feel === 'confused' || cur.action === 'scratch-head') {
    const k = smooth(u / 0.3);
    out.push(
      <text key="q" x={x + flip * 108} y={y - 96} fontSize={92 * k} fontFamily="cl-bungee, sans-serif" fontWeight={900} fill="#ffd84a" stroke="#1b1b1b" strokeWidth={7} paintOrder="stroke" textAnchor="middle" transform={`rotate(${10 + 7 * Math.sin(since * 3)} ${x + flip * 108} ${y - 110})`}>
        ?
      </text>,
    );
  }
  if (feel === 'angry') {
    out.push(
      <g key="mad" transform={`translate(${x - flip * 74} ${y - 74}) scale(${1 + 0.14 * Math.sin(since * 11)})`} stroke="#ff4d3d" strokeWidth={8} strokeLinecap="round" fill="none">
        <path d="M-18 -7 Q-6 -6 -7 -18 M18 -7 Q6 -6 7 -18 M-18 7 Q-6 6 -7 18 M18 7 Q6 6 7 18" />
      </g>,
    );
  }
  if (f.sweat || feel === 'worried' || feel === 'embarrassed') {
    const k = (since * 0.8) % 1;
    out.push(<path key="sweat" d="M0 -16 C10 0 12 8 0 12 C-12 8 -10 0 0 -16Z" fill="#8fd8ff" stroke="#fff" strokeWidth={2} opacity={1 - k * k} transform={`translate(${x - flip * (82 + 10 * k)} ${y - 56 + 74 * k}) scale(1.15)`} />);
  }
  if (feel === 'excited') {
    out.push(
      <g key="spark" fill="#ffe27a">
        {[0, 1, 2, 3].map((i) => {
          const k = (since * 1.3 + i * 0.27) % 1;
          const a = [-150, -118, -62, -30][i]! * (Math.PI / 180);
          const r = 140 + 26 * k;
          return <path key={i} d="M0 -18 L4 -4 L18 0 L4 4 L0 18 L-4 4 L-18 0 L-4 -4Z" opacity={Math.sin(k * Math.PI)} transform={`translate(${x + Math.cos(a) * r} ${y + Math.sin(a) * r}) scale(${0.7 + 0.5 * k})`} />;
        })}
      </g>,
    );
  }
  return out.length ? <g>{out}</g> : null;
};

const Body: React.FC<{ layer: CharacterLayer; f: Frame; b: Bones; m: Shape; L: Light; inks: Inks; sway: number; index: number; held?: (angle: number) => React.ReactNode; under?: boolean; worn?: Pt; second?: (angle: number) => React.ReactNode; face?: string; fw: number; since: number }> = ({ layer, f, b, m, L, inks, sway, index, held, under, worn, second, face, fw, since }) => {
  const c = useMemo(() => {
    const at = (v: string) => lit(v, L);
    const whole = wholeSuit(layer.outfit, layer.top_color ?? '#3d5afe');
    const bottom = (whole && layer.tights) || (whole ?? layer.bottom_color ?? '#263238');
    return {
      skin: at(layer.skin ?? '#f1c27d'),
      hair: at(layer.age === 'old' && !layer.hair_color ? '#dcdcdc' : layer.hair_color ?? '#2b1d14'),
      top: at(whole ?? layer.top_color ?? '#3d5afe'),
      bottom: at(bottom),
      accent: at(layer.accent ?? '#ffd43b'),
      white: at('#ffffff'),
      shoe: at(layer.outfit === 'spacesuit' || layer.outfit === 'armour' ? shade(whole!, 0.12) : layer.shoe_color ?? (layer.outfit === 'superhero' ? layer.accent ?? '#ffd43b' : lum(bottom) < 0.28 && layer.outfit !== 'ninja' ? '#f1efe9' : '#2d2a35')),
    };
  }, [layer.skin, layer.hair_color, layer.top_color, layer.bottom_color, layer.accent, layer.shoe_color, layer.age, layer.outfit, L.ambient, L.amount]);
  const outfit = layer.outfit ?? 'tee';
  const g = m.girth;
  const puffy = outfit === 'spacesuit' ? 1.24 : outfit === 'robe' ? 1.2 : 1;
  const isSkirt = outfit === 'dress' || outfit === 'skirt' || outfit === 'gown';
  const shorts = outfit === 'shorts' || outfit === 'football-kit' || (layer.age === 'kid' && !wholeSuit(outfit, '') && outfit !== 'robe');
  const long = LONG.has(outfit);
  const coat = outfit === 'coat' || outfit === 'lab-coat';

  const limb = (key: string, line: ReturnType<typeof limbLine>, w0: number, w1: number, fill: string, from = 0, to = 1, inward = 0) => {
    const q = tube(line, w0, w1, L.from, from, to, inward);
    return (
      <g key={key}>
        {inks.w > 0 ? <path data-ink d={inward ? q.edge : q.body} fill="none" stroke={inks.edge(fill)} strokeWidth={inks.w * 2} strokeLinejoin="round" strokeLinecap="round" /> : inward ? <path d={q.edge} fill="none" stroke={shade(fill, 0.3)} strokeWidth={5} opacity={0.35} /> : null}
        <path d={q.body} fill={fill} />
        <path data-shade d={q.dark} fill={shade(fill)} opacity={0.75} />
        {L.rim ? <path data-shade d={q.rim} fill={L.rim} opacity={0.75} /> : null}
      </g>
    );
  };

  const leg = (hip: Pt, knee: Pt, ankle: Pt, a: number, key: string, far: boolean) => {
    const line = limbLine(hip, knee, ankle, 0.36);
    const cloth = far ? shade(c.bottom, 0.1) : c.bottom;
    const bare = far ? shade(c.skin, 0.1) : c.skin;
    const shoeAngle = a + clamp(angleOf(knee, ankle) - 90, -24, 24) * 0.25;
    return (
      <g key={key}>
        {isSkirt || shorts ? limb('skin', line, 48 * g, 30 * g, bare) : null}
        {isSkirt ? null : limb('cloth', line, 62 * g * (puffy > 1.2 ? 1.12 : 1), (shorts ? 64 : outfit === 'suit' ? 40 : 38) * g * puffy ** 1.5, cloth, 0, shorts ? 0.46 : 0.97)}
        <Shoe at={ankle} angle={shoeAngle} fill={c.shoe} inks={inks} far={far} sole={mix(c.shoe, lum(c.shoe) > 0.5 ? '#6d6a78' : '#ffffff', 0.55)} />
      </g>
    );
  };

  const arm = (s: Pt, e: Pt, p: Pt, wrist: number, firm: Pt, kind: Frame['handL'], key: string, front: boolean, holds?: (angle: number) => React.ReactNode) => {
    const line = limbLine(s, e, p, 0.4);
    const cloth = front ? c.top : shade(c.top, 0.1);
    const jacket = outfit === 'suit' || coat ? cloth : cloth;
    const sleeve = long || outfit === 'dress' ? 0.9 : 0;
    const dir = angleOf(e, p);
    const wristAt: Pt = [p[0] - Math.cos((dir * Math.PI) / 180) * 21, p[1] - Math.sin((dir * Math.PI) / 180) * 21];
    const loose = dir - 90 + wrist;
    // Turn the short way round to the angle the fingers are held at.
    const handAngle = loose + ((((firm[0] - loose) % 360) + 540) % 360 - 180) * firm[1];
    const raised = p[1] < s[1] - 20;
    const inward = front ? (key === 'r' ? -1 : 1) : 0;
    // The palm, where a held thing sits.
    const palm = turn([wristAt[0], wristAt[1] + 20], wristAt, handAngle);
    const glove = key === 'r' && layer.glove ? lit(layer.glove, L) : undefined;
    const palmed = glove ?? (layer.gloves ? lit(layer.gloves, L) : c.skin);
    const hand = <Hand at={wristAt} angle={handAngle} kind={kind} mirror={key === 'l' && raised} skin={palmed} dark={shade(palmed)} line={inks.edge(palmed)} lw={inks.w} up={180 - handAngle} size={(0.9 + 0.14 * g) * (glove ? 1.16 : 1)} />;
    return (
      <g key={key}>
        {limb('skin', line, 38 * g, 27 * g, c.skin, 0, 0.92, inward)}
        {sleeve ? limb('sleeve', line, 47 * g * puffy, (coat || outfit === 'suit' ? 40 : 36) * g * puffy ** (outfit === 'robe' ? 3 : 1.4), jacket, 0, sleeve, inward) : outfit === 'tank' || outfit === 'apron' && !layer.top_color ? null : limb('tee', line, 48 * g, 44 * g, cloth, 0, 0.3, inward)}
        {sleeve && (outfit === 'hoodie' || outfit === 'sweater') ? limb('cuff', line, 42 * g, 38 * g, shade(cloth, 0.14), 0.85, 0.92) : null}
        {sleeve && outfit === 'suit' ? limb('cuff', line, 34 * g, 32 * g, c.white, 0.89, 0.93) : null}
        {glove ? limb('glove', line, 46 * g * Math.min(puffy, 1.15), 40 * g * Math.min(puffy, 1.15), glove, 0.6, 0.94, inward) : null}
        {glove ? limb('band', line, 52 * g * Math.min(puffy, 1.15), 50 * g * Math.min(puffy, 1.15), shade(glove, 0.18), 0.56, 0.66) : null}
        {holds ? (
          <g>
            <g transform={`translate(${palm[0].toFixed(1)} ${palm[1].toFixed(1)})`}>{holds(handAngle)}</g>
            {hand}
          </g>
        ) : (
          hand
        )}
      </g>
    );
  };

  const armL = arm(b.sL, b.eL, b.pL, f.wL, [f.oL, f.kL], f.handL, 'l', !!f.front, second);
  const low = held && (under || worn);
  const armR = arm(b.sR, b.eR, b.pR, f.wR, [f.oR, f.kR], f.handR, 'r', true, low ? undefined : held);
  const palm = worn ? ([b.chest[0] + worn[0], b.chest[1] + worn[1] - 345] as Pt) : palmOf(b, f).at;
  const head = <Head layer={layer} f={f} b={b} m={m} L={L} c={c} inks={inks} sway={sway} index={index} face={face} fw={fw} since={since} />;
  return (
    <g>
      <BackHair layer={layer} b={b} m={m} f={f} color={c.hair} inks={inks} sway={sway} />
      {layer.accessory === 'backpack' ? <Backpack b={b} fill={c.accent} inks={inks} /> : null}
      {(outfit === 'superhero' && layer.cape !== false) || layer.accessory === 'cape' ? <Cape l={b.sL} r={b.sR} sway={sway} fill={c.accent} edge={inks.edge(c.accent)} w={inks.w} t={since} /> : null}
      {f.seat ? <Stool b={b} fill={c.accent} inks={inks} /> : null}
      {f.front ? null : armL}
      {f.tucked ? null : leg(b.hipL, b.kL, b.aL, f.aL, 'll', true)}
      {f.tucked ? null : leg(b.hipR, b.kR, b.aR, f.aR, 'lr', false)}
      <Torso cut={!!f.tucked} layer={layer} outfit={outfit} b={b} m={m} L={L} c={c} inks={inks} index={index} />
      {layer.wrap ? <Wrap b={b} g={g} fill={lit(layer.wrap, L)} inks={inks} /> : null}
      {head}
      {low ? <g transform={`translate(${palm[0].toFixed(1)} ${palm[1].toFixed(1)})`}>{held(0)}</g> : null}
      {f.front && !layer.wrap ? armL : null}
      {layer.wrap && !held ? null : armR}
    </g>
  );
};

export const Shoe: React.FC<{ at: Pt; angle: number; fill: string; sole: string; inks: Inks; far: boolean }> = ({ at, angle, fill, sole, inks, far }) => {
  const body = far ? shade(fill, 0.12) : fill;
  return (
    <g transform={`translate(${at[0].toFixed(1)} ${at[1].toFixed(1)}) rotate(${angle.toFixed(1)}) scale(${far ? 0.94 : 1})`}>
      <path d="M-21 -13 C-25 2 -26 10 -23 23 L50 23 C54 11 42 2 30 -1 C20 -4 17 -9 16 -14 Q-2 -20 -21 -13Z" fill={body} stroke={inks.edge(body)} strokeWidth={inks.w * 1.3} strokeLinejoin="round" />
      <path d="M-24 15 H51 Q53 24 46 25 H-19 Q-25 24 -24 15Z" fill={sole} stroke={inks.edge(body)} strokeWidth={inks.w * 0.8} />
      <path d="M12 -4 l12 5 M8 3 l11 5" stroke={sole} strokeWidth={3.4} strokeLinecap="round" />
    </g>
  );
};

/** A duvet or a towel pulled round somebody: thick strokes along the bones, so it goes with them
 *  whether they stand, sit or lie. */
const Wrap: React.FC<{ b: Bones; g: number; fill: string; inks: Inks }> = ({ b, g, fill, inks }) => {
  const mid = (p: Pt, q: Pt): Pt => [(p[0] + q[0]) / 2, (p[1] + q[1]) / 2];
  const chest = mid(b.sL, b.sR);
  const shin = (k: Pt, a: Pt): Pt => [lerp(k[0], a[0], 0.62), lerp(k[1], a[1], 0.62)];
  const low = mid(chest, b.pelvis);
  const parts: Array<[Pt[], number]> = [
    [[[b.sL[0], b.sL[1] + 34], [b.sR[0], b.sR[1] + 34]], 112],
    [[mid(chest, low), low, b.pelvis], 226],
    [[b.pelvis, b.kL, shin(b.kL, b.aL)], 184],
    [[b.pelvis, b.kR, shin(b.kR, b.aR)], 184],
  ];
  const d = (pts: Pt[]) => `M${pts.map((p) => `${p[0].toFixed(1)} ${p[1].toFixed(1)}`).join('L')}`;
  const round = { fill: 'none', strokeLinejoin: 'round' as const, strokeLinecap: 'round' as const };
  const crease = shade(fill, 0.14);
  const knee = mid(b.kL, b.kR);
  const foot = mid(shin(b.kL, b.aL), shin(b.kR, b.aR));
  return (
    <g>
      {parts.map(([p, w], i) => <path key={`e${i}`} data-ink d={d(p)} stroke={inks.w > 0 ? inks.edge(fill) : crease} strokeWidth={w * g + Math.max(6, inks.w * 2.4)} {...round} />)}
      {parts.map(([p, w], i) => <path key={i} d={d(p)} stroke={fill} strokeWidth={w * g} {...round} />)}
      <path d={`M${b.sL[0] - 20} ${b.sL[1] + 30}Q${chest[0]} ${chest[1] + 96} ${b.sR[0] + 20} ${b.sR[1] + 30}`} stroke={tintUp(fill, 0.45)} strokeWidth={30} {...round} />
      <path d={`M${chest[0] + 8} ${chest[1] + 84}Q${b.pelvis[0] + 34} ${b.pelvis[1]} ${knee[0] + 6} ${knee[1]}T${foot[0] + 10} ${foot[1]}`} stroke={crease} strokeWidth={8} {...round} />
      <path d={`M${chest[0] - 62} ${chest[1] + 120}Q${b.pelvis[0] - 40} ${b.pelvis[1] - 10} ${b.pelvis[0] - 64} ${b.pelvis[1] + 34}M${chest[0] + 72} ${chest[1] + 130}Q${b.pelvis[0] + 56} ${b.pelvis[1] + 20} ${b.pelvis[0] + 78} ${b.pelvis[1] + 50}`} stroke={crease} strokeWidth={6} {...round} />
    </g>
  );
};

const Stool: React.FC<{ b: Bones; fill: string; inks: Inks }> = ({ b, fill, inks }) => {
  const x = b.pelvis[0] + 4;
  const y = b.pelvis[1] + 34;
  const wood = '#9a6a43';
  return (
    <g stroke={inks.edge(wood)} strokeWidth={inks.w * 1.2} strokeLinejoin="round">
      <path d={`M${x - 58} ${y + 10} L${x - 74} 800 h16 L${x - 38} ${y + 10}Z M${x + 58} ${y + 10} L${x + 74} 800 h-16 L${x + 38} ${y + 10}Z`} fill={wood} />
      <path d={`M${x - 62} ${(y + 800) / 2} h124 v12 h-124Z`} fill={shade(wood, 0.1)} />
      <rect x={x - 80} y={y - 14} width={160} height={30} rx={14} fill={shade(fill, 0.06)} />
    </g>
  );
};

const Backpack: React.FC<{ b: Bones; fill: string; inks: Inks }> = ({ b, fill, inks }) => (
  <path
    d={`M${b.chest[0] - 60} ${b.chest[1] - 14} C${b.chest[0] - 130} ${b.chest[1] - 24} ${b.chest[0] - 130} ${b.chest[1] + 150} ${b.chest[0] - 60} ${b.chest[1] + 150}Z`}
    fill={shade(fill, 0.08)} stroke={inks.edge(fill)} strokeWidth={inks.w * 1.4}
  />
);

export type Colours = { skin: string; hair: string; top: string; bottom: string; accent: string; white: string; shoe: string };

/** The body between shoulders and hips, drawn flat in its own space and fitted to the bones. */
const Torso: React.FC<{ /** Sitting in something: nothing below the hips. */ cut?: boolean; layer: CharacterLayer; outfit: string; b: Bones; m: Shape; L: Light; c: Colours; inks: Inks; index: number }> = ({ cut, layer, outfit, b, m, L, c, inks, index }) => {
  const half = Math.max(20, (b.sR[0] - b.sL[0]) / 2);
  const mid: Pt = [(b.sL[0] + b.sR[0]) / 2, (b.sL[1] + b.sR[1]) / 2];
  // Local space: x -60..60 across the shoulders, y 0 (shoulders) .. 200 (hips).
  const fit = `matrix(${pathOf(half / 58, (b.sR[1] - b.sL[1]) / 116, (b.pelvis[0] - mid[0]) / 200, (b.pelvis[1] - mid[1]) / 200, mid[0], mid[1])})`;
  const w = 0.55 + 0.45 * m.girth;
  const belly = 26 * m.belly + (layer.age === 'old' ? 8 : 0);
  const x = (v: number) => v * w;
  const mighty = layer.build === 'mighty';
  const bare = !!layer.top_color && layer.top_color === layer.skin;
  const waist = x(mighty ? 38 : 59) + belly;
  const hem = x(mighty ? 37 : 57) + belly * 0.7;
  const hip = x(mighty ? 42 : 56);
  const side = (s: 1 | -1) => (s === 1 ? `C${x(70)} -14 ${x(76)} 10 ${x(74)} 40 C${x(72)} 90 ${waist} 120 ${waist} 158` : '');
  const coat = outfit === 'coat' || outfit === 'lab-coat';
  const bottom = cut ? 218 : coat ? 330 : TO_THE_FLOOR.has(outfit) ? 456 : outfit === 'crop' ? 150 : 218;
  const top = `M${-x(30)} -30 C${-x(48)} -26 ${-x(70)} -14 ${-x(76)} 12 C${-x(78)} 60 ${-waist} 116 ${-waist} 158 L${-hem - (coat ? 14 : 0)} ${bottom} Q0 ${bottom + 14} ${hem + (coat ? 14 : 0)} ${bottom} L${waist} 158 C${waist} 116 ${x(78)} 60 ${x(76)} 12 C${x(70)} -14 ${x(48)} -26 ${x(30)} -30 Q0 -14 ${-x(30)} -30Z`;
  const long_ = `M${-x(28)} -30 C${-x(50)} -26 ${-x(70)} -14 ${-x(74)} 14 C${-x(70)} 70 ${-x(58)} 110 ${-x(56)} 146 C${-x(74)} 230 ${-x(100)} 340 ${-x(122)} 446 Q0 482 ${x(122)} 446 C${x(100)} 340 ${x(74)} 230 ${x(56)} 146 C${x(58)} 110 ${x(70)} 70 ${x(74)} 14 C${x(70)} -14 ${x(50)} -26 ${x(28)} -30 Q0 -14 ${-x(28)} -30Z`;
  const floor = TO_THE_FLOOR.has(outfit);
  const dress = `M${-x(28)} -30 C${-x(48)} -26 ${-x(66)} -14 ${-x(70)} 14 C${-x(66)} 70 ${-x(54)} 100 ${-x(52)} 132 C${-x(70)} 210 ${-x(96)} 290 ${-x(112)} 344 Q0 372 ${x(112)} 344 C${x(96)} 290 ${x(70)} 210 ${x(52)} 132 C${x(54)} 100 ${x(66)} 70 ${x(70)} 14 C${x(66)} -14 ${x(48)} -26 ${x(28)} -30 Q0 -14 ${-x(28)} -30Z`;
  const fill = outfit === 'lab-coat' || outfit === 'chef' ? mix(c.white, c.top, 0.06) : c.top;
  const d = cut ? top : floor ? long_ : outfit === 'dress' ? dress : top;
  const id = `torso${index}`;
  const dark = shade(fill);
  const line = inks.edge(fill);
  const thin = Math.max(2.6, inks.w * 0.9);
  const fold = { stroke: dark, strokeWidth: 5, strokeLinecap: 'round' as const, fill: 'none', opacity: 0.9 };
  const hips = `M${-hip} 176 L${hip} 176 L${hip + x(2) + belly * 0.4} 226 Q0 252 ${-hip - x(2) - belly * 0.4} 226Z`;
  void side;
  const neck = ['full-mask', 'web-mask'].includes(layer.accessory ?? '') ? c.top : c.skin;
  return (
    <g transform={fit}>
      {outfit === 'dress' || floor ? null : outfit === 'skirt' && !cut ? (
        <path d={`M${-x(54)} 180 L${-x(92)} 330 Q0 352 ${x(92)} 330 L${x(54)} 180Z`} fill={c.bottom} stroke={inks.edge(c.bottom)} strokeWidth={inks.w * 1.4} strokeLinejoin="round" />
      ) : (
        <g>
          {inks.w > 0 ? <path data-ink d={hips} fill="none" stroke={inks.edge(c.bottom)} strokeWidth={inks.w * 1.2} strokeLinejoin="round" /> : null}
          <path d={hips} fill={c.bottom} />
        </g>
      )}
      {/* neck, under the collar: a mask goes down to the suit */}
      <path d={`M-22 -66 L-24 -22 Q0 0 24 -22 L22 -66Z`} fill={neck} />
      <path d="M-22 -58 L-23 -34 Q8 -18 22 -46 L22 -66 L-22 -66Z" fill={shade(neck)} opacity={0.8} />
      <clipPath id={id}>
        <path d={d} />
      </clipPath>
      <path d={d} fill={fill} stroke={line} strokeWidth={inks.w * 1.5} strokeLinejoin="round" />
      <g clipPath={`url(#${id})`}>
        {outfit === 'stripes' ? [20, 62, 104, 146, 188].map((y) => <path key={y} d={`M-120 ${y} Q0 ${y + 16} 120 ${y}`} stroke={mix(c.white, c.top, 0.08)} strokeWidth={17} fill="none" />) : null}
        {outfit === 'pyjamas' ? [-40, -10, 20, 50].map((v) => <path key={v} d={`M${v} -40 V230`} stroke={tintUp(fill, 0.4)} strokeWidth={6} fill="none" />) : null}
        {/* the side turned from the light */}
        <path data-shade d={L.from < 0 ? 'M140 -60 L140 500 L6 500 C44 250 50 120 40 -60Z' : 'M-140 -60 L-140 500 L-6 500 C-44 250 -50 120 -40 -60Z'} fill={dark} opacity={0.6} />
        <path d="M-60 -34 Q0 30 60 -34 L60 -60 L-60 -60Z" fill={dark} opacity={0.55} />
        {L.rim ? <path data-shade d={L.from < 0 ? `M-120 -60 L-120 380 L${-waist - 2} 380 C${-waist + 8} 200 ${-x(66)} 90 ${-x(66)} -20Z` : `M120 -60 L120 380 L${waist + 2} 380 C${waist - 8} 200 ${x(66)} 90 ${x(66)} -20Z`} fill={L.rim} opacity={0.7} /> : null}
        {bare ? <path d={`M${-x(50)} 58 Q${-x(26)} 80 -2 60 Q${x(26)} 80 ${x(50)} 58 M0 26 V172 M${-x(20)} 104 H${x(20)} M${-x(19)} 140 H${x(19)}`} {...fold} /> : outfit !== 'dress' && !floor ? <path d={`M${-waist} 196 Q-20 206 -14 188 M${waist} 176 Q24 190 20 170 M${-x(66)} 44 Q-46 60 -40 84`} {...fold} /> : <path d="M-34 150 Q-44 240 -60 340 M4 150 Q4 250 0 350 M36 150 Q48 240 58 340" {...fold} />}
      </g>
      {bare ? <path d={`M${-hem} 206 Q0 220 ${hem} 206 V228 Q0 242 ${-hem} 228Z`} fill={c.bottom} stroke={inks.edge(c.bottom)} strokeWidth={inks.w} /> : <Outfit badge={layer.badge ?? layer.cape !== false} outfit={outfit} c={c} fill={fill} line={line} dark={dark} thin={thin} x={x} inks={inks} waist={waist} hem={hem} bottom={bottom} />}
      {layer.accessory === 'scarf' ? (
        <g fill={c.accent} stroke={inks.edge(c.accent)} strokeWidth={inks.w}>
          <path d="M22 -20 L46 96 L16 104 L2 -10Z" fill={shade(c.accent, 0.12)} />
          <path d="M-44 -46 Q0 -14 44 -46 Q54 -22 36 -8 Q0 16 -36 -8 Q-54 -22 -44 -46Z" />
        </g>
      ) : null}
      {layer.accessory === 'backpack' ? <path d={`M${-x(44)} -26 Q${-x(56)} 60 ${-x(50)} 120 M${x(44)} -26 Q${x(56)} 60 ${x(50)} 120`} stroke={shade(c.accent, 0.1)} strokeWidth={17} fill="none" strokeLinecap="round" /> : null}
      {layer.accessory === 'medal' ? (
        <g>
          <path d="M-28 -28 L0 74 L28 -28" stroke="#d63b3b" strokeWidth={13} fill="none" />
          <circle cx={0} cy={86} r={23} fill="#ffc93c" stroke="#b67a10" strokeWidth={5} />
          <path d="M0 74 l4 8 9 1 -7 6 2 9 -8 -5 -8 5 2 -9 -7 -6 9 -1Z" fill="#fff3c4" />
        </g>
      ) : null}
    </g>
  );
};

const Outfit: React.FC<{ outfit: string; c: Colours; fill: string; line: string; dark: string; thin: number; x: (v: number) => number; inks: Inks; waist: number; hem: number; bottom: number; badge?: boolean }> = ({ outfit, c, fill, line, dark, thin, x, inks, waist, hem, bottom, badge }) => {
  const seam = { stroke: line, strokeWidth: thin, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const, fill: 'none' };
  switch (outfit) {
    case 'hoodie':
      return (
        <g>
          <path d={`M-40 -44 C-62 -24 -44 12 0 22 C44 12 62 -24 40 -44 Q30 -10 0 -6 Q-30 -10 -40 -44Z`} fill={shade(fill, 0.1)} stroke={line} strokeWidth={thin} strokeLinejoin="round" />
          <path d="M-15 12 L-18 66 M15 12 L18 62" stroke={tintUp(fill, 0.6)} strokeWidth={5} strokeLinecap="round" />
          <path d={`M${-x(40)} 128 H${x(40)} L${x(50)} 184 H${-x(50)}Z`} fill={shade(fill, 0.09)} {...{ stroke: line, strokeWidth: thin, strokeLinejoin: 'round' as const }} />
          <path d={`M${-hem} 202 Q0 216 ${hem} 202 L${hem - 2} 222 Q0 236 ${-hem + 2} 222Z`} fill={shade(fill, 0.13)} />
        </g>
      );
    case 'suit':
      return (
        <g>
          <path d="M-26 -30 L0 96 L26 -30 Q0 -14 -26 -30Z" fill={c.white} />
          <path d="M-9 -14 L9 -14 L5 4 L13 74 L0 92 L-13 74 L-5 4Z" fill={c.accent} stroke={inks.edge(c.accent)} strokeWidth={thin * 0.7} strokeLinejoin="round" />
          <path d={`M-28 -34 L-50 22 L-32 30 L-38 42 L0 112 L0 88 L-22 -26Z M28 -34 L50 22 L32 30 L38 42 L0 112 L0 88 L22 -26Z`} fill={shade(fill, 0.1)} stroke={line} strokeWidth={thin} strokeLinejoin="round" />
          <path d={`M0 112 V${bottom + 6}`} {...seam} />
          <circle cx={9} cy={136} r={4.6} fill={line} />
          <circle cx={9} cy={166} r={4.6} fill={line} />
          <path d={`M${x(26)} 62 h${x(24)} l-3 -14 -8 4 -6 -8Z`} fill={c.accent} />
        </g>
      );
    case 'coat':
    case 'lab-coat':
      return (
        <g>
          <path d="M-26 -30 L0 80 L26 -30 Q0 -14 -26 -30Z" fill={outfit === 'coat' ? shade(c.accent, 0.05) : mix(c.top, '#ffffff', 0.1)} />
          <path d="M-28 -36 L-56 30 L-34 36 L0 108 L-20 -26Z M28 -36 L56 30 L34 36 L0 108 L20 -26Z" fill={shade(fill, 0.08)} stroke={line} strokeWidth={thin} strokeLinejoin="round" />
          <path d={`M0 108 V${bottom + 6} M${-x(48)} 190 h28 M${x(48)} 190 h-28`} {...seam} />
          {[130, 168, 206].map((y) => <circle key={y} cx={10} cy={y} r={5} fill={line} />)}
        </g>
      );
    case 'jacket':
      return (
        <g>
          <path d={`M-22 -30 L-16 ${bottom + 8} H16 L22 -30 Q0 -12 -22 -30Z`} fill={mix(c.white, c.top, 0.04)} />
          <path d="M-8 -20 Q0 -14 8 -20 L8 228 H-8Z" fill={shade(c.white, 0.1)} opacity={0.35} />
          <path d={`M-30 -38 L-46 6 L-20 26 L-17 ${bottom + 6} M30 -38 L46 6 L20 26 L17 ${bottom + 6}`} {...seam} strokeWidth={thin * 1.2} />
          <path d="M-30 -38 L-46 6 L-20 26 L-18 -20Z M30 -38 L46 6 L20 26 L18 -20Z" fill={shade(fill, 0.12)} stroke={line} strokeWidth={thin} strokeLinejoin="round" />
          <path d={`M${-x(52)} 146 l24 8 M${x(52)} 146 l-24 8`} {...seam} />
        </g>
      );
    case 'shirt':
    case 'pyjamas':
      return (
        <g>
          <path d="M-24 -40 L0 -8 L-30 10 L-40 -22Z M24 -40 L0 -8 L30 10 L40 -22Z" fill={tintUp(fill, 0.25)} stroke={line} strokeWidth={thin} strokeLinejoin="round" />
          <path d={`M0 -8 V${bottom + 6}`} {...seam} />
          {[24, 66, 108, 150, 192].map((y) => <circle key={y} cx={8} cy={y} r={4} fill={line} />)}
          <path d={`M${x(22)} 44 h${x(28)} v26 l${-x(14)} 8 l${-x(14)} -8Z`} fill={shade(fill, 0.07)} stroke={line} strokeWidth={thin * 0.8} strokeLinejoin="round" />
        </g>
      );
    case 'sweater':
      return (
        <g>
          <path d="M-28 -58 Q0 -44 28 -58 L30 -28 Q0 -8 -30 -28Z" fill={shade(fill, 0.09)} stroke={line} strokeWidth={thin} strokeLinejoin="round" />
          <path d={`M${-x(64)} 52 l14 14 14 -14 14 14 14 -14 14 14 14 -14 14 14 14 -14 14 14`} stroke={tintUp(fill, 0.5)} strokeWidth={7} fill="none" strokeLinejoin="round" opacity={0.8} />
          <path d={`M${-hem} 204 Q0 218 ${hem} 204 L${hem - 2} 222 Q0 236 ${-hem + 2} 222Z`} fill={shade(fill, 0.13)} />
        </g>
      );
    case 'apron':
      return (
        <g fill={mix(c.white, c.accent, 0.08)} stroke={inks.edge('#d9d3c7')} strokeWidth={thin} strokeLinejoin="round">
          <path d={`M${-x(34)} 34 L${-x(22)} -30 M${x(34)} 34 L${x(22)} -30`} stroke={mix(c.white, c.accent, 0.08)} strokeWidth={9} fill="none" />
          <path d={`M${-x(36)} 32 Q0 42 ${x(36)} 32 L${x(42)} 104 L${waist + 2} 116 L${hem + 8} 306 Q0 326 ${-hem - 8} 306 L${-waist - 2} 116 L${-x(42)} 104Z`} />
          <path d={`M${-x(30)} 168 H${x(30)} V218 Q0 232 ${-x(30)} 218Z`} fill={shade('#f4efe6', 0.06)} />
          <path d={`M${-waist - 2} 118 Q0 132 ${waist + 2} 118`} stroke={c.accent} strokeWidth={8} fill="none" />
        </g>
      );
    case 'overalls':
      return (
        <g>
          <path d={`M${-x(36)} 40 L${-x(30)} -28 M${x(36)} 40 L${x(30)} -28`} stroke={c.bottom} strokeWidth={15} />
          <path d={`M${-x(40)} 38 H${x(40)} L${x(44)} 108 L${waist} 128 L${hem + 2} 232 Q0 246 ${-hem - 2} 232 L${-waist} 128 L${-x(44)} 108Z`} fill={c.bottom} stroke={inks.edge(c.bottom)} strokeWidth={thin} strokeLinejoin="round" />
          <path d={`M${-x(20)} 62 H${x(20)} V94 Q0 106 ${-x(20)} 94Z`} fill={shade(c.bottom, 0.1)} stroke={inks.edge(c.bottom)} strokeWidth={thin * 0.8} />
          <circle cx={-x(34)} cy={46} r={7} fill="#ffc93c" />
          <circle cx={x(34)} cy={46} r={7} fill="#ffc93c" />
        </g>
      );
    case 'chef':
      return (
        <g>
          <path d="M-26 -48 Q0 -30 26 -48 L28 -24 Q0 -6 -28 -24Z" fill={fill} stroke={line} strokeWidth={thin} strokeLinejoin="round" />
          <path d={`M14 -16 C24 40 24 120 18 ${bottom}`} {...seam} />
          {[24, 66, 108].map((y) => [-16, 34].map((q) => <circle key={`${y}${q}`} cx={q} cy={y} r={5} fill={shade(fill, 0.4)} />))}
        </g>
      );
    case 'dress':
      return (
        <g>
          <path d="M-28 -30 Q0 22 28 -30 Q0 -14 -28 -30Z" fill={c.skin} />
          <path d={`M${-x(52)} 128 Q0 144 ${x(52)} 128 L${x(53)} 146 Q0 162 ${-x(53)} 146Z`} fill={c.accent} />
        </g>
      );
    case 'tank':
      return <path d={`M-26 -30 Q0 40 26 -30 Q0 -14 -26 -30Z`} fill={c.skin} />;
    default: {
      const worn = costume(outfit, { c, fill, line, edge: inks.edge, thin, x, waist, hem, bottom, badge });
      if (worn) return worn;
      // tee, stripes, shorts, skirt: a collar
      return <path d="M-30 -31 Q0 12 30 -31 Q0 -6 -30 -31Z" fill={dark} />;
    }
  }
};

const hairLook = (layer: CharacterLayer, color: string, f: Frame, sway: number, inks: Inks) => ({
  style: layer.hair ?? 'short', color, yaw: f.yaw, sway, line: inks.edge(color), lw: inks.w * 1.3,
});
const headAt = (b: Bones, m: Shape) => `translate(${pathOf(b.head[0], b.head[1])}) rotate(${b.tilt.toFixed(2)}) scale(${m.head})`;

const BackHair: React.FC<{ layer: CharacterLayer; b: Bones; m: Shape; f: Frame; color: string; inks: Inks; sway: number }> = ({ layer, b, m, f, color, inks, sway }) => (
  <g transform={headAt(b, m)}>{hairBack(hairLook(layer, color, f, sway, inks))}</g>
);

/** The head, or with `bare` only the features of a face, for whatever else has one. */
export const Head: React.FC<{ layer: CharacterLayer; f: Frame; b: Bones; m: Shape; L: Light; c: Colours; inks: Inks; sway: number; index: number; face?: string; fw: number; since: number; bare?: boolean }> = ({ layer, f, b, m, L, c, inks, sway, index, face, fw, since, bare }) => {
  const yaw = clamp(f.yaw, -1, 1);
  const pitch = clamp(f.pitch, -1, 1);
  const q = (salt: number) => quirk(layer, salt);
  // Features ride round the head as it turns: across with yaw, up and down with pitch.
  const fx = (x: number, deep = 0) => x * (1 - 0.13 * Math.abs(yaw)) + yaw * (25 + deep);
  const fy = (y: number, deep = 0) => y + pitch * (18 + deep);
  // The chin goes down with a wide open mouth, or the mouth would hang out of the face.
  const chin = 87 + 24 * clamp((f.open - 0.35) / 0.65, 0, 1) + Math.max(0, pitch) * 10 * f.open;
  const skull = `M-79 -10 C-82 -68 -46 -92 0 -92 C46 -92 82 -68 79 -10 C${78 + yaw * 2} 34 ${46 + yaw * 9} ${chin} ${4 + yaw * 11} ${chin} C${-42 + yaw * 9} ${chin} ${-78 + yaw * 2} 36 -79 -10Z`;
  const dark = shade(c.skin);
  const line = inks.edge(c.skin);
  const lines = bare && lum(c.skin) < 0.16 ? '#fff6e6' : mix(shade(c.skin, 0.4), '#1b1420', 0.72);
  const id = `head${index}`;
  const iris = layer.eye_color ?? (lum(layer.skin ?? '#f1c27d') < 0.6 ? ['#5b3a22', '#3f2a1c', '#6b4426', '#4a2f1d'] : ['#5b3a22', '#3f2a1c', '#3d6b8c', '#4d7a4a', '#5b3a22', '#6b4426'])[Math.floor(q(1) * (lum(layer.skin ?? '#f1c27d') < 0.6 ? 4 : 6))]!;
  const lashes = !layer.beard && layer.lashes !== false && (layer.lashes || (!bare && q(2) > 0.62) || ['long', 'bob', 'bun', 'ponytail', 'wavy', 'braids', 'hijab', 'pixie'].includes(layer.hair ?? ''));
  const eyeY = fy(-6, 4);
  const hairDark = bare ? lines : mix(c.hair, '#000000', lum(c.hair) > 0.6 ? 0.35 : 0.1);

  const ear = (s: -1 | 1) => {
    // The ear on the side we turn towards goes round the back.
    const hidden = clamp(yaw * s, 0, 1);
    if (hidden > 0.45) return null;
    const x = s * (79 - hidden * 14) + (yaw * s < 0 ? yaw * 22 * 1 : 0);
    return (
      <g key={`ear${s}`} transform={`translate(${x.toFixed(1)} ${(4 - pitch * 8).toFixed(1)}) scale(${s} 1)`}>
        <path d="M-6 -20 C12 -28 22 -12 17 4 C14 18 2 24 -8 18Z" fill={c.skin} stroke={line} strokeWidth={inks.w * 1.2} />
        <path d="M2 -10 C10 -10 10 0 3 8" stroke={dark} strokeWidth={4} fill="none" strokeLinecap="round" />
        {layer.accessory === 'earrings' ? <circle cx={6} cy={26} r={7} fill="#ffc93c" stroke="#b67a10" strokeWidth={2.5} /> : null}
      </g>
    );
  };

  const eye = (s: -1 | 1) => {
    const near = 1 - 0.16 * Math.max(0, yaw * s);
    const x = fx(s * 31, 3);
    const big = face === 'big';
    const simple = face === 'simple';
    const w = (big ? 20 : 17.5) * near;
    const open = clamp(1 - Math.max(f.lid, s === 1 ? f.wink : 0), 0, 1) * (1 + 0.24 * f.wide);
    const hTop = (big ? 25 : 22) * open;
    const hBot = (big ? 20 : 17) * (1 - 0.62 * clamp(f.cheek, 0, 1)) * Math.min(1, open * 2.2);
    if (open < 0.16) {
      // Shut: a smile closes eyes upwards, sleep and sadness close them downwards.
      const up = (f.cheek > 0.3 && f.knit < 0.6) || (s === 1 && f.wink > 0.5);
      return (
        <g key={`eye${s}`} data-ink>
          <path d={up ? pathOf('M', x - w, eyeY + 5, 'Q', x, eyeY - 15, x + w, eyeY + 5) : pathOf('M', x - w, eyeY, 'Q', x, eyeY + 12, x + w, eyeY)} stroke={lines} strokeWidth={6.4 * fw} fill="none" strokeLinecap="round" />
          {lashes && !up ? <path d={pathOf('M', x + s * w * 0.9, eyeY + 1, 'l', s * 9, 5)} stroke={lines} strokeWidth={4.4 * fw} strokeLinecap="round" /> : null}
        </g>
      );
    }
    const gx = f.gx * w * 0.42;
    const gy = f.gy * 7;
    if (face === 'dashes') return <path key={`eye${s}`} d={pathOf('M', x + gx, eyeY + gy - 9 * open, 'v', 18 * open)} stroke={lines} strokeWidth={7.5 * fw} fill="none" strokeLinecap="round" />;
    if (face === 'ovals') {
      // The old cartoon eye: one tall black oval with a slice of light out of it.
      const [rx, ry] = [10.5 * near, 23 * Math.max(0.2, open)];
      const [ex, ey] = [x + gx * 0.7, eyeY - 4 + gy * 0.8];
      return (
        <g key={`eye${s}`} data-ink>
          <ellipse cx={ex} cy={ey} rx={rx} ry={ry} fill={lines} />
          {open > 0.5 ? <path d={pathOf('M', ex + 1, ey - ry * 0.1, 'L', ex + rx * 0.35, ey - ry * 1.02, 'L', ex + rx * 1.1, ey - ry * 0.5, 'Z')} fill={c.skin} /> : null}
        </g>
      );
    }
    if (face === 'googly') {
      const r = 25 * near;
      const gid = `${id}g${s}`;
      return (
        <g key={`eye${s}`} data-ink>
          <clipPath id={gid}><rect x={x - r - 4} y={eyeY - 6 - r + 2 * r * (1 - Math.min(1, open)) * 0.8} width={2 * r + 8} height={2 * r + 8} /></clipPath>
          <circle cx={x - s * 5} cy={eyeY - 6} r={r} fill={dark} stroke={lines} strokeWidth={4 * fw} />
          <g clipPath={`url(#${gid})`}>
            <circle cx={x - s * 5} cy={eyeY - 6} r={r} fill="#ffffff" stroke={lines} strokeWidth={4 * fw} />
            <circle cx={x - s * 5 + f.gx * 13} cy={eyeY - 6 + f.gy * 12} r={7 * (1 - 0.2 * f.wide)} fill="#140d12" />
          </g>
        </g>
      );
    }
    if (simple) {
      return (
        <g key={`eye${s}`} data-ink>
          <ellipse cx={x + gx * 0.8} cy={eyeY + gy} rx={8.4 * near} ry={Math.max(2.5, 10.5 * open)} fill={lines} />
          {open > 0.5 ? <circle cx={x + gx * 0.8 + 2.4} cy={eyeY + gy - 4} r={2.7} fill="#fff" /> : null}
          {lashes && open > 0.3 ? <path d={pathOf('M', x + gx * 0.8 + s * 7, eyeY + gy - 6 * open, 'l', s * 13, -8, 'M', x + gx * 0.8 + s * 3, eyeY + gy - 10 * open, 'l', s * 9, -12)} stroke={lines} strokeWidth={5 * fw} strokeLinecap="round" /> : null}
        </g>
      );
    }
    const shape = pathOf('M', x - w, eyeY + 1, 'C', x - w * 0.7, eyeY - hTop * 1.25, x + w * 0.7, eyeY - hTop * 1.25, x + w, eyeY + 1, 'C', x + w * 0.7, eyeY + hBot * 1.2, x - w * 0.7, eyeY + hBot * 1.2, x - w, eyeY + 1, 'Z');
    const r = (big ? 13.5 : 12) * (1 - 0.14 * f.wide);
    const eid = `${id}e${s}`;
    return (
      <g key={`eye${s}`} data-ink>
        <clipPath id={eid}>
          <path d={shape} />
        </clipPath>
        <path d={shape} fill={lit('#ffffff', L)} />
        <g clipPath={`url(#${eid})`}>
          <circle cx={x + gx} cy={eyeY + gy} r={r} fill={iris} />
          <circle cx={x + gx} cy={eyeY + gy} r={r * 0.62} fill="#140d12" />
          <circle cx={x + gx} cy={eyeY + gy} r={r} fill="none" stroke="#140d12" strokeWidth={2.4} opacity={0.6} />
          <path d={pathOf('M', x - w - 4, eyeY - hTop - 14, 'H', x + w + 4, 'V', eyeY - hTop * 0.62, 'Q', x, eyeY - hTop * 1.02, x - w - 4, eyeY - hTop * 0.62, 'Z')} fill="#2a1a3a" opacity={0.2} />
          <circle cx={x + gx + r * 0.34} cy={eyeY + gy - r * 0.4} r={r * 0.32} fill="#fff" />
          <circle cx={x + gx - r * 0.36} cy={eyeY + gy + r * 0.42} r={r * 0.15} fill="#fff" opacity={0.85} />
        </g>
        <path d={pathOf('M', x - w, eyeY + 1, 'C', x - w * 0.7, eyeY - hTop * 1.25, x + w * 0.7, eyeY - hTop * 1.25, x + w, eyeY + 1)} stroke={lines} strokeWidth={6 * fw} fill="none" strokeLinecap="round" />
        {lashes ? <path d={pathOf('M', x + s * w * 0.94, eyeY - 1, 'l', s * 9, -7, 'M', x + s * w * 0.66, eyeY - hTop * 0.7, 'l', s * 7, -9)} stroke={lines} strokeWidth={4.4 * fw} strokeLinecap="round" /> : null}
        {f.lid > 0.3 ? <path d={pathOf('M', x - w * 0.8, eyeY - hTop * 0.9 - 7, 'Q', x, eyeY - hTop - 11, x + w * 0.8, eyeY - hTop * 0.9 - 7)} stroke={dark} strokeWidth={4} fill="none" strokeLinecap="round" /> : null}
        {f.cheek > 0.35 ? <path d={pathOf('M', x - w * 0.8, eyeY + hBot + 5, 'Q', x, eyeY + hBot + 11, x + w * 0.8, eyeY + hBot + 5)} stroke={dark} strokeWidth={4} fill="none" strokeLinecap="round" /> : null}
      </g>
    );
  };

  const brow = (s: -1 | 1) => {
    const near = 1 - 0.14 * Math.max(0, yaw * s);
    const x = fx(s * 32, 5);
    const base = fy(-42, 5) - f.brow * 11 - f.wide * 5 + Math.max(0, f.lid - 0.4) * 5;
    const inner: Pt = [x - s * 17 * near, base - f.knit * 9 + (f.knit < 0 ? 3 : 0)];
    const outer: Pt = [x + s * 19 * near, base + 5 + f.knit * 5];
    const thick = (6.5 + 4.5 * q(3)) * fw;
    return <path key={`brow${s}`} d={pathOf('M', ...inner, 'Q', x + s * 2, Math.min(inner[1], outer[1]) - 5 - (f.knit < -0.4 ? -5 : 0), ...outer)} stroke={hairDark} strokeWidth={thick} fill="none" strokeLinecap="round" />;
  };

  const nose = () => {
    const x = fx(0, 12);
    const y = fy(16, 10);
    const d = yaw >= 0 ? 1 : -1;
    if (face === 'dashes') return <path d={pathOf('M', x, y - 22, 'L', x + d * 13, y + 6, 'L', x - d * 1, y + 8)} stroke={lines} strokeWidth={5 * fw} fill="none" strokeLinecap="round" strokeLinejoin="round" />;
    if (face === 'ovals') return <ellipse cx={x} cy={y + 2} rx={9} ry={7} fill={lines} />;
    if (face === 'googly') return <path d={pathOf('M', x - 4, y - 6, 'C', x + d * 24, y - 10, x + d * 26, y + 14, x - 4, y + 10)} fill={c.skin} stroke={line} strokeWidth={Math.max(4, inks.w)} strokeLinecap="round" />;
    const kind = Math.floor(q(4) * 3);
    if (kind === 0) return <path d={pathOf('M', x - d * 2, y - 13, 'Q', x + d * 15, y + 2, x + d * 7, y + 8, 'Q', x, y + 12, x - d * 8, y + 7)} stroke={shade(c.skin, 0.34)} strokeWidth={5.4 * fw} fill="none" strokeLinecap="round" strokeLinejoin="round" />;
    if (kind === 1) return <g data-ink><ellipse cx={x} cy={y + 3} rx={12} ry={9} fill={shade(c.skin, 0.16)} /><ellipse cx={x - L.from * -3} cy={y - 0.5} rx={5} ry={3} fill={tintUp(c.skin, 0.35)} /></g>;
    return <path d={pathOf('M', x - 9, y + 5, 'Q', x, y + 12, x + 9, y + 5)} stroke={shade(c.skin, 0.34)} strokeWidth={5.4 * fw} fill="none" strokeLinecap="round" />;
  };

  const mouth = () => {
    const x = fx(0, 7);
    const y = fy(45, 6);
    const w = (18 + 9 * Math.abs(f.smile) + 9 * (1 - f.round) * f.open - 9 * f.round * f.open) * (1 - 0.1 * Math.abs(yaw));
    const corner = y - f.smile * 9;
    if (f.open < 0.07) {
      const curve = y + f.smile * 13;
      const smirk = f.smile > 0.5 && f.lid > 0.3 && f.cheek < 0.2 ? 5 : 0; // a smug mouth lifts on one side
      return (
        <g>
          <path d={pathOf('M', x - w, corner + smirk, 'Q', x, curve, x + w, corner - smirk)} stroke={lines} strokeWidth={6 * fw} fill="none" strokeLinecap="round" />
          {f.smile > 0.45 && !(face && PLAIN_EYES.has(face)) ? <path d={pathOf('M', x + w + 5, corner - smirk - 6, 'q', 5, 6, 1, 12)} stroke={dark} strokeWidth={4} opacity={0.6} fill="none" strokeLinecap="round" /> : null}
        </g>
      );
    }
    const top = y - 5 * f.open - 2 + f.smile * 5;
    const low = bare ? y + 5 + 38 * f.open + f.smile * 5 : Math.min(chin - 10, y + 5 + 38 * f.open + f.smile * 5);
    const d = pathOf('M', x - w, corner, 'Q', x, top - 3 * f.round, x + w, corner, 'C', x + w * 1.02, lerp(corner, low, 0.75), x + w * 0.55, low, x, low, 'C', x - w * 0.55, low, x - w * 1.02, lerp(corner, low, 0.75), x - w, corner, 'Z');
    const mid = `${id}m`;
    return (
      <g>
        <clipPath id={mid}>
          <path d={d} />
        </clipPath>
        <path d={d} fill="#4a1220" />
        <g clipPath={`url(#${mid})`}>
          <ellipse cx={x} cy={low + 1} rx={w * 0.72} ry={6 + 13 * f.open} fill="#f0697a" />
          {f.teeth > 0.2 || f.smile > 0.4 ? <path d={pathOf('M', x - w - 4, corner - 14, 'H', x + w + 4, 'V', corner - 1, 'Q', x, top + 9 + 4 * f.teeth, x - w - 4, corner - 1, 'Z')} fill="#fff" /> : null}
          {f.teeth > 0.8 && f.open < 0.4 ? <rect x={x - w} y={low - 9} width={w * 2} height={14} fill="#fff" /> : null}
        </g>
        <path d={d} fill="none" stroke={lines} strokeWidth={4.6 * fw} strokeLinejoin="round" />
      </g>
    );
  };

  return (
    <g transform={headAt(b, m)}>
      {bare ? null : ear(-1)}
      {bare ? null : ear(1)}
      {bare ? null : <path d={skull} fill={c.skin} stroke={line} strokeWidth={inks.w * 1.4} />}
      <clipPath id={id}>
        <path d={skull} />
      </clipPath>
      <g clipPath={`url(#${id})`}>
        {bare ? null : <path data-shade d={L.from < 0 ? 'M100 -100 L100 110 L-30 110 C40 92 66 40 54 -100Z' : 'M-100 -100 L-100 110 L30 110 C-40 92 -66 40 -54 -100Z'} fill={dark} opacity={0.62} />}
        {/* the shadow hair throws on the forehead */}
        {bare || layer.hair === 'bald' ? null : <path d={`M-90 -100 H90 V-30 Q${yaw * 16} -46 -90 -18Z`} fill={dark} opacity={0.5} />}
        {L.rim && !bare ? <path data-shade d={L.from < 0 ? 'M-100 -100 V110 H-60 C-74 60 -76 0 -68 -60Z' : 'M100 -100 V110 H60 C74 60 76 0 68 -60Z'} fill={L.rim} opacity={0.75} /> : null}
        {layer.blush === false ? null : (
          <g fill="#ff6f6f" opacity={0.2 + 0.2 * clamp(f.cheek, 0, 1) + (f.knit > 0.6 && f.lid < 0.3 ? 0.1 : 0)}>
            <ellipse cx={fx(-50, 2)} cy={fy(24, 5)} rx={16} ry={11} />
            <ellipse cx={fx(50, 2)} cy={fy(24, 5)} rx={16} ry={11} />
          </g>
        )}
        {!bare && q(6) > 0.78 && layer.age !== 'old' ? <g data-ink fill={shade(c.skin, 0.3)}>{[[-56, 14], [-46, 20], [-60, 24], [44, 14], [54, 20], [42, 24]].map(([x, y], i) => <circle key={i} cx={fx(x!, 3)} cy={fy(y!, 5)} r={2.7} />)}</g> : null}
        {layer.beard === 'stubble' ? beardShape(layer.beard, hairDark, yaw, pitch) : null}
        {!bare && layer.age === 'old' ? <path d={pathOf('M', fx(-28), fy(-62), 'q', 28, -6, 56, 0, 'M', fx(-32), fy(30), 'q', -8, 8, -7, 20, 'M', fx(32), fy(30), 'q', 8, 8, 7, 20)} stroke={shade(c.skin, 0.22)} strokeWidth={3.2} fill="none" strokeLinecap="round" /> : null}
      </g>
      {layer.beard && layer.beard !== 'stubble' ? beardShape(layer.beard, hairDark, yaw, pitch, inks.edge(hairDark), inks.w * 0.8) : null}
      {eye(-1)}
      {eye(1)}
      {bare ? null : nose()}
      {mouth()}
      {bare ? null : hairFront(hairLook(layer, c.hair, f, sway, inks))}
      {brow(-1)}
      {brow(1)}
      {layer.accessory === 'glasses' || layer.accessory === 'sunglasses' ? (
        <g stroke={layer.accessory === 'glasses' ? '#1d1a22' : '#101014'} strokeWidth={5 * fw} fill={layer.accessory === 'glasses' ? 'rgba(255,255,255,0.13)' : '#17171d'}>
          <rect x={fx(-31, 7) - 27} y={eyeY - 25} width={54} height={48} rx={layer.accessory === 'glasses' ? 23 : 15} />
          <rect x={fx(31, 7) - 27} y={eyeY - 25} width={54} height={48} rx={layer.accessory === 'glasses' ? 23 : 15} />
          <path d={pathOf('M', fx(-4, 7) - 4, eyeY - 4, 'q', 4, -5, 12, 0, 'M', fx(-31, 7) - 27, eyeY - 6, 'L', -78, eyeY - 10 - pitch * 6, 'M', fx(31, 7) + 27, eyeY - 6, 'L', 78, eyeY - 10 - pitch * 6)} fill="none" />
          <path d={pathOf('M', fx(-31, 7) - 14, eyeY + 8, 'l', 14, -20, 'M', fx(31, 7) - 14, eyeY + 8, 'l', 14, -20)} stroke="#fff" strokeWidth={4} opacity={0.55} strokeLinecap="round" />
        </g>
      ) : null}
      {layer.accessory === 'headphones' && !bare ? (
        <g>
          <path d="M-84 0 C-92 -132 92 -132 84 0" stroke="#24222b" strokeWidth={13} fill="none" />
          {[-1, 1].map((s) => (yaw * s > 0.55 ? null : <rect key={s} x={s * 84 - 15 + yaw * 9} y={-28} width={30} height={60} rx={14} fill={c.accent} stroke={inks.edge(c.accent)} strokeWidth={inks.w} />))}
        </g>
      ) : null}
      {bare ? null : headgear(layer.accessory === 'helmet' || layer.outfit !== 'spacesuit' ? layer.accessory : 'helmet', { accent: c.accent, top: c.top, edge: inks.edge, w: inks.w, yaw, outfit: layer.outfit, eyeY, fx })}
      {!bare && layer.accessory === 'crown' ? <path d="M-58 -78 L-70 -146 L-34 -112 L0 -158 L34 -112 L70 -146 L58 -78 Q0 -94 -58 -78Z" fill="#ffc93c" stroke="#b67a10" strokeWidth={5} strokeLinejoin="round" /> : null}
      {!bare && layer.accessory === 'chef-hat' ? (
        <g fill={c.white} stroke={inks.edge('#d9d9e2')} strokeWidth={Math.max(3, inks.w)}>
          <path d="M-70 -84 C-124 -122 -92 -186 -44 -170 C-26 -210 34 -208 46 -170 C96 -184 122 -122 70 -84Z" />
          <path d="M-74 -96 Q0 -78 74 -96 L72 -54 Q0 -36 -72 -54Z" />
        </g>
      ) : null}
      {!bare && layer.accessory === 'party-hat' ? (
        <g>
          <path d="M-44 -86 L4 -196 L50 -86 Q4 -72 -44 -86Z" fill={c.accent} stroke={inks.edge(c.accent)} strokeWidth={Math.max(3, inks.w)} strokeLinejoin="round" />
          <path d="M-30 -112 L36 -112 M-16 -144 L22 -144" stroke={c.white} strokeWidth={8} />
          <circle cx={4} cy={-198} r={13} fill={c.white} />
        </g>
      ) : null}
      {f.tears ? (
        <g fill="#7fd0ff" opacity={0.95}>
          {[-1, 1].map((s) => {
            const x = fx(s * 34, 3);
            const top = eyeY + 8;
            return (
              <g key={s}>
                <path d={pathOf('M', x - 7, top, 'Q', x - 12 + s * 5, top + 34, x - 9 + s * 10, top + 74, 'L', x + 9 + s * 10, top + 74, 'Q', x + 12 + s * 5, top + 34, x + 7, top, 'Z')} opacity={0.7} />
                {[0, 1].map((i) => {
                  const k = (since * 1.6 + i / 2 + (s > 0 ? 0.25 : 0)) % 1;
                  return <ellipse key={i} cx={x + s * (12 + 34 * k)} cy={top + 60 + 90 * k * k} rx={6} ry={9} opacity={1 - k} />;
                })}
              </g>
            );
          })}
        </g>
      ) : null}
    </g>
  );
};

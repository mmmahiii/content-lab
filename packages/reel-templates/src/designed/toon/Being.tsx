/** A living thing, drawn: its own drawing as the body, a face that feels and talks, rubber arms
 *  with gloves and short legs with shoes. Where everything goes is worked out in alive.ts. */
import React from 'react';
import type { CharacterLayer, VisualStyle } from '../schema';
import type { Bones, Shape } from './acting';
import { Head, Shoe, type Colours, type Inks } from './Actor';
import { bonesAlive, placed, stanceOf, type Alive } from './alive';
import { headgear } from './Costumes';
import { Hand } from './Hand';
import { inkOf, Kit, sagging } from './kit';
import type { Frame } from './poses';
import { angleOf, clamp, limbLine, lit, lum, mix, shade, tube, turn, type Light, type Pt } from './rig';

/** A thing's face is worn by shapes no head has: hats sit on top of all of it. */
const hats = (layer: CharacterLayer, c: Colours, inks: Inks): React.ReactNode => {
  const name = layer.accessory ?? 'none';
  if (['none', 'glasses', 'sunglasses', 'earrings', 'backpack', 'medal', 'cape', 'scarf'].includes(name)) return null;
  if (name === 'headphones') return <><path d="M-84 0 C-92 -132 92 -132 84 0" stroke="#24222b" strokeWidth={13} fill="none" />{[-1, 1].map((s) => <rect key={s} x={s * 84 - 15} y={-28} width={30} height={60} rx={14} fill={c.accent} stroke={inks.edge(c.accent)} strokeWidth={inks.w} />)}</>;
  if (name === 'crown') return <path d="M-58 -78 L-70 -146 L-34 -112 L0 -158 L34 -112 L70 -146 L58 -78 Q0 -94 -58 -78Z" fill="#ffc93c" stroke="#b67a10" strokeWidth={5} strokeLinejoin="round" />;
  if (name === 'party-hat') return <><path d="M-44 -86 L4 -196 L50 -86 Q4 -72 -44 -86Z" fill={c.accent} stroke={inks.edge(c.accent)} strokeWidth={Math.max(3, inks.w)} strokeLinejoin="round" /><path d="M-30 -112 L36 -112 M-16 -144 L22 -144" stroke="#fff" strokeWidth={8} /><circle cx={4} cy={-198} r={13} fill="#fff" /></>;
  if (name === 'chef-hat') return <g fill="#fff" stroke={inks.edge('#d9d9e2')} strokeWidth={Math.max(3, inks.w)}><path d="M-70 -84 C-124 -122 -92 -186 -44 -170 C-26 -210 34 -208 46 -170 C96 -184 122 -122 70 -84Z" /><path d="M-74 -96 Q0 -78 74 -96 L72 -54 Q0 -36 -72 -54Z" /></g>;
  return headgear(name, { accent: c.accent, top: c.top, edge: inks.edge, w: inks.w, yaw: 0, outfit: undefined, eyeY: -6, fx: (x: number) => x });
};

/** The face of somebody who is being carried: a plant in someone's arms still looks and talks.
 *  Drawn in the thing's own units, from its base middle. */
export const CarriedFace: React.FC<{ layer: CharacterLayer; m: Shape; f: Frame; L: Light; inks: Inks; index: number; since: number }> = ({ layer, m, f, L, inks, index, since }) => {
  const being = m.being;
  if (!being) return null;
  const still = { ...f, hip: 0, tilt: 0, lean: 0, drop: 0, curl: 0, sat: 0 };
  const [x, y] = stanceOf(still, being).base;
  const under = lit(being.under, L);
  const c: Colours = { skin: under, hair: under, top: under, bottom: under, accent: under, white: '#fffdf6', shoe: under };
  return (
    <g transform={`scale(${(1 / being.s).toFixed(4)}) translate(${(-x).toFixed(1)} ${(-y).toFixed(1)})`}>
      <Head layer={layer} f={still} b={bonesAlive(still, m, being)} m={m} L={L} c={c} inks={inks} sway={0} index={index} face="big" fw={1.15} since={since} bare />
    </g>
  );
};

export const BeingBody: React.FC<{ layer: CharacterLayer; being: Alive; f: Frame; b: Bones; m: Shape; L: Light; inks: Inks; index: number; held?: (angle: number) => React.ReactNode; since: number; style: VisualStyle; flip: number }> = ({ layer, being, f, b, m, L, inks, index, held, since, style, flip }) => {
  const st = stanceOf(f, being);
  const under = lit(being.under, L);
  // Dark limbs read against most rooms; a dark thing gets pale ones.
  const limbColour = lum(under) < 0.13 ? mix(under, '#cfc6da', 0.55) : mix(shade(under, 0.3), style.ink ?? '#231b2e', 0.72);
  const glove = lit('#fffdf6', L);
  const shoe = lit(layer.shoe_color ?? layer.accent ?? '#ff6b5e', L);
  const c: Colours = { skin: under, hair: under, top: under, bottom: under, accent: lit(layer.accent ?? '#ffd43b', L), white: glove, shoe };
  const thick = clamp(being.w * 0.085, 17, 25);
  const line = { edge: inks.edge, w: inks.w / Math.max(0.8, m.tall ** 0.6) };
  const limb = (from: Pt, by: Pt, to: Pt, key: string) => {
    const q = tube(limbLine(from, by, to, 0.7), thick, thick * 0.92, L.from);
    const halo = lum(limbColour) < 0.4 ? '#ffffff' : '#1b1420';
    return (
      <g key={key}>
        <path d={q.body} fill="none" stroke={halo} strokeWidth={6} strokeLinejoin="round" opacity={0.28} />
        <path d={q.body} fill={limbColour} />
        <path d={q.rim} fill="#ffffff" opacity={0.2} />
      </g>
    );
  };
  const arm = (s: Pt, e: Pt, p: Pt, wrist: number, firm: Pt, kind: Frame['handL'], key: string, holds?: (angle: number) => React.ReactNode) => {
    const dir = angleOf(e, p);
    const at: Pt = [p[0] - Math.cos((dir * Math.PI) / 180) * 21, p[1] - Math.sin((dir * Math.PI) / 180) * 21];
    const loose = dir - 90 + wrist;
    const angle = loose + ((((firm[0] - loose) % 360) + 540) % 360 - 180) * firm[1];
    const palm = turn([at[0], at[1] + 20], at, angle);
    return (
      <g key={key}>
        {limb(s, e, at, 'limb')}
        {holds ? <g transform={`translate(${palm[0].toFixed(1)} ${palm[1].toFixed(1)})`}>{holds(angle)}</g> : null}
        <Hand at={at} angle={angle} kind={kind} mirror={key === 'l' && p[1] < s[1] - 20} skin={glove} dark={shade(glove, 0.16)} line={inks.edge('#d9d3df')} lw={Math.max(3, line.w)} up={180 - angle} size={1.12} />
      </g>
    );
  };
  const arms = being.limbs !== 'none';
  const left = arms ? arm(b.sL, b.eL, b.pL, f.wL, [f.oL, f.kL], f.handL, 'l') : null;
  const right = arms ? arm(b.sR, b.eR, b.pR, f.wR, [f.oR, f.kR], f.handR, 'r', held) : null;
  const leg = (hip: Pt, knee: Pt, foot: Pt, a: number, far: boolean) => (
    <g key={far ? 'll' : 'lr'}>
      {limb(hip, knee, [foot[0], foot[1] + 4], 'limb')}
      <Shoe at={foot} angle={a} fill={shoe} inks={line} far={far} sole="#fffdf6" />
    </g>
  );
  const kit = new Kit({ t: since, light: L, ink: { ...inkOf(style), w: inkOf(style).w / (being.s * m.tall) ** 0.8 }, colors: layer.colors, on: being.thing.lit ? 1 : 0, says: layer.says, sag: clamp(sagging(layer, since) + 0.5 * clamp(-f.smile - 0.1, 0, 1) - 0.22 * f.wide, -0.25, 1), seed: index, id: `be${index}`, mirrored: flip < 0, plain: true });
  const top = placed(st, [being.face.x * 0.4, -being.h]);
  const hat = hats(layer, c, line);
  const brim = clamp(being.w / 175, 0.45, 1.5);
  return (
    <g>
      {being.limbs === 'all' ? <>{leg(b.hipL, b.kL, b.aL, f.aL, true)}{leg(b.hipR, b.kR, b.aR, f.aR, false)}</> : null}
      {f.front ? null : left}
      <g transform={`translate(${st.base[0].toFixed(1)} ${st.base[1].toFixed(1)}) rotate(${st.angle.toFixed(2)}) scale(${(st.sx * being.s).toFixed(4)} ${(st.sy * being.s).toFixed(4)})`}>{being.thing.draw(kit)}</g>
      <Head layer={layer} f={{ ...f, gx: f.gx * 1.1 }} b={b} m={m} L={L} c={c} inks={line} sway={0} index={index} face="big" fw={1.15} since={since} bare />
      {hat ? <g transform={`translate(${top[0].toFixed(1)} ${top[1].toFixed(1)}) rotate(${st.angle.toFixed(1)}) scale(${brim.toFixed(3)}) translate(0 84)`}>{hat}</g> : null}
      {f.front ? left : null}
      {right}
    </g>
  );
};

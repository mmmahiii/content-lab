/**
 * What people wear when a story leaves the everyday: space suits, armour, capes, wizard robes,
 * and everything that goes on a head. Torso pieces are drawn in the torso's own space
 * (x -60..60 across the shoulders, y 0 shoulders .. 200 hips), headgear in the head's.
 */
import React from 'react';
import { mix, shade, tintUp } from './rig';

export const COSTUMES = ['spacesuit', 'superhero', 'armour', 'robe', 'gown', 'uniform', 'football-kit', 'hi-vis', 'scrubs', 'ninja', 'tuxedo', 'turtleneck', 'vest'];
export const HEADGEAR = ['helmet', 'closed-helmet', 'hard-hat', 'cowboy-hat', 'wizard-hat', 'witch-hat', 'santa-hat', 'top-hat', 'pirate-hat', 'graduation-cap', 'detective-hat', 'sun-hat', 'headband', 'eye-mask', 'headset', 'flower-crown', 'bow', 'halo', 'horns', 'horned-helmet', 'cat-ears', 'cowl', 'full-mask', 'web-mask', 'monster-mask'];
/** One cloth from neck to ankle. */
/** Steel, unless somebody's armour is known for its colour. */
const painted = (hex: string): boolean => {
  const n = /^#([0-9a-f]{6})$/i.exec(hex);
  if (!n) return false;
  const v = [0, 2, 4].map((i) => parseInt(n[1]!.slice(i, i + 2), 16));
  return Math.max(...v) - Math.min(...v) > 90;
};
const WHOLE: Record<string, (top: string) => string> = {
  spacesuit: (t) => mix('#f2f4f9', t, 0.1),
  armour: (t) => (painted(t) ? t : mix('#aeb9c6', t, 0.1)),
  superhero: (t) => t,
  ninja: (t) => mix('#23232e', t, 0.22),
  scrubs: (t) => t,
};
export const wholeSuit = (outfit: string | undefined, top: string): string | undefined => WHOLE[outfit ?? '']?.(top);
export const LONG_SLEEVED = ['spacesuit', 'superhero', 'armour', 'robe', 'uniform', 'ninja', 'tuxedo', 'turtleneck', 'hi-vis'];
/** A robe with this belt is a traveller's, not a wizard's: no gold stars on it. Written by explain.py. */
export const PLAIN_BELT = '#7a5a3a';
export const TO_THE_FLOOR = new Set(['robe', 'gown']);

interface Cut {
  c: { skin: string; hair: string; top: string; bottom: string; accent: string; white: string };
  fill: string;
  line: string;
  edge: (fill: string) => string;
  thin: number;
  x: (v: number) => number;
  waist: number;
  hem: number;
  bottom: number;
  /** false: nothing on the chest. */
  badge?: boolean;
}

export function costume(outfit: string, { c, fill, line, edge, thin, x, waist, hem, bottom, badge = true }: Cut): React.ReactNode {
  const seam = { stroke: line, strokeWidth: thin, strokeLinecap: 'round' as const, strokeLinejoin: 'round' as const, fill: 'none' };
  const belt = (col: string, buckle?: string) => (
    <g>
      <path d={`M${-waist - 1} 160 Q0 174 ${waist + 1} 160 L${hem + 4} 186 Q0 200 ${-hem - 4} 186Z`} fill={col} stroke={edge(col)} strokeWidth={thin * 0.8} strokeLinejoin="round" />
      {buckle ? <rect x={-15} y={164} width={30} height={26} rx={5} fill={buckle} stroke={edge(buckle)} strokeWidth={thin * 0.7} /> : null}
    </g>
  );
  switch (outfit) {
    case 'spacesuit':
      return (
        <g>
          <path d={`M${-x(74)} 30 Q0 46 ${x(74)} 30 M${-waist} 150 Q0 166 ${waist} 150`} stroke={shade(fill, 0.13)} strokeWidth={9} fill="none" />
          <rect x={-x(38)} y={52} width={x(76)} height={72} rx={12} fill={shade(fill, 0.07)} stroke={line} strokeWidth={thin} />
          <circle cx={-x(20)} cy={74} r={9} fill={c.accent} stroke={edge(c.accent)} strokeWidth={thin * 0.6} />
          <circle cx={x(4)} cy={74} r={7} fill="#5ad1ff" />
          <path d={`M${-x(26)} 102 h${x(30)} M${x(14)} 100 v-12 M${x(24)} 100 v-22`} stroke={line} strokeWidth={5} strokeLinecap="round" />
          <path d={`M${x(38)} 88 C${x(66)} 92 ${x(66)} 130 ${x(46)} 150`} stroke={shade(c.accent, 0.05)} strokeWidth={9} fill="none" strokeLinecap="round" />
          <path d="M-46 -40 Q0 -8 46 -40 L50 -14 Q0 18 -50 -14Z" fill={mix(fill, '#8894a8', 0.35)} stroke={line} strokeWidth={thin} strokeLinejoin="round" />
          {belt(shade(fill, 0.12))}
        </g>
      );
    case 'superhero':
      return (
        <g>
          {badge ? (
            <>
              <path d="M-32 32 H32 L40 56 L0 108 L-40 56Z" fill={c.accent} stroke={edge(c.accent)} strokeWidth={thin} strokeLinejoin="round" />
              <path d="M0 40 L7 58 L26 58 L11 69 L16 87 L0 76 L-16 87 L-11 69 L-26 58 L-7 58Z" fill={fill} />
            </>
          ) : null}
          <path d={`M${-hem} 184 L${-x(20)} 224 L0 238 L${x(20)} 224 L${hem} 184Z`} fill={c.accent} stroke={edge(c.accent)} strokeWidth={thin * 0.8} strokeLinejoin="round" />
          {belt(tintUp(c.accent, 0.35), tintUp(c.accent, 0.7))}
          {badge ? <path d="M-44 -38 Q0 -4 44 -38 L52 -18 Q0 22 -52 -18Z" fill={c.accent} stroke={edge(c.accent)} strokeWidth={thin} strokeLinejoin="round" /> : null}
        </g>
      );
    case 'armour':
      return (
        <g>
          <path d={`M${-x(70)} 4 Q0 34 ${x(70)} 4 L${x(62)} 104 Q0 142 ${-x(62)} 104Z`} fill={tintUp(fill, 0.22)} stroke={line} strokeWidth={thin} strokeLinejoin="round" />
          <path d={`M0 22 V124`} {...seam} />
          <path d={`M${-x(44)} 26 Q${-x(50)} 66 ${-x(40)} 100`} stroke="#ffffff" strokeWidth={9} opacity={0.55} fill="none" strokeLinecap="round" />
          {[128, 154, 180].map((y) => <path key={y} d={`M${-waist} ${y} Q0 ${y + 16} ${waist} ${y}`} {...seam} />)}
          <path d={`M${-hem - 6} 196 L${-x(38)} 268 L${-x(6)} 214Z M${hem + 6} 196 L${x(38)} 268 L${x(6)} 214Z`} fill={shade(fill, 0.06)} stroke={line} strokeWidth={thin} strokeLinejoin="round" />
          {[-1, 1].map((s) => <path key={s} d={`M${s * x(44)} -30 C${s * x(80)} -46 ${s * x(108)} -8 ${s * x(92)} 34 Q${s * x(66)} 16 ${s * x(44)} -30Z`} fill={painted(fill) ? c.accent : tintUp(fill, 0.12)} stroke={line} strokeWidth={thin} strokeLinejoin="round" />)}
          <path d="M-30 -52 Q0 -34 30 -52 L34 -22 Q0 0 -34 -22Z" fill={shade(fill, 0.1)} stroke={line} strokeWidth={thin} strokeLinejoin="round" />
          {belt(painted(fill) ? c.accent : '#7a4b2b', '#ffc93c')}
        </g>
      );
    case 'robe':
      return (
        <g>
          <path d={`M-26 -34 L0 70 L26 -34 Q0 -12 -26 -34Z`} fill={shade(c.bottom, 0.02)} />
          <path d={`M-30 -40 L-52 -8 L0 96 L52 -8 L30 -40 L0 72Z`} fill={shade(fill, 0.12)} stroke={line} strokeWidth={thin} strokeLinejoin="round" />
          <path d={`M0 96 V${bottom + 4}`} {...seam} />
          <path d={`M${-waist - 4} 148 Q0 166 ${waist + 4} 148 L${waist + 6} 168 Q0 186 ${-waist - 6} 168Z M8 172 L22 262 L38 258 L20 170Z`} fill={c.accent} stroke={edge(c.accent)} strokeWidth={thin * 0.8} strokeLinejoin="round" />
          {c.accent !== PLAIN_BELT && [[-58, 300], [44, 340], [-24, 390], [70, 260], [-78, 420]].map(([sx, sy], i) => <path key={i} d="M0 -13L4 -4L13 0L4 4L0 13L-4 4L-13 0L-4 -4Z" transform={`translate(${sx} ${sy})`} fill={c.accent} opacity={0.85} />)}
        </g>
      );
    case 'gown':
      return (
        <g>
          <path d="M-28 -30 Q0 40 28 -30 Q0 -14 -28 -30Z" fill={c.skin} />
          <path d={`M${-x(52)} 126 Q0 146 ${x(52)} 126 L${x(54)} 148 Q0 168 ${-x(54)} 148Z`} fill={c.accent} stroke={edge(c.accent)} strokeWidth={thin * 0.7} />
          <path d="M-30 170 Q-60 320 -92 440 M0 172 Q4 320 0 452 M30 170 Q60 320 92 440" stroke={shade(fill, 0.14)} strokeWidth={6} fill="none" strokeLinecap="round" />
          <path d="M-18 220 l4 8 8 4 -8 4 -4 8 -4 -8 -8 -4 8 -4Z M40 300 l4 8 8 4 -8 4 -4 8 -4 -8 -8 -4 8 -4Z M-56 360 l4 8 8 4 -8 4 -4 8 -4 -8 -8 -4 8 -4Z" fill="#ffffff" opacity={0.6} />
        </g>
      );
    case 'uniform':
      return (
        <g>
          <path d="M-24 -40 L0 -8 L-30 10 L-40 -22Z M24 -40 L0 -8 L30 10 L40 -22Z" fill={tintUp(fill, 0.2)} stroke={line} strokeWidth={thin} strokeLinejoin="round" />
          <path d="M-8 -10 L8 -10 L5 4 L11 104 L0 118 L-11 104 L-5 4Z" fill={shade(fill, 0.3)} />
          <path d={`M${x(20)} 40 h${x(30)} v28 l${-x(15)} 8 l${-x(15)} -8Z M${-x(50)} 40 h${x(30)} v28 l${-x(15)} 8 l${-x(15)} -8Z`} fill={shade(fill, 0.08)} stroke={line} strokeWidth={thin * 0.8} strokeLinejoin="round" />
          <path d={`M${-x(35)} 14 l7 -8 7 8 -3 12 h-8Z`} fill="#ffc93c" stroke="#b67a10" strokeWidth={3} />
          {[-1, 1].map((s) => <path key={s} d={`M${s * x(40)} -22 L${s * x(72)} -10 L${s * x(70)} 6 L${s * x(38)} -8Z`} fill={c.accent} stroke={edge(c.accent)} strokeWidth={thin * 0.7} strokeLinejoin="round" />)}
          {belt('#2a2630', '#ffc93c')}
        </g>
      );
    case 'football-kit':
      return (
        <g>
          <path d="M-30 -31 L0 14 L30 -31 Q0 -8 -30 -31Z" fill={c.accent} />
          <path d={`M${-x(76)} 12 L${-x(56)} 210 M${x(76)} 12 L${x(56)} 210`} stroke={c.accent} strokeWidth={13} fill="none" />
          <text x={0} y={126} textAnchor="middle" fontFamily="'Archivo Black', Anton, sans-serif" fontWeight={900} fontSize={82} fill={c.accent}>9</text>
        </g>
      );
    case 'hi-vis':
      return (
        <g>
          <path d={`M-28 -34 L${-x(74)} 14 L${-waist} 158 L${-hem} ${bottom} H-10 L-8 60Z M28 -34 L${x(74)} 14 L${waist} 158 L${hem} ${bottom} H10 L8 60Z`} fill="#ff9d2e" stroke={edge('#ff9d2e')} strokeWidth={thin} strokeLinejoin="round" />
          <path d={`M${-x(50)} -6 L${-x(42)} ${bottom} M${x(50)} -6 L${x(42)} ${bottom}`} stroke="#eef7ff" strokeWidth={13} />
          <path d={`M${-waist + 3} 132 H-10 M10 132 H${waist - 3}`} stroke="#eef7ff" strokeWidth={17} />
        </g>
      );
    case 'scrubs':
      return (
        <g>
          <path d="M-28 -31 L0 40 L28 -31 Q0 -12 -28 -31Z" fill={c.skin} />
          <path d="M-32 -36 L0 46 L32 -36" stroke={shade(fill, 0.16)} strokeWidth={11} fill="none" strokeLinejoin="round" />
          <path d={`M${x(18)} 62 h${x(32)} v32 h${-x(32)}Z`} fill={shade(fill, 0.07)} stroke={line} strokeWidth={thin * 0.8} />
          <path d="M-40 -30 C-54 40 -34 66 -22 84 M40 -30 C50 20 30 40 20 60" stroke="#39414f" strokeWidth={7} fill="none" strokeLinecap="round" />
          <circle cx={-20} cy={94} r={12} fill="#c9d3df" stroke="#39414f" strokeWidth={5} />
        </g>
      );
    case 'ninja':
      return (
        <g>
          <path d="M-34 -36 L22 96 M34 -36 L-22 96" stroke={shade(fill, 0.35)} strokeWidth={13} fill="none" />
          <path d={`M${-waist - 2} 142 Q0 158 ${waist + 2} 142 L${waist + 4} 170 Q0 186 ${-waist - 4} 170Z M-16 172 L-38 250 L-20 252 L0 178Z`} fill={c.accent} stroke={edge(c.accent)} strokeWidth={thin * 0.8} strokeLinejoin="round" />
        </g>
      );
    case 'tuxedo':
      return (
        <g>
          <path d="M-28 -30 L0 104 L28 -30 Q0 -14 -28 -30Z" fill={c.white} />
          {[36, 62].map((y) => <circle key={y} cx={0} cy={y} r={4.5} fill="#23202a" />)}
          <path d="M-28 -36 C-60 0 -54 60 0 116 L0 94 L-20 -26Z M28 -36 C60 0 54 60 0 116 L0 94 L20 -26Z" fill={shade(fill, 0.22)} stroke={line} strokeWidth={thin} strokeLinejoin="round" />
          <path d="M0 -10 L-28 -26 V8Z M0 -10 L28 -26 V8Z" fill={c.accent} stroke={edge(c.accent)} strokeWidth={thin * 0.8} strokeLinejoin="round" />
          <path d={`M0 116 V${bottom + 6}`} {...seam} />
          <circle cx={9} cy={136} r={5} fill={line} />
        </g>
      );
    case 'turtleneck':
      return (
        <g>
          <path d="M-27 -70 Q0 -56 27 -70 L31 -26 Q0 -6 -31 -26Z" fill={shade(fill, 0.07)} stroke={line} strokeWidth={thin} strokeLinejoin="round" />
          <path d="M-28 -46 Q0 -32 28 -46" {...seam} opacity={0.5} />
        </g>
      );
    case 'vest':
      return (
        <g>
          <path d="M-24 -30 L0 78 L24 -30 Q0 -14 -24 -30Z" fill={mix(c.white, c.accent, 0.05)} />
          <path d={`M-26 -32 L0 80 L26 -32 M0 80 V${bottom}`} {...seam} strokeWidth={thin * 1.2} />
          {[108, 144, 180].map((y) => <circle key={y} cx={10} cy={y} r={5} fill={c.accent} />)}
        </g>
      );
  }
  return null;
}

/** Hangs from the shoulders and swings behind them. */
export const Cape: React.FC<{ l: [number, number]; r: [number, number]; sway: number; fill: string; edge: string; w: number; t: number }> = ({ l, r, sway, fill, edge, w, t }) => {
  const drift = clampSway(sway) * 1.6;
  const wave = (n: number) => 9 * Math.sin(t * 2.4 + n);
  const y = (l[1] + r[1]) / 2;
  const [a, b] = [l[0] - 16, r[0] + 16];
  const low = y + 392;
  const d = `M${a} ${y - 12} C${a - 26 + drift * 0.4} ${y + 120} ${a - 34 + drift} ${y + 260} ${a - 52 + drift + wave(0)} ${low} Q${a + 6 + drift} ${low - 26 + wave(1)} ${(a + b) / 2 + drift} ${low + 8} Q${b - 6 + drift} ${low - 26 + wave(2)} ${b + 52 + drift + wave(3)} ${low} C${b + 34 + drift} ${y + 260} ${b + 26 + drift * 0.4} ${y + 120} ${b} ${y - 12}Z`;
  return (
    <g>
      <path d={d} fill={shade(fill, 0.1)} stroke={edge} strokeWidth={w * 1.4} strokeLinejoin="round" />
      <path d={`M${(a + b) / 2 - 34} ${y + 60} Q${(a + b) / 2 - 44 + drift * 0.6} ${y + 240} ${(a + b) / 2 - 48 + drift} ${low - 24} M${(a + b) / 2 + 34} ${y + 60} Q${(a + b) / 2 + 46 + drift * 0.6} ${y + 240} ${(a + b) / 2 + 52 + drift} ${low - 22}`} stroke={shade(fill, 0.26)} strokeWidth={7} fill="none" strokeLinecap="round" />
    </g>
  );
};
const clampSway = (v: number) => Math.max(-60, Math.min(60, v));

/** Hats and the rest, in the head's space: the skull is about 80 wide each side, its top at -92. */
export function headgear(kind: string | undefined, o: { accent: string; top: string; edge: (fill: string) => string; w: number; yaw: number; outfit?: string; eyeY: number; fx: (x: number, deep?: number) => number }): React.ReactNode {
  const line = (f: string) => ({ fill: f, stroke: o.edge(f), strokeWidth: Math.max(3, o.w), strokeLinejoin: 'round' as const });
  const lean = o.yaw * 6;
  switch (kind) {
    case 'helmet':
      if (o.outfit === 'spacesuit')
        return (
          <g>
            <path d="M-118 34 A124 124 0 1 1 118 34 Q104 96 60 112 H-60 Q-104 96 -118 34Z" fill="#bfe6ff" opacity={0.1} />
            <path d="M-118 34 A124 124 0 1 1 118 34 Q104 96 60 112 H-60 Q-104 96 -118 34Z" fill="none" stroke={o.edge('#dfe7f2')} strokeWidth={Math.max(4, o.w * 1.3)} />
            <path d="M-92 -40 Q-74 -98 -22 -112" stroke="#ffffff" strokeWidth={13} strokeLinecap="round" fill="none" opacity={0.75} />
            <path d="M-99 4 Q-101 -8 -98 -18" stroke="#ffffff" strokeWidth={13} strokeLinecap="round" fill="none" opacity={0.75} />
            <path d="M70 104 Q0 128 -70 104 L-64 86 Q0 106 64 86Z" {...line('#d3dbe7')} />
          </g>
        );
      if (o.outfit === 'armour' && painted(o.top))
        return (
          // Its owner's own helmet, with the mask pushed up.
          <g>
            <path d="M-88 8 C-94 -76 -52 -110 0 -112 C52 -110 94 -76 88 8 L70 24 L60 -26 H-60 L-70 24Z" {...line(o.top)} />
            <path d="M-58 -34 C-62 -84 -32 -104 0 -105 C32 -104 62 -84 58 -34 L34 -44 H-34Z" {...line(o.accent)} />
            <path d="M-34 -66 L-10 -60 M34 -66 L10 -60" stroke={o.edge(o.accent)} strokeWidth={8} strokeLinecap="round" fill="none" />
          </g>
        );
      if (o.outfit === 'armour')
        return (
          <g>
            <path d="M-88 8 C-94 -76 -52 -110 0 -112 C52 -110 94 -76 88 8 L70 24 L60 -26 H-60 L-70 24Z" {...line('#b4bfcc')} />
            <path d="M-66 -40 Q-52 -88 -14 -98" stroke="#ffffff" strokeWidth={9} strokeLinecap="round" fill="none" opacity={0.6} />
            <path d={`M-8 -104 C-10 -168 60 -190 92 -150 C64 -152 38 -138 20 -102Z`} {...line(o.accent)} />
          </g>
        );
      if (o.outfit === 'superhero')
        // Down over the ears, open at the face. The other one is for a bike.
        return (
          <g>
            <path d="M-92 40 C-104 -84 -56 -130 0 -130 C56 -130 104 -84 92 40 Q86 62 66 58 L60 -20 Q0 -52 -60 -20 L-66 58 Q-86 62 -92 40Z" {...line(o.accent)} />
            <path d="M-13 -128 L-10 -40 H10 L13 -128Z" fill={shade(o.accent, 0.25)} />
          </g>
        );
      return (
        <g>
          <path d="M-90 -28 C-92 -104 -46 -126 2 -126 C54 -126 94 -98 92 -28 Q0 -56 -90 -28Z" {...line(o.accent)} />
          <path d="M-46 -106 Q-60 -78 -58 -46 M0 -122 V-52 M46 -106 Q60 -78 58 -46" stroke={shade(o.accent, 0.25)} strokeWidth={10} strokeLinecap="round" fill="none" />
        </g>
      );
    case 'closed-helmet':
      // The mask down: a face plate with lit eyes over the whole face.
      return (
        <g>
          <path d="M-92 14 C-98 -82 -56 -118 0 -120 C56 -118 98 -82 92 14 C90 66 58 104 0 108 C-58 104 -90 66 -92 14Z" {...line(o.top)} />
          <path d={`M${o.fx(-62, 5)} -44 L${o.fx(-30, 7)} -66 L${o.fx(0, 8)} -46 L${o.fx(30, 7)} -66 L${o.fx(62, 5)} -44 L${o.fx(60, 5)} 34 L${o.fx(34, 7)} 88 H${o.fx(-34, 7)} L${o.fx(-60, 5)} 34Z`} {...line(o.accent)} />
          {[-1, 1].map((s) => <path key={s} d={`M${o.fx(s * 50, 6)} ${o.eyeY - 13} L${o.fx(s * 14, 8)} ${o.eyeY - 3} L${o.fx(s * 14, 8)} ${o.eyeY + 9} L${o.fx(s * 48, 6)} ${o.eyeY + 9}Z`} fill="#d9fbff" stroke={o.edge(o.accent)} strokeWidth={Math.max(3, o.w)} strokeLinejoin="round" />)}
          <path d={`M${o.fx(-22, 8)} 58 H${o.fx(22, 8)}`} stroke={o.edge(o.accent)} strokeWidth={6} strokeLinecap="round" fill="none" />
        </g>
      );
    case 'hard-hat':
      return (
        <g>
          <path d="M-84 -44 C-84 -112 -42 -132 0 -132 C42 -132 84 -112 84 -44Z" {...line('#ffc02e')} />
          <path d="M-18 -130 L-14 -48 H14 L18 -130Z" {...line('#ffd35c')} />
          <path d={`M-100 -48 Q0 -72 100 -48 Q${116 + lean} -34 104 -30 Q0 -52 -104 -30 Q-116 -34 -100 -48Z`} {...line('#ffc02e')} />
        </g>
      );
    case 'cowboy-hat':
      return (
        <g>
          <path d="M-58 -70 C-66 -150 -40 -168 -18 -150 Q0 -138 18 -150 C40 -168 66 -150 58 -70Z" {...line('#a86b3a')} />
          <path d="M-60 -84 Q0 -64 60 -84 L58 -66 Q0 -46 -58 -66Z" fill={shade('#a86b3a', 0.35)} />
          <path d="M-148 -84 C-110 -40 -60 -58 0 -58 C60 -58 110 -40 148 -84 C136 -28 70 -30 0 -30 C-70 -30 -136 -28 -148 -84Z" {...line('#a86b3a')} />
        </g>
      );
    case 'wizard-hat':
    case 'witch-hat': {
      const col = kind === 'witch-hat' ? '#2d2438' : o.top;
      return (
        <g>
          <path d="M-66 -62 C-46 -130 -22 -188 28 -236 C52 -252 74 -232 66 -212 C40 -210 48 -130 66 -62 Q0 -40 -66 -62Z" {...line(col)} />
          <path d="M-62 -84 Q0 -62 60 -86 L66 -62 Q0 -40 -66 -62Z" fill={kind === 'witch-hat' ? '#8d5bd1' : o.accent} />
          {kind === 'wizard-hat' ? [[-8, -112, 1], [24, -156, 0.8], [-18, -150, 0.6]].map(([x, y, s], i) => <path key={i} d="M0 -14L4 -4L14 0L4 4L0 14L-4 4L-14 0L-4 -4Z" transform={`translate(${x} ${y}) scale(${s})`} fill={o.accent} />) : null}
          <path d="M-142 -48 Q0 -92 142 -48 Q0 -14 -142 -48Z M-66 -62 Q0 -40 66 -62" {...line(col)} />
        </g>
      );
    }
    case 'santa-hat':
      return (
        <g>
          <path d="M-76 -66 C-66 -150 20 -176 88 -118 C108 -100 112 -70 108 -44 C92 -74 72 -88 60 -84 L76 -66Z" {...line('#e23b3b')} />
          <path d="M-88 -78 Q0 -104 88 -78 Q104 -64 90 -46 Q0 -70 -90 -46 Q-104 -64 -88 -78Z" {...line('#ffffff')} />
          <circle cx={108} cy={-36} r={20} {...line('#ffffff')} />
        </g>
      );
    case 'top-hat':
      return (
        <g>
          <path d="M-58 -72 L-66 -194 Q0 -210 66 -194 L58 -72Z" {...line('#26222e')} />
          <path d="M-60 -98 Q0 -84 60 -98 L58 -72 Q0 -58 -58 -72Z" fill={o.accent} />
          <path d="M-106 -72 Q0 -104 106 -72 Q0 -36 -106 -72Z M-58 -74 Q0 -60 58 -74" {...line('#26222e')} />
        </g>
      );
    case 'pirate-hat':
      return (
        <g>
          <path d="M-132 -46 C-108 -96 -66 -156 0 -158 C66 -156 108 -96 132 -46 Q0 -96 -132 -46Z" {...line('#2a2532')} />
          <circle cx={0} cy={-114} r={17} fill="#f5f2ea" />
          <path d="M-24 -88 L24 -72 M24 -88 L-24 -72" stroke="#f5f2ea" strokeWidth={8} strokeLinecap="round" />
          <circle cx={-6} cy={-116} r={4.5} fill="#2a2532" /><circle cx={8} cy={-116} r={4.5} fill="#2a2532" />
        </g>
      );
    case 'graduation-cap':
      return (
        <g>
          <path d="M-70 -96 V-52 Q0 -28 70 -52 V-96Z" {...line('#2b2f45')} />
          <path d="M0 -142 L126 -100 L0 -62 L-126 -100Z" {...line('#2b2f45')} />
          <path d="M0 -102 Q60 -96 92 -84 L94 -30" stroke={o.accent} strokeWidth={6} fill="none" strokeLinecap="round" />
          <path d="M86 -34 H102 L106 2 H82Z" fill={o.accent} />
        </g>
      );
    case 'detective-hat':
      return (
        <g>
          <path d="M-72 -58 C-76 -128 -30 -146 -10 -132 Q0 -126 12 -134 C40 -146 78 -122 72 -58Z" {...line('#6f5a44')} />
          <path d="M-74 -82 Q0 -60 74 -82 L73 -58 Q0 -36 -73 -58Z" fill={shade('#6f5a44', 0.4)} />
          <path d="M-118 -46 Q0 -86 118 -46 Q0 -26 -118 -46Z" {...line('#6f5a44')} />
        </g>
      );
    case 'sun-hat':
      return (
        <g>
          <path d="M-70 -58 C-70 -128 -34 -138 0 -138 C34 -138 70 -128 70 -58Z" {...line('#f3d08b')} />
          <path d="M-72 -80 Q0 -58 72 -80 L71 -58 Q0 -36 -71 -58Z" fill={o.accent} />
          <path d="M-150 -40 Q0 -92 150 -40 Q0 -20 -150 -40Z" {...line('#f3d08b')} />
        </g>
      );
    case 'headband':
      return <path d="M-83 -44 Q0 -66 83 -44 L81 -18 Q0 -40 -81 -18Z" {...line(o.accent)} />;
    case 'eye-mask':
      return (
        <path fillRule="evenodd" d={`M${o.fx(-31) - 58} ${o.eyeY - 30} Q${o.fx(0)} ${o.eyeY - 44} ${o.fx(31) + 58} ${o.eyeY - 30} Q${o.fx(31) + 48} ${o.eyeY + 38} ${o.fx(12)} ${o.eyeY + 20} Q${o.fx(0)} ${o.eyeY + 12} ${o.fx(-12)} ${o.eyeY + 20} Q${o.fx(-31) - 48} ${o.eyeY + 38} ${o.fx(-31) - 58} ${o.eyeY - 30}Z M${o.fx(-31, 7) - 24} ${o.eyeY} a24 21 0 1 0 48 0 a24 21 0 1 0 -48 0Z M${o.fx(31, 7) - 24} ${o.eyeY} a24 21 0 1 0 48 0 a24 21 0 1 0 -48 0Z`} {...line(o.accent)} />
      );
    case 'headset':
      return (
        <g>
          <path d="M-84 -6 C-88 -112 88 -112 84 -6" stroke="#2a2a36" strokeWidth={12} fill="none" />
          <rect x={-100} y={-26} width={28} height={52} rx={13} {...line('#3a3a4a')} />
          <rect x={72} y={-26} width={28} height={52} rx={13} {...line('#3a3a4a')} />
          <path d={`M86 24 Q84 62 ${o.fx(30, 10)} 62`} stroke="#2a2a36" strokeWidth={7} fill="none" strokeLinecap="round" />
          <circle cx={o.fx(28, 10)} cy={62} r={9} fill="#2a2a36" />
        </g>
      );
    case 'flower-crown':
      return (
        <g>
          <path d="M-82 -58 Q0 -92 82 -58" stroke="#5c9a4f" strokeWidth={11} fill="none" strokeLinecap="round" />
          {[[-70, -64, '#ff8fab'], [-38, -78, '#ffffff'], [0, -84, '#ffd166'], [38, -78, '#ff8fab'], [70, -64, '#ffffff']].map(([x, y, col], i) => (
            <g key={i} transform={`translate(${x} ${y})`}>{[0, 72, 144, 216, 288].map((r) => <ellipse key={r} rx={7.5} ry={11} cy={-11} transform={`rotate(${r})`} {...line(col as string)} strokeWidth={2} />)}<circle r={6.5} fill="#ffb52b" /></g>
          ))}
        </g>
      );
    case 'bow':
      return <g transform="translate(46 -84) rotate(18)"><path d="M0 0 C-14 -34 -52 -30 -48 0 C-52 30 -14 34 0 0 C14 -34 52 -30 48 0 C52 30 14 34 0 0Z" {...line(o.accent)} /><circle r={11} {...line(shade(o.accent, 0.1))} /></g>;
    case 'halo':
      return <g><ellipse cx={0} cy={-140} rx={62} ry={17} fill="none" stroke="#ffe08a" strokeWidth={13} /><ellipse cx={0} cy={-142} rx={62} ry={17} fill="none" stroke="#fff8dc" strokeWidth={4} /></g>;
    case 'horns':
      return <g><path d="M-62 -70 C-92 -96 -92 -130 -74 -148 C-74 -118 -54 -106 -34 -90Z" {...line('#d43c3c')} /><path d="M62 -70 C92 -96 92 -130 74 -148 C74 -118 54 -106 34 -90Z" {...line('#d43c3c')} /></g>;
    case 'horned-helmet':
      return (
        <g>
          {[-1, 1].map((s) => <path key={s} d={`M${s * 34} -92 C${s * 60} -122 ${s * 112} -138 ${s * 104} -214 C${s * 146} -146 ${s * 122} -84 ${s * 74} -62Z`} {...line(shade(o.accent, 0.06))} />)}
          <path d={`M-92 6 C-102 -78 -58 -116 0 -116 C58 -116 102 -78 92 6 L74 0 C72 -30 60 -46 44 -52 L${o.fx(0, 8)} -26 L-44 -52 C-60 -46 -72 -30 -74 0Z`} {...line(o.accent)} />
        </g>
      );
    case 'cowl':
      // A hero's hood: pointed ears, white eyes, and the mouth and chin left free to talk.
      return (
        <g>
          <path d="M-80 -56 L-72 -168 L-26 -104Z" {...line(o.accent)} />
          <path d="M80 -56 L72 -168 L26 -104Z" {...line(o.accent)} />
          <path d={`M-90 34 C-104 -76 -58 -116 0 -116 C58 -116 104 -76 90 34 Q84 62 62 70 L${o.fx(54, 6)} 26 Q${o.fx(28, 8)} 14 ${o.fx(0, 10)} 34 Q${o.fx(-28, 8)} 14 ${o.fx(-54, 6)} 26 L-62 70 Q-84 62 -90 34Z`} {...line(o.accent)} />
          {[-1, 1].map((s) => <path key={s} d={`M${o.fx(s * 52, 6)} ${o.eyeY - 18} L${o.fx(s * 13, 8)} ${o.eyeY - 2} Q${o.fx(s * 28, 7)} ${o.eyeY + 18} ${o.fx(s * 48, 6)} ${o.eyeY + 8}Z`} fill="#ffffff" stroke={o.edge(o.accent)} strokeWidth={4} strokeLinejoin="round" />)}
        </g>
      );
    case 'full-mask':
    case 'web-mask':
    case 'monster-mask': {
      // Pulled over the whole head: no hair, no mouth, only the eyes it is known by.
      const beast = kind === 'monster-mask';
      const seam = { stroke: shade(o.accent, 0.5), strokeWidth: 3.6, fill: 'none', strokeLinecap: 'round' as const };
      const [mx, my] = [o.fx(0, 10), o.eyeY + 22];
      return (
        <g>
          {beast ? <path d="M-78 -8 L-150 -62 L-84 34Z M78 -8 L150 -62 L84 34Z" {...line(o.accent)} /> : null}
          <path d="M-90 8 C-98 -80 -56 -118 0 -118 C56 -118 98 -80 90 8 C88 60 52 102 0 106 C-52 102 -88 60 -90 8Z" {...line(o.accent)} />
          {kind === 'web-mask' ? (
            <g {...seam}>
              {[-150, -115, -90, -65, -30, 0, 35, 90, 145, 180].map((deg) => {
                const r = (deg * Math.PI) / 180;
                return <path key={deg} d={`M${mx} ${my} L${Math.cos(r) * 84} ${-4 + Math.sin(r) * 100}`} />;
              })}
              {[0.36, 0.68].map((q) => <ellipse key={q} cx={mx * (1 - q)} cy={my * (1 - q) - 4 * q} rx={84 * q} ry={100 * q} />)}
            </g>
          ) : null}
          {[-1, 1].map((s) => (
            <path key={s} d={beast
              ? `M${o.fx(s * 58, 6)} ${o.eyeY - 24} L${o.fx(s * 12, 8)} ${o.eyeY + 2} Q${o.fx(s * 30, 7)} ${o.eyeY + 24} ${o.fx(s * 52, 6)} ${o.eyeY + 8}Z`
              : `M${o.fx(s * 60, 6)} ${o.eyeY - 30} Q${o.fx(s * 26, 7)} ${o.eyeY - 24} ${o.fx(s * 12, 8)} ${o.eyeY + 8} Q${o.fx(s * 34, 7)} ${o.eyeY + 34} ${o.fx(s * 56, 6)} ${o.eyeY + 12} Q${o.fx(s * 66, 6)} ${o.eyeY - 8} ${o.fx(s * 60, 6)} ${o.eyeY - 30}Z`}
            fill={beast ? '#ffe14d' : '#ffffff'} stroke="#16141c" strokeWidth={beast ? 5 : 9} strokeLinejoin="round" />
          ))}
          {beast ? <path d={`M${o.fx(-48, 6)} 38 Q${o.fx(0, 9)} 58 ${o.fx(48, 6)} 38 Q${o.fx(34, 7)} 88 ${o.fx(0, 9)} 90 Q${o.fx(-34, 7)} 88 ${o.fx(-48, 6)} 38Z`} fill="#fdfdf5" stroke="#16141c" strokeWidth={5} strokeLinejoin="round" /> : null}
          {beast ? <path d={`M${o.fx(-24, 7)} 50 V80 M${o.fx(0, 9)} 54 V88 M${o.fx(24, 7)} 50 V80`} stroke="#16141c" strokeWidth={4} /> : null}
        </g>
      );
    }
    case 'cat-ears':
      return <g><path d="M-78 -52 L-74 -134 L-22 -92Z" {...line(o.accent)} /><path d="M78 -52 L74 -134 L22 -92Z" {...line(o.accent)} /><path d="M-66 -78 L-65 -112 L-42 -92Z M66 -78 L65 -112 L42 -92Z" fill="#ffb3c1" /></g>;
  }
  return null;
}

/** Hands with fingers. Drawn from the wrist outwards (+y), in figure units. */
import React from 'react';
import type { HandShape } from './poses';

const ray = (x: number, y: number, deg: number, len: number, bend = 0) => {
  const a = ((90 + deg) * Math.PI) / 180;
  const b = ((90 + deg + bend) * Math.PI) / 180;
  const mx = x + Math.cos(a) * len * 0.55;
  const my = y + Math.sin(a) * len * 0.55;
  return `M${x} ${y}L${mx.toFixed(1)} ${my.toFixed(1)}L${(mx + Math.cos(b) * len * 0.45).toFixed(1)} ${(my + Math.sin(b) * len * 0.45).toFixed(1)}`;
};

interface Parts {
  palm: string;
  fingers: string;
  thumb: string;
  /** Creases drawn over the skin. */
  lines?: string;
}

const PALM = 'M-15 -4 C-19 8 -19 20 -14 27 C-6 33 8 33 14 27 C19 20 18 8 14 -4Z';
const BALL = 'M-16 -4 C-23 8 -22 26 -13 33 C-4 38 8 38 15 33 C23 25 22 8 15 -4Z';

/** `up` is the direction of "up" in the hand's own space, in degrees (0 = along the fingers). */
function shape(kind: HandShape, up: number): Parts {
  switch (kind) {
    case 'open':
      return { palm: PALM, fingers: ray(-11, 24, 20, 27) + ray(-4, 27, 7, 31) + ray(4, 27, -7, 30) + ray(11, 23, -21, 25), thumb: ray(13, 8, -58, 26, 20) };
    case 'flat':
      return { palm: PALM, fingers: ray(-10, 24, 4, 24) + ray(-3.5, 27, 1, 28) + ray(3.5, 27, -2, 27) + ray(10, 23, -5, 22), thumb: ray(12, 8, -28, 24, 14) };
    case 'fist':
    case 'grip':
      return { palm: BALL, fingers: '', thumb: ray(15, 9, 10, 20, 50), lines: 'M-9 34 V23 M-1 36 V24 M7 35 V24' };
    case 'point':
      return { palm: BALL, fingers: ray(9, 28, -4, 34), thumb: ray(14, 8, 14, 18, 50), lines: 'M-9 34 V24 M-1 36 V25' };
    case 'two':
      return { palm: BALL, fingers: ray(9, 28, -12, 35) + ray(0, 30, 10, 36), thumb: ray(13, 10, 24, 17, 50), lines: 'M-9 34 V24' };
    case 'three':
      return { palm: PALM, fingers: ray(10, 26, -16, 33) + ray(1, 28, 0, 36) + ray(-8, 26, 14, 33), thumb: ray(12, 12, 30, 16, 50) };
    case 'four':
      return { palm: PALM, fingers: ray(-11, 24, 18, 27) + ray(-4, 27, 6, 32) + ray(4, 27, -7, 31) + ray(11, 23, -19, 26), thumb: ray(11, 12, 34, 15, 50) };
    case 'thumb':
      return { palm: BALL, fingers: '', thumb: ray(6, 12, up, 34), lines: 'M-9 34 V23 M-1 36 V24 M7 35 V24' };
    case 'pinch':
      return { palm: PALM, fingers: ray(-10, 24, 10, 20, -40) + ray(-3, 26, 4, 23, -44) + ray(6, 26, -8, 27, 20), thumb: ray(13, 9, -28, 27, 34) };
    case 'relax':
    default:
      return { palm: PALM, fingers: ray(-9, 23, 6, 19, -18) + ray(-3, 26, 3, 22, -20) + ray(4, 26, -1, 21, -22) + ray(10, 22, -5, 17, -20), thumb: ray(13, 7, -22, 22, 18) };
  }
}

export const Hand: React.FC<{ at: [number, number]; angle: number; kind: HandShape; mirror?: boolean; skin: string; dark: string; line: string; lw: number; up: number; size?: number }> = ({ at, angle, kind, mirror, skin, dark, line, lw, up, size = 1 }) => {
  const p = shape(kind, mirror ? -up : up);
  const finger = 11.5;
  return (
    <g transform={`translate(${at[0].toFixed(1)} ${at[1].toFixed(1)}) rotate(${angle.toFixed(1)}) scale(${(mirror ? -1 : 1) * size} ${size})`} strokeLinecap="round" strokeLinejoin="round">
      {lw > 0 ? (
        <g data-ink stroke={line} fill={line}>
          <path d={p.palm} strokeWidth={lw * 2} />
          {p.fingers ? <path d={p.fingers} strokeWidth={finger + lw * 2} fill="none" /> : null}
          <path d={p.thumb} strokeWidth={finger + 1 + lw * 2} fill="none" />
        </g>
      ) : null}
      {p.fingers ? <path data-shape="" d={p.fingers} stroke={skin} strokeWidth={finger} fill="none" /> : null}
      <path d={p.palm} fill={skin} />
      <path d="M-15 -4 C-19 8 -19 20 -14 27 C-10 30 -6 31 -3 31 C-10 20 -9 8 -5 -4Z" fill={dark} opacity={0.35} />
      {p.lines ? <path d={p.lines} stroke={dark} strokeWidth={2.6} fill="none" /> : null}
      <path data-shade d={p.thumb} stroke={dark} strokeWidth={finger + 3.4} fill="none" opacity={0.5} />
      <path data-shape="" d={p.thumb} stroke={skin} strokeWidth={finger + 0.6} fill="none" />
    </g>
  );
};

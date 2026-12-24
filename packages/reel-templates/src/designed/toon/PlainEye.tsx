/** Eyes drawn the way the reel draws them: a stroke, a dot, an old cartoon oval or a googly ring. */
import React from 'react';
import { pathOf } from './rig';

/** Face styles whose eyes are too simple to have an iris. */
export const PLAIN_EYES = new Set(['dashes', 'simple', 'ovals', 'googly']);

export const PlainEye: React.FC<{ look: string; x: number; y: number; r: number; s: number; open: number; gx: number; gy: number; ink: string; skin: string; w: number }> = ({ look, x, y, r, s, open, gx, gy, ink, skin, w }) => {
  const cx = x + gx * r * 0.3;
  const cy = y + gy * r * 0.25;
  const lid = Math.max(0.2, Math.min(1, open));
  if (look === 'dashes') return <path d={pathOf('M', cx, cy - r * 0.5 * lid, 'v', r * lid)} stroke={ink} strokeWidth={Math.max(w * 1.7, r * 0.36)} strokeLinecap="round" fill="none" />;
  if (look === 'ovals') {
    const [rx, ry] = [r * 0.52, r * 1.12 * lid];
    return (
      <g data-ink>
        <ellipse cx={cx} cy={cy} rx={rx} ry={ry} fill={ink} />
        {open > 0.5 ? <path d={pathOf('M', cx + rx * 0.1, cy - ry * 0.1, 'L', cx + rx * 0.35, cy - ry * 1.02, 'L', cx + rx * 1.1, cy - ry * 0.5, 'Z')} fill={skin} /> : null}
      </g>
    );
  }
  if (look === 'googly') {
    const big = r * 1.2;
    return (
      <g data-ink>
        <ellipse cx={x} cy={y} rx={big} ry={big * lid} fill="#ffffff" stroke={ink} strokeWidth={w} />
        <circle cx={x + s * -2 + gx * big * 0.45} cy={y + gy * big * 0.4} r={Math.min(big * lid * 0.8, big * 0.36)} fill="#140d12" />
      </g>
    );
  }
  return (
    <g data-ink>
      <ellipse cx={cx} cy={cy} rx={r * 0.46} ry={Math.max(2.5, r * 0.58 * lid)} fill={ink} />
      {open > 0.5 ? <circle cx={cx + r * 0.13} cy={cy - r * 0.22} r={r * 0.15} fill="#fff" /> : null}
    </g>
  );
};

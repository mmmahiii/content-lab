/** Everything alive that is neither a bird nor on four legs: fish, insects, ghosts, robots. */
import React from 'react';
import { clamp, lerp, pathOf, tube, type Pt } from './rig';
import { down, oval, type Kit } from './kit';
import type { BeastPose, Other } from './creatures';
import type { BeastView } from './Beast';
import { PLAIN_EYES, PlainEye } from './PlainEye';
import { useVisualStyle } from '../Style';

const TAU = Math.PI * 2;
const sin = Math.sin;
const cos = Math.cos;

/** A pair of eyes that look, blink and feel, for faces too simple to need a skull. */
const Eyes: React.FC<{ k: Kit; x: number; y: number; gap: number; r: number; f: BeastPose; since: number; seed: number; iris?: string; one?: boolean }> = ({ k, x, y, gap, r, f, since, seed, iris = '#2a2024', one }) => {
  const blink = (since + 0.9 + seed * 0.61) % 3.6;
  const lid = Math.max(f.lid, blink < 0.15 ? sin((blink / 0.15) * Math.PI) : 0);
  const open = clamp(1 - lid, 0, 1);
  const look = useVisualStyle().face;
  const line = { stroke: '#1b1420', strokeLinecap: 'round' as const, fill: 'none', strokeWidth: Math.max(2.4, r * 0.2) };
  return (
    <>
      {(one ? [0] : [-1, 1]).map((s) => {
        const cx = x + s * gap;
        if (open < 0.18) return <path key={s} d={pathOf('M', cx - r, y, 'Q', cx, y + (f.smile > 0.6 && f.lid < 0.9 ? -r : r * 0.7), cx + r, y)} {...line} />;
        const ry = r * (0.3 + 0.75 * open) * (1 + 0.15 * f.wide);
        if (look && PLAIN_EYES.has(look)) return <PlainEye key={s} look={look} x={cx} y={y} r={r * 0.9} s={s} open={open} gx={f.gx} gy={f.gy} ink="#1b1420" skin="#ffffff" w={line.strokeWidth} />;
        return (
          <g key={s}>
            <ellipse cx={cx} cy={y} rx={r} ry={ry} fill="#fff" stroke="#1b1420" strokeWidth={line.strokeWidth * 0.8} />
            <circle cx={cx + f.gx * r * 0.36} cy={y + f.gy * r * 0.3} r={Math.min(ry, r) * 0.62} fill={iris} />
            <circle cx={cx + f.gx * r * 0.36 + r * 0.2} cy={y + f.gy * r * 0.3 - r * 0.2} r={r * 0.2} fill="#fff" />
            {Math.abs(f.knit) > 0.2 || f.brow > 0.3 ? <path d={pathOf('M', cx - (s || 1) * r, y - r * 1.4 - f.knit * r * 0.5 - f.brow * 5, 'L', cx + (s || 1) * r, y - r * 1.4 + f.knit * r * 0.4 - f.brow * 5)} {...line} strokeWidth={line.strokeWidth * 1.5} /> : null}
          </g>
        );
      })}
    </>
  );
};
const Grin: React.FC<{ x: number; y: number; w: number; f: BeastPose; teeth?: boolean }> = ({ x, y, w, f, teeth }) => {
  const c = f.smile * w * 0.62;
  if (f.open < 0.07) return <path d={pathOf('M', x - w, y - c * 0.6, 'Q', x, y + c, x + w, y - c * 0.6)} stroke="#1b1420" strokeWidth={Math.max(3, w * 0.14)} strokeLinecap="round" fill="none" />;
  const low = y + 8 + w * 1.3 * f.open;
  return (
    <>
      <path d={pathOf('M', x - w, y - c * 0.6, 'Q', x, y + c * 0.4, x + w, y - c * 0.6, 'C', x + w, low, x - w, low, x - w, y - c * 0.6, 'Z')} fill="#4a1220" stroke="#1b1420" strokeWidth={Math.max(3, w * 0.12)} strokeLinejoin="round" />
      {teeth ? <path d={pathOf('M', x - w * 0.6, y - c * 0.1, 'l', w * 0.16, w * 0.36, 'l', w * 0.16, -w * 0.32, 'M', x + w * 0.6, y - c * 0.1, 'l', -w * 0.16, w * 0.36, 'l', -w * 0.16, -w * 0.32)} fill="#fff" /> : null}
    </>
  );
};

export const Oddity: React.FC<BeastView & { c: Other }> = ({ c, k, f, coat, accent, since, gone, seed }) => {
  const [a, b, d, e] = [coat ?? c.colours[0], accent ?? c.colours[1], coat ? down(coat, 0.3) : c.colours[2], c.colours[3]];
  const w = c.w;
  const h = c.h;
  const beat = sin(since * Math.max(1, f.tailHz) * TAU * 0.6 + seed);
  const step = sin(gone / 14);
  const face = { k, f, since, seed };
  const roll = `rotate(${(f.spin + f.tilt * 0.5).toFixed(2)} 0 ${(-h / 2).toFixed(1)}) scale(${(1 - f.squash * 0.6).toFixed(4)} ${(1 + f.squash).toFixed(4)})`;
  let art: React.ReactNode;
  switch (c.family) {
    case 'fish': {
      const y = -h / 2;
      const body = pathOf('M', w * 0.46, y, 'C', w * 0.3, y - h * 0.56, -w * 0.12, y - h * 0.5, -w * 0.3, y - 4, 'C', -w * 0.12, y + h * 0.5, w * 0.3, y + h * 0.52, w * 0.46, y, 'Z');
      const tw = 14 * beat;
      art = <>{k.p(pathOf('M', -w * 0.24, y, 'C', -w * 0.4, y - h * 0.2, -w * 0.5, y - h * 0.44 + tw * 0.4, -w * 0.56 + tw * 0.4, y - h * 0.42, 'Q', -w * 0.44, y, -w * 0.56 - tw * 0.4, y + h * 0.42, 'C', -w * 0.5, y + h * 0.44, -w * 0.4, y + h * 0.2, -w * 0.24, y, 'Z'), d)}{k.p(pathOf('M', -w * 0.06, y - h * 0.4, 'C', 0, y - h * 0.72, w * 0.16, y - h * 0.7, w * 0.2, y - h * 0.38, 'Z'), d)}{k.p(body, a)}{k.within(body, <><path d={pathOf('M', w * 0.12, y - h, 'q', -w * 0.08, h, 0, h * 2, 'h', w * 0.1, 'q', -w * 0.08, -h, 0, -h * 2, 'Z', 'M', -w * 0.16, y - h, 'q', w * 0.06, h, 0, h * 2, 'h', w * 0.08, 'q', w * 0.06, -h, 0, -h * 2, 'Z')} fill={k.lit(b)} /><ellipse cx={0} cy={y + h * 0.42} rx={w * 0.4} ry={h * 0.2} fill="#1c1440" opacity={0.13} /></>)}{k.p(pathOf('M', 0, y + 4, 'q', -w * 0.18, h * 0.06 + 10 * beat, -w * 0.1, h * 0.26, 'q', w * 0.16, -4, w * 0.12, -h * 0.24, 'Z'), d)}<Eyes {...face} x={w * 0.3} y={y - h * 0.1} gap={0} r={h * 0.13} one /><Grin x={w * 0.36} y={y + h * 0.16} w={h * 0.09} f={f} /></>;
      break;
    }
    case 'shark': case 'whale': {
      const y = -h * 0.46;
      const whale = c.family === 'whale';
      const fat = whale ? 0.44 : 0.34;
      const body = pathOf('M', w * 0.5, y, 'C', w * 0.44, y - h * fat * 1.5, w * 0.02, y - h * fat * 1.35, -w * 0.38, y - h * 0.05 + 6 * beat, 'L', -w * 0.38, y + h * 0.05 + 6 * beat, 'C', 0, y + h * fat * 1.2, w * 0.42, y + h * fat * 1.3, w * 0.5, y, 'Z');
      const ty = y + 14 * beat;
      art = (
        <>
          {whale ? k.p(pathOf('M', -w * 0.34, ty, 'C', -w * 0.42, ty - h * 0.16, -w * 0.5, ty - h * 0.18, -w * 0.52, ty - h * 0.3, 'Q', -w * 0.42, ty - h * 0.3, -w * 0.37, ty - h * 0.12, 'Q', -w * 0.4, ty + h * 0.06, -w * 0.5, ty + h * 0.1, 'Q', -w * 0.4, ty + h * 0.14, -w * 0.34, ty + h * 0.06, 'Z'), d) : k.p(pathOf('M', -w * 0.34, ty + 4, 'Q', -w * 0.44, ty - h * 0.2, -w * 0.52, ty - h * 0.46, 'Q', -w * 0.42, ty - h * 0.3, -w * 0.4, ty, 'Q', -w * 0.42, ty + h * 0.16, -w * 0.48, ty + h * 0.3, 'Q', -w * 0.38, ty + h * 0.2, -w * 0.34, ty + 4, 'Z'), a)}
          {whale ? null : k.p(pathOf('M', -w * 0.04, y - h * 0.36, 'Q', -w * 0.04, y - h * 0.72, -w * 0.12, y - h * 0.86 + 26, 'Q', w * 0.08, y - h * 0.66, w * 0.14, y - h * 0.34, 'Z'), d)}
          {k.p(body, a)}
          {k.within(body, <><path d={pathOf('M', w * 0.6, y + h * 0.02, 'C', w * 0.3, y + h * 0.12, 0, y + h * 0.2, -w * 0.4, y + h * 0.04, 'V', 60, 'H', w * 0.6, 'Z')} fill={k.lit(b)} />{whale ? [0, 1, 2, 3].map((i) => <path key={i} d={pathOf('M', w * 0.46 - i * 6, y + h * (0.12 + i * 0.07), 'Q', w * 0.2, y + h * (0.2 + i * 0.08), -w * 0.02, y + h * (0.16 + i * 0.08))} stroke={k.lit(down(b, 0.2))} strokeWidth={5} fill="none" />) : <path d={pathOf('M', w * 0.2, y - h * 0.06, 'q', -9, h * 0.1, 0, h * 0.18, 'm', -20, -h * 0.18, 'q', -9, h * 0.1, 0, h * 0.18, 'm', -20, -h * 0.18, 'q', -9, h * 0.1, 0, h * 0.18)} stroke={k.lit(d)} strokeWidth={5} fill="none" strokeLinecap="round" />}</>)}
          {k.p(pathOf('M', w * 0.1, y + h * 0.18, 'Q', w * 0.0, y + h * 0.42 + 10 * beat, -w * 0.12, y + h * 0.5 + 14 * beat, 'Q', -w * 0.06, y + h * 0.26, -w * 0.02, y + h * 0.2, 'Z'), d)}
          <Eyes {...face} x={w * 0.34} y={y - h * 0.08} gap={0} r={whale ? h * 0.045 : h * 0.075} one />
          <Grin x={w * 0.38} y={y + h * 0.1} w={w * 0.07} f={f} teeth={!whale} />
          {whale && f.open > 0.2 ? k.s(pathOf('M', w * 0.14, y - h * 0.54, 'q', -4, -60, -40, -74, 'm', 40, 74, 'q', 4, -64, 44, -76), '#bfe6ff', 14, 0.9) : null}
        </>
      );
      break;
    }
    case 'octopus': {
      const y = -h * 0.62;
      art = (
        <>
          {[0, 1, 2, 3, 4, 5].map((i) => {
            const s = i < 3 ? -1 : 1;
            const j = i % 3;
            const x0 = s * (18 + j * 34);
            const pts: Array<{ p: Pt; k: number }> = [];
            for (let n = 0; n <= 10; n++) {
              const q = n / 10;
              pts.push({ p: [x0 + s * (j * 22 + 18) * q + 16 * q * sin(since * 2.4 + i - q * 4), y + h * 0.14 + h * 0.46 * q * (1 - 0.14 * j)], k: q });
            }
            const t = tube(pts, 40, 14, k.L.from);
            return <React.Fragment key={i}>{k.p(t.body, j === 1 ? down(a, 0.1) : a)}{pts.filter((_, n) => n > 3 && n % 2 === 0).map((q, n) => <circle key={n} cx={q.p[0]} cy={q.p[1]} r={5 - n} fill={k.lit(b)} />)}</React.Fragment>;
          })}
          {k.p(pathOf('M', -w * 0.33, y + h * 0.16, 'C', -w * 0.5, y - h * 0.44, w * 0.5, y - h * 0.44, w * 0.33, y + h * 0.16, 'Q', 0, y + h * 0.28, -w * 0.33, y + h * 0.16, 'Z'), a)}
          {k.hi(oval(-w * 0.14 * -k.L.from * -1, y - h * 0.2, w * 0.08, h * 0.04), 0.4)}
          <Eyes {...face} x={f.yaw * 14} y={y} gap={w * 0.12} r={w * 0.07} />
          <Grin x={f.yaw * 16} y={y + h * 0.1} w={w * 0.07} f={f} />
        </>
      );
      break;
    }
    case 'jellyfish': {
      const y = -h * 0.66;
      const p = 1 + 0.07 * sin(since * 3);
      art = <>{[-3, -2, -1, 0, 1, 2, 3].map((i) => <React.Fragment key={i}>{k.s(Array.from({ length: 9 }, (_, n) => `${n ? 'L' : 'M'}${pathOf(i * w * 0.11 + 10 * sin(since * 2.6 + i - n * 0.7) * (n / 8), y + 20 + (h * 0.6 * n) / 8)}`).join(''), i % 2 ? d : a, i % 2 ? 6 : 10, 0.85)}</React.Fragment>)}{k.p(pathOf('M', -w * 0.46 * p, y + 24, 'C', -w * 0.5 * p, y - h * 0.44, w * 0.5 * p, y - h * 0.44, w * 0.46 * p, y + 24, 'q', -w * 0.08, 16, -w * 0.153, 0, 't', -w * 0.153, 0, 't', -w * 0.153, 0, 't', -w * 0.153, 0, 't', -w * 0.153, 0, 't', -w * 0.153, 0, 'Z'), a)}<Eyes {...face} x={f.yaw * 10} y={y - 14} gap={w * 0.14} r={w * 0.08} /><Grin x={f.yaw * 12} y={y + 8} w={w * 0.07} f={f} /></>;
      break;
    }
    case 'crab': {
      const y = -h * 0.42;
      const wave = 10 * sin(since * 3) + 26 * f.pk;
      art = <>{[-1, 1].map((s) => [0, 1, 2].map((i) => <React.Fragment key={`${s}${i}`}>{k.s(pathOf('M', s * (w * 0.2 + i * 8), y + 20, 'L', s * (w * 0.36 + i * 14), y + 8 + i * 8 + (f.stride ? 6 * sin(gone / 8 + i * 2 + s) : 0), 'L', s * (w * 0.4 + i * 16), -2), d, 10)}</React.Fragment>))}{[-1, 1].map((s) => <g key={s} transform={`translate(${s * w * 0.36} ${y - 6}) rotate(${s * (24 - wave * 0.6)})`}>{k.s(pathOf('M', -s * 26, 14, 'L', 0, 0), d, 13)}{k.p(pathOf('M', -14, 0, 'C', -36, -40, -14, -66, 4, -62, 'L', 0, -34, 'L', 18, -58, 'C', 36, -40, 26, -8, 10, 4, 'Z'), a)}</g>)}{[-1, 1].map((s) => <React.Fragment key={`e${s}`}>{k.s(pathOf('M', s * 24, y - 20, 'V', y - 48), d, 8)}</React.Fragment>)}{k.p(oval(0, y + 6, w * 0.32, h * 0.32), a)}{k.f(pathOf('M', -w * 0.24, y + 16, 'Q', 0, y + h * 0.36, w * 0.24, y + 16, 'Q', 0, y + 30, -w * 0.24, y + 16, 'Z'), b, 0.7)}<Eyes {...face} x={0} y={y - 54} gap={24} r={15} /><Grin x={0} y={y + 8} w={22} f={f} /></>;
      break;
    }
    case 'bee': case 'butterfly': {
      const flap = Math.abs(sin(since * (c.family === 'bee' ? 40 : 9)));
      const y = -h * 0.5;
      if (c.family === 'bee') {
        const body = oval(0, y + 6, w * 0.38, h * 0.32);
        art = <>{[-1, 1].map((s) => <g key={s} transform={`translate(${s * 9 - 4} ${y - 18}) rotate(${s * 24 - 8 + 20 * flap * s})`}>{k.p(oval(0, -26, 17, 30), e, 0.7, { opacity: 0.85 })}</g>)}{k.p(pathOf('M', -w * 0.34, y + 2, 'l', -20, 5, 'l', 20, 8, 'Z'), b)}{k.p(body, a)}{k.within(body, <path d={pathOf('M', -26, y - 60, 'h', 14, 'v', 120, 'h', -14, 'Z', 'M', 0, y - 60, 'h', 14, 'v', 120, 'h', -14, 'Z')} fill={k.lit(b)} />)}{k.s(pathOf('M', w * 0.26, y - 20, 'q', 4, -22, 18, -24, 'M', w * 0.16, y - 24, 'q', 0, -20, 10, -28), b, 4.4)}<Eyes {...face} x={w * 0.24} y={y} gap={10} r={9} /><Grin x={w * 0.26} y={y + 18} w={8} f={f} /></>;
      } else {
        art = <>{[-1, 1].map((s) => <g key={s} transform={`translate(${s * 4} ${y}) scale(${(s * lerp(0.35, 1, flap)).toFixed(3)} 1)`}>{k.p(pathOf('M', 0, 0, 'C', 14, -58, 72, -70, 70, -30, 'C', 70, -6, 30, 4, 0, 4, 'Z'), a)}{k.p(pathOf('M', 0, 2, 'C', 34, 4, 60, 20, 46, 44, 'C', 32, 60, 8, 36, 0, 12, 'Z'), d)}{k.f(oval(46, -34, 11, 13), b)}{k.f(oval(32, 28, 7, 8), b)}</g>)}{k.p(oval(0, y + 6, 8, 32), e)}{k.s(pathOf('M', -3, y - 24, 'q', -4, -22, -18, -26, 'M', 3, y - 24, 'q', 4, -22, 18, -26), e, 3.6)}<Eyes {...face} x={0} y={y - 20} gap={7} r={6.5} /></>;
      }
      break;
    }
    case 'ladybird': {
      const dome = pathOf('M', -w * 0.42, -12, 'C', -w * 0.4, -h * 1.12, w * 0.34, -h * 1.12, w * 0.34, -12, 'Z');
      art = <>{[-26, 0, 24].map((x, i) => <React.Fragment key={i}>{k.s(pathOf('M', x, -14, 'l', (f.stride ? 7 * sin(gone / 6 + i * 2) : 0) - 4, 13), b, 6)}</React.Fragment>)}{k.p(oval(w * 0.34, -24, 21, 20), b)}{k.p(dome, a)}{k.within(dome, <>{[[-28, -28], [-2, -46], [18, -24], [-10, -18]].map(([x, y], i) => <circle key={i} cx={x} cy={y} r={7.5} fill={k.lit(b)} />)}<path d={pathOf('M', -4, -90, 'Q', -14, -40, -8, 0)} stroke={k.lit(b)} strokeWidth={4} fill="none" /></>)}{k.s(pathOf('M', w * 0.4, -40, 'q', 4, -14, 16, -14, 'M', w * 0.32, -42, 'q', 0, -16, 10, -20), b, 4)}<Eyes {...face} x={w * 0.36} y={-28} gap={9} r={7.5} /></>;
      break;
    }
    case 'spider': {
      const y = -h * 0.46;
      art = <>{[-1, 1].map((s) => [0, 1, 2, 3].map((i) => <React.Fragment key={`${s}${i}`}>{k.s(pathOf('M', s * 18, y, 'L', s * (44 + i * 10), y - 34 + i * 12 + (f.stride ? 7 * sin(gone / 7 + i * 1.7 + s) : 0), 'L', s * (56 + i * 9 - (i === 0 ? 14 : 0)), -2 - (3 - i)), d, 6)}</React.Fragment>))}{k.p(oval(0, y, 36, 31), a)}<Eyes {...face} x={f.yaw * 6} y={y - 6} gap={13} r={11} /><Grin x={f.yaw * 6} y={y + 12} w={10} f={f} teeth /></>;
      break;
    }
    case 'snail': {
      const s = 4 * sin(since * 2);
      art = <>{k.s(pathOf('M', w * 0.38, -46, 'q', 2 + s * 0.4, -24, 8 + s, -40, 'M', w * 0.3, -46, 'q', -2 + s * 0.4, -26, -2 + s, -44), down(a, 0.1), 7)}{k.p(pathOf('M', -w * 0.5, -3, 'Q', -w * 0.2, -30, w * 0.2, -24, 'C', w * 0.22, -62, w * 0.46, -64, w * 0.48, -36, 'C', w * 0.5, -10, w * 0.4, -2, w * 0.3, -2, 'Z'), a)}{k.p(oval(-w * 0.08, -58, 50, 48), b)}{k.s(pathOf('M', -w * 0.08 + 34, -50, 'C', -w * 0.08 + 30, -92, -w * 0.08 - 36, -86, -w * 0.08 - 28, -52, 'C', -w * 0.08 - 20, -28, -w * 0.08 + 16, -34, -w * 0.08 + 10, -56, 'C', -w * 0.08 + 4, -68, -w * 0.08 - 10, -64, -w * 0.08 - 8, -54), d, 8)}<Eyes {...face} x={w * 0.36 + s} y={-92} gap={7} r={8} /><Grin x={w * 0.38} y={-32} w={9} f={f} /></>;
      break;
    }
    case 'snake': {
      const pts: Array<{ p: Pt; k: number }> = [];
      const move = f.stride ? gone / 24 : since * 0.8;
      for (let n = 0; n <= 44; n++) {
        const q = n / 44;
        const x = lerp(-w * 0.5, w * 0.3, Math.min(1, q * 1.25));
        const rise = q > 0.7 ? ((q - 0.7) / 0.3) ** 1.4 * h * 0.66 : 0;
        pts.push({ p: [x + (q > 0.8 ? 10 * sin(since * 1.4) * (q - 0.8) * 5 : 0), -14 - 11 * (1 + sin(q * 15 - move)) * (q < 0.75 ? 1 : (1 - q) * 4) - rise], k: q });
      }
      const t = tube([...pts], 10, 44, k.L.from);
      const p = pts[44]!.p;
      art = <>{k.p(t.body, a)}{k.within(t.body, pts.filter((_, n) => n > 4 && n % 5 === 0).map((q, n) => <ellipse key={n} cx={q.p[0]} cy={q.p[1]} rx={7} ry={18} fill={k.lit(d)} opacity={0.75} />))}{f.open > 0.1 || (since % 2.2) < 0.35 ? k.s(pathOf('M', p[0] + 34, p[1] + 8, 'h', 22, 'l', 9, -7, 'm', -9, 7, 'l', 9, 7), e, 4.5) : null}{k.p(pathOf('M', p[0] - 30, p[1] + 6, 'C', p[0] - 32, p[1] - 38, p[0] + 30, p[1] - 38, p[0] + 40, p[1] + 2, 'C', p[0] + 42, p[1] + 26, p[0] - 20, p[1] + 30, p[0] - 30, p[1] + 6, 'Z'), a)}<Eyes {...face} x={p[0] + 8} y={p[1] - 14} gap={14} r={10} /><Grin x={p[0] + 20} y={p[1] + 9} w={12} f={f} /></>;
      break;
    }
    case 'frog': {
      const croak = 10 * Math.max(0, f.open);
      const leap = f.air > 0.05 ? 1 : 0;
      art = <>{leap ? k.p(pathOf('M', -w * 0.2, -40, 'C', -w * 0.5, -30, -w * 0.6, 14, -w * 0.74, 40, 'l', 26, 2, 'C', -w * 0.44, 10, -w * 0.2, 0, -w * 0.06, -26, 'Z'), d) : k.p(pathOf('M', -w * 0.1, -30, 'C', -w * 0.5, -92, -w * 0.64, -14, -w * 0.4, -4, 'H', -w * 0.02, 'q', 4, -10, -16, -10, 'Z'), d)}{k.p(pathOf('M', -w * 0.36, -14, 'C', -w * 0.44, -74, -w * 0.08, -92, w * 0.12, -96, 'C', w * 0.52, -98, w * 0.52, -34, w * 0.24, -20, 'C', 0, -6, -w * 0.3, -2, -w * 0.36, -14, 'Z'), a)}{k.p(oval(w * 0.2, -28 + croak * 0.4, 38 + croak * 1.4, 18 + croak), b, 0.8)}{k.p(pathOf('M', w * 0.08, -30, 'C', w * 0.06, -10, w * 0.02, -4, w * 0.0, -2, 'h', 38, 'q', 0, -10, -12, -10, 'l', 4, -16, 'Z'), a)}{[-1, 1].map((s) => <React.Fragment key={s}>{k.p(oval(w * 0.2 + s * 25, -98, 22, 21), a)}</React.Fragment>)}<Eyes {...face} x={w * 0.2} y={-100} gap={25} r={14} iris="#c9922a" />{k.s(pathOf('M', w * 0.2 - 40, -62 - f.smile * 7, 'Q', w * 0.2, -46 + f.smile * 4, w * 0.2 + 40, -62 - f.smile * 7), '#1b1420', 5)}</>;
      break;
    }
    case 'ghost': {
      const y = -h * 0.56;
      const wv = (i: number) => 9 * sin(since * 2.8 + i);
      const arm = 14 * sin(since * 2) - 60 * f.pk;
      art = <>{k.glow(0, y, w * 0.8, '#bfd0ff', 0.4)}{[-1, 1].map((s) => <React.Fragment key={s}>{k.p(pathOf('M', s * w * 0.3, y + 4, 'C', s * w * 0.5, y - 4, s * w * 0.6, y + 20 + arm, s * w * 0.52, y + 46 + arm, 'C', s * w * 0.44, y + 56 + arm, s * w * 0.34, y + 46, s * w * 0.28, y + 40, 'Z'), a)}</React.Fragment>)}{k.p(pathOf('M', -w * 0.36, -16 + wv(0), 'C', -w * 0.4, y - h * 0.1, -w * 0.38, -h, 0, -h, 'C', w * 0.38, -h, w * 0.4, y - h * 0.1, w * 0.36, -16 + wv(1), 'Q', w * 0.27, -h * 0.13 + wv(2), w * 0.18, -10 + wv(3), 'Q', w * 0.09, -h * 0.13 + wv(4), 0, -14 + wv(5), 'Q', -w * 0.09, -h * 0.13 + wv(6), -w * 0.18, -8 + wv(7), 'Q', -w * 0.27, -h * 0.13 + wv(8), -w * 0.36, -16 + wv(0), 'Z'), a, 1, { opacity: 0.95 })}{k.f(pathOf('M', w * 0.2, y - h * 0.3, 'C', w * 0.34, y, w * 0.32, -h * 0.2, w * 0.36, -20, 'L', w * 0.2, -40, 'C', w * 0.24, -h * 0.4, w * 0.24, y, w * 0.2, y - h * 0.3, 'Z'), b, 0.8)}<g fill={k.lit(e)} opacity={0.6}><ellipse cx={-w * 0.2 + f.yaw * 14} cy={y - h * 0.1} rx={14} ry={9} /><ellipse cx={w * 0.2 + f.yaw * 14} cy={y - h * 0.1} rx={14} ry={9} /></g><Eyes {...face} x={f.yaw * 16} y={y - h * 0.18} gap={w * 0.14} r={w * 0.075} /><Grin x={f.yaw * 18} y={y - h * 0.06} w={w * 0.07} f={f} /></>;
      break;
    }
    case 'robot': {
      const leg = (s: 1 | -1) => (f.stride ? 26 * s * step : 0);
      const hold = 60 * f.pk + (f.rear ? 90 * f.rear : 0);
      const head: Pt = [f.yaw * 10, -h * 0.78 + 3 * sin(since * 2)];
      const blinky = f.open > 0.07;
      art = (
        <>
          {[-1, 1].map((s) => <React.Fragment key={s}>{k.s(pathOf('M', s * 40, -h * 0.24, 'Q', s * 44 + leg(s as 1 | -1) * 0.4, -h * 0.12, s * 42 + leg(s as 1 | -1), -18), d, 20)}{k.box(s * 42 + leg(s as 1 | -1) - 30, -26, 60, 26, 10, d)}</React.Fragment>)}
          {[-1, 1].map((s) => {
            const lift = s > 0 ? hold : f.rear * 90;
            const x = s * (w * 0.46 + 10 * sin(since * 1.6 + s));
            const y = -h * 0.26 - lift * 1.6;
            return <React.Fragment key={`a${s}`}>{k.s(pathOf('M', s * w * 0.28, -h * 0.5, 'Q', s * w * 0.52, -h * 0.44 - lift * 0.4, x, y), d, 18)}{k.p(pathOf('M', x - 20, y + 18, 'C', x - 30, y - 16, x + 30, y - 16, x + 20, y + 18, 'L', x + 8, y + 6, 'L', x - 8, y + 6, 'Z'), a)}</React.Fragment>;
          })}
          {k.box(-w * 0.29, -h * 0.55, w * 0.58, h * 0.34, 26, a)}
          {k.box(-w * 0.18, -h * 0.49, w * 0.36, h * 0.15, 12, down(a, 0.22))}
          {[0, 1, 2].map((i) => <circle key={i} cx={-w * 0.1 + i * w * 0.1} cy={-h * 0.415} r={9} fill={Math.floor(since * 2.5 + i) % 3 === 0 ? e : '#ffce4a'} opacity={Math.floor(since * 2.5 + i) % 3 ? 0.5 : 1} />)}
          {k.s(pathOf('M', 0, -h * 0.58, 'V', -h * 0.64), d, 30)}
          <g transform={`rotate(${(f.tilt + f.pitch * 0.3).toFixed(1)} ${head[0]} ${head[1] + 70})`}>
            {k.s(pathOf('M', head[0], head[1] - 70, 'v', -30), d, 8)}
            {k.p(oval(head[0], head[1] - 106, 13), '#ff6b6b')}
            {k.box(head[0] - w * 0.36 - 9, head[1] - 22, 20, 52, 8, d)}
            {k.box(head[0] + w * 0.36 - 11, head[1] - 22, 20, 52, 8, d)}
            {k.box(head[0] - w * 0.36, head[1] - 74, w * 0.72, 142, 40, a)}
            {k.box(head[0] - w * 0.29, head[1] - 52, w * 0.58, 98, 28, '#232a3d')}
            <g transform={`translate(${head[0] + f.yaw * 8} ${head[1] - 12})`} fill={e} stroke={e} strokeLinecap="round">
              {[-1, 1].map((s) => (f.lid > 0.6 || (since + seed) % 3.4 < 0.13 ? <path key={s} d={pathOf('M', s * 40 - 15, 0, 'h', 30)} strokeWidth={7} /> : f.smile > 0.7 ? <path key={s} d={pathOf('M', s * 40 - 17, 8, 'q', 17, -30, 34, 0)} strokeWidth={9} fill="none" /> : <rect key={s} x={s * 40 - 13 + f.gx * 8} y={-20 + f.gy * 6 + (f.knit < -0.3 ? 8 : 0)} width={26} height={f.knit < -0.3 ? 26 : 36 + 8 * f.wide} rx={12} strokeWidth={0} transform={f.knit ? `rotate(${s * f.knit * -14} ${s * 40} 0)` : undefined} />))}
              {blinky ? <rect x={-26} y={30 - 6 * f.open} width={52} height={8 + 16 * f.open} rx={7} strokeWidth={0} /> : <path d={pathOf('M', -22, 32 - f.smile * 5, 'Q', 0, 34 + f.smile * 12, 22, 32 - f.smile * 5)} strokeWidth={6} fill="none" />}
            </g>
          </g>
        </>
      );
      break;
    }
    case 'alien': {
      const y = -h * 0.7;
      const s0 = f.stride ? 20 * step : 0;
      art = (
        <>
          {[-1, 1].map((s) => <React.Fragment key={s}>{k.s(pathOf('M', s * 20, -h * 0.2, 'Q', s * 26 + s * s0 * 0.4, -h * 0.1, s * 24 + s * s0, -8), a, 22)}{k.p(oval(s * 28 + s * s0, -8, 25, 11), a)}</React.Fragment>)}
          {[-1, 1].map((s) => { const l = s > 0 ? f.pk * 110 : f.rear * 100; return <React.Fragment key={`h${s}`}>{k.s(pathOf('M', s * 34, -h * 0.4, 'Q', s * 78, -h * 0.34 - l * 0.4, s * (72 + 5 * sin(since * 2)), -h * 0.2 - l), a, 17)}{k.p(oval(s * (72 + 5 * sin(since * 2)), -h * 0.2 - l, 14, 13), a)}</React.Fragment>; })}
          {k.p(pathOf('M', -40, -h * 0.17, 'C', -58, -h * 0.34, -40, -h * 0.5, 0, -h * 0.5, 'C', 40, -h * 0.5, 58, -h * 0.34, 40, -h * 0.17, 'Q', 0, -h * 0.13, -40, -h * 0.17, 'Z'), a)}
          {k.f(oval(8, -h * 0.29, 28, 40), b)}
          <g transform={`rotate(${(f.tilt + 2 * sin(since * 1.6)).toFixed(1)} 0 ${-h * 0.5})`}>
            {[-1, 1].map((s) => <React.Fragment key={s}>{k.s(pathOf('M', s * 40, y - 84, 'q', s * 6, -44, s * 26 + 6 * sin(since * 3 + s), -56), a, 9)}{k.p(oval(s * 66 + 6 * sin(since * 3 + s), y - 142, 13), '#ffd84a')}</React.Fragment>)}
            {k.p(pathOf('M', 0, y + 78, 'C', -46, y + 74, -118, y + 10, -104, y - 50, 'C', -90, y - 112, 90, y - 112, 104, y - 50, 'C', 118, y + 10, 46, y + 74, 0, y + 78, 'Z'), a)}
            {[-1, 1].map((s) => {
              const cx = s * 46 + f.yaw * 14;
              const shut = f.lid > 0.6 || (since + seed) % 3.3 < 0.13;
              return shut ? <path key={s} d={pathOf('M', cx - 30, y - 10, 'q', 30, 18, 60, 0)} stroke="#1b1420" strokeWidth={7} fill="none" strokeLinecap="round" /> : <g key={s} transform={`rotate(${s * (-18 + 12 * f.knit)} ${cx} ${y - 14})`}><ellipse cx={cx} cy={y - 14} rx={30} ry={39 * (1 + 0.14 * f.wide) * (1 - f.lid * 0.7)} fill="#1d1430" /><ellipse cx={cx + 10 + f.gx * 7} cy={y - 30 + f.gy * 7} rx={9} ry={12} fill="#fff" /><circle cx={cx - 9 + f.gx * 7} cy={y + 4 + f.gy * 7} r={5} fill="#fff" opacity={0.8} /></g>;
            })}
            <Grin x={f.yaw * 14} y={y + 44} w={18} f={f} />
          </g>
        </>
      );
      break;
    }
    default: { // monster
      const y = -h * 0.6;
      const s0 = f.stride ? 30 * step : 0;
      const fur = (() => {
        let q = '';
        const n = 30;
        for (let i = 0; i <= n; i++) {
          const t = (i / n) * TAU + Math.PI / 2;
          const r = i % 2 ? 1.07 : 0.97;
          q += `${i ? 'L' : 'M'}${pathOf(cos(t) * w * 0.4 * r, -h * 0.5 + sin(t) * h * 0.42 * r + 2 * sin(since * 3 + i))}`;
        }
        return `${q}Z`;
      })();
      art = (
        <>
          {[-1, 1].map((s) => <React.Fragment key={s}>{k.p(oval(s * w * 0.2 + s * s0 * 0.6, -20, 54, 24), d)}</React.Fragment>)}
          {[-1, 1].map((s) => { const l = (s > 0 ? f.pk : f.rear) * 170; return <React.Fragment key={`h${s}`}>{k.s(pathOf('M', s * w * 0.32, -h * 0.52, 'Q', s * w * 0.56, -h * 0.4 - l * 0.4, s * w * 0.5, -h * 0.22 - l), k.ink.edge(a), 52)}{k.s(pathOf('M', s * w * 0.32, -h * 0.52, 'Q', s * w * 0.56, -h * 0.4 - l * 0.4, s * w * 0.5, -h * 0.22 - l), a, 44)}</React.Fragment>; })}
          {[-1, 1].map((s) => <React.Fragment key={`o${s}`}>{k.p(pathOf('M', s * 60, -h * 0.84, 'C', s * 70, -h * 0.98, s * 104, -h * 1.04, s * 130, -h * 1.0, 'C', s * 118, -h * 0.92, s * 116, -h * 0.84, s * 108, -h * 0.76, 'Z'), e)}</React.Fragment>)}
          {k.p(fur, a)}
          {k.f(oval(0, -h * 0.3, w * 0.22, h * 0.19), b)}
          <Eyes {...face} x={f.yaw * 18} y={y - 22} gap={w * 0.13} r={w * 0.1} />
          <Grin x={f.yaw * 20} y={y + 50} w={w * 0.17} f={{ ...f, open: Math.max(f.open, 0.16) }} teeth />
        </>
      );
    }
  }
  return <g transform={roll}>{art}</g>;
};

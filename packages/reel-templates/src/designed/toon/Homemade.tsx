/**
 * A thing the library has not got: drawn once for the reel that needed it (reels/propmaker.py)
 * or by the art director. Simple shapes are redrawn with the pen everything else is drawn with,
 * so they get the reel's outline, a shadow side and the light of the place. Anything fancier is
 * shown as it is.
 */
import React from 'react';
import type { ObjectLayer } from '../schema';
import { oval, rr, type Kit, type Thing } from './kit';

interface Part {
  d: string;
  fill?: string;
  stroke?: string;
  width: number;
  opacity: number;
  /** How much of the box it takes up, roughly. */
  area: number;
}

const attrs = (text: string): Record<string, string> => {
  const out: Record<string, string> = {};
  for (const m of text.matchAll(/([\w:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')/g)) out[m[1]!.toLowerCase()] = m[2] ?? m[3] ?? '';
  for (const pair of (out.style ?? '').split(';')) {
    const [k, v] = pair.split(':');
    if (k && v) out[k.trim().toLowerCase()] = v.trim();
  }
  return out;
};

/** Roughly how far a path goes each way: every pair of absolute numbers in it. */
const spread = (d: string): number => {
  const n = (d.match(/-?\d*\.?\d+/g) ?? []).map(Number);
  if (/[a-z]/.test(d.replace(/[zZe]/g, '')) || n.length < 4) return 0;
  const xs = n.filter((_, i) => i % 2 === 0);
  const ys = n.filter((_, i) => i % 2 === 1);
  return (Math.max(...xs) - Math.min(...xs)) * (Math.max(...ys) - Math.min(...ys));
};

/** The drawing as a list of shapes, or nothing when it uses more than shapes. */
export function partsOf(inside: string): Part[] | undefined {
  const parts: Part[] = [];
  for (const m of inside.matchAll(/<\s*(\/?)([a-zA-Z]+)([^>]*?)\/?\s*>/g)) {
    if (m[1]) continue;
    const a = attrs(m[3]!);
    const n = (k: string, usual = 0) => (Number.isFinite(parseFloat(a[k] ?? '')) ? parseFloat(a[k]!) : usual);
    if (a.transform || /url\(/.test(`${a.fill}${a.stroke}`)) return undefined;
    let d = '';
    let area = 0;
    switch (m[2]!.toLowerCase()) {
      case 'path':
        d = a.d ?? '';
        area = spread(d);
        break;
      case 'rect':
        d = rr(n('x'), n('y'), n('width'), n('height'), Math.min(n('rx', n('ry')), n('width') / 2, n('height') / 2));
        area = n('width') * n('height');
        break;
      case 'circle':
        d = oval(n('cx'), n('cy'), n('r'));
        area = 3.1 * n('r') ** 2;
        break;
      case 'ellipse':
        d = oval(n('cx'), n('cy'), n('rx'), n('ry'));
        area = 3.1 * n('rx') * n('ry');
        break;
      case 'line':
        d = `M${n('x1')} ${n('y1')}L${n('x2')} ${n('y2')}`;
        break;
      case 'polygon':
      case 'polyline':
        d = `M${(a.points ?? '').trim().replace(/\s+/g, ' ')}${m[2]!.toLowerCase() === 'polygon' ? 'Z' : ''}`;
        area = spread(d);
        break;
      default:
        return undefined;
    }
    if (!d || d === 'M') continue;
    const line = m[2]!.toLowerCase() === 'line' || m[2]!.toLowerCase() === 'polyline';
    const fill = line || a.fill === 'none' || a.fill === 'transparent' ? undefined : a.fill ?? '#2c2b36';
    parts.push({ d, fill, stroke: a.stroke && a.stroke !== 'none' ? a.stroke : undefined, width: n('stroke-width', 1), opacity: n('opacity', 1) * n('fill-opacity', 1), area });
  }
  return parts.length ? parts : undefined;
}

const INK = /^(ink|currentcolor|black|#000|#000000|#111|#1[0-9a-f]1[0-9a-f]1[0-9a-f])$/i;

export function homemade(l: Pick<ObjectLayer, 'markup' | 'w' | 'h' | 'place' | 'words_at' | 'sits'>): Thing {
  const w = l.w && l.w > 10 ? l.w : 200;
  const h = l.h && l.h > 10 ? l.h : 200;
  const inside = (l.markup ?? '').replace(/^\s*<svg[^>]*>/i, '').replace(/<\/svg>\s*$/i, '');
  const box = /viewBox=["']([^"']+)["']/i.exec(l.markup ?? '')?.[1] ?? `0 0 ${w} ${h}`;
  const [bx = 0, by = 0, bw = w, bh = h] = box.trim().split(/[\s,]+/).map(Number);
  const parts = partsOf(inside);
  const s = Math.min(w / (bw || w), h / (bh || h));
  const at = l.words_at;
  const draw = (k: Kit) => {
    if (!parts) return <svg x={-w / 2} y={-h} width={w} height={h} viewBox={box} overflow="visible" dangerouslySetInnerHTML={{ __html: inside }} />;
    const pen = k.ink.w > 0 ? 1 / s : 0;
    return (
      <g transform={`translate(${-(bw * s) / 2} ${-bh * s}) scale(${s}) translate(${-bx} ${-by})`}>
        {parts.map((p, i) => {
          const inked = p.stroke !== undefined && (INK.test(p.stroke) || p.fill !== undefined);
          const body = p.fill && p.area > bw * bh * 0.08 && inked;
          return (
            <g key={i} opacity={p.opacity < 1 ? p.opacity : undefined}>
              {p.fill ? k.f(p.d, k.c(i === 0 ? 0 : 99, p.fill)) : null}
              {/* The side away from the light, as on everything else. */}
              {body ? k.within(p.d, <rect x={k.L.from < 0 ? bx + bw * 0.7 : bx} y={by} width={bw * 0.3} height={bh} fill="#1c1440" opacity={0.13} />) : null}
              {inked && p.fill ? <path d={p.d} fill="none" {...k.line(p.fill, pen)} /> : null}
              {p.stroke && !p.fill ? <path d={p.d} fill="none" stroke={INK.test(p.stroke) ? k.ink.edge(k.lit('#5a5566')) : k.lit(p.stroke)} strokeWidth={INK.test(p.stroke) ? Math.max(k.ink.w / s, p.width * 0.6) : p.width} strokeLinecap="round" strokeLinejoin="round" /> : null}
            </g>
          );
        })}
        {at ? k.words(k.says, at[0]!, at[1]!, at[2]!, at[3]!, { fill: '#1d1a22' }) : null}
      </g>
    );
  };
  return { w, h, sits: l.place === 'wall' ? 'wall' : l.place === 'air' ? 'float' : l.sits ?? 'stand', draw };
}

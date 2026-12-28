/**
 * A thing the library has not got: drawn once for the reel that needed it (reels/propmaker.py)
 * or by the art director. Simple shapes are redrawn with the pen everything else is drawn with,
 * so they get the reel's outline, a shadow side and the light of the place. Anything fancier is
 * shown as it is.
 */
import React from 'react';
import type { ObjectLayer } from '../schema';
import { blend, oval, rr, type Kit, type Thing } from './kit';

interface Part {
  d: string;
  fill?: string;
  stroke?: string;
  width: number;
  opacity: number;
  /** How much of the box it takes up, roughly. */
  area: number;
  /** Where it is, for a plain rectangle: x, y, width, height. */
  box?: [number, number, number, number];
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
    let plain: Part['box'];
    switch (m[2]!.toLowerCase()) {
      case 'path':
        d = a.d ?? '';
        area = spread(d);
        break;
      case 'rect':
        d = rr(n('x'), n('y'), n('width'), n('height'), Math.min(n('rx', n('ry')), n('width') / 2, n('height') / 2));
        area = n('width') * n('height');
        plain = [n('x'), n('y'), n('width'), n('height')];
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
    parts.push({ d, fill, stroke: a.stroke && a.stroke !== 'none' ? a.stroke : undefined, width: n('stroke-width', 1), opacity: n('opacity', 1) * n('fill-opacity', 1), area, box: plain });
  }
  return parts.length ? parts : undefined;
}

/** Things that are mostly a screen. */
export const SCREENS = new Set(['laptop', 'phone', 'tablet', 'tv', 'monitor', 'computer']);

const INK = /^(ink|currentcolor|black|#000|#000000|#111|#1[0-9a-f]1[0-9a-f]1[0-9a-f])$/i;

/** Where a label goes. The artist often leaves a sliver for it (50 by 18 on a button 200 wide), and
 * a word nobody can read on a phone says nothing: then it gets a plate of its own, big enough. */
export function labelRoom(words: number[], [bx, by, bw, bh]: [number, number, number, number]) {
  const [x = 0, y = 0, w = 0, h = 0] = words;
  const wide = Math.max(w, bw * 0.6);
  const tall = Math.max(h, Math.min(bh * 0.3, wide * 0.4));
  if (wide * tall < w * h * 1.6) return { x, y, w, h, pad: 0, plate: false };
  const within = (v: number, lo: number, hi: number) => Math.max(lo, Math.min(hi, v));
  return {
    x: within(x + w / 2 - wide / 2, bx, bx + bw - wide),
    y: within(y + h / 2 - tall / 2, by, by + bh - tall),
    w: wide,
    h: tall,
    pad: wide * 0.06,
    plate: true,
  };
}

type Box = NonNullable<Part['box']>;
const within_ = ([x, y, w, h]: Box, [X, Y, W, H]: Box) => x >= X && y >= Y && x + w <= X + W && y + h <= Y + H;

/** The screen of a laptop, a phone, a telly: the biggest rectangle set in another one. The script
 * says the laptop goes dark, and a drawn one used to stay lit. */
export function screenOf(parts: Part[]): number | undefined {
  let best: number | undefined;
  parts.forEach((p, i) => {
    if (!p.box || !p.fill || !parts.some((q, n) => n < i && q.box && q.area > p.area && within_(p.box!, q.box))) return;
    if (best === undefined || p.area > parts[best]!.area) best = i;
  });
  return best;
}

export function homemade(l: Pick<ObjectLayer, 'markup' | 'w' | 'h' | 'place' | 'words_at' | 'sits'>, kind = ''): Thing {
  const w = l.w && l.w > 10 ? l.w : 200;
  const h = l.h && l.h > 10 ? l.h : 200;
  const inside = (l.markup ?? '').replace(/^\s*<svg[^>]*>/i, '').replace(/<\/svg>\s*$/i, '');
  const box = /viewBox=["']([^"']+)["']/i.exec(l.markup ?? '')?.[1] ?? `0 0 ${w} ${h}`;
  const [bx = 0, by = 0, bw = w, bh = h] = box.trim().split(/[\s,]+/).map(Number);
  const parts = partsOf(inside);
  const screen = parts && SCREENS.has(kind) ? screenOf(parts) : undefined;
  const s = Math.min(w / (bw || w), h / (bh || h));
  // The artist isn't always told that it says something: then the words go across the middle.
  const at = labelRoom(l.words_at?.length === 4 ? l.words_at : [bx + bw / 2, by + bh / 2, 0, 0], [bx, by, bw, bh]);
  const draw = (k: Kit) => {
    if (!parts) return <svg x={-w / 2} y={-h} width={w} height={h} viewBox={box} overflow="visible" dangerouslySetInnerHTML={{ __html: inside }} />;
    const pen = k.ink.w > 0 ? 1 / s : 0;
    return (
      <g transform={`translate(${-(bw * s) / 2} ${-bh * s}) scale(${s}) translate(${-bx} ${-by})`}>
        {parts.map((p, i) => {
          const inked = p.stroke !== undefined && (INK.test(p.stroke) || p.fill !== undefined);
          // On a dark screen nothing shows but the crack in the glass.
          const shows = screen !== undefined && i > screen && p.fill && p.box && within_(p.box, parts[screen]!.box!) ? k.on : 1;
          const body = p.fill && p.area > bw * bh * 0.08 && inked;
          return (
            <g key={i} opacity={p.opacity * shows < 1 ? p.opacity * shows : undefined}>
              {p.fill ? k.f(p.d, i === screen ? blend('#15161f', k.c(99, p.fill), k.on) : k.c(i === 0 ? 0 : 99, p.fill)) : null}
              {/* The side away from the light, as on everything else. */}
              {body ? k.within(p.d, <rect x={k.L.from < 0 ? bx + bw * 0.7 : bx} y={by} width={bw * 0.3} height={bh} fill="#1c1440" opacity={0.13} />) : null}
              {inked && p.fill ? <path d={p.d} fill="none" {...k.line(p.fill, pen)} /> : null}
              {p.stroke && !p.fill ? <path d={p.d} fill="none" stroke={blend(screen !== undefined && i > screen ? '#dfe7ee' : INK.test(p.stroke) ? k.ink.edge(k.lit('#5a5566')) : k.lit(p.stroke), INK.test(p.stroke) ? k.ink.edge(k.lit('#5a5566')) : k.lit(p.stroke), k.on)} strokeWidth={INK.test(p.stroke) ? Math.max(k.ink.w / s, p.width * 0.6) : p.width} strokeLinecap="round" strokeLinejoin="round" /> : null}
            </g>
          );
        })}
        {at.plate && k.says && !k.plain ? <path d={rr(at.x, at.y, at.w, at.h, at.h * 0.2)} fill={k.lit('#fffaf0')} /> : null}
        {k.says ? k.words(k.says, at.x + at.pad, at.y, at.w - 2 * at.pad, at.h, { fill: '#1d1a22' }) : null}
      </g>
    );
  };
  return { w, h, sits: l.place === 'wall' ? 'wall' : l.place === 'air' ? 'float' : l.sits ?? 'stand', ...(screen === undefined ? {} : { lit: true }), ...(kind === 'laptop' ? { grip: [0, -Math.min(12, h * 0.07)] as [number, number] }
    // A sack is held by its neck and hangs: gripped low down, it stood in front of a face.
    : h > 190 && h > w * 0.8 && l.place?.startsWith('hand') ? { grip: [0, -h * 0.72] as [number, number] } : {}), draw };
}

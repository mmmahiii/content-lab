/**
 * A kinetic word wall: the line is set as a stack of rows that each fill the full width (big
 * justified poster type), and the rows slam in one after another on the beat.
 */
import React from 'react';
import { clampWeight, cssFamily } from './fonts';
import { clamp01, combine, easeOut, enter, exit, idle, lifecycle, toStyle } from './motion';
import type { WordWallLayer } from './schema';
import { measure } from './Text';

export const WordWallView: React.FC<{ layer: WordWallLayer; t: number; sceneSeconds: number; index: number }> = ({ layer, t, sceneSeconds }) => {
  const life = lifecycle(t, sceneSeconds, layer);
  if (!life.visible) return null;
  const font = layer.font ?? 'anton';
  const weight = clampWeight(font, 900);
  const css = `${weight} 100px ${cssFamily(font)}`;
  const words = (layer.case === 'lower' ? layer.text.toLowerCase() : layer.text.toUpperCase()).split(/\s+/).filter(Boolean);
  // Rows of 1-3 words, keeping short words together.
  const rows: string[] = [];
  let cur: string[] = [];
  for (const w of words) {
    const next = [...cur, w].join(' ');
    if (cur.length && (next.length > (layer.row_chars ?? 11) || cur.length >= 3)) {
      rows.push(cur.join(' '));
      cur = [w];
    } else cur.push(w);
  }
  if (cur.length) rows.push(cur.join(' '));
  const width = layer.w;
  let sizes = rows.map((r) => Math.min(layer.max_size ?? 340, Math.max(50, (width / Math.max(1, measure(r, css, 0, 100))) * 100)));
  const lh = 0.92;
  const total = sizes.reduce((a, b) => a + b * lh, 0);
  const maxH = layer.max_h ?? 1150;
  if (total > maxH) sizes = sizes.map((x) => (x * maxH) / total);
  const colors = layer.colors?.length ? layer.colors : ['#ffffff'];
  const every = layer.interval ?? 0.22;
  const look = combine(enter('none', 1, 0, 0), idle(layer.idle, life.since, 0), exit(layer.exit, life.exitP));
  const style = layer.style ?? 'slam';
  if (style === 'flash') {
    // One chunk at a time, as big as it fits, each replacing the last; the last one stays.
    const span = Math.max(0.25, (sceneSeconds - (layer.delay ?? 0) - 0.3) / rows.length);
    const step = layer.interval && layer.interval > 0.25 ? layer.interval : span;
    const i = Math.min(rows.length - 1, Math.floor(life.since / step));
    const r = rows[i]!;
    const size = Math.min(maxH * 0.9, (width / Math.max(1, measure(r, css, 0, 100))) * 100, layer.max_size ?? 340);
    const k = easeOut(clamp01((life.since - i * step) / 0.14));
    const c = colors[i % colors.length]!;
    return (
      <div style={{ position: 'absolute', left: layer.x, top: layer.y, width, height: maxH, display: 'flex', alignItems: 'center', justifyContent: 'center', fontFamily: cssFamily(font), fontWeight: weight, ...toStyle(look) }}>
        <div
          style={{
            fontSize: size,
            lineHeight: 1,
            whiteSpace: 'nowrap',
            color: c,
            transform: `scale(${1.25 - 0.25 * k})`,
            opacity: k,
            WebkitTextStroke: layer.shadow ? `${Math.max(4, size * 0.05)}px ${layer.shadow}` : undefined,
            paintOrder: 'stroke fill',
          }}
        >
          {r}
        </div>
      </div>
    );
  }
  const karaoke = style === 'karaoke';
  let y = 0;
  return (
    <div style={{ position: 'absolute', left: layer.x, top: layer.y, width, fontFamily: cssFamily(font), fontWeight: weight, ...toStyle(look) }}>
      {rows.map((r, i) => {
        const size = sizes[i]!;
        const top = y;
        y += size * lh;
        const p = karaoke ? 1 : clamp01((life.since - i * every) / 0.28);
        if (p <= 0) return null;
        const lit = karaoke ? clamp01((life.since - i * every) / 0.12) : 1;
        const k = easeOut(p);
        const style = layer.style ?? 'slam';
        const transform =
          style === 'slide'
            ? `translateX(${(i % 2 ? 1 : -1) * (1 - k) * 600}px)`
            : style === 'drop'
              ? `translateY(${-(1 - k) * 200}px)`
              : `scale(${1 + (1 - k) * 0.6})`;
        const outline = layer.outline_rows?.includes(i);
        const c = colors[i % colors.length]!;
        return (
          <div
            key={i}
            style={{
              position: 'absolute',
              left: 0,
              top,
              width,
              fontSize: size,
              lineHeight: `${size * lh}px`,
              whiteSpace: 'nowrap',
              textAlign: 'center',
              color: outline ? 'transparent' : c,
              WebkitTextStroke: outline
                ? `${Math.max(3, size * 0.025)}px ${c}`
                : layer.shadow
                  ? `${Math.max(4, size * 0.05)}px ${layer.shadow}`
                  : undefined,
              paintOrder: 'stroke fill',
              opacity: Math.min(1, p * 2) * (0.28 + 0.72 * lit),
              transform,
              transformOrigin: 'center center',
              textShadow: !layer.shadow
                ? undefined
                : outline
                  ? `0 0 ${size * 0.05}px ${layer.shadow}`
                  : `${size * 0.04}px ${size * 0.04}px 0 ${layer.shadow}`,
            }}
          >
            {r}
          </div>
        );
      })}
    </div>
  );
};

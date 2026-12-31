/**
 * Spoken captions: the narrator's own words on screen as they are said, a few words at a
 * time with the word being spoken lit up (the caption style every short-form editor uses).
 * Reels are mostly watched with the sound off, and reading a different sentence from the one
 * being heard made our reels feel like a book.
 */
import React from 'react';
import { clampWeight, cssFamily } from './fonts';
import { clamp01, easeOut } from './motion';
import type { CaptionsLayer } from './schema';
import { PaperStrip } from './Set';
import { useVisualStyle } from './Style';

/** Written with a capital wherever they stand: "says allah" is careless on a page about Islam (REEL_0100). */
const CAPITAL = /^[^\p{L}]*(?:I|I['’]\p{L}+|Allah|God|Qur['’]?an|Prophet|Muhammad|Islam|Muslims?|Ramadan)(?:['’]s)?[^\p{L}]*$/u;

export function cased(word: string, how: CaptionsLayer['case']): string {
  if (how === 'upper') return word.toUpperCase();
  return how === 'lower' && !CAPITAL.test(word) ? word.toLowerCase() : word;
}

export const CaptionsView: React.FC<{ layer: CaptionsLayer; t: number }> = ({ layer, t }) => {
  const set = useVisualStyle().set;
  const chunks = layer.chunks ?? [];
  const i = chunks.findIndex((c) => t >= c.at && t < c.end);
  if (i < 0) return null;
  const chunk = chunks[i]!;
  const font = layer.font ?? 'archivo-black';
  const weight = clampWeight(font, 900);
  const size = layer.size ?? 92;
  const k = easeOut(clamp01((t - chunk.at) / 0.12));
  // The word being said right now: the last one whose moment has come.
  let speaking = -1;
  chunk.words.forEach((w, j) => {
    if (t >= w.at) speaking = j;
  });
  const ink = chunk.color ?? layer.color ?? '#ffffff';
  const lit = chunk.accent ?? layer.accent ?? '#ffd84a';
  const edge = layer.stroke ?? '#000000';
  if (set && set.words !== 'outlined') {
    // Printed on a strip of paper: what has been said is solid, what is still to come is faint.
    return (
      <div style={{ position: 'absolute', left: layer.x, top: layer.y - 14, width: layer.w, display: 'flex', justifyContent: 'center', transform: `scale(${0.94 + 0.06 * k}) rotate(${i % 2 ? 0.8 : -0.8}deg)` }}>
        <PaperStrip torn={set.words === 'torn'} paper={set.paper} seed={i + 1}>
          <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'center', columnGap: size * 0.24, fontFamily: cssFamily(font), fontWeight: weight, fontSize: size * 0.76, lineHeight: 1.1 }}>
            {chunk.words.map((w, j) => (
              <span key={j} style={{ color: j === speaking ? set.lit : set.print, opacity: j > speaking ? 0.38 : 1 }}>{w.text}</span>
            ))}
          </div>
        </PaperStrip>
      </div>
    );
  }
  return (
    <div
      style={{
        position: 'absolute',
        left: layer.x,
        top: layer.y,
        width: layer.w,
        display: 'flex',
        flexWrap: 'wrap',
        justifyContent: 'center',
        alignContent: 'center',
        columnGap: size * 0.28,
        fontFamily: cssFamily(font),
        fontWeight: weight,
        fontSize: size,
        lineHeight: 1.08,
        transform: `scale(${1.12 - 0.12 * k})`,
        transformOrigin: 'center center',
        opacity: Math.min(1, k * 1.6),
      }}
    >
      {chunk.words.map((w, j) => {
        return (
          <span
            key={j}
            style={{
              color: j === speaking ? lit : ink,
              WebkitTextStroke: `${Math.max(5, size * 0.09)}px ${edge}`,
              paintOrder: 'stroke fill',
              textShadow: `0 ${size * 0.06}px ${size * 0.12}px rgba(0,0,0,0.45)`,
            }}
          >
            {cased(w.text, layer.case)}
          </span>
        );
      })}
    </div>
  );
};

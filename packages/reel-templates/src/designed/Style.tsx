/**
 * Visual styles: how a reel is drawn. The factory (reels/styles.py) picks the choices; this file
 * turns them into line weights, filters, light and body shapes that every drawn thing shares.
 * Words are never filtered, so they stay sharp in every style.
 */
import React, { createContext, useContext } from 'react';
import type { VisualStyle } from './schema';

const PLAIN: VisualStyle = {};
export const StyleContext = createContext<VisualStyle>(PLAIN);
export const useVisualStyle = () => useContext(StyleContext);

/** Outline weight, as a multiple of the plain drawing's. */
const LINE_WEIGHT: Record<string, number> = { none: 0, fine: 0.5, clean: 1, bold: 1.7, brush: 1.5, sketch: 0.8 };
/** Outline drawn round the furniture and buildings of a place, in px (plain places have none). */
const PLACE_LINE: Record<string, number> = { fine: 2.5, bold: 8, brush: 7, sketch: 4 };
export const lineWeight = (s: VisualStyle) => LINE_WEIGHT[s.line ?? 'clean'] ?? 1;

/** How people are built: head size, limb and body thickness. */
export const BODIES: Record<string, { head: number; girth: number }> = {
  natural: { head: 1, girth: 1 },
  chibi: { head: 1.42, girth: 1.12 },
  lanky: { head: 0.86, girth: 0.74 },
  chunky: { head: 1.12, girth: 1.32 },
};

/** Drawings can move on twos or threes (12 or 8 drawings a second), like hand animation. */
export function artTime(t: number, s: VisualStyle): number {
  const fps = s.steps === 'threes' ? 8 : s.steps === 'twos' ? 12 : 0;
  return fps ? Math.floor(t * fps + 1e-6) / fps : t;
}

const WOBBLE: Record<string, number> = { sketch: 9, brush: 7 };
const FILL_WOBBLE: Record<string, number> = { watercolour: 12, chalk: 7, paper: 4 };

/** The scene's own filter and CSS rules, under ids that belong to this scene only. */
export const StyleDefs: React.FC<{ id: string; style: VisualStyle; t: number }> = ({ id, style, t }) => {
  const amount = Math.max(WOBBLE[style.line ?? ''] ?? 0, FILL_WOBBLE[style.fill ?? ''] ?? 0);
  // Sketchy lines are redrawn a few times a second, so they breathe.
  const seed = style.line === 'sketch' ? 1 + (Math.floor(t * 6) % 3) : 1;
  const edge = PLACE_LINE[style.line ?? ''];
  const whole = ':not([width="1080"]):not([width="1480"])';
  const css = [
    edge ? `.${id} rect:not([stroke])${whole}, .${id} path[fill]:not([fill="none"]):not([stroke]) { stroke: ${style.ink ?? '#1b1b1b'}; stroke-width: ${edge}px; stroke-linejoin: round; }` : '',
    style.corners === 'sharp' ? `.${id} rect${whole} { rx: 0; ry: 0; }` : '',
    style.corners === 'round' ? `.${id} rect${whole} { rx: 16px; ry: 16px; }` : '',
  ].join('\n');
  return (
    <>
      <style>{css}</style>
      {amount ? (
        <svg width={0} height={0} style={{ position: 'absolute' }}>
          <filter id={`${id}-hand`} x="-5%" y="-5%" width="110%" height="110%" colorInterpolationFilters="sRGB">
            <feTurbulence type="fractalNoise" baseFrequency={style.fill === 'watercolour' ? 0.007 : 0.022} numOctaves={1} seed={seed} result="n" />
            <feDisplacementMap in="SourceGraphic" in2="n" scale={amount} xChannelSelector="R" yChannelSelector="G" result="d" />
            {style.fill === 'watercolour' ? (
              <>
                {/* Pigment pools: the same noise lightens and darkens the wash unevenly. */}
                <feColorMatrix in="n" type="matrix" values="0.7 0 0 0 0.17  0.7 0 0 0 0.17  0.7 0 0 0 0.17  0 0 0 0 1" result="wash" />
                <feBlend in="wash" in2="d" mode="soft-light" result="b" />
                <feComposite in="b" in2="d" operator="in" />
              </>
            ) : null}
          </filter>
        </svg>
      ) : null}
    </>
  );
};

/** Hand-drawn edges shift the picture's border too: draw places a little past the frame. */
export const bleed = (style: VisualStyle) =>
  WOBBLE[style.line ?? ''] || FILL_WOBBLE[style.fill ?? ''] ? 'scale(1.025)' : undefined;

/** CSS filter for one drawn piece. `piece` is a figure or object standing in front of the place. */
export function artFilter(id: string, style: VisualStyle, piece: boolean): string | undefined {
  const out: string[] = [];
  if (WOBBLE[style.line ?? ''] || FILL_WOBBLE[style.fill ?? '']) out.push(`url(#${id}-hand)`);
  if (piece && style.fill === 'paper') out.push('drop-shadow(8px 12px 5px rgba(30,15,10,0.35))');
  if (piece && style.fill === 'riso') out.push(`drop-shadow(9px 5px 0 ${style.palette?.[4] ?? '#ff5a5a'}88)`);
  if (piece && style.light === 'glow') out.push('drop-shadow(0 0 26px rgba(255,240,200,0.55))');
  if (style.light === 'noir') out.push('saturate(0.82)');
  if (style.light === 'golden') out.push('sepia(0.14) saturate(1.15)');
  return out.length ? out.join(' ') : undefined;
}

const noise = (freq: string, seed: number) =>
  `url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='360' height='360'><filter id='n'><feTurbulence type='fractalNoise' baseFrequency='${freq}' numOctaves='3' seed='${seed}' stitchTiles='stitch'/><feColorMatrix type='saturate' values='0'/></filter><rect width='100%25' height='100%25' filter='url(%23n)'/></svg>")`;

/** The marks a medium leaves over the drawing (hatching, dots, paper fibre) and its light. */
export const Medium: React.FC<{ style: VisualStyle }> = ({ style }) => {
  const over: React.CSSProperties[] = [];
  // Shading gathers low and at the sides, where a hand would put it, and leaves the words' area.
  const low = 'linear-gradient(180deg, rgba(0,0,0,0.25) 0%, rgba(0,0,0,0.45) 45%, #000 100%)';
  switch (style.fill) {
    case 'hatch':
      over.push({ backgroundImage: 'repeating-linear-gradient(-52deg, rgba(0,0,0,0.6) 0 2.5px, transparent 2.5px 13px)', opacity: 0.42, maskImage: low });
      over.push({ backgroundImage: 'repeating-linear-gradient(38deg, rgba(0,0,0,0.6) 0 2px, transparent 2px 17px)', opacity: 0.4, maskImage: 'linear-gradient(180deg, transparent 55%, #000 100%)' });
      // Scratched highlights, so the shading also shows on a dark night.
      over.push({ backgroundImage: 'repeating-linear-gradient(-52deg, rgba(255,255,255,0.7) 0 2px, transparent 2px 21px)', opacity: 0.16, maskImage: 'linear-gradient(115deg, #000 0%, transparent 70%)' });
      break;
    case 'halftone':
      over.push({ backgroundImage: 'radial-gradient(rgba(0,0,0,0.55) 30%, transparent 34%)', backgroundSize: '18px 18px', opacity: 0.5, maskImage: low });
      break;
    case 'gradient':
      over.push({ backgroundImage: 'linear-gradient(180deg, rgba(255,255,255,0.2) 0%, transparent 40%, rgba(0,0,0,0.42) 100%)', mixBlendMode: 'soft-light' });
      break;
    case 'watercolour':
    case 'paper':
      over.push({ backgroundImage: noise(style.fill === 'paper' ? '0.035 0.4' : '0.6', 4), mixBlendMode: 'soft-light', opacity: 0.42 });
      break;
    case 'chalk':
      over.push({ backgroundImage: noise('0.75', 7), mixBlendMode: 'overlay', opacity: 0.6 });
      break;
    case 'riso':
      over.push({ backgroundImage: noise('0.9', 2), mixBlendMode: 'soft-light', opacity: 0.6 });
      break;
  }
  switch (style.light) {
    case 'noir':
      over.push({ background: 'radial-gradient(ellipse 75% 48% at 50% 62%, transparent 20%, rgba(4,6,14,0.5) 100%)' });
      break;
    case 'golden':
      over.push({ background: 'linear-gradient(125deg, rgba(255,196,104,0.36) 0%, transparent 62%)' });
      break;
    case 'glow':
      over.push({ background: 'radial-gradient(ellipse at 50% 60%, rgba(255,246,214,0.3) 0%, transparent 60%)', mixBlendMode: 'screen' });
      break;
    case 'soft':
      over.push({ background: 'radial-gradient(ellipse at 40% 30%, rgba(255,255,255,0.22) 0%, transparent 65%)' });
      break;
  }
  return (
    <>
      {over.map((css, i) => (
        <div key={i} style={{ position: 'absolute', inset: 0, pointerEvents: 'none', ...css }} />
      ))}
    </>
  );
};

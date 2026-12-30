/**
 * Visual styles: how a reel is drawn. The factory (reels/styles.py) picks the choices; this file
 * turns them into line weights, filters, light and body shapes that every drawn thing shares.
 * Words are never filtered, so they stay sharp in every style.
 */
import React, { createContext, useContext, useId, useLayoutEffect, useMemo, useRef } from 'react';
import { AbsoluteFill } from 'remotion';
import { drawnBounds, FULL } from './bounds';
import { recolour, treatment } from './colours';
import { grainImage, HALFTONE, HATCH, risoDots, mediumGrain, WASH, type Grain } from './grain';
import type { VisualStyle } from './schema';

const PLAIN: VisualStyle = {};
export const StyleContext = createContext<VisualStyle>(PLAIN);
export const useVisualStyle = () => useContext(StyleContext);

/** Outline weight, as a multiple of the plain drawing's. */
const LINE_WEIGHT: Record<string, number> = { none: 0, fine: 0.5, clean: 1, bold: 1.7, brush: 1.5, sketch: 0.8 };
/** Outline drawn round the furniture and buildings of a place, in px (plain places have none). */
const PLACE_LINE: Record<string, number> = { fine: 2.5, bold: 8, brush: 7, sketch: 4 };
/** A line drawing without its lines would be blank paper. */
export const lineWeight = (s: VisualStyle) => (s.colours === 'lines' && s.line === 'none' ? 1 : LINE_WEIGHT[s.line ?? 'clean'] ?? 1);

/** How people are built: head size, limb and body thickness, and how high they stand. */
export const BODIES: Record<string, { head: number; girth: number; tall?: number }> = {
  natural: { head: 1, girth: 1 },
  chibi: { head: 1.66, girth: 1.16, tall: 0.84 },
  lanky: { head: 0.76, girth: 0.5, tall: 1.05 },
  chunky: { head: 0.98, girth: 1.72 },
  noodle: { head: 1.16, girth: 0.12, tall: 0.97 },
  tall: { head: 0.62, girth: 0.84, tall: 1.08 },
};

/** Drawings can move on twos or threes (12 or 8 drawings a second), like hand animation. */
export function artTime(t: number, s: VisualStyle): number {
  const fps = s.steps === 'threes' ? 8 : s.steps === 'twos' ? 12 : 0;
  return fps ? Math.floor(t * fps + 1e-6) / fps : t;
}

const WOBBLE: Record<string, number> = { sketch: 9, brush: 7 };
const FILL_WOBBLE: Record<string, number> = { watercolour: 12, chalk: 7, paper: 4 };

/** How wide the border round a cut-out piece is, in px. */
const RIM: Record<string, number> = { thin: 6, thick: 12 };

/** A style with a set is cut out clean, and noise over three sheets a frame took four seconds of it. */
const wobble = (s: VisualStyle) => (s.set && s.fill === 'paper' && !WOBBLE[s.line ?? ''] ? 0 : Math.max(WOBBLE[s.line ?? ''] ?? 0, FILL_WOBBLE[s.fill ?? ''] ?? 0));

/** The scene's own CSS rules, under a class that belongs to this scene only. */
export const StyleDefs: React.FC<{ id: string; style: VisualStyle }> = ({ id, style }) => {
  const edge = PLACE_LINE[style.line ?? ''];
  const whole = ':not([width="1080"]):not([width="1480"])';
  const css = [
    edge ? `.${id} rect:not([stroke])${whole}, .${id} path[fill]:not([fill="none"]):not([stroke]) { stroke: ${style.ink ?? '#1b1b1b'}; stroke-width: ${edge}px; stroke-linejoin: round; }` : '',
    style.corners === 'sharp' ? `.${id} rect${whole} { rx: 0; ry: 0; }` : '',
    style.corners === 'round' ? `.${id} rect${whole} { rx: 16px; ry: 16px; }` : '',
  ].join('\n');
  return <style>{css}</style>;
};

/** Hand-drawn edges shift the picture's border too: draw places a little past the frame. */
const bleed = (style: VisualStyle) => (wobble(style) ? 'scale(1.025)' : undefined);

/** The shadow or halo a cut-out piece throws: across, down, blur, colour, strength. */
function shadows(style: VisualStyle): [number, number, number, string, number][] {
  const out: [number, number, number, string, number][] = [];
  if (style.fill === 'paper') out.push([8, 12, 5, 'rgb(30,15,10)', 0.35]);
  if (style.fill === 'riso') out.push([9, 5, 0, style.palette?.[4] ?? '#ff5a5a', 0x88 / 255]);
  if (style.light === 'glow') out.push([0, 0, 26, 'rgb(255,240,200)', 0.55]);
  return out;
}

const colouring = (style: VisualStyle) =>
  style.light === 'noir' ? 'saturate(0.82)' : style.light === 'golden' ? 'sepia(0.14) saturate(1.15)' : '';

/**
 * Everything is drawn on one sheet: a box the size of the frame and its bleed, cut off at the
 * edges and too clear to see. Without it the browser keeps a drawing's far-apart pieces on layers
 * of their own (18 for a kitchen with one person in it), so it can't work the style's filter out
 * until it puts the picture together, which it does about eight times a frame: 900 ms of it.
 */
const SHEET: React.CSSProperties = { position: 'absolute', left: FULL.x, top: FULL.y, width: FULL.width, height: FULL.height, overflow: 'hidden', background: 'rgba(0,0,0,0.001)' };
const ON_SHEET: React.CSSProperties = { position: 'absolute', left: -FULL.x, top: -FULL.y, width: 1080, height: 1920 };

/**
 * One drawn thing in the reel's style: hand-made edges, pooled pigment, a paper shadow.
 *
 * - `place`: the scenery behind everything, which fills the frame.
 * - `front`: the bits of scenery that stand in front of the cast.
 * - `piece`: a figure or an object.
 *
 * A filter is worked out for its whole area on every frame, empty or not, so one that covers
 * only what is drawn costs a fraction of one that covers the frame, and looks the same.
 */
export const Drawn: React.FC<{ style: VisualStyle; t: number; part: 'place' | 'front' | 'piece'; className?: string; /** How far out of focus it is, in px. */ soft?: number; children: React.ReactNode }> = ({
  style,
  t,
  part,
  className,
  soft,
  children,
}) => {
  const id = useId();
  const drawing = useRef<HTMLDivElement>(null);
  const filter = useRef<SVGFilterElement>(null);
  const amount = wobble(style);
  const cast = part === 'piece' ? shadows(style) : [];
  // Cut out like a sticker: a border all the way round every piece.
  const rim = part === 'piece' ? RIM[style.set?.edge ?? 'none'] ?? 0 : 0;
  const live = amount > 0 || cast.length > 0 || rim > 0;
  const treat = useMemo(() => treatment(style), [style]);
  useLayoutEffect(() => {
    if (treat && drawing.current) recolour(drawing.current, treat, part, style.colours === 'lines');
  });
  useLayoutEffect(() => {
    if (!live || part === 'place' || !drawing.current || !filter.current) return;
    const box = drawnBounds(drawing.current);
    for (const [k, v] of Object.entries(box)) filter.current.setAttribute(k, String(v));
  });
  // Sketchy lines are redrawn a few times a second, so they breathe.
  const seed = style.line === 'sketch' ? 1 + (Math.floor(t * 6) % 3) : 1;
  const washed = style.fill === 'watercolour';
  const css = [live ? `url("#${id}")` : '', colouring(style), soft ? `blur(${soft}px)` : ''].filter(Boolean).join(' ') || undefined;
  return (
    <AbsoluteFill className={className} style={{ transform: part === 'piece' ? undefined : bleed(style) }}>
      {live ? (
        <svg width={0} height={0} style={{ position: 'absolute' }}>
          <filter ref={filter} id={id} filterUnits="userSpaceOnUse" {...FULL} colorInterpolationFilters="sRGB">
            {amount ? (
              <>
                <feTurbulence type="fractalNoise" baseFrequency={washed ? 0.007 : 0.022} numOctaves={1} seed={seed} result="n" />
                <feDisplacementMap in="SourceGraphic" in2="n" scale={amount} xChannelSelector="R" yChannelSelector="G" result="d" />
              </>
            ) : null}
            {washed && part !== 'place' ? (
              <>
                {/* Pigment pools: the same noise lightens and darkens the wash unevenly. */}
                <feColorMatrix in="n" type="matrix" values="0.7 0 0 0 0.17  0.7 0 0 0 0.17  0.7 0 0 0 0.17  0 0 0 0 1" result="wash" />
                <feBlend in="wash" in2="d" mode="soft-light" result="b" />
                <feComposite in="b" in2="d" operator="in" />
              </>
            ) : null}
            {rim ? (
              <>
                {/* Blurred and cut off again where a trace is left: a tenth of the time feMorphology takes. */}
                {/* Steam and shadows aren't cut out: only what is solid gets a border. */}
                <feColorMatrix in={amount ? 'd' : 'SourceGraphic'} type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 8 -5" />
                <feGaussianBlur stdDeviation={rim * 0.62} />
                <feColorMatrix type="matrix" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 22 -0.9" result="fat" />
                <feFlood floodColor={style.set!.edge_color} />
                <feComposite in2="fat" operator="in" result="rim" />
                <feMerge>
                  <feMergeNode in="rim" />
                  <feMergeNode in={amount ? 'd' : 'SourceGraphic'} />
                </feMerge>
              </>
            ) : null}
            {cast.map(([dx, dy, blur, color, strength], i) => (
              <feDropShadow key={i} dx={dx} dy={dy} stdDeviation={blur} floodColor={color} floodOpacity={strength} />
            ))}
          </filter>
        </svg>
      ) : null}
      <AbsoluteFill style={{ filter: css }}>
        <div style={SHEET}>
          <div ref={drawing} style={ON_SHEET}>
            {children}
          </div>
        </div>
      </AbsoluteFill>
      {/* A place fills the frame, so its pigment can be a picture laid over it. */}
      {washed && part === 'place' ? (
        <div style={{ position: 'absolute', left: WASH.x, top: WASH.y, width: WASH.spanX, height: WASH.spanY, backgroundImage: grainImage(WASH), backgroundSize: '100% 100%', mixBlendMode: 'soft-light' }} />
      ) : null}
    </AbsoluteFill>
  );
};

/** The grain each medium leaves: paper fibre, chalk dust, riso ink. */
const FILL_GRAIN: Record<string, Grain> = {
  watercolour: mediumGrain('0.6', 4),
  paper: mediumGrain('0.035 0.4', 4),
  chalk: mediumGrain('0.75', 7),
  riso: mediumGrain('0.9', 2),
};
/** Everything a style needs drawn before a reel's first frame. */
export const grainOf = (style: VisualStyle): Grain[] => {
  const grain = FILL_GRAIN[style.fill ?? ''];
  const marks: Record<string, Grain> = { hatch: HATCH, halftone: HALFTONE, watercolour: WASH, riso: risoDots(style.ink) };
  return [grain, marks[style.fill ?? '']].filter((g): g is Grain => Boolean(g));
};

/** The marks a medium leaves over the drawing (hatching, dots, paper fibre) and its light. */
export const Medium: React.FC<{ style: VisualStyle }> = ({ style }) => {
  const over: React.CSSProperties[] = [];
  switch (style.fill) {
    case 'hatch':
      over.push({ backgroundImage: grainImage(HATCH) });
      break;
    case 'halftone':
      over.push({ backgroundImage: grainImage(HALFTONE) });
      break;
    case 'gradient':
      over.push({ backgroundImage: 'linear-gradient(180deg, rgba(255,255,255,0.2) 0%, transparent 40%, rgba(0,0,0,0.42) 100%)', mixBlendMode: 'soft-light' });
      break;
    case 'watercolour':
    case 'paper':
      over.push({ backgroundImage: grainImage(FILL_GRAIN[style.fill]!), mixBlendMode: 'soft-light', opacity: 0.42 });
      break;
    case 'chalk':
      over.push({ backgroundImage: grainImage(FILL_GRAIN.chalk!), mixBlendMode: 'overlay', opacity: 0.6 });
      break;
    case 'riso':
      over.push({ backgroundImage: grainImage(risoDots(style.ink)) });
      over.push({ backgroundImage: grainImage(FILL_GRAIN.riso!), mixBlendMode: 'soft-light', opacity: 0.95 });
      break;
  }
  switch (style.light) {
    case 'noir':
      over.push({ background: 'radial-gradient(ellipse 90% 62% at 50% 58%, transparent 45%, rgba(4,6,14,0.34) 100%)' });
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

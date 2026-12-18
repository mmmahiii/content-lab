/** Text layers: any bundled font, any treatment, animated by whole block, line, word or letter. */
import React from 'react';
import { clampWeight, cssFamily } from './fonts';
import { combine, enter, exit, idle, lifecycle, rng, toStyle, UNIT_OF, type Look } from './motion';
import type { Effect, TextLayer } from './schema';

let ctx: CanvasRenderingContext2D | null = null;
export function measure(text: string, font: string, tracking: number, size: number): number {
  if (typeof document === 'undefined') return text.length * size * 0.55;
  ctx ??= document.createElement('canvas').getContext('2d');
  if (!ctx) return text.length * size * 0.55;
  ctx.font = font;
  return ctx.measureText(text).width + tracking * size * text.length;
}

export function applyCase(text: string, c: TextLayer['case']): string {
  if (c === 'upper') return text.toUpperCase();
  if (c === 'lower') return text.toLowerCase();
  if (c === 'title') return text.replace(/\b\w/g, (m) => m.toUpperCase());
  return text;
}

export interface Fitted {
  lines: string[];
  size: number;
  lineH: number;
}

/** Wrap to the box width and shrink until the block fits the most height allowed. */
export function fitText(layer: TextLayer): Fitted {
  const text = applyCase(layer.text, layer.case);
  const weight = clampWeight(layer.font, layer.weight);
  const tracking = (layer.tracking ?? 0) / 100;
  const plate = layer.plate ?? 'none';
  // Lines that each carry their own plate need air between them, or the plates overlap.
  const linePlate = ['box', 'highlight', 'brush', 'tape'].includes(plate);
  const lh = Math.max(layer.line_height ?? 1.08, linePlate ? 1.28 : 0.82);
  // Horizontal padding each plate draws around the words (in ems, per side), so wrapping
  // leaves room for it and the browser never has to break a line on its own.
  const PAD: Record<string, number> = {
    box: 0.28, pill: 0.7, highlight: 0.1, brush: 0.25, bar: 0.5, tape: 0.5, glass: 0.6, 'outline-box': 0.58,
    sticker: 0.62, card: 0.6, speech: 0.6, thought: 0.6, shout: 0.6, 'stamp-frame': 0.6,
  };
  const padX = (PAD[plate] ?? 0) + 0.06;
  const maxH = layer.max_h ?? 900;
  let size = Math.max(18, layer.size);
  for (;;) {
    const font = `${layer.italic ? 'italic ' : ''}${weight} ${size}px ${cssFamily(layer.font)}`;
    const width = layer.w - padX * size * 2;
    const lines: string[] = [];
    let widest = 0;
    const wrap = (words: string[], w: number): string[] => {
      const out: string[] = [];
      let cur = '';
      for (const word of words) {
        const trial = cur ? `${cur} ${word}` : word;
        if (!cur || measure(trial, font, tracking, size) <= w) cur = trial;
        else {
          out.push(cur);
          cur = word;
        }
      }
      if (cur) out.push(cur);
      return out;
    };
    for (const para of text.split('\n')) {
      const words = para.split(/\s+/).filter(Boolean);
      let best = wrap(words, width);
      // Balance the lines: the narrowest width that still needs no more lines, so a
      // last line is never a lonely word.
      if (best.length > 1) {
        let lo = width * 0.4;
        let hi = width;
        for (let k = 0; k < 10; k++) {
          const mid = (lo + hi) / 2;
          const trial = wrap(words, mid);
          if (trial.length <= best.length && trial.every((l) => measure(l, font, tracking, size) <= width)) {
            hi = mid;
          } else lo = mid;
        }
        const tight = wrap(words, hi);
        if (tight.length <= best.length) best = tight;
      }
      lines.push(...best);
    }
    for (const line of lines) widest = Math.max(widest, measure(line, font, tracking, size));
    const h = lines.length * size * lh;
    if ((h <= maxH && widest <= width * 1.02) || size <= 22) return { lines, size, lineH: size * lh };
    size = Math.floor(size * 0.93);
  }
}

function shadowCss(layer: TextLayer, size: number): string | undefined {
  const c = layer.shadow_color ?? 'rgba(0,0,0,0.55)';
  switch (layer.shadow) {
    case 'soft':
      return `0 ${size * 0.04}px ${size * 0.25}px ${c}`;
    case 'hard':
      return `${size * 0.06}px ${size * 0.06}px 0 ${layer.shadow_color ?? '#000'}`;
    case 'glow':
      return `0 0 ${size * 0.2}px ${layer.shadow_color ?? layer.color ?? '#fff'}, 0 0 ${size * 0.5}px ${layer.shadow_color ?? layer.color ?? '#fff'}`;
    case 'neon': {
      const g = layer.shadow_color ?? layer.color ?? '#ff3df2';
      return `0 0 4px #fff, 0 0 ${size * 0.12}px ${g}, 0 0 ${size * 0.3}px ${g}, 0 0 ${size * 0.6}px ${g}`;
    }
    case 'long': {
      const col = layer.shadow_color ?? '#000';
      return Array.from({ length: 12 }, (_, i) => `${i + 1}px ${i + 1}px 0 ${col}`).join(',');
    }
    case 'lift':
      return `0 ${size * 0.08}px ${size * 0.08}px rgba(0,0,0,0.35), 0 ${size * 0.02}px 0 rgba(0,0,0,0.25)`;
    case 'outline':
      return undefined;
    default:
      return undefined;
  }
}

const SCRAMBLE = '#$%&*+?!/<>=@0123456789ABCDEFGHJKLMNPQRSTUVWXYZ';

function emphasised(layer: TextLayer, word: string): boolean {
  const w = word.toLowerCase().replace(/[^\p{L}\p{N}']/gu, '');
  return (layer.emphasis ?? []).some((e) =>
    e
      .toLowerCase()
      .split(/\s+/)
      .some((part) => part.replace(/[^\p{L}\p{N}']/gu, '') === w && w.length > 0),
  );
}

function emphasisStyle(layer: TextLayer, size: number): React.CSSProperties {
  const col = layer.emphasis_color ?? '#ffd400';
  switch (layer.emphasis_style) {
    case 'highlight':
      return { background: col, color: layer.plate === 'highlight' ? undefined : '#111', padding: '0 0.12em', borderRadius: 6, WebkitTextFillColor: '#111' };
    case 'underline':
      return { textDecoration: `underline ${col}`, textDecorationThickness: size * 0.08, textUnderlineOffset: size * 0.12 };
    case 'circle':
      return { outline: `${Math.max(4, size * 0.06)}px solid ${col}`, borderRadius: '50%', padding: '0 0.18em', outlineOffset: 2 };
    case 'strike':
      return { textDecoration: `line-through ${col}`, textDecorationThickness: size * 0.09 };
    case 'box':
      return { background: col, color: '#111', WebkitTextFillColor: '#111', padding: '0 0.15em' };
    case 'bigger':
      return { fontSize: '1.25em', color: col, WebkitTextFillColor: col };
    case 'italic':
      return { fontStyle: 'italic', color: col, WebkitTextFillColor: col };
    case 'font':
      return {
        fontFamily: cssFamily(layer.emphasis_font ?? 'playfair-italic'),
        color: col,
        WebkitTextFillColor: col,
        fontWeight: clampWeight(layer.emphasis_font ?? 'playfair-italic', 700),
      };
    default:
      return { color: col, WebkitTextFillColor: col };
  }
}

function plateStyle(layer: TextLayer, size: number): { line?: React.CSSProperties; block?: React.CSSProperties } {
  const col = layer.plate_color ?? '#ffffff';
  switch (layer.plate) {
    case 'box':
      return { line: { background: col, padding: `${size * 0.06}px ${size * 0.28}px`, borderRadius: size * 0.16, boxDecorationBreak: 'clone' } };
    case 'pill':
      return { block: { background: col, padding: `${size * 0.35}px ${size * 0.7}px`, borderRadius: 999 } };
    case 'highlight':
      return { line: { backgroundImage: `linear-gradient(transparent 52%, ${col} 52%, ${col} 92%, transparent 92%)`, padding: `0 ${size * 0.1}px` } };
    case 'brush':
      return { line: { background: col, padding: `0 ${size * 0.25}px`, borderRadius: `${size * 0.5}px ${size * 0.15}px ${size * 0.6}px ${size * 0.2}px`, transform: 'rotate(-1deg)' } };
    case 'bar':
      return { block: { background: col, padding: `${size * 0.3}px ${size * 0.5}px`, marginLeft: -40, marginRight: -40 } };
    case 'tape':
      return { block: { background: col, padding: `${size * 0.25}px ${size * 0.5}px`, transform: 'rotate(-2.5deg)', boxShadow: '0 6px 18px rgba(0,0,0,0.25)', opacity: 0.96 } };
    case 'glass':
      return { block: { background: 'rgba(255,255,255,0.16)', backdropFilter: 'blur(18px)', border: '2px solid rgba(255,255,255,0.35)', padding: `${size * 0.4}px ${size * 0.55}px`, borderRadius: size * 0.35 } };
    case 'outline-box':
      return { block: { border: `${Math.max(4, size * 0.06)}px solid ${col}`, padding: `${size * 0.35}px ${size * 0.5}px` } };
    case 'sticker':
      return { block: { background: col, padding: `${size * 0.3}px ${size * 0.5}px`, borderRadius: size * 0.3, border: '10px solid #fff', boxShadow: '0 10px 24px rgba(0,0,0,0.3)', transform: 'rotate(-3deg)' } };
    case 'card':
      return { block: { background: col, padding: `${size * 0.6}px ${size * 0.6}px`, borderRadius: size * 0.3, boxShadow: '0 24px 60px rgba(0,0,0,0.35)' } };
    case 'underline':
      return { line: { borderBottom: `${Math.max(5, size * 0.07)}px solid ${col}` } };
    case 'speech':
    case 'thought':
    case 'shout':
      return {
        block: {
          position: 'relative',
          background: col,
          color: '#111',
          WebkitTextFillColor: layer.color ? undefined : '#111',
          padding: `${size * 0.4}px ${size * 0.6}px`,
          borderRadius: layer.plate === 'shout' ? size * 0.12 : size * 0.7,
          border: `${Math.max(5, size * 0.07)}px solid ${layer.plate === 'thought' ? 'rgba(0,0,0,0.25)' : '#111'}`,
          transform: layer.plate === 'shout' ? 'rotate(-2deg) skewX(-4deg)' : undefined,
        },
      };
    case 'stamp-frame':
      return { block: { border: `${Math.max(6, size * 0.08)}px double ${col}`, padding: `${size * 0.25}px ${size * 0.5}px`, borderRadius: 8 } };
    default:
      return {};
  }
}

export const TextLayerView: React.FC<{ layer: TextLayer; t: number; sceneSeconds: number; index: number }> = ({
  layer,
  t,
  sceneSeconds,
  index,
}) => {
  const life = lifecycle(t, sceneSeconds, layer);
  if (!life.visible) return null;
  const fit = fitText(layer);
  const { size } = fit;
  const effect: Effect = layer.effect ?? 'fade';
  const unit = UNIT_OF[effect];
  const weight = clampWeight(layer.font, layer.weight);
  const align = layer.align ?? 'center';
  const plate = plateStyle(layer, size);
  const fill: React.CSSProperties = layer.gradient?.length
    ? {
        backgroundImage: `linear-gradient(${layer.gradient_angle ?? 90}deg, ${layer.gradient.join(', ')})`,
        WebkitBackgroundClip: 'text',
        backgroundClip: 'text',
        WebkitTextFillColor: 'transparent',
        color: 'transparent',
      }
    : { color: layer.color ?? '#ffffff' };
  const strokeW = layer.shadow === 'outline' ? Math.max(3, size * 0.07) : layer.stroke_width ?? 0;
  const stroke: React.CSSProperties = strokeW
    ? { WebkitTextStroke: `${strokeW}px ${layer.stroke ?? '#000'}`, paintOrder: 'stroke fill' }
    : {};

  const dur = Math.max(0.05, layer.duration ?? 0.5);
  const totalWords = fit.lines.reduce((n, l) => n + l.split(' ').length, 0);
  const totalLetters = fit.lines.reduce((n, l) => n + l.length, 0);
  const unitDur = unit === 'letter' ? Math.min(0.35, dur) : unit === 'word' ? Math.min(0.4, dur) : Math.min(0.5, dur);
  const count = unit === 'letter' ? totalLetters : unit === 'word' ? totalWords : fit.lines.length;
  const gap = count > 1 ? Math.max(0, dur * 1.6 - unitDur) / (count - 1) : 0;
  const unitLook = (i: number): React.CSSProperties => {
    const p = (life.since - i * gap) / unitDur;
    return toStyle(enter(effect, p, i, index));
  };

  // Typewriter and scramble change the characters shown.
  let shownChars = Infinity;
  if (effect === 'typewriter') shownChars = Math.floor(Math.max(0, life.since) * Math.max(18, totalLetters / (dur * 1.6)));
  const scrambleP = effect === 'scramble' ? life.since / (dur * 1.4) : 1;

  const block = combine(
    unit ? { ...enter('none', 1) } : enter(effect, life.p, 0, index),
    idle(layer.idle, Math.max(0, life.since), index),
    exit(layer.exit, life.exitP),
  );
  const hue = layer.idle === 'rainbow' ? `hue-rotate(${((life.since * 90) % 360).toFixed(0)}deg)` : '';

  let letterIndex = 0;
  let wordIndex = 0;
  const r = rng(`scr${index}`);
  const lines = fit.lines.map((line, li) => {
    const words = line.split(' ');
    const content = words.map((word, wi) => {
      const emph = emphasised(layer, word) ? emphasisStyle(layer, size) : undefined;
      const wordStart = letterIndex;
      let shown = word;
      if (Number.isFinite(shownChars)) {
        const left = shownChars - wordStart;
        shown = left <= 0 ? '' : word.slice(0, left);
      }
      if (scrambleP < 1) {
        shown = word
          .split('')
          .map((ch, k) => ((k + wordStart) / Math.max(1, totalLetters) < scrambleP ? ch : SCRAMBLE[Math.floor(r() * SCRAMBLE.length)]))
          .join('');
      }
      let inner: React.ReactNode = shown;
      if (unit === 'letter') {
        inner = word.split('').map((ch, k) => (
          <span key={k} style={{ display: 'inline-block', ...fill, ...unitLook(wordStart + k), ...emph }}>
            {ch}
          </span>
        ));
      }
      letterIndex += word.length + 1;
      const wi2 = wordIndex++;
      const style: React.CSSProperties = {
        display: 'inline-block',
        whiteSpace: 'pre',
        ...(unit === 'letter' ? {} : fill),
        ...(unit === 'word' ? unitLook(wi2) : {}),
        ...emph,
      };
      return (
        <React.Fragment key={wi}>
          <span style={style}>{shown === '' && unit !== 'letter' ? '\u200b' : inner}</span>
          {wi < words.length - 1 ? ' ' : ''}
        </React.Fragment>
      );
    });
    return (
      <div
        key={li}
        style={{
          lineHeight: `${fit.lineH}px`,
          ...(unit === 'line' ? unitLook(li) : {}),
        }}
      >
        <span style={{ ...plate.line, display: plate.line ? 'inline' : undefined, WebkitBoxDecorationBreak: 'clone' }}>{content}</span>
      </div>
    );
  });

  return (
    <div
      style={{
        position: 'absolute',
        left: layer.x,
        top: layer.y,
        width: layer.w,
        textAlign: align,
        fontFamily: cssFamily(layer.font),
        fontWeight: weight,
        fontStyle: layer.italic ? 'italic' : 'normal',
        fontSize: size,
        letterSpacing: layer.tracking ? `${layer.tracking / 100}em` : undefined,
        textShadow: shadowCss(layer, size),
        mixBlendMode: (layer.blend as React.CSSProperties['mixBlendMode']) ?? undefined,
        transformOrigin: align === 'left' ? 'left center' : align === 'right' ? 'right center' : 'center center',
        ...toStyle({ ...block, rot: block.rot + (layer.rotate ?? 0), opacity: block.opacity * (layer.opacity ?? 1) } as Look, hue),
      }}
    >
      <div
        style={{
          display: plate.block ? 'inline-block' : 'block',
          ...plate.block,
          ...(layer.gradient?.length ? {} : fill),
          ...stroke,
        }}
      >
        {lines}
        {(layer.plate === 'speech' || layer.plate === 'thought' || layer.plate === 'shout') && <BubbleTail layer={layer} size={size} />}
      </div>
    </div>
  );
};

/** The pointer under a speech bubble (or trailing dots under a thought bubble). */
const BubbleTail: React.FC<{ layer: TextLayer; size: number }> = ({ layer, size }) => {
  const col = layer.plate_color ?? '#ffffff';
  const side = layer.tail ?? 'left';
  const left = side === 'left' ? '18%' : side === 'right' ? '72%' : '45%';
  const u = Math.max(30, size * 0.6);
  if (layer.plate === 'thought') {
    return (
      <div style={{ position: 'absolute', left, top: '100%' }}>
        {[0.42, 0.26].map((r, i) => (
          <div key={i} style={{ position: 'absolute', left: (side === 'right' ? 1 : -1) * i * u * 0.5, top: i * u * 0.55 + 6, width: u * r * 2, height: u * r * 2, borderRadius: '50%', background: col, border: '4px solid rgba(0,0,0,0.25)' }} />
        ))}
      </div>
    );
  }
  const flip = side === 'right' ? -1 : 1;
  return (
    <svg width={u} height={u} viewBox="0 0 40 40" style={{ position: 'absolute', left, top: '100%', marginTop: -Math.max(5, size * 0.07) - 1, overflow: 'visible', transform: `scaleX(${flip})` }}>
      <path d={layer.plate === 'shout' ? 'M0 0 L14 30 L18 14 L34 38 L26 0Z' : 'M2 0 Q4 26 -4 40 Q22 26 30 0Z'} fill={col} stroke="#111" strokeWidth={Math.max(3, size * 0.035)} strokeLinejoin="round" />
      <rect x={1} y={-6} width={30} height={8} fill={col} />
    </svg>
  );
};

/** Everything that isn't plain text: media frames, backgrounds, shapes, chats, notes, lists, counters, SVG. */
import React, { useLayoutEffect, useRef } from 'react';
import { Img, OffthreadVideo } from 'remotion';
import { clampWeight, cssFamily } from './fonts';
import { poseAnimations, type Posed } from './freeze';
import { CRT_EDGES, FILM_GRAIN, grainImage } from './grain';
import { clamp01, combine, easeOut, enter, exit, idle, lifecycle, toStyle } from './motion';
import type {
  Background,
  ChatLayer,
  CounterLayer,
  DesignedReelProps,
  ListLayer,
  MediaLayer,
  NoteLayer,
  ShapeLayer,
  SvgLayer,
} from './schema';
import { lineWeight, useVisualStyle } from './Style';
import { FRAME_H as H, FRAME_W as W } from './schema';
import { WORLDS } from './Worlds';

type Media = DesignedReelProps['media'];

export function mediaFilter(filter?: string, duo?: string[]): string {
  switch (filter) {
    case 'bw':
      return 'grayscale(1) contrast(1.15)';
    case 'high-contrast':
      return 'contrast(1.45) saturate(1.2)';
    case 'faded':
      return 'contrast(0.85) saturate(0.7) brightness(1.08)';
    case 'warm':
      return 'sepia(0.25) saturate(1.25) hue-rotate(-8deg)';
    case 'cool':
      return 'saturate(0.9) hue-rotate(12deg) brightness(0.95)';
    case 'blur':
      return 'blur(14px)';
    case 'posterize':
      return 'contrast(1.8) saturate(1.6)';
    case 'invert':
      return 'invert(1) hue-rotate(180deg)';
    case 'sepia':
      return 'sepia(0.85) contrast(1.05)';
    case 'duotone':
    case 'halftone':
      return 'grayscale(1) contrast(1.3)';
    default:
      return duo ? 'grayscale(1) contrast(1.2)' : '';
  }
}

function moveTransform(move: string | undefined, t: number, seconds: number): string {
  const p = clamp01(t / Math.max(0.1, seconds));
  switch (move) {
    case 'push':
      return `scale(${1.04 + 0.12 * p})`;
    case 'pull':
      return `scale(${1.16 - 0.12 * p})`;
    case 'pan-left':
      return `scale(1.18) translateX(${4 - 8 * p}%)`;
    case 'pan-right':
      return `scale(1.18) translateX(${-4 + 8 * p}%)`;
    case 'rise':
      return `scale(1.15) translateY(${3 - 6 * p}%)`;
    case 'sink':
      return `scale(1.15) translateY(${-3 + 6 * p}%)`;
    case 'handheld':
      return `scale(1.1) translate(${0.6 * Math.sin(t * 1.7)}%, ${0.5 * Math.cos(t * 1.3)}%) rotate(${0.4 * Math.sin(t)}deg)`;
    default:
      return 'scale(1.01)';
  }
}

const MediaFill: React.FC<{ media: Media; index: number | undefined; base: string; t: number; seconds: number; move?: string; filter?: string; duo?: string[] }> = ({
  media,
  index,
  base,
  t,
  seconds,
  move,
  filter,
  duo,
}) => {
  const m = index !== undefined ? media[index] : undefined;
  if (!m) return <div style={{ position: 'absolute', inset: 0, background: '#111' }} />;
  const src = m.src.startsWith('http') ? m.src : `${base}/${m.src}`;
  const style: React.CSSProperties = {
    position: 'absolute',
    inset: 0,
    width: '100%',
    height: '100%',
    objectFit: 'cover',
    transform: moveTransform(move, t, seconds),
    filter: mediaFilter(filter, duo) || undefined,
  };
  const el = m.type === 'video' ? <OffthreadVideo src={src} muted style={style} startFrom={Math.round((m.start ?? 0) * 30)} /> : <Img src={src} style={style} />;
  const tone = filter === 'duotone' || duo ? duo ?? ['#1b0b3a', '#ff6ec7'] : null;
  return (
    <div style={{ position: 'absolute', inset: 0, overflow: 'hidden' }}>
      {el}
      {tone && (
        <>
          <div style={{ position: 'absolute', inset: 0, background: tone[1], mixBlendMode: 'multiply' }} />
          <div style={{ position: 'absolute', inset: 0, background: tone[0], mixBlendMode: 'lighten' }} />
        </>
      )}
      {filter === 'halftone' && (
        <div style={{ position: 'absolute', inset: 0, backgroundImage: 'radial-gradient(rgba(0,0,0,0.55) 30%, transparent 32%)', backgroundSize: '9px 9px', mixBlendMode: 'multiply' }} />
      )}
    </div>
  );
};

function patternCss(pattern: string, c: string[], t: number, speed: number): React.CSSProperties {
  const a = c[0] ?? '#111';
  const b = c[1] ?? '#333';
  const k = c[2] ?? b;
  const drift = (t * 30 * speed) % 200;
  switch (pattern) {
    case 'dots':
      return { background: `radial-gradient(${b} 18%, transparent 20%) ${drift}px ${drift}px / 60px 60px, ${a}` };
    case 'grid':
      return { background: `linear-gradient(${b} 2px, transparent 2px) 0 ${drift}px / 90px 90px, linear-gradient(90deg, ${b} 2px, transparent 2px) ${drift}px 0 / 90px 90px, ${a}` };
    case 'stripes':
      return { background: `repeating-linear-gradient(45deg, ${a} 0 40px, ${b} 40px 80px)`, backgroundPosition: `${drift}px 0` };
    case 'checker':
      return { background: `conic-gradient(${a} 25%, ${b} 0 50%, ${a} 0 75%, ${b} 0) ${drift}px ${drift}px / 160px 160px` };
    case 'rays':
      return { background: `repeating-conic-gradient(from ${t * 10 * speed}deg at 50% 45%, ${a} 0 10deg, ${b} 10deg 20deg)` };
    case 'waves':
      return { background: `repeating-radial-gradient(circle at 50% ${120 + drift}%, ${a} 0 40px, ${b} 40px 80px)` };
    case 'halftone':
      return { background: `radial-gradient(circle, ${b} 35%, transparent 37%) 0 0 / 22px 22px, ${a}` };
    case 'zigzag':
      return { background: `linear-gradient(135deg, ${b} 25%, transparent 25%) -50px 0 / 100px 100px, linear-gradient(225deg, ${b} 25%, transparent 25%) -50px 0 / 100px 100px, linear-gradient(315deg, ${b} 25%, transparent 25%) 0 0 / 100px 100px, linear-gradient(45deg, ${b} 25%, ${a} 25%) 0 0 / 100px 100px`, backgroundPositionY: `${drift}px` };
    case 'plus':
      return { background: `linear-gradient(${b} 0 0) center / 6px 40px no-repeat, linear-gradient(${b} 0 0) center / 40px 6px no-repeat, ${a}`, backgroundSize: '6px 40px, 40px 6px', backgroundRepeat: 'repeat' };
    case 'memphis':
      return { background: `radial-gradient(${k} 12px, transparent 13px) 0 ${drift}px / 160px 160px, linear-gradient(60deg, transparent 46%, ${b} 46% 54%, transparent 54%) ${drift}px 40px / 120px 120px, ${a}` };
    case 'paper':
      return { background: `repeating-linear-gradient(0deg, transparent 0 58px, ${b} 58px 60px), ${a}` };
    case 'topography':
      return { background: `repeating-radial-gradient(ellipse at 30% 40%, ${a} 0 22px, ${b} 22px 25px)` };
    case 'noise':
    default:
      return { background: a };
  }
}

/** Which part of a drawn place a shot shows. Zooms hold the floor line still, so feet stay on it. */
const VIEW_SHOTS: Record<string, { k: number; ox: number; flip?: boolean }> = {
  left: { k: 1.3, ox: 0 },
  right: { k: 1.3, ox: 1080 },
  close: { k: 1.6, ox: 700 },
  mirrored: { k: 1, ox: 540, flip: true },
};
const FLOOR_Y = 1500;

const PlaceShot: React.FC<{ view?: string; children: React.ReactNode }> = ({ view, children }) => {
  const v = VIEW_SHOTS[view ?? 'wide'];
  if (!v) return <>{children}</>;
  return (
    <div style={{ position: 'absolute', inset: 0, transform: `scale(${v.flip ? -v.k : v.k}, ${v.k})`, transformOrigin: `${v.ox}px ${FLOOR_Y}px` }}>{children}</div>
  );
};

/** The boxes kept clear for words, in the place's own coordinates before the shot's zoom. */
function seenThrough(keep: number[][] | undefined, view?: string): number[][] | undefined {
  const v = VIEW_SHOTS[view ?? 'wide'];
  if (!v) return keep;
  // What the zoom crops away counts as taken too, so windows and clocks go where they show.
  const top = FLOOR_Y - FLOOR_Y / v.k;
  const x0 = v.ox - v.ox / v.k;
  const x1 = x0 + 1080 / v.k;
  const cropped = v.k > 1 ? [[-900, -900, 2900, 900 + top], [-900, -900, 900 + x0, 3000], [x1, -900, 900, 3000]] : [];
  const words = (keep ?? []).map(([x = 0, y = 0, w = 0, h = 0]) => {
    const left = v.ox + (x - v.ox) / v.k;
    return [v.flip ? 1080 - x - w : left, FLOOR_Y + (y - FLOOR_Y) / v.k, w / v.k, h / v.k];
  });
  return [...words, ...cropped];
}

/** The low sun or the dark of the hour, over the place only (never over the words). */
const TimeLight: React.FC<{ time?: string }> = ({ time }) => {
  const light: Record<string, string> = {
    dawn: 'linear-gradient(115deg, rgba(255,190,140,0.34) 0%, rgba(255,205,170,0.12) 45%, transparent 75%)',
    dusk: 'linear-gradient(180deg, rgba(255,120,60,0.22) 0%, transparent 60%)',
    night: 'linear-gradient(180deg, rgba(8,12,40,0.3) 0%, transparent 70%)',
  };
  return time && light[time] ? <div style={{ position: 'absolute', inset: 0, background: light[time] }} /> : null;
};

/** The desk, table or counter a character sits at, drawn in front of them. */
export const FrontView: React.FC<{ bg: Background; palette: string[] }> = ({ bg, palette }) => {
  const drawn = useVisualStyle();
  if (!bg.front || bg.front === 'none' || bg.front_y === undefined) return null;
  const y = bg.front_y;
  const top = (bg.colors ?? palette)[2] ?? '#8d6e63';
  const x = bg.front_x ?? 540;
  const right = x < 640;
  const lx = right ? x + 130 : x - 130;
  const mug = right ? x - 230 : x + 230;
  return (
    <svg width={1080} height={1920} viewBox="0 0 1080 1920" style={{ position: 'absolute', inset: 0 }}>
      <rect x={-200} y={y} width={1480} height={1920 - y + 200} fill={top} />
      <rect x={-200} y={y} width={1480} height={1920 - y + 200} fill="#2a1c14" opacity={0.42} />
      <rect x={-200} y={y + 34} width={1480} height={1920 - y + 200} fill="#000" opacity={0.32} />
      {bg.front === 'desk' && [90, 640].map((dx) => (
        <g key={dx}>
          <rect x={dx} y={y + 90} width={350} height={150} rx={10} fill="#000" opacity={0.16} />
          <circle cx={dx + 175} cy={y + 165} r={12} fill="#fff" opacity={0.4} />
        </g>
      ))}
      {bg.front === 'desk' ? (
        <g>
          <path d={`M${lx - 130} ${y + 4} L${lx - 112} ${y - 138} Q${lx - 110} ${y - 150} ${lx - 98} ${y - 150} H${lx + 98} Q${lx + 110} ${y - 150} ${lx + 112} ${y - 138} L${lx + 130} ${y + 4}Z`} fill="#cfd8dc" stroke={drawn.ink ?? '#1b1b1b'} strokeWidth={6 * lineWeight(drawn)} />
          <circle cx={lx} cy={y - 72} r={13} fill="#90a4ae" />
        </g>
      ) : null}
      <path d={`M${mug - 34} ${y - 66} h68 v44 q0 26 -34 26 q-34 0 -34 -26z M${mug + 34} ${y - 56} q30 4 0 34`} fill="#fff" stroke={drawn.ink ?? '#1b1b1b'} strokeWidth={6 * lineWeight(drawn)} />
    </svg>
  );
};

export const BackgroundView: React.FC<{ bg: Background; media: Media; base: string; t: number; seconds: number; seed: string; palette: string[] }> = ({
  bg,
  media,
  base,
  t,
  seconds,
  seed,
  palette,
}) => {
  const colors = bg.colors?.length ? bg.colors : palette;
  const speed = bg.speed ?? 1;
  let inner: React.ReactNode;
  switch (bg.kind) {
    case 'media':
      inner = <MediaFill media={media} index={bg.media} base={base} t={t} seconds={seconds} move={bg.move} filter={bg.filter} duo={bg.duo} />;
      break;
    case 'split': {
      const dir = bg.split ?? 'horizontal';
      const clipA = dir === 'vertical' ? 'inset(0 50% 0 0)' : dir === 'diagonal' ? 'polygon(0 0, 100% 0, 100% 40%, 0 60%)' : 'inset(0 0 50% 0)';
      const clipB = dir === 'vertical' ? 'inset(0 0 0 50%)' : dir === 'diagonal' ? 'polygon(0 60%, 100% 40%, 100% 100%, 0 100%)' : 'inset(50% 0 0 0)';
      inner = (
        <>
          <div style={{ position: 'absolute', inset: 0, clipPath: clipA }}>
            <MediaFill media={media} index={bg.media} base={base} t={t} seconds={seconds} move={bg.move ?? 'push'} filter={bg.filter} duo={bg.duo} />
          </div>
          <div style={{ position: 'absolute', inset: 0, clipPath: clipB }}>
            <MediaFill media={media} index={bg.media2 ?? bg.media} base={base} t={t} seconds={seconds} move="pull" filter={bg.filter} duo={bg.duo} />
          </div>
        </>
      );
      break;
    }
    case 'grid': {
      // A collage of footage tiles that land one after another, with a gutter between.
      const tiles = (bg.tiles?.length ? bg.tiles : [bg.media ?? 0, bg.media2 ?? bg.media ?? 0]).slice(0, 4);
      const g = bg.gutter ?? 14;
      const boxes: Array<[number, number, number, number]> =
        tiles.length <= 2
          ? [[0, 0, 1, 0.5], [0, 0.5, 1, 0.5]]
          : tiles.length === 3
            ? [[0, 0, 1, 0.55], [0, 0.55, 0.5, 0.45], [0.5, 0.55, 0.5, 0.45]]
            : [[0, 0, 0.5, 0.5], [0.5, 0, 0.5, 0.5], [0, 0.5, 0.5, 0.5], [0.5, 0.5, 0.5, 0.5]];
      inner = (
        <div style={{ position: 'absolute', inset: 0, background: colors[0] ?? '#111' }}>
          {tiles.map((m, i) => {
            const [bx, by, bw, bh] = boxes[i]!;
            const p = clamp01((t - i * 0.18) / 0.45);
            const k = easeOut(p);
            return (
              <div
                key={i}
                style={{
                  position: 'absolute',
                  left: bx * W + g / 2,
                  top: by * H + g / 2,
                  width: bw * W - g,
                  height: bh * H - g,
                  overflow: 'hidden',
                  borderRadius: bg.radius ?? 0,
                  opacity: k,
                  transform: `scale(${0.86 + 0.14 * k})`,
                }}
              >
                <MediaFill media={media} index={m} base={base} t={t} seconds={seconds} move={i % 2 ? 'pull' : 'push'} filter={bg.filter} duo={bg.duo} />
              </div>
            );
          })}
        </div>
      );
      break;
    }
    case 'world': {
      const World = WORLDS[bg.world ?? 'blobs'] ?? WORLDS.blobs!;
      inner = (
        <PlaceShot view={bg.view}>
          <World t={t} c={colors} seed={seed} speed={speed} keep={seenThrough(bg.keep_clear, bg.view)} time={bg.time} front={bg.front} />
          <TimeLight time={bg.time} />
        </PlaceShot>
      );
      break;
    }
    case 'pattern':
      inner = <div style={{ position: 'absolute', inset: 0, ...patternCss(bg.pattern ?? 'dots', colors, t, speed) }} />;
      break;
    case 'gradient': {
      const style = bg.style ?? 'linear';
      const ang = (bg.angle ?? 160) + t * 8 * speed;
      const list = colors.join(', ');
      const css =
        style === 'radial'
          ? `radial-gradient(circle at ${50 + 10 * Math.sin(t * 0.5)}% ${40 + 8 * Math.cos(t * 0.4)}%, ${list})`
          : style === 'conic'
            ? `conic-gradient(from ${ang}deg at 50% 50%, ${list}, ${colors[0]})`
            : `linear-gradient(${ang}deg, ${list})`;
      inner =
        style === 'mesh' || style === 'aurora' ? (
          <WORLDS.blobs t={t} c={colors} seed={seed} speed={speed} />
        ) : (
          <div style={{ position: 'absolute', inset: 0, background: css }} />
        );
      break;
    }
    default:
      inner = <div style={{ position: 'absolute', inset: 0, background: colors[0] ?? '#111' }} />;
  }
  return (
    <div style={{ position: 'absolute', inset: 0, overflow: 'hidden', filter: bg.blur ? `blur(${bg.blur}px)` : undefined }}>
      {inner}
      {bg.dim ? <div style={{ position: 'absolute', inset: 0, background: '#000', opacity: Math.min(0.85, bg.dim) }} /> : null}
      {bg.scrim && bg.scrim !== 'none' ? (
        // A soft dark fade behind where the words sit, the way editors make captions read.
        <div
          style={{
            position: 'absolute',
            inset: 0,
            background:
              bg.scrim === 'top'
                ? 'linear-gradient(180deg, rgba(0,0,0,0.62) 0%, rgba(0,0,0,0.35) 32%, rgba(0,0,0,0) 55%)'
                : bg.scrim === 'bottom'
                  ? 'linear-gradient(0deg, rgba(0,0,0,0.66) 0%, rgba(0,0,0,0.4) 30%, rgba(0,0,0,0) 58%)'
                  : 'linear-gradient(180deg, rgba(0,0,0,0.55) 0%, rgba(0,0,0,0) 38%, rgba(0,0,0,0) 62%, rgba(0,0,0,0.6) 100%)',
          }}
        />
      ) : null}
    </div>
  );
};

/* ------------------------------------------------------------------ framed media layer */

function frameStyle(frame: string | undefined, color: string): { outer: React.CSSProperties; inner: React.CSSProperties } {
  switch (frame) {
    case 'rounded':
      return { outer: { borderRadius: 48, overflow: 'hidden', boxShadow: '0 30px 80px rgba(0,0,0,0.45)' }, inner: {} };
    case 'circle':
      return { outer: { borderRadius: '50%', overflow: 'hidden', boxShadow: '0 30px 80px rgba(0,0,0,0.45)', border: `10px solid ${color}` }, inner: {} };
    case 'polaroid':
      return { outer: { background: '#fbfaf5', padding: '34px 34px 150px', boxShadow: '0 30px 70px rgba(0,0,0,0.4)' }, inner: { position: 'relative', width: '100%', height: '100%', overflow: 'hidden' } };
    case 'phone':
      return { outer: { borderRadius: 90, border: '22px solid #111', overflow: 'hidden', boxShadow: '0 40px 90px rgba(0,0,0,0.5)' }, inner: {} };
    case 'film':
      return { outer: { background: '#111', padding: '60px 26px', backgroundImage: 'repeating-linear-gradient(90deg, #eee 0 24px, transparent 24px 56px)', backgroundSize: '100% 22px', backgroundRepeat: 'repeat-x', backgroundPosition: '0 18px, 0 calc(100% - 18px)' }, inner: { position: 'relative', width: '100%', height: '100%', overflow: 'hidden' } };
    case 'torn':
      return { outer: { clipPath: 'polygon(0 2%, 8% 0, 20% 2%, 33% 0, 47% 3%, 60% 0, 74% 2%, 88% 0, 100% 2%, 99% 30%, 100% 62%, 98% 98%, 86% 100%, 70% 97%, 55% 100%, 40% 98%, 25% 100%, 10% 97%, 0 100%, 2% 65%, 0 30%)', overflow: 'hidden' }, inner: {} };
    case 'blob':
      return { outer: { borderRadius: '42% 58% 63% 37% / 41% 44% 56% 59%', overflow: 'hidden' }, inner: {} };
    case 'arch':
      return { outer: { borderRadius: '999px 999px 24px 24px', overflow: 'hidden', border: `8px solid ${color}` }, inner: {} };
    case 'tilted-card':
      return { outer: { borderRadius: 28, overflow: 'hidden', border: `14px solid ${color}`, boxShadow: '0 30px 70px rgba(0,0,0,0.45)' }, inner: {} };
    case 'window':
      return { outer: { borderRadius: 18, overflow: 'hidden', border: '3px solid #222', boxShadow: '0 24px 60px rgba(0,0,0,0.4)', paddingTop: 56, background: '#e9e9ee' }, inner: { position: 'relative', width: '100%', height: '100%', overflow: 'hidden' } };
    default:
      return { outer: { overflow: 'hidden' }, inner: {} };
  }
}

export const MediaLayerView: React.FC<{ layer: MediaLayer; media: Media; base: string; t: number; sceneSeconds: number; index: number }> = ({
  layer,
  media,
  base,
  t,
  sceneSeconds,
  index,
}) => {
  const life = lifecycle(t, sceneSeconds, layer);
  if (!life.visible) return null;
  const look = combine(enter(layer.effect ?? 'pop', life.p, 0, index), idle(layer.idle, life.since, index), exit(layer.exit, life.exitP));
  look.rot += layer.rotate ?? (layer.frame === 'tilted-card' || layer.frame === 'polaroid' ? -4 : 0);
  look.opacity *= layer.opacity ?? 1;
  const fs = frameStyle(layer.frame, layer.frame_color ?? '#ffffff');
  const fill = <MediaFill media={media} index={layer.media} base={base} t={t} seconds={sceneSeconds} move={layer.move} filter={layer.filter} duo={layer.duo} />;
  return (
    <div style={{ position: 'absolute', left: layer.x, top: layer.y, width: layer.w, height: layer.h, boxSizing: 'border-box', ...fs.outer, ...toStyle(look) }}>
      {fs.inner.position ? <div style={fs.inner}>{fill}</div> : fill}
      {layer.frame === 'window' && (
        <div style={{ position: 'absolute', top: 18, left: 22, display: 'flex', gap: 12 }}>
          {['#ff5f57', '#febc2e', '#28c840'].map((c) => (
            <div key={c} style={{ width: 20, height: 20, borderRadius: 10, background: c }} />
          ))}
        </div>
      )}
    </div>
  );
};

/* ---------------------------------------------------------------------------- shapes */

function shapePath(shape: string, w: number, h: number): { d: string; closed: boolean } {
  switch (shape) {
    case 'line':
      return { d: `M 0 ${h / 2} L ${w} ${h / 2}`, closed: false };
    case 'arrow':
      return { d: `M 0 ${h / 2} L ${w * 0.85} ${h / 2} M ${w * 0.65} ${h * 0.1} L ${w * 0.95} ${h / 2} L ${w * 0.65} ${h * 0.9}`, closed: false };
    case 'curved-arrow':
      return { d: `M ${w * 0.05} ${h * 0.9} Q ${w * 0.2} ${h * 0.05} ${w * 0.85} ${h * 0.2} M ${w * 0.7} ${h * 0.02} L ${w * 0.88} ${h * 0.2} L ${w * 0.68} ${h * 0.38}`, closed: false };
    case 'underline-scribble':
      return { d: `M 0 ${h * 0.6} C ${w * 0.25} ${h * 0.2}, ${w * 0.5} ${h * 0.9}, ${w * 0.75} ${h * 0.4} S ${w} ${h * 0.5}, ${w} ${h * 0.45}`, closed: false };
    case 'circle-scribble':
      return { d: `M ${w * 0.55} ${h * 0.04} C ${w * 1.05} ${h * 0.05}, ${w * 1.02} ${h * 0.95}, ${w * 0.5} ${h * 0.96} C ${-w * 0.04} ${h * 0.97}, ${-w * 0.02} ${h * 0.1}, ${w * 0.6} ${h * 0.1}`, closed: false };
    case 'zigzag': {
      let d = `M 0 ${h}`;
      for (let i = 1; i <= 8; i++) d += ` L ${(w * i) / 8} ${i % 2 ? 0 : h}`;
      return { d, closed: false };
    }
    case 'wave': {
      let d = `M 0 ${h / 2}`;
      for (let x = 0; x <= w; x += 10) d += ` L ${x} ${h / 2 + (h / 2.4) * Math.sin((x / w) * Math.PI * 4)}`;
      return { d, closed: false };
    }
    case 'bracket':
      return { d: `M ${w * 0.3} 0 L 0 0 L 0 ${h} L ${w * 0.3} ${h}`, closed: false };
    case 'cross':
      return { d: `M 0 0 L ${w} ${h} M ${w} 0 L 0 ${h}`, closed: false };
    case 'triangle':
      return { d: `M ${w / 2} 0 L ${w} ${h} L 0 ${h} Z`, closed: true };
    case 'star': {
      let d = '';
      for (let i = 0; i < 10; i++) {
        const r = i % 2 ? 0.42 : 1;
        const a = -Math.PI / 2 + (i * Math.PI) / 5;
        d += `${i ? 'L' : 'M'} ${w / 2 + (r * w * Math.cos(a)) / 2} ${h / 2 + (r * h * Math.sin(a)) / 2} `;
      }
      return { d: `${d}Z`, closed: true };
    }
    case 'burst': {
      let d = '';
      for (let i = 0; i < 32; i++) {
        const r = i % 2 ? 0.78 : 1;
        const a = (i * Math.PI) / 16;
        d += `${i ? 'L' : 'M'} ${w / 2 + (r * w * Math.cos(a)) / 2} ${h / 2 + (r * h * Math.sin(a)) / 2} `;
      }
      return { d: `${d}Z`, closed: true };
    }
    case 'sparkle':
      return { d: `M ${w / 2} 0 Q ${w / 2} ${h / 2} ${w} ${h / 2} Q ${w / 2} ${h / 2} ${w / 2} ${h} Q ${w / 2} ${h / 2} 0 ${h / 2} Q ${w / 2} ${h / 2} ${w / 2} 0 Z`, closed: true };
    case 'heart':
      return { d: `M ${w / 2} ${h * 0.3} C ${w * 0.2} ${-h * 0.1}, ${-w * 0.2} ${h * 0.45}, ${w / 2} ${h} C ${w * 1.2} ${h * 0.45}, ${w * 0.8} ${-h * 0.1}, ${w / 2} ${h * 0.3} Z`, closed: true };
    case 'blob':
      return { d: `M ${w * 0.5} 0 C ${w * 0.9} 0, ${w} ${h * 0.35}, ${w * 0.95} ${h * 0.6} C ${w * 0.9} ${h}, ${w * 0.3} ${h}, ${w * 0.1} ${h * 0.75} C ${-w * 0.05} ${h * 0.5}, ${w * 0.1} 0, ${w * 0.5} 0 Z`, closed: true };
    default:
      return { d: '', closed: true };
  }
}

export const ShapeView: React.FC<{ layer: ShapeLayer; t: number; sceneSeconds: number; index: number }> = ({ layer, t, sceneSeconds, index }) => {
  const life = lifecycle(t, sceneSeconds, layer);
  if (!life.visible) return null;
  const look = combine(enter(layer.draw ? 'none' : layer.effect ?? 'pop', life.p, 0, index), idle(layer.idle, life.since, index), exit(layer.exit, life.exitP));
  look.rot += layer.rotate ?? 0;
  look.opacity *= layer.opacity ?? 1;
  const color = layer.color ?? '#ffd400';
  const sw = layer.stroke_width ?? 10;
  const { w, h } = layer;
  let el: React.ReactNode;
  if (layer.shape === 'circle' || layer.shape === 'ring') {
    el = <ellipse cx={w / 2} cy={h / 2} rx={w / 2 - sw} ry={h / 2 - sw} fill={layer.shape === 'circle' && layer.fill !== false ? color : 'none'} stroke={color} strokeWidth={sw} pathLength={1} strokeDasharray={layer.draw ? `${easeOut(life.p)} 1` : undefined} />;
  } else if (layer.shape === 'rect' || layer.shape === 'rounded') {
    el = <rect x={sw / 2} y={sw / 2} width={w - sw} height={h - sw} rx={layer.shape === 'rounded' ? Math.min(w, h) * 0.2 : 0} fill={layer.fill ? color : 'none'} stroke={color} strokeWidth={sw} pathLength={1} strokeDasharray={layer.draw ? `${easeOut(life.p)} 1` : undefined} />;
  } else if (layer.shape === 'dots') {
    el = Array.from({ length: 12 }, (_, i) => <circle key={i} cx={((i % 4) + 0.5) * (w / 4)} cy={(Math.floor(i / 4) + 0.5) * (h / 3)} r={Math.min(w, h) / 14} fill={color} />);
  } else {
    const { d, closed } = shapePath(layer.shape, w, h);
    const filled = closed && layer.fill !== false;
    el = (
      <path
        d={d}
        fill={filled ? color : 'none'}
        stroke={color}
        strokeWidth={filled ? 0 : sw}
        strokeLinecap="round"
        strokeLinejoin="round"
        pathLength={1}
        strokeDasharray={layer.draw && !filled ? `${easeOut(life.p)} 1` : undefined}
      />
    );
  }
  return (
    <svg width={w} height={h} style={{ position: 'absolute', left: layer.x, top: layer.y, overflow: 'visible', ...toStyle(look) }}>
      {el}
    </svg>
  );
};

/* ------------------------------------------------------------------------------- svg */

export const SvgView: React.FC<{ layer: SvgLayer; t: number; sceneSeconds: number; index: number; frame: number }> = ({ layer, t, sceneSeconds, index, frame }) => {
  const box = useRef<HTMLDivElement>(null);
  const posed = useRef<Posed>(new Map());
  useLayoutEffect(() => {
    if (box.current) poseAnimations(box.current, posed.current);
  });
  const life = lifecycle(t, sceneSeconds, layer);
  if (!life.visible) return null;
  const look = combine(enter(layer.effect ?? 'fade', life.p, 0, index), idle(layer.idle, life.since, index), exit(layer.exit, life.exitP));
  look.rot += layer.rotate ?? 0;
  look.opacity *= layer.opacity ?? 1;
  // CSS animations inside the SVG are driven by a negative delay = the layer's own clock,
  // so every rendered frame shows the right moment (the browser's clock is not used).
  const clock = `<style>svg *{animation-play-state:paused !important;animation-delay:calc(var(--t) * -1s) !important;}</style>`;
  const markup = layer.markup.replace(/<svg([^>]*)>/i, (m) => `${m}${clock}`);
  return (
    <div
      ref={box}
      style={{ position: 'absolute', left: layer.x, top: layer.y, width: layer.w, height: layer.h, ['--t' as string]: Math.max(0, life.since).toFixed(3), ...toStyle(look) }}
      data-frame={frame}
      className="cl-svg"
      dangerouslySetInnerHTML={{ __html: markup }}
    />
  );
};

/* ------------------------------------------------------------------------------ chat */

const CHAT_SKINS: Record<string, { me: string; meInk: string; them: string; themInk: string; bg?: string; font: string; radius: number; header?: string; headerInk?: string }> = {
  imessage: { me: '#0a84ff', meInk: '#fff', them: '#e9e9eb', themInk: '#111', font: 'inter', radius: 40 },
  whatsapp: { me: '#d9fdd3', meInk: '#111', them: '#ffffff', themInk: '#111', bg: '#efeae2', font: 'inter', radius: 18, header: '#075e54', headerInk: '#fff' },
  instagram: { me: 'linear-gradient(135deg,#7b2ff7,#f107a3)', meInk: '#fff', them: '#262626', themInk: '#fff', bg: '#000', font: 'inter', radius: 38 },
  'sms-dark': { me: '#30d158', meInk: '#000', them: '#2c2c2e', themInk: '#fff', bg: '#000', font: 'inter', radius: 36 },
  discord: { me: '#5865f2', meInk: '#fff', them: '#383a40', themInk: '#dbdee1', bg: '#313338', font: 'dm-sans', radius: 14 },
  tinder: { me: 'linear-gradient(135deg,#fd297b,#ff655b)', meInk: '#fff', them: '#f0f2f4', themInk: '#111', font: 'manrope', radius: 32 },
  minimal: { me: '#111', meInk: '#fff', them: '#fff', themInk: '#111', font: 'space-grotesk', radius: 10 },
};

export const ChatView: React.FC<{ layer: ChatLayer; t: number; sceneSeconds: number; index: number }> = ({ layer, t, sceneSeconds }) => {
  const life = lifecycle(t, sceneSeconds, layer);
  if (!life.visible) return null;
  const skin = CHAT_SKINS[layer.skin ?? 'imessage'] ?? CHAT_SKINS.imessage!;
  const n = layer.messages.length;
  const span = Math.max(0.6, sceneSeconds - (layer.delay ?? 0) - 0.6);
  const ex = exit(layer.exit, life.exitP);
  return (
    <div
      style={{
        position: 'absolute',
        left: layer.x,
        top: layer.y,
        width: layer.w,
        fontFamily: cssFamily(skin.font),
        fontSize: 50,
        background: skin.bg,
        borderRadius: skin.bg ? 36 : 0,
        padding: skin.bg ? '0 0 28px' : 0,
        overflow: 'hidden',
        boxShadow: skin.bg ? '0 30px 70px rgba(0,0,0,0.35)' : undefined,
        opacity: ex.opacity ?? 1,
      }}
    >
      {(layer.title || skin.header) && (
        <div style={{ background: skin.header ?? 'rgba(255,255,255,0.08)', color: skin.headerInk ?? skin.themInk, padding: '26px 34px', fontWeight: 700, fontSize: 40, display: 'flex', alignItems: 'center', gap: 20 }}>
          <div style={{ width: 64, height: 64, borderRadius: 32, background: 'rgba(255,255,255,0.35)' }} />
          {layer.title ?? 'chat'}
        </div>
      )}
      <div style={{ display: 'flex', flexDirection: 'column', gap: 16, padding: skin.bg ? '28px 26px 0' : 0 }}>
        {layer.messages.map((m, i) => {
          const at = m.at ?? (i === 0 ? 0 : (span * i) / Math.max(1, n));
          const p = (life.since - at) / 0.28;
          if (p <= 0) {
            if (m.from === 'them' && life.since > at - 0.5 && i > 0) {
              return (
                <div key={i} style={{ alignSelf: 'flex-start', background: skin.them, borderRadius: skin.radius, padding: '24px 32px', display: 'flex', gap: 10 }}>
                  {[0, 1, 2].map((k) => (
                    <div key={k} style={{ width: 16, height: 16, borderRadius: 8, background: skin.themInk, opacity: 0.35 + 0.5 * Math.max(0, Math.sin(life.since * 8 - k)) }} />
                  ))}
                </div>
              );
            }
            return null;
          }
          const mine = m.from === 'me';
          const look = enter('pop', p, i);
          return (
            <div
              key={i}
              style={{
                alignSelf: mine ? 'flex-end' : 'flex-start',
                maxWidth: '78%',
                background: mine ? skin.me : skin.them,
                color: mine ? skin.meInk : skin.themInk,
                borderRadius: skin.radius,
                padding: '22px 32px',
                lineHeight: 1.25,
                transformOrigin: mine ? 'right bottom' : 'left bottom',
                ...toStyle(look),
              }}
            >
              {m.text}
            </div>
          );
        })}
      </div>
    </div>
  );
};

/* ------------------------------------------------------------------------------ note */

const NOTE_SKINS: Record<string, { bg: string; ink: string; font: string; accent: string; size: number; lines?: boolean; title?: string }> = {
  'apple-notes': { bg: '#fffdf6', ink: '#1c1c1e', font: 'inter', accent: '#e0a526', size: 48, title: 'Notes' },
  sticky: { bg: '#fff27a', ink: '#2b2b2b', font: 'kalam', accent: '#d94f30', size: 54 },
  paper: { bg: '#fbfaf3', ink: '#1d2a5a', font: 'caveat', accent: '#d94f4f', size: 64, lines: true },
  terminal: { bg: '#0b0f0c', ink: '#39ff7a', font: 'vt323', accent: '#39ff7a', size: 58 },
  typewriter: { bg: '#f3ecdc', ink: '#2a2620', font: 'special-elite', accent: '#9b2c2c', size: 46 },
  receipt: { bg: '#ffffff', ink: '#222', font: 'space-mono', accent: '#222', size: 40 },
  'index-card': { bg: '#ffffff', ink: '#222', font: 'permanent-marker', accent: '#e63946', size: 50, lines: true },
  'phone-dark': { bg: '#1c1c1e', ink: '#f2f2f7', font: 'inter', accent: '#ffd60a', size: 48, title: 'Notes' },
};

export const NoteView: React.FC<{ layer: NoteLayer; t: number; sceneSeconds: number; index: number }> = ({ layer, t, sceneSeconds, index }) => {
  const life = lifecycle(t, sceneSeconds, layer);
  if (!life.visible) return null;
  const skin = NOTE_SKINS[layer.skin ?? 'apple-notes'] ?? NOTE_SKINS['apple-notes']!;
  const look = combine(enter(layer.effect ?? 'rise', life.p, 0, index), idle(layer.idle, life.since, index), exit(layer.exit, life.exitP));
  look.rot += layer.rotate ?? 0;
  const all = layer.lines.join('\n');
  const typing = layer.typing ?? true;
  const cps = Math.max(16, all.length / Math.max(0.6, (sceneSeconds - (layer.delay ?? 0)) * 0.6));
  const shown = typing ? Math.floor(Math.max(0, life.since - 0.25) * cps) : all.length;
  let left = shown;
  const caret = Math.floor(life.since * 2.2) % 2 === 0 || shown < all.length;
  return (
    <div
      style={{
        position: 'absolute',
        left: layer.x,
        top: layer.y,
        width: layer.w,
        background: skin.bg,
        color: skin.ink,
        fontFamily: cssFamily(skin.font),
        fontWeight: clampWeight(skin.font, 500),
        fontSize: skin.size,
        lineHeight: 1.3,
        padding: '50px 56px 60px',
        borderRadius: layer.skin === 'sticky' || layer.skin === 'receipt' ? 4 : 34,
        boxShadow: '0 30px 70px rgba(0,0,0,0.35)',
        backgroundImage: skin.lines ? `repeating-linear-gradient(transparent 0 ${skin.size * 1.3 - 2}px, rgba(80,120,200,0.25) ${skin.size * 1.3 - 2}px ${skin.size * 1.3}px)` : undefined,
        backgroundPosition: '0 50px',
        ...toStyle(look),
      }}
    >
      {(layer.title || skin.title) && (
        <div style={{ color: skin.accent, fontSize: skin.size * 0.62, fontWeight: 800, letterSpacing: '0.06em', textTransform: 'uppercase', marginBottom: 18, fontFamily: cssFamily(skin.font === 'vt323' ? 'vt323' : 'inter') }}>
          {layer.title ?? skin.title}
        </div>
      )}
      {layer.lines.map((line, i) => {
        const part = line.slice(0, Math.max(0, left));
        const done = left >= line.length;
        left -= line.length + 1;
        if (!part && !done) return null;
        return (
          <div key={i} style={{ minHeight: skin.size * 1.3 }}>
            {layer.skin === 'terminal' ? '> ' : ''}
            {part}
            {!done && caret ? <span style={{ background: skin.accent, display: 'inline-block', width: 5, height: skin.size, marginLeft: 4, verticalAlign: 'middle' }} /> : null}
          </div>
        );
      })}
    </div>
  );
};

/* ------------------------------------------------------------------------------ list */

export const ListView: React.FC<{ layer: ListLayer; t: number; sceneSeconds: number; index: number }> = ({ layer, t, sceneSeconds, index }) => {
  const life = lifecycle(t, sceneSeconds, layer);
  if (!life.visible) return null;
  const font = layer.font ?? 'archivo-black';
  const color = layer.color ?? '#ffffff';
  const accent = layer.accent ?? '#ffd400';
  const skin = layer.skin ?? 'numbered';
  const stagger = layer.stagger ?? Math.max(0.3, (sceneSeconds - (layer.delay ?? 0) - 0.5) / Math.max(1, layer.items.length));
  const size = Math.min(64, Math.max(36, 520 / Math.max(4, layer.items.length)));
  const tiers = ['S', 'A', 'B', 'C', 'D', 'F'];
  const tierCol = ['#ff7f7f', '#ffbf7f', '#ffdf7f', '#bfff7f', '#7fbfff', '#bf7fff'];
  return (
    <div style={{ position: 'absolute', left: layer.x, top: layer.y, width: layer.w, fontFamily: cssFamily(font), fontWeight: clampWeight(font, 800), color }}>
      {layer.title && <div style={{ fontSize: size * 1.25, marginBottom: 26, color: accent, lineHeight: 1.05 }}>{layer.title}</div>}
      <div style={{ display: 'flex', flexDirection: 'column', gap: skin === 'tier' ? 10 : 18 }}>
        {layer.items.map((item, i) => {
          const order = skin === 'ranked' ? layer.items.length - 1 - i : i;
          const p = (life.since - order * stagger) / 0.35;
          if (p <= 0) return <div key={i} style={{ height: size * 1.2, opacity: skin === 'ranked' ? 0.25 : 0 }}>{skin === 'ranked' ? `${i + 1}.` : ''}</div>;
          const look = enter(skin === 'versus' ? (i % 2 ? 'slide-left' : 'slide-right') : 'slide-right', p, i, index);
          const marker =
            skin === 'checklist' ? (
              <span style={{ display: 'inline-block', width: size, height: size, border: `5px solid ${accent}`, borderRadius: 10, marginRight: 24, textAlign: 'center', lineHeight: `${size - 10}px`, fontSize: size * 0.8, color: accent }}>{p > 1.6 ? '✓' : ''}</span>
            ) : skin === 'tier' ? (
              <span style={{ display: 'inline-block', width: size * 1.6, background: tierCol[i % 6], color: '#111', textAlign: 'center', marginRight: 24, borderRadius: 8 }}>{tiers[i % 6]}</span>
            ) : skin === 'bullets' ? (
              <span style={{ color: accent, marginRight: 22 }}>●</span>
            ) : skin === 'versus' ? null : (
              <span style={{ color: accent, marginRight: 22, minWidth: size * 1.3, display: 'inline-block' }}>{skin === 'scoreboard' ? `${String(i + 1).padStart(2, '0')}` : `${i + 1}.`}</span>
            );
          return (
            <div
              key={i}
              style={{
                fontSize: size,
                lineHeight: 1.15,
                display: 'flex',
                alignItems: 'center',
                justifyContent: skin === 'versus' ? (i % 2 ? 'flex-end' : 'flex-start') : 'flex-start',
                background: skin === 'scoreboard' || skin === 'receipt' ? 'rgba(0,0,0,0.55)' : undefined,
                padding: skin === 'scoreboard' ? '14px 22px' : undefined,
                borderBottom: skin === 'receipt' ? '3px dashed rgba(255,255,255,0.4)' : undefined,
                ...toStyle(look),
              }}
            >
              {marker}
              <span>{item}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
};

/* --------------------------------------------------------------------------- counter */

export const CounterView: React.FC<{ layer: CounterLayer; t: number; sceneSeconds: number; index: number }> = ({ layer, t, sceneSeconds, index }) => {
  const life = lifecycle(t, sceneSeconds, layer);
  if (!life.visible) return null;
  const p = easeOut(life.since / Math.max(0.3, layer.duration ?? 1.2));
  const value = layer.from + (layer.to - layer.from) * p;
  const decimals = Math.abs(layer.to) < 10 && !Number.isInteger(layer.to) ? 1 : 0;
  const look = combine(enter('pop', life.p * 2, 0, index), idle(layer.idle, life.since, index), exit(layer.exit, life.exitP));
  return (
    <div style={{ position: 'absolute', left: layer.x, top: layer.y, width: layer.w, textAlign: 'center', color: layer.color ?? '#fff', fontFamily: cssFamily(layer.font), fontWeight: clampWeight(layer.font, 900), ...toStyle(look) }}>
      <div style={{ fontSize: layer.size, lineHeight: 1 }}>
        {layer.prefix ?? ''}
        {value.toLocaleString('en-GB', { maximumFractionDigits: decimals, minimumFractionDigits: decimals, useGrouping: !(Number.isInteger(layer.to) && layer.to >= 1000 && layer.to <= 2100) })}
        {layer.suffix ?? ''}
      </div>
      {layer.label && <div style={{ fontSize: layer.size * 0.24, marginTop: 16, fontFamily: cssFamily('inter'), fontWeight: 600, opacity: 0.85 }}>{layer.label}</div>}
    </div>
  );
};

/* --------------------------------------------------------------------- texture & frame */

export const Texture: React.FC<{ kind?: string; frame: number }> = ({ kind, frame }) => {
  if (!kind || kind === 'none') return null;
  const n = frame % 4;
  switch (kind) {
    case 'grain':
    case 'dust':
      return (
        <div
          style={{
            position: 'absolute',
            inset: -40,
            opacity: kind === 'grain' ? 0.18 : 0.12,
            mixBlendMode: 'overlay',
            backgroundImage: grainImage(FILM_GRAIN[n]!),
            transform: `translate(${(n * 13) % 40}px, ${(n * 29) % 40}px)`,
          }}
        />
      );
    case 'halftone':
      return <div style={{ position: 'absolute', inset: 0, backgroundImage: 'radial-gradient(rgba(0,0,0,0.35) 28%, transparent 30%)', backgroundSize: '8px 8px', mixBlendMode: 'multiply', opacity: 0.5 }} />;
    case 'scanlines':
    case 'crt':
      return (
        <>
          <div style={{ position: 'absolute', inset: 0, backgroundImage: 'repeating-linear-gradient(0deg, rgba(0,0,0,0.28) 0 2px, transparent 2px 4px)' }} />
          {kind === 'crt' && <div style={{ position: 'absolute', inset: 0, backgroundImage: grainImage(CRT_EDGES), backgroundSize: '100% 100%', borderRadius: 40 }} />}
        </>
      );
    case 'paper':
      return <div style={{ position: 'absolute', inset: 0, background: 'rgba(240,225,190,0.18)', mixBlendMode: 'multiply' }} />;
    case 'vhs':
      return (
        <>
          <div style={{ position: 'absolute', inset: 0, backgroundImage: 'repeating-linear-gradient(0deg, rgba(255,255,255,0.04) 0 1px, transparent 1px 3px)' }} />
          <div style={{ position: 'absolute', left: 0, right: 0, top: (frame * 23) % H, height: 26, background: 'rgba(255,255,255,0.08)' }} />
        </>
      );
    case 'risograph':
      return <div style={{ position: 'absolute', inset: 0, backgroundImage: 'radial-gradient(rgba(255,60,120,0.25) 25%, transparent 27%)', backgroundSize: '6px 6px', mixBlendMode: 'multiply' }} />;
    default:
      return null;
  }
};

export const Furniture: React.FC<{ kind?: string; progress: number; palette: string[]; handle?: string; frame: number; scene: number; scenes: number }> = ({
  kind,
  progress,
  palette,
  handle,
  frame,
  scene,
  scenes,
}) => {
  const accent = palette[2] ?? palette[1] ?? '#fff';
  switch (kind) {
    case 'progress-bar':
      return <div style={{ position: 'absolute', left: 0, top: 0, height: 12, width: `${progress * 100}%`, background: accent }} />;
    case 'border':
      return <div style={{ position: 'absolute', inset: 24, border: `6px solid ${accent}`, borderRadius: 30 }} />;
    case 'corner-marks':
      return (
        <>
          {[
            [60, 200],
            [W - 120, 200],
            [60, H - 420],
            [W - 120, H - 420],
          ].map(([x, y], i) => (
            <div key={i} style={{ position: 'absolute', left: x, top: y, width: 60, height: 60, borderTop: i < 2 ? `6px solid ${accent}` : undefined, borderBottom: i >= 2 ? `6px solid ${accent}` : undefined, borderLeft: i % 2 === 0 ? `6px solid ${accent}` : undefined, borderRight: i % 2 ? `6px solid ${accent}` : undefined }} />
          ))}
        </>
      );
    case 'ticker':
      return (
        <div style={{ position: 'absolute', left: 0, right: 0, top: 150, height: 64, background: accent, overflow: 'hidden', whiteSpace: 'nowrap', fontFamily: cssFamily('space-mono-bold'), fontSize: 34, lineHeight: '64px', color: palette[0] ?? '#000' }}>
          <div style={{ transform: `translateX(${-((frame * 4) % 1200)}px)` }}>{`${handle ?? ''} ✦ `.repeat(30)}</div>
        </div>
      );
    case 'page-number':
      return <div style={{ position: 'absolute', right: 170, top: 190, fontFamily: cssFamily('space-mono-bold'), fontSize: 36, color: accent }}>{`${String(scene + 1).padStart(2, '0')} / ${String(scenes).padStart(2, '0')}`}</div>;
    case 'letterbox':
      return (
        <>
          <div style={{ position: 'absolute', left: 0, right: 0, top: 0, height: 150, background: '#000' }} />
          <div style={{ position: 'absolute', left: 0, right: 0, bottom: 0, height: 150, background: '#000' }} />
        </>
      );
    case 'handle':
      return <div style={{ position: 'absolute', left: 80, top: 190, fontFamily: cssFamily('dm-sans'), fontWeight: 700, fontSize: 34, color: 'rgba(255,255,255,0.85)', textShadow: '0 2px 8px rgba(0,0,0,0.5)' }}>{handle}</div>;
    default:
      return null;
  }
};

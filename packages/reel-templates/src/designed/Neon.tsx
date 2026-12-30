/**
 * Glowing words and line drawings on black, for a narrator (reels/neon.py).
 *
 * Every word arrives as it is said: small ones rise out of a line, the ones that matter land big, in a
 * serif or in red. Under them one line drawing at a time draws itself: a curve, a row of things, a card,
 * an amount. What was drawn stays and changes for as long as the narrator talks about it. The planner
 * says what is drawn and at which word; where it goes and how it moves is worked out here and there.
 */
import { measureText } from '@remotion/layout-utils';
import React, { createContext, useContext } from 'react';
import { AbsoluteFill } from 'remotion';
import { clampWeight, cssFamily } from './fonts';
import { backOut, clamp01, easeInOut, easeOut, rng } from './motion';
import type {
  NeonFigure,
  NeonIcon,
  NeonItem,
  NeonLayer,
  NeonLine,
  NeonLook,
  NeonPage,
  NeonWord,
} from './schema';

export const RED = '#ff2a45';
const LEFT = 70;
export const WIDE = 940;

/** Glowing lines as it was made by hand. Any other look comes with the reel (reels/linelook.py). */
export const GLOWING: NeonLook = {
  ground: 'glow',
  line: 'glow',
  fill: 'none',
  arrive: 'rise',
  mark: 'none',
  caps: 'none',
  edge: 'none',
  leave: 'blur',
  align: 'left',
  back: '#030304',
  back2: '#13121b',
  ink: '#ffffff',
  accent: RED,
  quiet: '#8d8d96',
  faint: '#55555e',
  sheet: '#0c0b10',
  thick: 1,
  tilt: true,
  types: {
    plain: { size: 64, high: 1.28, font: 'inter', weight: 500, tracking: '-0.025em' },
    big: { size: 136, high: 1.08, font: 'inter', weight: 800, tracking: '-0.055em' },
    serif: {
      size: 156,
      high: 1.02,
      font: 'instrument-serif-italic',
      weight: 400,
      tracking: '-0.02em',
    },
  },
};

/** The look under the names the drawings below use. */
function named(look: NeonLook) {
  return {
    look,
    WHITE: look.ink,
    RED: look.accent,
    GREY: look.quiet,
    FAINT: look.faint,
    SHEET: look.sheet,
    TRACK: look === GLOWING || look.quiet === GLOWING.quiet ? '#2a2a31' : `${look.faint}66`,
    SANS: cssFamily(look.types.big.font),
    SMALL: cssFamily(look.types.plain.font),
    SERIF: cssFamily(look.types.serif.font),
    glows: look.line === 'glow',
  };
}
const LookContext = createContext(named(GLOWING));
const useLook = () => useContext(LookContext);
const heavy = (look: NeonLook, kind: NeonWord['look']) =>
  clampWeight(look.types[kind].font, look.types[kind].weight);
/** #rrggbb with an opacity. */
const see = (hex: string, a: number) =>
  `${hex}${Math.round(clamp01(a) * 255)
    .toString(16)
    .padStart(2, '0')}`;

/** How long a page or a figure takes to leave. */
const LEAVE = 0.2;

const lerp = (a: number, b: number, p: number) => a + (b - a) * p;
const since = (t: number, at: number, takes: number) => clamp01((t - at) / takes);

// ---- words ---------------------------------------------------------------------------------------

const lineHigh = (line: NeonLine, look: NeonLook) =>
  Math.max(...line.words.map((w) => look.types[w.look].size * look.types[w.look].high));
const cased = (w: NeonWord, look: NeonLook) => (look.types[w.look].caps ? w.t.toUpperCase() : w.t);

function widthOf(line: NeonLine, look: NeonLook): number {
  return line.words.reduce((sum, w, i) => {
    const k = look.types[w.look];
    const one = measureText({
      text: cased(w, look),
      fontFamily: cssFamily(k.font),
      fontSize: k.size,
      fontWeight: heavy(look, w.look),
      letterSpacing: k.tracking,
    });
    return sum + one.width + (i ? 0.26 * Math.min(k.size, 90) : 0);
  }, 0);
}

/** What is behind a word that matters, `p` of it drawn. */
const Behind: React.FC<{ p: number }> = ({ p }) => {
  const { look } = useLook();
  if (look.mark === 'none' || p <= 0) return null;
  const at: React.CSSProperties =
    look.mark === 'underline'
      ? { bottom: -4, height: 12, borderRadius: 6 }
      : look.mark === 'highlight'
        ? { bottom: '8%', height: '46%', opacity: 0.55, transform: 'skewX(-8deg)' }
        : { top: '-3%', bottom: '-6%', borderRadius: 14 };
  return (
    <span
      style={{
        position: 'absolute',
        left: -14,
        width: `calc(${p * 100}% + ${28 * p}px)`,
        background: look.accent,
        ...at,
      }}
    />
  );
};

const Word: React.FC<{ word: NeonWord; t: number; dim: number; first: boolean }> = ({
  word,
  t,
  dim,
  first,
}) => {
  const { look, WHITE, RED, GREY, glows } = useLook();
  const k = look.types[word.look];
  const small = word.look === 'plain';
  const p = look.arrive === 'cut' ? 1 : easeOut(since(t, word.at, small ? 0.24 : 0.3));
  const marked = !!word.red && look.mark !== 'none';
  const boxed = marked && look.mark === 'box';
  const color = boxed
    ? look.back
    : word.red && !marked
      ? RED
      : dim > 0
        ? glows && WHITE === '#ffffff'
          ? `rgba(255,255,255,${lerp(1, 0.5, dim)})`
          : dim > 0.5
            ? GREY
            : WHITE
        : WHITE;
  const struck = word.struck === undefined ? 0 : easeInOut(since(t, word.struck, 0.3));
  const said = cased(word, look);
  const held: React.CSSProperties = {
    display: 'inline-block',
    position: 'relative',
    whiteSpace: 'pre',
    marginLeft: first ? 0 : 0.26 * Math.min(k.size, 90),
  };
  const glow =
    word.red && glows && !marked
      ? `0 0 22px ${see(RED, 0.55)}, 0 0 60px ${see(RED, 0.3)}`
      : undefined;
  const type: React.CSSProperties = {
    display: 'inline-block',
    position: 'relative',
    fontFamily: cssFamily(k.font),
    fontSize: k.size,
    fontWeight: heavy(look, word.look),
    letterSpacing: k.tracking,
    lineHeight: 1,
    color,
    opacity: word.red ? lerp(1, 0.6, dim) : 1,
    textShadow:
      look.edge === 'shadow' ? `0 ${k.size * 0.05}px ${k.size * 0.12}px rgba(0,0,0,.45)` : glow,
    ...(look.edge === 'outline' && !boxed
      ? {
          WebkitTextStroke: `${Math.max(5, k.size * 0.1)}px ${look.back}`,
          paintOrder: 'stroke fill' as const,
        }
      : {}),
  };
  const line =
    struck > 0 ? (
      <span
        style={{
          position: 'absolute',
          left: -6,
          top: '56%',
          height: 8,
          width: `calc(${struck * 100}% + 12px)`,
          background: boxed ? WHITE : RED,
          borderRadius: 4,
          boxShadow: glows ? `0 0 18px ${RED}` : undefined,
        }}
      />
    ) : null;
  if (t < word.at)
    return (
      <span style={{ ...held, visibility: 'hidden' }}>
        <span style={type}>{said}</span>
      </span>
    );
  const behind = marked ? <Behind p={easeOut(since(t, word.at, 0.26))} /> : null;
  if (look.arrive === 'cut')
    return (
      <span style={held}>
        {behind}
        <span style={type}>{said}</span>
        {line}
      </span>
    );
  if (look.arrive === 'type') {
    const n = Math.max(
      1,
      Math.ceil(since(t, word.at, Math.min(0.3, said.length * 0.035)) * said.length),
    );
    return (
      <span style={held}>
        {behind}
        <span style={type}>
          {said.slice(0, n)}
          <span style={{ visibility: 'hidden' }}>{said.slice(n)}</span>
        </span>
        {line}
      </span>
    );
  }
  if (look.arrive === 'fade')
    return (
      <span style={held}>
        {behind}
        <span style={{ ...type, opacity: (type.opacity as number) * p }}>{said}</span>
        {line}
      </span>
    );
  if (look.arrive === 'pop') {
    return (
      <span
        style={{
          ...held,
          transform: `scale(${lerp(small ? 0.7 : 0.5, 1, backOut(since(t, word.at, 0.26)))})`,
          transformOrigin: '50% 70%',
        }}
      >
        {behind}
        <span style={type}>{said}</span>
        {line}
      </span>
    );
  }
  if (look.arrive === 'slide')
    return (
      <span style={held}>
        {behind}
        <span
          style={{
            ...type,
            opacity: (type.opacity as number) * p,
            transform: `translateX(${(1 - p) * 70}px)`,
          }}
        >
          {said}
        </span>
        {line}
      </span>
    );
  if (small) {
    // Out of a slot: only while it rises is anything cut off.
    return (
      <span
        style={{
          ...held,
          overflow: p < 1 ? 'hidden' : 'visible',
          paddingBottom: 14,
          marginBottom: -14,
        }}
      >
        {behind}
        <span style={{ ...type, transform: `translateY(${(1 - p) * 110}%)` }}>{said}</span>
        {line}
      </span>
    );
  }
  const pop = word.look === 'big' ? lerp(0.78, 1, backOut(since(t, word.at, 0.32))) : 1;
  const slide = word.look === 'serif' ? (1 - p) * -46 : 0;
  const blur = (1 - p) * 16;
  return (
    <span style={held}>
      {behind}
      <span
        style={{
          ...type,
          opacity: (type.opacity as number) * p,
          transform: `translateX(${slide}px) scale(${pop})`,
          transformOrigin: 'left 70%',
          filter: blur > 0.3 ? `blur(${blur}px)` : undefined,
        }}
      >
        {said}
      </span>
      {line}
    </span>
  );
};

/** How something leaves: off to the side in a blur, by fading, or at once. */
function leaving(look: NeonLook, gone: number): React.CSSProperties {
  if (!gone || look.leave === 'cut') return {};
  return look.leave === 'fade'
    ? { opacity: 1 - gone }
    : { opacity: 1 - gone, filter: `blur(${18 * gone}px)` };
}

const Page: React.FC<{ page: NeonPage; t: number }> = ({ page, t }) => {
  const { look } = useLook();
  if (t < page.at - 0.02 || t >= page.out) return null;
  const gone = page.stays ? 0 : easeInOut(since(t, page.out - LEAVE, LEAVE));
  const heights = page.lines.map((l) => lineHigh(l, look));
  const fits = page.lines.map((l) =>
    Math.min(1, WIDE / Math.max(1, widthOf(l, look) * page.scale)),
  );
  const total = heights.reduce((sum, h, i) => sum + h * fits[i]!, 0) * page.scale;
  let y = page.mid ? page.y - total / 2 : page.y;
  // Up to its full size, never past it: a line can be as wide as the screen has room for.
  const slam = page.hook ? lerp(0.88, 1, easeOut(since(t, 0, 0.4))) : 1;
  return (
    <div
      style={{
        position: 'absolute',
        inset: 0,
        transformOrigin: `${look.align === 'center' ? LEFT + WIDE / 2 : LEFT}px ${page.y}px`,
        transform:
          gone && look.leave === 'blur'
            ? `translateX(${-150 * gone}px)`
            : slam < 1
              ? `scale(${slam})`
              : undefined,
        ...leaving(look, gone),
      }}
    >
      {page.lines.map((line, i) => {
        const k = page.scale * fits[i]!;
        const top = y;
        y += heights[i]! * k;
        const dim = line.dims === undefined ? 0 : since(t, line.dims, 0.35);
        return (
          <div
            key={i}
            style={{
              position: 'absolute',
              left: LEFT,
              top,
              width: WIDE / k,
              height: heights[i],
              display: 'flex',
              alignItems: 'baseline',
              justifyContent: look.align === 'center' ? 'center' : undefined,
              whiteSpace: 'nowrap',
              transform: `scale(${k})`,
              transformOrigin: 'left top',
            }}
          >
            {line.words.map((w, j) => (
              <Word key={j} word={w} t={t} dim={dim} first={!j} />
            ))}
          </div>
        );
      })}
    </div>
  );
};

// ---- lines ---------------------------------------------------------------------------------------

/** One stroke, `p` of it drawn. The glow is two wider, fainter strokes: a blur took ten times as long.
 * Sketched, a second fainter stroke beside it does what a second go with a pen does. */
const Line: React.FC<{
  d: string;
  p?: number;
  color?: string;
  w?: number;
  glow?: number;
  dash?: string;
  fill?: string;
}> = ({ d, p = 1, color, w: given = 6, glow: asked = 1, dash, fill = 'none' }) => {
  const { look, WHITE } = useLook();
  if (p <= 0) return null;
  const glow = look.line === 'glow' ? asked : 0;
  const w = given * look.thick * (look.line === 'marker' ? 1.5 : 1);
  const drawn =
    p < 1 && !dash
      ? { pathLength: 1, strokeDasharray: '1 1', strokeDashoffset: 1 - p }
      : dash
        ? { strokeDasharray: dash, opacity: p }
        : {};
  const all = {
    d,
    stroke: color ?? WHITE,
    strokeLinecap: 'round' as const,
    strokeLinejoin: 'round' as const,
    ...drawn,
  };
  return (
    <>
      {glow > 0 ? (
        <path {...all} fill="none" strokeWidth={w * 4.6} strokeOpacity={0.07 * glow} />
      ) : null}
      {glow > 0 ? (
        <path {...all} fill="none" strokeWidth={w * 2.4} strokeOpacity={0.17 * glow} />
      ) : null}
      <path {...all} fill={fill} strokeWidth={w} />
      {look.line === 'sketch' && !dash ? (
        <path
          {...all}
          fill="none"
          strokeWidth={w * 0.55}
          strokeOpacity={0.6}
          transform={`translate(${w * 0.5} ${-w * 0.45}) rotate(0.5)`}
        />
      ) : null}
    </>
  );
};

const Label: React.FC<{
  x: number;
  y: number;
  text: string;
  p?: number;
  size?: number;
  color?: string;
  anchor?: 'start' | 'middle' | 'end';
  most?: number;
  serif?: boolean;
}> = ({ x, y, text, p = 1, size = 34, color, anchor = 'middle', most = 400, serif }) => {
  const { GREY, SMALL, SERIF, look } = useLook();
  if (p <= 0 || !text) return null;
  const said = serif ? text : text.toUpperCase();
  const type = {
    fontFamily: serif ? SERIF : SMALL,
    fontWeight: serif ? 400 : clampWeight(look.types.plain.font, 700),
    letterSpacing: serif ? '-0.01em' : '0.05em',
  };
  const fit = (s: string) => measureText({ text: s, fontSize: size, ...type }).width;
  // Two lines before it gets smaller.
  const words = said.split(' ');
  let rows = [said];
  if (fit(said) > most && words.length > 1) {
    const cuts = words
      .slice(1)
      .map((_, i) => [words.slice(0, i + 1).join(' '), words.slice(i + 1).join(' ')]);
    rows = cuts.reduce((a, b) => (Math.max(...b.map(fit)) < Math.max(...a.map(fit)) ? b : a));
  }
  const k = Math.min(1, most / Math.max(...rows.map(fit)));
  return (
    <g opacity={easeOut(p)}>
      {rows.map((r, i) => (
        <text
          key={i}
          x={x}
          y={y + i * size * k * 1.14}
          fill={color ?? GREY}
          fontSize={size * k}
          textAnchor={anchor}
          {...type}
        >
          {r}
        </text>
      ))}
    </g>
  );
};

/** A line icon in a square of `size` round (cx, cy), drawn stroke by stroke. Its smallest part is red. */
const Icon: React.FC<{
  icon?: NeonIcon;
  cx: number;
  cy: number;
  size: number;
  t: number;
  at: number;
  red?: boolean;
  quiet?: boolean;
  plain?: boolean;
}> = ({ icon, cx, cy, size, t, at, red, quiet, plain }) => {
  const { look, WHITE, RED, FAINT } = useLook();
  if (!icon || t < at) return null;
  const k = size / 24;
  const n = icon.d.length;
  const each = Math.min(0.12, 0.4 / n);
  const pop = lerp(0.86, 1, backOut(since(t, at, 0.4)));
  return (
    <g transform={`translate(${cx} ${cy}) scale(${k * pop}) translate(-12 -12)`}>
      {icon.d.map((d, i) => (
        <Line
          key={i}
          d={d}
          p={easeInOut(since(t, at + i * each, 0.42))}
          w={Math.max(4.5, Math.min(8, size / 34)) / k}
          color={red || (i === icon.a && !quiet && !plain) ? RED : quiet ? FAINT : WHITE}
          glow={quiet ? 0 : 1}
          fill={
            look.fill === 'tint' && /z\s*$/i.test(d) && !quiet
              ? see(RED, 0.22 * since(t, at + 0.3, 0.3))
              : 'none'
          }
        />
      ))}
    </g>
  );
};

const Cross: React.FC<{ cx: number; cy: number; r: number; p: number }> = ({ cx, cy, r, p }) => {
  const { RED } = useLook();
  return (
    <>
      <Line d={`M${cx - r} ${cy - r}L${cx + r} ${cy + r}`} p={clamp01(p * 2)} color={RED} w={11} />
      <Line
        d={`M${cx + r} ${cy - r}L${cx - r} ${cy + r}`}
        p={clamp01(p * 2 - 1)}
        color={RED}
        w={11}
      />
    </>
  );
};

const panel = (x: number, y: number, w: number, h: number, r = 26) =>
  `M${x + r} ${y}h${w - 2 * r}a${r} ${r} 0 0 1 ${r} ${r}v${h - 2 * r}a${r} ${r} 0 0 1 ${-r} ${r}h${2 * r - w}a${r} ${r} 0 0 1 ${-r} ${-r}v${2 * r - h}a${r} ${r} 0 0 1 ${r} ${-r}z`;

// ---- the figures ---------------------------------------------------------------------------------
// Each is drawn in a box 940 wide and `h` high, from (0, 0).

interface Drawing {
  fig: NeonFigure;
  t: number;
  h: number;
}

const Row: React.FC<Drawing> = ({ fig, t, h }) => {
  const { RED, GREY } = useLook();
  const n = fig.items.length;
  const joined = fig.kind === 'flow';
  const labelled = fig.items.some((it) => it.label);
  if (n === 1) {
    const it = fig.items[0]!;
    const size = Math.min(h - (it.label ? 110 : 30), fig.hook ? 680 : 460);
    const cy = (h - (it.label ? 90 : 0)) / 2;
    return (
      <>
        <Icon icon={it.icon} cx={WIDE / 2} cy={cy} size={size} t={t} at={it.at} red={it.red} />
        <Label
          x={WIDE / 2}
          y={cy + size / 2 + 66}
          text={it.label ?? ''}
          p={since(t, it.at + 0.2, 0.3)}
          size={44}
          color={it.red ? RED : GREY}
          most={860}
        />
        {it.crossed !== undefined ? (
          <Cross cx={WIDE / 2} cy={cy} r={size * 0.42} p={since(t, it.crossed, 0.35)} />
        ) : null}
      </>
    );
  }
  // Four and more in two rows, so that each stays big enough to know.
  const across = n > 3 ? Math.ceil(n / 2) : n;
  const downs = Math.ceil(n / across);
  const cell = WIDE / across;
  const high = Math.min(h / downs, 440);
  const top = (h - high * downs) / 2;
  const small = Math.min(cell * (joined ? 0.62 : 0.72), high - (labelled ? 120 : 40));
  // What is here so far stands in the middle, and moves over as the next one comes.
  const here = fig.items.map((it) => easeInOut(since(t, it.at - 0.3, 0.4)));
  // The one thing a reel opens on is large until the next one needs the room.
  const size =
    fig.hook && downs === 1
      ? lerp(small, Math.max(small, Math.min(600, h - 140)), 1 - here[1]!)
      : small;
  const slide =
    downs === 1
      ? -cell *
        (here.reduce((sum, p, i) => sum + p * (i - (n - 1) / 2), 0) /
          Math.max(
            1,
            here.reduce((sum, p) => sum + p, 0),
          ))
      : 0;
  const where = (i: number) => {
    const r = Math.floor(i / across);
    const inRow = Math.min(across, n - r * across);
    return {
      x: slide + WIDE / 2 + ((i % across) - (inRow - 1) / 2) * cell,
      y: top + r * high + (high - (labelled ? 84 : 0)) / 2,
      r,
    };
  };
  return (
    <>
      {fig.items.map((it, i) => {
        const { x, y, r } = where(i);
        const last = i ? where(i - 1) : undefined;
        const away = size / 2 + 14;
        return (
          <React.Fragment key={i}>
            {joined && last && last.r === r ? (
              <>
                <Line
                  d={`M${last.x + away} ${y}H${x - away}`}
                  p={easeInOut(since(t, it.at - 0.12, 0.25))}
                  color={RED}
                  w={6}
                />
                <Line
                  d={`M${x - away - 20} ${y - 20}L${x - away} ${y}L${x - away - 20} ${y + 20}`}
                  p={since(t, it.at + 0.08, 0.15)}
                  color={RED}
                  w={6}
                />
              </>
            ) : null}
            <Icon
              icon={it.icon}
              cx={x}
              cy={y}
              size={size}
              t={t}
              at={it.at}
              red={it.red}
              quiet={it.quiets !== undefined && t > it.quiets}
            />
            <Label
              x={x}
              y={y + size / 2 + 56}
              text={it.label ?? ''}
              p={since(t, it.at + 0.15, 0.3)}
              color={it.red ? RED : GREY}
              most={cell - 24}
            />
            {it.crossed !== undefined ? (
              <Cross cx={x} cy={y} r={size * 0.42} p={since(t, it.crossed, 0.35)} />
            ) : null}
          </React.Fragment>
        );
      })}
      {fig.kind === 'versus' && n === 2 ? (
        <Label
          x={WIDE / 2}
          y={h / 2 - 20}
          text="vs"
          serif
          size={92}
          color={RED}
          p={since(t, fig.items[1]!.at, 0.3)}
        />
      ) : null}
    </>
  );
};

const Many: React.FC<Drawing> = ({ fig, t, h }) => {
  const { RED, GREY } = useLook();
  const [all, some] = fig.items;
  const n = Math.max(2, Math.min(60, Math.round(all?.amount ?? 10)));
  const picked = some ? Math.min(n, Math.round(some.amount ?? 1)) : 0;
  const room = h - (some?.label || all?.label ? 80 : 0);
  let across = 1;
  let cell = 0;
  for (let c = 1; c <= n; c++) {
    // Full rows are easier to count.
    const size = Math.min(WIDE / c, room / Math.ceil(n / c), 230) * (n % c ? 0.72 : 1);
    if (size > cell) [across, cell] = [c, size];
  }
  const downs = Math.ceil(n / across);
  const top = (room - downs * cell) / 2;
  const left = (row: number) => (WIDE - Math.min(across, n - row * across) * cell) / 2;
  const turned = some ? since(t, some.at, 0.4) : 0;
  const leave = fig.away;
  const r = rng('away');
  return (
    <>
      {Array.from({ length: n }, (_, i) => {
        const at = all!.at + (i / n) * 0.55;
        const mine = i < picked && turned > 0;
        const [a, b] = [r(), r()];
        const off = leave === undefined || mine ? 0 : easeInOut(since(t, leave + a * 0.35, 0.5));
        if (off >= 1) return null;
        return (
          <g
            key={i}
            opacity={1 - off}
            transform={off ? `translate(${off * (300 + 300 * b)} ${-off * 420 * a})` : undefined}
          >
            <Icon
              icon={all!.icon}
              cx={left(Math.floor(i / across)) + ((i % across) + 0.5) * cell}
              cy={top + (Math.floor(i / across) + 0.5) * cell}
              size={cell * 0.74}
              t={t}
              at={at}
              red={mine || all!.red}
              quiet={!mine && turned > 0.5}
              plain
            />
          </g>
        );
      })}
      <Label
        x={WIDE / 2}
        y={h - 20}
        text={some && turned > 0 ? (some.label ?? '') : (all?.label ?? '')}
        p={some && turned > 0 ? turned : since(t, (all?.at ?? 0) + 0.4, 0.3)}
        color={some && turned > 0 ? RED : GREY}
        size={42}
        most={880}
      />
    </>
  );
};

/** How high each curve is at x, both from 0 to 1. */
export const CURVES: Record<string, (x: number) => number> = {
  falls: (x) =>
    x < 0.16 ? 0.95 - x * 0.12 : 0.08 + 0.85 * Math.exp(-(((x - 0.16) / 0.33) ** 1.25)),
  rises: (x) => 0.08 + 0.84 / (1 + Math.exp(-(x - 0.52) * 9)),
  'takes-off': (x) => 0.07 + 0.88 * ((Math.exp(4.6 * x) - 1) / (Math.exp(4.6) - 1)),
  'levels-off': (x) => 0.08 + 0.8 * (1 - Math.exp(-4.6 * x)),
  peak: (x) => 0.12 + 0.8 * Math.exp(-(((x - 0.5) / 0.19) ** 2)),
  dip: (x) => 0.86 - 0.7 * Math.exp(-(((x - 0.5) / 0.17) ** 2)),
  wave: (x) => 0.5 + 0.34 * Math.sin(x * Math.PI * 5),
  flat: (x) => 0.5 + 0.012 * Math.sin(x * 9),
  slides: (x) => 0.88 - 0.72 * x,
  climbs: (x) => 0.14 + 0.72 * x,
};

/** Where the curves of a chart go in its box. */
function plot(fig: NeonFigure, h: number) {
  const x0 = fig.up ? 66 : 14;
  const top = fig.items.some((it) => it.label) ? 130 : 20;
  const box = {
    x: x0,
    y: top,
    w: WIDE - x0 - 20,
    h: h - top - (fig.zones?.length ? 104 : fig.along ? 66 : 20),
  };
  const at = (name: string | undefined, x: number): [number, number] => [
    box.x + x * box.w,
    box.y + (1 - (CURVES[name ?? ''] ?? CURVES.rises!)(x)) * box.h,
  ];
  return { box, at };
}

const Chart: React.FC<Drawing> = ({ fig, t, h }) => {
  const { WHITE, RED, GREY, SHEET } = useLook();
  const { box, at } = plot(fig, h);
  const curve = (name: string | undefined, from = 0) =>
    Array.from({ length: 61 }, (_, i) => at(name, from + ((1 - from) * i) / 60))
      .map(([x, y], i) => `${i ? 'L' : 'M'}${x.toFixed(1)} ${y.toFixed(1)}`)
      .join('');
  /** The one it is compared with sets off from the same place, or nobody sees which did better. */
  const against = () => {
    const from = (name?: string) => CURVES[name ?? ''] ?? CURVES.rises!;
    const lift = from(fig.shape)(0) - from(fig.other)(0);
    return Array.from({ length: 61 }, (_, i) => {
      const high = Math.min(0.97, Math.max(0.03, from(fig.other)(i / 60) + lift));
      return `${i ? 'L' : 'M'}${(box.x + (i / 60) * box.w).toFixed(1)} ${(box.y + (1 - high) * box.h).toFixed(1)}`;
    }).join('');
  };
  // A point low at the end has its name where the name of the way along usually is.
  const low = fig.items.some((it) => {
    const x = clamp01((it.amount ?? 50) / 100);
    return x > 0.6 && at(fig.shape, x)[1] > box.y + box.h - 150;
  });
  const start = fig.held ? -9 : fig.at;
  const axes = easeInOut(since(t, start, 0.35));
  const line = easeInOut(since(t, start + 0.15, 1));
  const reds = fig.reds === undefined ? 0 : easeInOut(since(t, fig.reds, 0.6));
  const other = fig.other ? since(t, fig.other_at ?? start, 0.6) : 0;
  const zones = fig.zones ?? [];
  const zone = box.w / Math.max(1, zones.length);
  return (
    <>
      <Line d={`M${box.x} ${box.y}V${box.y + box.h}`} p={axes} color={GREY} w={3} glow={0} />
      <Line
        d={`M${box.x} ${box.y + box.h}H${box.x + box.w}`}
        p={axes}
        color={GREY}
        w={3}
        glow={0}
      />
      {fig.up ? (
        <g transform={`translate(38 ${box.y + box.h / 2}) rotate(-90)`}>
          <Label x={0} y={0} text={fig.up} p={axes} size={30} most={box.h} />
        </g>
      ) : null}
      {zones.map((z, i) => (
        <g key={i} opacity={easeOut(since(t, start + 0.1 * i, 0.3))}>
          <path
            d={panel(box.x + i * zone + 4, box.y + box.h + 18, zone - 8, 66, 12)}
            fill={SHEET}
            stroke={GREY}
            strokeWidth={2.5}
          />
          <Label
            x={box.x + (i + 0.5) * zone}
            y={box.y + box.h + 62}
            text={z}
            size={28}
            most={zone - 30}
          />
        </g>
      ))}
      {fig.along && !zones.length ? (
        <Label
          x={low ? box.x : box.x + box.w}
          y={box.y + box.h + 50}
          text={`${fig.along} →`}
          anchor={low ? 'start' : 'end'}
          p={axes}
          size={30}
          most={box.w}
        />
      ) : null}
      {other > 0 ? (
        <Line d={against()} p={other} dash="22 18" color={WHITE} w={7} glow={0.5} />
      ) : null}
      <Line d={curve(fig.shape)} p={line} w={9} />
      {reds > 0 ? <Line d={curve(fig.shape, 0)} p={reds} w={10} color={RED} /> : null}
      {fig.items.map((it, i) => {
        const x = clamp01((it.amount ?? 50) / 100);
        const [cx, cy] = at(fig.shape, x);
        const p = backOut(since(t, it.at, 0.4));
        if (t < it.at) return null;
        const big = it.icon ? 62 : 24;
        // On the side the curve isn't.
        const f = CURVES[fig.shape ?? ''] ?? CURVES.rises!;
        const slope = f(Math.min(1, x + 0.04)) - f(Math.max(0, x - 0.04));
        const right = slope < -0.025 && cx + big < WIDE - 270;
        const left = slope > 0.025 && cx - big > 270;
        const valley = !right && !left && f(Math.max(0, x - 0.15)) > f(x) + 0.05;
        const most = right
          ? WIDE - cx - big - 20
          : left
            ? cx - big - 20
            : Math.max(240, 2 * Math.min(cx, WIDE - cx));
        const side = right
          ? 'start'
          : left
            ? 'end'
            : cx > WIDE - 130
              ? 'end'
              : cx < 130
                ? 'start'
                : 'middle';
        return (
          <g key={i}>
            <g transform={`translate(${cx} ${cy}) scale(${p}) translate(${-cx} ${-cy})`}>
              <circle cx={cx} cy={cy} r={big} fill={SHEET} />
              <Line
                d={`M${cx - big} ${cy}a${big} ${big} 0 1 0 ${2 * big} 0a${big} ${big} 0 1 0 ${-2 * big} 0`}
                color={RED}
                w={7}
              />
              {it.icon ? (
                <Icon icon={it.icon} cx={cx} cy={cy} size={72} t={t} at={it.at} red />
              ) : (
                <circle cx={cx} cy={cy} r={9} fill={RED} />
              )}
            </g>
            <Label
              x={
                right
                  ? cx + big + 16
                  : left
                    ? cx - big - 16
                    : side === 'end'
                      ? WIDE
                      : side === 'start'
                        ? 0
                        : cx
              }
              y={right || left ? cy - 6 : valley ? cy + big + 48 : cy - big - 22}
              anchor={side}
              text={it.label ?? ''}
              p={since(t, it.at + 0.12, 0.3)}
              color={WHITE}
              size={36}
              most={Math.min(420, most)}
            />
          </g>
        );
      })}
    </>
  );
};

const Bars: React.FC<Drawing> = ({ fig, t, h }) => {
  const { WHITE, RED, GREY, SANS } = useLook();
  const n = fig.items.length;
  const most = Math.max(...fig.items.map((it) => it.amount ?? 0), 1e-9);
  const cell = WIDE / n;
  const w = Math.min(190, cell * 0.62);
  const base = h - 84;
  return (
    <>
      <Line
        d={`M10 ${base}H${WIDE - 10}`}
        color={GREY}
        w={3}
        glow={0}
        p={fig.held ? 1 : since(t, fig.at, 0.3)}
      />
      {fig.items.map((it, i) => {
        const p = easeOut(since(t, it.at, 0.6));
        const cx = (i + 0.5) * cell;
        const high = Math.max(10, ((it.amount ?? 0) / most) * (base - 110)) * p;
        const color = it.red ? RED : WHITE;
        return p > 0 ? (
          <g key={i}>
            <path
              d={`M${cx - w / 2} ${base}v${-high}h${w}v${high}z`}
              fill={color}
              fillOpacity={it.red ? 0.2 : 0.07}
            />
            <Line d={`M${cx - w / 2} ${base}v${-high}h${w}v${high}`} color={color} w={6} />
            <text
              x={cx}
              y={base - high - 28}
              fill={color}
              textAnchor="middle"
              fontFamily={SANS}
              fontWeight={800}
              letterSpacing="-0.04em"
              fontSize={Math.min(84, (cell * 1.5) / Math.max(2, (it.text ?? '').length))}
            >
              {it.text}
            </text>
            <Label x={cx} y={base + 50} text={it.label ?? ''} p={p} size={32} most={cell - 20} />
          </g>
        ) : null;
      })}
    </>
  );
};

/** "£3,000" counts up to itself; anything without a plain number in it just lands. */
export function counted(text: string, p: number): string {
  const m = /^(\D*)(\d[\d,]*)(\.\d+)?(.*)$/.exec(text);
  if (!m || p >= 1) return text;
  const whole = Number(m[2]!.replace(/,/g, ''));
  // A year isn't an amount.
  if (whole >= 1500 && whole <= 2100 && !m[2]!.includes(',') && !m[1]!.trim()) return text;
  const now = Math.round(whole * p);
  return `${m[1]}${m[2]!.includes(',') ? now.toLocaleString('en-GB') : now}${m[3] ?? ''}${m[4]}`;
}

const Num: React.FC<Drawing> = ({ fig, t, h }) => {
  const { RED, SANS, glows } = useLook();
  const it = fig.items[0]!;
  const p = easeOut(since(t, it.at, 0.75));
  const text = it.text ?? '';
  const type = { fontFamily: SANS, fontWeight: 800, letterSpacing: '-0.06em' };
  const size = Math.min(
    h * 0.72,
    380,
    (WIDE / measureText({ text, fontSize: 100, ...type }).width) * 100,
  );
  const cy = (h - (it.label ? 80 : 0)) / 2;
  return p > 0 ? (
    <>
      <text
        x={WIDE / 2}
        y={cy + size * 0.36}
        textAnchor="middle"
        fill={RED}
        fontSize={size}
        opacity={clamp01(p * 3)}
        style={{ ...type, textShadow: glows ? `0 0 40px ${see(RED, 0.5)}` : undefined }}
      >
        {counted(text, p)}
      </text>
      <Label
        x={WIDE / 2}
        y={cy + size * 0.36 + 84}
        text={it.label ?? ''}
        p={since(t, it.at + 0.25, 0.3)}
        size={42}
        most={880}
      />
    </>
  ) : null;
};

const Card: React.FC<Drawing> = ({ fig, t, h }) => {
  const { WHITE, RED, GREY, FAINT, SANS, SHEET } = useLook();
  const rows = fig.items;
  const row = rows.length ? Math.min(120, (h - (fig.title ? 150 : 90)) / rows.length) : 0;
  const high = rows.length ? row * rows.length + (fig.title ? 130 : 70) : Math.min(h, 380);
  const top = (h - high) / 2;
  const start = fig.held ? -9 : fig.at;
  const p = easeInOut(since(t, start, 0.5));
  const from = top + (fig.title ? 122 : 56);
  const stamp = fig.stamp ? since(t, fig.stamp.at, 0.22) : 0;
  return (
    <>
      <path d={panel(6, top, WIDE - 12, high)} fill={SHEET} opacity={p} />
      <Line d={panel(6, top, WIDE - 12, high)} p={p} w={5} />
      {fig.title ? (
        <Label x={52} y={top + 72} text={fig.title} anchor="start" p={p} size={34} most={820} />
      ) : null}
      {rows.length === 0
        ? [0.78, 0.56, 0.7].map((w, i) => (
            <Line
              key={i}
              d={`M56 ${from + 34 + i * 70}h${w * 800}`}
              p={since(t, start + 0.2 + i * 0.1, 0.3)}
              color={i === 1 ? GREY : FAINT}
              w={16}
              glow={0}
            />
          ))
        : null}
      {rows.map((it, i) => {
        const y = from + (i + 0.5) * row;
        const said = it.text ?? it.label ?? '';
        const q = easeOut(since(t, it.at, 0.3));
        if (q <= 0) return null;
        const size = Math.min(54, row * 0.5);
        const x = it.icon ? 160 : 56;
        const type = { fontFamily: SANS, fontWeight: 600, letterSpacing: '-0.02em' };
        const wide = it.blank
          ? [470, 620, 390, 540][i % 4]
          : measureText({ text: said, fontSize: size, ...type }).width;
        const k = Math.min(
          1,
          (WIDE - x - (it.ticked !== undefined ? 60 + size * 1.3 : 60)) / Math.max(1, wide),
        );
        return (
          <g key={i} opacity={q} transform={`translate(0 ${(1 - q) * 26})`}>
            {it.icon ? (
              <Icon
                icon={it.icon}
                cx={98}
                cy={y}
                size={Math.min(82, row * 0.74)}
                t={t}
                at={it.at}
                red={it.red}
              />
            ) : null}
            {it.blank ? (
              <Line d={`M${x + 6} ${y}h${wide - 12}`} color={GREY} w={size * 0.3} glow={0} />
            ) : (
              <text
                x={x}
                y={y + size * 0.35}
                fill={it.red ? RED : WHITE}
                fontSize={size * k}
                {...type}
              >
                {said}
              </text>
            )}
            {it.crossed !== undefined ? (
              <Line
                d={`M${x - 8} ${y}h${wide * k + 16}`}
                p={easeInOut(since(t, it.crossed, 0.3))}
                color={RED}
                w={8}
              />
            ) : null}
            {it.ticked !== undefined ? (
              <Line
                d={`M${x + wide * k + size * 0.45} ${y + size * 0.02}l${size * 0.24} ${size * 0.26}l${size * 0.5} ${-size * 0.58}`}
                p={easeInOut(since(t, it.ticked, 0.3))}
                color={WHITE}
                w={7}
              />
            ) : null}
          </g>
        );
      })}
      {fig.stamp && stamp > 0 ? (
        <Stamp text={fig.stamp.text} p={stamp} cx={WIDE / 2} cy={top + high / 2 + 10} most={700} />
      ) : null}
    </>
  );
};

const Stamp: React.FC<{ text: string; p: number; cx: number; cy: number; most: number }> = ({
  text,
  p,
  cx,
  cy,
  most,
}) => {
  const { RED, SANS, SHEET } = useLook();
  const type = { fontFamily: SANS, fontWeight: 800, letterSpacing: '-0.04em' };
  const size = Math.min(150, (most / measureText({ text, fontSize: 100, ...type }).width) * 100);
  const w = measureText({ text, fontSize: size, ...type }).width + 70;
  return (
    <g
      opacity={clamp01(p * 2)}
      transform={`translate(${cx} ${cy}) rotate(-7) scale(${lerp(1.7, 1, easeOut(p))})`}
    >
      <path d={panel(-w / 2, -size * 0.66, w, size * 1.32, 18)} fill={SHEET} fillOpacity={0.82} />
      <Line d={panel(-w / 2, -size * 0.66, w, size * 1.32, 18)} color={RED} w={7} />
      <text x={0} y={size * 0.34} textAnchor="middle" fill={RED} fontSize={size} {...type}>
        {text}
      </text>
    </g>
  );
};

const Bubble: React.FC<Drawing> = ({ fig, t, h }) => {
  const { WHITE, RED, SANS } = useLook();
  const it = fig.items[0]!;
  const start = fig.held ? -9 : it.at;
  const said = it.text ?? it.label ?? '';
  const type = { fontFamily: SANS, fontWeight: 700, letterSpacing: '-0.03em' };
  // Broken where it fits best, as big as it can be.
  let best = { size: 0, rows: [said] };
  const words = said.split(' ');
  for (let rows = 1; rows <= 4; rows++) {
    const out: string[] = [];
    const goal = said.length / rows;
    let line = '';
    for (const w of words) {
      if (line && out.length < rows - 1 && line.length + w.length / 2 > goal) {
        out.push(line);
        line = w;
      } else line = line ? `${line} ${w}` : w;
    }
    out.push(line);
    const wide = Math.max(
      ...out.map((r) => measureText({ text: r, fontSize: 100, ...type }).width),
    );
    const size = Math.min(100, ((WIDE - 130) / wide) * 100, (h - 300) / (out.length * 1.16));
    if (size > best.size) best = { size, rows: out };
  }
  const high = best.rows.length * best.size * 1.16 + 90;
  const who = Math.min(230, h - high - 60);
  const top = Math.max(0, (h - high - who - 50) / 2);
  const p = easeInOut(since(t, start + 0.15, 0.45));
  const foot = top + high;
  return (
    <>
      <Icon
        icon={it.icon}
        cx={150}
        cy={foot + 50 + who / 2}
        size={who}
        t={t}
        at={fig.held ? -9 : fig.at}
      />
      {fig.thinks ? (
        <>
          <Line d={panel(6, top, WIDE - 12, high, 44)} p={p} w={6} />
          <circle
            cx={236}
            cy={foot + 34}
            r={14 * clamp01(p * 3)}
            fill="none"
            stroke={WHITE}
            strokeWidth={5}
          />
          <circle
            cx={204}
            cy={foot + 72}
            r={9 * clamp01(p * 3)}
            fill="none"
            stroke={WHITE}
            strokeWidth={5}
          />
        </>
      ) : (
        <Line
          d={`M50 ${top}H${WIDE - 50}a44 44 0 0 1 44 44V${foot - 44}a44 44 0 0 1 -44 44H300L216 ${foot + 58}L222 ${foot}H50a44 44 0 0 1 -44 -44V${top + 44}a44 44 0 0 1 44 -44z`}
          p={p}
          w={6}
        />
      )}
      {best.rows.map((r, i) => {
        const q = easeOut(since(t, start + 0.3 + i * 0.12, 0.3));
        return (
          <text
            key={i}
            x={64}
            y={top + 45 + best.size * (0.88 + i * 1.16)}
            opacity={q}
            fill={it.red && i === best.rows.length - 1 ? RED : WHITE}
            fontSize={best.size}
            {...type}
          >
            {r}
          </text>
        );
      })}
    </>
  );
};

const Ring: React.FC<Drawing> = ({ fig, t, h }) => {
  const { WHITE, RED, SANS, TRACK } = useLook();
  const it = fig.items[0]!;
  const r = Math.min(h - (it.label ? 110 : 40), 520) / 2;
  const [cx, cy] = [WIDE / 2, r + 20];
  const p = easeInOut(since(t, it.at, 0.9)) * clamp01((it.amount ?? 50) / 100);
  const a = Math.min(0.9999, p) * Math.PI * 2;
  const text = it.text ?? `${Math.round(it.amount ?? 50)}%`;
  return (
    <>
      <circle cx={cx} cy={cy} r={r} fill="none" stroke={TRACK} strokeWidth={22} />
      {p > 0.002 ? (
        <Line
          d={`M${cx} ${cy - r}A${r} ${r} 0 ${a > Math.PI ? 1 : 0} 1 ${cx + r * Math.sin(a)} ${cy - r * Math.cos(a)}`}
          color={RED}
          w={22}
          glow={0.7}
        />
      ) : null}
      {it.icon && !it.text ? (
        <Icon icon={it.icon} cx={cx} cy={cy} size={r} t={t} at={it.at} />
      ) : (
        <text
          x={cx}
          y={cy + r * 0.2}
          textAnchor="middle"
          fill={WHITE}
          fontFamily={SANS}
          fontWeight={800}
          letterSpacing="-0.05em"
          fontSize={Math.min(r * 0.6, (r * 2.7) / Math.max(2, text.length))}
        >
          {counted(text, easeOut(since(t, it.at, 0.9)))}
        </text>
      )}
      <Label
        x={cx}
        y={cy + r + 78}
        text={it.label ?? ''}
        p={since(t, it.at + 0.3, 0.3)}
        size={40}
        most={880}
      />
    </>
  );
};

const Timeline: React.FC<Drawing> = ({ fig, t, h }) => {
  const { WHITE, RED, SANS, SHEET, TRACK } = useLook();
  const n = fig.items.length;
  const step = h / n;
  const x = 90;
  const reach = fig.items.reduce(
    (most, it, i) =>
      t >= it.at ? lerp(most, (i + 0.5) * step, easeInOut(since(t, it.at - 0.05, 0.4))) : most,
    step / 2,
  );
  return (
    <>
      <Line
        d={`M${x} ${step / 2}V${h - step / 2}`}
        color={TRACK}
        w={6}
        glow={0}
        p={fig.held ? 1 : since(t, fig.at, 0.3)}
      />
      <Line d={`M${x} ${step / 2}V${reach}`} color={RED} w={8} />
      {fig.items.map((it, i) => {
        const y = (i + 0.5) * step;
        const p = backOut(since(t, it.at, 0.35));
        const said = it.text ?? it.label ?? '';
        const under = it.text ? (it.label ?? '') : '';
        const size = Math.min(70, step * 0.42);
        const type = { fontFamily: SANS, fontWeight: 700, letterSpacing: '-0.03em' };
        const from = it.icon ? 300 : 170;
        const k = Math.min(
          1,
          (WIDE - from - 10) /
            Math.max(1, measureText({ text: said, fontSize: size, ...type }).width),
        );
        return t < it.at ? null : (
          <g key={i}>
            <circle cx={x} cy={y} r={34 * p} fill={SHEET} stroke={RED} strokeWidth={7} />
            {fig.kind === 'steps' ? (
              <text
                x={x}
                y={y + 13}
                textAnchor="middle"
                fill={WHITE}
                fontFamily={SANS}
                fontWeight={800}
                fontSize={36}
                opacity={clamp01(p)}
              >
                {i + 1}
              </text>
            ) : (
              <circle cx={x} cy={y} r={11 * p} fill={RED} />
            )}
            {it.icon ? (
              <Icon
                icon={it.icon}
                cx={214}
                cy={y}
                size={Math.min(120, step * 0.7)}
                t={t}
                at={it.at + 0.08}
                red={it.red}
              />
            ) : null}
            <g opacity={easeOut(since(t, it.at + 0.08, 0.25))}>
              <text
                x={from}
                y={y + (under ? 0 : size * 0.35)}
                fill={it.red ? RED : WHITE}
                fontSize={size * k}
                {...type}
              >
                {said}
              </text>
              {under ? (
                <Label
                  x={from}
                  y={y + 48}
                  text={under}
                  anchor="start"
                  size={32}
                  most={WIDE - from - 10}
                />
              ) : null}
            </g>
          </g>
        );
      })}
    </>
  );
};

const Cycle: React.FC<Drawing> = ({ fig, t, h }) => {
  const { RED, GREY, FAINT, SHEET } = useLook();
  const n = fig.items.length;
  const r = Math.min(h / 2 - 120, 270);
  const [cx, cy] = [WIDE / 2, h / 2 - 16];
  const start = fig.held ? -9 : fig.at;
  const spin = Math.max(0, t - fig.items[n - 1]!.at - 0.4) * 0.9;
  const dot = -Math.PI / 2 + spin;
  return (
    <>
      <Line
        d={`M${cx} ${cy - r}a${r} ${r} 0 1 1 -0.01 0`}
        p={easeInOut(since(t, start, 0.9))}
        color={FAINT}
        w={6}
        glow={0}
      />
      {spin > 0 ? (
        <Line
          d={`M${cx + r * Math.cos(dot - 0.7)} ${cy + r * Math.sin(dot - 0.7)}A${r} ${r} 0 0 1 ${cx + r * Math.cos(dot)} ${cy + r * Math.sin(dot)}`}
          color={RED}
          w={10}
        />
      ) : null}
      {fig.items.map((it, i) => {
        const a = -Math.PI / 2 + (i / n) * Math.PI * 2;
        const [x, y] = [cx + r * Math.cos(a), cy + r * Math.sin(a)];
        return t < it.at ? null : (
          <g key={i}>
            <circle cx={x} cy={y} r={86 * backOut(since(t, it.at, 0.35))} fill={SHEET} />
            <Icon icon={it.icon} cx={x} cy={y} size={128} t={t} at={it.at} red={it.red} />
            {it.label ? (
              <rect
                x={x - it.label.length * 13 - 14}
                y={y + 76}
                width={it.label.length * 26 + 28}
                height={44}
                fill={SHEET}
              />
            ) : null}
            <Label
              x={x}
              y={y + 108}
              text={it.label ?? ''}
              p={since(t, it.at + 0.1, 0.3)}
              size={30}
              most={300}
              color={it.red ? RED : GREY}
            />
          </g>
        );
      })}
    </>
  );
};

const DRAWN: Record<string, React.FC<Drawing>> = {
  icons: Row,
  flow: Row,
  versus: Row,
  many: Many,
  chart: Chart,
  bars: Bars,
  number: Num,
  card: Card,
  bubble: Bubble,
  ring: Ring,
  timeline: Timeline,
  steps: Timeline,
  cycle: Cycle,
};

/** Panels and curves hang in space and turn a little; a row of things or a number faces us. */
const DEEP = new Set(['chart', 'card', 'bars', 'timeline', 'steps']);

const Figure: React.FC<{ fig: NeonFigure; t: number; index: number }> = ({
  fig: given,
  t,
  index,
}) => {
  const { look } = useLook();
  const fig = {
    ...given,
    items: given.items.map((it) =>
      it.then && t >= it.then.at ? { ...it, ...it.then, at: it.at } : it,
    ),
  };
  const Draw = DRAWN[fig.kind];
  if (!Draw || t < fig.at || t >= fig.out) return null;
  const gone = fig.holds ? 0 : easeInOut(since(t, fig.out - LEAVE, LEAVE));
  // Seconds since it was first drawn, also when that was in the scene before.
  const life = t - fig.at + (fig.age ?? 0);
  const way = index % 2 ? -1 : 1;
  const turn =
    DEEP.has(fig.kind) && look.tilt
      ? way * (9 * Math.exp(-life * 1.1) - Math.min(5, life * 0.9))
      : 0;
  let zoom = 1 + (fig.hook ? Math.min(0.1, life * 0.035) : Math.min(0.06, life * 0.016));
  let [ox, oy] = [50, 50];
  if (fig.close) {
    // In on the point that was just named.
    const k =
      easeInOut(since(t, fig.close.at, 0.6)) * (1 - easeInOut(since(t, fig.close.at + 2.4, 0.6)));
    // Not so far that the start of the curve or its names leave the screen.
    zoom += 0.1 * k;
    const [x, y] = plot(fig, fig.h).at(
      fig.shape,
      clamp01((fig.items[fig.close.item]?.amount ?? 50) / 100),
    );
    [ox, oy] = [(x / WIDE) * 100, (y / fig.h) * 100];
  }
  return (
    <div
      style={{
        position: 'absolute',
        left: LEFT,
        top: fig.y,
        width: WIDE,
        height: fig.h,
        ...leaving(look, gone),
        transform: `translateX(${look.leave === 'blur' ? -150 * gone : 0}px) perspective(1500px) rotateY(${turn}deg) rotateX(${turn * 0.25}deg) scale(${zoom})`,
        transformOrigin: `${ox}% ${oy}%`,
      }}
    >
      <svg
        width={WIDE}
        height={fig.h}
        viewBox={`0 0 ${WIDE} ${fig.h}`}
        style={{ overflow: 'visible' }}
      >
        <Draw fig={fig} t={t} h={fig.h} />
      </svg>
    </div>
  );
};

/** What it is all drawn on. Glowing lines: black, but not flat, with a breath of light behind the
 * middle and a grid of dots nobody notices. */
const Ground: React.FC = () => {
  const { look } = useLook();
  const { back, back2, ink } = look;
  if (
    look === GLOWING ||
    (look.ground === 'glow' && back === GLOWING.back && back2 === GLOWING.back2)
  ) {
    return (
      <AbsoluteFill
        style={{
          background:
            'radial-gradient(ellipse 95% 62% at 50% 45%, #13121b 0%, #0a090e 48%, #030304 100%)',
        }}
      >
        <AbsoluteFill
          style={{
            backgroundImage:
              'radial-gradient(circle, rgba(255,255,255,.05) 1.6px, transparent 2px)',
            backgroundSize: '54px 54px',
            opacity: 0.6,
          }}
        />
      </AbsoluteFill>
    );
  }
  const base =
    look.ground === 'glow'
      ? `radial-gradient(ellipse 95% 62% at 50% 45%, ${back2} 0%, ${back} 100%)`
      : look.ground === 'fade'
        ? `linear-gradient(180deg, ${back2} 0%, ${back} 100%)`
        : back;
  const drawn: Record<string, React.CSSProperties> = {
    grid: {
      backgroundImage: `linear-gradient(${see(ink, 0.1)} 2px, transparent 2px), linear-gradient(90deg, ${see(ink, 0.1)} 2px, transparent 2px)`,
      backgroundSize: '72px 72px',
      backgroundPosition: '35px 35px',
    },
    dots: {
      backgroundImage: `radial-gradient(circle, ${see(ink, 0.18)} 3px, transparent 3.6px)`,
      backgroundSize: '54px 54px',
    },
    // Ruled, with a margin.
    paper: {
      backgroundImage: `linear-gradient(90deg, transparent 44px, ${see(look.accent, 0.35)} 44px, ${see(look.accent, 0.35)} 47px, transparent 47px), repeating-linear-gradient(180deg, transparent 0 78px, ${see(ink, 0.13)} 78px 80px)`,
    },
  };
  return (
    <AbsoluteFill style={{ background: base }}>
      {drawn[look.ground] ? <AbsoluteFill style={drawn[look.ground]} /> : null}
    </AbsoluteFill>
  );
};

export const NeonView: React.FC<{
  layer: NeonLayer;
  t: number;
  handle?: string;
  look?: NeonLook;
}> = ({ layer, t, handle, look = GLOWING }) => {
  const names = React.useMemo(() => named(look), [look]);
  return (
    <LookContext.Provider value={names}>
      <AbsoluteFill style={{ overflow: 'hidden' }}>
        <Ground />
        {layer.figures.map((f, i) => (
          <Figure key={`f${i}`} fig={f} t={t} index={i + (layer.index ?? 0)} />
        ))}
        {layer.pages.map((p, i) => (
          <Page key={`p${i}`} page={p} t={t} />
        ))}
        {handle ? (
          <div
            style={{
              position: 'absolute',
              right: LEFT,
              top: 1548,
              fontFamily: cssFamily('barlow-condensed'),
              fontSize: 30,
              fontWeight: 600,
              letterSpacing: '0.04em',
              color: see(look.ink, 0.42),
            }}
          >
            {(handle.startsWith('@') ? handle : `@${handle}`).toUpperCase()}
          </div>
        ) : null}
      </AbsoluteFill>
    </LookContext.Provider>
  );
};

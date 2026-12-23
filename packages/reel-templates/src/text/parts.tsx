/** Pieces every text screen shares: animated words, moving backdrops, phone chrome. */
import React from 'react';
import { backOut, clamp01, easeInOut, easeOut, rng } from '../designed/motion';
import { contrast, face, fontOf, H, isDark, mix, readable, typing, ui, W, type Fitted, type FontSpec, type Word } from './kit';
import type { Backdrop, Motion, TextDeck, TextScene } from './types';

/** Everything a screen needs to draw one moment. */
export interface Moment {
  deck: TextDeck;
  scene: TextScene;
  index: number;
  /** Seconds into the reel, and into this scene. */
  t: number;
  s: number;
  starts: number[];
  total: number;
  paper: string;
  ink: string;
  accent: string;
  font: FontSpec;
  motion: Motion;
}

export function look(deck: TextDeck) {
  const paper = deck.paper;
  return { paper, ink: readable(deck.ink, paper), accent: deck.accent, font: fontOf(deck.font), motion: deck.motion ?? 'snappy' };
}

function wordStyle(motion: Motion, p: number, i: number): React.CSSProperties {
  if (p >= 1) return {};
  const e = easeOut(p);
  if (motion === 'calm') return { opacity: e, transform: `translateY(${(1 - e) * 26}px)`, filter: `blur(${(1 - e) * 10}px)` };
  if (motion === 'loud') {
    const tilt = i % 2 ? 7 : -7;
    return { opacity: clamp01(p * 5), transform: `scale(${1 + 1.1 * (1 - e) ** 2}) rotate(${tilt * (1 - e)}deg)` };
  }
  return { opacity: clamp01(p * 3), transform: `translateY(${(1 - backOut(p)) * 46}px) scale(${0.82 + 0.18 * backOut(p)})` };
}

/** A hand-drawn line that draws itself. */
export const Scribble: React.FC<{ w: number; h?: number; color: string; p: number; thick?: number; seed?: number }> = ({ w, h = 26, color, p, thick = 10, seed = 0 }) => {
  const r = rng(`scribble${seed}`);
  const a = h * (0.25 + r() * 0.4);
  const b = h * (0.35 + r() * 0.5);
  return (
    <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} style={{ display: 'block', overflow: 'visible' }}>
      <path d={`M 4 ${h * 0.6} C ${w * 0.25} ${a}, ${w * 0.55} ${b}, ${w - 4} ${h * 0.35}`} pathLength={1} fill="none" stroke={color} strokeWidth={thick} strokeLinecap="round" strokeDasharray="1 1" strokeDashoffset={1 - easeInOut(p)} opacity={p > 0 ? 1 : 0} />
    </svg>
  );
};

/** Fitted lines of words, arriving one by one. `already` = everything is there from frame 1
 * (the opening scene), with only a small settle, so nobody scrolls past an empty screen. */
export const Lines: React.FC<{
  fitted: Fitted;
  font: FontSpec;
  color: string;
  /** Colour behind the words, to decide how a starred word stands out. */
  on: string;
  accent: string;
  s: number;
  motion: Motion;
  align?: 'left' | 'center' | 'right';
  already?: boolean;
  /** Seconds for all the words to have arrived. */
  over?: number;
  lead?: number;
  spacing?: string;
}> = ({ fitted, font, color, on, accent, s, motion, align = 'left', already, over = 0.7, lead = 1.12, spacing }) => {
  const count = fitted.lines.reduce((n, l) => n + l.length, 0);
  const each = Math.min(0.14, over / Math.max(1, count));
  const loudAccent = contrast(accent, on) >= 3;
  let n = -1;
  return (
    <div style={{ fontFamily: font.family, fontWeight: font.weight, fontSize: fitted.size, lineHeight: lead, color, textAlign: align, textTransform: font.caps ? 'uppercase' : 'none', letterSpacing: spacing }}>
      {fitted.lines.map((line, li) => (
        <div key={li} style={{ whiteSpace: 'nowrap' }}>
          {line.map((w, wi) => {
            n += 1;
            const p = already ? 1 : clamp01((s - n * each) / 0.32);
            const under = w.em && !loudAccent;
            return (
              <React.Fragment key={wi}>
                <span style={{ position: 'relative', display: 'inline-block', color: w.em && loudAccent ? accent : undefined, ...wordStyle(motion, p, n) }}>
                  {w.text}
                  {under ? (
                    <span style={{ position: 'absolute', left: 0, right: 0, bottom: '-0.02em', height: '0.13em', borderRadius: '0.07em', background: accent, transformOrigin: 'left', transform: `scaleX(${easeInOut(clamp01((s - n * each - 0.25) / 0.35) || (already ? clamp01(s / 0.5) : 0))})` }} />
                  ) : null}
                </span>
                {wi < line.length - 1 ? ' ' : ''}
              </React.Fragment>
            );
          })}
        </div>
      ))}
    </div>
  );
};

/** Wrapped lines revealed letter by letter, without the layout jumping as they arrive. */
export const Typed: React.FC<{ fitted: Fitted; letters: number; lead: number; caret?: string; em?: React.CSSProperties }> = ({ fitted, letters, lead, caret, em }) => {
  let left = letters;
  let done = false;
  const caretMark = caret ? <span style={{ display: 'inline-block', width: '0.07em', height: '0.95em', background: caret, verticalAlign: '-0.12em', marginRight: '-0.07em' }} /> : null;
  return (
    <>
      {fitted.lines.map((line, li) => {
        const parts: React.ReactNode[] = [];
        line.forEach((w, wi) => {
          const take = Math.max(0, Math.min(w.text.length, left));
          left -= take + 1;
          parts.push(
            <span key={wi}>
              {take > 0 ? <span style={w.em ? em : undefined}>{w.text.slice(0, take)}</span> : null}
              {take < w.text.length ? (
                <>
                  {!done ? caretMark : null}
                  <span style={{ opacity: 0 }}>{w.text.slice(take)}</span>
                </>
              ) : null}
              {wi < line.length - 1 ? ' ' : ''}
            </span>,
          );
          if (take < w.text.length) done = true;
        });
        const last = li === fitted.lines.length - 1;
        return (
          <div key={li} style={{ whiteSpace: 'nowrap', height: fitted.size * lead, lineHeight: `${fitted.size * lead}px` }}>
            {parts}
            {last && !done ? caretMark : null}
          </div>
        );
      })}
    </>
  );
};

export const lineText = (line: Word[]) => line.map((w) => w.text).join(' ');

/* -------------------------------------------------------------------------- backdrops */

const GRAIN =
  "url(\"data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='320' height='320'><filter id='n'><feTurbulence type='fractalNoise' baseFrequency='.8' numOctaves='2' stitchTiles='stitch'/><feColorMatrix values='0 0 0 0 .5 0 0 0 0 .5 0 0 0 0 .5 0 0 0 .55 0'/></filter><rect width='320' height='320' filter='url(%23n)'/></svg>\")";

/** A still sheet of film grain; it hops now and then so flat colour feels like a material. */
export const Grain: React.FC<{ t: number; amount?: number }> = ({ t, amount = 0.16 }) => {
  const hop = Math.floor(t * 8);
  return (
    <div style={{ position: 'absolute', inset: 0, backgroundImage: GRAIN, backgroundPosition: `${(hop * 137) % 320}px ${(hop * 71) % 320}px`, opacity: amount, mixBlendMode: 'overlay' }} />
  );
};

/** A moving background made from the deck's own colours, always quieter than the words. */
export const BackdropView: React.FC<{ kind: Backdrop | undefined; paper: string; accent: string; ink: string; t: number }> = ({ kind = 'plain', paper, accent, ink, t }) => {
  const faint = mix(paper, accent, 0.34);
  const line = mix(paper, ink, 0.12);
  let art: React.ReactNode = null;
  if (kind === 'glow') {
    const spot = (x: number, y: number, r: number, c: string) => `radial-gradient(circle ${r}px at ${x}px ${y}px, ${c}, transparent)`;
    art = (
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background: [
            spot(180 + 160 * Math.sin(t * 0.7), 260 + 120 * Math.cos(t * 0.5), 900, mix(paper, accent, 0.5)),
            spot(980 + 120 * Math.cos(t * 0.6), 1660 + 160 * Math.sin(t * 0.8), 980, mix(paper, accent, 0.62)),
            spot(860 + 180 * Math.sin(t * 0.45 + 2), 620 + 200 * Math.cos(t * 0.4), 640, mix(paper, isDark(paper) ? '#ffffff' : '#000000', 0.1)),
          ].join(','),
        }}
      />
    );
  } else if (kind === 'grid') {
    const move = (t * 26) % 108;
    art = <div style={{ position: 'absolute', inset: 0, backgroundImage: `linear-gradient(${line} 3px, transparent 3px), linear-gradient(90deg, ${line} 3px, transparent 3px)`, backgroundSize: '108px 108px', backgroundPosition: `${move}px ${move}px` }} />;
  } else if (kind === 'dots') {
    const move = (t * 22) % 72;
    art = <div style={{ position: 'absolute', inset: 0, backgroundImage: `radial-gradient(${mix(paper, ink, 0.18)} 7px, transparent 8px)`, backgroundSize: '72px 72px', backgroundPosition: `${move}px ${-move}px` }} />;
  } else if (kind === 'rays') {
    art = <div style={{ position: 'absolute', left: W / 2 - 1500, top: 900 - 1500, width: 3000, height: 3000, background: `repeating-conic-gradient(${faint} 0deg 11deg, ${paper} 11deg 22deg)`, transform: `rotate(${t * 5}deg)`, opacity: 0.6 }} />;
  } else if (kind === 'stripes') {
    const move = (t * 44) % 170;
    art = <div style={{ position: 'absolute', inset: -200, backgroundImage: `repeating-linear-gradient(135deg, ${mix(paper, accent, 0.2)} 0 60px, ${paper} 60px 120px)`, transform: `translateX(${move - 170}px)` }} />;
  } else if (kind === 'waves') {
    const band = (y: number, amp: number, speed: number) => {
      let d = `M 0 ${H}`;
      for (let x = 0; x <= W; x += 60) d += ` L ${x} ${y + amp * Math.sin(x / 170 + t * speed)}`;
      return `${d} L ${W} ${H} Z`;
    };
    art = (
      <svg width={W} height={H} style={{ position: 'absolute', inset: 0 }}>
        <path d={band(1540, 44, 1.3)} fill={mix(paper, accent, 0.3)} />
        <path d={band(1650, 38, -1.7)} fill={mix(paper, accent, 0.58)} />
        <path d={band(1760, 30, 2.1)} fill={accent} />
      </svg>
    );
  } else if (kind === 'confetti') {
    const r = rng('confetti');
    art = Array.from({ length: 34 }, (_, i) => {
      const x = r() * W;
      const y0 = r() * H;
      const v = 60 + r() * 110;
      const y = ((y0 + t * v) % (H + 80)) - 40;
      // Keep the middle, where the words are, clear.
      const side = Math.abs(x - W / 2) / (W / 2);
      return <div key={i} style={{ position: 'absolute', left: x, top: y, width: 18 + r() * 16, height: 26, borderRadius: i % 3 ? 4 : 20, background: i % 2 ? accent : mix(paper, ink, 0.3), opacity: 0.2 + 0.7 * side ** 2, transform: `rotate(${i * 40 + t * 90}deg) rotateX(${t * 200 + i * 30}deg)` }} />;
    });
  }
  return (
    <div style={{ position: 'absolute', inset: 0, background: paper, overflow: 'hidden' }}>
      {art}
      <Grain t={t} />
    </div>
  );
};

/* ----------------------------------------------------------------------- phone chrome */

export const StatusBar: React.FC<{ color: string; time?: string }> = ({ color, time = '2:14' }) => (
  <div style={{ position: 'absolute', left: 0, right: 0, top: 34, height: 60, padding: '0 64px', display: 'flex', alignItems: 'center', justifyContent: 'space-between', color, fontFamily: ui().family, fontWeight: 700, fontSize: 40 }}>
    <span>{time}</span>
    <svg width={156} height={40} viewBox="0 0 156 40">
      {[0, 1, 2, 3].map((i) => (
        <rect key={i} x={i * 13} y={28 - i * 7} width={9} height={10 + i * 7} rx={2} fill={color} />
      ))}
      <path d="M62 17 q16 -14 32 0 M68 24 q10 -8 20 0 M75 31 q3 -3 6 0" stroke={color} strokeWidth={5} fill="none" strokeLinecap="round" />
      <rect x={106} y={9} width={42} height={24} rx={7} fill="none" stroke={color} strokeWidth={3} opacity={0.5} />
      <rect x={110} y={13} width={22} height={16} rx={3} fill={color} />
      <rect x={150} y={17} width={4} height={8} rx={2} fill={color} opacity={0.5} />
    </svg>
  </div>
);

/** How far a growing column must slide up to keep its newest line in view, eased per scene. */
export function follow(bottoms: number[], index: number, s: number, floor: number, from = 0): number {
  const need = (b: number | undefined) => Math.max(0, (b ?? 0) - floor);
  const now = need(bottoms[index]);
  const before = index ? need(bottoms[index - 1]! + from) : now;
  return before + (now - before) * easeOut(clamp01(s / 0.35));
}

const ROWS = ['qwertyuiop', 'asdfghjkl', 'zxcvbnm'];
/** A phone keyboard whose keys light up as the words are typed. It fills the part of the
 * frame Instagram covers with its own caption, so nothing important ever sits there. */
export const Keyboard: React.FC<{ dark: boolean; pressed?: string; top?: number }> = ({ dark, pressed, top = 1500 }) => {
  const bg = dark ? '#1b1c20' : '#d3d6dd';
  const key = dark ? '#4a4c53' : '#ffffff';
  const special = dark ? '#33353b' : '#aeb3be';
  const ink = dark ? '#ffffff' : '#0d0d10';
  const hit = (pressed ?? '').toLowerCase();
  const cell = (label: React.ReactNode, w: number, on: boolean, fill = key, i: React.Key = 0) => (
    <div key={i} style={{ width: w, height: 88, borderRadius: 12, background: on ? (dark ? '#8a8d96' : '#9da3b0') : fill, color: ink, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 44, boxShadow: `0 3px 0 ${dark ? '#0c0c0e' : '#8b8f99'}`, transform: on ? 'translateY(3px)' : undefined }}>
      {label}
    </div>
  );
  return (
    <div style={{ position: 'absolute', left: 0, right: 0, top, height: H - top, background: bg, padding: '20px 12px', display: 'flex', flexDirection: 'column', gap: 18, fontFamily: ui().family, boxSizing: 'border-box' }}>
      {ROWS.map((row, r) => (
        <div key={r} style={{ display: 'flex', gap: 12, justifyContent: 'center' }}>
          {r === 2 ? cell('⇧', 122, false, special, 'shift') : null}
          {row.split('').map((c) => cell(c, 93, hit === c, key, c))}
          {r === 2 ? cell('⌫', 122, false, special, 'del') : null}
        </div>
      ))}
      <div style={{ display: 'flex', gap: 12, justifyContent: 'center' }}>
        {cell('123', 200, false, special, 'n')}
        {cell('space', 580, hit === ' ', key, 's')}
        {cell('return', 240, false, special, 'r')}
      </div>
    </div>
  );
};

/** The letter being typed right now, for the keyboard. */
export function pressing(text: string, s: number, seconds: number): string | undefined {
  const full = text.replace(/\*/g, '');
  const p = s / typing(text, seconds);
  if (p <= 0 || p >= 1) return undefined;
  return full[Math.floor(full.length * p)];
}

export const Avatar: React.FC<{ name: string; size: number; color: string }> = ({ name, size, color }) => (
  <div style={{ width: size, height: size, borderRadius: size, flexShrink: 0, background: `linear-gradient(160deg, ${mix(color, '#ffffff', 0.28)}, ${color})`, color: readable('#ffffff', color, 2.6), display: 'flex', alignItems: 'center', justifyContent: 'center', fontFamily: ui().family, fontWeight: 700, fontSize: size * 0.44 }}>
    {(name.trim()[0] ?? '?').toUpperCase()}
  </div>
);

export { face };

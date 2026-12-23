/** Phone screens that keep a tally of everyday life: a diary, reviews and settings. Drawn
 * generically, with no real brand's marks. */
import React from 'react';
import { backOut, clamp01, easeInOut, easeOut } from '../designed/motion';
import { clock, clockText, FIRST_WAIT, fit, isDark, markAt, mix, readable, stars, switchedOn, ui, W, width100, wrapAt, type Fitted } from './kit';
import { Avatar, follow, StatusBar, type Moment } from './parts';

/** The heading opens big in the middle of the screen, then settles into its place as the first
 * entry arrives, so the reel never starts on an empty app. */
function opening(index: number, s: number, top: number, height: number, width: number): React.CSSProperties {
  const p = index === 0 ? 0 : index === 1 ? easeInOut(clamp01(s / 0.34)) : 1;
  const grow = Math.min(1.7, 930 / Math.max(1, width));
  const k = 1 + (grow - 1) * (1 - p);
  const middle = 800 - (height * grow) / 2 - top;
  return { transformOrigin: '0 0', transform: `translateY(${middle * (1 - p)}px) scale(${k})` };
}
/** The first entry waits for the heading to get out of its way. */
const wait = (index: number) => (index === 1 ? FIRST_WAIT : 0);
const wide = (f: Fitted, weight: number) => Math.max(...f.lines.map((l) => (width100(words(l), ui(weight)) * f.size) / 100));

const words = (line: { text: string }[]) => line.map((w) => w.text).join(' ');

/** A day's diary filling up, one entry at a time, with the "now" line moving down it. */
export const Diary: React.FC<Moment> = ({ deck, index, s, paper, ink, accent }) => {
  const soft = mix(paper, ink, 0.55);
  const day = deck.title || 'Tuesday';
  const red = readable('#e5384f', paper, 3);
  const head = fit(deck.scenes[0]!.text, ui(700), { w: 930, h: 260, max: 88, min: 50, lead: 1.14 });
  const tones = [accent, mix(accent, ink, 0.35), mix(accent, '#ffb300', 0.5), mix(accent, '#12a594', 0.55)];
  const top0 = 420 + head.height + 60;
  let y = top0;
  const rows = deck.scenes.slice(1).map((m, k) => {
    const f = wrapAt(m.text, ui(600), 72, 690, 1.16);
    const top = y;
    const h = Math.max(172, f.height + 70);
    y += h + 22;
    return { m, f, top, h, bottom: top + h, tone: tones[k % tones.length]! };
  });
  const up = follow([top0, ...rows.map((r) => r.bottom)], index, s, 1480);
  const mid = (k: number) => (rows[k] ? rows[k]!.top - 11 : top0 - 40);
  const nowAt = index ? mid(index - 2) + (mid(index - 1) - mid(index - 2)) * easeInOut(clamp01((s - wait(index)) / 0.45)) : top0 - 24;
  // The phone's clock keeps up with the day.
  const hour = /^(\d{1,2})[:.](\d\d)$/.exec((deck.scenes[Math.max(1, index)]?.extras?.[0] ?? '').trim());
  const line = mix(paper, ink, 0.1);
  return (
    <div style={{ position: 'absolute', inset: 0, background: paper, color: ink, fontFamily: ui().family }}>
      {Array.from({ length: 9 }, (_, k) => (
        <div key={k} style={{ position: 'absolute', left: 252, right: 0, top: 520 + k * 194, height: 3, background: line, opacity: index === 0 ? 0.6 : 0.6 * (1 - clamp01(index === 1 ? s / 0.4 : 1)) }} />
      ))}
      <div style={{ position: 'absolute', inset: 0, transform: `translateY(${-up}px)` }}>
        <div data-scene={0} style={{ position: 'absolute', left: 75, top: 420, fontSize: head.size, fontWeight: 700, lineHeight: 1.14, ...opening(index, s, 420, head.height, wide(head, 700)) }}>
          {head.lines.map((l, k) => (
            <div key={k} style={{ whiteSpace: 'nowrap' }}>{words(l)}</div>
          ))}
        </div>
        {rows.map(({ m, f, top, h, tone }, k) => {
          if (k + 1 > index) return null;
          const p = k + 1 === index ? clamp01((s - wait(index)) / 0.36) : 1;
          const fill = mix(paper, tone, isDark(paper) ? 0.3 : 0.17);
          const time = fit(m.extras?.[0] ?? '', ui(600), { w: 170, h: 100, max: 46, min: 26, lead: 1.1 });
          return (
            <div key={k} data-scene={k + 1} style={{ position: 'absolute', left: 0, right: 0, top, height: h }}>
              <div style={{ position: 'absolute', left: 60, top: 18, width: 180, fontSize: time.size, fontWeight: 600, lineHeight: 1.1, color: soft, opacity: p }}>
                {time.lines.map((l, q) => (
                  <div key={q}>{words(l)}</div>
                ))}
              </div>
              <div style={{ position: 'absolute', left: 252, right: 54, top: 0, height: h, borderRadius: 28, background: fill, overflow: 'hidden', transformOrigin: '0 0', transform: `scale(${0.9 + 0.1 * backOut(p)}, ${Math.max(0.05, backOut(p))})`, opacity: clamp01(p * 3) }}>
                <div style={{ position: 'absolute', left: 0, top: 0, bottom: 0, width: 14, background: tone }} />
                <div style={{ position: 'absolute', left: 46, top: 0, bottom: 0, display: 'flex', flexDirection: 'column', justifyContent: 'center', fontSize: f.size, fontWeight: 600, lineHeight: 1.16, color: readable(ink, fill) }}>
                  {f.lines.map((l, q) => (
                    <div key={q} style={{ whiteSpace: 'nowrap' }}>
                      {l.map((w, i) => (
                        <span key={i} style={{ fontWeight: w.em ? 850 : undefined, textDecoration: w.em ? 'underline' : undefined, textDecorationThickness: 5, textUnderlineOffset: 9 }}>
                          {w.text}
                          {i < l.length - 1 ? ' ' : ''}
                        </span>
                      ))}
                    </div>
                  ))}
                </div>
              </div>
            </div>
          );
        })}
        {index && s >= wait(index) ? (
          <div style={{ position: 'absolute', left: 236, right: 0, top: nowAt - 3, height: 6, background: red }}>
            <div style={{ position: 'absolute', left: -13, top: -12, width: 30, height: 30, borderRadius: 30, background: red }} />
          </div>
        ) : null}
      </div>
      <div style={{ position: 'absolute', left: 0, right: 0, top: 0, height: 380, background: `linear-gradient(${paper} 90%, transparent)` }} />
      <StatusBar color={ink} time={hour ? hour[0].replace('.', ':') : clockText(clock(deck))} />
      <div style={{ position: 'absolute', left: 75, top: 178, right: 75, display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <span style={{ fontSize: Math.min(104, 78000 / width100(day, ui(800))), whiteSpace: 'nowrap', fontWeight: 800, letterSpacing: '-0.03em', color: readable(accent, paper, 3) }}>{day}</span>
        <span style={{ width: 84, height: 84, borderRadius: 84, background: mix(paper, ink, 0.08), display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 66, fontWeight: 400, color: soft }}>+</span>
      </div>
    </div>
  );
};

const STAR = 'M12 1.8 L15.1 8.4 L22.3 9.3 L17 14.3 L18.4 21.4 L12 17.9 L5.6 21.4 L7 14.3 L1.7 9.3 L8.9 8.4 Z';
const Stars: React.FC<{ value: number; size: number; color: string; off: string; s?: number }> = ({ value, size, color, off, s = 9 }) => (
  <div style={{ display: 'flex', gap: size * 0.12 }}>
    {[0, 1, 2, 3, 4].map((i) => {
      const p = clamp01((s - 0.2 - i * 0.11) / 0.22);
      const lit = Math.max(0, Math.min(1, value - i));
      return (
        <svg key={i} width={size} height={size} viewBox="0 0 24 24" style={{ transform: `scale(${lit && p < 1 ? 0.5 + 0.5 * backOut(p) : 1})` }}>
          <path d={STAR} fill={off} />
          <path d={STAR} fill={color} style={{ clipPath: `inset(0 ${100 - lit * 100}% 0 0)` }} opacity={p} />
        </svg>
      );
    })}
  </div>
);

/** Star reviews of something nobody reviews. The average moves as each one lands. */
export const Reviews: React.FC<Moment> = ({ deck, index, s, paper, ink, accent }) => {
  const dark = isDark(paper);
  const page = dark ? paper : mix(paper, ink, 0.05);
  const card = dark ? mix(paper, '#ffffff', 0.11) : '#ffffff';
  const on = readable(ink, card);
  const soft = mix(card, on, 0.55);
  const gold = contrastGold(accent, card);
  const head = fit(deck.scenes[0]!.text, ui(800), { w: 930, h: 300, max: 104, min: 56, lead: 1.08 });
  const given = deck.scenes.slice(1).map((m) => stars(m));
  const average = (n: number) => (n > 0 ? given.slice(0, n).reduce((a, b) => a + b, 0) / n : 0);
  const score = average(index - 1) + (average(index) - average(index - 1)) * easeOut(clamp01((s - 0.7) / 0.5));
  const top0 = 210 + head.height + 180;
  let y = top0;
  const rows = deck.scenes.slice(1).map((m) => {
    const f = wrapAt(m.text, ui(500), 62, 820, 1.24);
    const top = y;
    const h = f.height + 216;
    y += h + 26;
    return { m, f, top, h, bottom: top + h };
  });
  const up = follow([top0, ...rows.map((r) => r.bottom)], index, s, 1490);
  const move = opening(index, s, 200, head.height + 150, wide(head, 800));
  const rating = opening(index, s, 200, head.height + 150, wide(head, 800));
  rating.transformOrigin = `0 ${-(head.height + 34)}px`;
  const tones = [accent, '#2f8f6b', '#8a5bd6', '#c93f77', '#2f7fc4'];
  return (
    <div style={{ position: 'absolute', inset: 0, background: page, color: ink, fontFamily: ui().family }}>
      <div style={{ position: 'absolute', inset: 0, transform: `translateY(${-up}px)` }}>
        <div data-scene={0} style={{ position: 'absolute', left: 75, top: 200, fontSize: head.size, fontWeight: 800, lineHeight: 1.08, letterSpacing: '-0.02em', ...move }}>
          {head.lines.map((l, k) => (
            <div key={k} style={{ whiteSpace: 'nowrap' }}>{words(l)}</div>
          ))}
        </div>
        <div style={{ position: 'absolute', left: 75, top: 200 + head.height + 34, display: 'flex', alignItems: 'center', gap: 30, ...rating }}>
          <span style={{ fontSize: 92, fontWeight: 800, color: ink, width: 150 }}>{index ? score.toFixed(1) : '?'}</span>
          <Stars value={index ? score : 0} size={70} color={gold} off={mix(page, ink, 0.16)} />
        </div>
        {rows.map(({ m, f, top, h }, k) => {
          if (k + 1 > index) return null;
          const now = k + 1 === index;
          const p = now ? easeOut(clamp01((s - wait(index)) / 0.36)) : 1;
          const who = m.extras?.[1] || 'Anonymous';
          return (
            <div key={k} data-scene={k + 1} style={{ position: 'absolute', left: 48, width: W - 96, top, height: h, borderRadius: 44, background: card, color: on, boxShadow: `0 12px 40px rgba(0,0,0,${dark ? 0.3 : 0.08})`, padding: '34px 46px', boxSizing: 'border-box', opacity: clamp01(p * 2), transform: `translateY(${(1 - p) * 130}px)` }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 26, height: 100 }}>
                <Avatar name={who} size={92} color={tones[k % tones.length]!} />
                <div style={{ minWidth: 0 }}>
                  <div style={{ fontSize: 40, fontWeight: 650, color: soft, marginBottom: 8, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{who}</div>
                  <Stars value={given[k]!} size={50} color={gold} off={mix(card, on, 0.15)} s={now ? s - wait(index) : 9} />
                </div>
              </div>
              <div style={{ marginTop: 26, fontSize: f.size, lineHeight: 1.24, fontWeight: 500 }}>
                {f.lines.map((l, q) => (
                  <div key={q} style={{ whiteSpace: 'nowrap' }}>
                    {l.map((w, i) => (
                      <span key={i} style={{ fontWeight: w.em ? 800 : undefined }}>
                        {w.text}
                        {i < l.length - 1 ? ' ' : ''}
                      </span>
                    ))}
                  </div>
                ))}
              </div>
            </div>
          );
        })}
      </div>
      <div style={{ position: 'absolute', left: 0, right: 0, top: 0, height: 170, background: `linear-gradient(${page} 70%, transparent)` }} />
      <StatusBar color={ink} time={clockText(clock(deck))} />
    </div>
  );
};
/** Stars are gold unless the reel's own accent is a warm colour that shows up better. */
const contrastGold = (accent: string, card: string) => (isDark(card) ? '#ffc93c' : readable('#f5a300', card, 1.8) === '#f5a300' ? '#f5a300' : accent);

/** A phone's settings, for things that don't have a switch. Each one flips as you watch. */
export const Switches: React.FC<Moment> = ({ deck, index, s, paper, ink, accent }) => {
  const dark = isDark(paper);
  const page = dark ? paper : mix(paper, ink, 0.06);
  const card = dark ? mix(paper, '#ffffff', 0.11) : '#ffffff';
  const on = readable(ink, card);
  const soft = mix(card, on, 0.55);
  const lit = readable(accent, card, 1.6) === accent ? accent : '#2fb457';
  const head = fit(deck.scenes[0]!.text, ui(800), { w: 930, h: 330, max: 112, min: 60, lead: 1.08 });
  const top0 = 330 + head.height + 56;
  let y = top0;
  const rows = deck.scenes.slice(1).map((m) => {
    const note = (m.extras?.[1] ?? '').trim();
    const f = wrapAt(m.text, ui(600), 72, 670, 1.16);
    const small = note ? wrapAt(note, ui(500), 48, 670, 1.25) : null;
    const top = y;
    const h = Math.max(190, f.height + (small ? small.height + 10 : 0) + 68);
    y += h + 20;
    return { m, f, small, top, h, bottom: top + h };
  });
  const up = follow([top0, ...rows.map((r) => r.bottom)], index, s, 1480);
  return (
    <div style={{ position: 'absolute', inset: 0, background: page, color: ink, fontFamily: ui().family }}>
      <div style={{ position: 'absolute', inset: 0, transform: `translateY(${-up}px)` }}>
        <div data-scene={0} style={{ position: 'absolute', left: 75, top: 330, fontSize: head.size, fontWeight: 800, lineHeight: 1.08, letterSpacing: '-0.02em', ...opening(index, s, 330, head.height, wide(head, 800)) }}>
          {head.lines.map((l, k) => (
            <div key={k} style={{ whiteSpace: 'nowrap' }}>{words(l)}</div>
          ))}
        </div>
        {rows.map(({ m, f, small, top, h }, k) => {
          if (k + 1 > index) return null;
          const now = k + 1 === index;
          const p = now ? easeOut(clamp01((s - wait(index)) / 0.32)) : 1;
          const end = switchedOn(m);
          // Every switch starts the other way round and flips once its name has been read.
          const flip = now ? easeInOut(clamp01((s - markAt(m, 0)) / 0.24)) : 1;
          const share = end ? flip : 1 - flip;
          return (
            <div key={k} data-scene={k + 1} style={{ position: 'absolute', left: 48, width: W - 96, top, height: h, borderRadius: 40, background: card, color: on, opacity: clamp01(p * 2), transform: `translateX(${(1 - p) * 160}px)`, display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '0 44px', boxSizing: 'border-box' }}>
              <div>
                <div style={{ fontSize: f.size, fontWeight: 600, lineHeight: 1.16 }}>
                  {f.lines.map((l, q) => (
                    <div key={q} style={{ whiteSpace: 'nowrap' }}>{words(l)}</div>
                  ))}
                </div>
                {small ? (
                  <div style={{ marginTop: 10, fontSize: small.size, lineHeight: 1.25, color: soft }}>
                    {small.lines.map((l, q) => (
                      <div key={q} style={{ whiteSpace: 'nowrap' }}>{words(l)}</div>
                    ))}
                  </div>
                ) : null}
              </div>
              <div style={{ position: 'relative', width: 186, height: 108, borderRadius: 108, flexShrink: 0, background: mix(mix(card, on, 0.2), lit, share), transform: `scale(${1 + 0.1 * Math.sin(Math.PI * flip)})` }}>
                <div style={{ position: 'absolute', top: 8, left: 8 + 78 * share, width: 92, height: 92, borderRadius: 92, background: '#ffffff', boxShadow: '0 6px 14px rgba(0,0,0,0.25)' }} />
              </div>
            </div>
          );
        })}
      </div>
      <div style={{ position: 'absolute', left: 0, right: 0, top: 0, height: 290, background: `linear-gradient(${page} 88%, transparent)` }} />
      <StatusBar color={ink} time={clockText(clock(deck))} />
      <div style={{ position: 'absolute', left: 48, top: 172, display: 'flex', alignItems: 'center', gap: 14, fontSize: 48, fontWeight: 600, color: readable(accent, page, 3) }}>
        <span style={{ fontSize: 76, fontWeight: 400 }}>‹</span>
        {deck.title || 'Settings'}
      </div>
    </div>
  );
};

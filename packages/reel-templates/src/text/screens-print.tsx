/** Screens that are designed objects: posters, big type, lyrics, magazines, notebooks, sticky
 * notes, receipts, countdowns, quizzes, this-or-that, old computers, departure boards. */
import React from 'react';
import { backOut, bounceOut, clamp01, easeInOut, easeOut, rng } from '../designed/motion';
import { contrast, face, fit, H, INNER, isDark, lettersAt, mix, plain, readable, REVEAL_AT, SAFE, shuffled, typing, ui, W, width100, words, wrapAt } from './kit';
import { BackdropView, Grain, Lines, Scribble, Typed, type Moment } from './parts';

const MID = (SAFE.top + SAFE.bottom) / 2;

/* ------------------------------------------------------------------------ poster cards */

export const Paper: React.FC<Moment> = ({ deck, scene, index, s, t, paper, ink, accent, font, motion }) => {
  const already = index === 0;
  const grow = already ? 1 : easeOut(clamp01(s / 0.5));
  const label = scene.label;
  const onAccent = readable(ink, accent);
  const small = ui(700);
  const Label: React.FC<{ color: string }> = ({ color }) =>
    label ? <div style={{ fontFamily: small.family, fontWeight: 700, fontSize: 42, color, letterSpacing: '0.01em', opacity: already ? 1 : clamp01(s / 0.25) }}>{label}</div> : null;
  const lines = (f: ReturnType<typeof fit>, on: string, color: string, align: 'left' | 'center') => (
    <Lines fitted={f} font={font} color={color} on={on} accent={accent} s={s - 0.05} motion={motion} align={align} already={already} />
  );
  const back = <BackdropView kind={deck.backdrop} paper={paper} ink={ink} accent={accent} t={t} />;
  const drift = 1 + 0.018 * clamp01(s / scene.seconds);

  if (scene.layout === 'split') {
    // Words up top, a band of colour that rises into frame, a sun sliding across it.
    const f = fit(scene.text, font, { w: INNER, h: 860, max: 176, min: 58 });
    return (
      <div style={{ position: 'absolute', inset: 0 }}>
        {back}
        <div style={{ position: 'absolute', left: 0, right: 0, bottom: 0, height: 620 * grow, background: accent, overflow: 'hidden' }}>
          <div style={{ position: 'absolute', left: 560 - 60 * t, top: 80, width: 760, height: 760, borderRadius: 760, background: mix(accent, isDark(accent) ? '#ffffff' : '#000000', 0.13) }} />
        </div>
        <div style={{ position: 'absolute', left: SAFE.left, top: 270 }}>
          <Label color={ink} />
        </div>
        <div style={{ position: 'absolute', left: SAFE.left, top: 360, height: 900, display: 'flex', alignItems: 'center', transform: `scale(${drift})`, transformOrigin: 'left center' }}>{lines(f, paper, ink, 'left')}</div>
      </div>
    );
  }
  if (scene.layout === 'ticket') {
    const f = fit(scene.text, font, { w: 780, h: 700, max: 150, min: 54 });
    const card = isDark(paper) ? mix(paper, '#ffffff', 0.94) : '#fffdf8';
    const cardInk = readable(isDark(ink) ? ink : paper, card);
    const p = already ? 1 : backOut(clamp01(s / 0.42));
    const notch = 'radial-gradient(circle 34px at 0 330px, transparent 33px, #000 34px) left / 51% 100% no-repeat, radial-gradient(circle 34px at 100% 330px, transparent 33px, #000 34px) right / 51% 100% no-repeat';
    return (
      <div style={{ position: 'absolute', inset: 0 }}>
        <BackdropView kind={deck.backdrop} paper={accent} ink={onAccent} accent={paper} t={t} />
        <div style={{ position: 'absolute', left: 80, top: 300, width: 920, height: 1180, filter: 'drop-shadow(0 34px 50px rgba(0,0,0,0.28))', transform: `translateY(${(1 - p) * 700}px) rotate(${-2.2 + (1 - p) * 9 + Math.sin(t * 1.2) * 0.5}deg)` }}>
          <div style={{ width: '100%', height: '100%', background: card, borderRadius: 44, WebkitMask: notch, mask: notch, position: 'relative' }}>
            <div style={{ position: 'absolute', left: 70, right: 70, top: 130 }}>
              <Label color={cardInk} />
            </div>
            <div style={{ position: 'absolute', left: 60, right: 60, top: 328, borderTop: `7px dashed ${mix(card, cardInk, 0.28)}` }} />
            <div style={{ position: 'absolute', left: 70, top: 370, height: 740, display: 'flex', alignItems: 'center' }}>{lines(f, card, cardInk, 'left')}</div>
          </div>
        </div>
      </div>
    );
  }
  if (scene.layout === 'quote') {
    const f = fit(scene.text, font, { w: INNER, h: 820, max: 160, min: 56 });
    const mark = readable(accent, paper, 1.6);
    return (
      <div style={{ position: 'absolute', inset: 0 }}>
        {back}
        <div style={{ position: 'absolute', left: SAFE.left - 16, top: 170, fontFamily: face('abril').family, fontSize: 620, lineHeight: 1, color: mark, transform: `scale(${already ? 1 : backOut(clamp01(s / 0.4))}) rotate(${Math.sin(t) * 1.2}deg)`, transformOrigin: 'left top' }}>“</div>
        <div style={{ position: 'absolute', left: SAFE.left, top: 520, height: 860, display: 'flex', flexDirection: 'column', justifyContent: 'center', gap: 46, transform: `scale(${drift})`, transformOrigin: 'left center' }}>
          {lines(f, paper, ink, 'left')}
          <Label color={ink} />
        </div>
      </div>
    );
  }
  if (scene.layout === 'spotlight') {
    // The words sit inside a huge circle of the accent colour that grows over the frame.
    const f = fit(scene.text, { ...font }, { w: 760, h: 720, max: 150, min: 54 });
    const r = 560 * (already ? 1 : backOut(clamp01(s / 0.45))) + 10 * Math.sin(t * 2);
    return (
      <div style={{ position: 'absolute', inset: 0 }}>
        {back}
        <div style={{ position: 'absolute', left: W / 2 - r, top: MID - r, width: r * 2, height: r * 2, borderRadius: r * 2, background: accent }} />
        <div style={{ position: 'absolute', left: 0, width: W, top: MID - 420, height: 840, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 30, transform: `scale(${drift})` }}>
          <Label color={onAccent} />
          <Lines fitted={f} font={font} color={onAccent} on={accent} accent={contrast(paper, accent) >= 3 ? paper : onAccent} s={s - 0.05} motion={motion} align="center" already={already} />
        </div>
      </div>
    );
  }
  // poster: centred, with rings pulsing up from the bottom edge
  const f = fit(scene.text, font, { w: INNER, h: 900, max: 184, min: 58 });
  return (
    <div style={{ position: 'absolute', inset: 0 }}>
      {back}
      <svg width={W} height={H} style={{ position: 'absolute', inset: 0 }}>
        {[0, 1, 2, 3].map((k) => {
          const r = 210 + k * 105 + ((t * 40) % 105);
          return <circle key={k} cx={W / 2} cy={H + 60} r={r * grow} fill="none" stroke={accent} strokeWidth={16} opacity={k === 3 ? 1 - ((t * 40) % 105) / 105 : 1} />;
        })}
        <circle cx={W / 2} cy={250 + Math.sin(t * 2) * 8} r={34 * grow} fill={accent} />
      </svg>
      <div style={{ position: 'absolute', top: 320, width: W, textAlign: 'center' }}>
        <Label color={ink} />
      </div>
      <div style={{ position: 'absolute', left: SAFE.left, width: INNER, top: 400, height: 960, display: 'flex', alignItems: 'center', justifyContent: 'center', transform: `scale(${drift})` }}>{lines(f, paper, ink, 'center')}</div>
    </div>
  );
};

/* ---------------------------------------------------------------------------- big type */

/** Groups words into 2 to 6 lines of similar length, then blows each line up to full width. */
function stack(text: string): { text: string; em: boolean }[][] {
  const list = words(text);
  const letters = list.reduce((n, w) => n + w.text.length + 1, 0);
  const rows = Math.max(1, Math.min(6, Math.round(Math.sqrt(letters / 2.2)), list.length));
  const target = letters / rows;
  const out: { text: string; em: boolean }[][] = [[]];
  let used = 0;
  list.forEach((w, i) => {
    const line = out[out.length - 1]!;
    const left = list.length - i;
    if (line.length && used + (w.text.length + 1) / 2 > target && out.length < 6 && left > 0) {
      out.push([w]);
      used = w.text.length + 1;
    } else {
      line.push(w);
      used += w.text.length + 1;
    }
  });
  return out;
}

export const Slam: React.FC<Moment> = ({ deck, scene, index, s, t, paper, ink, accent, font, motion }) => {
  // Each scene swaps the colours round, so every cut hits.
  const sets = [
    { bg: paper, fg: ink, em: accent },
    { bg: accent, fg: readable(contrast(ink, accent) >= contrast(paper, accent) ? ink : paper, accent), em: '' },
    { bg: ink, fg: readable(paper, ink), em: accent },
  ];
  const c = sets[index % 3]!;
  const em = c.em && contrast(c.em, c.bg) >= 3 ? c.em : c.fg;
  const rows = stack(scene.text);
  const box = { w: 940, h: 1230 };
  const sized = rows.map((r) => {
    const text = r.map((w) => w.text).join(' ');
    return Math.min(520, (box.w / Math.max(1, width100(text, font))) * 100);
  });
  const lead = font.caps ? 0.98 : 1.02;
  const tall = sized.reduce((n, z) => n + z * lead, 0);
  const k = Math.min(1, box.h / tall);
  let n = -1;
  const count = rows.reduce((q, r) => q + r.length, 0);
  const each = Math.min(0.17, (scene.seconds * 0.5) / Math.max(1, count));
  const kick = Math.floor(s / each) < count ? 1 + 0.03 * (1 - ((s / each) % 1)) : 1;
  return (
    <div style={{ position: 'absolute', inset: 0 }}>
      <BackdropView kind={deck.backdrop} paper={c.bg} ink={c.fg} accent={index % 3 === 1 ? paper : accent} t={t} />
      <div style={{ position: 'absolute', left: 0, width: W, top: 200, height: 1330, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', transform: `scale(${kick * (1 + 0.03 * clamp01(s / scene.seconds))}) rotate(${motion === 'loud' ? (index % 2 ? 3 : -3) : 0}deg)` }}>
        {rows.map((r, i) => (
          <div key={i} style={{ fontFamily: font.family, fontWeight: font.weight, textTransform: font.caps ? 'uppercase' : 'none', fontSize: sized[i]! * k, lineHeight: lead, whiteSpace: 'nowrap', color: c.fg }}>
            {r.map((w, q) => {
              n += 1;
              const p = index === 0 && n < 2 ? 1 : clamp01((s - n * each) / 0.16);
              const e = easeOut(p);
              return (
                <span key={q} style={{ display: 'inline-block', color: w.em ? em : undefined, opacity: p > 0 ? 1 : 0, transform: `scale(${1 + (motion === 'calm' ? 0.15 : 0.9) * (1 - e) ** 2})`, marginRight: q < r.length - 1 ? '0.24em' : 0 }}>
                  {w.text}
                </span>
              );
            })}
          </div>
        ))}
      </div>
    </div>
  );
};

/* ------------------------------------------------------------------------- lyric lines */

export const Lyrics: React.FC<Moment> = ({ deck, index, s, t, paper, ink, accent, font }) => {
  const size = Math.min(...deck.scenes.map((m) => fit(m.text, font, { w: 900, h: 480, max: 122, min: 62, lead: 1.14 }).size));
  let y = 0;
  const rows = deck.scenes.map((m) => {
    const f = wrapAt(m.text, font, size, 900, 1.14);
    const top = y;
    y += f.height + size * 0.75;
    return { f, top };
  });
  const at = (i: number) => rows[i]!.top + rows[i]!.f.height / 2;
  const move = index ? easeInOut(clamp01(s / 0.45)) : 1;
  const centre = (index ? at(index - 1) + (at(index) - at(index - 1)) * move : at(0)) - 800;
  return (
    <div style={{ position: 'absolute', inset: 0 }}>
      <BackdropView kind={deck.backdrop ?? 'glow'} paper={paper} ink={ink} accent={accent} t={t} />
      <div style={{ position: 'absolute', left: SAFE.left, top: 0, transform: `translateY(${-centre}px)`, fontFamily: font.family, fontWeight: font.weight, fontSize: size, textTransform: font.caps ? 'uppercase' : 'none', color: ink }}>
        {rows.map(({ f, top }, i) => {
          const away = Math.abs(i - index);
          const count = f.lines.reduce((q, l) => q + l.length, 0);
          const span = Math.min(deck.scenes[i]!.seconds * 0.72, count * 0.34);
          let n = -1;
          return (
            <div key={i} style={{ position: 'absolute', top, filter: away > 1 ? `blur(${Math.min(5, (away - 1) * 3)}px)` : undefined, opacity: away > 3 ? 0 : 1 }}>
              {f.lines.map((l, k) => (
                <div key={k} style={{ whiteSpace: 'nowrap', lineHeight: 1.14 }}>
                  {l.map((w, q) => {
                    n += 1;
                    const lit = i < index ? 0.42 : i > index ? 0 : clamp01((s + (i ? 0.12 : 0.4) - (n / count) * span) / 0.18);
                    const fade = i < index ? 0.42 : 0.3 + 0.7 * lit;
                    const now = i === index && lit > 0 && lit < 1;
                    return (
                      <span key={q} style={{ display: 'inline-block', marginRight: '0.26em', opacity: fade, color: w.em && contrast(accent, paper) >= 3 && lit > 0 ? accent : undefined, transform: now ? `translateY(${-10 * Math.sin(lit * Math.PI)}px)` : undefined }}>
                        {w.text}
                      </span>
                    );
                  })}
                </div>
              ))}
            </div>
          );
        })}
      </div>
    </div>
  );
};

/* ---------------------------------------------------------------------------- magazine */

export const Magazine: React.FC<Moment> = ({ deck, scene, index, s, t, paper, ink, accent, font, motion }) => {
  const head = deck.title || deck.name;
  const serif = deck.font === 'Inter' ? face('instrument-serif') : font;
  const mast = fit(head, { ...serif, caps: false }, { w: 930, h: 250, max: 300, min: 60, lead: 1 });
  const small = ui(600);
  const flip = index % 2 === 1;
  const bg = flip ? accent : paper;
  const fg = flip ? readable(contrast(ink, accent) >= contrast(paper, accent) ? ink : paper, accent) : ink;
  const f = fit(scene.text, serif, { w: 900, h: 760, max: 170, min: 62, lead: 1.04 });
  const draw = index ? easeInOut(clamp01(s / 0.5)) : 1;
  return (
    <div style={{ position: 'absolute', inset: 0, background: bg, color: fg, overflow: 'hidden' }}>
      <div style={{ position: 'absolute', left: 75, top: 190, width: 930, fontFamily: serif.family, fontWeight: serif.weight, fontSize: mast.size, lineHeight: 1, textAlign: 'center', letterSpacing: '-0.02em' }}>
        {mast.lines.map((l, k) => (
          <div key={k}>{l.map((w) => w.text).join(' ')}</div>
        ))}
      </div>
      <div style={{ position: 'absolute', left: 84, top: 215 + mast.height, width: 912 * draw, height: 5, background: fg }} />
      {scene.label ? <div style={{ position: 'absolute', left: 84, top: 245 + mast.height, fontFamily: small.family, fontWeight: 600, fontSize: 38 }}>{scene.label}</div> : null}
      <div style={{ position: 'absolute', left: 84, top: 330 + mast.height, bottom: H - SAFE.bottom, display: 'flex', alignItems: 'center', transform: `scale(${1 + 0.02 * clamp01(s / scene.seconds)})`, transformOrigin: 'left center' }}>
        <Lines fitted={f} font={serif} color={fg} on={bg} accent={flip ? fg : accent} s={s} motion={motion === 'loud' ? 'snappy' : 'calm'} lead={1.04} already={index === 0} spacing="-0.015em" />
      </div>
      <div style={{ position: 'absolute', left: 84, top: SAFE.bottom + 40, width: 912 * draw, height: 5, background: fg }} />
      <Grain t={t} amount={0.22} />
    </div>
  );
};

/* ---------------------------------------------------------------------------- notebook */

/** The page being written on, with the one before it turning away over the top, so there are always words to read. */
export const Marker: React.FC<Moment> = (m) => {
  const { deck, index, s, t, paper } = m;
  const page = isDark(paper) ? paper : mix(paper, '#ffffff', 0.35);
  const turn = index ? easeInOut(clamp01(s / 0.45)) : 1;
  const before = deck.scenes[index - 1];
  return (
    <div style={{ position: 'absolute', inset: 0, background: mix(page, '#000000', 0.12) }}>
      <NotebookPage {...m} />
      {before && turn < 1 ? (
        <div style={{ position: 'absolute', inset: 0, transform: `perspective(2600px) rotateY(${-turn * 100}deg)`, transformOrigin: 'left center', backfaceVisibility: 'hidden', boxShadow: '0 0 90px rgba(0,0,0,0.35)' }}>
          <NotebookPage {...m} scene={before} index={index - 1} s={before.seconds} />
        </div>
      ) : null}
      <Grain t={t} amount={0.2} />
    </div>
  );
};

const NotebookPage: React.FC<Moment> = ({ deck, scene, index, s, paper, ink, accent, font }) => {
  const page = isDark(paper) ? paper : mix(paper, '#ffffff', 0.35);
  const hand = ['Inter', 'Playfair', 'Playfair Italic'].includes(deck.font) ? face('caveat', 700) : font;
  const gap = 150;
  const pen = readable(ink, page);
  const f = fit(scene.text, hand, { w: 830, h: gap * 6.4, max: 168, min: 80, lead: 1 });
  const rows = f.lines.length;
  const first = Math.max(3, Math.round((9 - rows) / 2) + 2);
  const over = Math.min(1.5, scene.seconds * 0.5);
  const glow = mix(page, accent, 0.55);
  return (
    <div style={{ position: 'absolute', inset: 0, background: page }}>
        <div style={{ position: 'absolute', inset: 0, backgroundImage: `linear-gradient(transparent ${gap - 4}px, ${mix(page, '#5b8def', 0.42)} ${gap - 4}px)`, backgroundSize: `100% ${gap}px`, backgroundPosition: '0 40px' }} />
        <div style={{ position: 'absolute', left: 130, top: 0, bottom: 0, width: 4, background: mix(page, '#e8505b', 0.55) }} />
        {[320, 960, 1600].map((y) => (
          <div key={y} style={{ position: 'absolute', left: 38, top: y, width: 54, height: 54, borderRadius: 54, background: mix(page, '#000000', 0.32), boxShadow: 'inset 0 6px 10px rgba(0,0,0,0.35)' }} />
        ))}
        <div style={{ position: 'absolute', inset: 0, transform: 'rotate(-1.2deg)' }}>
          {f.lines.map((l, i) => {
            const y = 40 + first * gap + i * gap;
            const p = index === 0 ? 1 : clamp01((s - 0.15 - (i / rows) * over) / (over / rows + 0.05));
            let x = 0;
            return (
              <div key={i} style={{ position: 'absolute', left: 168, top: y - f.size * 1.02, height: f.size * 1.3, lineHeight: `${f.size * 1.3}px`, whiteSpace: 'nowrap', fontFamily: hand.family, fontWeight: hand.weight, fontSize: f.size, color: pen, clipPath: p >= 1 ? undefined : `inset(-20% ${100 - p * 100}% -20% -5%)`, textTransform: hand.caps ? 'uppercase' : 'none' }}>
                {l.map((w, q) => {
                  const ww = (width100(w.text, hand) * f.size) / 100;
                  const at = x;
                  x += ww + f.size * 0.25;
                  const sweep = easeInOut(clamp01((s - (index ? over + 0.2 : 0.35)) / 0.4));
                  return (
                    <React.Fragment key={q}>
                      {w.em ? <span style={{ position: 'absolute', left: at - 12, top: f.size * 0.32, width: (ww + 24 + (l[q + 1]?.em ? f.size * 0.25 : 0)) * sweep, height: f.size * 0.76, background: glow, borderRadius: '18px 8px 22px 6px', transform: 'rotate(-1deg)', opacity: 0.9 }} /> : null}
                      <span style={{ position: 'absolute', left: at }}>{w.text}</span>
                    </React.Fragment>
                  );
                })}
              </div>
            );
          })}
          <div style={{ position: 'absolute', left: 170, top: 40 + (first + rows - 1) * gap + f.size * 0.4 }}>
            <Scribble w={Math.min(760, (width100(f.lines[rows - 1]!.map((w) => w.text).join(' '), hand) * f.size) / 100)} color={readable(accent, page, 1.8)} thick={12} seed={index} p={clamp01((s - (index ? over + 0.35 : 0.5)) / 0.45)} />
          </div>
        </div>
    </div>
  );
};

/* ------------------------------------------------------------------------ sticky notes */

export const Sticky: React.FC<Moment> = ({ deck, index, s, t, paper, ink, accent, font }) => {
  const hand = ['Inter', 'Playfair', 'Playfair Italic'].includes(deck.font) ? face('permanent-marker') : font;
  const tones = [mix(accent, '#ffffff', 0.45), '#ffe45c', mix(accent, '#ffffff', 0.72), '#ffb3c7', '#b7f0c1'];
  return (
    <div style={{ position: 'absolute', inset: 0 }}>
      <BackdropView kind={deck.backdrop} paper={paper} ink={ink} accent={accent} t={t} />
      {deck.scenes.map((m, i) => {
        if (i > index) return null;
        const r = rng(`note${i}`);
        const p = i === index && index > 0 ? clamp01(s / 0.26) : 1;
        const lift = 1 + 0.55 * (1 - easeOut(p));
        const tone = tones[i % tones.length]!;
        const f = fit(m.text, hand, { w: 660, h: 600, max: 138, min: 52, lead: 1.14 });
        const rest = (r() - 0.5) * 11;
        const older = index - i;
        // Older notes peek out around the new one, like a real pile.
        const push = older ? easeOut(clamp01(older > 1 ? 1 : s / 0.3)) : 0;
        const dx = (r() - 0.5) * 60 + push * (i % 2 ? 120 : -120);
        const dy = (r() - 0.5) * 50 + push * (i % 3 === 0 ? -190 : i % 3 === 1 ? 180 : -60);
        const flutter = older ? 0 : Math.sin(t * 2.2) * 0.7;
        return (
          <div key={i} data-scene={i} style={{ position: 'absolute', left: W / 2 - 400 + dx, top: MID - 400 + dy, width: 800, height: 800, transform: `scale(${lift}) rotate(${rest + flutter + (1 - p) * 16}deg)`, transformOrigin: '50% 0', opacity: clamp01(p * 4) }}>
            <div style={{ position: 'absolute', inset: 0, background: `linear-gradient(175deg, ${mix(tone, '#000000', 0.07)} 0, ${tone} 16%, ${mix(tone, '#ffffff', 0.16)})`, boxShadow: `0 ${26 + 40 * (1 - p)}px ${46 + 60 * (1 - p)}px rgba(0,0,0,0.3)`, borderBottomRightRadius: '60px 14px' }} />
            <div style={{ position: 'absolute', inset: 0, display: 'flex', alignItems: 'center', justifyContent: 'center', textAlign: 'center', fontFamily: hand.family, fontWeight: hand.weight, fontSize: f.size, lineHeight: 1.14, color: readable('#1d1a16', tone), opacity: 1 - push, textTransform: hand.caps ? 'uppercase' : 'none' }}>
              <div>
                {f.lines.map((l, k) => (
                  <div key={k} style={{ whiteSpace: 'nowrap' }}>
                    {l.map((w, q) => (
                      <span key={q} style={{ textDecoration: w.em ? 'underline' : undefined, textDecorationThickness: 8, textUnderlineOffset: 10 }}>
                        {w.text}
                        {q < l.length - 1 ? ' ' : ''}
                      </span>
                    ))}
                  </div>
                ))}
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
};

/* ---------------------------------------------------------------------- countdown list */

export const Ranking: React.FC<Moment> = ({ deck, index, s, t, paper, ink, accent, font }) => {
  const title = fit(deck.scenes[0]!.text, font, { w: INNER, h: 300, max: 122, min: 56, lead: 1.06 });
  const last = deck.scenes.length - 1;
  const closing = last > 1 && deck.scenes[last]!.kind === 'cta';
  const rows = deck.scenes.slice(1, closing ? last : undefined);
  const count = rows.length;
  const top = 250 + title.height + 60;
  const room = SAFE.bottom - top - (closing ? 140 : 0);
  // A verdict that says something goes under the name, big enough to read, not beside it.
  const under = rows.some((m) => (m.extras?.[0] ?? '').length > 14);
  const h = Math.min(under ? 300 : 236, room / Math.max(1, count));
  const num = face('archivo-black');
  return (
    <div style={{ position: 'absolute', inset: 0 }}>
      <BackdropView kind={deck.backdrop} paper={paper} ink={ink} accent={accent} t={t} />
      <div style={{ position: 'absolute', left: SAFE.left, top: 250 }}>
        <Lines fitted={title} font={font} color={ink} on={paper} accent={accent} s={s} motion="snappy" already lead={1.06} />
      </div>
      {rows.map((m, i) => {
        const place = count - i; // last place first
        const y = top + (place - 1) * h;
        const mine = i + 1;
        const open = index > mine ? 1 : index === mine ? clamp01(s / 0.35) : 0;
        const now = index === mine;
        const winner = place === 1;
        const fill = winner ? accent : mix(paper, ink, now ? 0.16 : 0.07);
        const on = readable(ink, fill);
        const aside = m.extras?.[0];
        const below = under && aside ? fit(aside, ui(600), { w: 720, h: (h - 18) * 0.42, max: 60, min: 26, lead: 1.1 }) : null;
        const f = fit(m.text, ui(800), { w: aside && !below ? 480 : 730, h: below ? (h - 18) * 0.46 : h - 28, max: 82, min: 16, lead: 1.08 });
        const punch = now ? 1 + 0.05 * (1 - easeOut(clamp01(s / 0.4))) : 1;
        return (
          <div key={i} data-scene={mine} style={{ position: 'absolute', left: SAFE.left - 10, top: y, width: INNER + 20, height: h - 18, transform: `scale(${punch})` }}>
            <div style={{ position: 'absolute', inset: 0, borderRadius: 34, background: open ? fill : mix(paper, ink, 0.05), clipPath: open ? `inset(0 ${(1 - easeOut(open)) * 100}% 0 0 round 34px)` : undefined }} />
            <div style={{ position: 'absolute', left: 34, top: 0, bottom: 0, display: 'flex', alignItems: 'center', fontFamily: num.family, fontSize: Math.min(92, h * 0.52), color: open ? on : mix(paper, ink, 0.4), width: 120 }}>{place}</div>
            {open ? (
              <div style={{ position: 'absolute', left: 160, right: 36, top: 0, bottom: 0, display: 'flex', alignItems: 'center', justifyContent: 'space-between', color: on, fontFamily: ui().family, opacity: clamp01(open * 2 - 0.5), transform: `translateX(${(1 - easeOut(open)) * -50}px)` }}>
                <div style={{ fontWeight: 800, fontSize: f.size, lineHeight: 1.08 }}>
                  {f.lines.map((l, k) => (
                    <div key={k} style={{ whiteSpace: 'nowrap' }}>{l.map((w) => w.text).join(' ')}</div>
                  ))}
                  {below?.lines.map((l, k) => (
                    <div key={`b${k}`} style={{ whiteSpace: 'nowrap', fontWeight: 600, fontSize: below.size, lineHeight: 1.1, opacity: 0.9 }}>{l.map((w) => w.text).join(' ')}</div>
                  ))}
                </div>
                {aside && !below ? <div style={{ fontWeight: 600, fontSize: fit(aside, ui(600), { w: 236, h: h - 40, max: 54, min: 26 }).size, maxWidth: 236, textAlign: 'right', lineHeight: 1.12, opacity: 0.85 }}>{aside}</div> : null}
              </div>
            ) : null}
          </div>
        );
      })}
      {closing && index === last ? (
        <div style={{ position: 'absolute', left: SAFE.left, width: INNER, top: SAFE.bottom - 120, fontFamily: ui().family, fontWeight: 700, fontSize: fit(deck.scenes[last]!.text, ui(700), { w: INNER, h: 110, max: 58, min: 32 }).size, color: ink, opacity: clamp01(s / 0.3), transform: `translateY(${(1 - easeOut(clamp01(s / 0.3))) * 30}px)` }}>{plain(deck.scenes[last]!.text)}</div>
      ) : null}
    </div>
  );
};

/* ----------------------------------------------------------------------------- receipt */

export const Receipt: React.FC<Moment> = ({ deck, scene, index, s, t, paper, ink, accent }) => {
  const mono = face('space-mono-bold', 700);
  const thin = face('space-mono', 400);
  const white = '#fbfaf5';
  const dark = '#1b1a18';
  const width = 990;
  const inner = width - 110;
  const last = deck.scenes.length - 1;
  const head = fit(deck.title || 'Receipt', mono, { w: inner, h: 170, max: 140, min: 44, lead: 1.05 });
  const sub = wrapAt(deck.scenes[0]!.text, thin, 62, inner, 1.25);
  let y = 70 + head.height + 26 + sub.height + 46;
  const headBottom = y;
  const rows = deck.scenes.slice(1).map((m, k) => {
    const total = k + 1 === last;
    const price = m.extras?.[0] ?? '';
    const size = total ? 92 : 70;
    const pf = fit(price || ' ', mono, { w: 300, h: 160, max: size, min: 30 });
    const f = wrapAt(m.text, total ? mono : thin, size, inner - (price ? 330 : 0), 1.2);
    if (total) y += 34;
    const top = y;
    y += Math.max(f.height, pf.height) + (total ? 30 : 26);
    return { f, pf, top, total, bottom: y };
  });
  const bottoms = [headBottom, ...rows.map((r) => r.bottom)];
  const end = y + 190; // barcode
  const wanted = index === last && index > 0 ? end : bottoms[index]!;
  const before = index ? bottoms[index - 1]! : wanted;
  // Printer steps: the paper jerks out a line at a time.
  const raw = index ? clamp01(s / Math.min(0.8, scene.seconds * 0.4)) : 1;
  const steps = Math.min(1, Math.ceil(raw * 7) / 7);
  const out = before + (wanted - before) * steps;
  const slot = Math.min(SAFE.bottom - 40, 250 + Math.max(out, 760));
  const bars = rng(deck.name);
  return (
    <div style={{ position: 'absolute', inset: 0 }}>
      <BackdropView kind={deck.backdrop} paper={paper} ink={ink} accent={accent} t={t} />
      <div style={{ position: 'absolute', left: W / 2 - width / 2, top: 0, width, height: slot, overflow: 'hidden' }}>
        <div style={{ position: 'absolute', left: 0, top: slot - out, width, height: end, background: white, color: dark, filter: 'drop-shadow(0 20px 30px rgba(0,0,0,0.25))', clipPath: `polygon(${Array.from({ length: 42 }, (_, i) => `${(i / 41) * 100}% ${i % 2 ? 0 : 16}px`).join(',')}, 100% 100%, 0 100%)` }}>
          <div style={{ position: 'absolute', left: 60, top: 70, width: inner, textAlign: 'center' }}>
            <div style={{ fontFamily: mono.family, fontWeight: 700, fontSize: head.size, lineHeight: 1.05 }}>
              {head.lines.map((l, k) => (
                <div key={k}>{l.map((w) => w.text).join(' ')}</div>
              ))}
            </div>
            <div style={{ marginTop: 26, fontFamily: thin.family, fontSize: sub.size, lineHeight: 1.25 }}>
              {sub.lines.map((l, k) => (
                <div key={k}>{l.map((w) => w.text).join(' ')}</div>
              ))}
            </div>
          </div>
          {rows.map(({ f, pf, top, total }, i) => (
            <div key={i} data-scene={i + 1} style={{ position: 'absolute', left: 60, width: inner, top, display: 'flex', justifyContent: 'space-between', fontFamily: (total ? mono : thin).family, fontWeight: total ? 700 : 400, fontSize: f.size, lineHeight: 1.2 }}>
              {total ? <div style={{ position: 'absolute', left: 0, right: 0, top: -24, borderTop: `5px dashed ${dark}` }} /> : null}
              <div>
                {f.lines.map((l, k) => (
                  <div key={k} style={{ whiteSpace: 'nowrap' }}>{l.map((w) => w.text).join(' ')}</div>
                ))}
              </div>
              <div style={{ fontFamily: mono.family, fontWeight: 700, fontSize: pf.size, textAlign: 'right' }}>
                {pf.lines.map((l, k) => (
                  <div key={k} style={{ whiteSpace: 'nowrap' }}>{l.map((w) => w.text).join(' ')}</div>
                ))}
              </div>
            </div>
          ))}
          <svg width={inner} height={120} style={{ position: 'absolute', left: 60, top: y + 30 }}>
            {Array.from({ length: 62 }, (_, i) => (
              <rect key={i} x={(i / 62) * inner} y={0} width={3 + bars() * 7} height={120} fill={dark} />
            ))}
          </svg>
        </div>
      </div>
      <div style={{ position: 'absolute', left: W / 2 - width / 2 - 60, top: slot - 14, width: width + 120, height: 74, borderRadius: 37, background: mix(ink, '#000000', 0.55), boxShadow: '0 24px 50px rgba(0,0,0,0.35)' }}>
        <div style={{ position: 'absolute', left: 40, right: 40, top: 12, height: 12, borderRadius: 6, background: '#000' }} />
        <div style={{ position: 'absolute', right: 44, top: 38, width: 18, height: 18, borderRadius: 18, background: steps < 1 ? accent : '#38c172' }} />
      </div>
    </div>
  );
};

/* -------------------------------------------------------------------------------- quiz */

const Say: React.FC<Moment & { box?: { top: number; h: number } }> = ({ scene, index, s, paper, ink, accent, font, motion, box }) => {
  const b = box ?? { top: 360, h: 980 };
  const f = fit(scene.text, font, { w: INNER, h: b.h, max: 176, min: 58 });
  return (
    <div style={{ position: 'absolute', left: SAFE.left, top: b.top, height: b.h, display: 'flex', alignItems: 'center' }}>
      <Lines fitted={f} font={font} color={ink} on={paper} accent={accent} s={s} motion={motion} already={index === 0} />
    </div>
  );
};

export const Quiz: React.FC<Moment> = (m) => {
  const { deck, scene, index, s, t, paper, ink, accent, font, motion } = m;
  const answers = shuffled(scene);
  const back = <BackdropView kind={deck.backdrop} paper={paper} ink={ink} accent={accent} t={t} />;
  if (answers.length < 2)
    return (
      <div style={{ position: 'absolute', inset: 0 }}>
        {back}
        <Say {...m} />
      </div>
    );
  const f = fit(scene.text, font, { w: INNER, h: 420, max: 124, min: 54, lead: 1.08 });
  const reveal = scene.seconds * REVEAL_AT;
  const shown = s >= reveal;
  const left = clamp01(1 - s / reveal);
  const top = 850;
  const h = Math.min(200, (SAFE.bottom - top) / answers.length - 22);
  const good = '#1f9d57';
  return (
    <div style={{ position: 'absolute', inset: 0 }}>
      {back}
      <div style={{ position: 'absolute', left: SAFE.left, top: 250, height: 470, display: 'flex', alignItems: 'center' }}>
        <Lines fitted={f} font={font} color={ink} on={paper} accent={accent} s={s} motion={motion} already={index === 0} lead={1.08} over={0.5} />
      </div>
      <div style={{ position: 'absolute', left: SAFE.left, top: 768, width: INNER, height: 20, borderRadius: 20, background: mix(paper, ink, 0.14) }}>
        <div style={{ width: `${left * 100}%`, height: '100%', borderRadius: 20, background: readable(accent, paper, 1.5), transform: left < 0.3 && left > 0 ? `scaleY(${1 + 0.5 * Math.abs(Math.sin(s * 14))})` : undefined }} />
      </div>
      {answers.map((a, i) => {
        const p = index === 0 ? 1 : backOut(clamp01((s - 0.2 - i * 0.09) / 0.32));
        const win = shown && a.right;
        const base = mix(paper, ink, 0.09);
        const fill = win ? good : base;
        const on = win ? '#ffffff' : readable(ink, base);
        const fa = fit(a.text, ui(750), { w: 660, h: h - 30, max: 66, min: 34, lead: 1.08 });
        const pop = win ? 1 + 0.06 * Math.sin(clamp01((s - reveal) / 0.35) * Math.PI) : 1;
        return (
          <div key={i} style={{ position: 'absolute', left: SAFE.left, width: INNER, top: top + i * (h + 22), height: h, borderRadius: 42, background: fill, color: on, opacity: shown && !a.right ? 0.4 : clamp01(p * 2), transform: `translateX(${(1 - p) * 160}px) scale(${pop})`, display: 'flex', alignItems: 'center', gap: 36, padding: '0 40px', boxSizing: 'border-box', fontFamily: ui().family }}>
            <div style={{ width: 88, height: 88, borderRadius: 88, flexShrink: 0, background: win ? '#ffffff' : accent, color: win ? good : readable('#ffffff', accent, 3), display: 'flex', alignItems: 'center', justifyContent: 'center', fontWeight: 800, fontSize: 50 }}>{win ? '✓' : 'ABCD'[i]}</div>
            <div style={{ fontWeight: 750, fontSize: fa.size, lineHeight: 1.08 }}>
              {fa.lines.map((l, k) => (
                <div key={k} style={{ whiteSpace: 'nowrap' }}>{l.map((w) => w.text).join(' ')}</div>
              ))}
            </div>
          </div>
        );
      })}
    </div>
  );
};

/* ------------------------------------------------------------------------ this or that */

export const Versus: React.FC<Moment> = (m) => {
  const { scene, index, s, t, paper, ink, accent, font, deck } = m;
  const [a, b] = scene.extras ?? [];
  if (!a || !b)
    return (
      <div style={{ position: 'absolute', inset: 0 }}>
        <BackdropView kind={deck.backdrop} paper={paper} ink={ink} accent={accent} t={t} />
        <Say {...m} />
      </div>
    );
  const p = index === 0 ? 1 : backOut(clamp01(s / 0.36));
  const q = index === 0 ? 1 : backOut(clamp01((s - 0.08) / 0.36));
  const other = contrast(paper, accent) >= 1.25 ? paper : mix(paper, ink, 0.85);
  const onAccent = readable(contrast(ink, accent) > contrast(paper, accent) ? ink : paper, accent);
  // The colours swap sides every round, so a new choice looks new at a glance.
  const flip = index % 2 === 1;
  const topColour = flip ? other : accent;
  const lowColour = flip ? accent : other;
  const inkA = flip ? readable(ink, other) : onAccent;
  const inkB = flip ? onAccent : readable(ink, other);
  const left = 1 - clamp01((s - 0.5) / Math.max(0.5, scene.seconds - 0.7));
  const cap = fit(scene.text, ui(750), { w: 860, h: 170, max: 74, min: 38, lead: 1.14 });
  const side = (text: string, color: string, on: string, top: number, h: number, k: number) => {
    const f = fit(text, font, { w: 900, h, max: 230, min: 60, lead: 1.02 });
    return (
      <div style={{ position: 'absolute', left: 90, width: 900, top, height: h, display: 'flex', alignItems: 'center', justifyContent: 'center', transform: `scale(${1 + 0.02 * Math.sin(t * 3 + k * Math.PI)})` }}>
        <Lines fitted={f} font={font} color={color} on={on} accent={color} s={s} motion="snappy" align="center" already lead={1.02} />
      </div>
    );
  };
  const sway = Math.sin(t * 1.4) * 12;
  const y1 = 960 + sway;
  const y2 = 780 - sway;
  return (
    <div style={{ position: 'absolute', inset: 0, overflow: 'hidden' }}>
      <div style={{ position: 'absolute', inset: 0, background: topColour, clipPath: `polygon(0 0, 100% 0, 100% ${y2 + 12}px, 0 ${y1 + 12}px)`, transform: `translateY(${(1 - p) * -1000}px)` }}>
        {side(a, inkA, topColour, 330, 400, 0)}
        <Grain t={t} />
      </div>
      <div style={{ position: 'absolute', inset: 0, background: lowColour, clipPath: `polygon(0 ${y1}px, 100% ${y2}px, 100% 100%, 0 100%)`, transform: `translateY(${(1 - q) * 1200}px)` }}>
        {side(b, inkB, lowColour, 1040, 400, 1)}
        <Grain t={t} />
      </div>
      <div style={{ position: 'absolute', left: W / 2 - 92, top: 870 - 92, width: 184, height: 184, borderRadius: 184, background: '#111', color: '#fff', display: 'flex', alignItems: 'center', justifyContent: 'center', fontFamily: face('archivo-black').family, fontSize: 78, boxSizing: 'border-box', transform: `scale(${index === 0 ? 1 : bounceOut(clamp01((s - 0.28) / 0.45))}) rotate(-8deg)` }}>
        or
        {/* Time left to pick, running round the badge. */}
        <svg width={220} height={220} viewBox="0 0 220 220" style={{ position: 'absolute', left: -18, top: -18, transform: 'rotate(-82deg)' }}>
          <circle cx={110} cy={110} r={98} fill="none" stroke="#111" strokeWidth={18} />
          <circle cx={110} cy={110} r={98} fill="none" stroke="#fff" strokeWidth={12} strokeLinecap="round" pathLength={1} strokeDasharray="1 1" strokeDashoffset={1 - left} opacity={left > 0.01 ? 1 : 0} />
        </svg>
      </div>
      <div style={{ position: 'absolute', left: 0, width: W, top: 190, display: 'flex', justifyContent: 'center' }}>
        <div style={{ color: inkA, fontFamily: ui().family, fontWeight: 750, fontSize: cap.size, lineHeight: 1.14, textAlign: 'center' }}>
          {cap.lines.map((l, k) => (
            <div key={k}>{l.map((w) => w.text).join(' ')}</div>
          ))}
        </div>
      </div>
    </div>
  );
};

/* ------------------------------------------------------------------------ old computer */

export const Terminal: React.FC<Moment> = ({ deck, index, s, t, paper, ink, accent }) => {
  const screen = isDark(paper) ? paper : '#0b1210';
  const lit = contrast(accent, screen) >= 4 ? accent : readable(ink, screen);
  const mono = face('vt323');
  const size = 132;
  let y = 300;
  const rows = deck.scenes.map((m) => {
    const f = wrapAt(`> ${m.text}`, mono, size, 900, 0.98);
    const top = y;
    y += f.height + 44;
    return { m, f, top, bottom: y };
  });
  const need = Math.max(0, rows[index]!.bottom - SAFE.bottom);
  const was = index ? Math.max(0, rows[index - 1]!.bottom - SAFE.bottom) : need;
  const up = was + (need - was) * (Math.ceil(clamp01(s / 0.2) * 3) / 3);
  const flick = 0.96 + 0.04 * rng(Math.floor(t * 24))();
  return (
    <div style={{ position: 'absolute', inset: 0, background: '#000' }}>
      <div style={{ position: 'absolute', inset: 0, background: `radial-gradient(ellipse at 50% 45%, ${mix(screen, lit, 0.14)}, ${screen} 75%)`, opacity: flick }} />
      <div style={{ position: 'absolute', inset: 0, transform: `translateY(${-up}px)`, color: lit, fontFamily: mono.family, textShadow: `0 0 18px ${mix(lit, screen, 0.35)}` }}>
        {rows.map(({ m, f, top }, i) => {
          if (i > index) return null;
          const full = plain(m.text).length + 2;
          const p = i < index || index === 0 ? 1 : s / typing(m.text, m.seconds);
          const letters = i < index || index === 0 ? 9999 : Math.round(full * clamp01(p));
          return (
            <div key={i} data-scene={i} style={{ position: 'absolute', left: 90, top, fontSize: f.size, opacity: i < index ? 0.62 : 1 }}>
              <Typed fitted={f} letters={letters} lead={0.98} caret={i === index && (p < 1 || Math.floor(s * 2.5) % 2 === 0) ? lit : undefined} em={{ background: lit, color: screen, textShadow: 'none' }} />
            </div>
          );
        })}
      </div>
      <div style={{ position: 'absolute', left: 0, right: 0, top: 0, height: 230, background: `linear-gradient(${screen} 60%, transparent)` }} />
      <div style={{ position: 'absolute', inset: 0, backgroundImage: 'repeating-linear-gradient(rgba(0,0,0,0.28) 0 3px, transparent 3px 7px)' }} />
      <div style={{ position: 'absolute', left: 0, right: 0, top: ((t * 420) % 2400) - 300, height: 260, background: `linear-gradient(transparent, ${lit}18, transparent)` }} />
      <div style={{ position: 'absolute', inset: 0, boxShadow: 'inset 0 0 260px rgba(0,0,0,0.75)', borderRadius: 90 }} />
    </div>
  );
};

/* --------------------------------------------------------------------- departure board */

const DRUM = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789';
export const Flap: React.FC<Moment> = ({ deck, scene, index, s, t, paper, ink, accent }) => {
  const board = isDark(paper) ? paper : '#17181b';
  const tile = mix(board, '#ffffff', 0.09);
  const letter = readable(isDark(ink) ? '#fff4d6' : ink, tile);
  const hot = contrast(accent, tile) >= 3.2 ? accent : letter;
  const font = face('barlow-condensed', 800);
  // A word longer than the board is split over two rows rather than cut off.
  const list = words(scene.text).flatMap((w) => {
    const text = w.text.toUpperCase();
    if (text.length <= 16) return [{ em: w.em, text }];
    return Array.from({ length: Math.ceil(text.length / 15) }, (_, k) => {
      const part = text.slice(k * 15, k * 15 + 15);
      return { em: w.em, text: (k + 1) * 15 < text.length ? `${part}-` : part };
    });
  });
  const longest = Math.max(...list.map((w) => w.text.length), 1);
  const flow = (width: number) => {
    const out: { text: string; em: boolean }[][] = [];
    let used = 99;
    list.forEach((w) => {
      if (used + 1 + w.text.length > width) {
        out.push([w]);
        used = w.text.length;
      } else {
        out[out.length - 1]!.push(w);
        used += 1 + w.text.length;
      }
    });
    return out;
  };
  // Big letters for short lines; a wider board when there is more to say.
  let cols = Math.max(9, Math.min(16, longest));
  while (cols < 16 && flow(cols).length > 6) cols += 1;
  const lines = flow(cols);
  const cw = (W - 100) / cols;
  const ch = Math.min(cw * 1.6, 1240 / Math.max(7, lines.length));
  const rows = Math.max(lines.length, Math.min(9, Math.max(lines.length + 2, Math.floor(1300 / ch))));
  const lead = Math.floor((rows - lines.length) / 2);
  const top = 215 + (1320 - rows * ch) / 2;
  const prior = index ? words(deck.scenes[index - 1]!.text).map((w) => w.text.toUpperCase()).join(' ') : '';
  const cells: React.ReactNode[] = [];
  for (let r = 0; r < rows; r++) {
    const line = lines[r - lead] ?? [];
    const text: { c: string; em: boolean }[] = [];
    line.forEach((w, k) => {
      if (k) text.push({ c: ' ', em: false });
      w.text.split('').forEach((c) => text.push({ c, em: w.em }));
    });
    for (let c = 0; c < cols; c++) {
      const want = text[c]?.c ?? ' ';
      const seed = rng(`${index}-${r}-${c}`);
      const settle = index === 0 ? 0 : 0.12 + c * 0.03 + (r - lead) * 0.05 + seed() * 0.25;
      const turning = s < settle && (want !== ' ' || (prior.length > 0 && seed() > 0.55));
      const tick = Math.floor(s * 22) + Math.floor(seed() * 30);
      const show = turning ? DRUM[tick % DRUM.length]! : want;
      const half = turning ? (s * 22) % 1 : 1;
      cells.push(
        <div key={`${r}-${c}`} style={{ position: 'absolute', left: 50 + c * cw, top: top + r * ch, width: cw - 6, height: ch - 8, borderRadius: 10, background: `linear-gradient(${mix(tile, '#ffffff', 0.05)} 49.5%, #000 49.5%, #000 50.8%, ${tile} 50.8%)`, color: text[c]?.em && !turning ? hot : letter, fontFamily: font.family, fontWeight: 800, fontSize: ch * 0.78, lineHeight: `${ch - 8}px`, textAlign: 'center', overflow: 'hidden' }}>
          <span style={{ display: 'inline-block', transform: half < 1 ? `scaleY(${0.35 + 0.65 * half})` : undefined }}>{show}</span>
          <div style={{ position: 'absolute', left: 0, right: 0, top: '49.5%', height: 4, background: 'rgba(0,0,0,0.75)' }} />
        </div>,
      );
    }
  }
  return (
    <div style={{ position: 'absolute', inset: 0, background: mix(board, '#000000', 0.35) }}>
      {cells}
      <Grain t={t} amount={0.14} />
    </div>
  );
};

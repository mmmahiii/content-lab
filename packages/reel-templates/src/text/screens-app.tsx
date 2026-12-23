/** Screens that borrow something people already read all day: notes, chats, alerts, searches,
 * comments, posts. Drawn generically, with no real brand's marks. */
import React from 'react';
import { backOut, clamp01, easeInOut, easeOut } from '../designed/motion';
import { clock, clockText, fit, H, isDark, lettersAt, markAt, mix, plain, reactAt, readable, rethink, SAFE, sendAt, speakers, typing, ui, W, width100, wrapAt } from './kit';
import { Avatar, BackdropView, follow, Keyboard, Lines, pressing, StatusBar, Typed, type Moment } from './parts';

export const Notes: React.FC<Moment> = ({ deck, index, s, paper, ink, accent, font }) => {
  const dark = isDark(paper);
  const soft = mix(paper, ink, 0.55);
  const tint = readable(accent, paper, 3);
  const body = ui(500);
  const title = deck.font === 'Inter' ? ui(800) : font;
  const width = 1080 - 150;
  let y = 420;
  const listed = deck.scenes.some((m) => m.act === 'tick');
  const indent = (i: number) => (listed && i ? 92 : 0);
  const blocks = deck.scenes.map((scene, i) => {
    const f = i === 0 ? fit(scene.text, title, { w: width, h: 330, max: 104, min: 60, lead: 1.16 }) : wrapAt(scene.text, body, 66, width - indent(i), 1.3);
    const lead = i === 0 ? 1.16 : 1.3;
    const top = y;
    y += f.height + (i === 0 ? 46 : 36);
    return { f, top, lead, bottom: top + f.height };
  });
  const up = follow(blocks.map((b) => b.bottom), index, s, 1420);
  return (
    <div style={{ position: 'absolute', inset: 0, background: paper }}>
      <div style={{ position: 'absolute', inset: 0, transform: `translateY(${-up}px)` }}>
        <div style={{ position: 'absolute', left: 75, top: 340, color: soft, fontFamily: ui().family, fontSize: 36, fontWeight: 500, width, textAlign: 'center' }}>Today at {clockText(clock(deck, true))}</div>
        {blocks.map((b, i) => {
          if (i > index) return null;
          const scene = deck.scenes[i]!;
          const letters = i < index || i === 0 ? 9999 : lettersAt(scene.text, s / typing(scene.text, scene.seconds));
          const marked = scene.act ? (i < index ? 1 : easeInOut(clamp01((s - markAt(scene, i)) / 0.32))) : 0;
          const struck = scene.act === 'strike' ? marked : 0;
          const blink = i === index && (letters < plain(scene.text).length || Math.floor(s * 2.2) % 2 === 0);
          return (
            <div key={i} data-scene={i} style={{ position: 'absolute', left: 75 + indent(i), top: b.top, opacity: 1 - 0.45 * (struck || (i < index ? marked : 0)), fontFamily: (i ? body : title).family, fontWeight: (i ? body : title).weight, textTransform: !i && title.caps ? 'uppercase' : undefined, fontSize: b.f.size, color: ink }}>
              <Typed fitted={b.f} letters={letters} lead={b.lead} caret={blink ? tint : undefined} em={{ background: mix(paper, accent, 0.42), borderRadius: 8, boxShadow: `0 0 0 6px ${mix(paper, accent, 0.42)}`, color: readable(ink, mix(paper, accent, 0.42)) }} />
              {struck
                ? b.f.lines.map((l, k) => {
                    const share = clamp01(struck * b.f.lines.length - k);
                    const w = width100(l.map((x) => x.text).join(' '), i ? body : title) * (b.f.size / 100);
                    return <div key={k} style={{ position: 'absolute', left: -6, top: (k + 0.52) * b.f.size * b.lead, width: (w + 12) * share, height: 7, borderRadius: 7, background: tint }} />;
                  })
                : null}
              {listed && i ? (
                <div style={{ position: 'absolute', left: -92, top: 14, width: 58, height: 58, borderRadius: 58, boxSizing: 'border-box', border: `5px solid ${scene.act === 'tick' && marked > 0.3 ? tint : soft}`, background: scene.act === 'tick' && marked > 0.3 ? tint : undefined, transform: `scale(${1 + 0.25 * Math.sin(Math.PI * (scene.act === 'tick' ? marked : 0))})` }}>
                  {scene.act === 'tick' ? (
                    <svg width={48} height={48} viewBox="0 0 24 24" style={{ display: 'block' }}>
                      <path d="M5 12.5 L10 17.5 L19 7" fill="none" stroke={paper} strokeWidth={3.4} strokeLinecap="round" strokeLinejoin="round" pathLength={1} strokeDasharray="1 1" strokeDashoffset={1 - clamp01((marked - 0.3) / 0.7)} />
                    </svg>
                  ) : null}
                </div>
              ) : null}
            </div>
          );
        })}
      </div>
      <div style={{ position: 'absolute', left: 0, right: 0, top: 0, height: 300, background: `linear-gradient(${paper} 82%, transparent)` }} />
      <StatusBar color={ink} time={clockText(clock(deck, true))} />
      <div style={{ position: 'absolute', left: 48, right: 75, top: 160, display: 'flex', justifyContent: 'space-between', alignItems: 'center', color: tint, fontFamily: ui().family, fontSize: 46, fontWeight: 600 }}>
        <span>
          <span style={{ fontSize: 64, verticalAlign: '-6px', marginRight: 14 }}>‹</span>
          {deck.title || 'Notes'}
        </span>
        <span style={{ fontWeight: 700 }}>Done</span>
      </div>
      <Keyboard dark={dark} pressed={index ? pressing(deck.scenes[index]!.text, s, deck.scenes[index]!.seconds) : undefined} />
    </div>
  );
};

/** Picture and name colours for the people in a group chat. */
const PEOPLE = ['#e0653a', '#2f8f6b', '#8a5bd6', '#c93f77', '#2f7fc4', '#b0821c'];

export const Texts: React.FC<Moment> = ({ deck, scene, index, s, paper, ink, accent }) => {
  const dark = isDark(paper);
  const them = dark ? mix(paper, '#ffffff', 0.17) : mix(paper, '#000000', 0.09);
  const themInk = readable(ink, them);
  const mineInk = readable('#ffffff', accent, 3);
  const soft = mix(paper, ink, 0.55);
  const body = ui(500);
  const size = 70;
  const pad = { x: 42, y: 27 };
  const names = speakers(deck);
  const people = [...new Set(names.filter(Boolean))];
  const group = people.length > 0;
  const who = deck.title || (group ? 'Group chat' : 'Mum');
  const time = clockText(clock(deck));
  const tone = (name: string) => PEOPLE[people.indexOf(name) % PEOPLE.length]!;
  // In a group, each message has room for its sender's picture beside it and name above it.
  const edge = group ? 148 : 44;
  let y = 470;
  const list = deck.scenes.map((m, i) => {
    const mine = m.side === 'me';
    const f = wrapAt(m.text, body, size, group && !mine ? 700 : 740, 1.24);
    const w = Math.max(...f.lines.map((l) => measureLine(l.map((x) => x.text).join(' '), f.size))) + pad.x * 2;
    const h = f.height + pad.y * 2;
    const same = i > 0 && (deck.scenes[i - 1]!.side === 'me') === mine && names[i - 1] === names[i];
    if (i) y += same ? 12 : 40;
    const named = !!names[i] && !same;
    if (named) y += i ? 34 : 24;
    // A reaction sits on the bubble's top corner and needs a little air.
    if (i && (m.act === 'heart' || m.act === 'haha')) y += 34;
    const top = y;
    y += h;
    return { m, mine, f, w, h, top, bottom: y, named };
  });
  const sent = sendAt(scene, index);
  const arrived = s >= sent;
  const again = scene.act === 'rethink' && index > 0 ? rethink(scene) : null;
  // They start typing, stop, and start again.
  const dots = !arrived && scene.side !== 'me' && !(again && s > again.typed && s < again.gone);
  const draft = again && scene.side === 'me' ? plain(scene.extras?.[0] ?? '') : '';
  const writing = (): string => {
    if (draft && again) {
      if (s < again.hold) return draft.slice(0, Math.round(draft.length * clamp01(s / again.typed)));
      if (s < again.gone) return draft.slice(0, Math.round(draft.length * (1 - clamp01((s - again.hold) / (again.gone - again.hold - 0.12)))));
      return plain(scene.text).slice(0, lettersAt(scene.text, (s - again.gone) / (sent - again.gone)));
    }
    return plain(scene.text).slice(0, lettersAt(scene.text, s / sent));
  };
  const composing = scene.side === 'me' && !arrived ? writing() : '';
  // What they nearly said is the joke, so the message box grows to show it at full size.
  const box = draft ? wrapAt(draft, body, 64, 820, 1.2) : null;
  const grown = box && again ? (box.height - 64) * (s < again.hold ? easeOut(clamp01(s / 0.3)) : 1 - easeInOut(clamp01((s - again.gone + 0.1) / 0.25))) * (arrived ? 0 : 1) : 0;
  const room = scene.side === 'me' ? 0 : group ? 196 : 150;
  // Slide up for the bubble as it lands, and a little early for the typing dots.
  const bottoms = list.map((b) => b.bottom);
  const floor = 1300;
  const up = index && !arrived ? Math.max(0, bottoms[index - 1]! + room + Math.max(0, grown) - floor) : follow(bottoms, index, s - sent, floor, room);
  const erasing = !!(draft && again && s >= again.hold && s < again.gone);
  return (
    <div style={{ position: 'absolute', inset: 0, background: paper, fontFamily: body.family }}>
      <div style={{ position: 'absolute', inset: 0, transform: `translateY(${-up}px)` }}>
        <div style={{ position: 'absolute', top: 398, width: W, textAlign: 'center', fontSize: 34, fontWeight: 600, color: soft }}>Today {time}</div>
        {list.map((b, i) => {
          if (i > index || (i === index && !arrived)) return null;
          const since = i === index ? s - sent : 9;
          const p = i === 0 && index === 0 ? 1 : backOut(clamp01(since / 0.3));
          const last = i === index;
          // The picture sits by the last message of a run, like in a real group chat.
          const next = i + 1 <= index && !(i + 1 === index && !arrived) ? names[i + 1] : dots && i + 1 === index ? names[index] : undefined;
          return (
            <React.Fragment key={i}>
            {names[i] && b.named ? (
              <div style={{ position: 'absolute', left: edge + 30, top: b.top - 48, fontSize: 36, fontWeight: 650, color: readable(tone(names[i]!), paper, 3), opacity: clamp01(p) }}>{names[i]}</div>
            ) : null}
            {names[i] && next !== names[i] ? (
              <div style={{ position: 'absolute', left: 36, top: b.bottom - 92, transform: `scale(${clamp01(p)})` }}>
                <Avatar name={names[i]!} size={92} color={tone(names[i]!)} />
              </div>
            ) : null}
            <div data-scene={i} style={{ position: 'absolute', top: b.top, left: b.mine ? undefined : edge, right: b.mine ? 44 : undefined, width: b.w, height: b.h, borderRadius: 54, borderBottomRightRadius: b.mine ? 14 : 54, borderBottomLeftRadius: b.mine ? 54 : 14, background: b.mine ? accent : them, color: b.mine ? mineInk : themInk, fontSize: b.f.size, fontWeight: 500, padding: `${pad.y}px ${pad.x}px`, boxSizing: 'border-box', transform: `scale(${p})`, transformOrigin: b.mine ? 'bottom right' : 'bottom left' }}>
              {b.f.lines.map((l, k) => (
                <div key={k} style={{ height: b.f.size * 1.24, lineHeight: 1.24, whiteSpace: 'nowrap' }}>
                  {l.map((x, q) => (
                    <span key={q} style={{ fontWeight: x.em ? 800 : undefined }}>
                      {x.text}
                      {q < l.length - 1 ? ' ' : ''}
                    </span>
                  ))}
                </div>
              ))}
              {b.m.act === 'heart' || b.m.act === 'haha' ? (
                <Reaction kind={b.m.act} p={i < index ? 1 : clamp01((s - reactAt(b.m, i)) / 0.3)} mine={b.mine} paper={paper} them={them} accent={accent} soft={soft} />
              ) : null}
              {last && b.mine && since > 0.5 ? (
                <div style={{ position: 'absolute', right: 12, top: b.h + 8, whiteSpace: 'nowrap', fontSize: 32, fontWeight: 600, color: soft, opacity: clamp01((since - 0.5) / 0.2) }}>{since > 1.1 ? (group ? 'Seen by everyone' : 'Read') : 'Delivered'}</div>
              ) : null}
            </div>
            </React.Fragment>
          );
        })}
        {dots ? (
          <>
          {group ? (
            <div style={{ position: 'absolute', left: 36, top: list[index]!.top + 12 }}>
              <Avatar name={names[index]!} size={92} color={tone(names[index]!)} />
            </div>
          ) : null}
          <div style={{ position: 'absolute', left: edge, top: group ? list[index]!.top : (list[index - 1]?.bottom ?? 0) + 40, height: 104, width: 184, borderRadius: 52, background: them, display: 'flex', gap: 16, alignItems: 'center', justifyContent: 'center', transform: `scale(${backOut(clamp01(s / 0.2))})`, transformOrigin: 'bottom left' }}>
            {[0, 1, 2].map((d) => (
              <div key={d} style={{ width: 24, height: 24, borderRadius: 24, background: soft, transform: `translateY(${-10 * Math.max(0, Math.sin(s * 11 - d * 0.9))}px)` }} />
            ))}
          </div>
          </>
        ) : null}
      </div>
      <div style={{ position: 'absolute', left: 0, right: 0, top: 0, height: 366, background: mix(paper, ink, 0.05), borderBottom: `2px solid ${mix(paper, ink, 0.14)}` }} />
      <StatusBar color={ink} time={time} />
      <div style={{ position: 'absolute', left: 40, top: 178, color: readable(accent, mix(paper, ink, 0.05), 3), fontSize: 84, fontWeight: 400 }}>‹</div>
      <div style={{ position: 'absolute', left: 0, right: 0, top: 130, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 14 }}>
        {group ? (
          <div style={{ display: 'flex', height: 138, alignItems: 'center' }}>
            {people.slice(0, 4).map((name, k) => (
              <div key={name} style={{ marginLeft: k ? -30 : 0, borderRadius: 120, border: `6px solid ${mix(paper, ink, 0.05)}` }}>
                <Avatar name={name} size={108} color={tone(name)} />
              </div>
            ))}
          </div>
        ) : (
          <Avatar name={who} size={138} color={mix(accent, '#8a8f9c', 0.55)} />
        )}
        <div style={{ fontSize: 42, fontWeight: 700, color: ink }}>{who}</div>
      </div>
      <div style={{ position: 'absolute', left: 0, right: 0, top: 1390 - Math.max(0, grown), height: 130 + Math.max(0, grown), background: paper, padding: '16px 34px', boxSizing: 'border-box' }}>
        <div style={{ height: 92 + Math.max(0, grown), borderRadius: 50, border: `3px solid ${mix(paper, ink, 0.2)}`, display: 'flex', alignItems: 'center', padding: '0 16px 0 38px', fontSize: 46, color: composing ? ink : soft, overflow: 'hidden' }}>
          {box && again && s < again.gone ? (
            <div style={{ flex: 1, fontSize: box.size, fontWeight: 500 }}>
              <Typed fitted={box} letters={composing.length} lead={1.2} caret={accent} />
            </div>
          ) : (
          <div style={{ flex: 1, overflow: 'hidden', display: 'flex', justifyContent: composing.length > 28 ? 'flex-end' : 'flex-start', whiteSpace: 'pre' }}>{composing || 'Message'}</div>
          )}
          <div style={{ width: 66, height: 66, borderRadius: 66, background: composing ? accent : mix(paper, ink, 0.16), color: composing ? mineInk : paper, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 44, fontWeight: 800, flexShrink: 0, marginLeft: 14 }}>↑</div>
        </div>
      </div>
      <Keyboard dark={dark} top={1520} pressed={erasing ? '⌫' : scene.side === 'me' && !arrived ? composing.slice(-1) : undefined} />
    </div>
  );
};

/** The little answer that lands on the corner of a message. */
const Reaction: React.FC<{ kind: 'heart' | 'haha'; p: number; mine: boolean; paper: string; them: string; accent: string; soft: string }> = ({ kind, p, mine, paper, them, accent, soft }) => {
  if (p <= 0) return null;
  // It comes from the other person, so it wears the other bubble's colour.
  const bg = mine ? them : accent;
  return (
    <div style={{ position: 'absolute', top: -58, [mine ? 'left' : 'right']: -38, width: 108, height: 108, borderRadius: 108, boxSizing: 'border-box', border: `7px solid ${paper}`, background: bg, display: 'flex', alignItems: 'center', justifyContent: 'center', transform: `scale(${backOut(p)}) rotate(${(1 - p) * (mine ? 30 : -30)}deg)`, color: mine ? readable(soft, them, 5) : readable('#ffffff', accent, 3), fontSize: 33, lineHeight: 0.92, fontWeight: 800, textAlign: 'center' }}>
      {kind === 'heart' ? (
        <svg width={56} height={56} viewBox="0 0 24 24">
          <path d="M12 21 C5 15.5 2 12 2 8 A5.4 5.4 0 0 1 12 5.6 A5.4 5.4 0 0 1 22 8 C22 12 19 15.5 12 21 Z" fill={mine ? '#ff3b6b' : readable('#ffffff', accent, 3)} />
        </svg>
      ) : (
        <span>
          HA
          <br />
          HA
        </span>
      )}
    </div>
  );
};

function measureLine(text: string, size: number): number {
  return wrapWidth(text) * (size / 100);
}
const wrapWidth = (text: string) => width100(text, ui(500)) + 4;

export const LockScreen: React.FC<Moment> = ({ deck, index, s, t, paper, ink, accent }) => {
  const glass = isDark(paper) ? 'rgba(255,255,255,0.17)' : 'rgba(255,255,255,0.72)';
  const on = isDark(paper) ? mix(paper, '#ffffff', 0.17) : '#ffffff';
  const cardInk = readable(ink, on);
  const digits = ui(700);
  const now = clock(deck);
  const cards = deck.scenes.map((m) => {
    const f = wrapAt(m.text, ui(500), 58, 740, 1.2);
    return { m, f, h: Math.max(180, f.height + 128) };
  });
  // Newest on top; each arrival pushes the others down.
  const push = index ? easeOut(clamp01(s / 0.38)) : 1;
  let y = 660;
  const shown = [];
  for (let i = index; i >= 0; i--) {
    const c = cards[i]!;
    shown.push({ ...c, i, y });
    y += (c.h + 24) * (i === index ? push : 1);
  }
  const tones = [accent, mix(accent, '#ffffff', 0.35), mix(accent, '#000000', 0.35), mix(accent, ink, 0.4)];
  return (
    <div style={{ position: 'absolute', inset: 0, fontFamily: ui().family }}>
      <BackdropView kind={deck.backdrop && deck.backdrop !== 'plain' ? deck.backdrop : 'glow'} paper={paper} ink={ink} accent={accent} t={t} />
      <StatusBar color={ink} time=" " />
      <div style={{ position: 'absolute', top: 210, width: W, textAlign: 'center', color: ink }}>
        <div style={{ fontSize: 50, fontWeight: 600, opacity: 0.85 }}>{deck.title || 'Tuesday 3 March'}</div>
        <div style={{ fontFamily: digits.family, fontWeight: 700, fontSize: 270, lineHeight: 1.05, letterSpacing: '-0.04em' }}>{clockText({ hour: now.hour, minute: Math.min(59, now.minute + index) })}</div>
      </div>
      {shown.map(({ m, f, h, i, y: top }) => {
        const p = i === index && index > 0 ? s / 0.38 : 1;
        const e = backOut(clamp01(p));
        const sender = m.extras?.[0] || m.label || 'Mum';
        const fade = clamp01((SAFE.bottom + 130 - top) / 220);
        return (
          <div key={i} data-scene={i} style={{ position: 'absolute', left: 44, width: W - 88, top, height: h, borderRadius: 50, background: glass, border: '2px solid rgba(255,255,255,0.22)', boxShadow: '0 16px 44px rgba(0,0,0,0.16)', padding: '30px 34px', boxSizing: 'border-box', display: 'flex', gap: 30, color: cardInk, opacity: Math.min(clamp01(p * 3), fade), transform: `translateY(${(1 - e) * -130}px) scale(${0.9 + 0.1 * e})` }}>
            <div style={{ width: 104, height: 104, borderRadius: 28, background: tones[sender.length % tones.length], flexShrink: 0, display: 'flex', alignItems: 'center', justifyContent: 'center', fontWeight: 800, fontSize: 54, color: readable('#ffffff', tones[sender.length % tones.length]!, 3) }}>{sender.trim()[0]?.toUpperCase()}</div>
            <div style={{ flex: 1, minWidth: 0 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 42, marginBottom: 6 }}>
                <b style={{ whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{sender}</b>
                <span style={{ opacity: 0.6, fontSize: 36, flexShrink: 0, marginLeft: 20 }}>{i === index ? 'now' : `${index - i}m ago`}</span>
              </div>
              {f.lines.map((l, k) => (
                <div key={k} style={{ fontSize: f.size, lineHeight: 1.2, whiteSpace: 'nowrap', fontWeight: 500 }}>
                  {l.map((x) => x.text).join(' ')}
                </div>
              ))}
            </div>
          </div>
        );
      })}
    </div>
  );
};

export const Search: React.FC<Moment> = ({ deck, scene, index, s, t, paper, ink, accent }) => {
  const dark = isDark(paper);
  const panel = dark ? mix(paper, '#ffffff', 0.13) : '#ffffff';
  const on = readable(ink, panel);
  const soft = mix(panel, on, 0.55);
  const f = wrapAt(scene.text, ui(600), 70, 760, 1.2);
  const type = typing(scene.text, scene.seconds);
  const full = plain(scene.text).length;
  // The opening search is already half typed, so the first frame says something.
  const letters = index ? lettersAt(scene.text, s / type) : lettersAt(scene.text, 0.6 + (0.4 * s) / type);
  const done = letters >= full;
  const after = s - type;
  const tap = scene.seconds - 0.55;
  const barH = f.height + 74;
  // Only as many suggestions as fit above the keyboard.
  let space = 1470 - 420 - barH - 40;
  const picks = (scene.extras ?? []).filter(Boolean).filter((line) => {
    space -= fit(line, ui(500), { w: 760, h: 130, max: 54, min: 36, lead: 1.16 }).height + 40;
    return space >= 0;
  });
  return (
    <div style={{ position: 'absolute', inset: 0, fontFamily: ui().family }}>
      <BackdropView kind={deck.backdrop ?? 'plain'} paper={paper} ink={ink} accent={accent} t={t} />
      <StatusBar color={ink} time={clockText(clock(deck, true))} />
      <div style={{ position: 'absolute', left: 60, right: 60, top: 420, background: panel, borderRadius: 72, boxShadow: `0 26px 70px rgba(0,0,0,${dark ? 0.4 : 0.16})`, border: `3px solid ${mix(panel, accent, 0.5)}`, overflow: 'hidden' }}>
        <div style={{ display: 'flex', gap: 32, padding: '37px 46px', minHeight: barH, boxSizing: 'border-box', alignItems: 'flex-start', color: on }}>
          <svg width={60} height={60} viewBox="0 0 24 24" style={{ marginTop: 12, flexShrink: 0 }}>
            <circle cx={10} cy={10} r={7} stroke={readable(accent, panel, 3)} strokeWidth={3} fill="none" />
            <path d="M15.4 15.4 L21 21" stroke={readable(accent, panel, 3)} strokeWidth={3} strokeLinecap="round" />
          </svg>
          <div style={{ fontSize: f.size, fontWeight: 600 }}>
            <Typed fitted={f} letters={letters} lead={1.2} caret={!done || Math.floor(s * 2.2) % 2 === 0 ? accent : undefined} />
          </div>
        </div>
        {done && picks.length ? (
          <div style={{ borderTop: `2px solid ${mix(panel, on, 0.12)}`, padding: '14px 0 26px' }}>
            {picks.map((line, i) => {
              const p = easeOut(clamp01((after - 0.08 - i * 0.13) / 0.28));
              if (p <= 0) return null;
              const chosen = i === 0 && s > tap;
              const w = fit(line, ui(500), { w: 760, h: 130, max: 54, min: 36, lead: 1.16 });
              return (
                <div key={i} style={{ display: 'flex', gap: 34, alignItems: 'center', padding: '20px 48px', fontSize: w.size, lineHeight: 1.16, color: on, background: chosen ? mix(panel, accent, 0.3) : undefined, opacity: p, transform: `translateY(${(1 - p) * -26}px)` }}>
                  <span style={{ color: soft, fontSize: 46 }}>↗</span>
                  <span>
                    {w.lines.map((l, k) => (
                      <div key={k}>{l.map((x) => x.text).join(' ')}</div>
                    ))}
                  </span>
                </div>
              );
            })}
          </div>
        ) : null}
      </div>
      <Keyboard dark={dark} pressed={done ? undefined : plain(scene.text)[letters]} />
    </div>
  );
};

export const Comment: React.FC<Moment> = ({ deck, scene, index, s, t, paper, ink, accent, font, motion }) => {
  const first = deck.scenes[0]!;
  const who = first.extras?.[0] || first.label || 'sam_k';
  const alone = deck.scenes.length === 1;
  const shrink = index === 0 ? 0 : index === 1 ? easeInOut(clamp01(s / 0.45)) : 1;
  const f = fit(first.text, ui(650), { w: 720, h: 460, max: 78, min: 46, lead: 1.22 });
  const cardH = f.height + 150;
  const scale = 1 - 0.36 * shrink;
  const top = (alone ? 640 : 620) + (250 - 620) * shrink;
  const card = '#ffffff';
  const answer = index ? fit(scene.text, font, { w: 900, h: 760, max: 158, min: 60 }) : null;
  const answerTop = 300 + cardH * 0.64;
  return (
    <div style={{ position: 'absolute', inset: 0, fontFamily: ui().family }}>
      <BackdropView kind={deck.backdrop ?? 'glow'} paper={paper} ink={ink} accent={accent} t={t} />
      <div style={{ position: 'absolute', left: 80, top, width: 920, transform: `scale(${scale * (1 + 0.02 * Math.sin(t * 2) * (1 - shrink))}) rotate(${-2 * (1 - shrink)}deg)`, transformOrigin: 'top left' }}>
        <div style={{ background: card, borderRadius: 56, borderBottomLeftRadius: 10, padding: '38px 44px 44px', display: 'flex', gap: 30, boxShadow: '0 30px 80px rgba(0,0,0,0.25)' }}>
          <Avatar name={who} size={96} color={mix(accent, '#777777', 0.25)} />
          <div style={{ minWidth: 0 }}>
            <div style={{ fontSize: 38, fontWeight: 600, color: '#6b6f76', marginBottom: 6, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>Reply to {who}&apos;s comment</div>
            {f.lines.map((l, k) => (
              <div key={k} style={{ fontSize: f.size, lineHeight: 1.22, fontWeight: 650, color: '#111214', whiteSpace: 'nowrap' }}>
                {l.map((x) => x.text).join(' ')}
              </div>
            ))}
          </div>
        </div>
      </div>
      {answer ? (
        <div style={{ position: 'absolute', left: 84, top: answerTop, height: SAFE.bottom - answerTop, display: 'flex', alignItems: 'center' }}>
          <Lines fitted={answer} font={font} color={ink} on={paper} accent={accent} s={s - (index === 1 ? 0.25 : 0)} motion={motion} />
        </div>
      ) : null}
    </div>
  );
};

export const Post: React.FC<Moment> = ({ deck, index, s, t, paper, ink, accent }) => {
  const who = deck.title || 'Jo from upstairs';
  const handle = `@${who.toLowerCase().replace(/[^a-z0-9]+/g, '').slice(0, 16) || 'jo'}`;
  const soft = mix(paper, ink, 0.55);
  let y = 250;
  const posts = deck.scenes.map((m, i) => {
    const f = i === 0 ? fit(m.text, ui(700), { w: 900, h: 620, max: 112, min: 62, lead: 1.2 }) : wrapAt(m.text, ui(500), 76, 820, 1.22);
    const top = y;
    const h = i === 0 ? f.height + 320 : f.height + 200;
    y += h;
    return { m, f, top, h };
  });
  const up = follow(posts.map((p) => p.top + p.h), index, s, SAFE.bottom);
  const likes = Math.round(1840 * (1 + t * 0.9) ** 1.6);
  return (
    <div style={{ position: 'absolute', inset: 0, background: paper, fontFamily: ui().family, color: ink }}>
      <div style={{ position: 'absolute', inset: 0, transform: `translateY(${-up}px)` }}>
        {posts.map(({ f, top, h }, i) => {
          if (i > index) return null;
          const p = i && i === index ? easeOut(clamp01(s / 0.35)) : 1;
          const big = i === 0;
          return (
            <div key={i} data-scene={i} style={{ position: 'absolute', left: 0, right: 0, top, height: h, opacity: p, transform: `translateY(${(1 - p) * 90}px)`, borderTop: i ? `2px solid ${mix(paper, ink, 0.13)}` : undefined }}>
              <div style={{ position: 'absolute', left: 60, top: i ? 32 : 0 }}>
                <Avatar name={who} size={big ? 124 : 104} color={accent} />
              </div>
              {i < index ? <div style={{ position: 'absolute', left: big ? 120 : 110, top: big ? 140 : 150, bottom: i ? -28 : big ? undefined : 0, height: big ? 0 : undefined, width: 5, background: mix(paper, ink, 0.18) }} /> : null}
              <div style={{ position: 'absolute', left: big ? 214 : 196, right: 50, top: big ? 14 : 28, fontSize: big ? 54 : 48, lineHeight: 1.25, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                <b>{who}</b>
                <span style={{ color: soft, fontSize: big ? 46 : 42, ...(big ? { display: 'block' } : { marginLeft: 16 }) }}>{handle}</span>
              </div>
              <div style={{ position: 'absolute', left: big ? 64 : 196, top: big ? 172 : 98 }}>
                {f.lines.map((l, k) => (
                  <div key={k} style={{ fontSize: f.size, lineHeight: big ? 1.2 : 1.22, fontWeight: big ? 700 : 500, whiteSpace: 'nowrap' }}>
                    {l.map((x, q) => (
                      <span key={q} style={{ color: x.em ? readable(accent, paper, 3) : undefined, fontWeight: x.em ? 800 : undefined }}>
                        {x.text}{' '}
                      </span>
                    ))}
                  </div>
                ))}
              </div>
              {big ? (
                <div style={{ position: 'absolute', left: 64, top: 168 + f.height + 34, display: 'flex', gap: 74, fontSize: 42, fontWeight: 600, color: soft, alignItems: 'center' }}>
                  <Icon d="M4 5h16v11H9l-5 4z" color={soft} />
                  <Icon d="M6 9V6h11l-3-3M18 15v3H7l3 3" color={soft} />
                  <span style={{ display: 'flex', gap: 16, alignItems: 'center', color: '#f0386b' }}>
                    <Icon d="M12 20C3 14 3 5 8 5c2 0 3 1 4 3 1-2 2-3 4-3 5 0 5 9-4 15z" color="#f0386b" full />
                    {likes.toLocaleString('en-GB')}
                  </span>
                </div>
              ) : null}
            </div>
          );
        })}
      </div>
      <div style={{ position: 'absolute', left: 0, right: 0, top: 0, height: 200, background: `linear-gradient(${paper} 75%, transparent)` }} />
      <StatusBar color={ink} time={clockText(clock(deck))} />
      <div style={{ position: 'absolute', left: 0, right: 0, bottom: 0, height: H - 1560, background: `linear-gradient(transparent, ${paper} 40%)` }} />
    </div>
  );
};

const Icon: React.FC<{ d: string; color: string; full?: boolean }> = ({ d, color, full }) => (
  <svg width={58} height={58} viewBox="0 0 24 24">
    <path d={d} fill={full ? color : 'none'} stroke={color} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
  </svg>
);

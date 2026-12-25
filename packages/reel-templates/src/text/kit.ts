/** Colour, text fitting, timing and sound rules shared by every text screen. */
import { cssFamily } from '../designed/fonts';
import { clamp01 } from '../designed/motion';
import { screenInfo, TEXT_FONTS, type TextDeck, type TextScene } from './types';

export const W = 1080;
export const H = 1920;
/** Where words may sit: clear of Instagram's own buttons, captions and header. */
export const SAFE = { left: 84, right: 996, top: 230, bottom: 1500 };
export const INNER = SAFE.right - SAFE.left;

/* ----------------------------------------------------------------------------- colour */

function channels(hex: string): [number, number, number] {
  const h = /^#[0-9a-f]{6}$/i.test(hex) ? hex.slice(1) : '888888';
  return [0, 2, 4].map((k) => parseInt(h.slice(k, k + 2), 16)) as [number, number, number];
}
const toHex = (c: number[]) =>
  `#${c.map((v) => Math.round(Math.max(0, Math.min(255, v))).toString(16).padStart(2, '0')).join('')}`;

export function luminance(hex: string): number {
  const [r, g, b] = channels(hex).map((v) => {
    const c = v / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  }) as [number, number, number];
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
export function contrast(a: string, b: string): number {
  const x = luminance(a);
  const y = luminance(b);
  return (Math.max(x, y) + 0.05) / (Math.min(x, y) + 0.05);
}
export function mix(a: string, b: string, amount: number): string {
  const x = channels(a);
  const y = channels(b);
  return toHex(x.map((v, i) => v + (y[i]! - v) * amount));
}
export const isDark = (hex: string) => luminance(hex) < 0.22;
/** `want` if it can be read on `on`, otherwise near-black or near-white. */
export function readable(want: string, on: string, least = 4.5): string {
  if (contrast(want, on) >= least) return want;
  return contrast('#111111', on) >= contrast('#ffffff', on) ? '#111111' : '#ffffff';
}

/* ------------------------------------------------------------------------------- text */

export interface Word {
  text: string;
  em: boolean;
}
/** "I *never* said that" -> words, with the starred ones emphasised. */
export function words(text: string): Word[] {
  const out: Word[] = [];
  text.split(/(\*[^*]+\*)/).forEach((part) => {
    const em = part.length > 2 && part.startsWith('*') && part.endsWith('*');
    const clean = (em ? part.slice(1, -1) : part).replace(/\*/g, '');
    const glued = !em && /^\S/.test(clean) && out.length > 0 && /^[.,!?;:'’)…]/.test(clean);
    clean
      .split(/\s+/)
      .filter(Boolean)
      .forEach((w, i) => {
        if (glued && i === 0) out[out.length - 1]!.text += w;
        else out.push({ text: w, em });
      });
  });
  return out;
}
export const plain = (text: string) => text.replace(/\*/g, '');

export interface FontSpec {
  family: string;
  weight: number;
  caps: boolean;
}
export function fontOf(name: string): FontSpec {
  const f = TEXT_FONTS[name] ?? TEXT_FONTS.Inter!;
  return { family: cssFamily(f.id), weight: f.weight, caps: !!f.caps };
}
export const ui = (weight = 500): FontSpec => ({ family: cssFamily('inter'), weight, caps: false });
export const face = (id: string, weight = 400): FontSpec => ({ family: cssFamily(id), weight, caps: false });

let brush: CanvasRenderingContext2D | null | undefined;
const widths = new Map<string, number>();
/** Width of `text` in px at 100px. Only call once the fonts are loaded. */
export function width100(text: string, font: FontSpec): number {
  const shown = font.caps ? text.toUpperCase() : text;
  const key = `${font.weight}|${font.family}|${shown}`;
  let w = widths.get(key);
  if (w === undefined) {
    if (brush === undefined) {
      brush = typeof document === 'undefined' ? null : document.createElement('canvas').getContext('2d');
    }
    if (brush) {
      brush.font = `${font.weight} 100px ${font.family}`;
      w = brush.measureText(shown).width;
    } else w = shown.length * 54;
    if (widths.size > 5000) widths.clear();
    widths.set(key, w);
  }
  return w;
}

function breakLines(list: Word[], font: FontSpec, size: number, max: number): Word[][] | null {
  const k = size / 100;
  const space = width100('a a', font) - width100('aa', font);
  const lines: Word[][] = [];
  let line: Word[] = [];
  let used = 0;
  for (const w of list) {
    const ww = width100(w.text, font) * k;
    if (ww > max) return null;
    if (line.length && used + space * k + ww > max) {
      lines.push(line);
      line = [w];
      used = ww;
    } else {
      used += (line.length ? space * k : 0) + ww;
      line.push(w);
    }
  }
  if (line.length) lines.push(line);
  return lines;
}

/** The same number of lines, as even as they can be: no lonely word on a line of its own. */
function even(list: Word[], font: FontSpec, size: number, max: number, count: number): Word[][] {
  const k = size / 100;
  const space = (width100('a a', font) - width100('aa', font)) * k;
  const ww = list.map((w) => width100(w.text, font) * k);
  const cost: number[][] = Array.from({ length: count + 1 }, () => Array(list.length + 1).fill(Infinity));
  const from: number[][] = Array.from({ length: count + 1 }, () => Array(list.length + 1).fill(0));
  cost[0]![0] = 0;
  for (let l = 1; l <= count; l++) {
    for (let end = 1; end <= list.length; end++) {
      let w = -space;
      for (let start = end - 1; start >= 0; start--) {
        w += ww[start]! + space;
        if (w > max) break;
        const c = cost[l - 1]![start]! + (max - w) ** 2;
        if (c < cost[l]![end]!) {
          cost[l]![end] = c;
          from[l]![end] = start;
        }
      }
    }
  }
  const out: Word[][] = [];
  for (let l = count, end = list.length; l > 0; l--) {
    const start = from[l]![end]!;
    out.unshift(list.slice(start, end));
    end = start;
  }
  return out;
}

export interface Fitted {
  size: number;
  lines: Word[][];
  height: number;
}
/** The largest size whose wrapped lines fit the box, with the lines evened out. */
export function fit(
  text: string,
  font: FontSpec,
  box: { w: number; h: number; max: number; min?: number; lead?: number },
): Fitted {
  const list = words(text);
  const lead = box.lead ?? 1.12;
  const min = box.min ?? 30;
  for (let size = box.max; size >= min; size -= 2) {
    const lines = breakLines(list, font, size, box.w);
    if (!lines || lines.length * size * lead > box.h) continue;
    return { size, lines: even(list, font, size, box.w, lines.length), height: lines.length * size * lead };
  }
  // One word too long even at the smallest size: shrink it to the box instead of clipping.
  const widest = Math.max(1, ...list.map((w) => width100(w.text, font)));
  const size = Math.min(min, (box.w / widest) * 100);
  const lines = breakLines(list, font, size, box.w + 1) ?? [list];
  return { size, lines, height: lines.length * size * lead };
}
/** Fixed-size wrap, for app screens where the type size is the app's own. */
export function wrapAt(text: string, font: FontSpec, size: number, w: number, lead = 1.28): Fitted {
  const lines = breakLines(words(text), font, size, w);
  if (!lines) return fit(text, font, { w, h: 9999, max: size, min: 20, lead });
  return { size, lines, height: lines.length * size * lead };
}

/* ----------------------------------------------------------------------------- timing */

export function startsOf(deck: TextDeck): number[] {
  let at = 0;
  return deck.scenes.map((s) => {
    const start = at;
    at += s.seconds;
    return start;
  });
}
export const totalSeconds = (deck: TextDeck) => deck.scenes.reduce((n, s) => n + s.seconds, 0);
export const durationFrames = (deck: TextDeck, fps: number) =>
  Math.max(1, Math.round(totalSeconds(deck) * fps));

/** Seconds spent typing a line: quick enough to leave time to read it. */
export function typing(text: string, seconds: number): number {
  return Math.min(seconds * 0.55, 0.15 + plain(text).length / 26);
}
export const lettersAt = (text: string, p: number) => Math.round(plain(text).length * clamp01(p));

/** Seconds a scene needs to be read once. The factory uses the same sums (reels/looks.py) to
 * lengthen a scene when a new reel's words need it. */
export function readingSeconds(scene: TextScene, screen: string | undefined, first = false): number {
  // Long words and numbers (names, amounts) take half as long again.
  const count = (text: string) =>
    plain(text).split(/\s+/).filter(Boolean).reduce((n, w) => n + (w.length >= 8 || /\d/.test(w) ? 1.5 : 1), 0);
  const settle = first ? 0 : (screenInfo(screen).settle);
  const extra = (scene.extras ?? []).reduce((n, e) => n + count(e), 0);
  let need = 0.5 + count(scene.text) / 4;
  if (screen === 'quiz' && extra) need = (0.8 + (count(scene.text) + extra) / 4) / 0.68;
  else need += extra / 8;
  if (screen === 'texts' && scene.act === 'rethink') need += rethink(scene).send - extra / 8;
  else if (screen === 'texts') need += 0.35;
  else if (screen === 'notes' || screen === 'terminal' || screen === 'search') need += Math.min(0.5, plain(scene.text).length / 100);
  return Math.min(9, Math.round((need + settle) * 10) / 10);
}

/** Quiz answers are written right-one-first and shuffled the same way every time. */
export function shuffled(scene: TextScene): { text: string; right: boolean }[] {
  const list = (scene.extras ?? []).filter(Boolean).map((text, i) => ({ text, right: i === 0 }));
  let h = 7;
  for (const c of scene.text + list.map((o) => o.text).join()) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  const turn = list.length ? h % list.length : 0;
  return [...list.slice(turn), ...list.slice(0, turn)];
}
/** When the quiz shows the right answer, as a share of the scene. */
export const REVEAL_AT = 0.68;

/* ----------------------------------------------------------------------------- sounds */

export interface SoundCue {
  id: string;
  at: number;
  volume: number;
  /** Stop after this many seconds (typing stops when the typing does). */
  seconds?: number;
}

/** Real recorded clicks and pops, on the exact frame something happens. Never music. */
export function soundsOf(deck: TextDeck): SoundCue[] {
  if (!deck.sounds) return [];
  const starts = startsOf(deck);
  const cues: SoundCue[] = [];
  const add = (id: string, at: number, volume: number, seconds?: number) =>
    cues.push({ id, at: Math.max(0, at), volume, seconds });
  const calm = deck.motion === 'calm';
  deck.scenes.forEach((s, i) => {
    const at = starts[i]!;
    const type = typing(s.text, s.seconds);
    switch (deck.screen ?? 'paper') {
      case 'notes':
        if (i) add('keyboard-typing-quick-long', at, 0.55, type);
        if (s.act === 'strike') add('writing-pencil-write', at + markAt(s, i), 0.7, 0.4);
        if (s.act === 'tick') add('pop-small-in', at + markAt(s, i), 0.6);
        break;
      case 'terminal':
        add(i % 2 ? 'keyboard-typing-steady-medium' : 'keyboard-typing-quick-long', at, 0.6, type);
        add('keyboard-return-soft', at + type, 0.6);
        break;
      case 'search':
        add('keyboard-typing-quick-medium', at, 0.55, type);
        if (s.extras?.length) add('pop-small-in', at + type + 0.1, 0.5);
        break;
      case 'texts':
        if (s.side === 'me') {
          if (i && s.act === 'rethink' && s.extras?.length) {
            const r = rethink(s);
            add('keyboard-typing-quick-medium', at, 0.4, r.typed);
            add('keyboard-typing-steady-medium', at + r.hold, 0.4, r.gone - r.hold);
            add('keyboard-typing-quick-medium', at + r.gone + 0.1, 0.4, r.send - r.gone - 0.1);
          } else if (i) add('keyboard-typing-quick-medium', at, 0.4, sendAt(s, i));
          add('notification-message-out-soft', at + sendAt(s, i), 0.75);
        } else add('notification-message-in-soft', at + sendAt(s, i), 0.75);
        if (s.act === 'heart' || s.act === 'haha') add('pop-small-in', at + reactAt(s, i), 0.55);
        break;
      case 'lockscreen':
        add('notification-message-in-clear', at, 0.7);
        if (i % 2 === 0) add('phone-vibrate-table', at, 0.35, 0.5);
        break;
      case 'receipt':
        add('zip-in-soft', at, 0.6);
        if (i === deck.scenes.length - 1) add('foley-paper-touch', at + 0.6, 0.8);
        break;
      case 'marker':
        add(i % 2 ? 'writing-pencil-write' : 'writing-pen-write', at + 0.1, 0.8, Math.min(1.4, s.seconds * 0.6));
        if (i) add('props-page-turn', at - 0.1, 0.55);
        break;
      case 'sticky':
        add('foley-paper-touch', at, 0.9);
        break;
      case 'quiz':
        if (s.extras?.length) {
          add('swish-soft', at, 0.5);
          add('time-timer', at + 0.6, 0.45, s.seconds * REVEAL_AT - 0.6);
          add('notification-success-soft', at + s.seconds * REVEAL_AT, 0.75);
        } else add('pop-medium-in', at, 0.6);
        break;
      case 'ranking':
        if (i) add(i === deck.scenes.length - 1 ? 'impact-medium-firm' : 'pop-medium-in', at, 0.7);
        break;
      case 'versus':
        add('whoosh-fast-medium', at, 0.5);
        if (s.extras?.length) add('impact-light-firm', at + 0.32, 0.65);
        break;
      case 'slam':
        add(i % 2 ? 'impact-light-firm' : 'impact-medium-firm', at, 0.6);
        break;
      case 'comment':
        add(i ? 'pop-small-in' : 'pop-medium-bubble', at, 0.6);
        break;
      case 'diary':
        if (i) add('pop-small-in', at + (i === 1 ? FIRST_WAIT : 0), 0.55);
        break;
      case 'reviews':
        if (i) {
          add('swish-soft', at, 0.45);
          add('pop-small-in', at + 0.3 + (i === 1 ? FIRST_WAIT : 0), 0.45);
        }
        break;
      case 'switches':
        if (i) add('foley-wood-touch', at + markAt(s, 0), 0.7);
        break;
      case 'post':
        if (i) add('swish-soft', at, 0.55);
        break;
      case 'flap':
        add('time-stopwatch', at, 0.5, Math.min(1, s.seconds * 0.4));
        break;
      case 'magazine':
        if (i) add('props-page-turn', at - 0.05, 0.6);
        break;
      case 'lyrics':
        break;
      default:
        if (i) add(calm ? 'swish-soft' : 'foley-card-touch', at, 0.6);
    }
  });
  return cues;
}

/** A message someone started, thought better of and wrote again: when each part happens. */
export function rethink(scene: TextScene): { typed: number; hold: number; gone: number; send: number } {
  const draft = scene.side === 'me' ? plain(scene.extras?.[0] ?? '') : '';
  const typed = draft ? 0.15 + draft.length / 24 : 0.7;
  const hold = typed + (draft ? 0.4 : 0);
  const gone = hold + (draft ? 0.12 + draft.length / 70 : 0.45);
  return { typed, hold, gone, send: gone + (draft ? 0.55 : 0.6) };
}

/** Text messages: seconds into the scene when the bubble lands (after the dots or typing).
 * The very first message is already there, so the reel opens on something to read. */
export function sendAt(scene: TextScene, index: number): number {
  if (index === 0) return 0;
  if (scene.act === 'rethink') return rethink(scene).send;
  return scene.side === 'me' ? Math.min(0.9, scene.seconds * 0.35) : Math.min(0.75, scene.seconds * 0.3);
}

/** The time on a phone's screen. It differs from reel to reel, but not while a line is typed. */
export function clock(deck: TextDeck, late = false): { hour: number; minute: number } {
  let h = 11;
  for (const c of `${deck.accent}${deck.scenes.length}${plain(deck.scenes[0]?.text ?? '').slice(0, 3)}`) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return { hour: late ? [22, 23, 0, 1, 2, 3][h % 6]! : 8 + (h % 14), minute: Math.floor(h / 97) % 55 };
}
export const clockText = ({ hour, minute }: { hour: number; minute: number }) => `${hour}:${String(minute).padStart(2, '0')}`;

/** Text messages: who is speaking when the chat has several people, or '' in a chat of two. */
export function speakers(deck: TextDeck): string[] {
  const names = deck.scenes.map((s) => (s.side === 'me' ? '' : s.label.trim()));
  return new Set(names.filter(Boolean)).size > 1 ? names.map((n, i) => n || (deck.scenes[i]!.side === 'me' ? '' : deck.title || 'Mum')) : names.map(() => '');
}

/** Diary, reviews and settings: seconds the first entry waits while the heading moves up. */
export const FIRST_WAIT = 0.26;
/** Reviews: how many stars were given, out of five. */
export const stars = (scene: TextScene) => Math.max(0, Math.min(5, parseFloat((scene.extras?.[0] ?? '').replace(/[^\d.]/g, '')) || 1));
/** Settings: whether the switch ends up on. */
export const switchedOn = (scene: TextScene) => !/^\s*(off|no|false|disabled)\b/i.test(scene.extras?.[0] ?? 'on');

/** When a reaction lands on a message: once it has been read. */
export const reactAt = (scene: TextScene, index: number) =>
  Math.min(scene.seconds - 0.45, sendAt(scene, index) + Math.max(0.7, (scene.seconds - sendAt(scene, index)) * 0.6));
/** When a note line is crossed out or ticked: just after it is typed. */
export const markAt = (scene: TextScene, index: number) =>
  Math.min(scene.seconds - 0.4, (index ? typing(scene.text, scene.seconds) : 0) + 0.45);

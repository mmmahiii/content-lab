/** Text reels: one deck (words + look) drawn by one engine, in the live builder and in the
 * finished video, so the preview is the reel. */
import paletteList from './palettes.json';
import screenList from './screens.json';

export type ScreenId =
  | 'paper' | 'notes' | 'texts' | 'lockscreen' | 'search' | 'slam' | 'lyrics' | 'magazine' | 'marker'
  | 'sticky' | 'ranking' | 'receipt' | 'quiz' | 'versus' | 'comment' | 'post' | 'terminal' | 'flap'
  | 'diary' | 'reviews' | 'switches';

export type Backdrop = 'plain' | 'glow' | 'grid' | 'dots' | 'rays' | 'waves' | 'stripes' | 'confetti';
export type Motion = 'calm' | 'snappy' | 'loud';

export interface TextScene {
  layout: string;
  kind: string;
  label: string;
  text: string;
  fixed: boolean;
  seconds: number;
  picture?: string;
  /** Small extra words whose meaning depends on the screen: answers, sides, a price, a sender. */
  extras?: string[];
  /** Text messages: who sends it. */
  side?: 'them' | 'me';
  /** One small thing that happens to this line, the way it would in the real app. */
  act?: Act;
}

export type Act = 'rethink' | 'heart' | 'haha' | 'strike' | 'tick';
/** What can happen in each look, in the builder's words. */
export const ACTS: Partial<Record<ScreenId, { id: Act; label: string }[]>> = {
  texts: [
    { id: 'rethink', label: 'Typed, deleted, typed again' },
    { id: 'heart', label: 'Gets a heart' },
    { id: 'haha', label: 'Gets a "haha"' },
  ],
  notes: [
    { id: 'strike', label: 'Crossed out' },
    { id: 'tick', label: 'Ticked off a list' },
  ],
};

export interface TextDeck {
  name: string;
  direction: string;
  font: string;
  paper: string;
  ink: string;
  accent: string;
  scenes: TextScene[];
  screen?: ScreenId;
  /** Chat name, masthead, shop name, account: whatever the screen's heading is. */
  title?: string;
  backdrop?: Backdrop;
  motion?: Motion;
  sounds?: boolean;
}

export interface TextReelProps {
  deck: TextDeck;
  assetBase: string;
  fps: number;
  [key: string]: unknown;
}

export interface ScreenInfo {
  id: ScreenId;
  name: string;
  hint: string;
  extras: string;
  extras_min: number;
  extras_max: number;
  title: string;
  words: number;
  /** Seconds a new line takes to settle (letters flipping, paper printing) before it can be read. */
  settle: number;
  voice: string;
  /** How to shape the story in this look (read by the writer only). */
  craft: string;
  /** Lettering that suits the look, for giving each reel in a batch its own. */
  fonts: string[];
}
export interface Palette {
  id: string;
  paper: string;
  ink: string;
  accent: string;
}

export const SCREENS = screenList as ScreenInfo[];
export const PALETTES = paletteList as Palette[];
export const BACKDROPS: Backdrop[] = ['plain', 'glow', 'grid', 'dots', 'rays', 'waves', 'stripes', 'confetti'];
/** Screens that draw their own full-screen app, so the backdrop setting has no effect. */
export const OWN_BACKDROP: ScreenId[] = ['notes', 'texts', 'marker', 'post', 'terminal', 'flap', 'versus', 'magazine', 'diary', 'reviews', 'switches'];
/** Screens that look like a real app, so their page is only ever a believable light or dark one. */
export const APP_LOOKS: ScreenId[] = ['notes', 'texts', 'post', 'terminal', 'diary', 'reviews', 'switches'];

/** Fonts offered in the builder: what a deck stores, and the file it is drawn with. */
export const TEXT_FONTS: Record<string, { id: string; weight: number; caps?: boolean }> = {
  Inter: { id: 'inter', weight: 800 },
  Playfair: { id: 'playfair', weight: 800 },
  'Playfair Italic': { id: 'playfair-italic', weight: 800 },
  'DM Serif': { id: 'dm-serif', weight: 400 },
  'Instrument Serif': { id: 'instrument-serif', weight: 400 },
  Fraunces: { id: 'fraunces', weight: 800 },
  Abril: { id: 'abril', weight: 400 },
  Anton: { id: 'anton', weight: 400, caps: true },
  Bebas: { id: 'bebas', weight: 400, caps: true },
  'Archivo Black': { id: 'archivo-black', weight: 400 },
  'Poppins Black': { id: 'poppins-black', weight: 900 },
  Bricolage: { id: 'bricolage', weight: 800 },
  'Space Grotesk': { id: 'space-grotesk', weight: 700 },
  Syne: { id: 'syne', weight: 800 },
  Unbounded: { id: 'unbounded', weight: 800 },
  Bangers: { id: 'bangers', weight: 400, caps: true },
  Shrikhand: { id: 'shrikhand', weight: 400 },
  Caveat: { id: 'caveat', weight: 700 },
  'Permanent Marker': { id: 'permanent-marker', weight: 400 },
  'Special Elite': { id: 'special-elite', weight: 400 },
  VT323: { id: 'vt323', weight: 400 },
  'Space Mono': { id: 'space-mono-bold', weight: 700 },
};

export function screenInfo(id: string | undefined): ScreenInfo {
  return SCREENS.find((s) => s.id === id) ?? SCREENS[0]!;
}

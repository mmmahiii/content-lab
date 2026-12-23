/** Edits the builder makes in one go: a new look for the same words, or new colours. */
import { contrast, isDark } from './kit';
import { APP_LOOKS, PALETTES, screenInfo, type Backdrop, type Palette, type ScreenId, type TextDeck, type TextScene } from './types';

const EXAMPLES: Partial<Record<ScreenId, string[]>> = {
  quiz: ['The right answer', 'A wrong answer', 'Another wrong one'],
  versus: ['This', 'That'],
  receipt: ['£4.00'],
  lockscreen: ['Mum'],
  diary: ['9:00'],
  reviews: ['2', 'Priya'],
  switches: ['On'],
};
/** The first line is a heading in these, so it has no price, time or stars of its own. */
const HEADED: ScreenId[] = ['receipt', 'diary', 'reviews', 'switches'];
/** Fonts that make each look feel like itself, used when a look is picked. */
const FONT: Partial<Record<ScreenId, string>> = {
  notes: 'Inter', texts: 'Inter', lockscreen: 'Inter', search: 'Inter', post: 'Inter', receipt: 'Inter',
  slam: 'Anton', lyrics: 'Poppins Black', magazine: 'DM Serif', marker: 'Caveat', sticky: 'Permanent Marker',
  diary: 'Inter', reviews: 'Inter', switches: 'Inter',
  terminal: 'VT323', flap: 'Bebas', ranking: 'Archivo Black', quiz: 'Bricolage', versus: 'Poppins Black', comment: 'Bricolage',
};
/** Apps are white or dark in real life, so these looks start from a believable page. */
const PAGE: Partial<Record<ScreenId, Pick<TextDeck, 'paper' | 'ink'>>> = {
  notes: { paper: '#fffdf6', ink: '#1b1a17' },
  texts: { paper: '#ffffff', ink: '#101114' },
  post: { paper: '#ffffff', ink: '#0f1115' },
  diary: { paper: '#ffffff', ink: '#15161a' },
  reviews: { paper: '#ffffff', ink: '#15161a' },
  switches: { paper: '#ffffff', ink: '#15161a' },
  terminal: { paper: '#07130d', ink: '#d8ffe6' },
  flap: { paper: '#141518', ink: '#fff4d6' },
};

/** The same words in another look, with that look's own extras filled in as examples. */
export function withScreen<T extends TextDeck>(deck: T, screen: ScreenId): T {
  if ((deck.screen ?? 'paper') === screen) return deck;
  const info = screenInfo(screen);
  const scenes = deck.scenes.map((scene, i): TextScene => {
    const { extras: _extras, side: _side, act: _act, ...rest } = scene;
    // In a chat the label is who is speaking, so it doesn't carry over in either direction.
    const next: TextScene = { ...rest, label: screen === 'texts' || deck.screen === 'texts' ? '' : rest.label };
    // A receipt's first line is its heading; a quiz's last line can be a sign-off.
    const plainLine = (HEADED.includes(screen) && i === 0) || ((screen === 'quiz' || screen === 'versus') && scene.kind === 'cta');
    if (EXAMPLES[screen] && !plainLine) next.extras = [...EXAMPLES[screen]!];
    if (screen === 'texts' && i % 2 === 1) next.side = 'me';
    return next;
  });
  return { ...deck, screen, scenes, font: FONT[screen] ?? deck.font, ...PAGE[screen], title: info.title ? deck.title : '' };
}

export function withPalette<T extends TextDeck>(deck: T, p: Palette): T {
  return { ...deck, paper: p.paper, ink: p.ink, accent: p.accent };
}

const NIGHT = { paper: '#0c0d10', ink: '#f4f4f6' };
const MOVING: Backdrop[] = ['glow', 'grid', 'dots', 'waves', 'rays'];

/** How another reel in the same batch could look. The factory follows the same rules
 * (recoloured() in reels/looks.py): fresh colours, lettering and backdrop, and apps switch
 * between day and night. */
export function variation<T extends TextDeck>(deck: T, turn: number): T {
  if (turn <= 0) return deck;
  const info = screenInfo(deck.screen);
  const app = APP_LOOKS.includes(info.id);
  const flip = app && info.id !== 'terminal' && turn % 2 === 1;
  const day = PAGE[info.id];
  const page = flip ? (isDark(deck.paper) ? day! : NIGHT) : { paper: deck.paper, ink: deck.ink };
  const all = app
    ? PALETTES.filter((p) => contrast(p.accent, page.paper) >= 3).map((p) => ({ ...page, accent: p.accent }))
    : PALETTES.map(({ paper, ink, accent }) => ({ paper, ink, accent }));
  const options = all.filter((c) => c.paper !== deck.paper || c.accent !== deck.accent);
  const colours = options[(turn * 5) % options.length] ?? {};
  const fonts = [deck.font, ...info.fonts.filter((f) => f !== deck.font)];
  const moving = [deck.backdrop, ...MOVING.filter((b) => b !== deck.backdrop)] as Backdrop[];
  return {
    ...deck,
    ...colours,
    ...(info.fonts.length ? { font: fonts[turn % fonts.length]! } : {}),
    ...(deck.backdrop && deck.backdrop !== 'plain' ? { backdrop: moving[turn % moving.length] } : {}),
  };
}

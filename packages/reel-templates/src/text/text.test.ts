import { existsSync, readdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

import { describe, expect, it } from 'vitest';

import {
  contrast,
  PALETTES,
  readingSeconds,
  SCREENS,
  STARTERS,
  TEXT_FONTS,
  variation,
  withScreen,
} from './index';
import { clock, markAt, reactAt, readable, rethink, sendAt, shuffled, soundsOf, speakers, startsOf, totalSeconds, words } from './kit';

const SOUNDS = fileURLToPath(
  new URL('../../../factory/src/content_lab_factory/sounds/sfx_kit', import.meta.url),
);

describe('starters', () => {
  it('cover every look', () => {
    expect(new Set(STARTERS.map((s) => s.deck.screen))).toEqual(new Set(SCREENS.map((s) => s.id)));
  });
  it.each(STARTERS.map((s) => [s.id, s.deck] as const))('%s can be read in time', (_id, deck) => {
    for (const [i, scene] of deck.scenes.entries())
      expect(scene.seconds + 0.1).toBeGreaterThanOrEqual(readingSeconds(scene, deck.screen, i === 0));
    expect(TEXT_FONTS[deck.font]).toBeTruthy();
    expect(contrast(deck.ink, deck.paper)).toBeGreaterThanOrEqual(4.5);
  });
});

it('every colour set has words that are easy to read', () => {
  for (const p of PALETTES) expect(contrast(p.ink, p.paper), p.id).toBeGreaterThanOrEqual(4.5);
  expect(readable('#ffff00', '#ffffff')).toBe('#111111');
  expect(readable('#222222', '#000000')).toBe('#ffffff');
});

it('only plays recordings that exist, inside the reel', () => {
  expect(existsSync(SOUNDS)).toBe(true);
  const files = readdirSync(SOUNDS, { recursive: true }).map((f) =>
    String(f).split(/[\\/]/).pop()!.replace(/\.\w+$/, ''),
  );
  for (const { id, deck } of STARTERS) {
    const cues = soundsOf({ ...deck, sounds: true });
    for (const cue of cues) {
      expect(files, `${id}: ${cue.id}`).toContain(cue.id);
      expect(cue.at).toBeLessThan(totalSeconds(deck));
      expect(cue.seconds ?? 1).toBeGreaterThan(0);
    }
    expect(soundsOf({ ...deck, sounds: false })).toEqual([]);
  }
});

it('reads stars as emphasis and keeps punctuation on its word', () => {
  expect(words('I *never* said, "that*"')).toEqual([
    { text: 'I', em: false },
    { text: 'never', em: true },
    { text: 'said,', em: false },
    { text: '"that"', em: false },
  ]);
  expect(words('so *there*.')[1]).toEqual({ text: 'there.', em: true });
});

it('keeps the words and timing when a look changes', () => {
  const { deck } = STARTERS[0]!;
  for (const screen of SCREENS) {
    const next = withScreen(deck, screen.id);
    expect(next.screen ?? 'paper').toBe(screen.id);
    expect(next.scenes.map((s) => s.text)).toEqual(deck.scenes.map((s) => s.text));
    expect(startsOf(next)).toEqual(startsOf(deck));
    for (const s of next.scenes) expect(s.extras?.length ?? 0).toBeLessThanOrEqual(screen.extras_max);
  }
});

it('shuffles quiz answers the same way every time and keeps the right one marked', () => {
  const scene = { ...STARTERS[0]!.deck.scenes[0]!, extras: ['Right', 'Wrong', 'Also wrong'] };
  expect(shuffled(scene)).toEqual(shuffled(scene));
  expect(shuffled(scene).filter((o) => o.right).map((o) => o.text)).toEqual(['Right']);
});

it('fits second thoughts, reactions and ticks inside their scene', () => {
  for (const { id, deck } of STARTERS) {
    deck.scenes.forEach((scene, i) => {
      if (deck.screen === 'texts') expect(sendAt(scene, i), id).toBeLessThan(scene.seconds - 0.8);
      if (scene.act === 'rethink') {
        const r = rethink(scene);
        expect(r.typed).toBeLessThanOrEqual(r.hold);
        expect(r.hold).toBeLessThan(r.gone);
        expect(r.gone).toBeLessThan(r.send);
      }
      if (scene.act === 'heart' || scene.act === 'haha') expect(reactAt(scene, i)).toBeLessThan(scene.seconds);
      if (scene.act === 'tick' || scene.act === 'strike') expect(markAt(scene, i)).toBeLessThan(scene.seconds - 0.3);
    });
  }
});

it('names people only in a chat with several of them', () => {
  const chat = (id: string) => STARTERS.find((s) => s.id === id)!.deck;
  expect(speakers(chat('group-chat'))).toEqual(['Priya', 'Tom', 'Priya', 'Marcus', '', 'Priya']);
  expect(new Set(speakers(chat('texts')))).toEqual(new Set(['']));
  // Labels from other looks never turn into names.
  expect(withScreen(chat('small-mysteries'), 'texts').scenes.every((s) => !s.label)).toBe(true);
});

it('gives each reel in a batch its own readable look', () => {
  for (const { id, deck } of STARTERS) {
    const batch = [0, 1, 2, 3].map((n) => variation(deck, n));
    expect(batch[0]).toEqual(deck);
    expect(new Set(batch.map((d) => `${d.paper}${d.accent}${d.font}`)).size, id).toBe(4);
    for (const d of batch) {
      expect(contrast(d.ink, d.paper), id).toBeGreaterThanOrEqual(4.5);
      expect(TEXT_FONTS[d.font], d.font).toBeTruthy();
    }
    const { hour, minute } = clock(deck);
    expect(hour >= 0 && hour < 24 && minute >= 0 && minute < 60).toBe(true);
  }
  for (const s of SCREENS) for (const f of s.fonts) expect(TEXT_FONTS[f], f).toBeTruthy();
});

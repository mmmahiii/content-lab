import React, { useEffect, useMemo, useState } from 'react';
import { AbsoluteFill, Audio, continueRender, delayRender, Sequence, useCurrentFrame, type CalculateMetadataFunction } from 'remotion';
import { loadFonts } from '../designed/fonts';
import { clamp01, easeInOut, easeOut } from '../designed/motion';
import { durationFrames, H, soundsOf, startsOf, totalSeconds, W } from './kit';
import { look, type Moment } from './parts';
import { Comment, LockScreen, Notes, Post, Search, Texts } from './screens-app';
import { Diary, Reviews, Switches } from './screens-life';
import { Flap, Lyrics, Magazine, Marker, Paper, Quiz, Ranking, Receipt, Slam, Sticky, Terminal, Versus } from './screens-print';
import { TEXT_FONTS, type ScreenId, type TextDeck, type TextReelProps } from './types';

const VIEWS: Record<ScreenId, React.FC<Moment>> = {
  paper: Paper, notes: Notes, texts: Texts, lockscreen: LockScreen, search: Search, slam: Slam, lyrics: Lyrics, magazine: Magazine, marker: Marker,
  sticky: Sticky, ranking: Ranking, receipt: Receipt, quiz: Quiz, versus: Versus, comment: Comment, post: Post, terminal: Terminal, flap: Flap,
  diary: Diary, reviews: Reviews, switches: Switches,
};

/** Screens where a new scene is a new page, and how the page changes. */
const TURN: Partial<Record<ScreenId, 'slide' | 'push' | 'over'>> = { paper: 'push', quiz: 'slide', magazine: 'push', versus: 'over' };

/** Fonts beyond the deck's own that some screens are drawn with. */
const EXTRA: Partial<Record<ScreenId, string[]>> = {
  marker: ['caveat'], sticky: ['permanent-marker'], ranking: ['archivo-black'], versus: ['archivo-black'], receipt: ['space-mono', 'space-mono-bold'],
  terminal: ['vt323'], flap: ['barlow-condensed'], magazine: ['instrument-serif'], paper: ['abril'],
};

export function fontIds(deck: TextDeck): string[] {
  return ['inter', (TEXT_FONTS[deck.font] ?? TEXT_FONTS.Inter!).id, ...(EXTRA[deck.screen ?? 'paper'] ?? [])];
}

function useFontsReady(base: string, ids: string): boolean {
  const [ready, setReady] = useState('');
  const [handle] = useState(() => delayRender('Loading fonts'));
  useEffect(() => {
    let live = true;
    loadFonts(base, ids.split(',')).then(() => {
      if (live) setReady(ids);
      continueRender(handle);
    });
    return () => {
      live = false;
    };
  }, [base, ids, handle]);
  return ready === ids;
}

export const TextReel: React.FC<TextReelProps> = ({ deck, assetBase, fps }) => {
  const frame = useCurrentFrame();
  const ready = useFontsReady(assetBase, fontIds(deck).join(','));
  const starts = useMemo(() => startsOf(deck), [deck]);
  const cues = useMemo(() => soundsOf(deck), [deck]);
  const t = frame / fps;
  let index = 0;
  starts.forEach((at, i) => {
    if (t >= at - 0.001) index = i;
  });
  const style = look(deck);
  const kind = deck.screen ?? 'paper';
  const View = VIEWS[kind] ?? Paper;
  const at = (i: number, s: number): Moment => ({ ...style, deck, scene: deck.scenes[i]!, index: i, t, s, starts, total: totalSeconds(deck) });
  const s = t - starts[index]!;
  const turn = index ? TURN[kind] : undefined;
  const p = clamp01(s / 0.34);
  const leaving = turn && p < 1;
  const e = easeInOut(p);
  const up = turn === 'push' && deck.scenes[index]!.layout !== 'split';
  const coming: React.CSSProperties = !leaving || turn === 'over' ? {} : { transform: up ? `translateY(${(1 - e) * H}px)` : `translateX(${(1 - e) * W}px)` };
  const going: React.CSSProperties = !leaving || turn === 'over' ? {} : { transform: up ? `translateY(${-e * H * 0.5}px)` : `translateX(${-e * W * 0.5}px)`, filter: `brightness(${1 - 0.25 * easeOut(p)})` };
  return (
    <AbsoluteFill style={{ background: deck.paper, overflow: 'hidden' }}>
      {ready ? (
        <>
          {leaving ? (
            <AbsoluteFill style={going}>
              <View {...at(index - 1, deck.scenes[index - 1]!.seconds + s)} />
            </AbsoluteFill>
          ) : null}
          <AbsoluteFill style={coming}>
            <View {...at(index, s)} />
          </AbsoluteFill>
        </>
      ) : null}
      {cues.map((c, i) => (
        <Sequence key={`${c.id}${i}`} from={Math.round(c.at * fps)} durationInFrames={Math.max(2, Math.round((c.seconds ?? 1.5) * fps))} layout="none">
          <Audio src={`${assetBase}/sounds/${c.id}.ogg`} volume={c.volume} />
        </Sequence>
      ))}
    </AbsoluteFill>
  );
};

export const textMetadata: CalculateMetadataFunction<TextReelProps> = ({ props }) => ({
  durationInFrames: durationFrames(props.deck, props.fps),
  fps: props.fps,
  width: W,
  height: H,
});

'use client';

import { Player, Thumbnail, type PlayerRef } from '@remotion/player';
import {
  forwardRef,
  memo,
  useEffect,
  useImperativeHandle,
  useMemo,
  useRef,
  type MouseEvent,
} from 'react';

import {
  durationFrames,
  startsOf,
  TextReel,
  type TextDeck,
} from '@content-lab/reel-templates/text';

import { FACTORY_BASE } from '@/lib/factory';

export const FPS = 30;
const ASSETS = `${FACTORY_BASE}/builder/assets`;
const SIZE = { compositionWidth: 1080, compositionHeight: 1920, fps: FPS };

export interface ReelViewHandle {
  play: () => void;
  pause: () => void;
  /** Jump to `share` (0 to 1) of the way through a scene. */
  show: (scene: number, share: number) => void;
}

/** The finished reel, playing live: the same drawing code that makes the video. */
export const ReelView = forwardRef<
  ReelViewHandle,
  {
    deck: TextDeck;
    muted: boolean;
    onScene: (scene: number) => void;
    onPlaying: (playing: boolean) => void;
    /** Someone touched the words: which scene's (if the look shows several), and how far down
     * the picture, from 0 to 1. */
    onTap?: (scene: number | null, y: number) => void;
  }
>(function ReelView({ deck, muted, onScene, onPlaying, onTap }, ref) {
  const player = useRef<PlayerRef>(null);
  const latest = useRef({ deck, onScene, onPlaying });
  latest.current = { deck, onScene, onPlaying };
  const inputProps = useMemo(() => ({ deck, assetBase: ASSETS, fps: FPS }), [deck]);

  useImperativeHandle(
    ref,
    () => ({
      play: () => player.current?.play(),
      pause: () => player.current?.pause(),
      show: (scene, share) => {
        const now = latest.current.deck;
        const at = startsOf(now)[scene] ?? 0;
        const frame = Math.round((at + (now.scenes[scene]?.seconds ?? 0) * share) * FPS);
        player.current?.seekTo(Math.min(frame, durationFrames(now, FPS) - 1));
      },
    }),
    [],
  );
  useEffect(() => {
    const p = player.current;
    if (!p) return;
    const frame = (e: { detail: { frame: number } }) => {
      const t = e.detail.frame / FPS;
      let scene = 0;
      startsOf(latest.current.deck).forEach((at, i) => {
        if (t >= at - 0.001) scene = i;
      });
      latest.current.onScene(scene);
    };
    const on = () => latest.current.onPlaying(true);
    const off = () => latest.current.onPlaying(false);
    p.addEventListener('frameupdate', frame);
    p.addEventListener('play', on);
    p.addEventListener('pause', off);
    return () => {
      p.removeEventListener('frameupdate', frame);
      p.removeEventListener('play', on);
      p.removeEventListener('pause', off);
    };
  }, []);
  useEffect(() => {
    if (muted) player.current?.mute();
    else player.current?.unmute();
  }, [muted]);

  const tap = (e: MouseEvent<HTMLDivElement>) => {
    const line = (e.target as Element).closest('[data-scene]');
    const box = e.currentTarget.getBoundingClientRect();
    const at = line ? line.getBoundingClientRect().top : e.clientY - 30;
    onTap?.(line ? Number(line.getAttribute('data-scene')) : null, (at - box.top) / box.height);
  };
  return (
    // The same words can be edited with a keyboard in the scene card, so this is only a shortcut.
    // eslint-disable-next-line jsx-a11y/click-events-have-key-events, jsx-a11y/no-static-element-interactions
    <div className="h-full w-full cursor-text" onClick={onTap && tap}>
      <Player
        ref={player}
        component={TextReel}
        inputProps={inputProps}
        durationInFrames={durationFrames(deck, FPS)}
        {...SIZE}
        loop
        autoPlay
        initiallyMuted
        controls={false}
        clickToPlay={false}
        doubleClickToFullscreen={false}
        spaceKeyToPlayOrPause={false}
        numberOfSharedAudioTags={14}
        acknowledgeRemotionLicense
        style={{ width: '100%', height: '100%' }}
      />
    </div>
  );
});

/** One still of a deck, late enough in a scene to show it at its fullest. */
export const ReelThumb = memo(function ReelThumb({
  deck,
  scene,
}: {
  deck: TextDeck;
  scene?: number;
}) {
  const inputProps = useMemo(() => ({ deck, assetBase: ASSETS, fps: FPS }), [deck]);
  const at = Math.min(scene ?? bestScene(deck), deck.scenes.length - 1);
  const frame = Math.round((startsOf(deck)[at]! + deck.scenes[at]!.seconds * 0.92) * FPS);
  return (
    <Thumbnail
      component={TextReel}
      inputProps={inputProps}
      durationInFrames={durationFrames(deck, FPS)}
      frameToDisplay={Math.min(frame, durationFrames(deck, FPS) - 1)}
      {...SIZE}
      style={{ width: '100%', aspectRatio: '9 / 16' }}
    />
  );
});

const FILLS_UP = [
  'notes',
  'texts',
  'lockscreen',
  'ranking',
  'receipt',
  'terminal',
  'diary',
  'reviews',
  'switches',
  'sticky',
  'post',
];
/** Looks that build up are best seen near the end; the rest by their opening line. */
export function bestScene(deck: TextDeck): number {
  if (deck.screen === 'comment') return Math.min(1, deck.scenes.length - 1);
  return FILLS_UP.includes(deck.screen ?? '') ? deck.scenes.length - 1 : 0;
}

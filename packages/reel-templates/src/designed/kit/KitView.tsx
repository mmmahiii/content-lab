/** A reel drawn by parts that were written for its style (studio/kitmaker.py), on one canvas. */
import React, { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { AbsoluteFill, continueRender, delayRender } from 'remotion';
import { ARABIC, clampWeight, cssFamily } from '../fonts';
import { FRAME_H, FRAME_W } from '../schema';
import { play, ready } from './play';
import type { ReelKit } from './types';

const family = (font: string) =>
  cssFamily(font).replace(', sans-serif', `, "cl-${ARABIC}", sans-serif`);

function usePictures(art: Record<string, string> | undefined) {
  const [found, setFound] = useState<Map<string, CanvasImageSource> | null>(null);
  const [handle] = useState(() => delayRender('Loading the drawings of this reel'));
  useEffect(() => {
    Promise.all(
      Object.entries(art ?? {}).map(
        ([key, svg]) =>
          new Promise<[string, CanvasImageSource] | null>((done) => {
            const img = new Image();
            img.onload = () => done([key, img]);
            img.onerror = () => done(null);
            img.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
          }),
      ),
    ).then((all) => setFound(new Map(all.filter((a) => a !== null))));
  }, [art]);
  useEffect(() => {
    if (found) continueRender(handle);
  }, [found, handle]);
  return found;
}

export const KitView: React.FC<{
  kit: ReelKit;
  t: number;
  seconds: number;
  handle?: string;
  back?: string;
}> = ({ kit, t, seconds, handle, back }) => {
  const canvas = useRef<HTMLCanvasElement>(null);
  const pictures = usePictures(kit.art);
  const made = useMemo(() => {
    try {
      return ready(kit);
    } catch (e) {
      console.error(`kit: ${String(e)}`);
      return null;
    }
  }, [kit]);
  useLayoutEffect(() => {
    const ctx = canvas.current?.getContext('2d');
    if (!ctx || !made || !pictures) return;
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, FRAME_W, FRAME_H);
    play(
      made,
      kit,
      { ctx, family, weight: clampWeight, fonts: kit.fonts, pictures },
      { t, seconds, handle: handle && !handle.startsWith('@') ? `@${handle}` : handle },
      { text: () => undefined, wrong: (part, e) => console.error(`kit ${part}: ${e.message}`) },
    );
  }, [made, pictures, kit, t, seconds, handle]);
  return (
    <AbsoluteFill style={{ background: back ?? '#000000' }}>
      <canvas ref={canvas} width={FRAME_W} height={FRAME_H} style={{ width: '100%', height: '100%' }} />
    </AbsoluteFill>
  );
};

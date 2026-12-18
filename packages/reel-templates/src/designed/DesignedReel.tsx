import { CardView, ChartView } from './Screens';
import { StickerView } from './Stickers';
import { WordWallView } from './WordWall';
import { CharacterView } from './Character';
/** The designed reel composition: renders an art director's scene document frame by frame. */
import React, { useEffect, useState } from 'react';
import { AbsoluteFill, continueRender, delayRender, Sequence, useCurrentFrame, type CalculateMetadataFunction } from 'remotion';
import { loadFonts } from './fonts';
import { clamp01, easeInOut, easeOut, rng } from './motion';
import {
  BackgroundView,
  ChatView,
  CounterView,
  Furniture,
  ListView,
  MediaLayerView,
  NoteView,
  ShapeView,
  SvgView,
  Texture,
} from './Pieces';
import type { DesignedReelProps, Layer, Scene, Transition } from './schema';
import { TextLayerView } from './Text';
import { AtmosphereView } from './Worlds';

const TRANSITION_S = 0.4;

function fontsOf(props: DesignedReelProps): string[] {
  // Fonts the drawn places use for their own signs and menus.
  const ids: string[] = ['caveat', 'bungee'];
  for (const s of props.scenes) {
    for (const l of s.layers) {
      if ('font' in l && l.font) ids.push(l.font);
      if (l.kind === 'text' && l.emphasis_font) ids.push(l.emphasis_font);
    }
  }
  // Chats, notes, lists and furniture use these.
  return [...ids, 'kalam', 'caveat', 'vt323', 'special-elite', 'space-mono', 'space-mono-bold', 'permanent-marker', 'dm-sans', 'manrope', 'space-grotesk', 'archivo-black', 'playfair-italic', 'playfair', 'inter'];
}

function useFonts(props: DesignedReelProps) {
  const [handle] = useState(() => delayRender('Loading reel fonts'));
  useEffect(() => {
    loadFonts(props.assetBase, fontsOf(props)).then(() => continueRender(handle));
  }, [handle, props]);
}

export function sceneStarts(scenes: Scene[], fps: number): number[] {
  const out: number[] = [];
  let f = 0;
  for (const s of scenes) {
    out.push(f);
    f += Math.max(1, Math.round(s.seconds * fps));
  }
  return out;
}

function transitionStyle(kind: Transition | undefined, p: number, seed: number): React.CSSProperties | null {
  if (!kind || kind === 'cut' || p >= 1) return null;
  const e = easeInOut(p);
  const o = easeOut(p);
  switch (kind) {
    case 'fade':
      return { opacity: e };
    case 'flash':
      return { filter: `brightness(${1 + 3 * (1 - o)})` };
    case 'dip-black':
      return { opacity: clamp01((p - 0.4) / 0.6) };
    case 'slide-left':
      return { transform: `translateX(${(1 - o) * 100}%)` };
    case 'slide-up':
      return { transform: `translateY(${(1 - o) * 100}%)` };
    case 'push-left':
      return { transform: `translateX(${(1 - e) * 100}%)` };
    case 'zoom-in':
      return { transform: `scale(${0.3 + 0.7 * o})`, opacity: clamp01(p * 2.5) };
    case 'zoom-out':
      return { transform: `scale(${2.2 - 1.2 * o})`, opacity: clamp01(p * 2) };
    case 'whip':
      return { transform: `translateX(${(1 - o) * 110}%) skewX(${-20 * (1 - o)}deg)`, filter: `blur(${30 * (1 - o)}px)` };
    case 'wipe':
      return { clipPath: `inset(0 ${(1 - e) * 100}% 0 0)` };
    case 'iris':
      return { clipPath: `circle(${e * 120}% at 50% 50%)` };
    case 'shutter':
      return { clipPath: `inset(${(1 - e) * 50}% 0 ${(1 - e) * 50}% 0)` };
    case 'glitch': {
      const r = rng(Math.floor(p * 12) + seed);
      return { opacity: r() > 0.35 || p > 0.8 ? 1 : 0, transform: `translateX(${(r() - 0.5) * 80 * (1 - p)}px)`, filter: `hue-rotate(${r() * 180 * (1 - p)}deg)` };
    }
    case 'spin':
      return { transform: `rotate(${-90 * (1 - o)}deg) scale(${0.5 + 0.5 * o})`, opacity: clamp01(p * 2) };
    case 'blinds': {
      const bands = 8;
      const parts = Array.from({ length: bands }, (_, i) => {
        const top = (100 / bands) * i;
        const h = (100 / bands) * e;
        return `0% ${top}%, 100% ${top}%, 100% ${top + h}%, 0% ${top + h}%, 0% ${top}%`;
      });
      return { clipPath: `polygon(evenodd, ${parts.join(', ')})` };
    }
    case 'diagonal':
      return { clipPath: `polygon(0 0, ${e * 200}% 0, ${e * 200 - 100}% 100%, 0 100%)` };
    case 'circle-burst':
      return { clipPath: `circle(${o * 130}% at 50% 62%)` };
    default:
      return null;
  }
}

function sceneCamera(kind: string | undefined, t: number, seconds: number): string | undefined {
  const p = clamp01(t / Math.max(0.1, seconds));
  switch (kind) {
    case 'push':
      return `scale(${1 + 0.06 * p})`;
    case 'pull':
      return `scale(${1.07 - 0.06 * p})`;
    case 'drift':
      return `translate(${-14 * p}px, ${-8 * p}px) scale(1.02)`;
    case 'shake': {
      const r = rng(Math.floor(t * 20));
      return t < 0.4 ? `translate(${(r() - 0.5) * 24 * (1 - t / 0.4)}px, ${(r() - 0.5) * 24 * (1 - t / 0.4)}px)` : undefined;
    }
    case 'tilt':
      return `perspective(1600px) rotateX(${4 - 8 * p}deg) scale(1.05)`;
    case 'spin-slow':
      return `rotate(${-1.5 + 3 * p}deg) scale(1.06)`;
    case 'punch': {
      // Quick punch-ins on a beat, like an edit cut to music.
      const beat = (t % 0.8) / 0.8;
      return `scale(${1.0 + 0.07 * Math.max(0, 1 - beat * 5)})`;
    }
    case 'handheld':
      return `translate(${Math.sin(t * 1.7) * 6 + Math.sin(t * 4.3) * 3}px, ${Math.cos(t * 1.3) * 5 + Math.sin(t * 5.1) * 2}px) rotate(${Math.sin(t * 0.9) * 0.4}deg) scale(1.04)`;
    case 'bounce-beat':
      return `scale(${1 + 0.02 * Math.abs(Math.sin(t * Math.PI * 2))})`;
    default:
      return undefined;
  }
}

const LayerView: React.FC<{ layer: Layer; t: number; seconds: number; index: number; props: DesignedReelProps; frame: number }> = ({ layer, t, seconds, index, props, frame }) => {
  switch (layer.kind) {
    case 'text':
      return <TextLayerView layer={layer} t={t} sceneSeconds={seconds} index={index} />;
    case 'shape':
      return <ShapeView layer={layer} t={t} sceneSeconds={seconds} index={index} />;
    case 'svg':
      return <SvgView layer={layer} t={t} sceneSeconds={seconds} index={index} frame={frame} />;
    case 'chat':
      return <ChatView layer={layer} t={t} sceneSeconds={seconds} index={index} />;
    case 'sticker':
      return <StickerView layer={layer} t={t} sceneSeconds={seconds} index={index} seed="r" />;
    case 'card':
      return <CardView layer={layer} t={t} sceneSeconds={seconds} index={index} />;
    case 'chart':
      return <ChartView layer={layer} t={t} sceneSeconds={seconds} index={index} />;
    case 'note':
      return <NoteView layer={layer} t={t} sceneSeconds={seconds} index={index} />;
    case 'list':
      return <ListView layer={layer} t={t} sceneSeconds={seconds} index={index} />;
    case 'counter':
      return <CounterView layer={layer} t={t} sceneSeconds={seconds} index={index} />;
    case 'wordwall':
      return <WordWallView layer={layer} t={t} sceneSeconds={seconds} index={index} />;
    case 'character':
      return <CharacterView layer={layer} t={t} sceneSeconds={seconds} index={index} />;
    case 'media':
      return <MediaLayerView layer={layer} media={props.media} base={props.assetBase} t={t} sceneSeconds={seconds} index={index} />;
    default:
      return null;
  }
};

const SceneView: React.FC<{ scene: Scene; index: number; props: DesignedReelProps }> = ({ scene, index, props }) => {
  const frame = useCurrentFrame();
  const t = frame / props.fps;
  const seconds = scene.seconds;
  const trans = index > 0 ? transitionStyle(scene.transition, t / TRANSITION_S, index) : null;
  const cam = sceneCamera(scene.camera, t, seconds);
  const seed = `s${index}`;
  return (
    <AbsoluteFill style={{ overflow: 'hidden', ...trans }}>
      <AbsoluteFill style={{ transform: cam }}>
        <BackgroundView bg={scene.background} media={props.media} base={props.assetBase} t={t} seconds={seconds} seed={seed} palette={props.direction.palette} />
        {(scene.atmosphere ?? []).map((a, i) => (
          <AtmosphereView key={`a${i}`} kind={a.kind} t={t} seed={`${seed}${i}`} intensity={a.intensity ?? 0.6} color={a.color} sceneSeconds={seconds} />
        ))}
        {scene.tint ? <AbsoluteFill style={{ background: scene.tint, mixBlendMode: 'soft-light' }} /> : null}
        {scene.layers.map((layer, i) => (
          <LayerView key={i} layer={layer} t={t} seconds={seconds} index={i + index * 31} props={props} frame={frame} />
        ))}
      </AbsoluteFill>
      {scene.transition === 'flash' && index > 0 && t < 0.2 ? <AbsoluteFill style={{ background: '#fff', opacity: 1 - t / 0.2 }} /> : null}
      {scene.transition === 'dip-black' && index > 0 && t < TRANSITION_S ? <AbsoluteFill style={{ background: '#000', opacity: 1 - clamp01(t / TRANSITION_S) }} /> : null}
    </AbsoluteFill>
  );
};

export const DesignedReel: React.FC<DesignedReelProps> = (props) => {
  useFonts(props);
  const frame = useCurrentFrame();
  const starts = sceneStarts(props.scenes, props.fps);
  const tail = Math.round(TRANSITION_S * props.fps);
  let current = 0;
  starts.forEach((s, i) => {
    if (frame >= s) current = i;
  });
  return (
    <AbsoluteFill style={{ background: props.direction.palette[0] ?? '#000' }}>
      {props.scenes.map((scene, i) => {
        const len = Math.max(1, Math.round(scene.seconds * props.fps));
        const next = props.scenes[i + 1];
        // Keep a scene on screen under the next one while the next one transitions in.
        const extra = next && next.transition && next.transition !== 'cut' ? tail : 0;
        return (
          <Sequence key={i} from={starts[i]} durationInFrames={len + extra} layout="none">
            <SceneView scene={scene} index={i} props={props} />
          </Sequence>
        );
      })}
      <Texture kind={props.direction.texture} frame={frame} />
      <Furniture
        kind={props.direction.furniture}
        progress={frame / Math.max(1, props.durationInFrames)}
        palette={props.direction.palette}
        handle={props.direction.handle}
        frame={frame}
        scene={current}
        scenes={props.scenes.length}
      />
    </AbsoluteFill>
  );
};

export const designedMetadata: CalculateMetadataFunction<DesignedReelProps> = ({ props }) => ({
  durationInFrames: props.durationInFrames,
  fps: props.fps,
  width: props.width,
  height: props.height,
});

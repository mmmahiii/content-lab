import { CardView, ChartView } from './Screens';
import { StickerView } from './Stickers';
import { AnimalView } from './Animals';
import { WordWallView } from './WordWall';
import { CharacterView } from './Character';
import { CaptionsView } from './Captions';
import { ExplainView } from './Explain';
import { KitView } from './kit/KitView';
import { NeonView } from './Neon';
import { DAYLIGHT } from './toon/rig';
import { inPlace, isStaged, StageView } from './toon/Stage';
/** The designed reel composition: renders an art director's scene document frame by frame. */
import { roofed } from './toon/Places';
import React, { useEffect, useState } from 'react';
import {
  AbsoluteFill,
  continueRender,
  delayRender,
  OffthreadVideo,
  Sequence,
  useCurrentFrame,
  type CalculateMetadataFunction,
} from 'remotion';
import { ARABIC, loadFonts } from './fonts';
import { CRT_EDGES, drawGrain, FILM_GRAIN, fogBank } from './grain';
import { backOut, clamp01, easeInOut, easeOut, lifecycle, rng } from './motion';
import {
  BackgroundView,
  ChatView,
  CounterView,
  FrontView,
  Furniture,
  ListView,
  MediaLayerView,
  NoteView,
  ShapeView,
  SvgView,
  Texture,
} from './Pieces';
import type {
  CaptionsLayer,
  CharacterLayer,
  DesignedReelProps,
  ExplainLayer,
  Layer,
  NeonLayer,
  Scene,
  Transition,
} from './schema';
import { drawnStyle } from './colours';
import { artTime, Drawn, grainOf, Medium, StyleContext, StyleDefs } from './Style';
import { FinishContext, Lit } from './light/Lit';
import { finishOf, marksAt, styleAt } from './light/quality';
import { TextLayerView } from './Text';
import { AtmosphereView } from './Worlds';

const TRANSITION_S = 0.4;

function fontsOf(props: DesignedReelProps): string[] {
  if (props.direction.kit) return [...props.direction.kit.fonts, ARABIC];
  if (props.scenes.length && props.scenes.every((s) => s.layers.every((l) => l.kind === 'neon')))
    return [
      'inter',
      'instrument-serif-italic',
      'barlow-condensed',
      ...Object.values(props.direction.look?.types ?? {}).map((k) => k.font),
    ];
  // Fonts the drawn places use for their own signs and menus.
  const ids: string[] = ['caveat', 'bungee'];
  for (const s of props.scenes) {
    for (const l of s.layers) {
      if ('font' in l && l.font) ids.push(l.font);
      if (l.kind === 'text' && l.emphasis_font) ids.push(l.emphasis_font);
    }
  }
  // Chats, notes, lists and furniture use these.
  return [
    ...ids,
    'kalam',
    'caveat',
    'vt323',
    'special-elite',
    'space-mono',
    'space-mono-bold',
    'permanent-marker',
    'dm-sans',
    'manrope',
    'space-grotesk',
    'archivo-black',
    'playfair-italic',
    'playfair',
    'inter',
  ];
}

/** Words are measured to fit, so nothing is laid out before their fonts are here: the first frame
 * of every tab, the reel's opening one among them, used to wrap its title for another font. */
function useAssets(props: DesignedReelProps): boolean {
  const [ready, setReady] = useState(false);
  const [handle] = useState(() => delayRender('Loading reel fonts and paper grain'));
  useEffect(() => {
    const fog = props.scenes.flatMap((s) =>
      (s.atmosphere ?? []).filter((a) => a.kind === 'fog').map((a) => fogBank(a.color)),
    );
    const grain = [
      ...(['grain', 'dust'].includes(props.direction.texture ?? '') ? FILM_GRAIN : []),
      ...(props.direction.texture === 'crt' ? [CRT_EDGES] : []),
      ...grainOf(props.direction.style ?? {}),
      ...fog,
    ];
    Promise.all([loadFonts(props.assetBase, fontsOf(props)), drawGrain(grain)]).then(() =>
      setReady(true),
    );
  }, [handle, props]);
  useEffect(() => {
    if (ready) continueRender(handle);
  }, [handle, ready]);
  return ready;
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

function circlePath(cx: number, cy: number, r: number): string {
  if (r <= 0) return '';
  return `M ${cx - r} ${cy} a ${r} ${r} 0 1 0 ${2 * r} 0 a ${r} ${r} 0 1 0 ${-2 * r} 0 Z`;
}

function transitionStyle(
  kind: Transition | undefined,
  p: number,
  seed: number,
): React.CSSProperties | null {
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
      return {
        transform: `translateX(${(1 - o) * 110}%) skewX(${-20 * (1 - o)}deg)`,
        filter: `blur(${30 * (1 - o)}px)`,
      };
    case 'wipe':
      return { clipPath: `inset(0 ${(1 - e) * 100}% 0 0)` };
    case 'iris':
      return { clipPath: `circle(${e * 120}% at 50% 50%)` };
    case 'shutter':
      return { clipPath: `inset(${(1 - e) * 50}% 0 ${(1 - e) * 50}% 0)` };
    case 'glitch': {
      const r = rng(Math.floor(p * 12) + seed);
      return {
        opacity: r() > 0.35 || p > 0.8 ? 1 : 0,
        transform: `translateX(${(r() - 0.5) * 80 * (1 - p)}px)`,
        filter: `hue-rotate(${r() * 180 * (1 - p)}deg)`,
      };
    }
    case 'spin':
      return {
        transform: `rotate(${-90 * (1 - o)}deg) scale(${0.5 + 0.5 * o})`,
        opacity: clamp01(p * 2),
      };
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
    // 3D: the new scene turns into view like a card, a cube face or a door.
    case 'flip':
      return {
        transform: `perspective(2200px) rotateY(${-90 * (1 - o)}deg)`,
        opacity: p < 0.02 ? 0 : 1,
      };
    case 'cube':
      return {
        transform: `perspective(2400px) translateX(${(1 - e) * 100}%) rotateY(${70 * (1 - e)}deg)`,
        transformOrigin: 'left center',
      };
    case 'swing':
      return {
        transform: `perspective(1800px) rotateX(${-95 * (1 - backOut(p))}deg)`,
        transformOrigin: 'top center',
      };
    case 'fold':
      return {
        transform: `perspective(2000px) rotateY(${110 * (1 - o)}deg)`,
        transformOrigin: 'right center',
        filter: `brightness(${0.5 + 0.5 * o})`,
      };
    case 'squash':
      return { transform: `scale(${1 + 0.25 * (1 - o)}, ${o})`, transformOrigin: 'center bottom' };
    case 'zoom-blur':
      return {
        transform: `scale(${1 + 0.6 * (1 - o)})`,
        filter: `blur(${24 * (1 - o)}px)`,
        opacity: clamp01(p * 3),
      };
    case 'bubbles': {
      const spots = [
        [20, 25],
        [75, 18],
        [50, 55],
        [15, 80],
        [82, 78],
        [45, 92],
      ];
      return {
        clipPath: `path('${spots.map(([x, y], i) => circlePath((x! / 100) * 1080, (y! / 100) * 1920, Math.max(0, e * 1.4 - i * 0.06) * 900)).join(' ')}')`,
      };
    }
    case 'stripes': {
      const n = 6;
      const parts = Array.from({ length: n }, (_, i) => {
        const k = clamp01(e * 1.6 - i * 0.12);
        const x0 = (100 / n) * i;
        const w = (100 / n) * k;
        return `${x0}% 0%, ${x0 + w}% 0%, ${x0 + w}% 100%, ${x0}% 100%, ${x0}% 0%`;
      });
      return { clipPath: `polygon(evenodd, ${parts.join(', ')})` };
    }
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
      return t < 0.4
        ? `translate(${(r() - 0.5) * 24 * (1 - t / 0.4)}px, ${(r() - 0.5) * 24 * (1 - t / 0.4)}px)`
        : undefined;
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
    case 'orbit':
      return `perspective(2000px) rotateY(${Math.sin(t * 0.8) * 7}deg) rotateX(${Math.cos(t * 0.6) * 3}deg) scale(1.2)`;
    case 'float3d':
      return `perspective(2400px) rotateX(${Math.sin(t * 0.7) * 4}deg) rotateY(${Math.cos(t * 0.5) * 5}deg) translateY(${Math.sin(t * 1.1) * 8}px) scale(1.18)`;
    case 'crash-zoom':
      return `scale(${1 + 0.35 * (1 - easeOut(clamp01(t / 0.35)))})`;
    case 'dolly':
      return `perspective(${2400 - 1400 * p}px) translateZ(${120 * p}px)`;
    case 'whip-pan':
      return t < 0.3
        ? `translateX(${-(1 - easeOut(t / 0.3)) * 260}px) skewX(${(1 - t / 0.3) * 8}deg)`
        : undefined;
    case 'bounce-beat':
      return `scale(${1 + 0.02 * Math.abs(Math.sin(t * Math.PI * 2))})`;
    default:
      return undefined;
  }
}

const FIGURES = new Set<string>(['character', 'animal']);
/** Drawn things a visual style redraws; words, chats and charts keep their own look. */
const ART = new Set<string>(['character', 'animal', 'svg', 'sticker', 'shape']);

function luminance(hex: string | undefined): number | null {
  const m = /^#([0-9a-f]{6}|[0-9a-f]{3})/i.exec(hex ?? '');
  if (!m) return null;
  const h =
    m[1].length === 3
      ? m[1]
          .split('')
          .map((c) => c + c)
          .join('')
      : m[1];
  const ch = [0, 2, 4]
    .map((k) => parseInt(h.slice(k, k + 2), 16) / 255)
    .map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2];
}

/** The colour that sets a line of text off best: the scene's or reel's colour with the most
 * contrast against the text itself, falling back to near-black or near-white. */
function backingFor(text: string | undefined, choices: string[]): string {
  const lt = luminance(text) ?? 1;
  const ratio = (c: string) => {
    const lc = luminance(c);
    if (lc === null) return 0;
    return (Math.max(lt, lc) + 0.05) / (Math.min(lt, lc) + 0.05);
  };
  const best = [...choices, lt > 0.4 ? '#0b0b0b' : '#f7f7f2'].reduce((a, b) =>
    ratio(b) > ratio(a) ? b : a,
  );
  return best;
}

/** Shot sizes on the drawn cast: a close-up holds on the face, a reaction-zoom snaps in on
 * the turn (like a sitcom cut to someone's reaction). */
function closeUp(scene: Scene, t: number): { transform: string; origin: string; k: number } | null {
  if (scene.camera !== 'close-up' && scene.camera !== 'reaction-zoom') return null;
  const who = scene.layers.find((l) => FIGURES.has(l.kind)) as
    { x: number; y: number; w?: number; h?: number; kind: string } | undefined;
  if (!who) return null;
  const w = who.w ?? 400;
  const h = who.kind === 'character' ? (who.h ?? 820) : w * 0.8; // animals are drawn w x 0.8w
  const fx = who.x + w / 2;
  const fy = who.y + h * (who.kind === 'character' ? 0.24 : 0.4);
  if (!Number.isFinite(fx) || !Number.isFinite(fy)) return null;
  const p = clamp01(t / Math.max(0.1, scene.seconds));
  // A character close-up frames head and shoulders, cutting at the chest. (At 2.1x the frame
  // edge fell across the shins, the classic awkward crop.)
  const full = who.kind === 'character' ? 3.0 : 1.8;
  // How far in we are (0 = wide, 1 = full close-up).
  const k = scene.camera === 'close-up' ? 1 : t < 0.35 ? 0 : easeOut(clamp01((t - 0.35) / 0.18));
  const zoom = 1 + (full - 1) * k + (scene.camera === 'close-up' ? 0.08 * p : 0);
  // Where the face ends up: centred, in the lower-middle, clear of the words up top, and
  // never so far that the edge of the scene shows.
  const clampTo = (want: number, focus: number, size: number) =>
    Math.min(zoom * focus, Math.max(size - zoom * (size - focus), want));
  const goX = clampTo(540, fx, 1080);
  const goY = clampTo(1060, fy, 1920);
  const nowX = fx + (goX - fx) * k;
  const nowY = fy + (goY - fy) * k;
  const tx = (nowX - fx) / zoom;
  const ty = (nowY - fy) / zoom;
  return { transform: `scale(${zoom}) translate(${tx}px, ${ty}px)`, origin: `${fx}px ${fy}px`, k };
}

/** The editor's cuts inside a scene: at each edit point the frame jumps to a new framing
 * (punched in on the subject, then back out), so a long scene never sits still. */
function punch(scene: Scene, t: number): { transform: string; origin: string } | null {
  const cuts = scene.cuts ?? [];
  let n = 0;
  let since = t;
  for (const c of cuts) {
    if (t >= c) {
      n += 1;
      since = t - c;
    }
  }
  if (!n) return null;
  // Alternate: in, out, further in, out... (never the same framing twice in a row).
  const steps = [0, 1, 0, 2];
  const level = steps[n % steps.length]!;
  const prev = steps[(n - 1) % steps.length]!;
  const scaleOf = (l: number) => (l === 0 ? 1 : l === 1 ? 1.14 : 1.24);
  // A hard cut with a two-frame settle, the way a jump cut lands.
  const k = easeOut(clamp01(since / 0.07));
  const who = scene.layers.find((l) => FIGURES.has(l.kind)) as
    { x: number; y: number; w?: number; h?: number } | undefined;
  // Punch towards the subject's face (or the frame's middle), never far off centre, so the
  // words up top and the captions stay in frame.
  const fx = who ? who.x + (who.w ?? 400) / 2 : 540;
  const fy = who ? who.y + (who.h ?? 820) * 0.3 : 900;
  const ox = Math.min(700, Math.max(380, fx));
  const oy = Math.min(1150, Math.max(750, fy));
  // Never so far in that the start of a line of words leaves the frame.
  const left = Math.min(
    ...scene.layers.map((l) => (l.kind === 'text' || l.kind === 'wordwall' ? l.x : ox)),
  );
  const most = left < ox ? Math.max(1, (ox - 36) / (ox - left)) : Infinity;
  const scale = Math.min(most, scaleOf(prev) + (scaleOf(level) - scaleOf(prev)) * k);
  return { transform: `scale(${scale})`, origin: `${ox}px ${oy}px` };
}

const LayerView: React.FC<{
  layer: Layer;
  t: number;
  seconds: number;
  index: number;
  props: DesignedReelProps;
  frame: number;
}> = ({ layer, t, seconds, index, props, frame }) => {
  switch (layer.kind) {
    case 'text':
      return <TextLayerView layer={layer} t={t} sceneSeconds={seconds} index={index} />;
    case 'shape':
      return <ShapeView layer={layer} t={t} sceneSeconds={seconds} index={index} />;
    case 'svg':
      return <SvgView layer={layer} t={t} sceneSeconds={seconds} index={index} frame={frame} />;
    case 'chat':
      return <ChatView layer={layer} t={t} sceneSeconds={seconds} index={index} />;
    case 'animal':
      return <AnimalView layer={layer} t={t} sceneSeconds={seconds} index={index} />;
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
    case 'explain':
      return (
        <ExplainView
          layer={layer}
          t={t}
          drawnAt={artTime(t, props.direction.style ?? PLAIN)}
          seconds={seconds}
          palette={props.direction.palette}
          index={Math.floor(index / 31)}
        />
      );
    case 'neon':
      return (
        <NeonView layer={layer} t={t} handle={props.direction.handle} look={props.direction.look} />
      );
    case 'captions':
      return <CaptionsView layer={layer} t={t} />;
    case 'media':
      return (
        <MediaLayerView
          layer={layer}
          media={props.media}
          base={props.assetBase}
          t={t}
          sceneSeconds={seconds}
          index={index}
        />
      );
    default:
      return null;
  }
};

/** A scene that happens somewhere: the place, people and things go through the stage and its
 * camera, and everything written stays on the glass in front, so no zoom can cut a word off. */
const PLAIN = {};
/** Words over a lit scene. Without a sheet of their own, Chrome sometimes left bits of the last
 * caption beside the next one. */
const OWN_SHEET: React.CSSProperties = { willChange: 'transform' };

/** The scene as the video model filmed it. It films in whole seconds, so there is always enough. */
const Film: React.FC<{ src: string }> = ({ src }) => (
  <OffthreadVideo
    src={src}
    muted
    style={{ position: 'absolute', width: '100%', height: '100%', objectFit: 'cover' }}
  />
);

const StagedScene: React.FC<{ scene: Scene; index: number; props: DesignedReelProps }> = ({
  scene,
  index,
  props,
}) => {
  const frame = useCurrentFrame();
  const t = frame / props.fps;
  const seconds = scene.seconds;
  const finish = finishOf(props.quality);
  const style = styleAt(drawnStyle(props.direction.style ?? PLAIN), finish);
  const styleId = `art${index}`;
  const drawnAt = artTime(t, style);
  const trans = index > 0 ? transitionStyle(scene.transition, t / TRANSITION_S, index) : null;
  const seed = `s${index}`;
  const film = props.filmed?.[index];
  const glass = props.bare
    ? []
    : scene.layers.map((l, i) => [l, i] as const).filter(([l]) => !inPlace(l));
  // Words that blend into the scene can't have a sheet of their own.
  const ownSheet = finish && !glass.some(([l]) => 'blend' in l && l.blend);
  return (
    <FinishContext.Provider value={finish}>
      <StyleContext.Provider value={style}>
        <AbsoluteFill style={{ overflow: 'hidden', ...trans }}>
          <StyleDefs id={styleId} style={style} />
          {film ? (
            <Film src={`${props.assetBase}/${film}`} />
          ) : (
            <StageView
              scene={scene}
              index={index}
              t={drawnAt}
              palette={props.direction.palette}
              lead={leadOf(props.scenes, index)}
              styleId={styleId}
              backdrop={
                <BackgroundView
                  bg={scene.background}
                  media={props.media}
                  base={props.assetBase}
                  t={drawnAt}
                  seconds={seconds}
                  seed={seed}
                  palette={props.direction.palette}
                />
              }
              weather={(scene.atmosphere ?? [])
                .filter(
                  (a) =>
                    !(
                      ['rain', 'snow'].includes(a.kind) &&
                      scene.background.kind === 'world' &&
                      roofed(scene.background.world, scene.background.made)
                    ),
                )
                .map((a, i) => (
                  <AtmosphereView
                    key={`a${i}`}
                    kind={a.kind}
                    t={t}
                    seed={`${seed}${i}`}
                    intensity={a.intensity ?? 0.6}
                    color={a.color}
                    sceneSeconds={seconds}
                  />
                ))}
              other={(layer, i) => (
                <LayerView
                  layer={layer}
                  t={drawnAt}
                  seconds={seconds}
                  index={i + index * 31}
                  props={props}
                  frame={frame}
                />
              )}
            />
          )}
          {scene.footage ? <Viewfinder t={t} night={scene.background.time === 'night'} /> : null}
          <AbsoluteFill style={ownSheet ? OWN_SHEET : undefined}>
            {glass.map(([layer, i]) => (
              <LayerView
                key={`g${i}`}
                layer={layer}
                t={t}
                seconds={seconds}
                index={i + index * 31}
                props={props}
                frame={frame}
              />
            ))}
          </AbsoluteFill>
          {scene.transition === 'flash' && index > 0 && t < 0.2 ? (
            <AbsoluteFill style={{ background: '#fff', opacity: 1 - t / 0.2 }} />
          ) : null}
          {scene.transition === 'dip-black' && index > 0 && t < TRANSITION_S ? (
            <AbsoluteFill style={{ background: '#000', opacity: 1 - clamp01(t / TRANSITION_S) }} />
          ) : null}
        </AbsoluteFill>
      </StyleContext.Provider>
    </FinishContext.Provider>
  );
};

const SceneView: React.FC<{ scene: Scene; index: number; props: DesignedReelProps }> = (all) =>
  isStaged(all.scene) ? <StagedScene {...all} /> : <FlatScene {...all} />;

const FlatScene: React.FC<{ scene: Scene; index: number; props: DesignedReelProps }> = ({
  scene,
  index,
  props,
}) => {
  const frame = useCurrentFrame();
  const t = frame / props.fps;
  const seconds = scene.seconds;
  const trans = index > 0 ? transitionStyle(scene.transition, t / TRANSITION_S, index) : null;
  const shot = closeUp(scene, t);
  const cam = shot ? shot.transform : sceneCamera(scene.camera, t, seconds);
  const seed = `s${index}`;
  // In a close-up the camera moves in on the character while the words stay put on screen.
  const words = shot
    ? scene.layers.map((l, i) => [l, i] as const).filter(([l]) => !FIGURES.has(l.kind))
    : [];
  const lastFigure = scene.layers.reduce((last, l, i) => (l.kind === 'character' ? i : last), -1);
  const lastArt = scene.layers.reduce((last, l, i) => (ART.has(l.kind) ? i : last), -1);
  // Drawn art with no place around it is lit too, with what is behind it. Words never are.
  const finish = finishOf(lastArt < 0 ? undefined : props.quality);
  const style = styleAt(drawnStyle(props.direction.style ?? PLAIN), finish);
  const marks = marksAt(style, finish);
  const styleId = `art${index}`;
  const drawnAt = artTime(t, style);
  const cut = scene.layers.some((l) => l.kind === 'explain' || l.kind === 'neon')
    ? null
    : punch(scene, t);
  const said = scene.layers.map((l, i) => [l, i] as const).filter(([l]) => l.kind === 'captions');
  const ownSheet = finish && !scene.layers.some((l) => 'blend' in l && l.blend);
  const behind = (
    <>
      <Drawn className={styleId} style={marks} t={t} part="place">
        <BackgroundView
          bg={scene.background}
          media={props.media}
          base={props.assetBase}
          t={drawnAt}
          seconds={seconds}
          seed={seed}
          palette={props.direction.palette}
        />
      </Drawn>
      {lastArt < 0 ? <Medium style={marks} /> : null}
      {(scene.atmosphere ?? []).map((a, i) => (
        <AtmosphereView
          key={`a${i}`}
          kind={a.kind}
          t={t}
          seed={`${seed}${i}`}
          intensity={a.intensity ?? 0.6}
          color={a.color}
          sceneSeconds={seconds}
        />
      ))}
      {scene.tint ? (
        <AbsoluteFill style={{ background: scene.tint, mixBlendMode: 'soft-light' }} />
      ) : null}
    </>
  );
  const piece = (layer: Layer, i: number) =>
    (shot && !FIGURES.has(layer.kind)) || layer.kind === 'captions' ? null : (
      <React.Fragment key={i}>
        {ART.has(layer.kind) ? (
          <Drawn style={layer.kind === 'sticker' ? {} : marks} t={t} part="piece">
            <LayerView
              layer={layer}
              t={drawnAt}
              seconds={seconds}
              index={i + index * 31}
              props={props}
              frame={frame}
            />
          </Drawn>
        ) : (
          <LayerView
            layer={layer}
            t={t}
            seconds={seconds}
            index={i + index * 31}
            props={props}
            frame={frame}
          />
        )}
        {i === lastFigure ? (
          <Drawn className={styleId} style={marks} t={t} part="front">
            <FrontView bg={scene.background} palette={props.direction.palette} />
          </Drawn>
        ) : null}
        {i === lastArt ? <Medium style={marks} /> : null}
      </React.Fragment>
    );
  return (
    <FinishContext.Provider value={finish}>
      <StyleContext.Provider value={style}>
        <AbsoluteFill style={{ overflow: 'hidden', ...trans }}>
          <StyleDefs id={styleId} style={style} />
          <AbsoluteFill style={{ transform: cut?.transform, transformOrigin: cut?.origin }}>
            <AbsoluteFill style={{ transform: cam, transformOrigin: shot?.origin }}>
              {finish ? (
                <>
                  <Lit light={DAYLIGHT} night={scene.background.time === 'night'}>
                    {behind}
                    {scene.layers.map((l, i) =>
                      ART.has(l.kind) ? (
                        <div key={i} data-item={i * 0.5 - 2.5}>
                          {piece(l, i)}
                        </div>
                      ) : null,
                    )}
                  </Lit>
                  <AbsoluteFill style={ownSheet ? OWN_SHEET : undefined}>
                    {scene.layers.map((l, i) => (ART.has(l.kind) ? null : piece(l, i)))}
                  </AbsoluteFill>
                </>
              ) : (
                <>
                  {behind}
                  {scene.layers.map(piece)}
                </>
              )}
            </AbsoluteFill>
            {shot && shot.k > 0
              ? // Zoomed in, the place behind the words is a magnified bit of the scene (a cloud, a
                // lamp) that the words were never checked against: a soft pool of the reel's
                // background colour behind each line keeps them readable.
                words
                  .filter(
                    ([l]) => l.kind === 'text' || l.kind === 'counter' || l.kind === 'wordwall',
                  )
                  .map(([l, i]) => {
                    const box = l as {
                      x?: number;
                      y?: number;
                      w?: number;
                      max_h?: number;
                      size?: number;
                      color?: string;
                      delay?: number;
                      duration?: number;
                      until?: number;
                      exit?: Exclude<Layer, CaptionsLayer | ExplainLayer | NeonLayer>['exit'];
                    };
                    // The pool comes and goes with its own line, so lines not yet (or no longer)
                    // on screen leave the shot clear.
                    const life = lifecycle(t, seconds, box as Parameters<typeof lifecycle>[2]);
                    if (!life.visible) return null;
                    const shown = clamp01(life.p * 2) * (1 - clamp01(life.exitP));
                    const x = box.x ?? 90;
                    const y = box.y ?? 300;
                    const w = box.w ?? 840;
                    const h = box.max_h ?? (box.size ?? 90) * 2.6;
                    const base = backingFor(box.color, [
                      ...(scene.background.colors ?? []),
                      ...(props.direction.palette ?? []),
                    ]);
                    return (
                      <div
                        key={`p${i}`}
                        style={{
                          position: 'absolute',
                          left: x - 70,
                          top: y - 60,
                          width: w + 140,
                          height: h + 120,
                          opacity: 0.85 * shot.k * shown,
                          background: `radial-gradient(ellipse at 45% 45%, ${base} 0%, ${base} 45%, transparent 75%)`,
                        }}
                      />
                    );
                  })
              : null}
            {words
              .filter(([layer]) => layer.kind !== 'captions')
              .map(([layer, i]) => (
                <LayerView
                  key={`w${i}`}
                  layer={layer}
                  t={t}
                  seconds={seconds}
                  index={i + index * 31}
                  props={props}
                  frame={frame}
                />
              ))}
          </AbsoluteFill>
          <AbsoluteFill style={finish ? OWN_SHEET : undefined}>
            {said.map(([layer, i]) => (
              <LayerView
                key={`c${i}`}
                layer={layer}
                t={t}
                seconds={seconds}
                index={i + index * 31}
                props={props}
                frame={frame}
              />
            ))}
          </AbsoluteFill>
          {scene.transition === 'flash' && index > 0 && t < 0.2 ? (
            <AbsoluteFill style={{ background: '#fff', opacity: 1 - t / 0.2 }} />
          ) : null}
          {scene.transition === 'dip-black' && index > 0 && t < TRANSITION_S ? (
            <AbsoluteFill style={{ background: '#000', opacity: 1 - clamp01(t / TRANSITION_S) }} />
          ) : null}
        </AbsoluteFill>
      </StyleContext.Provider>
    </FinishContext.Provider>
  );
};

/** Whose clothes a place is coloured around: the first person ever seen in it. Taken afresh in each
 * scene, the car changed colour when the first of two people got out of it. */
export function leadOf(
  scenes: DesignedReelProps['scenes'],
  index: number,
): CharacterLayer | undefined {
  const where = (s: DesignedReelProps['scenes'][number]) =>
    `${s.background.kind}|${(s.background.world ?? '').replace(/^moving-|-open-door$/g, '')}|${s.background.made?.name ?? ''}`;
  for (const s of scenes) {
    if (where(s) !== where(scenes[index]!)) continue;
    const first = s.layers.find((l): l is CharacterLayer => l.kind === 'character');
    if (first) return first;
  }
  return undefined;
}

/** What a camera or a phone recorded, so that nobody takes it for happening now. */
const Viewfinder: React.FC<{ t: number; night: boolean }> = ({ t, night }) => {
  const [l, r, top, low] = [54, 1026, 150, 1770];
  const clock = `${night ? '03:07' : '14:26'}:${String(12 + Math.floor(t)).padStart(2, '0')}`;
  return (
    <AbsoluteFill>
      <AbsoluteFill
        style={{
          background:
            'radial-gradient(ellipse 80% 70% at 50% 50%, transparent 60%, rgba(6,10,16,0.45) 100%)',
        }}
      />
      <svg viewBox="0 0 1080 1920" width="100%" height="100%">
        {(
          [
            [l, top, 1, 1],
            [r, top, -1, 1],
            [l, low, 1, -1],
            [r, low, -1, -1],
          ] as const
        ).map(([x, y, sx, sy]) => (
          <path
            key={`${x}${y}`}
            d={`M${x + 110 * sx} ${y} H${x} V${y + 110 * sy}`}
            fill="none"
            stroke="#fff"
            strokeWidth={9}
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        ))}
        {t % 1 < 0.6 ? <circle cx={l + 62} cy={top + 66} r={17} fill="#ff3b30" /> : null}
        <g fill="#fff" fontFamily="monospace" fontWeight={700} fontSize={46}>
          <text x={l + 94} y={top + 82}>
            REC
          </text>
          <text x={r - 40} y={top + 82} textAnchor="end">
            {clock}
          </text>
        </g>
      </svg>
    </AbsoluteFill>
  );
};

export const DesignedReel: React.FC<DesignedReelProps> = (props) => {
  const ready = useAssets(props);
  const frame = useCurrentFrame();
  const { subjectLabel, subjectSticker } = props.direction;
  const starts = sceneStarts(props.scenes, props.fps);
  const tail = Math.round(TRANSITION_S * props.fps);
  let current = 0;
  starts.forEach((s, i) => {
    if (frame >= s) current = i;
  });
  if (!ready) return null;
  if (props.direction.kit)
    return (
      <KitView
        kit={props.direction.kit}
        t={frame / props.fps}
        seconds={props.durationInFrames / props.fps}
        handle={props.direction.handle}
        back={props.direction.palette[0]}
      />
    );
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
      {props.bare ? null : <Texture kind={props.direction.texture} frame={frame} />}
      {props.bare ? null : (
        <Furniture
          kind={props.direction.furniture}
          progress={frame / Math.max(1, props.durationInFrames)}
          palette={props.direction.palette}
          handle={props.direction.handle}
          frame={frame}
          scene={current}
          scenes={props.scenes.length}
        />
      )}
      {subjectLabel && !props.bare && frame < 2 * props.fps && (
        <div
          style={{
            position: 'absolute',
            left: 80,
            top: 150,
            background: '#151515',
            borderRadius: 24,
            padding: '12px 26px',
            color: 'white',
            font: 'bold 52px sans-serif',
            paddingLeft: subjectSticker ? 112 : 26,
          }}
        >
          {subjectSticker && (
            <StickerView
              layer={{
                kind: 'sticker',
                sticker: subjectSticker,
                x: 54,
                y: 42,
                size: 100,
                effect: 'none',
              }}
              t={frame / props.fps}
              sceneSeconds={2}
              index={0}
              seed="subject"
            />
          )}
          <svg
            width={Math.min(subjectSticker ? 710 : 790, subjectLabel.length * 32)}
            height={60}
            style={{ display: 'block' }}
          >
            <text y={48} fill="white" textLength="100%" lengthAdjust="spacingAndGlyphs">
              {subjectLabel}
            </text>
          </svg>
        </div>
      )}
    </AbsoluteFill>
  );
};

export const designedMetadata: CalculateMetadataFunction<DesignedReelProps> = ({ props }) => ({
  durationInFrames: props.durationInFrames,
  fps: props.fps,
  width: props.width,
  height: props.height,
});

/**
 * A designed reel: the art director's free-form scene document, rendered by `DesignedReel`.
 *
 * Nothing here is a template. Every reel says, scene by scene, what is behind (footage, a
 * picture, a code-drawn animated world, a pattern), what moves in the air (rain, sparks...),
 * and which layers sit on top (text in any of the bundled fonts, placed anywhere, with any
 * treatment and motion; shapes; chats; notes; lists; counters; hand-written SVG).
 * The Python side (content_lab_factory.reels.design) writes and polices these documents.
 */
import type { ReelKit } from './kit/types';

export const FRAME_W = 1080;
export const FRAME_H = 1920;
/** Instagram's own buttons and caption cover the edges; text stays inside this box. */
export const SAFE = { left: 80, right: 1080 - 150, top: 250, bottom: 1920 - 470 } as const;

export type Effect =
  | 'none'
  | 'settle'
  | 'fade'
  | 'rise'
  | 'drop'
  | 'slide-left'
  | 'slide-right'
  | 'slide-up'
  | 'slide-down'
  | 'pop'
  | 'slam'
  | 'zoom-out'
  | 'blur-in'
  | 'typewriter'
  | 'word-pop'
  | 'word-rise'
  | 'word-slam'
  | 'word-blur'
  | 'letter-cascade'
  | 'letter-flip'
  | 'letter-rain'
  | 'wave'
  | 'glitch'
  | 'scramble'
  | 'wipe-right'
  | 'wipe-up'
  | 'iris'
  | 'stamp'
  | 'spin-in'
  | 'bounce'
  | 'elastic'
  | 'split-lines'
  | 'stretch'
  | 'flicker'
  | 'line-stagger'
  | 'skew-in';

export type Idle =
  | 'none'
  | 'float'
  | 'pulse'
  | 'wiggle'
  | 'shake'
  | 'breathe'
  | 'sway'
  | 'glow-pulse'
  | 'jitter'
  | 'drift'
  | 'spin'
  | 'flicker'
  | 'rainbow';

export type Exit =
  'none' | 'fade' | 'drop' | 'blur' | 'zoom' | 'slide-left' | 'slide-up' | 'shrink';

export type Transition =
  | 'flip'
  | 'cube'
  | 'swing'
  | 'fold'
  | 'squash'
  | 'zoom-blur'
  | 'bubbles'
  | 'stripes'
  | 'cut'
  | 'fade'
  | 'flash'
  | 'dip-black'
  | 'slide-left'
  | 'slide-up'
  | 'push-left'
  | 'zoom-in'
  | 'zoom-out'
  | 'whip'
  | 'wipe'
  | 'iris'
  | 'shutter'
  | 'glitch'
  | 'spin'
  | 'blinds'
  | 'diagonal'
  | 'circle-burst';

export interface Motion {
  effect?: Effect;
  /** Seconds after the scene starts. */
  delay?: number;
  /** Seconds the entrance takes. */
  duration?: number;
  idle?: Idle;
  exit?: Exit;
  /** Seconds after the scene starts when the layer leaves (default: end of scene). */
  until?: number;
}

export interface TextLayer extends Motion {
  kind: 'text';
  text: string;
  /** Box in frame px (top-left x/y, width). Height grows with the text. */
  x: number;
  y: number;
  w: number;
  /** Most height the text may take; the font shrinks to fit. */
  max_h?: number;
  font: string;
  weight?: number;
  italic?: boolean;
  size: number;
  color?: string;
  /** Gradient text fill (2-3 colours) instead of `color`. */
  gradient?: string[];
  gradient_angle?: number;
  stroke?: string;
  stroke_width?: number;
  /** none | soft | hard | glow | long | lift | neon | outline */
  shadow?: string;
  shadow_color?: string;
  /** none | box | pill | highlight | bar | tape | glass | outline-box | sticker | card | brush | underline | stamp-frame | speech | thought | shout */
  plate?: string;
  plate_color?: string;
  /** For speech / thought / shout bubbles: where the pointer sits. */
  tail?: 'left' | 'center' | 'right';
  align?: 'left' | 'center' | 'right';
  case?: 'as_written' | 'upper' | 'lower' | 'title';
  tracking?: number;
  line_height?: number;
  rotate?: number;
  /** Words to colour or style differently. */
  emphasis?: string[];
  emphasis_color?: string;
  /** colour | highlight | underline | circle | strike | box | bigger | italic | font */
  emphasis_style?: string;
  emphasis_font?: string;
  opacity?: number;
  blend?: string;
}

export interface ShapeLayer extends Motion {
  kind: 'shape';
  /** circle | ring | rect | rounded | line | arrow | curved-arrow | underline-scribble |
   * circle-scribble | star | burst | blob | triangle | wave | cross | heart | sparkle | dots | zigzag | bracket */
  shape: string;
  x: number;
  y: number;
  w: number;
  h: number;
  color?: string;
  fill?: boolean;
  stroke_width?: number;
  rotate?: number;
  opacity?: number;
  /** draw: the stroke draws itself on (for scribbles, arrows, lines). */
  draw?: boolean;
}

export interface SvgLayer extends Motion {
  kind: 'svg';
  /** A complete <svg> element; may include a <style> block with @keyframes. Sanitised. */
  markup: string;
  x: number;
  y: number;
  w: number;
  h: number;
  rotate?: number;
  opacity?: number;
}

export interface ChatLayer extends Motion {
  kind: 'chat';
  messages: Array<{ from: 'me' | 'them'; text: string; at?: number }>;
  /** imessage | whatsapp | instagram | sms-dark | discord | tinder | minimal */
  skin?: string;
  title?: string;
  x: number;
  y: number;
  w: number;
}

export interface NoteLayer extends Motion {
  kind: 'note';
  title?: string;
  lines: string[];
  /** apple-notes | sticky | paper | terminal | typewriter | receipt | index-card | phone-dark */
  skin?: string;
  x: number;
  y: number;
  w: number;
  rotate?: number;
  typing?: boolean;
}

export interface ListLayer extends Motion {
  kind: 'list';
  title?: string;
  items: string[];
  /** numbered | ranked | checklist | tier | bullets | versus | receipt | scoreboard */
  skin?: string;
  font?: string;
  color?: string;
  accent?: string;
  x: number;
  y: number;
  w: number;
  /** Seconds between items appearing. */
  stagger?: number;
}

export interface CounterLayer extends Motion {
  kind: 'counter';
  from: number;
  to: number;
  prefix?: string;
  suffix?: string;
  label?: string;
  font: string;
  size: number;
  color?: string;
  x: number;
  y: number;
  w: number;
}

export interface MediaLayer extends Motion {
  kind: 'media';
  /** Index into the reel's media list. */
  media: number;
  x: number;
  y: number;
  w: number;
  h: number;
  /** none | rounded | circle | polaroid | phone | torn | film | blob | arch | tilted-card | window */
  frame?: string;
  frame_color?: string;
  rotate?: number;
  /** none | bw | duotone | high-contrast | faded | warm | cool | blur | posterize | invert | halftone | sepia */
  filter?: string;
  duo?: string[];
  /** Camera move inside the frame: none | push | pull | pan-left | pan-right | rise | sink | handheld */
  move?: string;
  opacity?: number;
}

export interface CharacterLayer extends Motion {
  kind: 'character';
  /** How actions and the camera refer to them. */
  id?: string;
  /** Set by code, not the designer: mouth openness per frame (0..1) from the narration. */
  voice?: number[];
  /** Set by code: the voice is theirs, so the mouth follows it whatever they are doing. */
  speaks?: boolean;
  x: number;
  y: number;
  w: number;
  h: number;
  /** The choreography: from `at` seconds the character does `action` (talk, wave, walk...). */
  actions?: Array<{
    at: number;
    action: string;
    expression?: string;
    facing?: 'left' | 'right';
    /** walk/run: the frame x to walk to. */
    to?: number;
    /** pick-up, peel, press, point, give...: the `id` of an object (or person) in the scene. */
    target?: string;
    /** What it is done with, when the scene says so: the `id` of an object. */
    tool?: string;
    /** Set by code: how far up they end up, how far over it to stand on top (px), and running on the spot. */
    rise?: number;
    shift?: number;
    still?: boolean;
  }>;
  /** What happens to them by itself: steam, burn, question, idea, dizzy, hearts... (toon/Happen.tsx). */
  fx?: Array<{ at: number; do: string; seconds?: number }>;
  expression?: string;
  facing?: 'left' | 'right';
  /** Set by code: the height of the seat they sit on (figure units), that they are in bed, flat out on the ground, or what they ride. */
  perch?: {
    seat?: number;
    bed?: boolean;
    ground?: boolean;
    under?: string;
    mount?: string;
    size?: number;
    side?: number;
    lead?: CharacterLayer;
  };
  /** Small enough to be on somebody or something: who or what, and where on it (shoulder, head, hand). */
  aboard?: { on: string; part?: string };
  /** The colour of the glove or gauntlet on the hand they do things with. */
  glove?: string;
  /** Of the gloves on both hands. */
  gloves?: string;
  /** Set by code: how far from their own spot what they are on has them, px, at this second of the scene. */
  carried?: (t: number) => [number, number];
  /** kid | adult | old */
  age?: string;
  /** none | stubble | beard | moustache | goatee */
  beard?: string;
  /** false: a man, by what the script says of him. */
  lashes?: boolean;
  /** The colour of the duvet, blanket or towel round them, shoulders to shins. */
  wrap?: string;
  eye_color?: string;
  shoe_color?: string;
  skin?: string;
  hair?: string;
  hair_color?: string;
  top_color?: string;
  bottom_color?: string;
  line_color?: string;
  accent?: string;
  /** none | glasses | sunglasses | headphones | scarf | earrings | backpack | medal | crown | chef-hat | party-hat */
  accessory?: string;
  /** false: a hero without a cape and a badge on the chest. */
  cape?: boolean;
  /** false: nothing on a hero's chest. None: a badge where there is a cape. */
  badge?: boolean;
  /** The legs of a hero's suit, where they aren't the colour of its top. */
  tights?: string;
  /** Held in the front hand: any drawn object (toon/Things.tsx). */
  prop?: string;
  /** tee | hoodie | dress | suit | apron | jacket | stripes */
  outfit?: string;
  build?: 'slim' | 'regular' | 'broad' | 'mighty';
  /** A thing that is somebody (toon/alive.ts): which drawing is the body, or its own `markup` in an `mw` x `mh` box. */
  being?: string;
  markup?: string;
  mw?: number;
  mh?: number;
  /** Where the face goes on it: x, y and width inside that box, and the colour it is drawn on. */
  face_at?: number[];
  under?: string;
  limbs?: 'all' | 'arms' | 'none';
  size?: number;
  colors?: string[];
  says?: string;
  /** A thirsty plant: how far it hangs (0 to 1), and the second from which it stands up again. */
  sag?: number;
  perks?: number;
  /** Set by code: there are people in the scene too, so it stays nearer its real size. */
  among?: boolean;
  /** Where it stands: the id of a thing, 'wall', 'front' or the floor. */
  place?: string;
  blush?: boolean;
  shadow?: boolean;
}

/** The narrator's words as they are spoken (filled by code from the voice track). */
export interface CaptionsLayer {
  kind: 'captions';
  x: number;
  y: number;
  w: number;
  font?: string;
  size?: number;
  color?: string;
  /** The word being spoken. */
  accent?: string;
  stroke?: string;
  case?: 'upper' | 'lower' | 'as-is';
  /** Chunks of 1-4 words; times in seconds from the scene start. */
  chunks: Array<{
    at: number;
    end: number;
    words: Array<{ text: string; at: number }>;
    color?: string;
    accent?: string;
  }>;
}

export interface WordWallLayer extends Motion {
  kind: 'wordwall';
  text: string;
  x: number;
  y: number;
  w: number;
  max_h?: number;
  font?: string;
  case?: 'upper' | 'lower';
  /** Row colours, cycled. */
  colors?: string[];
  /** Rows drawn as outlines only. */
  outline_rows?: number[];
  shadow?: string;
  row_chars?: number;
  max_size?: number;
  /** Seconds between rows landing. */
  interval?: number;
  /** slam | slide | drop: rows stack up; flash: one chunk at a time replacing the last; karaoke: all rows shown dim, lit in turn */
  style?: 'slam' | 'slide' | 'drop' | 'flash' | 'karaoke';
}

export interface CardLayer extends Motion {
  kind: 'card';
  /** post | search | notify | headline | poll | review | comments */
  skin?: string;
  title?: string;
  lines?: string[];
  label?: string;
  values?: number[];
  accent?: string;
  theme?: 'light' | 'dark';
  font?: string;
  stagger?: number;
  rotate?: number;
  x: number;
  y: number;
  w: number;
}

export interface ChartLayer extends Motion {
  kind: 'chart';
  /** bar | race | line | pie */
  skin?: string;
  title?: string;
  items: string[];
  values: number[];
  prefix?: string;
  suffix?: string;
  colors?: string[];
  color?: string;
  font?: string;
  stagger?: number;
  x: number;
  y: number;
  w: number;
  h?: number;
}

export interface StickerLayer extends Motion {
  kind: 'sticker';
  sticker: string;
  /** centre point */
  x: number;
  y: number;
  size?: number;
  colors?: string[];
  /** diecut | flat | shadow */
  style?: string;
  /** none | bob | spin | pulse | wiggle | float */
  loop?: string;
  rotate?: number;
}

export interface AnimalLayer extends Motion {
  kind: 'animal';
  id?: string;
  /** Any name from toon/creatures.ts: cat, horse, owl, shark, dragon, robot... */
  species?: string;
  /** floor | air | the id of a thing it is on | in <thing> | arms of <person> */
  place?: string;
  expression?: string;
  x: number;
  y: number;
  w?: number;
  color?: string;
  accent?: string;
  /** In its mouth or its arms from the start: any drawn thing. */
  prop?: string;
  /** Not there until then: it comes down from above onto its place (a spider on its thread). */
  comes?: number;
  facing?: 'left' | 'right';
  /** How open its mouth is on each frame while it talks (filled by code from the voice track). */
  voice?: number[];
  /** Set by code: the voice is theirs, so the mouth follows it whatever they are doing. */
  speaks?: boolean;
  fx?: Array<{ at: number; do: string; seconds?: number }>;
  /** Any of BEAST_ACTIONS; `target` is a thing, a person or another animal, `to` a place to go. */
  actions?: Array<{
    at: number;
    action: string;
    expression?: string;
    facing?: 'left' | 'right';
    to?: number;
    target?: string;
  }>;
}

/** A drawn thing that lives in the scene: people can pick it up, press it, read it, throw it. */
export interface ObjectLayer extends Motion {
  kind: 'object';
  /** How actions and the camera refer to it. */
  id?: string;
  /** Any name from toon/library.ts. */
  thing: string;
  /** Its base middle, in frame px. */
  x: number;
  y: number;
  /** Where it is, in words: floor | wall | air | front (the desk in front) | hand | hand of <id> | the id of the thing it stands on. */
  place?: string;
  /** Its own drawing (SVG inside a w x h box) for a thing the library has not got. */
  markup?: string;
  /** With `markup`: the x, y, w, h where `says` is written, and whether it hangs or floats. */
  words_at?: number[];
  sits?: 'wall' | 'float';
  w?: number;
  h?: number;
  /** 1 = its natural size next to the people in the scene. */
  size?: number;
  /** Many of them: a wall of notes, a pile of boxes, a sky of balloons. */
  many?: number;
  colors?: string[];
  /** What is written on it. */
  says?: string;
  /** A thirsty plant: how far it hangs (0 to 1), and the second from which it stands up again. */
  sag?: number;
  perks?: number;
  /** One of the cast, carried in somebody's hand: what it feels and says while it is. */
  acts?: CharacterLayer['actions'];
  /** Lit, open or switched on from the start. */
  on?: boolean;
  flip?: boolean;
  rotate?: number;
  /** Things it does by itself: on | off | open | close | slide | fly | fall | shake | bounce | spin | grow | shrink | vanish | appear | drive, or any of toon/Happen.tsx: spark, smoke, burn, leak... */
  moves?: Array<{ at: number; do: string; x?: number; y?: number; seconds?: number }>;
}

/** One camera set-up inside a scene. */
export interface Shot {
  at: number;
  /** wide | full | medium | close | extreme */
  size?: string;
  /** lead | other | both | the id of a character or object */
  on?: string;
  /** still | drift | push | pull | follow | handheld | shake | rise | sink | tilt | pan */
  move?: string;
  /** cut | glide | snap | whip: how the camera gets here from the shot before. */
  enter?: string;
}

/** One thing the narrator talks about (reels/explain.py). */
export interface ExplainItem {
  is: 'thing' | 'animal' | 'person' | 'number' | 'words';
  /** When it comes in, seconds into the scene. */
  at: number;
  /** Set for a thing: the library's name for it, or its own drawing as on an ObjectLayer. */
  thing?: string;
  markup?: string;
  w?: number;
  h?: number;
  words_at?: number[];
  sits?: 'wall' | 'float';
  colors?: string[];
  says?: string;
  species?: string;
  who?: Partial<CharacterLayer>;
  /** many: what the others of them look like, so that a crowd isn't one person ten times. */
  others?: Array<Partial<CharacterLayer>>;
  /** Only their head and shoulders, big: a face, or a helmet. */
  close?: boolean;
  holds?: ExplainItem;
  acts?: AnimalLayer['actions'];
  /** The number or words themselves, or the amount as it is read on a bar. */
  text?: string;
  label?: string;
  /** So many of them in one row: a queue of six, two coins. */
  row?: number;
  /** bars: how tall. many: how many of them. */
  amount?: number;
  /** How big it is beside the biggest in its picture, 0 to 1. None: they aren't compared by size. */
  scale?: number;
  /** parts: how far down the first item it is, 0 to 1. */
  spot?: number;
  does?: Array<{ at: number; do: string; seconds?: number }>;
}

export interface ExplainPicture {
  at: number;
  /** A web line, rope or lead from one of its people to another: from whose hand (item number) to whom, and where on them. */
  line?: {
    at: number;
    from: number;
    to: number;
    on: 'hand' | 'feet' | 'waist';
    what: 'web' | 'rope' | 'chain';
    color?: string;
  };
  /** What one of its two does to the other (contact.ts), and whether the other one stands it. */
  contact?: { at: number; from: number; to: number; what: string; stays?: boolean };
  /** one | together | side-by-side | leads-to | inside | parts | steps | bars | many */
  how: string;
  /** The thing that was already there, in its next state: it changes on the spot. */
  same?: boolean;
  /** Seen from nearer by: 1 is all of it. */
  zoom?: number;
  /** The plain colour behind it. None: the scene's place shows. */
  tone?: string;
  items: ExplainItem[];
}

/** What a narrator explains, picture by picture (Explain.tsx). */
export interface ExplainLayer {
  kind: 'explain';
  title?: string;
  accent?: string;
  opening?: boolean;
  pictures: ExplainPicture[];
  /** What the style's set puts round them in this scene (Set.tsx). */
  around?: Around;
}

/** One scene of a style's set, worked out in reels/sets.py. */
export interface Around {
  wall?: string;
  tone?: string;
  /** The room it comes out of, when that one is torn away. */
  before?: { wall: string; tone: string };
  heading?: string;
  number?: number;
  hat?: string;
  /** The figure stands on the left. */
  left?: boolean;
  acts?: Array<{ at: number; act: string }>;
  /** A person or an animal as the figure that comes back. */
  figure?: ExplainItem;
}

/** What a style has besides a way of drawing: a room, a figure of its own, how pieces are cut out, what words are printed on. */
export interface StyleSet {
  back: 'plain' | 'room';
  walls: string[];
  floor: string;
  edge: 'none' | 'thin' | 'thick';
  edge_color: string;
  words: 'outlined' | 'torn' | 'box';
  paper: string;
  print: string;
  lit: string;
  swap: 'slide' | 'cut' | 'tear';
  host: null | { kind: 'creature' | 'animal' | 'person'; color: string; shape: string; eyes: string; limbs: string; top: string; pixels: boolean; hats: boolean; who?: string };
}

/** A line icon in a 24 by 24 box: its strokes in order, and the one that is red. */
export interface NeonIcon {
  d: string[];
  a?: number;
}

export interface NeonWord {
  t: string;
  /** When it is said, seconds into the scene. */
  at: number;
  look: 'plain' | 'big' | 'serif';
  red?: boolean;
  /** Struck through from then on. */
  struck?: number;
}

export interface NeonLine {
  words: NeonWord[];
  /** It has been said and the next one is being said: from then on it is grey. */
  dims?: number;
}

/** A few lines of words that are on screen together. */
export interface NeonPage {
  at: number;
  out: number;
  /** Its top, or its middle when `mid`. */
  y: number;
  mid?: boolean;
  scale: number;
  /** The reel ends on it. */
  stays?: boolean;
  /** The first thing anybody sees: it settles into place. */
  hook?: boolean;
  lines: NeonLine[];
}

export interface NeonItem {
  at: number;
  icon?: NeonIcon;
  /** Small capitals beside or under it. */
  label?: string;
  /** What is written: a row of a card, what somebody says, a number as it is read. */
  text?: string;
  /** How much (bars, ring), how many (many), or how far along the curve in percent (chart). */
  amount?: number;
  /** card: a line that is counted but not named, drawn as a stroke. */
  blank?: boolean;
  red?: boolean;
  crossed?: number;
  /** card: when a tick is put after the line. */
  ticked?: number;
  quiets?: number;
  /** What is different about it from `at` on, once that is said. */
  then?: { at: number; red?: boolean; label?: string; amount?: number };
}

export interface NeonFigure {
  /** icons | flow | versus | many | chart | bars | number | card | bubble | ring | timeline | steps | cycle */
  kind: string;
  at: number;
  out: number;
  y: number;
  h: number;
  /** It was already there in the scene before, for `age` seconds; or goes on in the next one. */
  held?: boolean;
  age?: number;
  holds?: boolean;
  /** The first drawing: larger, and coming at us. */
  hook?: boolean;
  title?: string;
  items: NeonItem[];
  /** chart: the curve (Neon.tsx CURVES), a dashed one to compare, what goes up and along, parts of the way. */
  shape?: string;
  other?: string;
  other_at?: number;
  up?: string;
  along?: string;
  zones?: string[];
  /** The curve turns red. */
  reds?: number;
  /** many: when they leave. */
  away?: number;
  thinks?: boolean;
  stamp?: { text: string; at: number };
  /** chart: the camera goes in on this item's point. */
  close?: { at: number; item: number };
}

/** How words and line drawings look (reels/linelook.py, where the choices are explained). */
export interface NeonLook {
  ground: 'glow' | 'flat' | 'fade' | 'paper' | 'grid' | 'dots';
  line: 'glow' | 'clean' | 'sketch' | 'marker';
  fill: 'none' | 'tint';
  arrive: 'rise' | 'pop' | 'fade' | 'slide' | 'type' | 'cut';
  mark: 'none' | 'box' | 'underline' | 'highlight';
  caps: 'none' | 'big' | 'all';
  edge: 'none' | 'outline' | 'shadow';
  leave: 'blur' | 'fade' | 'cut';
  align: 'left' | 'center';
  back: string;
  back2: string;
  ink: string;
  accent: string;
  quiet: string;
  faint: string;
  /** What a card is filled with. */
  sheet: string;
  thick: number;
  tilt: boolean;
  types: Record<
    'plain' | 'big' | 'serif',
    { size: number; high: number; font: string; weight: number; tracking: string; caps?: boolean }
  >;
}

/** Glowing words and line drawings on black (Neon.tsx, reels/neon.py). */
export interface NeonLayer {
  kind: 'neon';
  index?: number;
  pages: NeonPage[];
  figures: NeonFigure[];
}

export type Layer =
  | NeonLayer
  | ExplainLayer
  | ObjectLayer
  | CaptionsLayer
  | WordWallLayer
  | TextLayer
  | ShapeLayer
  | SvgLayer
  | ChatLayer
  | NoteLayer
  | ListLayer
  | CounterLayer
  | MediaLayer
  | CharacterLayer
  | CardLayer
  | ChartLayer
  | StickerLayer
  | AnimalLayer;

/** A place put together from what the script says it is made of. */
export interface MadePlace {
  name?: string;
  indoor?: boolean;
  /** plain | stripes | panels | dots | boards | brick | tiles | stone | metal | cave | curtain | canvas | glass | ice | flesh */
  wall?: string;
  wall_color?: string;
  /** none | square | arched | stained | round | slit | bars */
  windows?: string;
  ground?: string;
  ground_color?: string;
  sky?: string;
  lamp?: string;
  /** Far off, nearest first: hills, sea, city, or any drawn thing. */
  beyond?: string[];
  set?: Array<{
    thing: string;
    at?: string | number;
    on?: string;
    size?: number;
    many?: number;
    says?: string;
    colors?: string[];
  }>;
}

export interface Background {
  /** media | gradient | solid | pattern | world | split | grid */
  kind: string;
  colors?: string[];
  /** gradient: linear | radial | conic | mesh | aurora */
  style?: string;
  angle?: number;
  /** pattern: dots | grid | stripes | checker | noise | rays | waves | halftone | zigzag | plus | memphis | paper | topography */
  pattern?: string;
  /** world (code-drawn animated scene): city | waves | stars | mountains | sunburst | blobs | synthwave |
   * tunnel | bokeh | road | rain-window | clouds | forest | desert | underwater | space | liquid | geometric | fire | snowfield */
  world?: string;
  /** world "somewhere": what the place is made of (toon/Anywhere.tsx). */
  made?: MadePlace;
  /** Boxes [x, y, w, h] where words sit: a drawn place leaves its wall decor (windows, clocks, signs, boards) out of them. */
  keep_clear?: number[][];
  /** Drawn places: day | dawn | dusk | night. Windows and skies follow it. */
  time?: string;
  /** Drawn places: which part the shot shows: wide | left | right | close | mirrored. */
  view?: string;
  /** More drawn things that belong to the place: [name, x, base y, size]. */
  decor?: Array<{
    thing: string;
    x: number;
    y?: number;
    size?: number;
    colors?: string[];
    says?: string;
    on?: boolean;
    flip?: boolean;
    depth?: number;
  }>;
  /** Furniture in front of the characters: desk | table | counter, its top edge at front_y. */
  front?: string;
  front_y?: number;
  front_x?: number;
  media?: number;
  /** split: second media for split screens */
  media2?: number;
  split?: 'vertical' | 'horizontal' | 'diagonal';
  /** grid: 2-4 media indexes shown as a collage that lands tile by tile. */
  tiles?: number[];
  gutter?: number;
  radius?: number;
  filter?: string;
  duo?: string[];
  move?: string;
  /** 0..1: how much the background is dimmed so text reads. */
  dim?: number;
  /** A dark fade behind captions: top | bottom | both. */
  scrim?: string;
  blur?: number;
  speed?: number;
}

export interface Atmosphere {
  /** rain | snow | dust | sparks | bubbles | confetti | stars | fireflies | embers | petals | light-rays |
   * fog | lightning | scanlines | glitch | light-leak | bokeh | hearts | steam | smoke | flicker-lights | sun-flare | lens-dirt */
  kind: string;
  intensity?: number;
  color?: string;
}

export interface Scene {
  /** Seconds this scene lasts (code fills from the edit). */
  seconds: number;
  background: Background;
  atmosphere?: Atmosphere[];
  layers: Layer[];
  transition?: Transition;
  /** Whole-scene move: none | push | pull | drift | shake | tilt | spin-slow | bounce-beat */
  camera?: string;
  /** Camera set-ups for a drawn scene, in order. Words stay on the glass, outside them. */
  shots?: Shot[];
  /** The reel starts here: the first shot is close enough to read at a glance, and short. */
  opening?: boolean;
  /** Edit points (seconds into the scene): the frame punches in, then back out, like a jump cut. */
  cuts?: number[];
  /** Optional overlay tint over everything in this scene. */
  tint?: string;
  /** What a phone or a camera recorded: a viewfinder round it. */
  footage?: boolean;
}

/** How everything is drawn (reels/styles.py): every choice changes the drawing, not the story. */
export interface VisualStyle {
  name?: string;
  look?: string;
  /** none | fine | clean | bold | brush | sketch */
  line?: string;
  ink?: string;
  /** flat | gradient | watercolour | hatch | halftone | paper | chalk | riso */
  fill?: string;
  /** flat | soft | glow | noir | golden */
  light?: string;
  /** natural | limited (all mixed from the palette) | mono (one colour and an accent) | lines (line drawing) */
  colours?: string;
  /** natural | chibi | lanky | chunky | noodle | tall */
  body?: string;
  /** dots | big | simple | ovals | dashes | googly */
  face?: string;
  /** natural | sharp | round */
  corners?: string;
  /** smooth | twos | threes */
  steps?: string;
  palette?: string[];
  /** What a line drawing's black is exchanged for (colours.ts). */
  pen?: string;
  set?: StyleSet;
}

export interface Direction {
  /** A style's own drawing parts (kit/): they draw the whole reel, and the scenes only say how long it is. */
  kit?: ReelKit;
  /** Words and line drawings only: how they look. None is Glowing lines. */
  look?: NeonLook;
  style?: VisualStyle;
  subjectLabel?: string;
  subjectSticker?: string;
  name: string;
  palette: string[];
  /** none | grain | halftone | scanlines | paper | vhs | dust | risograph | crt */
  texture?: string;
  /** Persistent frame furniture across scenes: none | progress-bar | border | corner-marks | ticker | page-number | letterbox | handle */
  furniture?: string;
  handle?: string;
}

export type DesignedReelProps = {
  fps: number;
  width: number;
  height: number;
  durationInFrames: number;
  /** Base URL that serves the job folder (media) and the fonts (`<base>/fonts/<id>.woff2`). */
  assetBase: string;
  media: Array<{ src: string; type: 'image' | 'video'; start?: number }>;
  direction: Direction;
  scenes: Scene[];
  /** How finely it is drawn (light/quality.ts). Never changes what is drawn. */
  quality?: string;
  /** One film per scene (a file in the job folder), or null where the scene is drawn. The film
   * takes the place of the drawing; the words stay exactly as they are, over it. */
  filmed?: Array<string | null>;
  /** The drawing alone, with nothing written over it: storyboard pictures for the film. */
  bare?: boolean;
};

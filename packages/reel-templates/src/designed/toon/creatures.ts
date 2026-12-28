/**
 * Every animal the cast can have, as measurements: how long the back is, how thick the legs
 * are, what the ears and the nose look like, which coat it wears. One rig (Beast.tsx) draws
 * and moves them all, so a cat, a cow and a dragon can walk into the same scene.
 *
 * Units are the people's own (a grown-up is 820 tall), so sizes are right next to each other.
 */
import { clamp, lerp, smooth } from './rig';

export type EarKind = 'point' | 'flop' | 'round' | 'long' | 'leaf' | 'fold' | 'fan' | 'tuft' | 'none';
export type MuzzleKind = 'cat' | 'dog' | 'fox' | 'long' | 'pig' | 'rodent' | 'trunk' | 'monkey' | 'koala' | 'snout' | 'beak' | 'bill' | 'hook' | 'flat';
export type TailKind = 'cat' | 'dog' | 'bushy' | 'puff' | 'tuft' | 'hair' | 'curl' | 'thin' | 'thick' | 'up' | 'fan' | 'none';
export type Coat = 'plain' | 'tabby' | 'tiger' | 'patches' | 'spots' | 'zebra' | 'panda' | 'saddle' | 'mask' | 'wool' | 'spines' | 'shell' | 'scales' | 'socks' | 'giraffe';

export interface Face {
  size: number; // 1 = a head 200 units wide
  /** crown height, temple width, cheek width, cheek height, chin (head space: 100 = half a head) */
  skull: [number, number, number, number, number];
  ear: { kind: EarKind; x: number; y: number; len: number; w: number; a: number };
  muzzle: MuzzleKind;
  eyes: { x: number; y: number; r: number; iris: string; slit?: boolean };
  whiskers?: boolean;
  horns?: 'cow' | 'goat' | 'antlers' | 'unicorn' | 'giraffe' | 'dragon' | 'tusks';
  mane?: 'lion' | 'horse';
  nose: string;
}
export interface Four {
  family: 'four';
  len: number; rc: number; rh: number;
  leg: number; legW: [number, number]; foot: 'paw' | 'hoof' | 'round';
  neck: number; neckA: number;
  tail: TailKind; tailLen: number;
  /** coat, pale parts (belly, muzzle), dark parts (points, patches), inside of the ears */
  colours: [string, string, string, string];
  coat: Coat;
  face: Face;
  /** How it sits when nobody has told it to do anything. */
  rest?: 'sit' | 'stand';
  wings?: boolean;
  sound?: string;
}
export interface Bird {
  family: 'bird';
  /** Half the body's length and height, and how upright it stands (degrees). */
  rx: number; ry: number; up: number;
  leg: number; neck: number;
  tail: 'fan' | 'short' | 'long' | 'cock'; tailLen: number;
  colours: [string, string, string, string]; // body, front, wing, legs and beak
  face: Face;
  crest?: 'cock' | 'parrot' | 'crown';
  flightless?: boolean;
  sound?: string;
}
export interface Other {
  family: 'fish' | 'shark' | 'whale' | 'octopus' | 'jellyfish' | 'crab' | 'bee' | 'butterfly' | 'ladybird' | 'spider' | 'snail' | 'snake' | 'frog' | 'ghost' | 'robot' | 'alien' | 'monster';
  w: number; h: number;
  colours: [string, string, string, string];
  /** Lives in the air or the water: never stands on the floor. */
  floats?: boolean;
  sound?: string;
}
export type Creature = Four | Bird | Other;

const CAT: Four = {
  family: 'four', len: 122, rc: 42, rh: 45, leg: 74, legW: [30, 21], foot: 'paw', neck: 30, neckA: 58, tail: 'cat', tailLen: 168,
  colours: ['#f0a04b', '#fff1dc', '#c9702a', '#ffb3b3'], coat: 'tabby', rest: 'sit', sound: 'meow',
  face: { size: 0.66, skull: [80, 92, 100, 28, 74], ear: { kind: 'point', x: 56, y: -62, len: 66, w: 62, a: 20 }, muzzle: 'cat', eyes: { x: 40, y: -4, r: 23, iris: '#8ccf5a', slit: true }, whiskers: true, nose: '#e8798a' },
};
const DOG: Four = {
  family: 'four', len: 168, rc: 58, rh: 50, leg: 108, legW: [40, 27], foot: 'paw', neck: 52, neckA: 60, tail: 'dog', tailLen: 118,
  colours: ['#c98b4e', '#fff0da', '#7c4a26', '#e9a08c'], coat: 'saddle', rest: 'stand', sound: 'woof',
  face: { size: 0.78, skull: [82, 86, 84, 22, 78], ear: { kind: 'flop', x: 70, y: -52, len: 92, w: 52, a: 14 }, muzzle: 'dog', eyes: { x: 36, y: -10, r: 19, iris: '#5a3418' }, nose: '#2a2024' },
};
const HORSE: Four = {
  family: 'four', len: 290, rc: 98, rh: 98, leg: 262, legW: [66, 31], foot: 'hoof', neck: 205, neckA: 56, tail: 'hair', tailLen: 250,
  colours: ['#a9683a', '#e9c9a4', '#3b2318', '#d99a86'], coat: 'socks', rest: 'stand', sound: 'neigh',
  face: { size: 0.92, skull: [74, 62, 56, 20, 60], ear: { kind: 'leaf', x: 34, y: -66, len: 58, w: 30, a: 10 }, muzzle: 'long', eyes: { x: 42, y: -14, r: 19, iris: '#3a2212' }, mane: 'horse', nose: '#4a2a24' },
};
const BEAR: Four = {
  family: 'four', len: 214, rc: 104, rh: 108, leg: 104, legW: [84, 62], foot: 'round', neck: 60, neckA: 42, tail: 'puff', tailLen: 40,
  colours: ['#8a5a36', '#dcb98f', '#5b3820', '#c98f78'], coat: 'plain', rest: 'stand', sound: 'grr',
  face: { size: 1.08, skull: [82, 94, 100, 24, 80], ear: { kind: 'round', x: 66, y: -62, len: 46, w: 52, a: 26 }, muzzle: 'dog', eyes: { x: 38, y: -10, r: 16, iris: '#2e1c12' }, nose: '#2a2024' },
};
const LION: Four = {
  family: 'four', len: 246, rc: 84, rh: 74, leg: 138, legW: [60, 42], foot: 'paw', neck: 64, neckA: 52, tail: 'tuft', tailLen: 230,
  colours: ['#e9ae55', '#fff0d2', '#a4551f', '#d98a78'], coat: 'plain', rest: 'stand', sound: 'roar',
  face: { size: 1.02, skull: [80, 86, 92, 26, 80], ear: { kind: 'round', x: 72, y: -58, len: 40, w: 46, a: 30 }, muzzle: 'cat', eyes: { x: 38, y: -6, r: 19, iris: '#d9932a' }, mane: 'lion', whiskers: true, nose: '#8d4a42' },
};
const COW: Four = {
  family: 'four', len: 312, rc: 110, rh: 104, leg: 168, legW: [66, 42], foot: 'hoof', neck: 88, neckA: 38, tail: 'tuft', tailLen: 210,
  colours: ['#fbf6ee', '#f3b8b0', '#2f2a2e', '#f0a7a0'], coat: 'patches', rest: 'stand', sound: 'moo',
  face: { size: 1.06, skull: [74, 72, 60, 20, 60], ear: { kind: 'leaf', x: 74, y: -36, len: 66, w: 40, a: 78 }, muzzle: 'long', eyes: { x: 44, y: -12, r: 19, iris: '#3a2212' }, horns: 'cow', nose: '#8d4d4a' },
};
const RABBIT: Four = {
  family: 'four', len: 66, rc: 38, rh: 50, leg: 42, legW: [28, 20], foot: 'paw', neck: 24, neckA: 62, tail: 'puff', tailLen: 30,
  colours: ['#d9c3ab', '#fffaf2', '#a5876a', '#f6b3b3'], coat: 'plain', rest: 'sit',
  face: { size: 0.54, skull: [80, 80, 90, 28, 76], ear: { kind: 'long', x: 32, y: -70, len: 138, w: 42, a: 8 }, muzzle: 'rodent', eyes: { x: 44, y: -8, r: 20, iris: '#3b2414' }, whiskers: true, nose: '#e8798a' },
};

const four = (base: Four, more: Partial<Omit<Four, 'face'>>, face: Partial<Face> = {}): Four => ({ ...base, ...more, face: { ...base.face, ...face } });

const BIRD: Bird = {
  family: 'bird', rx: 62, ry: 46, up: 28, leg: 40, neck: 34, tail: 'long', tailLen: 74,
  colours: ['#4aa3e0', '#fff0d8', '#2d6fb0', '#f2a23a'], sound: 'tweet',
  face: { size: 0.44, skull: [90, 92, 92, 10, 84], ear: { kind: 'none', x: 0, y: 0, len: 0, w: 0, a: 0 }, muzzle: 'beak', eyes: { x: 40, y: -10, r: 24, iris: '#1d1a22' }, nose: '#f2a23a' },
};
const bird = (more: Partial<Omit<Bird, 'face'>>, face: Partial<Face> = {}): Bird => ({ ...BIRD, ...more, face: { ...BIRD.face, ...face } });

export const CREATURES: Record<string, Creature> = {
  cat: CAT,
  kitten: four(CAT, { len: 84, rc: 32, rh: 34, leg: 46, legW: [24, 18], tailLen: 104 }, { size: 0.58, eyes: { x: 41, y: 2, r: 26, iris: '#7cc6e8' } }),
  dog: DOG,
  puppy: four(DOG, { len: 104, rc: 42, rh: 40, leg: 56, legW: [32, 25], neck: 34, tailLen: 74 }, { size: 0.68, eyes: { x: 36, y: -4, r: 22, iris: '#4a2a14' } }),
  dachshund: four(DOG, { len: 230, rc: 50, rh: 46, leg: 46, legW: [32, 25], neck: 46, colours: ['#8a4b26', '#e2a468', '#4a2410', '#d98f78'], coat: 'plain', tail: 'thin', tailLen: 120 }, { size: 0.66, ear: { kind: 'flop', x: 72, y: -40, len: 116, w: 54, a: 6 } }),
  shiba: four(DOG, { colours: ['#e59a4e', '#fff4e4', '#b56a28', '#f0b3a0'], coat: 'mask', tail: 'curl', tailLen: 90 }, { ear: { kind: 'point', x: 54, y: -64, len: 50, w: 50, a: 16 } }),
  husky: four(DOG, { len: 176, colours: ['#7d8797', '#fbfbfd', '#4a5263', '#e9b0a8'], coat: 'mask', tail: 'bushy', tailLen: 130 }, { ear: { kind: 'point', x: 54, y: -66, len: 56, w: 50, a: 12 }, eyes: { x: 36, y: -10, r: 19, iris: '#6fb8ea' } }),
  corgi: four(DOG, { len: 190, rc: 58, rh: 54, leg: 50, legW: [36, 27], neck: 44, colours: ['#e59a4e', '#fffaf2', '#b56a28', '#f0b3a0'], coat: 'mask', tail: 'puff', tailLen: 26 }, { ear: { kind: 'point', x: 56, y: -66, len: 74, w: 60, a: 18 } }),
  retriever: four(DOG, { len: 180, rc: 64, colours: ['#e9b765', '#fff1d2', '#c08a3c', '#e9a08c'], coat: 'plain', tail: 'bushy', tailLen: 140 }, { size: 0.82 }),
  'german-shepherd': four(DOG, { len: 186, rc: 62, leg: 118, colours: ['#c58a4a', '#f0d2a0', '#33272a', '#d99a86'], coat: 'saddle', tail: 'bushy', tailLen: 146 }, { ear: { kind: 'point', x: 54, y: -68, len: 66, w: 52, a: 10 } }),
  dalmatian: four(DOG, { len: 176, leg: 116, colours: ['#fbfaf7', '#ffffff', '#2c2930', '#f0b3a0'], coat: 'spots', tail: 'thin', tailLen: 130 }),
  pug: four(DOG, { len: 112, rc: 54, rh: 46, leg: 54, legW: [34, 26], neck: 30, neckA: 50, colours: ['#e2bd8e', '#f6e2c4', '#3a2c2c', '#e9a08c'], coat: 'plain', tail: 'curl', tailLen: 44 }, { size: 0.76, skull: [76, 88, 96, 26, 74], ear: { kind: 'fold', x: 68, y: -54, len: 42, w: 40, a: 20 }, eyes: { x: 38, y: -4, r: 25, iris: '#3a2212' } }),
  chihuahua: four(DOG, { len: 82, rc: 32, rh: 28, leg: 56, legW: [20, 14], neck: 34, colours: ['#d9a566', '#fff0da', '#9c6a34', '#f3b6bc'], coat: 'plain', tail: 'thin', tailLen: 74 }, { size: 0.56, ear: { kind: 'point', x: 66, y: -56, len: 88, w: 66, a: 30 }, eyes: { x: 38, y: -4, r: 25, iris: '#2e1c12' } }),
  greyhound: four(DOG, { len: 192, rc: 54, rh: 38, leg: 138, legW: [34, 20], neck: 74, colours: ['#8f95a3', '#e9ebf0', '#5e6472', '#d9a8a0'], coat: 'plain', tail: 'thin', tailLen: 160 }, { size: 0.68, skull: [72, 78, 74, 20, 78], ear: { kind: 'fold', x: 60, y: -58, len: 48, w: 36, a: 26 } }),
  poodle: four(DOG, { colours: ['#fbf3ea', '#fffaf4', '#d9c8b8', '#f0b3a0'], coat: 'wool', tail: 'puff', tailLen: 60 }),
  bulldog: four(DOG, { len: 140, rc: 72, rh: 58, leg: 66, legW: [48, 38], neck: 36, neckA: 40, colours: ['#d8a876', '#fff4e6', '#8f6238', '#e9a08c'], coat: 'patches', tail: 'puff', tailLen: 24 }, { size: 0.88, skull: [72, 88, 102, 30, 82], ear: { kind: 'fold', x: 72, y: -54, len: 46, w: 40, a: 24 } }),
  wolf: four(DOG, { len: 196, rc: 64, leg: 126, colours: ['#7b7f8c', '#e6e6ea', '#474b58', '#c99a94'], coat: 'mask', tail: 'bushy', tailLen: 150, sound: 'awoo' }, { ear: { kind: 'point', x: 54, y: -68, len: 62, w: 52, a: 12 }, muzzle: 'fox', eyes: { x: 36, y: -8, r: 18, iris: '#e0b33a' } }),
  fox: four(CAT, { len: 138, rc: 44, rh: 42, leg: 92, legW: [32, 20], neck: 40, colours: ['#ee7a33', '#fff6ea', '#4a2a22', '#3b2320'], coat: 'mask', tail: 'bushy', tailLen: 176, rest: 'stand', sound: 'yip' }, { size: 0.68, skull: [76, 90, 98, 20, 70], ear: { kind: 'point', x: 56, y: -66, len: 76, w: 58, a: 16 }, muzzle: 'fox', eyes: { x: 38, y: -4, r: 18, iris: '#c9822a' }, nose: '#2a2024', whiskers: false }),
  lion: LION,
  lioness: four(LION, {}, { mane: undefined }),
  tiger: four(LION, { colours: ['#f29438', '#fff4e4', '#3a2320', '#d98a78'], coat: 'tiger', tail: 'cat', tailLen: 250 }, { mane: undefined, eyes: { x: 38, y: -6, r: 19, iris: '#8fbf4a' } }),
  leopard: four(LION, { colours: ['#edb95e', '#fff2d8', '#7a4a20', '#d98a78'], coat: 'spots', tail: 'cat', tailLen: 250 }, { size: 0.9, mane: undefined, eyes: { x: 38, y: -6, r: 19, iris: '#9fbf4a' } }),
  panther: four(LION, { colours: ['#33303f', '#4a4658', '#1f1c28', '#8a6a78'], tail: 'cat', tailLen: 250 }, { size: 0.9, mane: undefined, eyes: { x: 38, y: -6, r: 19, iris: '#e8c93a' } }),
  bear: BEAR,
  'polar-bear': four(BEAR, { colours: ['#f7f7f3', '#ffffff', '#d5dbe2', '#cbb9b9'] }),
  panda: four(BEAR, { colours: ['#fbf9f4', '#ffffff', '#2a272e', '#4a4650'], coat: 'panda' }),
  koala: four(BEAR, { len: 96, rc: 58, rh: 62, leg: 50, legW: [42, 34], neck: 34, neckA: 62, colours: ['#9aa3b2', '#f3f3f6', '#6a7382', '#f0c0c4'], rest: 'sit' }, { size: 0.82, muzzle: 'koala', ear: { kind: 'tuft', x: 88, y: -36, len: 66, w: 72, a: 50 }, eyes: { x: 42, y: -8, r: 14, iris: '#2a2024' } }),
  rabbit: RABBIT,
  mouse: four(RABBIT, { len: 42, rc: 23, rh: 28, leg: 22, legW: [15, 11], neck: 14, tail: 'thin', tailLen: 96, colours: ['#a9a6b2', '#f3eff2', '#7a7684', '#f3b6bc'], sound: 'squeak' }, { size: 0.36, skull: [76, 80, 78, 24, 84], ear: { kind: 'round', x: 72, y: -58, len: 74, w: 84, a: 26 } }),
  hamster: four(RABBIT, { len: 40, rc: 34, rh: 40, leg: 20, legW: [16, 13], neck: 10, neckA: 40, tail: 'puff', tailLen: 12, colours: ['#e8ad62', '#fff8ee', '#b87a34', '#f3b6bc'], coat: 'saddle', sound: 'squeak' }, { size: 0.46, skull: [78, 88, 108, 32, 78], ear: { kind: 'round', x: 62, y: -66, len: 38, w: 42, a: 24 } }),
  squirrel: four(RABBIT, { len: 58, rc: 34, rh: 42, leg: 38, legW: [24, 17], tail: 'up', tailLen: 170, colours: ['#c96f35', '#fff0dc', '#8a4418', '#f0a58c'] }, { size: 0.48, ear: { kind: 'point', x: 50, y: -70, len: 58, w: 36, a: 14 } }),
  hedgehog: four(RABBIT, { len: 62, rc: 40, rh: 46, leg: 20, legW: [18, 14], neck: 22, neckA: 12, tail: 'none', tailLen: 0, colours: ['#e8cba6', '#fff2de', '#6a4a36', '#e9a08c'], coat: 'spines', rest: 'stand' }, { size: 0.42, muzzle: 'fox', ear: { kind: 'round', x: 60, y: -58, len: 32, w: 36, a: 26 }, whiskers: false, nose: '#2a2024' }),
  raccoon: four(CAT, { len: 128, rc: 48, rh: 54, leg: 62, legW: [32, 23], colours: ['#8d8f9b', '#f2f1f3', '#33323b', '#c9b0b0'], coat: 'mask', tail: 'bushy', tailLen: 140, rest: 'stand', sound: undefined }, { muzzle: 'fox', ear: { kind: 'round', x: 60, y: -62, len: 46, w: 44, a: 22 }, eyes: { x: 38, y: -2, r: 18, iris: '#2a1c14' }, nose: '#2a2024' }),
  monkey: four(CAT, { len: 100, rc: 48, rh: 46, leg: 78, legW: [32, 24], foot: 'round', neck: 34, neckA: 62, tail: 'thin', tailLen: 210, colours: ['#8a5632', '#f3cfa3', '#5a3218', '#f3cfa3'], coat: 'plain', sound: 'ooh ooh' }, { size: 0.76, skull: [80, 82, 82, 24, 80], muzzle: 'monkey', ear: { kind: 'round', x: 88, y: -4, len: 50, w: 56, a: 84 }, eyes: { x: 28, y: -12, r: 18, iris: '#3b2414' }, whiskers: false, nose: '#5a3218' }),
  pig: four(BEAR, { len: 172, rc: 78, rh: 80, leg: 62, legW: [44, 32], foot: 'hoof', neck: 42, neckA: 30, tail: 'curl', tailLen: 46, colours: ['#f7b3b8', '#f99aa5', '#d97a88', '#f58a98'], sound: 'oink' }, { size: 0.86, skull: [78, 84, 92, 24, 78], ear: { kind: 'fold', x: 58, y: -66, len: 58, w: 50, a: 16 }, muzzle: 'pig', eyes: { x: 38, y: -16, r: 17, iris: '#3b2414' }, nose: '#d97a88' }),
  sheep: four(BEAR, { len: 150, rc: 84, rh: 86, leg: 82, legW: [30, 24], foot: 'hoof', neck: 56, neckA: 44, tail: 'puff', tailLen: 30, colours: ['#fbf7ee', '#f3ead9', '#3f3a42', '#e9a9a0'], coat: 'wool', sound: 'baa' }, { size: 0.64, skull: [70, 64, 58, 20, 74], ear: { kind: 'leaf', x: 68, y: -26, len: 54, w: 32, a: 82 }, muzzle: 'flat', eyes: { x: 34, y: -8, r: 17, iris: '#d9a93a' }, nose: '#2a2024' }),
  goat: four(DOG, { len: 176, rc: 64, rh: 60, leg: 118, legW: [36, 24], foot: 'hoof', neck: 74, neckA: 56, tail: 'puff', tailLen: 34, colours: ['#efe6d8', '#fffaf0', '#8d7258', '#e9a9a0'], coat: 'patches', sound: 'meh' }, { size: 0.72, skull: [72, 62, 54, 20, 60], ear: { kind: 'leaf', x: 62, y: -34, len: 66, w: 32, a: 96 }, muzzle: 'long', horns: 'goat', eyes: { x: 38, y: -12, r: 18, iris: '#d9a93a' }, nose: '#5a3a34' }),
  cow: COW,
  bull: four(COW, { rc: 128, colours: ['#6e3d24', '#d9b08a', '#3a1f12', '#c98a78'], coat: 'plain' }),
  horse: HORSE,
  pony: four(HORSE, { len: 210, rc: 84, rh: 82, leg: 150, legW: [54, 32], neck: 128, tailLen: 180, colours: ['#e0b07a', '#fbeedd', '#8d5a30', '#e9a898'] }, { size: 0.8 }),
  donkey: four(HORSE, { len: 220, rc: 84, rh: 80, leg: 176, legW: [52, 30], neck: 128, tail: 'tuft', tailLen: 170, colours: ['#938b8c', '#eee9e4', '#4d4648', '#d9a0a0'], coat: 'plain', sound: 'hee-haw' }, { size: 0.86, ear: { kind: 'long', x: 38, y: -66, len: 112, w: 36, a: 18 } }),
  zebra: four(HORSE, { leg: 236, neck: 178, tail: 'tuft', tailLen: 190, colours: ['#fbf8f2', '#efe8de', '#25222a', '#c9b0b0'], coat: 'zebra' }),
  unicorn: four(HORSE, { colours: ['#fdf6ff', '#ffe1f0', '#c58bf0', '#ffc1dc'], coat: 'plain' }, { horns: 'unicorn', eyes: { x: 42, y: -14, r: 22, iris: '#7a4fd0' } }),
  deer: four(HORSE, { len: 216, rc: 72, rh: 68, leg: 214, legW: [46, 24], neck: 140, neckA: 62, tail: 'puff', tailLen: 40, colours: ['#c07a40', '#fdeed8', '#7a4520', '#e9a898'], coat: 'spots', sound: undefined }, { size: 0.76, ear: { kind: 'leaf', x: 62, y: -44, len: 74, w: 38, a: 62 }, mane: undefined, horns: 'antlers' }),
  giraffe: four(HORSE, { len: 214, rc: 96, rh: 78, leg: 300, legW: [58, 34], neck: 400, neckA: 72, tail: 'tuft', tailLen: 200, colours: ['#f5d08a', '#fff2d8', '#b5702e', '#e9a898'], coat: 'giraffe', sound: undefined }, { size: 0.86, ear: { kind: 'leaf', x: 58, y: -42, len: 58, w: 34, a: 74 }, mane: undefined, horns: 'giraffe' }),
  llama: four(HORSE, { len: 186, rc: 88, rh: 84, leg: 150, legW: [44, 32], neck: 200, neckA: 74, tail: 'puff', tailLen: 50, colours: ['#f3e6d2', '#fffaf0', '#c9ac88', '#e9b0a0'], coat: 'wool', sound: 'hum' }, { size: 0.7, mane: undefined, ear: { kind: 'leaf', x: 34, y: -68, len: 74, w: 30, a: 8 } }),
  elephant: four(BEAR, { len: 300, rc: 164, rh: 152, leg: 164, legW: [104, 86], foot: 'round', neck: 116, neckA: 34, tail: 'tuft', tailLen: 150, colours: ['#9aa6b8', '#b9c3d1', '#6d788c', '#e6b3b8'], sound: 'toot' }, { size: 1.42, skull: [84, 80, 74, 18, 70], ear: { kind: 'fan', x: 72, y: -26, len: 118, w: 124, a: 90 }, muzzle: 'trunk', horns: 'tusks', eyes: { x: 40, y: -8, r: 13, iris: '#3b2414' }, nose: '#6d788c' }),
  hippo: four(BEAR, { len: 260, rc: 130, rh: 126, leg: 76, legW: [76, 62], foot: 'round', neck: 74, neckA: 24, tail: 'puff', tailLen: 26, colours: ['#a795b0', '#e0b9c2', '#77667f', '#e6a3b0'], sound: undefined }, { size: 1.2, skull: [72, 66, 70, 14, 60], ear: { kind: 'round', x: 56, y: -66, len: 26, w: 26, a: 22 }, muzzle: 'snout', eyes: { x: 40, y: -30, r: 14, iris: '#3b2414' }, nose: '#77667f' }),
  turtle: four(BEAR, { len: 110, rc: 40, rh: 40, leg: 26, legW: [36, 30], foot: 'round', neck: 70, neckA: 28, tail: 'thin', tailLen: 26, colours: ['#8fc36a', '#e9efb4', '#6a7a3a', '#8fc36a'], coat: 'shell', sound: undefined }, { size: 0.42, skull: [80, 84, 88, 20, 74], ear: { kind: 'none', x: 0, y: 0, len: 0, w: 0, a: 0 }, muzzle: 'flat', eyes: { x: 42, y: -14, r: 20, iris: '#2a2024' }, nose: '#5a7a3a' }),
  crocodile: four(BEAR, { len: 270, rc: 58, rh: 62, leg: 36, legW: [44, 34], foot: 'paw', neck: 58, neckA: 16, tail: 'thick', tailLen: 230, colours: ['#6fa85a', '#e6efb8', '#3f7040', '#6fa85a'], coat: 'scales', sound: 'snap' }, { size: 0.78, skull: [58, 66, 70, 14, 50], ear: { kind: 'none', x: 0, y: 0, len: 0, w: 0, a: 0 }, muzzle: 'snout', eyes: { x: 34, y: -48, r: 19, iris: '#d9c13a', slit: true }, nose: '#3f7040' }),
  dinosaur: four(HORSE, { len: 250, rc: 112, rh: 118, leg: 120, legW: [84, 64], foot: 'round', neck: 260, neckA: 64, tail: 'thick', tailLen: 280, colours: ['#6fbf8a', '#eef4c0', '#3f8a62', '#6fbf8a'], coat: 'scales', sound: 'rawr' }, { size: 0.92, skull: [70, 72, 78, 20, 66], ear: { kind: 'none', x: 0, y: 0, len: 0, w: 0, a: 0 }, muzzle: 'snout', mane: undefined, eyes: { x: 38, y: -20, r: 20, iris: '#3b2414' }, nose: '#3f8a62' }),
  dragon: four(HORSE, { len: 230, rc: 100, rh: 100, leg: 112, legW: [70, 50], foot: 'paw', neck: 150, neckA: 60, tail: 'thick', tailLen: 260, colours: ['#d9534a', '#ffd9a0', '#8d2a34', '#ffb36b'], coat: 'scales', wings: true, sound: 'rawr' }, { size: 1.0, skull: [74, 78, 80, 20, 66], ear: { kind: 'leaf', x: 74, y: -30, len: 60, w: 40, a: 66 }, muzzle: 'snout', horns: 'dragon', mane: undefined, eyes: { x: 38, y: -14, r: 22, iris: '#ffc93c', slit: true }, nose: '#8d2a34' }),

  bird: BIRD,
  robin: bird({ colours: ['#8a6a4e', '#ee6a35', '#6a4e38', '#8a6a4e'], tail: 'short', tailLen: 44 }),
  parrot: bird({ rx: 74, ry: 50, up: 58, leg: 26, tailLen: 150, colours: ['#e2473f', '#ffd23f', '#2f7fd0', '#4a4650'], crest: 'parrot', sound: 'squawk' }, { size: 0.56, muzzle: 'hook', nose: '#3a3640' }),
  pigeon: bird({ rx: 70, ry: 48, colours: ['#8f9bb0', '#a8b6c9', '#66718a', '#e07a5f'], tail: 'short', tailLen: 58, sound: 'coo' }, { size: 0.4 }),
  crow: bird({ rx: 70, ry: 46, leg: 50, colours: ['#33313f', '#454254', '#22202c', '#4a4650'], sound: 'caw' }, { size: 0.46, nose: '#4a4650', eyes: { x: 40, y: -10, r: 22, iris: '#e8c93a' } }),
  seagull: bird({ rx: 84, ry: 52, up: 16, leg: 60, colours: ['#ffffff', '#ffffff', '#a8b4c4', '#f2b63a'], tail: 'short', tailLen: 60, sound: 'squawk' }, { size: 0.48 }),
  duck: bird({ rx: 92, ry: 60, up: 12, leg: 34, neck: 62, colours: ['#ffd94a', '#ffe98a', '#f2bb2a', '#f28a2a'], tail: 'cock', tailLen: 44, sound: 'quack' }, { size: 0.56, muzzle: 'bill' }),
  goose: bird({ rx: 116, ry: 72, up: 12, leg: 70, neck: 170, colours: ['#fdfdfb', '#ffffff', '#dfe5ea', '#f28a2a'], tail: 'cock', tailLen: 54, sound: 'honk' }, { size: 0.54, muzzle: 'bill' }),
  swan: bird({ rx: 130, ry: 76, up: 8, leg: 30, neck: 210, colours: ['#fdfdfb', '#ffffff', '#e8edf2', '#3a3640'], tail: 'cock', tailLen: 70 }, { size: 0.5, muzzle: 'bill', nose: '#f28a2a' }),
  chicken: bird({ rx: 86, ry: 68, up: 22, leg: 52, neck: 56, colours: ['#fdf6ea', '#ffffff', '#e6d3b4', '#f2a23a'], tail: 'cock', tailLen: 74, crest: 'cock', sound: 'cluck' }, { size: 0.46 }),
  rooster: bird({ rx: 90, ry: 68, up: 30, leg: 66, neck: 76, colours: ['#c9592a', '#f0a13a', '#2f5a52', '#f2a23a'], tail: 'cock', tailLen: 130, crest: 'cock', sound: 'cock-a-doodle' }, { size: 0.48 }),
  chick: bird({ rx: 44, ry: 38, up: 30, leg: 22, neck: 24, colours: ['#ffe066', '#fff0a6', '#f7c93a', '#f28a2a'], tail: 'short', tailLen: 14, sound: 'cheep' }, { size: 0.42, eyes: { x: 38, y: -6, r: 26, iris: '#1d1a22' } }),
  owl: bird({ rx: 92, ry: 66, up: 82, leg: 20, neck: 24, colours: ['#a5774d', '#f3dfc0', '#7a5231', '#f2a23a'], tail: 'short', tailLen: 40, sound: 'hoo' }, { size: 0.76, skull: [82, 96, 98, 20, 78], ear: { kind: 'point', x: 66, y: -58, len: 46, w: 44, a: 30 }, eyes: { x: 40, y: -6, r: 32, iris: '#f2b63a' } }),
  eagle: bird({ rx: 112, ry: 70, up: 60, leg: 40, neck: 46, colours: ['#6a4429', '#7d5434', '#4a2d1a', '#f2b63a'], tail: 'short', tailLen: 90, sound: 'screech' }, { size: 0.58, muzzle: 'hook', eyes: { x: 38, y: -8, r: 20, iris: '#f2b63a' }, nose: '#f2b63a' }),
  penguin: bird({ rx: 122, ry: 78, up: 84, leg: 14, neck: 26, colours: ['#2f3548', '#ffffff', '#232838', '#f2a23a'], tail: 'short', tailLen: 24, flightless: true, sound: 'honk' }, { size: 0.7, skull: [84, 88, 88, 14, 78] }),
  flamingo: bird({ rx: 100, ry: 60, up: 14, leg: 260, neck: 230, colours: ['#ff8fa8', '#ffb3c4', '#f0647f', '#f0647f'], tail: 'short', tailLen: 50 }, { size: 0.46, muzzle: 'hook', nose: '#3a3640' }),

  fish: { family: 'fish', w: 190, h: 120, colours: ['#ff8a3a', '#ffffff', '#d95a1e', '#ffc93c'], floats: true },
  goldfish: { family: 'fish', w: 130, h: 90, colours: ['#ff9b2e', '#ffd08a', '#e8701a', '#ffb45a'], floats: true },
  shark: { family: 'shark', w: 560, h: 230, colours: ['#7f93ab', '#f3f6f9', '#5a6d85', '#ffffff'], floats: true },
  dolphin: { family: 'shark', w: 440, h: 180, colours: ['#6fa9d4', '#eaf5fb', '#4a83b0', '#ffffff'], floats: true, sound: 'eee' },
  whale: { family: 'whale', w: 820, h: 400, colours: ['#4f7fb5', '#dfeaf5', '#345c8d', '#ffffff'], floats: true },
  octopus: { family: 'octopus', w: 330, h: 330, colours: ['#e8648a', '#ffc1d2', '#b83f68', '#ffffff'], floats: true },
  jellyfish: { family: 'jellyfish', w: 200, h: 300, colours: ['#c79bff', '#f1e4ff', '#8f5fd6', '#ffffff'], floats: true },
  crab: { family: 'crab', w: 260, h: 150, colours: ['#f0573f', '#ffc2a8', '#b8321f', '#ffffff'] },
  bee: { family: 'bee', w: 120, h: 100, colours: ['#ffd23f', '#2a2024', '#e0a51e', '#e6f3ff'], floats: true, sound: 'bzz' },
  butterfly: { family: 'butterfly', w: 150, h: 130, colours: ['#7a5cf0', '#ffc93c', '#3b2a80', '#2a2024'], floats: true },
  ladybird: { family: 'ladybird', w: 110, h: 76, colours: ['#e33b3b', '#2a2024', '#a81e1e', '#ffffff'] },
  spider: { family: 'spider', w: 150, h: 100, colours: ['#3a3344', '#6a5f7a', '#241f2c', '#ffffff'] },
  snail: { family: 'snail', w: 170, h: 120, colours: ['#e9c08a', '#c9743a', '#8d4a20', '#ffffff'] },
  snake: { family: 'snake', w: 300, h: 190, colours: ['#6cbf5a', '#e9efb4', '#3f8a3a', '#e0405a'], sound: 'hiss' },
  frog: { family: 'frog', w: 180, h: 140, colours: ['#6cc04a', '#eef4b8', '#3f8a2e', '#ffffff'], sound: 'ribbit' },
  ghost: { family: 'ghost', w: 260, h: 340, colours: ['#fdfdff', '#dfe6ff', '#b4c0ee', '#ff9ebc'], floats: true, sound: 'boo' },
  robot: { family: 'robot', w: 300, h: 460, colours: ['#a8b8cc', '#e8eef5', '#5a6b84', '#4ad6e8'], sound: 'beep' },
  alien: { family: 'alien', w: 240, h: 430, colours: ['#7fd66a', '#c9f2b4', '#3f9a3a', '#2a2040'], sound: 'zorp' },
  monster: { family: 'monster', w: 400, h: 480, colours: ['#8a6af0', '#cdbcff', '#5a3fc0', '#ffe066'], sound: 'rawr' },
};

export const CREATURE_ALSO: Record<string, string> = {
  dogs: 'dog', cats: 'cat', bunny: 'rabbit', hare: 'rabbit', rat: 'mouse', gerbil: 'hamster', 'guinea-pig': 'hamster', chipmunk: 'squirrel', hog: 'pig', piglet: 'pig', boar: 'pig', lamb: 'sheep', ram: 'goat', calf: 'cow', ox: 'bull', buffalo: 'bull', bison: 'bull', stallion: 'horse', foal: 'pony', mule: 'donkey', alpaca: 'llama', camel: 'llama', moose: 'deer', reindeer: 'deer', stag: 'deer', antelope: 'deer', cheetah: 'leopard', jaguar: 'leopard', puma: 'lioness', cougar: 'lioness', lynx: 'cat', tabby: 'cat', labrador: 'retriever', lab: 'retriever', 'golden-retriever': 'retriever', alsatian: 'german-shepherd', whippet: 'greyhound', collie: 'dog', spaniel: 'dog', beagle: 'dog', terrier: 'puppy', 'sausage-dog': 'dachshund', ape: 'monkey', gorilla: 'monkey', chimp: 'monkey', chimpanzee: 'monkey', orangutan: 'monkey', 'grizzly-bear': 'bear', grizzly: 'bear', otter: 'raccoon', badger: 'raccoon', skunk: 'raccoon', beaver: 'raccoon', ferret: 'raccoon', meerkat: 'raccoon', sloth: 'koala', kangaroo: 'rabbit', rhino: 'hippo', rhinoceros: 'hippo', hippopotamus: 'hippo', tortoise: 'turtle', alligator: 'crocodile', croc: 'crocodile', lizard: 'crocodile', gecko: 'crocodile', chameleon: 'crocodile', 't-rex': 'dinosaur', trex: 'dinosaur', diplodocus: 'dinosaur', wyvern: 'dragon', hen: 'chicken', cockerel: 'rooster', turkey: 'rooster', duckling: 'chick', 'baby-chick': 'chick', gull: 'seagull', raven: 'crow', magpie: 'crow', blackbird: 'crow', sparrow: 'robin', bluebird: 'bird', canary: 'chick', budgie: 'parrot', toucan: 'parrot', macaw: 'parrot', hawk: 'eagle', falcon: 'eagle', vulture: 'eagle', ostrich: 'flamingo', stork: 'flamingo', heron: 'flamingo', dove: 'pigeon', clownfish: 'fish', tuna: 'fish', salmon: 'fish', orca: 'whale', squid: 'octopus', lobster: 'crab', wasp: 'bee', bumblebee: 'bee', fly: 'bee', moth: 'butterfly', dragonfly: 'butterfly', beetle: 'ladybird', ladybug: 'ladybird', bug: 'ladybird', ant: 'spider', slug: 'snail', worm: 'snake', cobra: 'snake', python: 'snake', toad: 'frog', spirit: 'ghost', android: 'robot', bot: 'robot', martian: 'alien', ogre: 'monster', troll: 'monster', yeti: 'monster', bigfoot: 'monster', beast: 'monster', creature: 'monster',
};

export function creatureName(name: string | undefined): string | undefined {
  const key = (name ?? '').trim().toLowerCase().replace(/[\s_]+/g, '-');
  if (!key) return undefined;
  for (const k of [key, key.replace(/s$/, ''), key.replace(/ies$/, 'y')]) {
    if (CREATURES[k]) return k;
    if (CREATURE_ALSO[k]) return CREATURE_ALSO[k];
  }
  const cut = key.indexOf('-');
  return cut > 0 ? creatureName(key.slice(cut + 1)) : undefined;
}
export const creatureFor = (name: string | undefined): Creature => CREATURES[creatureName(name) ?? 'cat']!;

/** How wide and tall it is, in people's units: for framing it and standing it on things. */
export function extentOf(c: Creature): { w: number; h: number; back: number } {
  if (c.family === 'four') {
    const h = headHeight(c) + 118 * c.face.size;
    return { w: c.len + c.rc + c.rh + 120 * c.face.size, h, back: c.leg + c.rc * 1.7 };
  }
  if (c.family === 'bird') {
    const up = Math.sin((c.up * Math.PI) / 180);
    const tall = c.leg + c.rx * up + c.ry + c.neck + 150 * c.face.size;
    return { w: 2 * c.rx * (1 - 0.4 * up) + 110 * c.face.size, h: tall, back: c.leg + c.ry * 2 };
  }
  return { w: c.w, h: c.h, back: c.h * 0.8 };
}
const headHeight = (c: Four) => c.leg + c.rc * 0.8 + (c.neck + 40 * c.face.size) * Math.sin((c.neckA * Math.PI) / 180) + 20 * c.face.size;

// ---- how they move -----------------------------------------------------------------------

export interface BeastPose {
  sit: number; lie: number; rear: number; // haunches down, belly down, up on the back legs
  air: number; squash: number; spin: number;
  pitch: number; tilt: number; yaw: number; hx: number; hy: number; // the head: nod, cock, turn, reach
  open: number; smile: number; lid: number; wide: number; brow: number; knit: number; tongue: number;
  gx: number; gy: number;
  ears: number; // 1 pinned back, -1 pricked forward
  tailA: number; tailW: number; tailHz: number; // raised, how wide it swings, how fast
  arch: number; // back up (a fright, a stretch down is negative)
  stride: number; lift: number; hz: number; gallop: number; // legs
  px: number; py: number; pk: number; // front paw put somewhere, and how much
  flap: number; flapHz: number; // wings
  shiver: number;
  curl: number; // asleep in a ball
}
export const STILL: BeastPose = {
  sit: 0, lie: 0, rear: 0, air: 0, squash: 0, spin: 0, pitch: 0, tilt: 0, yaw: 0.45, hx: 0, hy: 0, open: 0, smile: 0.3, lid: 0.06, wide: 0, brow: 0, knit: 0, tongue: 0,
  gx: 0.2, gy: 0, ears: 0, tailA: 0, tailW: 10, tailHz: 0.35, arch: 0, stride: 0, lift: 0, hz: 1, gallop: 0, px: 0, py: 0, pk: 0, flap: 0, flapHz: 5, shiver: 0, curl: 0,
};

export const BEAST_FEELINGS: Record<string, Partial<BeastPose>> = {
  neutral: {},
  happy: { smile: 0.9, brow: 0.3, tailA: 24, tailW: 22, tailHz: 1.2, open: 0.12, tongue: 0.5 },
  excited: { smile: 1, brow: 0.6, wide: 0.3, tailA: 30, tailW: 34, tailHz: 3, open: 0.3, tongue: 0.8, ears: -0.6 },
  love: { smile: 0.9, lid: 0.35, brow: 0.4, tilt: 8, tailA: 20 },
  proud: { smile: 0.6, pitch: -10, lid: 0.3, tailA: 34, ears: -0.4 },
  smug: { smile: 0.7, lid: 0.45, pitch: -6, tilt: 4 },
  sad: { smile: -0.7, knit: 0.9, ears: 0.8, pitch: 14, tailA: -34, tailW: 2, lid: 0.25, hy: 8 },
  worried: { smile: -0.4, knit: 0.8, ears: 0.5, tailA: -20, gx: 0.6 },
  scared: { smile: -0.5, wide: 0.8, knit: 0.9, ears: 1, tailA: -44, tailW: 3, shiver: 0.8, arch: 0.4 },
  angry: { smile: -0.6, knit: -1, brow: -0.4, ears: 0.8, tailW: 30, tailHz: 1.6, arch: 0.3, open: 0.12 },
  surprised: { wide: 0.9, brow: 1, open: 0.3, smile: 0, ears: -1, tailA: 40 },
  confused: { tilt: 18, brow: 0.4, knit: 0.3, ears: -0.4, smile: 0 },
  tired: { lid: 0.55, smile: -0.1, pitch: 8, ears: 0.3, tailW: 3 },
  bored: { lid: 0.5, smile: -0.2, gx: 0.9, tailW: 14, tailHz: 0.6 },
  determined: { knit: -0.7, brow: -0.2, ears: -0.6, smile: 0, pitch: 5 },
  embarrassed: { smile: 0.2, knit: 0.6, ears: 0.6, gx: -0.7, gy: 0.4, pitch: 8 },
};

const sin = Math.sin;
const pulse = (u: number, hz: number) => Math.max(0, sin(u * hz * Math.PI * 2));

/** Ground covered in a second, against the length of its legs. */
export const BEAST_PACE: Record<string, number> = { walk: 1.9, run: 6.4, sneak: 0.8, chase: 6.4, hop: 3.4, swim: 2.6, fly: 4.2, stalk: 0.8, fetch: 6.4, carry: 2.2 };

export function beastAct(action: string, u: number, dur: number): Partial<BeastPose> {
  switch (action) {
    case 'carry': case 'walk': return { stride: 1, lift: 0.26, hz: 1.35, tailW: 14, tailHz: 0.7, hy: 2.4 * sin(u * 17), tailA: 14, flap: 0.05 };
    case 'sneak': case 'stalk': return { stride: 0.8, lift: 0.2, hz: 0.62, hy: 26, hx: 14, tailW: 5, ears: -0.5, lid: 0.2, squash: -0.04, pitch: 6, gx: 0.7, flap: 0 };
    case 'fetch': case 'run': case 'chase': return { stride: 1.65, lift: 0.5, hz: 2.5, gallop: 1, hx: 10, tailA: 26, tailW: 12, tailHz: 2.4, ears: 0.6, open: 0.22, tongue: 0.6, flap: 0.3, flapHz: 3 };
    case 'hop': { const k = (u * 2.1) % 1; return { air: 0.42 * sin(k * Math.PI), squash: k > 0.86 || k < 0.1 ? -0.1 : 0.05, stride: 0, ears: 0.4 * sin(k * Math.PI), flap: 0.3 * sin(k * Math.PI) }; }
    case 'jump': case 'pounce': {
      const k = clamp(u / 0.75, 0, 1);
      if (k < 0.24) return { squash: -0.16 * smooth(k / 0.24), hy: 16, ears: -0.5, tailW: 16, tailHz: 4 };
      const q = (k - 0.24) / 0.76;
      return q < 1 ? { air: 0.9 * sin(q * Math.PI), squash: 0.08 * sin(q * Math.PI), stride: 1.5, hz: 0, gallop: 1, tailA: 30, ears: 0.4, flap: 0.8 } : { squash: -0.12 * Math.max(0, 1 - (u - 0.75) / 0.2), ears: -0.3 };
    }
    case 'sit': return { sit: smooth(u / 0.35), tailW: 12 };
    case 'beg': return { sit: smooth(u / 0.3), rear: 0.72 * smooth(u / 0.4), knit: 0.6, brow: 0.5, wide: 0.3, ears: 0.2, tailW: 20, tailHz: 2, pk: 1, px: 0.62 + 0.03 * sin(u * 12), py: 0.55 + 0.04 * sin(u * 12) };
    case 'lie': return { lie: smooth(u / 0.4), tailW: 10 };
    // Flat out: worn out, or making a great show of it.
    case 'flop': return { lie: smooth(u / 0.3), curl: 0.78 * smooth(u / 0.4), lid: 1, hy: 0, pitch: 12, smile: -0.5, knit: 0.5, open: 0.14, tongue: 1, ears: 0.9, tailA: -30, tailW: 0, squash: 0.02 * sin(u * 1.6) };
    case 'sleep': return { lie: smooth(u / 0.45), curl: smooth(u / 0.6), lid: smooth(u / 0.35), hy: 0, tailW: 2, tailHz: 0.2, squash: 0.016 * sin(u * 2.1), smile: 0.4, open: 0.04 + 0.04 * sin(u * 2.1), ears: 0.35 };
    case 'wag': return { tailA: 30, tailW: 46, tailHz: 4.4, smile: 1, open: 0.28, tongue: 1, hy: 3 * sin(u * 14), ears: 0.15, brow: 0.4, flap: 0.12, flapHz: 6 };
    case 'speak': case 'talk': { const k = pulse(u, 1.5); return { open: 0.15 + 0.75 * k, pitch: -13 * k, ears: -0.3, tailA: 14, hy: -5 * k, smile: 0.2 }; }
    case 'howl': case 'roar': { const k = smooth(u / 0.35) * (1 - smooth((u - dur + 0.4) / 0.4)); return { open: 0.95 * k, pitch: (action === 'howl' ? -44 : -16) * k, ears: 0.8 * k, knit: action === 'roar' ? -0.8 : 0.2, lid: action === 'howl' ? 0.9 * k : 0.1, hx: 10 * k, shiver: 0.4 * k }; }
    case 'hiss': return { arch: smooth(u / 0.15), open: 0.55, knit: -1, ears: 1, tailA: 60, tailW: 6, shiver: 0.7, hx: 8, smile: -0.8 };
    case 'look': return { yaw: 0.45 + 0.5 * sin(u * 1.5), ears: -0.6, gx: 0.8 * sin(u * 1.5), tilt: 5 * sin(u * 1.1), tailW: 9 };
    case 'stare': return { yaw: 0.5, gx: 0.5, ears: -0.7, lid: 0, wide: 0.15, tailW: 5, tailHz: 0.3, smile: 0 };
    case 'nod': return { pitch: 12 * sin(u * 9), smile: 0.6 };
    case 'shake-head': return { yaw: 0.9 * sin(u * 11), smile: -0.2 };
    case 'tilt': return { tilt: 22 * smooth(u / 0.18), ears: -0.8, brow: 0.6, wide: 0.2 };
    case 'eat': case 'drink': case 'sniff': { const k = smooth(u / 0.3); return { hy: 1000 * k, hx: 0, pitch: 38 * k, open: action === 'sniff' ? 0 : 0.35 * pulse(u, 2.6), tongue: action === 'drink' ? 1 : 0, ears: 0.1, tailW: 16, tailHz: 0.8, lid: 0.25 }; }
    case 'take': { const k = smooth(u / 0.24) * (1 - smooth((u - 0.34) / 0.26)); return { hy: 1000 * k, pitch: 34 * k, open: 0.5 * smooth(u / 0.2) * (1 - smooth((u - 0.26) / 0.06)), ears: -0.3, tailW: 26, tailHz: 2 }; }
    case 'drop': { const k = smooth(u / 0.2) * (1 - smooth((u - 0.3) / 0.25)); return { hy: 46 * k, pitch: 22 * k, open: 0.6 * smooth((u - 0.12) / 0.08) * (1 - smooth((u - 0.5) / 0.3)), tailW: 34, tailHz: 3, smile: 0.8 }; }
    case 'paw': case 'push': case 'swipe': case 'knock': { const k = smooth(u / 0.18) * (1 - smooth((u - 0.42) / 0.25)); return { pk: Math.max(0.0, k), px: 1.16 + 0.2 * smooth((u - 0.22) / 0.14), py: 0.6, hx: 8 * k, ears: -0.4, gx: 0.8, gy: 0.4, tailW: 20, tailHz: 1.2 }; }
    case 'wave': return { sit: 1, pk: 1, px: 0.8 + 0.14 * sin(u * 13), py: 1.25, smile: 1, brow: 0.5, tailW: 24, tailHz: 1.6, flap: 0.6, flapHz: 2.4 };
    case 'lick': case 'groom': return { sit: 1, pk: 1, px: 0.5, py: 1.0 + 0.06 * sin(u * 9), pitch: 16, lid: 0.8, tongue: 1, open: 0.14 + 0.12 * pulse(u, 1.6), hy: 10 };
    case 'scratch': return { sit: 1, tilt: 16 + 4 * sin(u * 34), lid: 0.8, smile: 0.7, shiver: 0.5, ears: 0.3 };
    case 'stretch': { const k = sin(clamp(u / Math.min(dur, 1.6), 0, 1) * Math.PI); return { arch: -1 * k, hy: 46 * k, hx: 30 * k, lid: 0.9 * k, open: 0.5 * k, tailA: 60 * k, pk: 0 }; }
    case 'shake': return { spin: 5 * sin(u * 38) * Math.max(0, 1 - u / 1), tilt: 16 * sin(u * 34) * Math.max(0, 1 - u / 1), lid: 0.8, ears: sin(u * 34), tailW: 40, tailHz: 6 };
    case 'roll': return { lie: smooth(u / 0.25), spin: -168 * smooth((u - 0.15) / 0.5) + 8 * sin(u * 7), smile: 1, tongue: 0.8, open: 0.25, stride: 0.4, hz: 1.4, lift: 0.3, lid: 0.3 };
    case 'dance': return { rear: 0.35 + 0.1 * sin(u * 12), air: 0.12 * Math.abs(sin(u * 6)), spin: 7 * sin(u * 6), tilt: 9 * sin(u * 6), tailW: 34, tailHz: 2, smile: 1, open: 0.25, pk: 1, px: 0.8 + 0.2 * sin(u * 6), py: 0.8 + 0.25 * sin(u * 12), flap: 0.5, flapHz: 2 };
    case 'cheer': case 'celebrate': return { rear: 0.6, air: 0.3 * Math.abs(sin(u * 7)), smile: 1, open: 0.55, tongue: 0.6, pk: 1, px: 0.9, py: 1.3 + 0.1 * sin(u * 14), tailW: 40, tailHz: 4, flap: 1, flapHz: 5 };
    case 'fright': case 'shock': return { air: 0.5 * Math.max(0, sin(clamp(u / 0.35, 0, 1) * Math.PI)), arch: 1 - smooth((u - 0.8) / 0.6), wide: 1, brow: 1, ears: -1, tailA: 70, tailW: 4, open: 0.5, smile: -0.3, shiver: 0.5, flap: 1, flapHz: 7 };
    case 'hide': case 'cower': return { lie: 0.8 * smooth(u / 0.25), hy: 20, hx: -14, ears: 1, wide: 0.6, knit: 0.9, shiver: 1, tailA: -30, smile: -0.4 };
    case 'fly': return { air: 0, flap: 1, flapHz: 3.4, stride: 0, tailW: 3, hx: 6 };
    case 'swim': return { tailW: 26, tailHz: 1.8, flap: 0.4, flapHz: 1.2 };
    case 'peck': { const k = pulse(u, 2.2); return { hy: 1000 * k, pitch: 50 * k, open: 0.3 * k }; }
    default: return { flap: 0 };
  }
}

export const BEAST_ACTIONS = [
  'idle', 'walk', 'run', 'sneak', 'chase', 'hop', 'jump', 'pounce', 'sit', 'lie', 'flop', 'sleep', 'beg', 'wag', 'speak', 'talk', 'howl', 'roar', 'hiss', 'look', 'stare', 'nod', 'shake-head', 'tilt',
  'eat', 'drink', 'sniff', 'paw', 'push', 'wave', 'lick', 'scratch', 'stretch', 'shake', 'roll', 'dance', 'cheer', 'shock', 'cower', 'fly', 'swim', 'peck', 'fetch', 'take', 'carry', 'drop',
];
/** Doing these it stays the way it was sitting or lying. */
const SEATED = new Set(['speak', 'talk', 'howl', 'roar', 'look', 'stare', 'nod', 'shake-head', 'tilt', 'idle', 'wag', 'paw', 'push', 'hiss']);

const KEYS = Object.keys(STILL) as Array<keyof BeastPose>;
export function mixBeast(a: BeastPose, b: BeastPose, k: number): BeastPose {
  const out = { ...b };
  for (const key of KEYS) out[key] = lerp(a[key], b[key], k);
  // How fast something swings can't be blended half way: take the new rhythm.
  out.hz = b.hz;
  out.tailHz = b.tailHz;
  out.flapHz = b.flapHz;
  return out;
}

export interface BeastAct { at: number; action: string; expression?: string; facing?: 'left' | 'right'; to?: number; target?: string }

/** Which way of resting it is in: a cat told to sit goes on sitting while it looks round. */
export function restOf(c: Creature, acts: BeastAct[], i: number): 'sit' | 'lie' | 'stand' {
  for (let n = i; n >= 0; n--) {
    const a = acts[n]!.action;
    if (['sit', 'beg', 'lick', 'groom', 'scratch', 'wave'].includes(a)) return 'sit';
    if (['lie', 'flop', 'sleep', 'roll'].includes(a)) return 'lie';
    if (!SEATED.has(a)) return 'stand';
  }
  return c.family === 'four' && c.rest === 'sit' ? 'sit' : 'stand';
}

export function beastPose(c: Creature, acts: BeastAct[], i: number, u: number, dur: number, feeling: string | undefined): BeastPose {
  const a = acts[i]!;
  const felt = BEAST_FEELINGS[a.expression ?? feeling ?? 'neutral'] ?? {};
  const rest = SEATED.has(a.action) ? restOf(c, acts, i) : 'stand';
  const done = beastAct(a.action, u, dur);
  const out: BeastPose = { ...STILL, ...(rest === 'sit' ? { sit: 1 } : rest === 'lie' ? { lie: 1 } : {}), ...felt, ...done };
  for (const key of ['pitch', 'tilt', 'hy'] as const) if (felt[key] !== undefined && done[key] !== undefined) out[key] = done[key]! + felt[key]! * 0.6;
  // Feelings win over the way a move usually looks.
  for (const key of ['smile', 'knit', 'brow'] as const) if (a.expression && felt[key] !== undefined && a.action !== 'sleep') out[key] = felt[key]!;
  return out;
}

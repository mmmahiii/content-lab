/**
 * Things that are somebody: a houseplant with opinions, a shelf that has been waiting for years.
 * A living thing is one of the cast, so it does everything people do (talks, points, picks
 * things up, walks off); its own drawing is the body, with a face on it and, if it wants them,
 * arms and legs. This file works out where those go.
 */
import type { CharacterLayer } from '../schema';
import type { Bones, Shape } from './acting';
import { homemade } from './Homemade';
import type { FaceSpot, Thing } from './kit';
import { LIBRARY, nameOf } from './library';
import type { Frame } from './poses';
import { clamp, joint, lerp, smooth, turn, type Pt } from './rig';

export type Limbs = 'all' | 'arms' | 'none';
export interface Alive {
  thing: Thing;
  name: string;
  /** Figure units per unit of the thing's own drawing. */
  s: number;
  /** Its size in figure units. */
  w: number;
  h: number;
  /** The middle of its face, from its base middle, and how wide the face is, in figure units. */
  face: { x: number; y: number; size: number };
  /** The colour the face is drawn on. */
  under: string;
  /** How far out from the middle, and how high up, its arms start. */
  half: number;
  arm: number;
  limbs: Limbs;
}

/** Where the face goes when the middle of the drawing is not the place: from the base middle, y
 *  up is negative, and how wide it is, in the thing's own units; the colour that is there; and,
 *  where the drawing is thinner than its box, how far out and how high up the arms start. */
const FACES: Record<string, FaceSpot> = {
  phone: { y: -78, size: 70, on: '#7cc6ff' }, tablet: { y: -118, size: 150, on: '#7cc6ff' }, laptop: { y: -102, size: 140, on: '#7cc6ff' }, monitor: { y: -168, size: 210, on: '#7cc6ff' },
  tv: { y: -180, size: 270, on: '#7cc6ff' }, keyboard: { y: -12, size: 64, on: '#dfe2ea' }, camera: { y: -52, size: 96, on: '#34323e' },
  'video-camera': { x: -6, y: -258, size: 92, on: '#34323e', half: 50 }, 'ring-light': { y: -455, size: 150, on: '#fffbe9', half: 30, arm: 330 },
  microphone: { y: -142, size: 66, on: '#b9bccb', half: 20 }, 'game-controller': { y: -58, size: 84, on: '#3b3a49' }, headphones: { y: -52, size: 84, on: '#cfe3ea' },
  watch: { y: -60, size: 46, on: '#ffffff', half: 22 }, hourglass: { y: -118, size: 76, on: '#dff2ff', half: 44 }, calendar: { y: -86, size: 160, on: '#fffdf6' },
  lamp: { y: -170, size: 104, on: '#f7e6b8', half: 22, arm: 110 }, 'floor-lamp': { y: -648, size: 124, on: '#f7e6b8', half: 10, arm: 470 },
  'desk-lamp': { x: 62, y: -196, size: 72, on: '#ff6b5e', half: 40, arm: 90 }, candle: { y: -48, size: 46, on: '#fff1d6' }, bulb: { y: -110, size: 88, on: '#ffe15c', half: 34, arm: 60 },
  'light-switch': { y: -60, size: 84, on: '#e4e2ea' }, torch: { y: -60, size: 40, on: '#34323e', half: 20 }, note: { y: -74, size: 132, on: '#ffd84d' },
  book: { x: 8, y: -100, size: 132, on: '#c8453b' }, newspaper: { y: -84, size: 170, on: '#f3efe4' }, ticket: { x: -22, y: -42, size: 82, on: '#ff8f5a' },
  sign: { y: -256, size: 170, on: '#fffdf6', half: 12, arm: 150 }, 'score-card': { y: -98, size: 130, on: '#fffdf6' }, cash: { y: -42, size: 84, on: '#7cc48a' }, coin: { y: -40, size: 66, on: '#ffdf7a' }, coins: { y: -62, size: 96, on: '#ffd45c' },
  pen: { y: -84, size: 40, on: '#2456d6', half: 14 }, pencil: { y: -92, size: 42, on: '#ffc93c', half: 14 }, paintbrush: { y: -120, size: 40, on: '#a9743f', half: 12 },
  'piggy-bank': { x: 10, y: -88, size: 110, on: '#ff9db5' }, box: { y: -66, size: 150, on: '#c99257' }, 'shopping-bag': { y: -82, size: 120, on: '#ff8fa3' },
  groceries: { y: -86, size: 132, on: '#d2a56d' }, briefcase: { y: -62, size: 130, on: '#7a4a2e' }, backpack: { y: -126, size: 122, on: '#ff8f3f' },
  key: { y: -98, size: 54, on: '#ffc93c', half: 14, arm: 50 }, padlock: { y: -48, size: 86, on: '#ffc93c' }, mug: { x: -2, y: -46, size: 78, on: '#ff6b5e', half: 40 },
  'tea-cup': { x: -6, y: -50, size: 92, on: '#fffdf6', half: 50 }, 'wine-glass': { y: -122, size: 70, on: '#8e1b3b', half: 12, arm: 52 }, bottle: { y: -66, size: 54, on: '#fffdf6' },
  'wine-bottle': { y: -86, size: 58, on: '#fffdf6' }, tin: { y: -28, size: 56, on: '#fff1d6' }, 'pizza-box': { y: -20, size: 52, on: '#d8a868' }, plate: { y: -16, size: 58, on: '#ffffff' },
  bowl: { y: -40, size: 82, on: '#ffc93c' }, noodles: { y: -42, size: 82, on: '#c8453b', half: 60 }, pan: { x: -70, y: -34, size: 70, on: '#34323e' },
  'fried-egg-pan': { x: -70, y: -34, size: 70, on: '#34323e' }, kettle: { x: -14, y: -66, size: 110, on: '#6fb3c9', half: 70 }, knife: { y: -122, size: 40, on: '#e9ecf3', half: 14 },
  spatula: { y: -186, size: 52, on: '#5b6070', half: 12, arm: 110 }, fork: { y: -70, size: 40, on: '#c9cbd6', half: 12 }, spoon: { y: -150, size: 44, on: '#c9cbd6', half: 10, arm: 90 },
  whisk: { y: -140, size: 54, on: '#cfe3ea', half: 12, arm: 70 }, pizza: { y: -30, size: 78, on: '#ffd45c' }, 'pizza-slice': { y: -96, size: 92, on: '#ffd45c', half: 34, arm: 60 },
  cake: { y: -70, size: 130, on: '#ff9db5' }, cupcake: { y: -78, size: 92, on: '#ff9db5' }, donut: { y: -58, size: 100, on: '#ff8fc0' },
  'ice-cream': { y: -142, size: 82, on: '#ffb3cf', half: 30, arm: 70 }, fries: { y: -52, size: 104, on: '#e63946' }, carrot: { y: -122, size: 48, on: '#ff8f3f', half: 22 },
  banana: { x: 4, y: -24, size: 60, on: '#ffd93b', half: 60, arm: 30 }, avocado: { y: -76, size: 80, on: '#c8e07a' }, cheese: { x: 20, y: -46, size: 96, on: '#ffc93c' },
  salad: { y: -36, size: 86, on: '#ffffff' }, salt: { y: -44, size: 46, on: '#fffdf6' }, 'pill-bottle': { y: -52, size: 68, on: '#fffdf6' }, glasses: { y: -24, size: 90, on: '#cfe8f5' },
  shoe: { x: -26, y: -48, size: 84, on: '#ff5a5f', half: 60 }, hat: { y: -54, size: 84, on: '#7a4a2e', half: 60 }, sock: { x: 6, y: -40, size: 72, on: '#ff8fa3', half: 40, arm: 30 },
  umbrella: { y: -382, size: 230, on: '#ff5a5f', half: 10, arm: 220 }, toothbrush: { y: -60, size: 36, on: '#3fc1b5', half: 12 }, broom: { y: -70, size: 100, on: '#ffc93c', half: 10, arm: 250 },
  thermometer: { y: -100, size: 40, on: '#eef6fb', half: 16 }, teddy: { y: -146, size: 84, on: '#a9743f', half: 58, arm: 84 }, balloon: { y: -276, size: 96, on: '#ff5a5f', half: 6, arm: 150 },
  balloons: { x: 4, y: -400, size: 110, on: '#ffc93c', half: 8, arm: 160 }, flower: { y: -158, size: 74, on: '#ff8fc0', half: 6, arm: 70 },
  bouquet: { y: -80, size: 84, on: '#fff1d6', half: 44, arm: 90 }, trophy: { y: -146, size: 86, on: '#ffc93c', half: 18, arm: 70 }, medal: { y: -46, size: 74, on: '#ffc93c', half: 40 },
  crown: { y: -34, size: 90, on: '#ffc93c' }, ring: { y: -40, size: 54, on: '#ffd45c' }, megaphone: { x: 16, y: -98, size: 84, on: '#ff5a5f', half: 50, arm: 60 },
  flag: { x: 24, y: -256, size: 120, on: '#ff5a5f', half: 8, arm: 130 }, guitar: { y: -86, size: 110, on: '#d98a3d', half: 50, arm: 150 }, dumbbell: { y: -35, size: 56, on: '#8b92a5' },
  skateboard: { y: -36, size: 60, on: '#ff5a5f' }, hammer: { y: -80, size: 36, on: '#c98f55', half: 12 }, spanner: { y: -92, size: 38, on: '#a9b0c0', half: 12 },
  drill: { x: -6, y: -118, size: 84, on: '#ffb52e', half: 40, arm: 70 }, ladder: { y: -420, size: 130, on: '#d9a066', half: 50 }, 'paint-bucket': { y: -50, size: 96, on: '#b9bccb' },
  'magnifying-glass': { y: -140, size: 76, on: '#dff2ff', half: 12, arm: 60 }, bomb: { y: -56, size: 96, on: '#2c2b36' }, sword: { y: -180, size: 42, on: '#dfe2ea', half: 14 },
  wand: { y: -80, size: 34, on: '#2c2b36', half: 12 }, 'question-mark': { x: 4, y: -130, size: 84, on: '#ffc93c', half: 14, arm: 70 },
  'exclamation-mark': { y: -120, size: 48, on: '#ff5a5f', half: 18, arm: 90 }, tick: { x: -10, y: -44, size: 60, on: '#58c46a', half: 40, arm: 40 },
  cross: { y: -60, size: 78, on: '#ff5a5f', half: 30 }, arrow: { x: -30, y: -55, size: 70, on: '#ff5a5f' }, cigarette: { x: 6, y: -12, size: 36, on: '#ffffff' },
  dice: { y: -46, size: 74, on: '#ffffff' }, 'playing-card': { y: -72, size: 86, on: '#ffffff' }, fish: { x: -20, y: -42, size: 70, on: '#6fa8d6' }, bone: { y: -30, size: 56, on: '#fff6df' },
  stick: { y: -20, size: 50, on: '#8a5a3b' }, 'dog-lead': { y: -96, size: 80, on: '#e63946' }, feather: { y: -110, size: 52, on: '#8ecbff', half: 14 },
  'pet-bowl': { y: -26, size: 62, on: '#ff5a5f' }, milk: { y: -60, size: 78, on: '#7cb8ff' }, juice: { y: -54, size: 70, on: '#ffb347', half: 34 },
  cocktail: { x: -4, y: -140, size: 84, on: '#ff9f5a', half: 10, arm: 60 }, chocolate: { x: 24, y: -44, size: 70, on: '#5c3a20' }, lollipop: { y: -150, size: 74, on: '#ff6fae', half: 6, arm: 60 },
  popcorn: { y: -54, size: 96, on: '#ffffff' }, sushi: { y: -44, size: 62, on: '#ffffff' }, taco: { y: -42, size: 90, on: '#ffc65c' }, sausage: { y: -32, size: 60, on: '#b5532f' },
  bacon: { y: -32, size: 60, on: '#d9584e' }, pancakes: { y: -50, size: 96, on: '#e3a15c' }, honey: { y: -62, size: 92, on: '#ffb52e' }, 'flour-bag': { y: -80, size: 110, on: '#fff1d6' },
  strawberry: { y: -58, size: 80, on: '#ff4f5e' }, watermelon: { y: -66, size: 96, on: '#ff5f6d' }, pineapple: { y: -66, size: 92, on: '#ffc93c', half: 48, arm: 70 },
  broccoli: { y: -92, size: 96, on: '#4ea85a', half: 22, arm: 40 }, mushroom: { y: -34, size: 66, on: '#fff6e6', half: 26, arm: 30 },
  chilli: { x: -6, y: -52, size: 60, on: '#e63946', half: 44, arm: 50 }, blender: { y: -34, size: 80, on: '#ff6b5e', half: 40, arm: 130 }, 'baking-tray': { y: -20, size: 50, on: '#8b92a5' },
  chopsticks: { y: -120, size: 40, on: '#c8453b', half: 12 }, scales: { y: -46, size: 78, on: '#5cb8b0', half: 70, arm: 60 }, colander: { y: -56, size: 84, on: '#c9cbd6' },
  frisbee: { y: -20, size: 58, on: '#ff8f3f' }, kite: { y: -230, size: 120, on: '#ff5a5f', half: 30, arm: 190 }, 'toy-car': { y: -42, size: 66, on: '#e63946' },
  chessboard: { y: -16, size: 50, on: '#d9a066' }, 'chess-piece': { y: -92, size: 54, on: '#2c2b36', half: 20, arm: 70 }, doll: { y: -150, size: 66, on: '#f1c27d', half: 34, arm: 100 },
  joystick: { y: -28, size: 70, on: '#2c2b36', half: 40, arm: 40 }, violin: { y: -82, size: 90, on: '#b5532f', half: 46, arm: 130 }, trumpet: { x: 56, y: -50, size: 60, on: '#ffc93c' },
  'music-stand': { y: -370, size: 150, on: '#fffdf6', half: 8, arm: 220 }, easel: { y: -380, size: 190, on: '#8fd0ff', half: 90, arm: 250 }, crayons: { y: -48, size: 96, on: '#ffb52e' },
  scissors: { y: -56, size: 74, on: '#ff5a5f', half: 20, arm: 90 }, tape: { x: -10, y: -60, size: 84, on: '#e0b86a' }, glue: { y: -46, size: 58, on: '#fffdf6' },
  ruler: { y: -20, size: 52, on: '#ffd23f' }, globe: { x: -8, y: -132, size: 112, on: '#4aa0e0', half: 50, arm: 110 }, telescope: { x: 10, y: -300, size: 130, on: '#3f4fb8', half: 16, arm: 180 },
  binoculars: { y: -60, size: 84, on: '#2c2b36' }, microscope: { x: -6, y: -120, size: 90, on: '#cfe3ea', half: 40, arm: 100 }, 'test-tube': { y: -60, size: 46, on: '#8fe07a', half: 18 },
  flask: { y: -46, size: 86, on: '#b46be0', half: 44, arm: 60 }, 'fishing-rod': { x: -120, y: -120, size: 90, on: '#7a4a2e' }, surfboard: { y: -250, size: 110, on: '#6fd0e8', half: 50 },
  paddle: { y: -80, size: 70, on: '#e63946', half: 10, arm: 200 }, 'sleeping-bag': { y: -40, size: 72, on: '#4a78d6' }, lantern: { y: -86, size: 74, on: '#ffe7a8', half: 44 },
  axe: { x: 20, y: -206, size: 66, on: '#c9cbd6', half: 12, arm: 110 }, shovel: { y: -62, size: 84, on: '#8b92a5', half: 12, arm: 170 },
  'watering-can': { x: -24, y: -64, size: 96, on: '#4aa564', half: 56 }, wheelbarrow: { x: 10, y: -134, size: 120, on: '#4aa564', half: 110, arm: 110 },
  'traffic-cone': { y: -72, size: 78, on: '#ff8f3f', half: 34, arm: 70 }, helmet: { y: -62, size: 96, on: '#e63946' }, 'yoga-mat': { x: -60, y: -36, size: 60, on: '#b48be8' },
  kettlebell: { y: -50, size: 84, on: '#4a4d5c', half: 46 }, 'tennis-racket': { y: -214, size: 98, on: '#eef6fb', half: 10, arm: 100 }, golf: { y: -200, size: 60, on: '#a9b0c0', half: 8 },
  skis: { y: -240, size: 80, on: '#4a78d6', half: 32 }, sled: { y: -84, size: 56, on: '#e63946' }, pram: { x: 20, y: -190, size: 130, on: '#5f8fe0', half: 100, arm: 150 },
  wheelchair: { y: -200, size: 110, on: '#4a78d6', half: 90, arm: 170 }, 'walking-stick': { y: -200, size: 46, on: '#8a5a3b', half: 10 }, crutch: { y: -300, size: 60, on: '#c9cbd6', half: 14 },
  syringe: { x: 10, y: -26, size: 54, on: '#cfe3ea' }, stethoscope: { y: -110, size: 90, on: '#2c2b36' }, hairdryer: { x: -14, y: -118, size: 84, on: '#ff8fc0', half: 30, arm: 60 },
  'hand-mirror': { y: -190, size: 104, on: '#dff2ff', half: 12, arm: 80 }, lipstick: { y: -34, size: 44, on: '#2c2b36' }, handbag: { y: -66, size: 112, on: '#c8453b' },
  tie: { y: -90, size: 54, on: '#e63946', half: 22 }, dress: { y: -226, size: 100, on: '#8e5bd0', half: 50, arm: 200 }, scarf: { y: -160, size: 84, on: '#e63946', half: 50 },
  'laundry-basket': { y: -80, size: 140, on: '#f1e6cf' }, vacuum: { x: -60, y: -90, size: 110, on: '#e63946', half: 60, arm: 150 }, fan: { y: -170, size: 130, on: '#dff2ff', half: 14, arm: 90 },
  radio: { x: 10, y: -70, size: 96, on: '#e07a45' }, 'record-player': { y: -28, size: 60, on: '#b07a4a' }, 'old-phone': { y: -54, size: 92, on: '#e63946' },
  typewriter: { y: -96, size: 96, on: '#5cb8b0' }, 'cctv-camera': { x: 10, y: -60, size: 70, on: '#e9ecf3' }, drone: { y: -56, size: 64, on: '#e9ecf3', half: 40 },
  'treasure-chest': { y: -70, size: 120, on: '#8a5a3b' }, cauldron: { y: -90, size: 130, on: '#2c2b36' }, potion: { y: -50, size: 80, on: '#d86be0', half: 44, arm: 60 },
  'crystal-ball': { y: -100, size: 96, on: '#b48bff', half: 58, arm: 70 }, 'magic-lamp': { x: -6, y: -74, size: 84, on: '#ffc93c', half: 60 }, skull: { y: -84, size: 96, on: '#fffdf6' },
  'speech-bubble': { y: -92, size: 130, on: '#ffffff' }, bell: { y: -68, size: 84, on: '#ffc93c', half: 46 }, ribbon: { y: -112, size: 86, on: '#ffffff', half: 30, arm: 60 },
  target: { y: -134, size: 150, on: '#ffffff', half: 100 }, 'justice-scales': { y: -160, size: 110, on: '#ffc93c', half: 12, arm: 120 }, puddle: { y: -20, size: 50, on: '#8ecbf0' },
  anchor: { y: -120, size: 80, on: '#3f4fb8', half: 16, arm: 140 }, lightning: { x: 6, y: -110, size: 72, on: '#ffc93c', half: 30 }, planet: { y: -90, size: 110, on: '#e39a5a', half: 70 },
  'spray-bottle': { x: -4, y: -60, size: 72, on: '#4fc0e8', half: 40 }, mop: { y: -70, size: 96, on: '#fff6e6', half: 8, arm: 250 }, rake: { y: -420, size: 60, on: '#a9743f', half: 8, arm: 250 },
  plunger: { y: -40, size: 84, on: '#d9443c', half: 10, arm: 130 }, 'feather-duster': { y: -190, size: 96, on: '#ff9fc4', half: 10, arm: 90 }, toothpaste: { y: -86, size: 60, on: '#4fc0e8' },
  'toilet-roll': { x: -8, y: -50, size: 86, on: '#fffdf6' }, hose: { x: -50, y: -60, size: 80, on: '#4aa564' }, comb: { y: -60, size: 40, on: '#2c2b36', half: 14 },
  hairbrush: { y: -164, size: 60, on: '#d98aa4', half: 14, arm: 80 }, razor: { y: -70, size: 36, on: '#4a90e2', half: 12 },
  'paint-roller': { x: -10, y: -222, size: 90, on: '#4fc0e8', half: 12, arm: 80 }, saw: { x: -10, y: -60, size: 66, on: '#c9cbd6' }, screwdriver: { y: -52, size: 42, on: '#e63946', half: 18 },
  match: { y: -90, size: 36, on: '#f1d9a0', half: 10 }, net: { y: -330, size: 130, on: '#dfeee0', half: 8, arm: 190 }, remote: { y: -94, size: 50, on: '#2c2b36' },
  handcuffs: { x: -60, y: -50, size: 70, on: '#a9b0c0' }, dough: { y: -40, size: 72, on: '#f5deb3' }, ladle: { x: -6, y: -36, size: 60, on: '#c9cbd6', half: 10, arm: 120 },
  grater: { y: -84, size: 84, on: '#c9cbd6' }, tongs: { y: -110, size: 46, on: '#c9cbd6', half: 14 }, 'pizza-cutter': { y: -50, size: 74, on: '#dfe2ea', half: 14, arm: 110 },
  drumsticks: { y: -90, size: 50, on: '#e0b070', half: 24 }, 'drum-stick': { y: -90, size: 40, on: '#e0b070', half: 10 }, flute: { y: -15, size: 44, on: '#c9cbd6' },
  saxophone: { x: 20, y: -90, size: 84, on: '#ffc93c', half: 50, arm: 150 }, harmonica: { y: -26, size: 50, on: '#a9b0c0' }, accordion: { y: -100, size: 130, on: '#c8303b' },
  maracas: { y: -150, size: 84, on: '#ff5a5f', half: 30, arm: 80 }, baton: { y: -60, size: 36, on: '#ffffff', half: 10 }, 'party-popper': { y: -110, size: 70, on: '#8e5bd0', half: 30, arm: 60 },
  sparkler: { y: -190, size: 84, on: '#fff3a0', half: 6, arm: 90 }, 'bubble-wand': { y: -150, size: 60, on: '#dff2ff', half: 8, arm: 70 },
  'baseball-bat': { y: -230, size: 52, on: '#d9a066', half: 20, arm: 130 }, 'golf-club': { y: -220, size: 56, on: '#a9b0c0', half: 8, arm: 220 }, 'skipping-rope': { y: -60, size: 84, on: '#ff8fc0' },
  'hula-hoop': { y: -150, size: 170, on: '#cfe3ea' }, barbell: { y: -75, size: 80, on: '#a9b0c0' }, 'paper-plane': { x: -10, y: -56, size: 66, on: '#ffffff' },
  swing: { y: -420, size: 190, on: '#cfe3ea' }, slide: { x: 60, y: -260, size: 170, on: '#e63946', half: 160 }, trampoline: { y: -86, size: 80, on: '#3f6fd8' },
  convertible: { x: 40, y: -90, size: 130, on: '#e63946' }, motorbike: { x: 40, y: -210, size: 120, on: '#e63946', half: 120 },
  'hot-air-balloon': { y: -440, size: 260, on: '#ffc93c', half: 60, arm: 200 }, train: { x: 60, y: -150, size: 150, on: '#4a78d6' },
  helicopter: { x: 30, y: -140, size: 150, on: '#4aa564', half: 90, arm: 140 }, tractor: { x: 70, y: -190, size: 140, on: '#4aa564', half: 160 }, 'magic-carpet': { y: -50, size: 80, on: '#a83246' },
  throne: { y: -430, size: 190, on: '#a83246', half: 150, arm: 250 }, parachute: { y: -440, size: 240, on: '#ff9d3c', half: 30, arm: 200 }, table: { y: -318, size: 84, on: '#b07a4a' },
  'round-table': { y: -300, size: 80, on: '#b07a4a', half: 20, arm: 170 }, desk: { x: 200, y: -190, size: 140, on: '#b07a4a' }, stool: { y: -226, size: 64, on: '#b07a4a', half: 60, arm: 150 },
  chair: { y: -390, size: 120, on: '#b07a4a', half: 90, arm: 250 }, 'office-chair': { y: -420, size: 170, on: '#33384f', half: 110, arm: 270 }, armchair: { y: -300, size: 210, on: '#e07f5a' },
  sofa: { y: -270, size: 260, on: '#4f8f8a', half: 400 }, bed: { x: 60, y: -190, size: 180, on: '#5f7fd9' }, cot: { y: -190, size: 190, on: '#fffaf0' },
  bookshelf: { y: -500, size: 300, on: '#5b3a3a' }, 'empty-shelf': { y: -48, size: 92, on: '#c98f55' }, wardrobe: { y: -560, size: 280, on: '#b98550' },
  drawers: { y: -240, size: 230, on: '#b98550' }, nightstand: { y: -170, size: 150, on: '#b98550' }, rug: { y: -44, size: 80, on: '#e07f6a' }, mirror: { y: -350, size: 170, on: '#dff2ff' },
  picture: { y: -96, size: 130, on: '#fff1d6' }, curtain: { y: -560, size: 170, on: '#e07f6a' }, 'coat-rack': { y: -640, size: 110, on: '#8a5a3b', half: 12, arm: 430 },
  counter: { y: -190, size: 210, on: '#6aa8a4' }, fridge: { y: -420, size: 250, on: '#e9ecf3' }, cooker: { y: -170, size: 220, on: '#33313c' },
  microwave: { x: -40, y: -82, size: 120, on: '#33313c' }, sink: { y: -60, size: 84, on: '#e9ecf3' }, washbasin: { y: -280, size: 90, on: '#eef3f6' }, blackboard: { y: -200, size: 200, on: '#2f4a40' }, blueprint: { y: -170, size: 180, on: '#2f63b8' }, bollard: { y: -120, size: 60, on: '#3f4656' }, cupboards: { y: -130, size: 190, on: '#6aa8a4' }, bath: { y: -150, size: 190, on: '#fffdf6' },
  toilet: { x: 20, y: -180, size: 130, on: '#fffdf6', half: 90, arm: 170 }, 'washing-machine': { y: -170, size: 190, on: '#3b5b7a' }, bin: { y: -110, size: 130, on: '#7f8596' },
  'waste-basket': { y: -66, size: 110, on: '#3b3a49' }, door: { y: -560, size: 230, on: '#c0634a' }, window: { y: -240, size: 260, on: '#bfe3ff' },
  plant: { y: -94, size: 124, on: '#e08a55', half: 74, arm: 110 }, cactus: { y: -160, size: 90, on: '#4ea85a', half: 48, arm: 96 }, vase: { y: -70, size: 84, on: '#4f9a96', half: 40, arm: 110 },
  tree: { y: -600, size: 260, on: '#4ea85a', half: 36, arm: 300 }, pine: { y: -420, size: 170, on: '#2f7d55', half: 60, arm: 200 },
  palm: { x: -10, y: -560, size: 150, on: '#c98f55', half: 30, arm: 330 }, bush: { y: -80, size: 130, on: '#5cb85c' }, grass: { y: -26, size: 56, on: '#5cb85c' },
  bench: { y: -226, size: 110, on: '#b07a4a' }, 'street-light': { x: 40, y: -900, size: 110, on: '#3a3845', half: 10, arm: 500 },
  'traffic-light': { y: -740, size: 110, on: '#24232e', half: 14, arm: 460 }, 'bus-stop': { y: -560, size: 230, on: '#cfe8f5' }, 'post-box': { y: -250, size: 140, on: '#e63946' },
  fence: { y: -140, size: 110, on: '#fffdf6' }, tent: { x: 110, y: -150, size: 150, on: '#ff9d3c', half: 220 }, campfire: { y: -140, size: 110, on: '#ffb52e', half: 70, arm: 50 },
  cloud: { y: -74, size: 130, on: '#ffffff' }, sun: { y: -130, size: 140, on: '#ffd23f', half: 92 }, mountain: { y: -250, size: 270, on: '#7f8fc4', half: 260 },
  car: { y: -116, size: 200, on: '#e63946', half: 330 }, taxi: { y: -116, size: 200, on: '#ffc93c', half: 330 }, bus: { y: -150, size: 220, on: '#e63946' },
  bicycle: { y: -170, size: 130, on: '#3fa7a0', half: 90 }, scooter: { x: 40, y: -330, size: 110, on: '#3fc1b5', half: 20, arm: 230 }, plane: { x: 40, y: -130, size: 140, on: '#fffdf6', half: 200 },
  rocket: { y: -240, size: 130, on: '#fffdf6', half: 60, arm: 150 }, boat: { y: -90, size: 140, on: '#3f6fd8', half: 180, arm: 120 }, house: { y: -300, size: 330, on: '#ffe0a8', half: 350 },
  shop: { x: -60, y: -260, size: 270, on: '#bfe3ff', half: 340 }, building: { y: -700, size: 300, on: '#7480b0', half: 210 }, trolley: { x: 20, y: -250, size: 150, on: '#dfe6ee', half: 110 },
  till: { x: -10, y: -60, size: 110, on: '#8b92a5' }, 'market-stall': { y: -170, size: 240, on: '#c98f55', half: 300 }, podium: { y: -280, size: 190, on: '#7a4a2e', half: 130 },
  piano: { y: -360, size: 230, on: '#33222a', half: 290 }, 'hospital-bed': { x: 80, y: -190, size: 160, on: '#8ed0c0' }, treadmill: { x: 200, y: -400, size: 120, on: '#33313c' },
  rocks: { x: -10, y: -56, size: 110, on: '#9a96a6' }, ghost: { y: -180, size: 130, on: '#fffdf6' }, snowman: { y: -330, size: 96, on: '#fffdf6', half: 70, arm: 220 },
  'christmas-tree': { y: -360, size: 220, on: '#2f8f55', half: 110, arm: 280 },
};
/** Where the face goes on the reel's own drawings of things. */
const spotOf = (layer: CharacterLayer, thing: Thing, name: string): Required<Omit<FaceSpot, 'half' | 'arm'>> => {
  const own = layer.face_at;
  if (own && own.length >= 3 && own.every(Number.isFinite)) return { x: own[0]! - thing.w / 2, y: own[1]! - thing.h, size: own[2]!, on: layer.under ?? layer.colors?.[0] ?? '#e8c9a0' };
  const at = FACES[name] ?? LIBRARY[name]?.face;
  const usual = { x: 0, y: -thing.h * 0.56, size: Math.max(Math.min(thing.w * 0.92, thing.h * 0.78), Math.max(thing.w, thing.h) * 0.3) };
  return { x: at?.x ?? 0, y: at?.y ?? usual.y, size: at?.size ?? usual.size, on: layer.colors?.[0] ?? at?.on ?? '#e8c9a0' };
};

/** How big it is on screen next to a person 820 tall: small things grow when they come alive. */
export function sizeAlive(thing: Thing, among: boolean): number {
  const h = clamp((among ? 90 : 170) + thing.h * 0.85, among ? 190 : 320, 800);
  return Math.min(h, (640 * thing.h) / thing.w);
}

/** How much bigger than beside a person small things are, in a scene of `cast` and nobody else. */
export function liveliness(cast: CharacterLayer[]): number {
  const grown = cast.map((l) => aliveOf(l)).filter((q) => q !== undefined).map((q) => q.being.s * q.tall).sort((a, b) => a - b);
  return grown.length ? clamp(1 + (grown[Math.floor(grown.length / 2)]! - 1) * 0.75, 1, 2.1) : 1;
}

/** Some things have to be drawn another way to have room for a face. */
const BODY: Record<string, string> = { shelf: 'empty-shelf' };
/** How far up it is flat enough to stand something on. */
const TOP: Record<string, number> = { chair: 0.5, 'office-chair': 0.5, armchair: 0.5, sofa: 0.5, bed: 0.5, 'hospital-bed': 0.5, bench: 0.55, trolley: 0.62, 'market-stall': 0.42, 'flower-stall': 0.42, bath: 0.7, sink: 0.3, plant: 0.5, treadmill: 0.2 };
export const topAlive = (layer: CharacterLayer): number => (layer.markup ? 1 : TOP[nameOf(layer.being) ?? ''] ?? 1);

export function aliveOf(layer: CharacterLayer): { being: Alive; tall: number } | undefined {
  if (!layer.being) return undefined;
  const known = nameOf(layer.being) ?? '';
  const name = BODY[known] ?? known;
  const thing = layer.markup ? homemade({ markup: layer.markup, w: layer.mw, h: layer.mh }) : LIBRARY[name] ?? LIBRARY.box!;
  const high = sizeAlive(thing, !!layer.among) * (layer.size ?? 1);
  // The figure's units: arms and hands stay hand-sized next to a mug and next to a wardrobe.
  const tall = clamp(high / 430, 0.5, 1.25);
  const s = high / thing.h / tall;
  const spot = spotOf(layer, thing, name);
  const at: Partial<FaceSpot> = layer.markup ? {} : FACES[name] ?? LIBRARY[name]?.face ?? {};
  return {
    tall,
    being: { thing, name, s, w: thing.w * s, h: high / tall, face: { x: spot.x * s, y: spot.y * s, size: spot.size * s }, under: spot.on, half: Math.max(8, (at.half ?? thing.w / 2) * s - 6), arm: (at.arm ?? thing.h * (layer.limbs === 'arms' ? 0.44 : 0.36)) * s, limbs: layer.limbs === 'none' || layer.limbs === 'arms' ? layer.limbs : 'all' },
  };
}

/** How long its legs are, against a person's. */
const LEG = 0.44;
const HIP = 266; // a person's hips off the floor

export interface Stance {
  /** Its base middle, how far it leans, and how it squashes and stretches. */
  base: Pt;
  angle: number;
  sx: number;
  sy: number;
}
export function stanceOf(f: Frame, q: Alive): Stance {
  const leg = q.limbs === 'all' ? LEG : 0;
  const stand = Math.max(0, HIP - f.drop) * leg;
  const seat = HIP - 8 - f.drop;
  const up = lerp(stand, seat, clamp(f.sat ?? 0, 0, 1));
  // No knees to bend: it squashes instead.
  const sy = clamp(1 - f.curl * 0.0022 - clamp(f.drop, -80, 170) * (leg ? 0.0004 : 0.0014) * (1 - (f.sat ?? 0)), 0.78, 1.16);
  return { base: [f.hip * 0.6, 800 - up], angle: f.tilt * 0.5 + f.lean * 0.16, sx: 1 / Math.sqrt(sy), sy };
}
/** A point of its drawing (figure units from its base middle) where it is now. */
export const placed = (st: Stance, p: Pt): Pt => {
  const q = turn([p[0] * st.sx, p[1] * st.sy], [0, 0], st.angle);
  return [st.base[0] + q[0], st.base[1] + q[1]];
};

const MOUTH: Pt = [5, 215]; // where a person's face is
/** The skeleton of a living thing, from the pose a person would have. */
export function bonesAlive(f: Frame, m: Shape, q: Alive): Bones {
  const st = stanceOf(f, q);
  const half = q.half;
  const at = q.arm;
  const sL = placed(st, [-half, -at - f.shL * 0.6]);
  const sR = placed(st, [half, -at - f.shR * 0.6]);
  const face = placed(st, [q.face.x, q.face.y]);
  const head = q.face.size / 160;
  const wide = half / 58;
  // A hand goes where a person's would, seen from the shoulder; at the face, to this face.
  const hand = (x: number, y: number, s: Pt, side: -1 | 1): Pt => {
    const across = Math.abs(x) <= 58 ? x * wide : Math.sign(x) * (half + Math.abs(x) - 58);
    const body: Pt = [st.base[0] + across, s[1] + (y - 345)];
    const near = 1 - smooth((Math.hypot(x - MOUTH[0], y - MOUTH[1]) - 70) / 80);
    const to: Pt = [lerp(body[0], face[0] + (x - MOUTH[0]) * head * 1.1, near), lerp(body[1], face[1] + (y - MOUTH[1]) * head, near)];
    // Folded arms and hands held together go under the face, not over it.
    const low = face[1] + q.face.size * 0.62;
    if (near < 0.1 && (to[0] - face[0]) * side < -q.face.size * 0.1 && to[1] > face[1] - q.face.size * 0.7 && to[1] < low + 60) return [face[0] - side * q.face.size * 0.2, low];
    if (near < 0.1 && Math.abs(to[0] - face[0]) < q.face.size * 0.62 && to[1] > face[1] - q.face.size * 0.7 && to[1] < low) to[1] = low;
    if (to[1] > 772) return [to[0] + side * (to[1] - 772) * 0.35, 772];
    return to;
  };
  const arm = (s: Pt, usual: Pt, side: -1 | 1, reach: [number, number, number] | undefined, want: number): { j: Pt; end: Pt } => {
    const to: Pt = reach ? [lerp(usual[0], reach[0], reach[2]), lerp(usual[1], reach[1], reach[2])] : usual;
    // Rubber arms: they stretch to what they are after.
    const long = clamp(Math.hypot(to[0] - s[0], to[1] - s[1]) / 200, 1, 1.75);
    const [a, b] = [joint(s, to, 100 * long, 104 * long, 1), joint(s, to, 100 * long, 104 * long, -1)];
    const score = (p: Pt) => (p[0] - s[0]) * side * 1.2 + (p[1] - s[1]) * 0.8 * want;
    return score(a.j) >= score(b.j) ? a : b;
  };
  const l = arm(sL, hand(f.hLx, f.hLy, sL, -1), -1, f.toL, f.eL);
  const r = arm(sR, hand(f.hRx, f.hRy, sR, 1), 1, f.toR, f.eR);
  const hw = clamp(q.w * 0.2, 16, 62);
  const sat = clamp(f.sat ?? 0, 0, 1);
  const hip = (s: -1 | 1): Pt => [st.base[0] + s * hw, st.base[1] - 10];
  const leg = (s: -1 | 1, x: number, y: number): { j: Pt; end: Pt } => {
    const h = hip(s);
    const foot: Pt = [lerp(h[0] + (x - s * 36) * 0.62, h[0] + 44, sat), lerp(778 + y * 0.62, Math.min(778, h[1] + 96), sat)];
    return joint(h, foot, 60, 58, -1);
  };
  const lL = leg(-1, f.fLx, f.fLy);
  const lR = leg(1, f.fRx, f.fRy);
  return {
    pelvis: st.base, chest: placed(st, [0, -at]), sL, sR, eL: l.j, pL: l.end, eR: r.j, pR: r.end,
    hipL: hip(-1), hipR: hip(1), kL: lL.j, aL: lL.end, kR: lR.j, aR: lR.end,
    neck: face, head: face, tilt: st.angle + f.tilt * 0.3, side: f.turned,
  };
}

/** All of it in figure units: left, top, right, bottom. */
export function aliveBounds(f: Frame, q: Alive): [number, number, number, number] {
  const st = stanceOf(f, q);
  const c = ([[-q.w / 2, 0], [q.w / 2, 0], [-q.w / 2, -q.h], [q.w / 2, -q.h]] as Pt[]).map((p) => placed(st, p));
  return [Math.min(...c.map((p) => p[0])), Math.min(...c.map((p) => p[1])), Math.max(...c.map((p) => p[0])), 804];
}

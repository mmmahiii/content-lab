/**
 * Riding things and sitting in them: a bike, a car, a bath, a box, a swing. Where the rider
 * sits on each, where hands and feet go and how fast it travels, in the thing's own units.
 */
import type { Frame } from './poses';
import { clamp, type Pt } from './rig';

export interface Mount {
  /** The top of the seat, or of the deck when they stand. */
  seat: Pt;
  stands?: boolean;
  /** Handlebars, a wheel, ropes. */
  hands?: Pt;
  left?: Pt;
  /** Where the feet rest, or the middle of the pedals. */
  feet?: Pt;
  pedals?: number;
  /** Legs are out of sight inside it, and it is drawn in front of them. */
  inside?: boolean;
  /** Drawn in front of them, legs and all. */
  over?: boolean;
  lean?: number;
  curl?: number;
  /** Figure units a second; nothing = it stays where it is. */
  pace?: number;
  /** Off the ground. */
  air?: number;
  /** A better drawing of it for somebody to be in. */
  as?: string;
}

const CAR: Mount = { seat: [-26, -96], hands: [52, -228], left: [34, -214], inside: true, over: true, pace: 640, as: 'convertible' };
export const MOUNTS: Record<string, Mount> = {
  bicycle: { seat: [-68, -274], hands: [106, -282], pedals: 36, feet: [0, -86], lean: 66, curl: 38, pace: 430 },
  motorbike: { seat: [-84, -206], hands: [66, -316], feet: [30, -62], lean: 40, curl: 20, pace: 700 },
  scooter: { seat: [-36, -54], stands: true, hands: [46, -404], lean: 16, pace: 360 },
  skateboard: { seat: [0, -54], stands: true, pace: 440 },
  surfboard: { seat: [0, -30], stands: true, pace: 420 },
  'magic-carpet': { seat: [-20, -44], feet: [110, -34], pace: 380, air: 210 },
  sled: { seat: [-40, -108], feet: [96, -84], hands: [120, -120], lean: -14, pace: 560 },
  convertible: CAR,
  'bare-car': { ...CAR, seat: [-26, -56], hands: [52, -188], left: [34, -174], as: undefined },
  car: CAR,
  taxi: CAR,
  boat: { seat: [70, -96], inside: true, over: true, pace: 150 },
  trolley: { seat: [16, -176], inside: true, over: true, pace: 360 },
  wheelbarrow: { seat: [20, -110], inside: true, over: true, pace: 240 },
  wheelchair: { seat: [-34, -150], feet: [92, -34], hands: [2, -156], pace: 230 },
  bath: { seat: [-130, -168], inside: true, over: true },
  box: { seat: [0, -20], inside: true, over: true },
  bin: { seat: [0, -40], inside: true, over: true },
  cauldron: { seat: [0, -40], inside: true, over: true },
  basket: { seat: [0, -20], inside: true, over: true },
  'laundry-basket': { seat: [0, -20], inside: true, over: true },
  'hot-air-balloon': { seat: [0, 60], stands: true, inside: true, over: true, air: 330 },
  swing: { seat: [0, -198], hands: [46, -372], left: [-46, -372], feet: [70, -70] },
};

/** The rider's body on it. `k` is how big it is next to them, `u` seconds in, `going` whether it moves. */
export function mounted(f: Frame, mount: Mount, k: number, u: number, going: boolean, busy: boolean): Frame {
  const roll = going ? u * 7.4 : 0;
  const bump = going ? 1.6 * Math.sin(u * 19) : 0;
  const lean = mount.lean ?? (mount.stands ? 0 : -4);
  const curl = (mount.curl ?? 0) + (mount.stands ? 0 : 4);
  const out: Frame = { ...f, spin: 0, air: (mount.air ?? 0) + bump, x: 0, hip: 0, lean: lean + clamp(f.lean, -16, 16) * 0.4, curl: curl + f.curl * 0.4, turned: 0.75, yaw: Math.max(0.35, f.yaw), seat: false };
  if (mount.stands) {
    // Knees soft, feet along the board.
    out.air += -mount.seat[1] * k;
    out.drop = 34 + 9 * Math.sin(u * 3.1);
    out.fLx = -62;
    out.fRx = 58;
    out.fLy = 0;
    out.fRy = 0;
    out.aL = 0;
    out.aR = 0;
    if (!mount.hands && !busy) {
      out.hLx = -150;
      out.hLy = 330 + 16 * Math.sin(u * 2.7);
      out.hRx = 152;
      out.hRy = 336 - 16 * Math.sin(u * 2.7);
      out.handL = 'open';
      out.handR = 'open';
      out.front = false;
      out.lean = 8 * Math.sin(u * 2.7);
    }
    if (mount.inside) out.tucked = false;
  } else {
    out.drop = 240 + mount.seat[1] * k;
    const at = (p: Pt): Pt => [(p[0] - mount.seat[0]) * k, 800 + p[1] * k];
    if (mount.inside) out.tucked = true;
    else if (mount.feet) {
      const p = at(mount.feet);
      const r = (mount.pedals ?? 0) * k;
      out.fRx = p[0] + r * Math.cos(roll) - 6;
      out.fRy = p[1] + r * Math.sin(roll) - 776 - 24;
      out.fLx = p[0] - r * Math.cos(roll) - (mount.pedals ? 6 : 26);
      out.fLy = p[1] - r * Math.sin(roll) - 776 - 24;
      out.aL = 0;
      out.aR = 0;
    }
  }
  if (mount.hands) {
    const hold = (p: Pt): Pt => {
      const x = (p[0] - mount.seat[0]) * k;
      // Seen from a chest that has come down and forward.
      const y = mount.stands ? 800 + (p[1] - mount.seat[1]) * k : 800 + p[1] * k;
      return [x - (out.lean + out.hip * 0.35), y - out.drop - out.curl];
    };
    const r = hold(mount.hands);
    const l = hold(mount.left ?? [mount.hands[0] - 14, mount.hands[1] + 4]);
    out.hLx = l[0];
    out.hLy = l[1];
    out.handL = 'grip';
    out.front = true;
    if (!busy) {
      out.hRx = r[0];
      out.hRy = r[1];
      out.handR = 'grip';
    }
  }
  return out;
}

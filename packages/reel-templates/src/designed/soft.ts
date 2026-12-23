/**
 * Soft shapes without live blurs.
 *
 * A wide blur makes the browser rework every pixel it covers, for every shape, on every frame.
 * A blurred disc is only a radial fade, so it can be worked out once and painted as a gradient;
 * other wide blurs are drawn small and stretched, because they hold no fine detail to lose.
 */
import { useLayoutEffect, useRef } from 'react';

const STOPS = 24;
/** How far past its edge a blurred shape still shows, in blur radii. */
const REACH = 3;
const fades = new Map<number, number[]>();

/** exp(-x) times the modified Bessel function I0(x) (Abramowitz & Stegun 9.8.1 and 9.8.2). */
function scaledI0(x: number): number {
  if (x < 3.75) {
    const y = (x / 3.75) ** 2;
    return Math.exp(-x) * (1 + y * (3.5156229 + y * (3.0899424 + y * (1.2067492 + y * (0.2659732 + y * (0.0360768 + y * 0.0045813))))));
  }
  const y = 3.75 / x;
  return (0.39894228 + y * (0.01328592 + y * (0.00225319 + y * (-0.00157565 + y * (0.00916281 + y * (-0.02057706 + y * (0.02635537 + y * (-0.01647633 + y * 0.00392377)))))))) / Math.sqrt(x);
}

/** How solid a disc blurred by one unit is, `at` units from its centre. */
function solidity(radius: number, at: number): number {
  const n = 64;
  const from = Math.max(0, at - 5);
  const to = Math.min(radius, at + 5);
  if (to <= from) return 0;
  const step = (to - from) / n;
  let sum = 0;
  for (let i = 0; i < n; i++) {
    const r = from + (i + 0.5) * step;
    sum += r * Math.exp(-((r - at) ** 2) / 2) * scaledI0(r * at);
  }
  return Math.min(1, sum * step);
}

export interface SoftDisc {
  /** Radius of the whole fade: the disc plus everything its blur reaches. */
  radius: number;
  stops: { offset: number; alpha: number }[];
}

/** The fade a disc of this radius becomes under `blur(<blur>px)`. */
export function softDisc(radius: number, blur: number): SoftDisc {
  // Fine enough that a shrinking disc doesn't step, coarse enough to be worked out rarely.
  const size = Math.round((radius / blur) * 50) / 50;
  const start = Math.max(0, size - REACH);
  const end = size + REACH;
  let alphas = fades.get(size);
  if (!alphas) {
    alphas = Array.from({ length: STOPS + 1 }, (_, i) => (i === STOPS ? 0 : solidity(size, start + ((end - start) * i) / STOPS)));
    fades.set(size, alphas);
  }
  return {
    radius: end * blur,
    stops: alphas.map((alpha, i) => ({ offset: (start + ((end - start) * i) / STOPS) / end, alpha })),
  };
}

const pct = (n: number) => `${(n * 100).toFixed(2)}%`;

/** CSS for a blurred disc whose own box would have sat at `left`, `top`. */
export function softDiscStyle(left: number, top: number, diameter: number, blur: number, color: string): React.CSSProperties {
  const disc = softDisc(diameter / 2, blur);
  const grow = disc.radius - diameter / 2;
  return {
    position: 'absolute',
    left: left - grow,
    top: top - grow,
    width: disc.radius * 2,
    height: disc.radius * 2,
    backgroundImage: `radial-gradient(circle closest-side, ${disc.stops.map((s) => `color-mix(in srgb, ${color} ${pct(s.alpha)}, transparent) ${pct(s.offset)}`).join(', ')})`,
  };
}

/** A picture with nothing sharp in it, painted at a fraction of its size and stretched. */
export function useSoftCanvas(paint: (ctx: CanvasRenderingContext2D) => void) {
  const ref = useRef<HTMLCanvasElement>(null);
  useLayoutEffect(() => {
    const ctx = ref.current?.getContext('2d', { willReadFrequently: true });
    if (!ctx) return;
    ctx.reset();
    paint(ctx);
  });
  return ref;
}

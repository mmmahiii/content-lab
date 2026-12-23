import { describe, expect, it } from 'vitest';
import { softDisc } from './soft';

/** The same fade, worked out the slow way: a Gaussian summed over the whole disc. */
function blurred(radius: number, blur: number, at: number): number {
  const step = blur / 12;
  let sum = 0;
  for (let x = -radius; x <= radius; x += step) {
    for (let y = -radius; y <= radius; y += step) {
      if (x * x + y * y <= radius * radius) sum += Math.exp(-((x - at) ** 2 + y * y) / (2 * blur * blur));
    }
  }
  return (sum * step * step) / (2 * Math.PI * blur * blur);
}

describe('softDisc', () => {
  it.each([
    [380, 120],
    [70, 28],
    [15, 28],
    [35, 5],
  ])('fades a %ipx disc the way a %ipx blur does', (radius, blur) => {
    const disc = softDisc(radius, blur);
    for (const stop of disc.stops) {
      expect(Math.abs(stop.alpha - blurred(radius, blur, stop.offset * disc.radius))).toBeLessThan(0.02);
    }
  });

  it('starts solid, only ever fades, and ends clear', () => {
    const { stops, radius } = softDisc(400, 28);
    expect(stops[0]!.alpha).toBeGreaterThan(0.99);
    expect(stops.at(-1)).toEqual({ offset: 1, alpha: 0 });
    expect(radius).toBeGreaterThan(400);
    stops.slice(1).forEach((s, i) => expect(s.alpha).toBeLessThanOrEqual(stops[i]!.alpha + 1e-9));
  });
});

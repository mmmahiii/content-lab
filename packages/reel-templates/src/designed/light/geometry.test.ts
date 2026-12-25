import { describe, expect, it } from 'vitest';
import { boxOf, commands, depthField, fanTriangles, flatten, halves, lineTriangles } from './geometry';

const middle = (d: string, x: number, y: number, cell = 2) => {
  const f = depthField(flatten(d, 2), cell);
  return f.data[Math.floor((y - f.box.y0) / cell) * f.w + Math.floor((x - f.box.x0) / cell)]!;
};
const SQUARE = 'M0 0H100V100H0Z';

describe('reading a path', () => {
  it('follows every kind of command, relative ones and joined-up numbers too', () => {
    const [run] = flatten('m10 10l20-5.5.5.5h10v10H20z', 5);
    expect([...run!].map((v) => Math.round(v * 10) / 10)).toEqual([10, 10, 30, 4.5, 30.5, 5, 40.5, 5, 40.5, 15, 20, 15, 10, 10]);
  });
  it('reads arc flags written with nothing between them', () => {
    expect(commands('a5 5 0 1110 0')[0]![1]).toEqual([5, 5, 0, 1, 1, 10, 0]);
    const b = boxOf(flatten('M-10 0a10 10 0 1 0 20 0a10 10 0 1 0 -20 0Z', 1));
    expect([b.x0, b.y0, b.x1, b.y1].map(Math.round)).toEqual([-10, -10, 10, 10]);
  });
  it('keeps separate outlines apart', () => {
    expect(flatten(`${SQUARE}M200 0h10v10z`, 5)).toHaveLength(2);
  });
});

describe('how deep inside a shape a point is', () => {
  it('is the distance to a straight edge near it, and under 0 outside', () => {
    expect(middle(SQUARE, 5, 50)).toBeGreaterThan(4);
    expect(middle(SQUARE, 5, 50)).toBeLessThan(6);
    expect(middle(SQUARE, -2, 50)).toBeLessThan(0);
  });
  it('rises all the way to the middle', () => {
    const at = [3, 13, 23, 33, 43].map((x) => middle(SQUARE, x, 50));
    expect([...at].sort((a, b) => a - b)).toEqual(at);
  });
  it('has no dent where an outline crosses itself', () => {
    // Just inside the edge at 80, which lies in the middle of the other piece.
    expect(middle('M0 0H120V60H0ZM80 0H200V60H80Z', 81, 31)).toBeGreaterThan(15);
  });
});

describe('triangles', () => {
  const areas = (t: number[]) =>
    Array.from({ length: t.length / 6 }, (_, i) => {
      const [ax, ay, bx, by, cx, cy] = t.slice(i * 6, i * 6 + 6) as [number, number, number, number, number, number];
      return ((bx - ax) * (cy - ay) - (cx - ax) * (by - ay)) / 2;
    });
  it('of a thick line all wind the same way, so overlaps never cancel into holes', () => {
    expect(areas(lineTriangles(flatten('M0 0L50 0L50 50L0 20', 5), 12)).every((a) => a >= 0)).toBe(true);
  });
  it('of a shape add up to its area', () => {
    expect(areas(fanTriangles(flatten(SQUARE, 5))).reduce((a, b) => a + b, 0)).toBeCloseTo(10000);
  });
});

it('packs numbers into half floats', () => {
  expect([...halves(Float32Array.from([0, 1, -2, 0.5]))]).toEqual([0, 0x3c00, 0xc000, 0x3800]);
});

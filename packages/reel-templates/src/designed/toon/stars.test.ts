import { describe, expect, it } from 'vitest';
import { spansOf } from './Happen';
import { sagging, starsIn } from './kit';

describe('what is written on a card', () => {
  it('reads a rating as stars, and nothing else', () => {
    expect(starsIn('2 stars')).toEqual([2, 2]);
    expect(starsIn('three stars')).toEqual([3, 3]);
    expect(starsIn('4 out of 5 stars')).toEqual([4, 5]);
    expect(starsIn('★★☆☆☆')).toEqual([2, 5]);
    for (const text of ['stars of the show', '10 stars', 'fern, 4', '']) expect(starsIn(text)).toBeUndefined();
  });
});

describe('a thirsty plant', () => {
  it('hangs until it is watered, then stands up', () => {
    const fern = { sag: 0.8, perks: 1 };
    expect(sagging(fern, 0.5)).toBeCloseTo(0.8);
    expect(Math.abs(sagging(fern, 3))).toBeLessThan(0.01);
    expect(sagging({}, 2)).toBeCloseTo(0);
  });
});

describe('a bang', () => {
  it('goes on after what blew up is gone', () => {
    const [bang] = spansOf([{ at: 1, do: 'explode' }, { at: 1.12, do: 'vanish' }]);
    expect(bang!.until).toBeGreaterThan(2);
    expect(spansOf([{ at: 1, do: 'burn' }, { at: 2, do: 'vanish' }])[0]!.until).toBe(2);
  });
});

import { describe, expect, it } from 'vitest';
import { CONTACTS, holdAt, onFloor, roomOf, SWING } from './contact';

describe('one of two doing something to the other', () => {
  it.each(CONTACTS)('never jumps and never leaves its numbers: %s', (kind) => {
    for (const q of [0.45, 1, 1.6]) {
      const room = roomOf(kind, q);
      for (const v of Object.values(room)) expect(v).toBeGreaterThan(0.2);
      for (let u = -0.5; u < 4; u += 1 / 30) {
        const h = holdAt(kind, u, q);
        for (const v of [h.k, h.them.k, h.them.x, h.them.y, h.them.lean, ...(h.to ?? [])]) expect(Number.isFinite(v)).toBe(true);
        expect(h.them.k).toBeGreaterThanOrEqual(0);
        expect(h.them.k).toBeLessThanOrEqual(1.001);
      }
    }
  });

  it('leaves whoever is hit on the floor, unless they stand it', () => {
    expect(holdAt('hit', 2, 1).them.lean).toBeCloseTo(90, 0);
    expect(Math.abs(holdAt('hit', 2, 1, true).them.lean)).toBeLessThan(2);
  });

  it('slams on one side and then the other', () => {
    const [a, b] = [0.95, 1.95].map((n) => holdAt('slam', n * SWING, 0.6).blow!.x);
    expect(a! * b!).toBeLessThan(0);
  });

  it('hangs nobody through the floor', () => {
    expect(onFloor(170, 0.3, 1, 0, 0.05)).toBeLessThan(120);
    expect(onFloor(170, 2, 1, 0, 0.05)).toBe(170);
  });
});

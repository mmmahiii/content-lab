import { describe, expect, it } from 'vitest';
import { labelRoom, partsOf } from './Homemade';

describe('things drawn for one reel', () => {
  it('reads the simple shapes a drawing is made of', () => {
    const parts = partsOf('<rect x="10" y="10" width="200" height="90" rx="8" fill="#8a4b2a" stroke="ink"/><circle cx="90" cy="90" r="40" fill="#fff"/><path d="M0 0L50 80Z" fill="none" stroke="#333" stroke-width="6"/>');
    expect(parts).toHaveLength(3);
  });
  it('leaves anything it does not know to be drawn as it is', () => {
    expect(partsOf('<text>hi</text>')).toBeUndefined();
  });
});

describe('labels', () => {
  it('get room to be read when the artist left a sliver', () => {
    const at = labelRoom([75, 70, 50, 18], [0, 0, 200, 170]);
    expect(at.plate).toBe(true);
    expect(at.w).toBeGreaterThanOrEqual(120);
    expect(at.x).toBeGreaterThanOrEqual(0);
    expect(at.x + at.w).toBeLessThanOrEqual(200);
  });
  it('stay where the artist put them when there is room', () => {
    expect(labelRoom([20, 40, 160, 80], [0, 0, 200, 170])).toMatchObject({ x: 20, w: 160, plate: false });
  });
});

import { describe, expect, it } from 'vitest';
import { homemade, labelRoom, partsOf, screenOf } from './Homemade';

describe('things drawn for one reel', () => {
  it('reads the simple shapes a drawing is made of', () => {
    const parts = partsOf('<rect x="10" y="10" width="200" height="90" rx="8" fill="#8a4b2a" stroke="ink"/><circle cx="90" cy="90" r="40" fill="#fff"/><path d="M0 0L50 80Z" fill="none" stroke="#333" stroke-width="6"/>');
    expect(parts).toHaveLength(3);
  });
  it('leaves anything it does not know to be drawn as it is', () => {
    expect(partsOf('<text>hi</text>')).toBeUndefined();
  });
});

describe('a laptop drawn for one reel', () => {
  const markup = '<svg viewBox="0 0 560 400"><rect x="40" y="330" width="480" height="40" fill="#ccc"/><rect x="90" y="20" width="380" height="300" fill="#999" stroke="ink"/><rect x="110" y="40" width="340" height="250" fill="#bfe3f2"/><rect x="130" y="70" width="180" height="8" fill="#5b8fb0"/><polyline points="300,40 290,110 312,150" fill="none" stroke="#222"/></svg>';
  it('has a screen that can go dark', () => {
    expect(screenOf(partsOf(markup.replace(/<\/?svg[^>]*>/g, ''))!)).toBe(2);
    expect(homemade({ markup, w: 280, h: 200 }, 'laptop').lit).toBe(true);
  });
  it('is the only kind of thing that does', () => {
    expect(homemade({ markup, w: 280, h: 200 }, 'picture-frame').lit).toBeUndefined();
  });
});

describe('labels', () => {
  it('are written on a drawing whose artist left no room for them', () => {
    const at = labelRoom([100, 85, 0, 0], [0, 0, 200, 170]);
    expect(at).toMatchObject({ w: 120, plate: true });
    expect(at.x + at.w / 2).toBeCloseTo(100);
  });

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

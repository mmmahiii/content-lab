import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { accentOn, counting, ExplainView, layout, outOf, roomFor, toScale, type Box } from './Explain';
import type { ExplainLayer } from './schema';

const HOWS = ['one', 'side-by-side', 'leads-to', 'inside', 'parts', 'steps', 'bars', 'many'];
const apart = (a: Box, b: Box) => a.x + a.w <= b.x + 1 || b.x + b.w <= a.x + 1 || a.y + a.h <= b.y + 1 || b.y + b.h <= a.y + 1;

describe('pictures for a narrator', () => {
  it.each(HOWS)('keeps everything in its room: %s', (how) => {
    for (const titled of [true, false]) for (const shapes of [[], [2.4, 2.2, 2, 2, 2], [0.4, 0.5, 0.4, 0.5, 0.4]]) for (let n = 1; n <= 5; n++) {
      const r = roomFor(titled);
      const boxes = layout(how, n, r, shapes.slice(0, n));
      expect(boxes).toHaveLength(n);
      for (const b of boxes) {
        expect(b.w).toBeGreaterThan(80);
        expect(b.h).toBeGreaterThan(80);
        expect(b.x).toBeGreaterThanOrEqual(r.x - 1);
        expect(b.x + b.w).toBeLessThanOrEqual(r.x + r.w + 1);
        expect(b.y).toBeGreaterThanOrEqual(r.y - 1);
        expect(b.y + b.h).toBeLessThanOrEqual(r.y + r.h + 1);
      }
      // A lens and the names of parts lie over the picture on purpose.
      if (!['inside', 'parts'].includes(how)) boxes.forEach((a, i) => boxes.slice(i + 1).forEach((b) => expect(apart(a, b)).toBe(true)));
    }
  });

  it('puts wide things above each other and tall ones next to each other', () => {
    const r = roomFor(false);
    const [a, b] = layout('side-by-side', 2, r, [2.2, 2.2]);
    expect(b!.y).toBeGreaterThan(a!.y);
    const [c, d] = layout('side-by-side', 2, r, [0.4, 0.4]);
    expect(d!.x).toBeGreaterThan(c!.x);
  });

  it('names what is high up above the picture and what is low below it', () => {
    const [, spine, ribs, feet, head] = layout('parts', 5, roomFor(false), [], [undefined, 0.5, 0.28, 0.93, 0.06]);
    expect(Math.max(ribs!.y, head!.y)).toBeLessThan(Math.min(spine!.y, feet!.y));
    expect(ribs!.x).not.toBe(head!.x);
  });

  it('keeps the true share when there are too many to draw', () => {
    expect(outOf(10, 3)).toEqual([10, 3]);
    for (const [all, some] of [[100, 50], [100, 10], [60, 45], [100, 0]] as const) {
      const [n, k] = outOf(all, some);
      expect(n).toBeLessThanOrEqual(40);
      expect(k / n).toBeCloseTo(some / all, 5);
    }
    expect(outOf(1000, 1)[1]).toBe(1);
  });

  it('counts amounts up and leaves years alone', () => {
    expect(counting('£2.92', 0.5)).toBe('£1.46');
    expect(counting('6,000 years', 0.5)).toBe('3,000 years');
    expect(counting('1993', 0.5)).toBe('1993');
    expect(counting('3 out of 10', 0.5)).toBe('3 out of 10');
    expect(counting('80%', 1)).toBe('80%');
  });

  it('never uses a colour that vanishes on the background', () => {
    expect(accentOn('#06d6a0', '#06d6a0', ['#ffd166', '#ffffff', '#1b1b2b', '#ef476f'])).not.toBe('#06d6a0');
    expect(accentOn('#ffffff', '#ef476f', ['#ffffff'])).toBe('#ef476f');
  });

  it.each(HOWS)('draws every way at any moment: %s', (how) => {
    const layer: ExplainLayer = {
      kind: 'explain',
      title: 'WHY?',
      opening: true,
      pictures: [
        {
          at: 0, how, tone: '#ffd166', items: [
            { is: 'thing', at: 0, thing: 'fridge', label: 'fridge', amount: 8, text: '8' },
            { is: 'animal', at: 0.4, species: 'cat', label: 'cat', amount: 3, text: '3' },
            { is: 'person', at: 0.8, who: { actions: [{ at: 0, action: 'idle' }] } as never, holds: { is: 'thing', at: 0, thing: 'mug' }, amount: 1, text: '1' },
            { is: 'number', at: 1, text: '6,000 years' },
          ],
        },
        { at: 2, how: 'one', tone: '#ffd166', same: true, items: [{ is: 'words', at: 2, text: 'no water' }] },
      ],
    };
    for (const t of [0, 0.5, 1.2, 2.1, 3]) {
      const out = renderToStaticMarkup(<ExplainView layer={layer} t={t} drawnAt={t} seconds={3} palette={['#ffd166', '#ffffff', '#1b1b2b', '#ef476f']} index={0} />);
      expect(out).not.toMatch(/NaN|undefined|Infinity/);
    }
  });
});

describe('sizes', () => {
  it('draws the small one small and keeps everybody in the room', () => {
    const r = roomFor(true);
    const [a, b] = toScale(r, [0.4, 0.6], [0.55, 1], 0);
    expect(a!.tall).toBeLessThan(b!.tall * 0.7);
    for (const x of [a!, b!]) {
      expect(x.x).toBeGreaterThanOrEqual(r.x - 1);
      expect(x.x + x.w).toBeLessThanOrEqual(r.x + r.w + 1);
    }
  });
});

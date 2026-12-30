import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';
import { counted, CURVES, NeonView, RED } from './Neon';
import type { NeonFigure, NeonLayer } from './schema';

// Only a browser can measure words.
vi.mock('@remotion/layout-utils', () => ({
  measureText: ({ text, fontSize }: { text: string; fontSize: number }) => ({ width: text.length * fontSize * 0.55, height: fontSize }),
  fitText: () => ({ fontSize: 100 }),
}));

const eye = { d: ['M10 12a2 2 0 1 0 4 0a2 2 0 0 0 -4 0', 'M3 12h18'], a: 0 };
const item = { at: 0, icon: eye, label: 'an eye', text: 'look', amount: 40 };
const layer = (figures: Partial<NeonFigure>[]): NeonLayer =>
  ({
    kind: 'neon',
    index: 0,
    pages: [{ at: 0, out: 3, y: 200, scale: 1, lines: [{ words: [{ t: 'you', at: 0.1, look: 'plain' }, { t: 'never', at: 1, look: 'big', red: true }] }] }],
    figures: figures.map((f) => ({ at: 0, out: 3, y: 600, h: 780, items: [], ...f })),
  }) as unknown as NeonLayer;
const seen = (l: NeonLayer, t: number) => renderToStaticMarkup(<NeonView layer={l} t={t} handle="@page" />);

describe('glowing lines', () => {
  it('shows a word only once it is said', () => {
    expect(seen(layer([]), 0.6)).toContain('you');
    expect(seen(layer([]), 0.6)).toMatch(/visibility:hidden[^>]*><span[^>]*>never/); // its place is kept
    expect(seen(layer([]), 2)).toContain('never');
    expect(seen(layer([]), 2)).not.toContain('visibility:hidden');
  });

  it.each(['icons', 'flow', 'versus', 'many', 'chart', 'bars', 'number', 'card', 'bubble', 'ring', 'timeline', 'steps', 'cycle'])('draws %s without a broken number', (kind) => {
    const html = seen(layer([{ kind, shape: 'dip', up: 'x', items: [item, { ...item, at: 0.5, red: true }, { ...item, at: 0.8 }] } as Partial<NeonFigure>]), 2.2);
    expect(html).not.toMatch(/NaN|undefined|Infinity/);
    expect(html).toContain('<svg');
  });

  it('is gone once the next drawing takes over', () => {
    const l = layer([{ kind: 'icons', out: 1, items: [{ ...item, label: 'first' }] } as Partial<NeonFigure>]);
    expect(seen(l, 0.7)).toContain('FIRST');
    expect(seen(l, 1.2)).not.toContain('FIRST');
  });

  it('changes a thing at its word, not before', () => {
    const l = layer([{ kind: 'icons', held: true, items: [{ ...item, at: -9, then: { at: 1.5, label: 'shut' } }] } as Partial<NeonFigure>]);
    expect(seen(l, 1.2)).toContain('AN EYE');
    expect(seen(l, 2)).toContain('SHUT');
  });

  it('counts up to the number as it was written', () => {
    expect(counted('£3,000', 1)).toBe('£3,000');
    expect(counted('no number', 0.3)).toBe('no number');
  });

  it('keeps every curve on the chart', () => {
    for (const f of Object.values(CURVES)) for (let x = 0; x <= 1; x += 0.05) {
      expect(f(x)).toBeGreaterThanOrEqual(-0.02);
      expect(f(x)).toBeLessThanOrEqual(1.02);
    }
    expect(RED).toMatch(/^#/);
  });
});

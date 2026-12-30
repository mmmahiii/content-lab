import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { besideHost, hostTall } from './Explain';
import type { ExplainPicture } from './schema';
import { Creature, doing, FEET } from './Set';

const one: ExplainPicture = { at: 0, how: 'one', items: [{ is: 'thing', at: 0, thing: 'mug' }] };
const two: ExplainPicture = { ...one, how: 'side-by-side', items: [one.items[0]!, one.items[0]!] };

describe("a style's set", () => {
  it('leaves the figure room beside or under the picture', () => {
    const left = besideHost(one, { left: true }, 230);
    const right = besideHost(one, { left: false }, 230);
    expect(left.x).toBeGreaterThan(400);
    expect(right.x + right.w).toBeLessThan(680);
    const under = besideHost(two, {}, 290);
    expect(under.y + under.h).toBeLessThanOrEqual(FEET - hostTall(two));
  });

  it('does what the plan says at that moment', () => {
    const acts = [{ at: 0, act: 'talk' }, { at: 2, act: 'shocked' }];
    expect(doing(acts, 1).act).toBe('talk');
    expect(doing(acts, 2.5)).toEqual({ act: 'shocked', since: 0.5 });
    expect(doing(undefined, 1).act).toBe('talk');
  });

  it.each(['block', 'round', 'tall', 'egg', 'drop', 'ghost'])('draws every body in both ways: %s', (shape) => {
    for (const pixels of [true, false]) for (const limbs of ['none', 'stubs', 'sticks']) for (const act of ['talk', 'cheer', 'shocked', 'angry', 'think']) {
      const svg = renderToStaticMarkup(<svg><Creature host={{ kind: 'creature', color: '#4f8fd8', shape, eyes: 'round', limbs, top: 'antenna', pixels, hats: true }} act={act} since={0.1} hat="top-hat" t={1.3} /></svg>);
      expect(svg).not.toMatch(/NaN|undefined/);
    }
  });
});

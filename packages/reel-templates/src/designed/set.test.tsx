import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { besideHost, hostTall, moved } from './Explain';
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

it('never gives two parts of the figure one name, or a blink stays on the open eye', () => {
  const names: string[] = [];
  const look = (n: React.ReactNode): void => {
    if (Array.isArray(n)) return n.forEach(look);
    if (!React.isValidElement(n)) return;
    const kids = (n.props as { children?: React.ReactNode }).children;
    const own = (Array.isArray(kids) ? kids : [kids]).filter((k) => React.isValidElement(k) && k.key !== null).map((k) => String((k as React.ReactElement).key));
    if (new Set(own).size !== own.length) names.push(own.join());
    look(kids);
  };
  look(Creature({ host: { kind: 'creature', color: '#f5834a', shape: 'block', eyes: 'dots', limbs: 'stubs', top: 'none', pixels: true, hats: true }, act: 'talk', since: 1, t: 1 } as Parameters<typeof Creature>[0]) as React.ReactNode);
  expect(names).toEqual([]);
});

it('tosses a coin without turning it over, and still topples a tree', () => {
  const fall = [{ do: 'fall', at: 0 }] as Parameters<typeof moved>[0];
  expect(Math.abs(moved(fall, 3, 0, true).r)).toBeLessThan(2);
  expect(moved(fall, 3, 0).r).toBeGreaterThan(75);
});

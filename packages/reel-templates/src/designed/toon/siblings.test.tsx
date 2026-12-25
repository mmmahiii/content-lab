import type { ReactElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { expect, it, vi } from 'vitest';
import { ActorView } from './Actor';
import { Beast } from './Beast';
import { beastPose, CREATURES } from './creatures';
import { Happen, HAPPENS } from './Happen';
import { inkOf, Kit } from './kit';

/**
 * Two parts of one drawing that share a key are told apart when it is first drawn but not when
 * it changes: an eye that shuts and opens again left its old self behind, on top of the new one.
 */
const twice = vi.hoisted(() => new Set<string>());
const watch = vi.hoisted(() => (real: Record<string, unknown>) => {
  const look = (children: unknown): void => {
    if (!Array.isArray(children)) return;
    const seen = new Set<string>();
    for (const c of children as (ReactElement | unknown[] | null)[]) {
      if (Array.isArray(c)) look(c);
      else if (c && typeof c === 'object' && c.key != null) {
        if (seen.has(String(c.key))) twice.add(`${String(c.type)} ${c.key}`);
        seen.add(String(c.key));
      }
    }
  };
  const spy = (name: string) => (type: unknown, props: { children?: unknown }, ...rest: unknown[]) => {
    look(props?.children);
    return (real[name] as (...a: unknown[]) => unknown)(type, props, ...rest);
  };
  return Object.fromEntries(Object.entries(real).map(([k, v]) => [k, /^jsx/.test(k) && typeof v === 'function' ? spy(k) : v]));
});
vi.mock('react/jsx-dev-runtime', async (real) => watch(await real()));
vi.mock('react/jsx-runtime', async (real) => watch(await real()));

it('never gives two parts of a person the same key', () => {
  for (const hair of ['short', 'long', 'afro', 'ponytail', 'hijab', 'bald']) {
    for (const accessory of ['none', 'glasses', 'headphones', 'earrings', 'helmet', 'cape']) {
      for (const [action, expression] of [['idle', 'sad'], ['talk', 'happy'], ['facepalm', 'tired'], ['walk', 'scared']] as const) {
        renderToStaticMarkup(<ActorView layer={{ kind: 'character', x: 0, y: 0, w: 420, h: 820, hair, accessory, actions: [{ at: 0, action, expression }] }} t={0.8} sceneSeconds={3} index={0} />);
      }
    }
  }
  expect([...twice]).toEqual([]);
});

it('never gives two flames or two puffs of smoke the same key', () => {
  for (const what of HAPPENS) for (const u of [0.05, 0.4, 1.1, 2.7]) renderToStaticMarkup(<Happen it={{ what, u, left: 9, x: 500, y: 700, w: 200, h: 220, floor: 1580, k: 1, ink: '#222222', lw: 1, seed: 3 }} />);
  expect([...twice]).toEqual([]);
});

it('never gives two parts of an animal the same key', () => {
  for (const c of Object.values(CREATURES)) {
    for (const action of ['idle', 'walk', 'talk']) {
      const f = beastPose(c, [{ at: 0, action }], 0, 0.6, 2, 'happy');
      const k = new Kit({ t: 0.6, light: { from: -1 }, ink: inkOf({}), id: 'b', seed: 2 } as ConstructorParameters<typeof Kit>[0]);
      renderToStaticMarkup(<svg><Beast c={c} k={k} f={f} since={2} gone={0} seed={2} /></svg>);
    }
  }
  expect([...twice]).toEqual([]);
});

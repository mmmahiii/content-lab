import { expect, it } from 'vitest';
import type { DesignedReelProps } from '../schema';
import loaf from '../../../../three-d/samples/first_loaf.json';
import { blockingFor } from './blocking';

const props = loaf.props as unknown as DesignedReelProps;

it('says where everybody and everything is at every moment, with its drawing', () => {
  const plans = blockingFor(props, 10);
  expect(plans).toHaveLength(props.scenes.length);
  plans.forEach((plan, n) => {
    const steps = Math.ceil(props.scenes[n].seconds * 10);
    expect(plan!.people.length + plan!.things.length + plan!.pets.length).toBeGreaterThan(0);
    for (const track of [...plan!.people, ...plan!.things, ...plan!.pets]) {
      expect(track.steps.length).toBeGreaterThanOrEqual(steps);
      expect(track.steps.flat().every((v) => v !== null && !Number.isNaN(v))).toBe(true);
    }
    expect(plan!.camera.length).toBeGreaterThanOrEqual(steps);
    for (const thing of plan!.things) expect(thing.art[0]).toMatch(/^<.*(path|rect|circle|ellipse)/s);
  });
});

it('leaves a scene of words alone to the drawing', () => {
  const words = { ...props.scenes[0], background: { kind: 'solid', colors: ['#fff'] }, layers: [] } as unknown as DesignedReelProps['scenes'][number];
  expect(blockingFor({ ...props, scenes: [words] })).toEqual([null]);
});

it('brings things in, turns them round and takes them away when the drawing does', () => {
  const can = { kind: 'object', thing: 'watering-can', id: 'can', x: 300, y: 1580, effect: 'none', delay: 1, until: 2, flip: true, duration: 0.5, idle: 'none' };
  const art = { kind: 'svg', markup: '<svg viewBox="0 0 100 50"><rect width="100" height="50" fill="#c0392b"/></svg>', x: 100, y: 900, w: 400, h: 200, effect: 'none', delay: 0, duration: 0.5, idle: 'none' };
  const scene = { ...props.scenes[0], layers: [can, art], shots: [], cuts: [] } as unknown as DesignedReelProps['scenes'][number];
  const [plan] = blockingFor({ ...props, scenes: [scene] }, 10);
  const [first, drawing] = plan!.things;
  expect([0, 9, 10, 19, 20].map((i) => first.here[i])).toEqual([0, 0, 1, 1, 0]);
  expect(new Set(first.flip)).toEqual(new Set([-1]));
  expect(first.art).toHaveLength(4);
  expect(drawing.art[0]).toContain('#c0392b');
  expect(drawing.steps[0].slice(0, 2)).toEqual([300, 1100]);
  expect(drawing.here.every((v) => v === 1)).toBe(true);
});

it('puts the dashboard of a car in front of whoever is in it, and lets the trees go by', () => {
  const inside = (world: string) => blockingFor({ ...props, scenes: [{ ...props.scenes[0], background: { kind: 'world', world } } as unknown as DesignedReelProps['scenes'][number]] }, 10)[0]!.planes;
  expect(inside('moving-car').map((p) => [!!p.front, p.drift?.round])).toEqual([[false, undefined], [false, 1410], [false, undefined], [false, undefined], [true, undefined]]);
  expect(inside('car').some((p) => p.drift)).toBe(false);
  expect(inside('car').at(-1)!.front).toBe(true);
  expect(inside('kitchen').some((p) => p.front || p.drift)).toBe(false);
});

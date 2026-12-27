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

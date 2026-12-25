import fs from 'node:fs';
import path from 'node:path';
import { Fragment } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import type { MadePlace } from '../schema';
import { thingFor } from './library';
import { CLOSE_BY, drawPlace, PLACE_NAMES } from './Places';

/** Places nobody drew beforehand are put together from parts: every part the planner can ask
 *  for (reels/places.py) has to be one this side can draw. */
const planner = fs.readFileSync(path.resolve(__dirname, '../../../../factory/src/content_lab_factory/reels/places.py'), 'utf8');
const parts = (name: string): string[] => JSON.parse(new RegExp(`^${name} = (\\[.*?\\])`, 'm').exec(planner)![1]!) as string[];
const drawn = (made: MadePlace | undefined, world = 'somewhere', time = 'day'): string => {
  const p = drawPlace(world, { t: 0.7, colors: [], palette: ['#f2e8d5', '#e2603a', '#1f4e6b', '#f4b942', '#2b2a3a', '#ffffff'], time, style: {}, seed: 'x', made });
  return renderToStaticMarkup(<svg>{[...p.planes, ...p.near].map((q, i) => <Fragment key={i}>{q.node}</Fragment>)}</svg>);
};

describe('a place put together from its parts', () => {
  const differ = (makes: Array<[string, MadePlace]>): void => {
    const seen = new Map<string, string>();
    for (const [name, made] of makes) {
      const svg = drawn(made);
      expect(svg, name).not.toMatch(/NaN|undefined/);
      expect(seen.get(svg), `${name} is drawn just like another`).toBeUndefined();
      seen.set(svg, name);
    }
  };

  it('has every wall, window, ground and far-off thing the planner can ask for', () => {
    differ(parts('WALLS').map((wall) => [wall, { indoor: true, wall, wall_color: '#c08a60', ground: 'boards' }]));
    differ(parts('WINDOWS').map((windows) => [windows, { indoor: true, wall: 'plain', windows, ground: 'boards' }]));
    differ(parts('GROUNDS').map((ground) => [ground, { ground }]));
    differ(['', ...parts('BEYOND'), 'pyramid'].map((name) => [name, { ground: 'grass', beyond: name ? [name] : [] }]));
  });

  it('is drawn at every hour, and so is every place of its own', () => {
    for (const time of ['dawn', 'day', 'dusk', 'night']) {
      expect(drawn({ ground: 'sand', beyond: ['dunes'], set: [{ thing: 'cactus', at: 'left' }] }, 'somewhere', time)).not.toMatch(/NaN|undefined/);
      for (const name of PLACE_NAMES) expect(drawn(undefined, name, time), name).not.toMatch(/NaN|undefined/);
    }
  });
});

describe('what stands between us and the room', () => {
  const near = (world: string, o: Partial<Parameters<typeof drawPlace>[1]> = {}) => drawPlace(world, { t: 0.7, colors: [], palette: ['#f2e8d5', '#e2603a', '#1f4e6b', '#f4b942', '#2b2a3a', '#ffffff'], time: 'day', style: {}, seed: 'x', ...o }).near.filter((p) => p.corner);

  it('is something that can be drawn, in every place that has it', () => {
    for (const [name, all] of Object.entries(CLOSE_BY)) {
      expect(PLACE_NAMES, name).toContain(name);
      for (const [thing, , , on] of all) for (const it of [thing, ...(on ?? []).map((q) => q[0])]) expect(thingFor(it), `${name}: ${it}`).toBeDefined();
    }
  });

  it('keeps to the corners, and out of the way of a desk in front', () => {
    const office = near('office');
    expect(office.length).toBeGreaterThan(0);
    expect(new Set(office.map((p) => p.corner)).size).toBe(office.length);
    expect(near('office', { bare: true })).toEqual([]);
  });
});

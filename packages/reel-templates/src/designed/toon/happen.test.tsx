import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import type { CharacterLayer, Layer, ObjectLayer, Scene } from '../schema';
import { awayAt, dustAt, kindOf, markOf, setStage, type Stage } from './director';
import { goingOn, Happen, HAPPENS } from './Happen';
import { doingsOf } from './work';

const person = (id: string, x: number, actions: CharacterLayer['actions'], more: Partial<CharacterLayer> = {}): CharacterLayer =>
  ({ kind: 'character', id, x: x - 210, y: 780, w: 420, h: 820, facing: 'right', actions, ...more }) as CharacterLayer;
const thing = (id: string, x: number, place?: string, more: Partial<ObjectLayer> = {}): ObjectLayer => ({ kind: 'object', id, thing: id, x, y: 0, size: 1, ...(place ? { place } : {}), ...more }) as ObjectLayer;
const stageOf = (layers: Layer[], seconds = 4): Stage => setStage({ seconds, background: { kind: 'world', world: 'office' }, layers } as Scene, undefined);

describe('what goes on by itself', () => {
  it('has a drawing at every moment', () => {
    for (const what of HAPPENS) {
      const drawn = [0.05, 0.4, 1.1, 2.7].map((u) => renderToStaticMarkup(<svg><Happen it={{ what, u, left: 9, x: 500, y: 700, w: 200, h: 220, floor: 1580, k: 1, ink: '#222222', lw: 1, seed: 3 }} /></svg>));
      expect(Math.max(...drawn.map((d) => d.length)), what).toBeGreaterThan(60);
      expect(drawn.join(''), what).not.toMatch(/NaN|undefined/);
    }
  });

  it('starts when it is told to and stops when somebody puts it out', () => {
    const fire = [{ at: -1, do: 'burn', seconds: 2.7 }, { at: 1.5, do: 'smoke' }];
    expect(goingOn(fire, 0, 4).map((g) => g.what)).toEqual(['burn']);
    expect(goingOn(fire, 1.6, 4).map((g) => g.what)).toEqual(['burn', 'smoke']);
    expect(goingOn(fire, 3, 4).map((g) => g.what)).toEqual(['smoke']);
  });
});

describe('turning to dust', () => {
  const guard = person('guard', 700, [{ at: 0, action: 'idle' }], { fx: [{ at: 1, do: 'crumble' }] });
  it('takes somebody away bit by bit, and the camera stops waiting for them', () => {
    const stage = stageOf([person('titan', 300, [{ at: 0, action: 'idle' }]), guard]);
    expect(dustAt(guard, 0.9)).toBe(0);
    expect(dustAt(guard, 1.4)).toBeCloseTo(0.5);
    expect([0.5, 1.4, 2].map((t) => awayAt(stage, 'guard', t))).toEqual([false, false, true]);
    expect(awayAt(stage, 'titan', 2)).toBe(false);
  });
  it('leaves its heap when the thing itself is gone', () => {
    expect(goingOn([{ at: 1, do: 'crumble' }, { at: 1.1, do: 'vanish' }], 3.5, 4).map((g) => g.what)).toContain('crumble');
  });
});

describe('a pile', () => {
  it('of papers is a stack on the desk, not twenty sheets across the room', () => {
    const stage = stageOf([thing('desk', 540), thing('paper', 540, 'desk', { many: 20 }), person('boss', 160, [{ at: 0, action: 'idle' }])]);
    const desk = stage.objects.find((o) => kindOf(o.layer) === 'desk')!;
    const sheets = stage.objects.filter((o) => kindOf(o.layer) === 'paper').map((o) => markOf(stage, o, 1));
    expect(sheets).toHaveLength(20);
    const top = markOf(stage, desk, 1).y - desk.thing.h * desk.k;
    for (const s of sheets) {
      expect(Math.abs(s.x - desk.layer.x)).toBeLessThan((desk.thing.w * desk.k) / 2);
      expect(s.y).toBeLessThan(top + 40);
      expect(s.y).toBeGreaterThan(top - 260);
    }
  });

  it('of anything else keeps to the width of what it stands on', () => {
    const stage = stageOf([thing('table', 540), thing('mug', 540, 'table', { many: 9 })]);
    const mugs = stage.objects.filter((o) => kindOf(o.layer) === 'mug').map((o) => markOf(stage, o, 1));
    expect(mugs.length).toBeGreaterThan(5);
    expect(Math.max(...mugs.map((m) => m.x)) - Math.min(...mugs.map((m) => m.x))).toBeLessThan(470);
    expect(new Set(mugs.map((m) => Math.round(m.y))).size).toBeGreaterThan(1);
  });
});

describe('a fire extinguisher', () => {
  it('is aimed from beside the fire, and the foam lands on it', () => {
    const toaster = person('toaster', 540, [{ at: 0, action: 'idle' }], { being: 'toaster', place: 'counter' });
    const stage = stageOf([thing('counter', 540, 'floor'), thing('fire-extinguisher', 900), person('nana', 860, [{ at: 0, action: 'pick-up', target: 'fire-extinguisher' }, { at: 1, action: 'spray', target: 'toaster', tool: 'fire-extinguisher' } as never], { facing: 'left' }), toaster]);
    const body = stage.objects.find((o) => o.being !== undefined)!;
    const who = stage.actors.findIndex((a) => a.id === 'nana');
    const foam = doingsOf(stage, who, 3, '#000', 1).find((d) => d.action === 'spray')!;
    const at = markOf(stage, body, 3);
    expect(foam.kind).toBe('fire-extinguisher');
    expect(Math.abs(foam.work![0] - at.x)).toBeLessThan(20);
    expect(foam.work![1]).toBeLessThan(at.y);
    expect(Math.abs(foam.tip[0] - at.x)).toBeGreaterThan((body.thing.w * body.k) / 2 - 20);
  });
});

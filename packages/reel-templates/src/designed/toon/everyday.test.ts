import { describe, expect, it } from 'vitest';
import type { AnimalLayer, CharacterLayer, Layer, ObjectLayer, Scene } from '../schema';
import { frameAt, momentOf } from './acting';
import { aimOf, cameraAt, faceOf, heldBy, kindOf, markOf, setStage, type Stage } from './director';
import { ACTIONS } from './poses';
import { doingsOf, onTool, siteOf } from './work';
import { beastAt } from './zoo';

/** Ordinary life, as scripts describe it: cooking, mending, lying about, riding, stealing chips. */
const person = (id: string, x: number, actions: CharacterLayer['actions'], more: Partial<CharacterLayer> = {}): CharacterLayer =>
  ({ kind: 'character', id, x: x - 210, y: 780, w: 420, h: 820, facing: 'right', actions, ...more }) as CharacterLayer;
const thing = (id: string, x: number, place?: string, more: Partial<ObjectLayer> = {}): ObjectLayer => ({ kind: 'object', id, thing: id, x, y: 0, size: 1, ...(place ? { place } : {}), ...more }) as ObjectLayer;
const stageOf = (layers: Layer[], world = 'kitchen', seconds = 4): Stage => setStage({ seconds, background: { kind: 'world', world }, layers } as Scene, undefined);
const it_ = (stage: Stage, id: string) => stage.objects.find((o) => o.id === id || kindOf(o.layer) === id)!;
/** Everything a frame needs, worked out: what goes round in circles or comes out as nonsense shows up here. */
const film = (stage: Stage): void => {
  for (let t = 0; t < stage.seconds; t += 0.19) {
    const c = cameraAt(stage, t);
    expect([...c.c, ...c.s, c.z].every(Number.isFinite)).toBe(true);
    for (const o of stage.objects) expect([markOf(stage, o, t).x, markOf(stage, o, t).y].every(Number.isFinite)).toBe(true);
    stage.actors.forEach((a, who) => {
      const f = frameAt(a.layer, t, stage.seconds, a.index, aimOf(stage, who, t));
      expect(Object.values(f).filter((v) => typeof v === 'number').every(Number.isFinite)).toBe(true);
      doingsOf(stage, who, t, '#000', 1);
    });
  }
};

describe('anything done to anything', () => {
  it('never ties a hand and a thing in a knot', () => {
    for (const action of ACTIONS) {
      for (const next of ['throw', 'eat', 'give']) {
        const cast = [person('ada', 320, [{ at: 0, action, target: 'garlic' }, { at: 1.2, action: next, target: next === 'give' ? 'bo' : next === 'throw' ? 'pan' : 'garlic' }]), person('bo', 860, [{ at: 0, action: 'idle' }])];
        expect(() => film(stageOf([thing('table', 540), thing('garlic', 540, 'table'), thing('pan', 860, 'floor'), ...cast], 'kitchen', 2.2)), `${action}, then ${next}`).not.toThrow();
      }
    }
  }, 60_000);
});

describe('work', () => {
  it('leaves the face to be seen, however high the pot stands', () => {
    for (const [action, on, under] of [['stir', 'pot', 'cooker'], ['whisk', 'bowl', 'table'], ['decorate', 'cake', 'table'], ['chop', 'carrot', 'counter'], ['spread', 'toast', 'table']] as const) {
      const stage = stageOf([thing(under, 540), thing(on, 540, under), person('ada', 320, [{ at: 0, action, target: on }])]);
      const tool = heldBy(stage, 0, 1);
      expect(tool, `${action} needs something in the hand`).toBeDefined();
      for (const t of [0.6, 1, 1.4, 1.8]) {
        const [fx, fy] = faceOf(stage, 0, t);
        const grip = onTool(stage, 0, tool!, t, tool!.thing.grip as [number, number] | undefined).p;
        expect(Math.hypot(grip[0] - fx, grip[1] - fy), `${action} at ${t}`).toBeGreaterThan(90);
      }
    }
  });

  it('is done with the right tool', () => {
    const kit = (action: string, target: string, under?: string) => {
      const stage = stageOf([...(under ? [thing(under, 600)] : []), thing(target, 600, under), person('ada', 300, [{ at: 0, action, target }])], 'garden');
      return kindOf(heldBy(stage, 0, 0.8)!.layer);
    };
    expect(kit('cut', 'cake', 'table')).toBe('knife');
    expect(kit('cut', 'ribbon', 'table')).toBe('scissors');
    expect(kit('chop', 'tree')).toBe('axe');
    expect(kit('chop', 'log')).toBe('axe');
  });

  it('uses the salt that is there', () => {
    const stage = stageOf([thing('cooker', 540), thing('pot', 540, 'cooker'), thing('salt', 640, 'cooker'), person('ada', 300, [{ at: 0, action: 'sprinkle', target: 'pot' }])]);
    expect(kindOf(heldBy(stage, 0, 0.8)!.layer)).toBe('salt');
  });

  it('knocks the nail in where the hammer lands', () => {
    const stage = stageOf([person('ada', 400, [{ at: 0, action: 'hammer' }])], 'living-room');
    const site = siteOf(stage, 0, stage.actors[0]!.layer.actions![0]!, 1)!;
    const blows = Array.from({ length: 60 }, (_, n) => onTool(stage, 0, heldBy(stage, 0, 1)!, 0.8 + n / 30).p).map((tip) => Math.hypot(tip[0] - site[0], tip[1] - site[1]));
    expect(Math.min(...blows)).toBeLessThan(24);
    expect(Math.max(...blows)).toBeGreaterThan(120);
    // ... with the sofa out of the way, and in the open into a fence.
    expect(stage.taken.has('sofa')).toBe(true);
    expect(it_(stageOf([person('ada', 400, [{ at: 0, action: 'hammer' }])], 'park'), 'fence')).toBeDefined();
  });

  it('leaves the toast on its plate', () => {
    const stage = stageOf([thing('table', 540), thing('plate', 540, 'table'), thing('toast', 540, 'plate'), person('ada', 300, [{ at: 0, action: 'spread', target: 'toast' }])]);
    expect(Math.abs(markOf(stage, it_(stage, 'toast'), 0).x - markOf(stage, it_(stage, 'plate'), 0).x)).toBeLessThan(60);
  });
});

describe('where people are', () => {
  it('lie under the car with the car in front of them, and all of them in the picture first', () => {
    const stage = stageOf([thing('car', 600, 'floor'), person('dev', 500, [{ at: 0, action: 'fix', target: 'car' }], { place: 'under-car' })], 'garage');
    const { layer } = stage.actors[0]!;
    expect(layer.perch).toMatchObject({ ground: true, under: 'car' });
    expect(momentOf(layer, 0.5, 4).posture).toBe('lie');
    expect(it_(stage, 'bed')).toBeUndefined();
    expect(stage.shots[0]!.size).toBe('full');
  });

  it('lie on the grass, not on a bed in the park', () => {
    const stage = stageOf([person('dev', 540, [{ at: 0, action: 'sigh' }, { at: 1, action: 'lie' }])], 'park');
    expect(stage.actors[0]!.layer.perch?.ground).toBe(true);
    expect(it_(stage, 'bed')).toBeUndefined();
  });

  it('are not talked over when they lie down', () => {
    const said = { kind: 'captions', x: 60, y: 1252, w: 960, size: 100, chunks: [{ at: 0, end: 4, words: [{ text: 'hello', at: 0 }] }] } as unknown as Layer;
    const stage = stageOf([person('dev', 540, [{ at: 0, action: 'sigh' }, { at: 1, action: 'lie' }, { at: 1.8, action: 'sleep' }]), said], 'park');
    const cam = cameraAt(stage, 3);
    const y = cam.s[1] + (faceOf(stage, 0, 3)[1] - cam.c[1]) * cam.z;
    expect(y < 1130 || y > 1480, `the face is at ${y}`).toBe(true);
  });

  it('cuddle where they sit', () => {
    const stage = stageOf([thing('sofa', 540, 'floor'), person('sam', 330, [{ at: 0, action: 'cuddle', target: 'dev' }], { place: 'sofa' }), person('dev', 760, [{ at: 0, action: 'idle' }], { place: 'sofa' })], 'living-room');
    const [a, b] = stage.actors.map((q) => q.layer.x + q.layer.w / 2 + momentOf(q.layer, 1, 4).moved);
    expect(Math.abs(a! - b!)).toBeLessThan(200);
    expect(momentOf(stage.actors[0]!.layer, 1, 4).posture).toBe('sit');
  });

  it('go along in what they ride, and stay where they are on a treadmill', () => {
    const drive = stageOf([thing('car', 300, 'floor'), person('sam', 300, [{ at: 0, action: 'ride', target: 'car', to: 900 }], { place: 'car' })], 'street');
    const car = drive.objects.find((o) => o.segs.some((s) => s.kind === 'ridden'))!;
    const far = (t: number) => markOf(drive, car, t).x - (drive.actors[0]!.layer.x + drive.actors[0]!.layer.w / 2 + momentOf(drive.actors[0]!.layer, t, 4).moved);
    expect(Math.abs(far(0.5) - far(3))).toBeLessThan(8);
    const run = stageOf([thing('treadmill', 540, 'floor'), person('sam', 540, [{ at: 0, action: 'run', target: 'treadmill' }], { place: 'treadmill' })], 'gym');
    expect(Math.abs(momentOf(run.actors[0]!.layer, 3, 4).moved - momentOf(run.actors[0]!.layer, 0.5, 4).moved)).toBeLessThan(10);
  });
});

describe('a ship', () => {
  it('is out at sea when people stand on the headland, and not behind the lighthouse', () => {
    const headland = { seconds: 4, background: { kind: 'world', world: 'somewhere', made: { ground: 'grass', beyond: ['sea'], set: [{ thing: 'lighthouse', at: 'right' }] } }, layers: [person('ada', 320, [{ at: 1, action: 'wave', target: 'ship' }]), thing('ship', 860)] } as unknown as Scene;
    const stage = setStage(headland, undefined);
    const ship = markOf(stage, it_(stage, 'ship'), 2);
    expect(ship.y).toBeLessThan(1440);
    expect(Math.abs(ship.x - 860)).toBeGreaterThan(150);
    expect(Math.abs(ship.x - 320)).toBeGreaterThan(150);
  });
});

describe('out of the hand', () => {
  it('goes what was worked on, not the tool the scene put there', () => {
    const stage = stageOf([thing('counter', 540), thing('garlic', 480, 'counter'), thing('knife', 600, 'counter'), thing('pan', 760, 'counter'), person('ada', 300, [{ at: 0, action: 'chop', target: 'garlic' }, { at: 1.6, action: 'throw', target: 'pan' }])]);
    const lay = markOf(stage, it_(stage, 'knife'), -5);
    expect(kindOf(heldBy(stage, 0, 1)!.layer)).toBe('knife');
    const [knife, garlic, pan] = ['knife', 'garlic', 'pan'].map((id) => markOf(stage, it_(stage, id), 3.5));
    expect(Math.abs(garlic!.x - pan!.x)).toBeLessThan(120);
    expect(Math.hypot(knife!.x - lay.x, knife!.y - lay.y)).toBeLessThan(5);
    expect(knife!.alpha).toBe(1);
  });

  it('and back into it, to be seen again', () => {
    const stage = stageOf([thing('counter', 540), thing('bowl', 480, 'counter'), thing('whisk', 300, 'hand of ada'), thing('paintbrush', 700, 'counter'), person('ada', 300, [{ at: 0, action: 'whisk', target: 'bowl' }, { at: 1.3, action: 'paint' }, { at: 2.6, action: 'whisk', target: 'bowl' }])]);
    expect(kindOf(heldBy(stage, 0, 2)!.layer)).toBe('paintbrush');
    expect(kindOf(heldBy(stage, 0, 3.4)!.layer)).toBe('whisk');
    expect(markOf(stage, it_(stage, 'whisk'), 3.4).alpha).toBe(1);
  });

  it('goes the sandwich, in the beak of whoever took it', () => {
    const bird = { kind: 'animal', id: 'bird', species: 'bird', x: 760, y: 1500, actions: [{ at: 1.2, action: 'take', target: 'sandwich' }] } as unknown as AnimalLayer;
    const stage = stageOf([person('sam', 330, [{ at: 0, action: 'eat', target: 'sandwich' }, { at: 1.9, action: 'shock' }]), thing('sandwich', 330, 'hand of sam'), bird], 'park', 4);
    const food = it_(stage, 'sandwich');
    expect(markOf(stage, food, 0.5).by).toBe(0);
    expect(markOf(stage, food, 3.6).by).toBeUndefined();
    expect(Math.abs(markOf(stage, food, 3.6).x - beastAt(stage.animals[0]!, 3.6, 4).x)).toBeLessThan(260);
  });

  it('goes the egg into the bowl', () => {
    const stage = stageOf([thing('table', 540), thing('bowl', 540, 'table'), thing('egg', 760, 'hand of dev'), person('dev', 760, [{ at: 0.3, action: 'drop', target: 'bowl' }], { facing: 'left' })]);
    const [egg, bowl] = [markOf(stage, it_(stage, 'egg'), 3), markOf(stage, it_(stage, 'bowl'), 3)];
    expect(Math.abs(egg.x - bowl.x)).toBeLessThan(100);
    expect(egg.y).toBeLessThan(bowl.y + 10);
  });
});

describe('people beside animals and in cars', () => {
  const dog = { kind: 'animal', species: 'dog', id: 'rex', x: 350, y: 1286, w: 380, facing: 'left', actions: [{ at: 0, action: 'lie' }] } as unknown as Layer;
  it('gives to the dog, not to whoever else is there', () => {
    const stage = stageOf([person('mia', 320, []), person('sam', 760, [{ at: 0.6, action: 'give', target: 'rex' }], { prop: 'sausage' }), dog], 'street');
    expect(stage.actors[1]!.layer.x + stage.actors[1]!.layer.w / 2).toBeGreaterThan(700);
  });
  it('nobody climbs across a car to whisper', () => {
    const stage = stageOf([person('mia', 300, []), person('sam', 1010, [{ at: 0.6, action: 'whisper', target: 'mia' }])], 'car');
    expect(stage.actors[1]!.layer.x + stage.actors[1]!.layer.w / 2).toBeCloseTo(1010, 0);
  });
});

describe('a thing thrown at somebody', () => {
  const thrownAt = (holds?: string, after: CharacterLayer['actions'] = []) => {
    const layers: Layer[] = [person('thor', 300, [{ at: 0.2, action: 'throw', target: 'steve' }]), person('steve', 820, [{ at: 0, action: 'idle' }, ...after], { facing: 'left' }), thing('hammer', 0, 'hand of thor')];
    if (holds) layers.push(thing(holds, 0, 'hand of steve'));
    const stage = stageOf(layers, 'rooftop', 6);
    film(stage);
    return { stage, at: (t: number) => markOf(stage, it_(stage, 'hammer'), t) };
  };
  it('lands on the floor by whoever it hit, not in the air on their face', () => {
    const { stage, at } = thrownAt();
    expect(at(5).x).toBeGreaterThan(640);
    expect(at(5).y).toBeGreaterThan(stage.feet - 60);
  });
  it.each(['shield', 'round-shield'])('comes back off a %s to whoever threw it', (holds) => {
    const { stage, at } = thrownAt(holds);
    const path = Array.from({ length: 60 }, (_, i) => at(i * 0.1).x);
    expect(Math.max(...path)).toBeGreaterThan(620);
    expect(at(5).x).toBeLessThan(480);
    expect(at(5).y).toBeGreaterThan(stage.feet - 60);
    expect(heldBy(stage, 1, 5)?.id).toBe(holds);
  });
  it('stays with whoever catches it', () => {
    const { stage } = thrownAt(undefined, [{ at: 0.7, action: 'catch', target: 'hammer' }]);
    expect(heldBy(stage, 1, 5)?.id).toBe('hammer');
  });
});

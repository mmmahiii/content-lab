import { describe, expect, it } from 'vitest';
import type { AnimalLayer, CaptionsLayer, CharacterLayer, Layer, ObjectLayer, Scene } from '../schema';
import { bonesOf, frameAt, onScreen, palmOf } from './acting';
import { BEAST_ACTIONS, beastPose, CREATURES } from './creatures';
import { cuesOf, type Cue } from './cues';
import { aimOf, brokenFor, cameraAt, CAPTION_TOP, faceOf, kindOf, markOf, setStage, type Stage } from './director';
import { ACTIONS, FEELINGS } from './poses';
import { limbLine, tube } from './rig';
import { beastAt } from './zoo';

/** Whoever and whatever is in a scene has to do what the script says, where it can be seen. */
const person = (id: string, x: number, actions: CharacterLayer['actions'], more: Partial<CharacterLayer> = {}): CharacterLayer =>
  ({ kind: 'character', id, x: x - 210, y: 780, w: 420, h: 820, facing: 'right', actions, ...more }) as CharacterLayer;
const thing = (id: string, name: string, x: number, y: number, more: Partial<ObjectLayer> = {}): ObjectLayer => ({ kind: 'object', id, thing: name, x, y, size: 1, ...more }) as ObjectLayer;
const said: CaptionsLayer = { kind: 'captions', x: 60, y: 1252, w: 960, size: 100, chunks: [{ at: 0, end: 4, words: [{ text: 'hello', at: 0 }] }] } as unknown as CaptionsLayer;
const scene = (layers: Layer[], world = 'office', seconds = 4): Scene => ({ seconds, background: { kind: 'world', world }, layers }) as Scene;
const stageOf = (layers: Layer[], world?: string, seconds?: number): Stage => setStage(scene(layers, world, seconds), undefined);
const hand = (stage: Stage, who: number, t: number) => {
  const a = stage.actors[who]!;
  const f = frameAt(a.layer, t, stage.seconds, a.index, aimOf(stage, who, t));
  return onScreen(a.layer, f, palmOf(bonesOf(f, a.shape), f).at, a.shape.tall);
};
const numbers = (o: object): number[] => Object.values(o).filter((v): v is number => typeof v === 'number');

describe('the drawn cast', () => {
  it('has a drawable pose for every action in every feeling', () => {
    for (const action of ACTIONS) {
      for (const expression of Object.keys(FEELINGS)) {
        for (const t of [0, 0.4, 1.7]) {
          const f = frameAt(person('a', 500, [{ at: 0, action, expression }]), t, 3, 0);
          expect(numbers(f).every(Number.isFinite), `${action} ${expression} at ${t}`).toBe(true);
        }
      }
    }
  });

  it('has a drawable pose for every animal and everything animals do', () => {
    for (const [name, c] of Object.entries(CREATURES)) {
      for (const action of BEAST_ACTIONS) {
        const f = beastPose(c, [{ at: 0, action }], 0, 0.6, 2, 'happy');
        expect(numbers(f).every(Number.isFinite), `${name} ${action}`).toBe(true);
      }
    }
  });

  it('shades a tightly folded arm without the shading crossing itself', () => {
    const folded = tube(limbLine([60, 10], [150, 130], [40, 60], 0.36), 56, 40, 1);
    expect(folded.body).not.toContain('NaN');
    expect(folded.dark).toBe('');
    expect(tube(limbLine([60, 10], [150, 130], [160, 260], 0.36), 56, 40, 1).dark).not.toBe('');
  });
});

describe('doing things to things', () => {
  it('puts a hand on the note being pressed', () => {
    const note = thing('note', 'note', 700, 1000, { size: 2, says: 'DOG WALKER APP' });
    const stage = stageOf([person('ada', 330, [{ at: 0, action: 'idle' }, { at: 1.5, action: 'press', target: 'note' }]), note, said]);
    const reach = [...stage.reaches.values()].find((r) => r.mode === 'touch')!;
    const at = hand(stage, 0, reach.touch + 0.05);
    const m = markOf(stage, stage.objects[0]!, reach.touch);
    const [w, h] = [stage.objects[0]!.thing.w * m.k, stage.objects[0]!.thing.h * m.k];
    expect(at[0]).toBeGreaterThan(m.x - w / 2 - 50);
    expect(at[0]).toBeLessThan(m.x + w / 2 + 50);
    expect(at[1]).toBeGreaterThan(m.y - h - 50);
    expect(at[1]).toBeLessThan(m.y + 50);
  });

  it('keeps what is picked up in the hand', () => {
    const stage = stageOf([person('ada', 400, [{ at: 0.2, action: 'pick-up', target: 'mug' }]), thing('table', 'table', 700, 1590), thing('mug', 'mug', 640, 1200)]);
    const mug = stage.objects.find((o) => o.id === 'mug')!;
    expect(markOf(stage, mug, 0).by).toBeUndefined();
    expect(markOf(stage, mug, 3.5).by).toBe(0);
  });

  it('smashes a mug that is knocked to the floor, and not a cushion', () => {
    const drop = (name: string) => {
      const stage = stageOf([person('ada', 300, [{ at: 0, action: 'idle' }]), thing('it', name, 700, 1100, { moves: [{ at: 1, do: 'fall' }] } as Partial<ObjectLayer>)], 'kitchen');
      return brokenFor(stage.objects[0]!, 3.8);
    };
    expect(drop('mug')).toBeGreaterThan(0);
    expect(drop('cushion')).toBeUndefined();
  });

  it('brings two people close enough to shake hands', () => {
    const stage = stageOf([person('a', 330, [{ at: 0, action: 'walk' }, { at: 2, action: 'handshake' }]), person('b', 750, [{ at: 0, action: 'idle' }, { at: 2, action: 'handshake' }], { facing: 'left' })]);
    const [one, two] = [hand(stage, 0, 3), hand(stage, 1, 3)];
    expect(Math.hypot(one[0] - two[0], one[1] - two[1])).toBeLessThan(100);
  });
});

describe('animals with things', () => {
  const beast = (id: string, species: string, x: number, actions: AnimalLayer['actions'], more: Partial<AnimalLayer> = {}): AnimalLayer =>
    ({ kind: 'animal', id, species, x: x - 190, y: 1286, w: 380, facing: 'right', actions, ...more }) as AnimalLayer;
  const from = (stage: Stage, id: string, t: number) => {
    const o = stage.objects.find((it) => it.id === id)!;
    const m = markOf(stage, o, t);
    const b = beastAt(stage.animals[0]!, t, stage.seconds);
    return { mark: m, away: Math.abs(m.x - b.x) };
  };

  it('fetch a shoe and come back with it in their mouth', () => {
    const stage = stageOf([person('ana', 260, [{ at: 0, action: 'idle' }]), beast('rex', 'dog', 480, [{ at: 0, action: 'fetch', target: 'shoe' }]), thing('shoe', 'shoe', 960, 1600)], 'living-room', 4);
    expect(from(stage, 'shoe', 0).mark.pet).toBeUndefined();
    const end = from(stage, 'shoe', 3.9);
    expect(end.mark.pet).toBe(0);
    expect(end.away).toBeLessThan(260);
    expect(end.mark.x).toBeLessThan(700);
  });

  it('take what a person gives them', () => {
    const stage = stageOf([person('mia', 330, [{ at: 0.4, action: 'give', target: 'bolt' }], { prop: 'teddy' } as Partial<CharacterLayer>), beast('bolt', 'robot', 740, [{ at: 0, action: 'idle' }], { facing: 'left' })], 'bedroom', 4);
    const teddy = stage.objects.find((o) => o.thing && kindOf(o.layer) === 'teddy')!;
    expect(markOf(stage, teddy, 0).by).toBe(0);
    expect(markOf(stage, teddy, 3.8).pet).toBe(0);
  });

  it('let go of what they drop', () => {
    const stage = stageOf([beast('rex', 'dog', 540, [{ at: 0, action: 'idle' }, { at: 1.2, action: 'drop' }], { prop: 'ball' })], 'park', 4);
    const ball = stage.objects[0]!;
    expect(markOf(stage, ball, 0.5).pet).toBe(0);
    const after = markOf(stage, ball, 3.8);
    expect(after.pet).toBeUndefined();
    expect(after.y).toBeGreaterThan(markOf(stage, ball, 0.5).y);
  });
});

describe('chases', () => {
  const run = [{ at: 0, action: 'run', expression: 'scared' }];
  it('keep going past the end of the park, with the camera alongside', () => {
    const goose = { kind: 'animal', id: 'g', species: 'goose', x: -59, y: 1255, w: 418, facing: 'right', actions: [{ at: 0, action: 'run' }] } as AnimalLayer;
    const stage = stageOf([person('jo', 540, run), goose, said], 'park');
    expect(stage.roams).toBe(true);
    const [x] = faceOf(stage, 0, 3.9);
    expect(x).toBeGreaterThan(1380);
    const cam = cameraAt(stage, 3.9);
    const at = (x - cam.c[0]) * cam.z + cam.s[0];
    expect(at).toBeGreaterThan(200);
    expect(at).toBeLessThan(880);
    // Drawn twice (another tab, a jump back in time), it is the same chase.
    expect(stageOf([person('jo', 540, run), goose, said], 'park').roams).toBe(true);
    // The goose never drops out of the chase.
    expect(x - beastAt(stage.animals[0]!, 3.9, 4).x).toBeLessThan(700);
  });
  it('stay inside a room', () => {
    const stage = stageOf([person('jo', 540, run)], 'kitchen');
    expect(stage.roams).toBe(false);
    expect(faceOf(stage, 0, 3.9)[0]).toBeLessThan(1080);
  });
});

describe('the camera', () => {
  it('changes shot at least every few seconds and never shows past the drawing', () => {
    for (const world of ['office', 'park', 'kitchen', 'street']) {
      const stage = stageOf([person('a', 330, [{ at: 0, action: 'talk' }, { at: 3, action: 'shrug' }]), person('b', 750, [{ at: 0, action: 'listen' }, { at: 4, action: 'laugh' }], { facing: 'left' }), said], world, 8);
      const cuts = [...stage.shots.map((s) => s.at), 8];
      for (let i = 1; i < cuts.length; i++) expect(cuts[i]! - cuts[i - 1]!, world).toBeLessThan(4.2);
      for (let t = 0; t < 8; t += 0.5) {
        const cam = cameraAt(stage, t);
        expect(Object.values(cam).every((v) => typeof v !== 'number' || Number.isFinite(v))).toBe(true);
      }
    }
  });

  it('keeps the face being shown out of the spoken words', () => {
    const stage = stageOf([person('a', 540, [{ at: 0, action: 'talk' }]), said], 'office', 3);
    const cam = cameraAt(stage, 0.5);
    const [, y] = faceOf(stage, 0, 0.5);
    expect((y - cam.c[1]) * cam.z + cam.s[1]).toBeLessThan(CAPTION_TOP - 60);
  });
});

describe('sounds', () => {
  const at = (list: Cue[], what: string) => list.filter((c) => c.what === what).map((c) => c.at);

  it('land on the frame the thing happens', () => {
    const cat = { kind: 'animal', id: 'cat', species: 'cat', x: 300, y: 1600, actions: [{ at: 0, action: 'idle' }, { at: 0.8, action: 'knock', target: 'mug' }] } as unknown as AnimalLayer;
    const layers = [thing('table', 'table', 640, 1600), thing('mug', 'mug', 700, 1240, { place: 'table' }), cat];
    const list = cuesOf(scene(layers, 'kitchen', 4));
    const mug = stageOf(layers, 'kitchen', 4).objects.find((o) => o.id === 'mug')!;
    const [smash] = at(list, 'smash');
    expect(smash, JSON.stringify(list)).toBeGreaterThan(0.8);
    expect(brokenFor(mug, smash! - 0.05)).toBeUndefined();
    expect(brokenFor(mug, smash! + 0.05)).toBeDefined();
  });

  it('are heard for each foot of someone walking, and stop when they arrive', () => {
    const steps = at(cuesOf(scene([person('jo', 200, [{ at: 0, action: 'walk', to: 800 }])], 'office', 6)), 'step');
    expect(steps.length).toBeGreaterThan(3);
    expect(Math.max(...steps)).toBeLessThan(5);
    expect(cuesOf(scene([person('jo', 540, [{ at: 0, action: 'talk' }])]))).toEqual([]);
  });

  it('are heard for what happens by itself, for as long as it goes on', () => {
    const toaster = thing('toaster', 'toaster', 540, 1240, { place: 'table', moves: [{ at: -1, do: 'smoke' }, { at: 1, do: 'burn' }, { at: 3, do: 'off' }] });
    const list = cuesOf(scene([thing('table', 'table', 540, 1600), toaster, thing('phone', 'phone', 760, 1240, { place: 'table', moves: [{ at: 0.5, do: 'ring', seconds: 1 }] })], 'kitchen', 4));
    const fire = list.find((c) => c.what === 'fire')!;
    expect([fire.at, fire.until]).toEqual([1, 3]);
    expect(at(list, 'catch fire')).toEqual([1]);
    expect(at(list, 'phone ring')).toEqual([0.55]);
    expect(list.map((c) => c.what)).not.toContain('smoke');
  });

  it('are heard each time the hammer comes down', () => {
    const jo = person('jo', 400, [{ at: 0, action: 'idle' }, { at: 0.5, action: 'hammer', target: 'crate' }]);
    const hits = at(cuesOf(scene([jo, thing('crate', 'crate', 760, 1600)], 'workshop', 4)), 'hammer');
    expect(hits.length).toBeGreaterThan(2);
    expect(hits[0]).toBeGreaterThan(0.9);
    expect(hits[1]! - hits[0]!).toBeCloseTo(0.588, 2);
  });

  it('looks at whoever is here, not at the spot somebody left or has not reached yet', () => {
    const middle = (stage: Stage, t: number) => {
      const c = cameraAt(stage, t);
      return { left: c.c[0] - c.s[0] / c.z, right: c.c[0] + (1080 - c.s[0]) / c.z };
    };
    const late = stageOf([person('ben', 760, [{ at: 0, action: 'idle' }]), person('mum', -500, [{ at: 0, action: 'idle' }, { at: 2, action: 'walk', to: 320 }])], 'kitchen', 4);
    const before = middle(late, 0.8);
    expect(before.left).toBeLessThan(700);
    expect(before.right).toBeGreaterThan(820);
    expect(before.right - before.left).toBeLessThan(900); // on Ben, not backed away to fit someone who isn't here
    const gone = stageOf([person('ben', 540, [{ at: 0, action: 'walk', to: 1580 }]), person('mum', 320, [{ at: 0, action: 'idle' }])], 'kitchen', 5);
    const after = middle(gone, 4.8);
    expect(after.left).toBeLessThan(280);
    expect(after.right).toBeGreaterThan(360);
  });
});

describe('how a reel opens', () => {
  const acts: CharacterLayer['actions'] = [{ at: 0, action: 'talk' }];
  it('never starts on a small figure, and cuts away soon', () => {
    for (const world of ['office', 'park', 'kitchen', 'cafe', 'gym', 'street', 'classroom', 'beach']) {
      for (const seconds of [2.4, 3.1, 4, 5.5]) {
        const stage = setStage({ ...scene([person('ada', 330, acts)], world, seconds), opening: true }, undefined);
        expect(['medium', 'close'], `${world} ${seconds}`).toContain(stage.shots[0]!.size);
        expect(stage.shots[1]!.at, `${world} ${seconds}`).toBeLessThanOrEqual(1.85);
        stage.shots.slice(1).forEach((s, i) => expect(s.at - stage.shots[i]!.at).toBeGreaterThan(0.7));
      }
    }
  });

  it('leaves later scenes free to show the whole place', () => {
    const sizes = ['office', 'park', 'kitchen', 'cafe', 'gym', 'street', 'classroom', 'beach'].map((w) => stageOf([person('ada', 330, acts)], w).shots[0]!.size);
    expect(sizes.some((s) => s === 'wide' || s === 'full')).toBe(true);
  });
});

describe('a thing the story turns on', () => {
  it('has the button on its screen, not balanced on top of it', () => {
    const stage = stageOf([thing('table', 'table', 540, 0), thing('laptop', 'laptop', 540, 0, { place: 'table' }), thing('button', 'red-button', 540, 0, { place: 'laptop-screen' })], 'shop');
    const laptop = stage.objects.find((o) => o.id === 'laptop')!;
    const button = stage.objects.find((o) => o.id === 'button')!;
    expect(button.layer.y).toBeLessThan(laptop.layer.y);
    expect(button.layer.y - button.thing.h * button.k).toBeGreaterThan(laptop.layer.y - laptop.thing.h * laptop.k);
  });

  it('never hides the face of whoever is glad about it', () => {
    const stage = stageOf([person('ada', 540, [{ at: 0, action: 'celebrate' }]), thing('laptop', 'laptop', 540, 0, { place: 'hand of ada' })]);
    const at = aimOf(stage, 0, 1);
    expect(at?.left).toBeDefined();
    expect(at!.to[1]).toBeGreaterThan(330);
  });
});

describe('somebody tiny on somebody huge', () => {
  const pair = (part: 'shoulder' | 'head' | 'hand') =>
    stageOf([
      person('scott', 760, [{ at: 0, action: 'sit' }, { at: 2, action: 'wave' }], { h: 215, aboard: { on: 'titan', part } }),
      person('titan', 400, [{ at: 0, action: 'talk' }, { at: 1, action: 'snap' }, { at: 2.4, action: 'bow' }], { y: 410, h: 1190 }),
    ], 'somewhere');

  it('goes where they go, all through', () => {
    for (const part of ['shoulder', 'head', 'hand'] as const) {
      const stage = pair(part);
      const [host, rider] = ['titan', 'scott'].map((id) => stage.actors.findIndex((a) => a.id === id)) as [number, number];
      for (const t of [0.1, 0.9, 1.4, 2.2, 3, 3.9]) {
        const at = faceOf(stage, rider, t);
        const his = part === 'hand' ? hand(stage, host, t) : faceOf(stage, host, t);
        expect(Math.hypot(at[0] - his[0], at[1] - his[1]), `${part} at ${t}`).toBeLessThan(part === 'hand' ? 330 : 420);
      }
    }
  });

  it('is filmed with them, so the size can be seen', () => {
    const stage = pair('shoulder');
    for (const t of [0.1, 1.5, 3]) {
      const cam = cameraAt(stage, t);
      for (const who of [0, 1]) {
        const face = faceOf(stage, who, t);
        const seen = [0, 1].map((i) => (face[i]! - cam.c[i]!) * cam.z + cam.s[i]!) as [number, number];
        expect(seen[0] > 0 && seen[0] < 1080 && seen[1] > 0 && seen[1] < 1920, `${who} at ${t}: ${seen}`).toBe(true);
      }
    }
  });
});

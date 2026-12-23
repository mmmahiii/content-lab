/**
 * The camera when nobody has planned one: cut on what happens. A hand touching something gets
 * a closer look, a strong feeling gets the face, walking gets room, and no picture stays the
 * same for longer than a couple of seconds.
 */
import type { Scene, Shot } from '../schema';
import { momentOf, sorted } from './acting';
import { reachOf, type Stage } from './director';
import { PACE } from './poses';

const STRONG = new Set(['shock', 'cry', 'laugh', 'facepalm', 'scream', 'shout', 'yawn', 'whisper', 'pray', 'sigh', 'think', 'sleep']);
const FELT = new Set(['surprised', 'sad', 'angry', 'scared', 'love', 'excited', 'embarrassed', 'worried', 'tired', 'proud']);
const TOUCH = new Set(['pick-up', 'take', 'catch', 'peel', 'press', 'open', 'put-down', 'write', 'type', 'stir', 'chop', 'knock', 'read', 'peer', 'scroll', 'drink', 'eat', 'lift']);
const WHOLE = new Set(['dance', 'jump', 'celebrate', 'cheer', 'trip', 'fall', 'collapse', 'throw', 'push', 'pull', 'give', 'handshake', 'high-five', 'hug', 'bow', 'hide', 'kneel', 'float', 'march', 'sneak', 'stretch']);
const GESTURE = new Set(['thumbs-up', 'wave', 'shrug', 'clap', 'salute', 'flex', 'point-up', 'point-self', 'hands-on-hips', 'crossed-arms', 'check-watch', 'pray', 'scratch-head']);
const MAX_HOLD = 2.3;
const MIN_HOLD = 0.75;

interface Beat {
  at: number;
  shot: Omit<Shot, 'at'>;
  weight: number;
}

const seedOf = (scene: Scene) => {
  let h = 7;
  const text = `${scene.background.world}${scene.seconds}${scene.layers.length}${scene.layers.map((l) => ('text' in l ? l.text : 'thing' in l ? l.thing : l.kind)).join('')}`;
  for (let i = 0; i < text.length; i++) h = (h * 33 + text.charCodeAt(i)) >>> 0;
  return h;
};

export function planShots(stage: Stage, scene: Scene): Shot[] {
  const D = scene.seconds;
  const seed = seedOf(scene);
  const beats: Beat[] = [];
  const crowd = stage.actors.length > 1;
  if (!stage.actors.length) {
    // Nobody here: a look round the place, or at the thing that matters.
    const star = stage.objects.find((o) => o.thing.w * o.k < 700)?.id ?? (stage.animals.length ? stage.animals[0]!.id : 'place');
    const out: Shot[] = [{ at: 0, size: stage.objects.length || stage.animals.length ? 'full' : 'wide', on: star, move: 'push' }];
    for (let t = MAX_HOLD, i = 0; t < D - MIN_HOLD; t += MAX_HOLD - 0.3, i++) out.push({ at: t, size: ['medium', 'wide', 'close'][i % 3], on: star, move: i % 2 ? 'drift' : 'push' });
    return out;
  }
  stage.actors.forEach((a, who) => {
    const list = sorted(a.layer);
    const wait = Math.max(0, a.layer.delay ?? 0);
    list.forEach((act, i) => {
      const at = Math.max(0, act.at + wait);
      const end = list[i + 1]?.at ?? D;
      const bias = who === 0 ? 0 : -1;
      const reach = reachOf(stage, who, act);
      if (PACE[act.action]) {
        const m = momentOf(a.layer, Math.max(act.at, end - 0.02), D);
        const from = momentOf(a.layer, act.at, D);
        if (Math.abs(m.moved - from.moved) > 150) beats.push({ at, shot: { size: 'full', on: a.id, move: 'follow' }, weight: 2 + bias });
        return;
      }
      if (TOUCH.has(act.action)) {
        const on = act.target && stage.objects.some((o) => o.id === reach?.id) ? reach!.id! : a.id;
        const small = stage.objects.find((o) => o.id === on);
        // First the reach with the whole upper body, then what the hand is on.
        beats.push({ at: Math.max(0, at - 0.12), shot: { size: ['drink', 'eat'].includes(act.action) ? 'close' : 'medium', on: a.id, move: 'push' }, weight: 5 + bias });
        const touch = reach && reach.mode !== 'look' ? reach.touch : at + (act.action === 'peer' ? 0.55 : 0.4);
        if (small && small.thing.w * small.k < 420 && end - touch > 1.1 && ['peel', 'press', 'open', 'pick-up', 'take', 'write', 'type', 'read', 'peer', 'scroll'].includes(act.action)) beats.push({ at: touch + (act.action === 'peel' ? -0.05 : 0.25), shot: { size: 'close', on, move: 'drift' }, weight: 4 + bias });
        return;
      }
      if (WHOLE.has(act.action)) {
        beats.push({ at: Math.max(0, at - 0.1), shot: { size: 'full', on: crowd && ['give', 'handshake', 'high-five', 'hug'].includes(act.action) ? 'both' : a.id, move: ['dance', 'jump', 'celebrate', 'cheer'].includes(act.action) ? 'handheld' : 'drift' }, weight: 4 + bias });
        return;
      }
      if (GESTURE.has(act.action)) {
        // Said with the hands: they have to be in the picture.
        beats.push({ at, shot: { size: 'medium', on: a.id, move: 'push' }, weight: 4 + bias });
        return;
      }
      if (STRONG.has(act.action) || (act.expression && FELT.has(act.expression) && act.expression !== list[i - 1]?.expression)) {
        beats.push({ at, shot: { size: 'close', on: a.id, move: 'push', enter: act.action === 'shock' || act.expression === 'surprised' ? 'snap' : 'cut' }, weight: 4 + bias });
        return;
      }
      if (crowd && act.action === 'talk') beats.push({ at, shot: { size: i % 2 ? 'close' : 'medium', on: a.id, move: 'drift' }, weight: 3 + bias });
      else if (act.action === 'point' && reach?.id) beats.push({ at: at + 0.35, shot: { size: 'medium', on: reach.id, move: 'push' }, weight: 3 + bias });
    });
  });
  stage.objects.forEach((o) => (o.layer.moves ?? []).forEach((m) => {
    if (['fall', 'fly', 'drive', 'slide', 'open', 'on', 'off', 'appear'].includes(m.do)) beats.push({ at: Math.max(0, m.at - 0.15), shot: { size: m.do === 'drive' ? 'wide' : o.thing.w * o.k < 420 && ['open', 'on', 'off', 'appear', 'shake'].includes(m.do) ? 'medium' : 'full', on: o.id, move: 'drift' }, weight: 3 });
  }));

  const lead = stage.actors[0]!.id;
  // How it opens: the subject big enough to read at a glance, or the whole place first.
  const early = beats.filter((b) => b.at < 0.35).sort((a, b) => b.weight - a.weight)[0];
  const opening: Array<Omit<Shot, 'at'>> = crowd ? [{ size: 'full', on: 'both', move: 'push' }, { size: 'medium', on: 'both', move: 'drift' }] : [{ size: 'medium', on: lead, move: 'push' }, { size: 'full', on: lead, move: 'push' }, { size: 'wide', on: lead, move: 'push' }, { size: 'full', on: lead, move: 'drift' }];
  const out: Shot[] = [{ at: 0, ...(early?.shot ?? (scene.camera === 'close-up' ? { size: 'close', on: lead, move: 'push' } : opening[seed % opening.length]!)) }];
  if (out[0]!.enter) delete out[0]!.enter;
  // Strongest beats first; anything too near a shot already there gives way.
  const placed: Array<Beat> = [];
  for (const b of beats.filter((q) => q !== early).sort((a, c) => c.weight - a.weight || a.at - c.at)) {
    if (b.at < MIN_HOLD || b.at > D - 0.6) continue;
    if (placed.some((q) => Math.abs(q.at - b.at) < MIN_HOLD)) continue;
    placed.push(b);
  }
  // Words change with the scene's own cuts, so the picture may as well.
  for (const at of scene.cuts ?? []) if (at > MIN_HOLD && at < D - 0.6 && !placed.some((q) => Math.abs(q.at - at) < 1)) placed.push({ at, shot: { size: 'any' }, weight: 1 });
  placed.sort((a, b) => a.at - b.at);
  const fill: Array<Omit<Shot, 'at'>> = crowd
    ? [{ size: 'medium', on: 'both', move: 'drift' }, { size: 'close', on: stage.actors[1]!.id, move: 'push' }, { size: 'full', on: 'both', move: 'pull' }, { size: 'close', on: lead, move: 'push' }]
    : [{ size: 'close', on: lead, move: 'push' }, { size: 'full', on: lead, move: 'pull' }, { size: 'medium', on: lead, move: 'drift' }, { size: 'wide', on: lead, move: 'push' }];
  let turn = seed % fill.length;
  const differ = (shot: Omit<Shot, 'at'>, was: Shot): Omit<Shot, 'at'> => {
    if (shot.size !== 'any') {
      if (!(shot.size === was.size && shot.on === was.on)) return shot;
      // The same framing twice is no cut at all: go one step closer or further.
      return { ...shot, size: ({ close: 'medium', medium: 'close', full: 'medium', wide: 'full' } as Record<string, string>)[shot.size ?? 'medium'] };
    }
    for (let n = 0; n < fill.length; n++) {
      const f = fill[turn++ % fill.length]!;
      if (f.size !== was.size) return f;
    }
    return fill[0]!;
  };
  const add = (at: number, shot: Omit<Shot, 'at'>) => {
    const was = out[out.length - 1]!;
    out.push({ at, ...differ(shot, was) });
  };
  for (const b of [...placed, { at: D, shot: { size: 'any' }, weight: 0 }]) {
    let last = out[out.length - 1]!.at;
    while (b.at - last > MAX_HOLD + 0.35) {
      const gap = b.at - last;
      last += gap > MAX_HOLD * 2 ? MAX_HOLD : gap / 2;
      add(last, { size: 'any' });
    }
    if (b.at < D) add(b.at, b.shot);
  }
  return out;
}

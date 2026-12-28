/**
 * The camera when nobody has planned one: cut on what happens. A hand touching something gets
 * a closer look, a strong feeling gets the face, walking gets room, and no picture stays the
 * same for longer than a couple of seconds.
 */
import type { Scene, Shot } from '../schema';
import { momentOf, paceOf, sorted } from './acting';
import { awayAt, find, hostOf, reachOf, type Stage } from './director';
import { BEAST_PACE } from './creatures';
import { PACE } from './poses';
import { SKILLS } from './skills';
import { jobOf } from './work';

const STRONG = new Set(['shock', 'cry', 'laugh', 'facepalm', 'scream', 'shout', 'yawn', 'whisper', 'pray', 'sigh', 'think', 'sleep']);
const FELT = new Set(['surprised', 'sad', 'angry', 'scared', 'love', 'excited', 'embarrassed', 'worried', 'tired', 'proud']);
const TOUCH = new Set(['pick-up', 'take', 'catch', 'peel', 'press', 'open', 'put-down', 'write', 'type', 'stir', 'chop', 'knock', 'read', 'peer', 'scroll', 'drink', 'eat', 'lift']);
const WHOLE = new Set(['dance', 'jump', 'celebrate', 'cheer', 'trip', 'fall', 'collapse', 'throw', 'push', 'pull', 'give', 'handshake', 'high-five', 'hug', 'bow', 'hide', 'kneel', 'float', 'march', 'sneak', 'stretch']);
const GESTURE = new Set(['thumbs-up', 'wave', 'shrug', 'clap', 'salute', 'flex', 'point-up', 'raise-hand', 'snap', 'point-self', 'hands-on-hips', 'crossed-arms', 'check-watch', 'pray', 'scratch-head']);
// The same for animals: what is worth a look at the face, and what needs the whole body.
const BEAST_FACE = new Set(['speak', 'talk', 'howl', 'roar', 'hiss', 'shock', 'stare', 'tilt', 'beg', 'shake-head', 'nod', 'lick', 'sleep', 'sniff', 'look']);
const BEAST_WHOLE = new Set(['jump', 'pounce', 'hop', 'dance', 'cheer', 'roll', 'stretch', 'shake', 'scratch', 'cower', 'fly', 'swim', 'wag', 'wave']);
const BEAST_TOUCH = new Set(['paw', 'push', 'eat', 'drink', 'peck']);
// The skills say themselves what they need to be seen.
for (const [name, q] of Object.entries(SKILLS)) (q.shot === 'whole' ? WHOLE : q.shot === 'touch' ? TOUCH : q.shot === 'gesture' ? GESTURE : q.shot === 'strong' ? STRONG : new Set<string>()).add(name);
const PACES = new Set(Object.keys(PACE));
/** What they are on goes with them, and the camera already has it. */
const PATHS = new Set(['push', 'pull', 'climb', 'throw', 'dance', 'jump']);
const MAX_HOLD = 2.3;
const MIN_HOLD = 0.75;
/** How long the very first picture of a reel may hold. */
const OPENING_HOLD = 1.6;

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
  // Shots of hands at work.
  const hands = new WeakSet<object>();
  const people = stage.actors.length > 1;
  const crowd = stage.actors.length + stage.animals.length > 1;
  // Something that flies past or falls is one of the performers.
  const stirs = stage.objects.some((o) => o.segs.some((s) => s.steady) || (o.layer.moves ?? []).some((m) => ['fall', 'fly', 'drive', 'slide', 'roll', 'appear', 'grow'].includes(m.do)));
  const everyone = stage.animals.length || stirs ? 'all' : 'both';
  // Whole bodies of two: both of them, or the other one is half an arm at the edge.
  const pair = stage.actors.length + stage.animals.length === 2;
  if (!stage.actors.length && !stage.animals.length) {
    // Nobody here: a look round the place, or at the thing that matters.
    const star = stage.objects.find((o) => o.thing.w * o.k < 700)?.id ?? 'place';
    const out: Shot[] = [{ at: 0, size: stage.objects.length ? 'full' : 'wide', on: star, move: 'push' }];
    for (let t = scene.opening ? OPENING_HOLD - 0.4 : MAX_HOLD, i = 0; t < D - MIN_HOLD; t += MAX_HOLD - 0.3, i++) out.push({ at: t, size: ['medium', 'wide', 'close'][i % 3], on: star, move: i % 2 ? 'drift' : 'push' });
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
      // Laughing together is one picture with both of them in it.
      const mates = act.action === 'idle' ? [] : stage.actors.filter((q) => q !== a && sorted(q.layer).some((b) => b.action === act.action && Math.abs(b.at - act.at) < 0.2));
      if (mates.length && !PACES.has(act.action)) {
        if (who < stage.actors.indexOf(mates[0]!)) beats.push({ at: Math.max(0, at - 0.05), shot: { size: 'medium', on: 'both', move: 'push' }, weight: 4.5 });
        return;
      }
      if (paceOf(a.layer, act.action)) {
        const m = momentOf(a.layer, Math.max(act.at, end - 0.02), D);
        const from = momentOf(a.layer, act.at, D);
        const x = (t: number) => a.layer.x + a.layer.w / 2 + momentOf(a.layer, t, D).moved;
        if ((x(act.at) < 0 || x(act.at) > 1080) && x(end - 0.02) > 60 && x(end - 0.02) < 1020) {
          // Somebody turns up: the picture is of them the moment they are in it, with whoever they walk in on.
          let t = act.at;
          while (t < end && (x(t) < 40 || x(t) > 1040)) t += 0.05;
          beats.push({ at: Math.max(0, Math.min(t + wait - 0.1, D - 0.75)), shot: { size: 'full', on: crowd ? 'all' : a.id, move: 'drift' }, weight: 5.6 });
          return;
        }
        if (Math.abs(m.moved - from.moved) > 150) beats.push({ at, shot: { size: 'full', on: a.id, move: 'follow' }, weight: 2 + bias });
        return;
      }
      if (TOUCH.has(act.action)) {
        const on = act.target && stage.objects.some((o) => o.id === reach?.id) ? reach!.id! : a.id;
        const small = stage.objects.find((o) => o.id === on);
        // First the reach with the whole upper body, then what the hand is on.
        const shot: Omit<Shot, 'at'> = { size: ['drink', 'eat'].includes(act.action) ? 'close' : 'medium', on: a.id, move: 'push' };
        if (shot.size === 'medium') hands.add(shot);
        beats.push({ at: Math.max(0, at - 0.12), shot, weight: 5 + bias });
        const touch = reach && reach.mode !== 'look' ? reach.touch : at + (act.action === 'peer' ? 0.55 : 0.4);
        if (small && small.thing.w * small.k < 420 && end - touch > 1.1 && ['peel', 'press', 'open', 'pick-up', 'take', 'write', 'type', 'read', 'peer', 'scroll'].includes(act.action)) beats.push({ at: touch + (act.action === 'peel' ? -0.05 : 0.25), shot: { size: 'close', on, move: 'drift' }, weight: 4 + bias });
        return;
      }
      // A hand on somebody: both of them, close enough to see the hand.
      const close = ['pet', 'give', 'kiss', 'cuddle', 'whisper', 'punch', 'kick', 'comb-hair', 'press', 'reach'].includes(act.action) && act.target && stage.actors.some((q) => q !== a && q.id === act.target);
      if (close) {
        beats.push({ at: Math.max(0, at - 0.05), shot: { size: act.action === 'kick' || act.action === 'punch' ? 'full' : 'medium', on: stage.actors.length === 2 ? 'both' : a.id, move: 'push' }, weight: 5 });
        return;
      }
      const helps = act.action === 'hold-out' && act.target && stage.actors.some((q) => q !== a && q.id === act.target);
      if (WHOLE.has(act.action) || helps) {
        const hit = act.target ? find(stage, act.target, who).obj : undefined;
        const near = hit && hit.being === undefined && !PATHS.has(act.action) && hit.thing.w * hit.k < 620 && hit.segs[hit.segs.length - 1]!.kind !== 'held' ? `${a.id}+${hit.id}` : undefined;
        beats.push({ at: Math.max(0, at - 0.1), shot: { size: 'full', on: near && !pair ? near : pair ? everyone : people && ['hold-out', 'give', 'handshake', 'high-five', 'hug'].includes(act.action) ? 'both' : a.id, move: ['dance', 'jump', 'celebrate', 'cheer'].includes(act.action) ? 'handheld' : 'drift' }, weight: 4 + bias });
        return;
      }
      if (GESTURE.has(act.action)) {
        // Said with the hands: they have to be in the picture.
        beats.push({ at, shot: { size: 'medium', on: stage.animals.length ? everyone : a.id, move: 'push' }, weight: (stage.animals.length ? 3 : 4) + bias });
        return;
      }
      if (STRONG.has(act.action) || (act.expression && FELT.has(act.expression) && act.expression !== list[i - 1]?.expression)) {
        beats.push({ at, shot: { size: 'close', on: a.id, move: 'push', enter: act.action === 'shock' || act.expression === 'surprised' ? 'snap' : 'cut' }, weight: 4 + bias });
        return;
      }
      // A conversation opens on both of them, then goes to whoever is speaking.
      if (people && act.action === 'talk') beats.push({ at: Math.max(at, 0.95), shot: { size: i % 2 ? 'close' : 'medium', on: a.id, move: 'drift' }, weight: (at < 0.95 ? 2.6 : 3) + bias });
      // Back to whoever is speaking, whatever the picture has been looking at.
      else if (act.action === 'talk' && at > 0.35) beats.push({ at, shot: { size: 'medium', on: a.id, move: 'push' }, weight: 3.5 + bias });
      else if (act.action === 'point' && reach?.id) beats.push({ at: Math.max(at + 0.35, 0.95), shot: { size: 'medium', on: reach.id, move: 'push' }, weight: 3 + bias });
    });
  });
  stage.animals.forEach((a, n) => {
    // With people about they share the picture; alone, the animal is the star.
    const bias = n === 0 && !stage.actors.length ? 0 : -0.5;
    if (a.layer.comes) beats.push({ at: a.layer.comes + 0.22, shot: { size: 'medium', on: a.id, move: 'drift' }, weight: 5.5 });
    a.acts.forEach((act, i) => {
      const at = Math.max(0, act.at);
      const felt = act.expression !== undefined && FELT.has(act.expression) && act.expression !== a.acts[i - 1]?.expression;
      if (BEAST_PACE[act.action] || BEAST_WHOLE.has(act.action)) {
        if (at > 0.05 || act.target || act.to !== undefined) beats.push({ at: Math.max(0, at - 0.1), shot: { size: 'full', on: pair ? everyone : a.id, move: BEAST_PACE[act.action] ? 'follow' : 'drift' }, weight: (act.target ? 5.5 : 4.5) + bias });
      } else if (act.action === 'take' && stage.actors.length && stage.objects.some((o) => o.id === find(stage, act.target).obj?.id && o.segs.some((s) => s.kind === 'held' && s.by !== undefined && s.t < at))) {
        // Out of somebody's hand: whose it was is half of the joke.
        beats.push({ at: Math.max(0, at - 0.1), shot: { size: 'medium', on: 'all', move: 'drift' }, weight: 6.5 });
      } else if (BEAST_TOUCH.has(act.action) || (act.target && stage.objects.some((o) => o.id === act.target))) beats.push({ at: Math.max(0, at - 0.1), shot: { size: 'medium', on: a.id, move: 'push' }, weight: 5 + bias });
      else if (BEAST_FACE.has(act.action) || felt) beats.push({ at, shot: { size: 'close', on: a.id, move: 'push', enter: act.action === 'shock' || act.expression === 'surprised' ? 'snap' : 'cut' }, weight: 4 + bias });
    });
  });
  stage.objects.forEach((o) => (o.layer.moves ?? []).forEach((m) => {
    // Somebody new turns up: they and whatever they turn up on.
    if (['land', 'arrive'].includes(m.do)) beats.push({ at: Math.max(0, m.at - 0.12), shot: { size: 'full', on: stage.actors[hostOf(o, m.at + 0.02) ?? -1]?.id ?? (stage.actors.length ? everyone : o.id), move: 'drift' }, weight: 5 });
    // Switched on or off straight away by somebody: who did it first, then the screen.
    const early = stage.actors.length > 0 && ['on', 'off'].includes(m.do) && m.at < 0.95;
    // Out of somebody's hand: they are half of the picture.
    const lost = o.segs.some((s) => s.kind === 'held' && s.t < m.at);
    if (lost && ['fall', 'fly', 'roll'].includes(m.do)) beats.push({ at: Math.max(0, m.at - 0.15), shot: { size: 'full', on: 'all', move: 'drift' }, weight: 6.5 });
    else if (['fall', 'fly', 'drive', 'slide', 'roll', 'open', 'on', 'off', 'appear'].includes(m.do)) beats.push({ at: early ? 0.95 : Math.max(0, m.at - 0.15), shot: { size: m.do === 'drive' ? 'wide' : o.thing.w * o.k < 420 && ['open', 'on', 'off', 'appear', 'shake'].includes(m.do) ? 'medium' : 'full', on: o.id, move: 'drift' }, weight: 3 });
  }));
  // Pushed off, dropped, knocked over: follow it down and look at what is left.
  stage.objects.forEach((o) => o.segs.forEach((s) => {
    if (s.kind !== 'fall' || s.enters || s.t < 0.3 || s.to[1] - s.from[1] < 170) return;
    // Out of somebody's hand: the picture is of them losing it.
    const had = o.segs.filter((q) => q.kind === 'held' && q.by !== undefined && q.t < s.t).pop();
    const whose = had && !o.segs.some((q) => q.t > had.t && q.t < s.t) ? stage.actors[had.by!] : undefined;
    beats.push({ at: s.t + 0.05, shot: { size: 'full', on: whose ? `${whose.id}+${o.id}` : o.id, move: 'drift' }, weight: 6 });
  }));

  const lead = (stage.actors[0] ?? stage.animals[0])!.id;
  const second = (stage.actors[1] ?? stage.animals[stage.actors.length ? 0 : 1])?.id ?? lead;
  // How it opens: the subject big enough to read at a glance, or the whole place first.
  const first = beats.filter((b) => b.at < 0.35).sort((a, b) => b.weight - a.weight);
  // Two of them busy at once: the first picture holds both, or half of it is missed.
  const early = (crowd || stirs) && new Set(first.map((b) => b.shot.on)).size > 1 ? { at: 0, weight: 9, shot: { size: 'full', on: everyone, move: 'push' } } : first[0];
  const opening: Array<Omit<Shot, 'at'>> = crowd ? [{ size: 'full', on: everyone, move: 'push' }, { size: 'medium', on: everyone, move: 'drift' }] : [{ size: 'medium', on: lead, move: 'push' }, { size: 'full', on: lead, move: 'push' }, { size: 'wide', on: lead, move: 'push' }, { size: 'full', on: lead, move: 'drift' }];
  // A reel never starts on a small figure in a big room.
  const start = scene.opening ? opening.filter((o) => o.size === 'medium') : opening;
  const out: Shot[] = [{ at: 0, ...(early?.shot ?? (scene.camera === 'close-up' ? { size: 'close', on: lead, move: 'push' } : start[seed % start.length]!)) }];
  if (out[0]!.enter) delete out[0]!.enter;
  // Lying on the grass or under the car: that has to be seen before their face is.
  if (stage.actors[0]?.layer.perch?.ground && ['close', 'medium'].includes(out[0]!.size ?? 'medium')) Object.assign(out[0]!, { size: 'full', on: crowd ? everyone : lead });
  // Strongest beats first; anything too near a shot already there gives way.
  const placed: Array<Beat> = [];
  for (const b of beats.filter((q) => q !== early).sort((a, c) => c.weight - a.weight || a.at - c.at)) {
    if (b.at < 0.35 || b.at > D - 0.6 || (b.at < MIN_HOLD && b.weight < 4)) continue;
    // Something important a moment too soon after another cut waits for it, not for ever.
    const before = placed.filter((q) => q.at <= b.at && b.at - q.at < MIN_HOLD).sort((q, r) => r.at - q.at)[0];
    const at = before && b.weight >= 4 ? before.at + MIN_HOLD : Math.max(b.at, MIN_HOLD);
    if (at - b.at > 0.5 || at > D - 0.5 || placed.some((q) => Math.abs(q.at - at) < MIN_HOLD - 1e-6)) continue;
    placed.push({ ...b, at });
  }
  // Words change with the scene's own cuts, so the picture may as well.
  for (const at of scene.cuts ?? []) if (at > MIN_HOLD && at < D - 0.6 && !placed.some((q) => Math.abs(q.at - at) < 1)) placed.push({ at, shot: { size: 'any' }, weight: 1 });
  placed.sort((a, b) => a.at - b.at);
  const fill: Array<Omit<Shot, 'at'>> = crowd
    ? [{ size: 'medium', on: everyone, move: 'drift' }, { size: 'close', on: second, move: 'push' }, { size: 'full', on: everyone, move: 'pull' }, { size: 'close', on: lead, move: 'push' }]
    : [{ size: 'close', on: lead, move: 'push' }, { size: 'full', on: lead, move: 'pull' }, { size: 'medium', on: lead, move: 'drift' }, { size: 'wide', on: lead, move: 'push' }];
  let turn = seed % fill.length;
  const differ = (shot: Omit<Shot, 'at'>, was: Shot): Omit<Shot, 'at'> => {
    if (shot.size !== 'any') {
      if (!(shot.size === was.size && shot.on === was.on)) return shot;
      // The same framing twice is no cut at all: go one step closer or further.
      if (hands.has(shot)) return { ...shot, size: 'full' }; // never so close that the hands are out of it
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
    if (scene.opening && out.length === 1 && b.at > OPENING_HOLD + 0.2 && D > OPENING_HOLD + 0.6) {
      last = OPENING_HOLD;
      add(last, { size: 'any' });
      // Too close behind it to be a cut of its own.
      if (b.at < D && b.at - last < MIN_HOLD) {
        out.pop();
        last = 0;
        add(OPENING_HOLD, b.shot);
        continue;
      }
    }
    while (b.at - last > MAX_HOLD + 0.35) {
      const gap = b.at - last;
      last += gap > MAX_HOLD * 2 ? MAX_HOLD : gap / 2;
      add(last, { size: 'any' });
    }
    if (b.at < D) add(b.at, b.shot);
  }
  // A fall is over in half a second: whatever shot it happens in has to show it.
  stage.objects.forEach((o) => o.segs.forEach((s) => {
    if (s.kind !== 'fall' || s.enters || s.to[1] - s.from[1] < 170) return;
    const during = out.filter((q, i) => q.at < s.t + 0.45 && (out[i + 1]?.at ?? D) > s.t + 0.1);
    for (const q of during) if (!q.on?.split('+').includes(o.id) && q.size !== 'wide') Object.assign(q, { size: 'full', on: 'all' });
  }));
  // Sprayed, combed, watered: whoever is doing it to them belongs in the picture too.
  out.forEach((q, i) => {
    if (q.enter === 'snap' || !['close', 'medium'].includes(q.size ?? 'medium')) return;
    const until = out[i + 1]?.at ?? D;
    const by = stage.actors.find((a, who) => a.id !== q.on && sorted(a.layer).some((act) => {
      const job = jobOf(stage, who, act);
      if (!job || SKILLS[act.action]?.shot !== 'touch' || act.at > q.at + 0.3 || job.until < Math.min(until, q.at + 0.8)) return false;
      return (job.target?.id ?? stage.actors[job.who ?? -1]?.id ?? stage.animals[job.animal ?? -1]?.id) === q.on;
    }));
    if (by) Object.assign(q, { size: 'medium', on: `${by.id}+${q.on}` });
  });
  // Nobody acts out of sight for a whole scene.
  const seen = (id: string) => out.some((s) => s.on?.split('+').includes(id) || s.on === 'all' || (s.on === 'both' && !stage.animals.some((a) => a.id === id)) || s.size === 'wide');
  if (crowd && [...stage.actors, ...stage.animals].some((a) => !seen(a.id))) {
    const roomy = out.find((s) => s.size === 'medium' || s.size === 'full') ?? out[0]!;
    Object.assign(roomy, { size: 'full', on: everyone });
  }
  return out;
}

/** Nobody films the spot where somebody used to be: once they have gone, look at who is left. */
export function stayWith(stage: Stage, shots: Shot[]): Shot[] {
  const everybody = [...stage.actors, ...stage.animals].map((a) => a.id);
  const out: Shot[] = [];
  shots.forEach((shot, i) => {
    const end = shots[i + 1]?.at ?? stage.seconds;
    const on = !shot.on || shot.on === 'lead' ? everybody[0] : shot.on;
    if (!on || !everybody.includes(on) || !awayAt(stage, on, end - 0.05)) return void out.push(shot);
    let gone = end - 0.05;
    while (gone > shot.at && awayAt(stage, on, gone - 0.1)) gone -= 0.1;
    const left = everybody.filter((id) => !awayAt(stage, id, (Math.max(gone, shot.at) + end) / 2));
    const rest: Shot = left.length === 1 ? { at: shot.at, size: 'medium', on: left[0], move: 'push' } : { at: shot.at, size: left.length ? 'full' : 'wide', on: left.length ? (stage.animals.length ? 'all' : 'both') : 'place', move: 'push' };
    if (gone <= shot.at + 0.3) return void out.push({ ...rest, ...(shot.enter ? { enter: shot.enter } : {}) });
    out.push(shot);
    if (end - gone > 0.5) out.push({ ...rest, at: gone });
  });
  return out;
}

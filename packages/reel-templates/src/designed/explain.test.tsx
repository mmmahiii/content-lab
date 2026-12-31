import React from 'react';
import { cased } from './Captions';
import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import { accentOn, counting, ExplainView, layout, level, outOf, partAt, roomFor, rows, shapeOfItem, toScale, type Box } from './Explain';
import type { CharacterLayer, ExplainLayer } from './schema';

const HOWS = ['one', 'side-by-side', 'leads-to', 'inside', 'parts', 'steps', 'bars', 'many'];
const apart = (a: Box, b: Box) => a.x + a.w <= b.x + 1 || b.x + b.w <= a.x + 1 || a.y + a.h <= b.y + 1 || b.y + b.h <= a.y + 1;

describe('pictures for a narrator', () => {
  it.each(HOWS)('keeps everything in its room: %s', (how) => {
    for (const titled of [true, false]) for (const shapes of [[], [2.4, 2.2, 2, 2, 2], [0.4, 0.5, 0.4, 0.5, 0.4]]) for (let n = 1; n <= 5; n++) {
      const r = roomFor(titled);
      const boxes = layout(how, n, r, shapes.slice(0, n));
      expect(boxes).toHaveLength(n);
      for (const b of boxes) {
        expect(b.w).toBeGreaterThan(80);
        expect(b.h).toBeGreaterThan(80);
        expect(b.x).toBeGreaterThanOrEqual(r.x - 1);
        expect(b.x + b.w).toBeLessThanOrEqual(r.x + r.w + 1);
        expect(b.y).toBeGreaterThanOrEqual(r.y - 1);
        expect(b.y + b.h).toBeLessThanOrEqual(r.y + r.h + 1);
      }
      // A lens and the names of parts lie over the picture on purpose.
      if (!['inside', 'parts'].includes(how)) boxes.forEach((a, i) => boxes.slice(i + 1).forEach((b) => expect(apart(a, b)).toBe(true)));
    }
  });

  it('puts wide things above each other and tall ones next to each other', () => {
    const r = roomFor(false);
    const [a, b] = layout('side-by-side', 2, r, [2.2, 2.2]);
    expect(b!.y).toBeGreaterThan(a!.y);
    const [c, d] = layout('side-by-side', 2, r, [0.4, 0.4]);
    expect(d!.x).toBeGreaterThan(c!.x);
  });

  it('draws a queue of six longer than a queue of two, with people of one size', () => {
    const r = roomFor(false);
    const queue = (row: number) => ({ is: 'person', at: 0, who: {}, row }) as const;
    const [short, long] = rows(r, [shapeOfItem(queue(2)), shapeOfItem(queue(6))], 112);
    expect(short!.tall).toBe(long!.tall);
    expect(long!.w).toBeGreaterThan(short!.w * 2);
    expect(long!.x + long!.w).toBeLessThanOrEqual(r.x + r.w + 1);
    expect(apart(short!, long!)).toBe(true);
  });

  it('draws a broad hero as tall as the slim one next to them', () => {
    const [thor, loki] = level(roomFor(true), [0.78, 0.5], 0);
    expect(thor!.tall).toBe(loki!.tall);
    expect(thor!.y).toBe(loki!.y);
  });

  it('names what is high up above the picture and what is low below it', () => {
    const [, spine, ribs, feet, head] = layout('parts', 5, roomFor(false), [], [undefined, 0.5, 0.28, 0.93, 0.06]);
    expect(Math.max(ribs!.y, head!.y)).toBeLessThan(Math.min(spine!.y, feet!.y));
    expect(ribs!.x).not.toBe(head!.x);
  });

  it('keeps the true share when there are too many to draw', () => {
    expect(outOf(10, 3)).toEqual([10, 3]);
    for (const [all, some] of [[100, 50], [100, 10], [60, 45], [100, 0]] as const) {
      const [n, k] = outOf(all, some);
      expect(n).toBeLessThanOrEqual(40);
      expect(k / n).toBeCloseTo(some / all, 5);
    }
    expect(outOf(1000, 1)[1]).toBe(1);
  });

  it('counts amounts up and leaves years alone', () => {
    expect(counting('£2.92', 0.5)).toBe('£1.46');
    expect(counting('6,000 years', 0.5)).toBe('3,000 years');
    expect(counting('1993', 0.5)).toBe('1993');
    expect(counting('3 out of 10', 0.5)).toBe('3 out of 10');
    expect(counting('80%', 1)).toBe('80%');
  });

  it('never uses a colour that vanishes on the background', () => {
    expect(accentOn('#06d6a0', '#06d6a0', ['#ffd166', '#ffffff', '#1b1b2b', '#ef476f'])).not.toBe('#06d6a0');
    expect(accentOn('#ffffff', '#ef476f', ['#ffffff'])).toBe('#ef476f');
  });

  it.each(HOWS)('draws every way at any moment: %s', (how) => {
    const layer: ExplainLayer = {
      kind: 'explain',
      title: 'WHY?',
      opening: true,
      pictures: [
        {
          at: 0, how, tone: '#ffd166', items: [
            { is: 'thing', at: 0, thing: 'fridge', label: 'fridge', amount: 8, text: '8' },
            { is: 'animal', at: 0.4, species: 'cat', label: 'cat', amount: 3, text: '3' },
            { is: 'person', at: 0.8, who: { actions: [{ at: 0, action: 'idle' }] } as never, holds: { is: 'thing', at: 0, thing: 'mug' }, amount: 1, text: '1' },
            { is: 'number', at: 1, text: '6,000 years' },
          ],
        },
        { at: 2, how: 'one', tone: '#ffd166', same: true, items: [{ is: 'words', at: 2, text: 'no water' }] },
      ],
    };
    for (const t of [0, 0.5, 1.2, 2.1, 3]) {
      const out = renderToStaticMarkup(<ExplainView layer={layer} t={t} drawnAt={t} seconds={3} palette={['#ffd166', '#ffffff', '#1b1b2b', '#ef476f']} index={0} />);
      expect(out).not.toMatch(/NaN|undefined|Infinity/);
    }
  });
});

describe('sizes', () => {
  it('draws the small one small and keeps everybody in the room', () => {
    const r = roomFor(true);
    const [a, b] = toScale(r, [0.4, 0.6], [0.55, 1], 0);
    expect(a!.tall).toBeLessThan(b!.tall * 0.7);
    for (const x of [a!, b!]) {
      expect(x.x).toBeGreaterThanOrEqual(r.x - 1);
      expect(x.x + x.w).toBeLessThanOrEqual(r.x + r.w + 1);
    }
  });
});

describe('what somebody is doing', () => {
  const layerOf = (action: string, more: object = {}): ExplainLayer =>
    ({ kind: 'explain', pictures: [{ at: 0, how: 'one', items: [{ is: 'person', at: 0, who: { id: 'sam', outfit: 'tee', actions: [{ at: 0, action }] }, ...more }] }] }) as unknown as ExplainLayer;
  const drawn = (layer: ExplainLayer, t: number) => renderToStaticMarkup(<ExplainView layer={layer} t={t} drawnAt={t} seconds={3} palette={['#ffd166', '#ffffff', '#1b1b2b', '#ef476f']} index={0} />);

  it('never takes them out of the picture', () => {
    const left = (action: string, t: number) => Number(/position:absolute;left:(-?[\d.]+)px;top:[^>]*width:(?!1080px)[\d.]+px;height:[\d.]+px[^>]*><svg/.exec(drawn(layerOf(action), t))![1]);
    for (const t of [0.5, 1.5, 2.8]) expect(left('run', t)).toBeCloseTo(left('idle', t), 0);
    // And they are still running.
    expect(drawn(layerOf('run'), 2.6)).not.toBe(drawn(layerOf('run'), 2.7));
  });

  it('keeps the face in its frame', () => {
    for (const action of ['run', 'push', 'jump', 'sigh', 'sit', 'sleep']) {
      for (const t of [0.4, 1.3, 2.5]) {
        const layer = { kind: 'character', id: 'sam', x: 0, y: 0, w: 420, h: 820, facing: 'right', actions: [{ at: 0, action, still: action === 'run' || undefined }] } as unknown as CharacterLayer;
        const [x, y] = partAt(layer, undefined, t, 3, 0, 'head');
        const out = /position:absolute;left:(-?[\d.]+)px;top:(-?[\d.]+)px"><div style="position:absolute;left:0(?:px)?;top:0(?:px)?;width:([\d.]+)px/.exec(drawn(layerOf(action, { close: true }), t))!;
        const k = Number(out[3]) / 420;
        const d = Number(/border-radius:50%/.test(drawn(layerOf(action, { close: true }), t)) && /width:([\d.]+)px;height:\1px;border-radius:50%/.exec(drawn(layerOf(action, { close: true }), t))![1]);
        expect(Math.abs((Number(out[1]) + x * k) / d - 0.5)).toBeLessThan(0.12);
        expect(Math.abs((Number(out[2]) + y * k) / d - 0.47)).toBeLessThan(0.2);
      }
    }
  });

  it('ties one to the other', () => {
    const who = (id: string, action: string) => ({ is: 'person', at: 0, who: { id, actions: [{ at: 0, action }] } });
    const layer = { kind: 'explain', pictures: [{ at: 0, how: 'together', items: [who('a', 'pull'), who('b', 'float')], line: { at: 0, from: 0, to: 1, on: 'feet', what: 'web' } }] } as unknown as ExplainLayer;
    expect(drawn(layer, 1.5).split('<ellipse').length).toBeGreaterThan(drawn({ ...layer, pictures: [{ ...layer.pictures[0]!, line: undefined }] }, 1.5).split('<ellipse').length + 5);
  });

  it('sees a thing from nearer by when it is asked to', () => {
    const layer = (zoom?: number) => ({ kind: 'explain', pictures: [{ at: 0, how: 'one', zoom, items: [{ is: 'thing', thing: 'kettle', name: 'kettle', at: 0 }] }] }) as unknown as ExplainLayer;
    const scales = (l: ExplainLayer) => [...drawn(l, 1.5).matchAll(/scale\(([\d.]+)\)/g)].map((m) => Number(m[1]));
    const whole = scales(layer());
    expect(scales(layer(1.15)).some((k, i) => Math.abs(k - whole[i]! - 0.15) < 0.01)).toBe(true);
  });

  it('draws one with their hands on the other', () => {
    const who = (id: string, size: number) => ({ is: 'person', at: 0, size, who: { id, actions: [{ at: 0, action: 'idle' }] } });
    const layer = { kind: 'explain', pictures: [{ at: 0, how: 'together', items: [who('a', 1), who('b', 0.6)], contact: { at: 0.4, from: 0, to: 1, what: 'slam' } }] } as unknown as ExplainLayer;
    // Before it starts they stand there; then the one goes round in the other's hand.
    const seen = [0.3, 0.9, 1.4].map((t) => drawn(layer, t));
    expect(new Set(seen).size).toBe(3);
    for (const s of seen) expect(s).not.toMatch(/NaN|undefined/);
  });
});

describe('captions', () => {
  it('are small letters, but not for a name that is written with a capital', () => {
    const said = 'The hadith says “Allah thanked him.” I think Allah’s mercy'.split(' ').map((w) => cased(w, 'lower'));
    expect(said.join(' ')).toBe('the hadith says “Allah thanked him.” I think Allah’s mercy');
    expect(cased('Allah', 'upper')).toBe('ALLAH');
    expect(cased('Dog', undefined)).toBe('Dog');
  });
});

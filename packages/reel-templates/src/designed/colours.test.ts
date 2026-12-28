import { describe, expect, it } from 'vitest';
import { drawnStyle, labOf, parse, recolour, treatment } from './colours';
import type { VisualStyle } from './schema';

const CHALK = ['#23302b', '#33463e', '#f3efe4', '#f2c14e', '#e98a6d', '#8fc1b5'];
const DOODLE = ['#fdfbf4', '#17151c', '#e8452c', '#cfc8b8', '#8b8578', '#ffffff'];
const PRINT = ['#f6efe0', '#ff5a5f', '#1b2a6b', '#ffb400', '#7fb7be', '#ffffff'];
const SKINS = ['#f6d3b8', '#f1c27d', '#e0ac69', '#c68642', '#8d5524', '#5c3a21'];

const of = (colours: VisualStyle['colours'], palette: string[], ink?: string) => treatment(drawnStyle({ colours, palette, ink }))!;
const lab = (hex: string) => {
  const [r, g, b] = parse(hex)!;
  return labOf(r, g, b);
};
const apart = (a: string, b: string) => Math.abs(lab(a)[0] - lab(b)[0]);

describe('how a style uses colour', () => {
  it('leaves things their own colours unless asked', () => {
    expect(treatment({ palette: PRINT })).toBeUndefined();
    expect(treatment({ colours: 'natural', palette: PRINT })).toBeUndefined();
    expect(treatment({ colours: 'mono', palette: ['#ffffff'] })).toBeUndefined();
  });

  it.each([['chalk', CHALK, '#f3efe4'], ['ink', DOODLE, '#17151c'], ['an ink too close to the paper', CHALK, '#2b3a34']])('keeps outlines apart from what they go round: %s', (_, palette, ink) => {
    const t = of('lines', palette, ink);
    for (const skin of SKINS) expect(apart(t('#1b1b1b', 'stroke', 'piece'), t(skin, 'fill', 'piece'))).toBeGreaterThan(0.4);
  });

  it.each(['lines', 'mono'] as const)('never gives a face the accent: %s', (mode) => {
    for (const [palette, accent] of [[CHALK, '#f2c14e'], [DOODLE, '#e8452c'], [['#ffffff', '#111111', '#ff8a00', '#999999'], '#ff8a00']] as const) {
      const t = of(mode, [...palette]);
      const [, a, b] = lab(accent);
      for (const skin of SKINS) {
        const [, x, y] = lab(t(skin, 'fill', 'piece'));
        expect(Math.hypot(x - a, y - b)).toBeGreaterThan(0.06);
      }
    }
  });

  it('lets one strong colour stand out', () => {
    const [, a, b] = lab(of('mono', DOODLE)('#e23b2e', 'fill', 'piece'));
    expect(Math.hypot(a, b)).toBeGreaterThan(0.15);
    expect(lab(of('mono', DOODLE)('#2f7bd8', 'fill', 'piece'))[2]).toBeGreaterThan(-0.05);
  });

  it('prints skin warm when the palette has warm and cold colours', () => {
    for (const skin of SKINS) expect(lab(of('limited', PRINT)(skin, 'fill', 'piece'))[2]).toBeGreaterThan(0);
  });

  it('never prints a face in a strong pot', () => {
    const t = of('limited', ['#f3ecdb', '#2456a6', '#1d1b2e', '#ff5d48', '#f5b82e', '#5aa58b']);
    for (const skin of [...SKINS, '#8d5a3d', '#a9714f']) {
      const [own, given] = [lab(skin), lab(t(skin, 'fill', 'piece'))];
      expect(Math.hypot(own[0] - given[0], own[1] - given[1], own[2] - given[2])).toBeLessThan(0.03);
    }
  });

  it('leaves a grey stone wall grey', () => {
    const [, a, b] = lab(of('limited', PRINT)('#8d8f94', 'fill', 'place'));
    expect(Math.hypot(a, b)).toBeLessThan(0.05);
  });
  it('treats a mark once, and again only when the drawing gives it a new colour', () => {
    const marks: Record<string, string> = { fill: '#e23b2e' };
    const el = { tagName: 'path', getAttribute: (k: string) => marks[k] ?? null, setAttribute: (k: string, v: string) => void (marks[k] = v), hasAttribute: () => false };
    const root = { querySelectorAll: () => [el] } as unknown as Element;
    const t = of('limited', PRINT);
    recolour(root, t, 'piece');
    const once = marks.fill!;
    recolour(root, t, 'piece');
    expect(marks.fill).toBe(once);
    marks.fill = '#1b2a6b';
    recolour(root, t, 'piece');
    expect(marks.fill).toBe(t('#1b2a6b', 'fill', 'piece'));
  });
});

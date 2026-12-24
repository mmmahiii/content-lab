/** Plants with something on them: a tomato plant has tomatoes, an apple tree has apples. */
import React from 'react';
import { FURNITURE } from './Furniture';
import { oval, up, type Kit, type Thing } from './kit';

type Spot = [number, number];
const TREE: Spot[] = [[-130, -560], [-60, -640], [20, -700], [90, -620], [150, -540], [40, -540], [-40, -480], [100, -430], [-120, -420], [-10, -400]];
const BUSH: Spot[] = [[-110, -60], [-60, -92], [-10, -120], [40, -84], [96, -78], [-30, -48], [66, -36], [-124, -26]];
const VINE: Spot[] = [[-62, -470], [48, -430], [-40, -360], [70, -320], [-74, -270], [30, -230], [6, -400]];

const fruit = (k: Kit, at: Spot[], color: string, r: number, long = 1): React.ReactNode => at.map(([x, y], i) => (
  <React.Fragment key={i}>
    {k.e(x, y, r, r * long, k.c(0, color), 0.7)}
    {k.hi(oval(x - r * 0.35, y - r * long * 0.35, r * 0.22, r * 0.3), 0.6)}
  </React.Fragment>
));
const on = (base: string, at: Spot[], color: string, r: number, long = 1): Thing => {
  const under = FURNITURE[base]!;
  // The fruit takes the colour asked for, and the leaves stay green.
  return { ...under, draw: (k) => <>{under.draw(k.uncoloured())}{fruit(k, at, color, r, long)}</> };
};
/** Tied to a cane in a pot. */
const vine = (color: string, r: number, long = 1): Thing => ({
  w: 240, h: 560,
  draw: (k) => {
    const g = '#4fa65a';
    const leaf = (x: number, y: number, a: number, s: number, i: number) => <g key={i} transform={`translate(${x} ${y}) rotate(${a}) scale(${s})`}>{k.p('M0 0C-34 -14 -40 -52 -22 -66C-14 -84 14 -84 22 -66C40 -52 34 -14 0 0Z', i % 2 ? g : up(g, 0.16))}</g>;
    return (
      <>
        {k.s('M0 -120V-556', '#c79a62', 9)}
        {k.s('M0 -120C-30 -220 34 -300 -6 -390S14 -480 2 -520', '#3f8a4a', 11)}
        {([[0, -500, 0, 0.9], [-8, -440, -74, 1.05], [10, -470, 70, 1], [-4, -350, -96, 1.15], [6, -380, 88, 1.1], [4, -260, 84, 1.25], [-6, -240, -84, 1.25], [0, -190, -60, 1], [4, -180, 62, 1]] as Array<[number, number, number, number]>).map(([x, y, a, s], i) => leaf(x, y, a, s, i))}
        {fruit(k, VINE, color, r, long)}
        {k.p('M-74 -130H74L56 0H-56Z', '#e08a5b')}
        {k.box(-82, -146, 164, 34, 8, up('#e08a5b', 0.1))}
      </>
    );
  },
});

export const GROWING: Record<string, Thing> = {
  'tomato-plant': vine('#e8403a', 25),
  'chilli-plant': vine('#e5322d', 11, 2.4),
  'pepper-plant': vine('#ffb02e', 21, 1.25),
  'strawberry-plant': on('bush', BUSH, '#e8343f', 16, 1.2),
  'berry-bush': on('bush', BUSH, '#5a4fcf', 13),
  'rose-bush': on('bush', BUSH, '#ff5d7a', 21),
  'apple-tree': on('tree', TREE, '#e23b3b', 23),
  'orange-tree': on('tree', TREE, '#ff9a2e', 23),
  'lemon-tree': on('tree', TREE, '#ffd93b', 20, 1.25),
  'cherry-tree': on('tree', TREE, '#c81f3f', 15),
  'money-tree': on('tree', TREE, '#ffcf3b', 24),
};

/** A thing the library has not got: the art director's own drawing, handled like any other. */
import React from 'react';
import type { ObjectLayer } from '../schema';
import type { Thing } from './kit';

export function homemade(l: ObjectLayer): Thing {
  const w = l.w && l.w > 10 ? l.w : 200;
  const h = l.h && l.h > 10 ? l.h : 200;
  const inside = (l.markup ?? '').replace(/^\s*<svg[^>]*>/i, '').replace(/<\/svg>\s*$/i, '');
  const box = /viewBox=["']([^"']+)["']/i.exec(l.markup ?? '')?.[1] ?? `0 0 ${w} ${h}`;
  return {
    w,
    h,
    sits: l.place === 'wall' ? 'wall' : l.place === 'air' ? 'float' : 'stand',
    draw: () => <svg x={-w / 2} y={-h} width={w} height={h} viewBox={box} overflow="visible" dangerouslySetInnerHTML={{ __html: inside }} />,
  };
}

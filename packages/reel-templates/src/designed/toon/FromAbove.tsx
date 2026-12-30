/**
 * Flat things as they are shown to somebody: from above. On a shelf or a table they are drawn from the
 * side, and big and alone a chopping board was a stick (REEL_0073).
 */
import { nameOf } from './library';
import { oval, rr, type Thing } from './kit';

const FLAT: Record<string, Thing> = {
  'chopping-board': { w: 380, h: 250, draw: (k) => (
    <>
      {k.box(-190, -250, 380, 250, 34, k.c(0, '#d9a066'))}
      {k.f(rr(-172, -232, 344, 214, 24), '#e6b47c')}
      {k.s('M-150 -196H60M-120 -150H150M-150 -104H96M-60 -58H140', '#c98f55', 6, 0.8)}
      {k.p(oval(150, -205, 15, 15), '#8a5a32')}
    </>
  ) },
  plate: { w: 260, h: 260, draw: (k) => <>{k.p(oval(0, -130, 130, 130), k.c(0, '#fbfaf5'))}{k.p(oval(0, -130, 84, 84), '#eeece4', 0.6)}</> },
  keyboard: { w: 400, h: 150, draw: (k) => (
    <>
      {k.box(-200, -150, 400, 150, 18, k.c(0, '#d7dbe2'))}
      {[0, 1, 2].flatMap((row) => Array.from({ length: 10 }, (_, i) => <g key={`${row}${i}`}>{k.f(rr(-184 + i * 37, -136 + row * 34, 31, 28, 6), '#fbfbfd')}</g>))}
      {k.f(rr(-90, -36, 180, 26, 6), '#fbfbfd')}
    </>
  ) },
  doormat: { w: 380, h: 220, draw: (k) => <>{k.box(-190, -220, 380, 220, 12, k.c(0, '#b98a55'))}{k.s('M-160 -190H160V-30H-160Z', '#8a5f34', 9)}</> },
  'pizza-box': { w: 280, h: 280, draw: (k) => <>{k.box(-140, -280, 280, 280, 14, k.c(0, '#e9d3ac'))}{k.p(oval(0, -140, 92, 92), '#f2b84b')}{k.p(oval(-30, -165, 16, 16), '#d1432f', 0.6)}{k.p(oval(34, -150, 16, 16), '#d1432f', 0.6)}{k.p(oval(-4, -104, 16, 16), '#d1432f', 0.6)}</> },
};
FLAT.rug = FLAT.doormat!;

export const fromAbove = (name: string | undefined): Thing | undefined => FLAT[nameOf(name) ?? ''];

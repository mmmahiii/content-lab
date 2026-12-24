/**
 * Paper grain, print noise and fog, drawn once.
 *
 * As live filters, noise and wide blurs are worked out again for every part of every frame.
 * Here the browser draws each one once, from the same SVG, into a picture every frame reuses.
 */
const tiles = new Map<string, string>();
const drawing = new Map<string, Promise<void>>();

export interface Grain {
  svg: string;
  width: number;
  height: number;
}

/** The four grain tiles the texture flickers between. */
export const FILM_GRAIN: Grain[] = [1, 2, 3, 4].map((seed) => ({
  width: 240,
  height: 240,
  svg: `<svg xmlns='http://www.w3.org/2000/svg' width='240' height='240'><filter id='n'><feTurbulence type='fractalNoise' baseFrequency='0.9' numOctaves='2' seed='${seed}'/></filter><rect width='100%' height='100%' filter='url(#n)'/></svg>`,
}));

export const mediumGrain = (freq: string, seed: number): Grain => ({
  width: 360,
  height: 360,
  svg: `<svg xmlns='http://www.w3.org/2000/svg' width='360' height='360'><filter id='n'><feTurbulence type='fractalNoise' baseFrequency='${freq}' numOctaves='3' seed='${seed}' stitchTiles='stitch'/><feColorMatrix type='saturate' values='0'/></filter><rect width='100%' height='100%' filter='url(#n)'/></svg>`,
});

/** One bank of fog, and how far its blur reaches past its sides. A 30px blur holds no detail
 * finer than this, so it is drawn at a quarter of its size and stretched. */
export const FOG = { width: 2280, height: 500, reach: 90 };
export const fogBank = (color = 'rgba(255,255,255,0.35)'): Grain => {
  const width = FOG.width + 2 * FOG.reach;
  const height = FOG.height + 2 * FOG.reach;
  const [cx, cy] = [width / 2, height / 2];
  // CSS's farthest-corner ellipse: the box's half-size times the square root of two.
  const squash = FOG.height / FOG.width;
  return {
    width: width / 4,
    height: height / 4,
    svg: `<svg xmlns='http://www.w3.org/2000/svg' width='${width / 4}' height='${height / 4}' viewBox='0 0 ${width} ${height}'><radialGradient id='g' gradientUnits='userSpaceOnUse' cx='0' cy='0' r='${(FOG.width / 2) * Math.SQRT2}' gradientTransform='translate(${cx} ${cy}) scale(1 ${squash})'><stop offset='0' stop-color='${color}'/><stop offset='0.7' stop-color='${color}' stop-opacity='0'/></radialGradient><filter id='b' filterUnits='userSpaceOnUse' x='0' y='0' width='${width}' height='${height}' color-interpolation-filters='sRGB'><feGaussianBlur stdDeviation='30'/></filter><rect x='${FOG.reach}' y='${FOG.reach}' width='${FOG.width}' height='${FOG.height}' fill='url(#g)' filter='url(#b)'/></svg>`,
  };
};

/** An old television's dark edges (a 220px inner shadow), at a quarter of the frame's size. */
export const CRT_EDGES: Grain = {
  width: 270,
  height: 480,
  svg: `<svg xmlns='http://www.w3.org/2000/svg' width='270' height='480' viewBox='0 0 1080 1920'><filter id='b' filterUnits='userSpaceOnUse' x='-400' y='-400' width='1880' height='2720' color-interpolation-filters='sRGB'><feGaussianBlur stdDeviation='110'/></filter><path filter='url(#b)' fill='#000' fill-opacity='0.75' fill-rule='evenodd' d='M-400 -400H1480V2320H-400ZM40 0H1040A40 40 0 0 1 1080 40V1880A40 40 0 0 1 1040 1920H40A40 40 0 0 1 0 1880V40A40 40 0 0 1 40 0Z'/></svg>`,
};

/** Pen shading over the whole frame: two directions of dark strokes gathering low and to the
 * sides, where a hand would put them, and scratched highlights so it also shows at night. */
const strokes = (css: string) => `<div style='position:absolute;left:0;top:0;width:1080px;height:1920px;${css}'></div>`;
const sheetOf = (layers: string[]): Grain => ({
  width: 1080,
  height: 1920,
  svg: `<svg xmlns='http://www.w3.org/2000/svg' width='1080' height='1920'><foreignObject width='1080' height='1920'><div xmlns='http://www.w3.org/1999/xhtml' style='position:relative;width:1080px;height:1920px;overflow:hidden'>${layers.map(strokes).join('')}</div></foreignObject></svg>`,
});
export const HATCH: Grain = sheetOf([
  'background-image:repeating-linear-gradient(-52deg,rgba(0,0,0,0.6) 0 2.5px,transparent 2.5px 13px);opacity:0.42;mask-image:linear-gradient(180deg,rgba(0,0,0,0.25) 0%,rgba(0,0,0,0.45) 45%,#000 100%)',
  'background-image:repeating-linear-gradient(38deg,rgba(0,0,0,0.6) 0 2px,transparent 2px 17px);opacity:0.4;mask-image:linear-gradient(180deg,transparent 55%,#000 100%)',
  'background-image:repeating-linear-gradient(-52deg,rgba(255,255,255,0.7) 0 2px,transparent 2px 21px);opacity:0.16;mask-image:linear-gradient(115deg,#000 0%,transparent 70%)',
]);

/** A comic's dots, gathering low like the pen shading. */
export const HALFTONE: Grain = sheetOf([
  'background-image:radial-gradient(rgba(0,0,0,0.55) 30%,transparent 34%);background-size:18px 18px;opacity:0.5;mask-image:linear-gradient(180deg,rgba(0,0,0,0.25) 0%,rgba(0,0,0,0.45) 45%,#000 100%)',
]);

/** A riso print's screen of ink dots, at an angle and fading out towards the top. */
export const risoDots = (ink = '#1d2233'): Grain =>
  sheetOf([
    `background-image:radial-gradient(${ink} 26%,transparent 30%);background-size:14px 14px;transform:rotate(15deg) scale(1.5);opacity:0.13;mask-image:linear-gradient(15deg,transparent 30%,#000 62%)`,
  ]);

/** Watercolour pigment pooling across a place: the same slow noise that moves its edges. Its
 * waves are about 140px long, so a quarter of the size holds them. */
export const WASH = {
  x: -54,
  y: -96,
  spanX: 1188,
  spanY: 2112,
  width: 297,
  height: 528,
  svg: `<svg xmlns='http://www.w3.org/2000/svg' width='297' height='528' viewBox='-54 -96 1188 2112'><filter id='n' filterUnits='userSpaceOnUse' x='-54' y='-96' width='1188' height='2112' color-interpolation-filters='sRGB'><feTurbulence type='fractalNoise' baseFrequency='0.007' numOctaves='1' seed='1'/><feColorMatrix type='matrix' values='0.7 0 0 0 0.17  0.7 0 0 0 0.17  0.7 0 0 0 0.17  0 0 0 0 1'/></filter><rect x='-54' y='-96' width='1188' height='2112' filter='url(#n)'/></svg>`,
};

const source = (g: Grain) => `data:image/svg+xml;utf8,${encodeURIComponent(g.svg).replace(/'/g, '%27')}`;

/** Draw the tiles a reel needs before its first frame. A tile that can't be drawn stays an SVG. */
export function drawGrain(grains: Grain[]): Promise<void> {
  if (typeof document === 'undefined') return Promise.resolve();
  return Promise.all(
    grains.map((g) => {
      let job = drawing.get(g.svg);
      if (!job) {
        job = (async () => {
          const img = new Image();
          img.src = source(g);
          await img.decode();
          const canvas = document.createElement('canvas');
          canvas.width = g.width;
          canvas.height = g.height;
          canvas.getContext('2d')!.drawImage(img, 0, 0);
          tiles.set(g.svg, canvas.toDataURL('image/png'));
        })().catch(() => undefined);
        drawing.set(g.svg, job);
      }
      return job;
    }),
  ).then(() => undefined);
}

export const grainImage = (g: Grain) => `url("${tiles.get(g.svg) ?? source(g)}")`;

import type { DesignedReelProps } from './schema';

/** A small reel that exercises worlds, text effects, a chat and a list (Studio preview + tests). */
export const designedFixture: DesignedReelProps = {
  fps: 30,
  width: 1080,
  height: 1920,
  durationInFrames: 30 * 9,
  assetBase: 'http://127.0.0.1:4719',
  media: [],
  direction: { name: 'night comic', palette: ['#0b1026', '#3a2a6a', '#141a33', '#ffd36b'], texture: 'halftone', furniture: 'progress-bar' },
  scenes: [
    {
      seconds: 3,
      background: { kind: 'world', world: 'city' },
      atmosphere: [{ kind: 'rain', intensity: 0.8 }, { kind: 'lightning', intensity: 0.7 }],
      layers: [
        { kind: 'text', text: 'catwoman (2004) won worst picture', x: 90, y: 420, w: 840, font: 'bangers', size: 130, color: '#ffe14d', stroke: '#000', stroke_width: 8, shadow: 'hard', align: 'center', effect: 'settle', idle: 'jitter', emphasis: ['worst'], emphasis_color: '#ff3b3b' },
      ],
    },
    {
      seconds: 3,
      transition: 'whip',
      background: { kind: 'pattern', pattern: 'halftone', colors: ['#ff3b3b', '#b71c1c'] },
      layers: [
        { kind: 'counter', from: 0, to: 2005, font: 'anton', size: 260, x: 90, y: 500, w: 840, label: 'golden raspberry awards' },
        { kind: 'shape', shape: 'circle-scribble', x: 140, y: 440, w: 800, h: 420, color: '#fff', draw: true, delay: 0.6, duration: 0.8 },
      ],
    },
    {
      seconds: 3,
      transition: 'iris',
      background: { kind: 'world', world: 'synthwave' },
      layers: [
        { kind: 'chat', skin: 'imessage', x: 90, y: 380, w: 840, messages: [{ from: 'them', text: 'did halle berry really show up?' }, { from: 'me', text: 'she brought her oscar on stage' }] },
      ],
    },
  ],
};

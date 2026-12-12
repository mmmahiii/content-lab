/**
 * What the Studio can make. Quick Reel is the first live entry point; the rest are the
 * roadmap for cheap, high-volume generation and show as "coming next" until they exist.
 */
export interface ContentType {
  id: string;
  title: string;
  pitch: string;
  /** Rough cost and speed, said plainly so the cheap paths are obvious. */
  cost: string;
  href: string | null;
  format: 'vertical video' | 'batch video' | 'image set' | 'short video';
}

export const CONTENT_TYPES: readonly ContentType[] = [
  {
    id: 'quick-reel',
    title: 'Quick Reel',
    pitch: 'One idea in, a finished vertical reel out. Pick a hook, make three choices, ship it.',
    cost: 'About a minute · local render',
    href: '/make',
    format: 'vertical video',
  },
  {
    id: 'batch-reels',
    title: 'Reel batch',
    pitch: 'One topic, many variants: different hooks and endings rendered in one go for testing.',
    cost: 'Many reels per run · cheapest per reel',
    href: null,
    format: 'batch video',
  },
  {
    id: 'carousel',
    title: 'Carousel',
    pitch: 'A swipeable set of slides from the same hook and asset pack. No render needed.',
    cost: 'Seconds · images only',
    href: null,
    format: 'image set',
  },
  {
    id: 'story',
    title: 'Story',
    pitch: 'Short, full-screen frames for stories: polls, teasers and behind-the-scenes.',
    cost: 'Seconds · light render',
    href: null,
    format: 'short video',
  },
  {
    id: 'cinematic',
    title: 'Cinematic reel',
    pitch: 'Planned shot by shot from an asset pack, with generated footage where it helps.',
    cost: 'Minutes · paid generation',
    href: null,
    format: 'vertical video',
  },
];

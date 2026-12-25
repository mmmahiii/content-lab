/**
 * How finely a reel is drawn. The script, scenes, movement, voice, words and timing never depend
 * on this: it is only read here, after all of them are settled. packages/factory's
 * reels/quality.py holds the names, prices and words shown for each.
 */
import type { VisualStyle } from '../schema';

export type Quality = 'standard' | 'better' | 'best' | '3d';

export interface Finish {
  /** How strongly shapes swell out of the page (0..1), and how far in from the edge, in px. */
  swell: number;
  round: number;
  /** How low the light comes in: 0 soft and even, 1 across the surface, showing every curve. */
  rake: number;
  /** Same swell for the scenery behind. */
  farSwell: number;
  farRound: number;
  /** Strength of the light on them, the shadows they throw and the dark where they meet. */
  shape: number;
  cast: number;
  meet: number;
  /** Shine, and how tight it is. */
  shine: number;
  tight: number;
  /** Light from behind, along the edges. */
  rim: number;
  /** A pool of light in the room, falling off to the corners. */
  pool: number;
  /** How far out of focus what is behind the people is, in px. */
  soft: number;
  /** Colour and contrast of the finished picture. */
  grade?: string;
  /** Outlines and hand-made marks go: the light alone shows the shapes. */
  moulded?: boolean;
}

export const FINISHES: Record<Exclude<Quality, 'standard'>, Finish> = {
  better: { swell: 0.85, round: 40, rake: 0.1, farSwell: 0.55, farRound: 14, shape: 0.85, cast: 0.5, meet: 0.55, shine: 0.16, tight: 14, rim: 0.2, pool: 0.22, soft: 0 },
  best: { swell: 1, round: 60, rake: 0.45, farSwell: 0.7, farRound: 18, shape: 1, cast: 0.68, meet: 0.75, shine: 0.3, tight: 20, rim: 1.1, pool: 0.85, soft: 4, grade: 'contrast(1.08) saturate(1.2)' },
  '3d': { swell: 1, round: 220, rake: 1, farSwell: 1, farRound: 44, shape: 1, cast: 0.6, meet: 0.85, shine: 0.6, tight: 34, rim: 0.45, pool: 0.4, soft: 2, grade: 'contrast(1.02) saturate(1.16)', moulded: true },
};

export const finishOf = (quality?: string): Finish | undefined => FINISHES[quality as keyof typeof FINISHES];

/** The reel's own look at this finish: a moulded one keeps its colours and people, not its pen. */
export const styleAt = (style: VisualStyle, finish?: Finish): VisualStyle => (finish?.moulded ? { ...style, line: 'none' } : style);
/** The marks of its medium (paper, dots, hatching), which a moulded reel has none of. */
export const marksAt = (style: VisualStyle, finish?: Finish): VisualStyle => (finish?.moulded ? { ...style, fill: undefined } : style);

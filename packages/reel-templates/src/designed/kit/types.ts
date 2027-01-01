/** A style's own drawing parts and what one reel shows with them (reels/kits.py makes this). */
export interface KitItem {
  text: string;
  value: string;
  /** The number in `value`, null when there is none. */
  num: number | null;
  label: string;
  also: string;
  /** Seconds after the picture came up at which the narrator gets to it. */
  at: number;
  icon?: { d: string[] };
  art?: string;
}
export interface KitPicture {
  value: string;
  num: number | null;
  /** What `value` counts from: the number of the same picture before it. */
  from?: number | null;
  label: string;
  note: string;
  also: string;
  items: KitItem[];
  /** When `value` is said, in seconds after the picture came up. */
  hit: number;
  /** How long it is up. */
  seconds: number;
  index: number;
  seed: number;
}
export interface KitSaid {
  words: Array<{ t: string; at: number; key: boolean }>;
  /** The same sentence in the style's second language, or ''. */
  also: string;
  at: number;
  seconds: number;
  first: boolean;
  last: boolean;
}
export interface KitShow {
  /** Seconds of the reel. */
  at: number;
  until: number;
  kind: string;
  d: KitPicture;
}
export interface ReelKit {
  parts: { shared: string; back: string; words: string; page: string };
  shapes: Record<string, string>;
  fonts: string[];
  shows: KitShow[];
  says: KitSaid[];
  /** Ready drawings (SVG) by key. */
  art?: Record<string, string>;
}

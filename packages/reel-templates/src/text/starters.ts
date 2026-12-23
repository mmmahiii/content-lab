import list from './starters.json';
import type { TextDeck } from './types';

/** Ready-made designs to start from: every one is a complete, editable template. */
export const STARTERS = list as unknown as { id: string; deck: TextDeck & { screen: NonNullable<TextDeck['screen']> } }[];

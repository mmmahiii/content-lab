/** Every drawn thing by name, with the other words people use for it. */
import type { Thing } from './kit';
import { FURNITURE } from './Furniture';
import { THINGS } from './Things';

export const LIBRARY: Record<string, Thing> = { ...THINGS, ...FURNITURE };

/** The thing for a name, forgiving spaces, plurals and case. */
export function thingFor(name: string | undefined): Thing | undefined {
  if (!name) return undefined;
  const key = name.trim().toLowerCase().replace(/[\s_]+/g, '-');
  return LIBRARY[key] ?? LIBRARY[key.replace(/s$/, '')];
}

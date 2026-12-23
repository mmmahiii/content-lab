/** What can be drawn, by name: written to assets/toon/catalog.json for the art director. */
import { ACCESSORIES, OUTFITS } from './Actor';
import { BEAST_ACTIONS, CREATURE_ALSO, CREATURES, extentOf } from './creatures';
import { HAIR } from './Hair';
import { ALSO, LIBRARY } from './library';
import { PLACE_ALSO, PLACE_NAMES } from './Places';
import { ACTIONS, FEELINGS } from './poses';
import { surfaceOf } from './rehearse';

export function catalogue() {
  return {
    things: Object.fromEntries(
      Object.entries(LIBRARY).map(([name, t]) => [name, { w: t.w, h: t.h, sits: t.sits ?? 'stand', ...(surfaceOf(name) !== undefined ? { holds: true } : {}), ...(t.lit ? { lit: true } : {}) }]),
    ),
    also: ALSO,
    places: PLACE_NAMES,
    place_also: PLACE_ALSO,
    creatures: Object.fromEntries(Object.entries(CREATURES).map(([name, c]) => [name, { w: Math.round(extentOf(c).w), h: Math.round(extentOf(c).h), ...('floats' in c && c.floats ? { floats: true } : {}) }])),
    creature_also: CREATURE_ALSO,
    creature_actions: BEAST_ACTIONS,
    actions: ACTIONS,
    feelings: Object.keys(FEELINGS),
    hair: HAIR,
    outfits: OUTFITS,
    accessories: ACCESSORIES,
  };
}

import catalog from '../../assets/fonts/catalog.json';

export interface FontEntry {
  id: string;
  family: string;
  min: number;
  max: number;
  vibe: string;
}

export const FONTS: FontEntry[] = catalog as FontEntry[];
const BY_ID = new Map(FONTS.map((f) => [f.id, f]));
/** Letters the others don't have. Never a choice: a style's own parts fall back to it (kit/). */
export const ARABIC = 'amiri';
BY_ID.set(ARABIC, { id: ARABIC, family: 'Amiri', min: 400, max: 400, vibe: 'Arabic' });

/** CSS family name used inside the render page (prefixed so system fonts never win). */
export function cssFamily(id: string): string {
  const f = BY_ID.get(id) ?? BY_ID.get('inter')!;
  return `"cl-${f.id}", "cl-inter", sans-serif`;
}

export function clampWeight(id: string, weight: number | undefined): number {
  const f = BY_ID.get(id) ?? BY_ID.get('inter')!;
  const w = weight ?? Math.max(f.min, Math.min(f.max, 700));
  return Math.max(f.min, Math.min(f.max, w));
}

const loading = new Map<string, Promise<void>>();

/** Load the fonts a reel uses (plus Inter for chats and UI), from `<base>/fonts/<id>.woff2`. */
export function loadFonts(base: string, ids: string[]): Promise<void> {
  if (typeof document === 'undefined' || typeof FontFace === 'undefined') return Promise.resolve();
  const wanted = Array.from(new Set(['inter', ...ids.filter((id) => BY_ID.has(id))]));
  return Promise.all(
    wanted.map((id) => {
      let p = loading.get(id);
      if (!p) {
        const f = BY_ID.get(id)!;
        const face = new FontFace(`cl-${id}`, `url(${base}/fonts/${id}.woff2)`, {
          weight: f.min === f.max ? String(f.min) : `${f.min} ${f.max}`,
          style: 'normal',
          // Figures that all stand on the line: some fonts come with old ones, whose 12 reads as "I2".
          featureSettings: '"lnum"',
        });
        p = face
          .load()
          .then((loaded) => {
            document.fonts.add(loaded);
          })
          .catch(() => undefined);
        loading.set(id, p);
      }
      return p;
    }),
  ).then(() => undefined);
}

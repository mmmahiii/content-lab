/** One frame of a reel drawn by its style's own parts: the same for the page and for the check. */
import { clamp01, easeInOut } from '../motion';
import { pen, type Drawn, type Surface } from './pen';
import { compiled, KitError } from './safe';
import type { ReelKit } from './types';

const PARTS = ['back', 'words', 'page'];

export function ready(kit: ReelKit) {
  const names = Object.keys(kit.shapes);
  const source = [kit.parts.shared, kit.parts.back, kit.parts.words, kit.parts.page, ...Object.values(kit.shapes)];
  return compiled(source.join('\n'), [...PARTS, ...names]);
}

/** How much a picture fills the screen at this moment, 0 to 1, rising and falling softly. */
function busy(kit: ReelKit, t: number): number {
  return Math.max(
    0,
    ...kit.shows.map((s) => Math.min(easeInOut(clamp01((t - s.at) / 0.7)), 1 - easeInOut(clamp01((t - s.until + 0.5) / 0.7)))),
  );
}

export function play(
  made: ReturnType<typeof ready>,
  kit: ReelKit,
  surface: Omit<Surface, 'seen'>,
  at: { t: number; seconds: number; handle?: string },
  /** For the check: which part draws which text, and what went wrong. Without it a part that fails
   * is left out of that frame, and the rest is drawn. */
  tell?: { text: (part: string, d: Drawn) => void; wrong: (part: string, error: Error) => void },
): void {
  const { ctx } = surface;
  const { t, seconds } = at;
  const parts = made.fresh();
  const draw = (part: string, run: (p: ReturnType<typeof pen>) => void) => {
    ctx.save();
    try {
      run(pen({ ...surface, seen: tell ? (d) => tell.text(part, d) : undefined }));
    } catch (e) {
      tell?.wrong(part, e as Error);
    }
    // Whatever it left behind: the page's own save comes back.
    for (let n = 0; n < 60; n++) ctx.restore();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
  };
  const last = kit.shows.filter((s) => s.at <= t).pop();
  draw('back', (p) =>
    parts.back?.(p, t, {
      seconds,
      busy: busy(kit, t),
      since: last ? t - last.at : t,
      changes: kit.shows.map((s) => s.at),
    }),
  );
  for (const s of kit.shows) {
    if (t < s.at || t >= s.until) continue;
    draw(s.kind, (p) => {
      const f = parts[s.kind];
      if (!f) throw new KitError(`there is no function ${s.kind}(p, t, d)`);
      // A copy: code that sorts or empties its list must not change the next frame.
      f(p, t - s.at, structuredClone(s.d));
    });
  }
  const said = kit.says.filter((s) => t >= s.at && t < s.at + s.seconds).pop();
  if (said) draw('words', (p) => parts.words?.(p, t, structuredClone(said)));
  if (at.handle) draw('page', (p) => parts.page?.(p, t, at.handle));
}

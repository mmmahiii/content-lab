/** Where in the frame a drawing actually has something on it. */

/** The frame and 5% round it: the most a filter ever needs to cover. */
export const FULL = { x: -54, y: -96, width: 1188, height: 2112 };
/** Room for outlines, shadows, halos and glows, which reach past the shapes they belong to. */
const MARGIN = 100;

/** Only slides and zooms between this element and the screen (no turn, tilt or perspective). */
function upright(el: Element): boolean {
  for (let at: Element | null = el; at; at = at.parentElement) {
    const { transform, rotate, perspective } = getComputedStyle(at);
    if (rotate !== 'none' || perspective !== 'none') return false;
    if (transform === 'none') continue;
    const m = new DOMMatrixReadOnly(transform);
    if (!m.is2D || Math.abs(m.b) > 1e-6 || Math.abs(m.c) > 1e-6 || m.a <= 0 || m.d <= 0) return false;
  }
  return true;
}

/** The part of a frame-sized `root` its children draw on, in `root`'s own pixels. */
export function drawnBounds(root: HTMLElement): typeof FULL {
  const frame = root.getBoundingClientRect();
  if (!frame.width || !frame.height || !upright(root)) return FULL;
  let [left, top, right, bottom] = [Infinity, Infinity, -Infinity, -Infinity];
  for (const el of root.querySelectorAll('*')) {
    const r = el.getBoundingClientRect();
    if (!r.width && !r.height) continue;
    left = Math.min(left, r.left);
    top = Math.min(top, r.top);
    right = Math.max(right, r.right);
    bottom = Math.max(bottom, r.bottom);
  }
  const kx = root.offsetWidth / frame.width;
  const ky = root.offsetHeight / frame.height;
  const x = Math.max(FULL.x, Math.floor((left - frame.left) * kx - MARGIN));
  const y = Math.max(FULL.y, Math.floor((top - frame.top) * ky - MARGIN));
  const width = Math.min(FULL.x + FULL.width, Math.ceil((right - frame.left) * kx + MARGIN)) - x;
  const height = Math.min(FULL.y + FULL.height, Math.ceil((bottom - frame.top) * ky + MARGIN)) - y;
  // Nothing on it, or all of it out of frame: any small area will do.
  return width > 0 && height > 0 ? { x, y, width, height } : { x: 0, y: 0, width: 1, height: 1 };
}

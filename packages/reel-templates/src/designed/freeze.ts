/**
 * Still poses for CSS-animated drawings.
 *
 * A drawing's CSS animations are paused and scrubbed to the frame's own moment. Left in place,
 * even a paused transform or opacity animation makes Chrome lift that part onto a layer of its
 * own, and everything drawn over it onto more layers, which one processor thread then blends
 * together, several times a frame. Writing each part's current pose into its own style and
 * switching the animation off draws the same picture on one layer, many times faster.
 */

/** Parts posed for the last frame, with the style attribute they were authored with. */
export type Posed = Map<Element, string | null>;

export function poseAnimations(root: Element, posed: Posed): void {
  // Back to the drawing as authored, so this frame's pose never builds on the last one's.
  for (const [el, style] of posed) {
    if (style === null) el.removeAttribute('style');
    else el.setAttribute('style', style);
  }
  posed.clear();
  const targets = new Set<Element>();
  for (const animation of root.getAnimations({ subtree: true })) {
    const effect = animation.effect as KeyframeEffect | null;
    const el = effect?.target;
    // A pseudo-element has no style of its own to write to.
    if (!el || effect.pseudoElement) continue;
    const before = el.getAttribute('style');
    try {
      animation.commitStyles();
    } catch {
      continue; // Not drawn right now (inside <defs>, say): leave its animation alone.
    }
    if (!posed.has(el)) posed.set(el, before);
    targets.add(el);
  }
  for (const el of targets) (el as SVGElement).style.setProperty('animation', 'none', 'important');
}

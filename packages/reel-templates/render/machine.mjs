/** How this computer draws best: on its graphics chip or its processor, in how many tabs. */
import { availableParallelism } from 'node:os';

// Names a browser gives when "graphics" is really the processor pretending.
const PRETEND = /swiftshader|llvmpipe|basic render|software|warp/i;

/** Whether a graphics renderer's name belongs to a real chip. */
export const isRealChip = (name) => Boolean(name) && !PRETEND.test(name);

/**
 * Browser tabs drawing frames at once. Every tab draws the same frames it would alone, so the
 * number only changes the speed. Keep a core spare for the other reel's footage and checks.
 *
 * Measured, frames a second on two reels:
 * - 4 cores, no hyper-threading, processor: 19-second reel in 48 s (2 tabs), 42 s (3), 40 s (4).
 * - 4 cores / 8 threads, 8 GB, processor: 8.6 and 6.6 with 4 tabs, 7.0 and 5.1 with 6.
 * - The same laptop, Intel graphics, in use: 48 s for 240 frames with 2 tabs, 50 and 54 s with 3,
 *   50 and 57 s with 4. The chip is the limit, so more tabs only take memory: 2 left 350 MB free
 *   at the lowest, 4 left 100 to 280 MB.
 */
export function tabs(chip, cores = availableParallelism(), wanted = Number(process.env.CONTENT_LAB_BROWSER_TABS)) {
  if (Number.isInteger(wanted) && wanted > 0) return wanted;
  if (cores <= 2) return 1;
  if (chip) return Math.min(4, Math.max(2, Math.round(cores / 4)));
  return cores <= 4 ? Math.max(2, Math.round(cores * 0.75)) : Math.min(8, Math.max(3, Math.round(cores / 2)));
}

/**
 * Why this movie can't be drawn here at the quality asked for, or ''. The higher ones light every
 * frame: on the laptop's chip "best" took about twice the standard time, on its processor about
 * seven times more again, about half an hour a reel. `slow` says somebody is happy to wait.
 * A filmed reel is mostly finished video, so any computer can put it together.
 */
export const tooSlow = (job, chip) =>
  job.props?.quality && !job.props.filmed && !job.stills && !chip && !job.slow ? `The "${job.props.quality}" quality needs a graphics chip, and this browser is drawing without one` : '';

/** The graphics renderer a browser is really using, or '' when it can't say. */
async function chipName(browser) {
  let page;
  try {
    page = await browser.newPage({ context: () => null, logLevel: 'error', indent: false, pageIndex: 0, onBrowserLog: null, onLog: () => undefined });
    return String(
      await page.evaluate(`(() => {
        const gl = document.createElement('canvas').getContext('webgl');
        const info = gl && gl.getExtension('WEBGL_debug_renderer_info');
        return info ? gl.getParameter(info.UNMASKED_RENDERER_WEBGL) : '';
      })()`),
    );
  } catch {
    return '';
  } finally {
    await page?.close().catch(() => undefined);
  }
}

/**
 * A browser that draws on the graphics chip where there is a real one, else on the processor.
 * CONTENT_LAB_GRAPHICS=off keeps to the processor.
 */
export async function openBrowser(renderer, browserExecutable, { chip = true } = {}) {
  const possible = chip && process.env.CONTENT_LAB_GRAPHICS !== 'off' && ['win32', 'darwin'].includes(process.platform);
  if (possible) {
    const chromiumOptions = { gl: 'angle' };
    try {
      const browser = await renderer.openBrowser('chrome', { browserExecutable, chromiumOptions });
      const name = await chipName(browser);
      if (isRealChip(name)) return { browser, chromiumOptions, chip: name };
      await browser.close({ silent: true });
    } catch {
      // No usable graphics: the processor draws the same picture.
    }
  }
  const chromiumOptions = {};
  return { browser: await renderer.openBrowser('chrome', { browserExecutable, chromiumOptions }), chromiumOptions, chip: '' };
}

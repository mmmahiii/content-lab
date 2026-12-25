#!/usr/bin/env node
/**
 * Render one designed reel (no sound) from a job file. Called by the Python factory:
 *
 *   node packages/reel-templates/render/designed-render.mjs <job.json>
 *
 * job.json: { "props": DesignedReelProps (assetBase is filled here), "dir": folder with the
 * reel's media, "out": output .mp4, "concurrency"?: n, "browser"?: path, "cache"?: folder,
 * "stills"?: [{ "frame": n, "out": .jpg }] to draw only those frames, not the movie,
 * "composition"?: 'DesignedReel' (default) or 'TextReel', "sounds"?: folder served at /sounds,
 * "audio"?: keep the composition's own sounds,
 * "slow"?: draw a higher quality even without a graphics chip }
 *
 * The page loads media and fonts from a tiny local web server (Chrome won't read file://),
 * and the browser bundle is cached by a hash of the composition's source, so only the first
 * render after an update pays the bundling cost. Use --prepare to warm only this cache.
 */
import { createHash } from 'node:crypto';
import { createReadStream, existsSync, readdirSync, readFileSync, statSync, mkdirSync, mkdtempSync, renameSync, rmSync, writeFileSync } from 'node:fs';
import http from 'node:http';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { openBrowser, tabs, tooSlow } from './machine.mjs';

const here = path.dirname(fileURLToPath(import.meta.url));
const pkg = path.resolve(here, '..');
const entry = path.join(pkg, 'src', 'entry.ts');
const fontsDir = path.join(pkg, 'assets', 'fonts');

const TYPES = {
  '.woff2': 'font/woff2',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.png': 'image/png',
  '.webp': 'image/webp',
  '.mp4': 'video/mp4',
  '.json': 'application/json',
  '.ogg': 'audio/ogg',
};

// Job ports change between reels. Keep immutable font bytes in the Node
// module cache and let all tabs in this job reuse their HTTP responses.
const fonts = new Map();
function serve(dir, sounds) {
  const server = http.createServer((req, res) => {
    const url = decodeURIComponent((req.url || '/').split('?')[0]);
    const heard = sounds && url.startsWith('/sounds/');
    const root = url.startsWith('/fonts/') ? fontsDir : heard ? sounds : dir;
    const rel = url.startsWith('/fonts/') ? url.slice('/fonts/'.length) : heard ? url.slice('/sounds/'.length) : url.slice(1);
    const file = path.resolve(root, rel);
    if (!file.startsWith(path.resolve(root)) || !existsSync(file) || !statSync(file).isFile()) {
      res.writeHead(404);
      res.end();
      return;
    }
    const size = statSync(file).size;
    const type = TYPES[path.extname(file).toLowerCase()] || 'application/octet-stream';
    const range = req.headers.range;
    const headers = { 'Content-Type': type, 'Access-Control-Allow-Origin': '*', 'Accept-Ranges': 'bytes' };
    if (root === fontsDir && !range) {
      if (!fonts.has(file)) fonts.set(file, readFileSync(file));
      res.writeHead(200, { ...headers, 'Content-Length': size, 'Cache-Control': 'public, max-age=86400, immutable' });
      res.end(fonts.get(file));
      return;
    }
    if (range) {
      const [a, b] = range.replace('bytes=', '').split('-');
      const start = Number(a) || 0;
      const end = b ? Number(b) : size - 1;
      res.writeHead(206, { ...headers, 'Content-Range': `bytes ${start}-${end}/${size}`, 'Content-Length': end - start + 1 });
      createReadStream(file, { start, end }).pipe(res);
      return;
    }
    res.writeHead(200, { ...headers, 'Content-Length': size });
    createReadStream(file).pipe(res);
  });
  return new Promise((resolve) => server.listen(0, '127.0.0.1', () => resolve(server)));
}

function sourceHash() {
  const h = createHash('sha256').update('rspack-v1');
  const walk = (d) => {
    for (const name of readdirSync(d).sort()) {
      const p = path.join(d, name);
      if (statSync(p).isDirectory()) walk(p);
      else if (/\.(tsx?|jsx?|css|json)$/.test(name)) h.update(path.relative(pkg, p)).update(readFileSync(p));
    }
  };
  walk(path.join(pkg, 'src'));
  h.update(readFileSync(path.join(fontsDir, 'catalog.json')));
  h.update(readFileSync(path.join(pkg, 'package.json')));
  h.update(readFileSync(path.join(pkg, 'tsconfig.json')));
  return h.digest('hex').slice(0, 16);
}

async function main() {
  const prepareOnly = process.argv[2] === '--prepare';
  const job = prepareOnly ? {} : JSON.parse(readFileSync(process.argv[2], 'utf8'));
  const started = Date.now();
  const cacheRoot = job.cache || path.join(pkg, '.bundle-cache');
  const bundleDir = path.join(cacheRoot, sourceHash());
  if (!existsSync(path.join(bundleDir, 'index.html'))) {
    mkdirSync(cacheRoot, { recursive: true });
    const { bundle } = await import('@remotion/bundler');
    // Publish only complete bundles. A different process may finish first.
    const staging = mkdtempSync(path.join(cacheRoot, 'building-'));
    try {
      // The hash above already caches the complete bundle. A second compiler
      // cache and source maps are expensive and unused by the rendered movie.
      const options = { entryPoint: entry, outDir: staging, enableCaching: false };
      const noMaps = (config) => ({ ...config, devtool: false });
      try {
        await bundle({ ...options, rspack: true, rspackOverride: noMaps });
      } catch (error) {
        // The native compiler may be absent on some laptop architectures.
        process.stderr.write(`Trying webpack after bundle failure: ${String(error).slice(0, 250)}\n`);
        rmSync(staging, { recursive: true, force: true });
        mkdirSync(staging);
        await bundle({ ...options, webpackOverride: noMaps });
      }
      try {
        renameSync(staging, bundleDir);
      } catch (error) {
        if (!existsSync(path.join(bundleDir, 'index.html'))) throw error;
      }
    } finally {
      rmSync(staging, { recursive: true, force: true });
    }
  }
  // The factory can start this while it is waiting for writing and pictures.
  // Recheck the source hash in every real job, including after a failed warm-up.
  if (prepareOnly) return;
  const renderer = await import('@remotion/renderer');
  const browser = job.browser || process.env.REMOTION_BROWSER_EXECUTABLE || null;
  if (!browser) await renderer.ensureBrowser();
  const server = await serve(job.dir, job.sounds);
  const inputProps = { ...job.props, assetBase: `http://127.0.0.1:${server.address().port}` };

  const draw = async ({ browser: puppeteerInstance, chromiumOptions, chip }) => {
    const why = tooSlow(job, chip);
    if (why) throw new Error(why);
    const common = {
      puppeteerInstance,
      chromiumOptions,
      serveUrl: bundleDir,
      inputProps,
      browserExecutable: browser,
      timeoutInMilliseconds: 120000,
    };
    const drawing = { ...common, jpegQuality: 92, licenseKey: process.env.REMOTION_LICENSE_KEY?.trim() || null };
    const composition = await renderer.selectComposition({ ...common, id: job.composition || 'DesignedReel' });
    if (job.stills) {
      // One at a time. A second tab taking its picture puts this one in the background, and a tab
      // in the background is sometimes photographed half painted: 4 of 24 jobs drew a sock with
      // no legs, which the checks then called a blank picture. None did in 24 jobs like this,
      // and they took no longer.
      for (const still of job.stills) {
        await renderer.renderStill({ ...drawing, composition, frame: still.frame, output: still.out, imageFormat: 'jpeg' });
      }
      return;
    }
    let last = 0;
    await renderer.renderMedia({
      ...drawing,
      composition,
      codec: 'h264',
      outputLocation: job.out,
      concurrency: job.concurrency ?? tabs(chip),
      offthreadVideoCacheSizeInBytes: 512 * 1024 * 1024,
      crf: 18,
      x264Preset: 'fast',
      pixelFormat: 'yuv420p',
      colorSpace: 'bt709',
      muted: !job.audio,
      onProgress: ({ progress }) => {
        if (progress - last >= 0.1) {
          last = progress;
          process.stderr.write(`progress ${Math.round(progress * 100)}%\n`);
        }
      },
    });
  };

  // Kept with the reel, to tell a slow drawing from a busy computer afterwards.
  const freeMb = Math.round(os.freemem() / 1048576);
  let redrawn = '';
  let opened;
  try {
    opened = await openBrowser(renderer, browser);
    try {
      await draw(opened);
    } catch (error) {
      if (!opened.chip) throw error;
      // The graphics driver may have given up part way. The processor draws the same picture.
      redrawn = String(error).slice(0, 250);
      process.stderr.write(`Drawing again without ${opened.chip}: ${redrawn}\n`);
      await opened.browser.close({ silent: true }).catch(() => undefined);
      opened = await openBrowser(renderer, browser, { chip: false });
      await draw(opened);
    }
  } finally {
    server.close();
    await opened?.browser.close({ silent: true }).catch(() => undefined);
  }
  const result = { ok: true, out: job.out, ms: Date.now() - started, chip: opened.chip, freeMb, redrawn };
  if (job.result) writeFileSync(job.result, JSON.stringify(result));
  // Done: helpers the renderer leaves idling kept this open for another 7 s on the laptop.
  process.stdout.write(`${JSON.stringify(result)}\n`, () => process.exit(0));
}

main().catch((err) => {
  process.stdout.write(`${JSON.stringify({ ok: false, error: String(err && err.stack ? err.stack : err).slice(0, 2000) })}\n`);
  process.exit(1);
});

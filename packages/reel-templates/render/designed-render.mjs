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
 * "audio"?: keep the composition's own sounds }
 *
 * The page loads media and fonts from a tiny local web server (Chrome won't read file://),
 * and the browser bundle is cached by a hash of the composition's source, so only the first
 * render after an update pays the bundling cost. Use --prepare to warm only this cache.
 */
import { createHash } from 'node:crypto';
import { createReadStream, existsSync, readdirSync, readFileSync, statSync, mkdirSync, mkdtempSync, renameSync, rmSync, writeFileSync } from 'node:fs';
import http from 'node:http';
import { availableParallelism } from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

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

// Browser tabs drawing frames at once. Every tab draws the same frames it would alone, so
// more tabs only change the speed. Measured on 4 cores: 2 tabs 48 s, 3 tabs 42 s, 4 tabs 40 s
// for the same 19-second reel. Keep a core spare for the other reel's footage and checks.
function tabs() {
  const wanted = Number(process.env.CONTENT_LAB_BROWSER_TABS);
  if (Number.isInteger(wanted) && wanted > 0) return wanted;
  const cores = availableParallelism();
  return cores <= 2 ? 1 : Math.min(8, Math.max(2, Math.round(cores * 0.75)));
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
  const puppeteerInstance = await renderer.openBrowser('chrome', { browserExecutable: browser });
  const server = await serve(job.dir, job.sounds);
  const base = `http://127.0.0.1:${server.address().port}`;
  try {
    const inputProps = { ...job.props, assetBase: base };
    const composition = await renderer.selectComposition({ puppeteerInstance, serveUrl: bundleDir, id: job.composition || 'DesignedReel', inputProps, browserExecutable: browser, timeoutInMilliseconds: 120000 });
    if (job.stills) {
      const waiting = [...job.stills];
      await Promise.all(Array.from({ length: Math.min(tabs(), waiting.length) }, async () => {
        for (let still = waiting.shift(); still; still = waiting.shift()) {
          await renderer.renderStill({ composition, puppeteerInstance, serveUrl: bundleDir, inputProps, browserExecutable: browser, frame: still.frame, output: still.out, imageFormat: 'jpeg', jpegQuality: 92, timeoutInMilliseconds: 120000, licenseKey: process.env.REMOTION_LICENSE_KEY?.trim() || null });
        }
      }));
      process.stdout.write(`${JSON.stringify({ ok: true, ms: Date.now() - started })}\n`);
      return;
    }
    let last = 0;
    await renderer.renderMedia({
      composition,
      puppeteerInstance,
      serveUrl: bundleDir,
      codec: 'h264',
      outputLocation: job.out,
      inputProps,
      browserExecutable: browser,
      concurrency: job.concurrency ?? tabs(),
      offthreadVideoCacheSizeInBytes: 512 * 1024 * 1024,
      crf: 18,
      x264Preset: 'fast',
      jpegQuality: 92,
      pixelFormat: 'yuv420p',
      colorSpace: 'bt709',
      muted: !job.audio,
      timeoutInMilliseconds: 120000,
      licenseKey: process.env.REMOTION_LICENSE_KEY?.trim() || null,
      onProgress: ({ progress }) => {
        if (progress - last >= 0.1) {
          last = progress;
          process.stderr.write(`progress ${Math.round(progress * 100)}%\n`);
        }
      },
    });
  } finally {
    server.close();
    await puppeteerInstance.close({ silent: true });
  }
  const result = { ok: true, out: job.out, ms: Date.now() - started };
  if (job.result) writeFileSync(job.result, JSON.stringify(result));
  process.stdout.write(`${JSON.stringify(result)}\n`);
}

main().catch((err) => {
  process.stdout.write(`${JSON.stringify({ ok: false, error: String(err && err.stack ? err.stack : err).slice(0, 2000) })}\n`);
  process.exit(1);
});

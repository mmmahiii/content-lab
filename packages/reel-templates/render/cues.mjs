#!/usr/bin/env node
/**
 * When each thing in a designed reel makes a noise, without drawing it:
 *
 *   node packages/reel-templates/render/cues.mjs <job.json>     { "props": DesignedReelProps }
 *
 * Prints { "ok": true, "cues": [[{ at, what, loud }], ...one list per scene], "shots": [[{ at,
 * enter }] or null, ...] } (cues.ts says what they are). The same stage
 * that places every hand and mug in the picture is asked, so the two can't drift apart.
 */
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(import.meta.url);

async function load() {
  // Remotion's bundler brings esbuild with it.
  const { build } = createRequire(require.resolve('@remotion/bundler'))('esbuild');
  const made = await build({
    entryPoints: [path.join(here, '..', 'src', 'designed', 'toon', 'cues.ts')],
    bundle: true,
    write: false,
    format: 'esm',
    platform: 'node',
    jsx: 'automatic',
    define: { 'process.env.NODE_ENV': '"production"' },
    banner: { js: `import { createRequire as __cr } from 'node:module'; const require = __cr(${JSON.stringify(import.meta.url)});` },
    logLevel: 'silent',
  });
  return import(`data:text/javascript;base64,${Buffer.from(made.outputFiles[0].text).toString('base64')}`);
}

try {
  const { props } = JSON.parse(readFileSync(process.argv[2], 'utf8'));
  const { cuesFor, shotsFor } = await load();
  process.stdout.write(`${JSON.stringify({ ok: true, cues: cuesFor(props), shots: shotsFor(props) })}\n`);
} catch (err) {
  process.stdout.write(`${JSON.stringify({ ok: false, error: String(err && err.stack ? err.stack : err).slice(0, 2000) })}\n`);
  process.exitCode = 1;
}

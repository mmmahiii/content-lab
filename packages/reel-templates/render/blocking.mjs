#!/usr/bin/env node
/**
 * Where everybody and everything in a designed reel is, several times a second, without drawing it:
 *
 *   node packages/reel-templates/render/blocking.mjs <job.json> <out.json>     { "props": DesignedReelProps, "fps"?: 15 }
 *
 * Writes [Blocking or null, ...one per scene] (toon/blocking.ts) for the modelled 3D level.
 */
import { readFileSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(import.meta.url);

try {
  // Remotion's bundler brings esbuild with it.
  const { build } = createRequire(require.resolve('@remotion/bundler'))('esbuild');
  const made = await build({
    entryPoints: [path.join(here, '..', 'src', 'designed', 'toon', 'blocking.ts')],
    bundle: true,
    write: false,
    format: 'esm',
    platform: 'node',
    jsx: 'automatic',
    define: { 'process.env.NODE_ENV': '"production"' },
    banner: { js: `import { createRequire as __cr } from 'node:module'; const require = __cr(${JSON.stringify(import.meta.url)});` },
    logLevel: 'silent',
  });
  const { blockingFor } = await import(`data:text/javascript;base64,${Buffer.from(made.outputFiles[0].text).toString('base64')}`);
  const { props, fps } = JSON.parse(readFileSync(process.argv[2], 'utf8'));
  writeFileSync(process.argv[3], JSON.stringify(blockingFor(props, fps)));
  process.stdout.write(`${JSON.stringify({ ok: true })}\n`);
} catch (err) {
  process.stdout.write(`${JSON.stringify({ ok: false, error: String(err && err.stack ? err.stack : err).slice(0, 2000) })}\n`);
  process.exitCode = 1;
}

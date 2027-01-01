#!/usr/bin/env node
/**
 * Tries a style's own drawing parts without drawing them (src/designed/kit/check.ts):
 *
 *   node packages/reel-templates/render/kit-check.mjs <job.json>   { kit, seconds, widths, each }
 *
 * Prints { "ok": true, "found": [{ part, kind, what }], "words": [top, bottom] of the narrator's words, or null }.
 */
import { readFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(import.meta.url);

try {
  const { kit, seconds, widths, each } = JSON.parse(readFileSync(process.argv[2], 'utf8'));
  const { build } = createRequire(require.resolve('@remotion/bundler'))('esbuild');
  const made = await build({
    entryPoints: [path.join(here, '..', 'src', 'designed', 'kit', 'check.ts')],
    bundle: true,
    write: false,
    format: 'esm',
    platform: 'node',
    logLevel: 'silent',
  });
  const { check } = await import(`data:text/javascript;base64,${Buffer.from(made.outputFiles[0].text).toString('base64')}`);
  const words = [];
  const found = check(kit, seconds, widths, each, words);
  process.stdout.write(`${JSON.stringify({ ok: true, found, words: words.length ? words : null })}\n`);
} catch (err) {
  process.stdout.write(`${JSON.stringify({ ok: false, error: String(err && err.stack ? err.stack : err).slice(0, 2000) })}\n`);
  process.exitCode = 1;
}

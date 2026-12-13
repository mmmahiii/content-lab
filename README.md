# Content Lab

This repo was reset on 2026-12-13 for a fresh start. There is no app, UI, server or database
here right now. What remains is a set of standalone building blocks ("parts") from the earlier
project. The new system will be designed from scratch, and a part is reused only where it
already does what the new design needs. Everything removed is still in git history.

## Parts

| Path | What it does |
|------|--------------|
| `packages/editing` | FFmpeg video editing: timelines, compositing, captions, soundtrack, covers |
| `packages/quick-reel` | Quick Reel export: builds a reel MP4 with FFmpeg, voice + music, media QA |
| `packages/creative` | AI reel planning: hooks, scripts, caption variants, scene plans |
| `packages/qa` | Quality checks for plans and rendered videos |
| `packages/assets` | Asset helpers: keys, metadata, compatibility, Runway image/video provider client |
| `packages/intelligence` | LLM client (Anthropic) with a fake for tests |
| `packages/storage` | S3-compatible object storage helpers |
| `packages/core` | Small shared domain types |
| `packages/shared/py` | Settings, logging, errors |
| `packages/reel-templates` | Remotion animated-caption reel templates and renderer (TypeScript) |
| `scripts/` | Two engine smoke scripts for the reel planner |

## Running tests

Python (3.11+): install a package and its sibling dependencies in editable mode, then run
`pytest tests` inside that package's folder. Each package's `pyproject.toml` lists its deps.

TypeScript (Node 24, pnpm 9): `pnpm install`, then `pnpm typecheck` and `pnpm test`.

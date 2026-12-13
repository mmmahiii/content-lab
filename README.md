# Content Lab

This repo was reset on 2026-12-13 for a fresh start. The only app kept is **Quick Reel**, as a
baseline to build on. Everything else is a set of standalone building blocks ("parts") from
the earlier project. The new system will be designed from scratch, and a part is reused only
where it already does what the new design needs. There are no accounts, orgs, pages or
database. The full pre-reset repo is on the `archive/pre-reset` branch.

## Quick Reel

Type a topic, pick a hook, make three choices (story, energy, ending), and get a finished
vertical reel: an MP4 to download plus a ready-to-post caption.

Run it locally (two terminals):

1. The Quick Reel service (Python 3.11+, FFmpeg installed), from the repo root after
   installing `packages/quick-reel` and its sibling packages in editable mode:
   `uvicorn content_lab_quick_reel.server:app --port 8000`
   It stores soundtracks and MP4s in `.quick-reel-data/`. Set `ANTHROPIC_API_KEY` for AI hooks
   (without it, built-in fallback hooks are used) and a TTS provider for voiceover.
2. The web app (Node 24, pnpm 9): `pnpm install`, then `pnpm dev`, then open
   http://127.0.0.1:3000.

## Parts

| Path | What it does |
|------|--------------|
| `apps/web` | The Quick Reel web app (Next.js) |
| `packages/editing` | FFmpeg video editing: timelines, compositing, captions, soundtrack, covers |
| `packages/quick-reel` | Quick Reel service: hooks, choices, MP4 export with FFmpeg, voice + music, QA |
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

TypeScript (Node 24, pnpm 9): `pnpm install`, then `pnpm lint`, `pnpm typecheck` and `pnpm test`.

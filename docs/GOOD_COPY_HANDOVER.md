# Handover: the good copy of an uploaded reel's style

Branch `claude/project-thread-kza1m3`. Kept up to date with every push. Delete this file in the last commit.

## What Mahi wants
On the page Styles from reels, two options when uploading a reel, each with its price and what it gives, before pressing:
- **Cheap copy**, about 5p: exactly today's way (`studio/copycat.py`, picks from fixed lists).
- **Good copy**, about 30p to 60p, never more than 60p: the app builds new drawing parts for that style,
  compares its version with the reel, corrects it a few times, and only then saves it.
It must work for any drawn or text reel, not only the gold numbers one. "Don't skip stuff, I don't want it to be trash."
Why: today's copy of the gold numbers reel was "a very very broad copy". Its original has a deep navy ground with
threads that swirl into a ball, one big glowing number that counts up in pale blue and turns gold, rings, dot grids,
a tipping scale, tiny labels, Arabic under the English.

## How it works
A style gets a **kit**: drawing functions in JavaScript that the strong model (`claude-opus-5-5`) writes after seeing the reel.
- `back(p, t, r)` the ground all through the reel; `words(p, t, w)` the narrator's words; `page(p, t, name)` the page's
  handle; and one function `name(p, t, d)` for each kind of picture, all filled from one fixed set of boxes.
- The code is never trusted: `kit/safe.ts` parses it (acorn), allows only plain code and renames every name.
- `kit/pen.ts` is the pen `p`. `kit/play.ts` draws one frame. `kit/KitView.tsx` is the page. `kit/check.ts` with
  `render/kit-check.mjs` tries every part without a browser and finds errors, text off screen, too small or under the words.
- `props.direction.kit` (type `ReelKit` in `kit/types.ts`) makes `DesignedReel` draw the whole reel with the kit.

## State (1 January, 20:30)
- [x] Built and merged (PR 265), and on the laptop.
- [x] First paid try on the gold numbers reel (19:44): failed. The app gave the AI three minutes to write the parts, asked again from
      the start, and the Claude credit ran out. Style `good-55bddfe4cd` keeps what was paid for (looking and listening, 4p).
- [x] Fix: long answers arrive piece by piece, are sent once, and a lost answer counts at its most (`providers/llm.py`, `LONG`).
- [x] Second paid try (20:10): worked, 57p in all with the 4p of the first. Clearly closer, not ready to post.
- [x] Free fixes from it: texts that nearly touch are moved apart by the pen, lining figures in every font, a paid part is never thrown
      away because another one is broken.
- [x] Mahi said yes (20:37) to correcting the rest of this one style by hand, free: finer swirl, glow, double gold shape, whole headline.
      `POST /copied-styles/{id}/parts` saves corrected parts, tried like the AI's own. The AI's kit stays in `kit-before-corrections.json`.
- [x] Mahi said yes (20:51) to building that checking into the app for every style: `studio/lookdiff.py` measures glow, colours, thickness,
      size, fine detail and how words come in, free. The numbers and close-ups go to the AI before it writes and each time it compares.
      It holds nothing of the gold style. Not proven with the real AI: that needs a paid good copy of another reel, which Mahi hasn't approved.
- No paid call is approved.

## Rules
Never skip or weaken a test. No wind or whoosh sounds, no computer-made music. Good copies are for the kinds `lines`, `drawn`
and `screen`; filmed reels stop as today. Handles, words, logos and brands of the uploaded reel never end up in a style.
Tests: `cd packages/factory && PYTHONPATH=src python -m pytest -q tests/test_copycat.py tests/test_kits.py`, `ruff check <files>`;
`cd packages/reel-templates && npx tsc --noEmit -p . && npx vitest run src/designed`.

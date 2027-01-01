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

## State (1 January, 19:31)
- [x] Everything is built: `kit/*`, `reels/kits.py`, `studio/kitmaker.py`, the seams, the 60p purse, the two options on the page, tests.
- [x] Tried free on the gold numbers video with a stand-in kit: whole job ran and drew in 90 seconds.
- [ ] Pull request to main: all checks green, then merge (Claude; Mahi wants Claude to merge).
- [ ] Paid test on the gold numbers reel, 60p at most, on the laptop. **Claude only.** No paid AI calls by anybody else.
      What is unknown until then: how good the parts are that the real AI writes, and what they cost.

## Rules
Never skip or weaken a test. No wind or whoosh sounds, no computer-made music. Good copies are for the kinds `lines`, `drawn`
and `screen`; filmed reels stop as today. Handles, words, logos and brands of the uploaded reel never end up in a style.
Tests: `cd packages/factory && PYTHONPATH=src python -m pytest -q tests/test_copycat.py tests/test_kits.py`, `ruff check <files>`;
`cd packages/reel-templates && npx tsc --noEmit -p . && npx vitest run src/designed`.

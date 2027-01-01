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

## State
- [x] `packages/reel-templates/src/designed/kit/*`, `render/kit-check.mjs`, Amiri font for Arabic. Type check passes, not run yet.
- [ ] `reels/kits.py`: the form the planner fills for each reel (kind, from_words, lands_words, value, label, note, also, items),
      its instructions made from the kit, and `to_document` (times from the narrator's words; `shows` and `says` in seconds of
      the reel; scenes keep a `neon` layer with pages so `neon.calm`, `cover_at` and `cues` still work).
- [ ] `studio/kitmaker.py`: write the kit, run kit-check, draw the example, compare with the original, correct while money is left.
      Example scenes show the same kinds of scenes as the reel. Finished steps are kept, so trying again never pays twice.
      If no usable kit comes out, the style falls back to the cheap look and says so.
- [ ] Seams: `reels/copied.py` (`drawing`, `for_brief`), `reels/design.py` (every `_glows` branch), `reels/telling.py`
      (what can be shown comes from the kit, not from glowing lines), `spend.py` (own 60p purse for a good copy; cheap stays 15p).
- [ ] Web: two choices in `apps/web/app/(lab)/styles/styles-view.tsx`, `lib/studio.ts`.
- [ ] Tests: `packages/factory/tests/test_kits.py`, `kit/safe.test.ts`, `kit/check.test.ts`, `styles-view.test.tsx`.
- [ ] Paid test on the gold numbers reel, 60p at most. **Claude only.** No paid AI calls by anybody else.

## Rules
Never skip or weaken a test. No wind or whoosh sounds, no computer-made music. Good copies are for the kinds `lines`, `drawn`
and `screen`; filmed reels stop as today. Handles, words, logos and brands of the uploaded reel never end up in a style.
Tests: `cd packages/factory && PYTHONPATH=src python -m pytest -q tests/test_copycat.py tests/test_kits.py`, `ruff check <files>`;
`cd packages/reel-templates && npx tsc --noEmit -p . && npx vitest run src/designed`.

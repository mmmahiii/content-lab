# Overnight factory checks

Interim update at 02:47 London time, 16 December 2026. [PR #72](https://github.com/mmmahiii/content-lab/pull/72) started from PR #71 at `6ae077a`.

1. All three kitchen formats made playable vertical videos with sound and captions.
2. **Check pictures before posting.** The tomato animation opened on toast from an earlier recipe. The automatic checks missed it.
3. The three kitchen videos cost 5.59p for text, 2.87p for animation and 5.57p for real-life style. Reusing pictures lowered the cost.
4. Claude took over when I chose ChatGPT without a key. The real-life format used moving pictures without a Pexels key. Neither path showed an error.
5. The factory installed and started. All 135 original tests passed in 14 minutes 49 seconds. I also checked a clean install, which passed 40 provider, key, Eyes and Studio tests.

## What I tested

I used a private test database and ran one render at a time. The Cloud keys have different names from the ones the app expects, so I mapped them just for the run. Nothing was posted. I used the factory's own sound effects with no music.

| Kitchen test | Time to make | Video | New pictures | Cost from usage | Result |
| --- | ---: | ---: | ---: | ---: | --- |
| Lemon toast, first try | 17s | None | 0 | 0.1395p for the plan | Gemini unavailable |
| Lemon toast, text retry | 108s | 13.8s | 2 | 5.5867p | Passed |
| Tomato sauce, animation | 100s | 9.0s | 1 | 2.8656p | Wrong opening picture |
| Roast potatoes, real-life | 87s | 10.7s | 2 | 5.5662p | Passed |

I checked the actual MP4 files with ffprobe. All three were 1080 × 1920 H.264 with AAC audio. I checked the captions on sample frames, all three caption options per reel, the covers and the contents of the download packages. The written quality checks passed for all three. Haiku provided picture framing and sound suggestions.

## Spending

[Call log](docs/qa/provider-calls.csv) through request 22. The provider counts came to 14.4131p at the factory's prices and £0.79 per US dollar. Gemini returned a temporary 503 error with no usage on the first try. I kept a further 3.7p aside in case of a charge. I set a £1.50 ceiling for the test run to leave room under £2 and counted every picture towards its reel's 10p.

## For Claude

- The first failed reel showed 0p on the reel itself. Its spend entries correctly included 0.1395p for planning. Show earlier charges even if a later step fails.
- The starter picture rule in `reels/line.py` can move a purchase to `SETUP` once a reel runs out of room. At the default price, four new pictures cost at least 10.62p before any writing. This is a potential extra charge. The QA run blocks it.
- The planner returned an empty dish for the tomato opening. The asset matcher picked toast because the kitchen and mood matched. Populate the dish for every food shot that shows ingredients.

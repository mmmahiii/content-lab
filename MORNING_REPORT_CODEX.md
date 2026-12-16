# Overnight factory checks

Overnight results with a follow-up after 07:30 London time, 16 December 2026. [PR #72](https://github.com/mmmahiii/content-lab/pull/72) started from PR #71 at `6ae077a`.

1. **Check pictures before posting.** All seven requested single videos played. I fixed two causes of wrong pictures after finding toast in a tomato recipe, lemon in pea soup and food on both comics pages.
2. **Two of ten videos finished in the live batch.** Gemini was overloaded. All ten plans were different and the queue stayed up. All ten plans exported offline with stand-in pictures.
3. **Eyes now works with Haiku.** After a fix, all 30 test hooks were read correctly. Learn changed the next ten openings. A hundred similar screenshots would take about 2½ minutes and cost 4p.
4. **The estimated bill is 36.66p.** I allowed another 55.50p for failed image requests as a precaution. Even together that is about 92.16p of the £2 maximum. No live job reached 10p.
5. **Keep Nano Banana 2 Lite selected.** A simulated Pro picture went over 10p while the reel showed £0. Nine real failed jobs also showed £0 despite 6.73p in the spending history.

## Follow-up on PR #72

The cloud session stopped before the planned morning handover. The local factory suite passed 154 tests. Five later checks passed separately. I stopped a stalled FFmpeg process in the wider editing suite on resumption. The extra template sweep did not run.

[The failed GitHub check](https://github.com/mmmahiii/content-lab/actions/runs/49727325547/job/153184867720) caught a second picture purchase for an animation with no cast. I reproduced it on the tested merge. Claude fixed the extra purchase in `bc6e1fe`. All three kitchen formats passed offline against `07e6b63`. The test now also checks that the request contains no reference picture.

The spending and picture findings below describe the original run. Claude has since changed starter limits, failed reel totals, dish tags and token recording on PR #71. No additional paid calls were made to retest those changes.

## What worked

I used a separate test database, ran one render at a time and posted nothing. The Cloud keys used different environment names, so I mapped them privately for the run. The factory installed, started and passed all 135 original tests in 14 minutes 49 seconds. A second clean install passed 40 provider, key, Eyes and Studio tests.

All nine finished MP4s, including both batch successes, were 1080 × 1920 H.264 with AAC audio. I used ffprobe and checked sound levels, caption files, on-screen text, the cover, the download package and the app's quality checks. The soundtrack used effects with no music. The picture checks below include my own review of sample frames.

| Page and format | Time to make | Video | New pictures | Cost from usage | Result |
| --- | ---: | ---: | ---: | ---: | --- |
| Kitchen text, first try | 17s | None | 0 | 0.1395p | Gemini unavailable |
| Kitchen text, lemon toast retry | 108s | 13.8s | 2 | 5.5867p | Passed |
| Kitchen animation, tomato sauce | 100s | 9.0s | 1 | 2.8656p | Wrong opening picture |
| Kitchen real-life, roast potatoes | 87s | 10.7s | 2 | 5.5662p | Moving pictures worked |
| Basil, kitchen text | 106s | 14.6s | 0 | 0.2551p | Wrong pictures, voice warning |
| Nova, visionary animation | 124s | 11.5s | 2 | 5.5159p | Empty room instead of inventor, long hook warning |
| Pip, Marvel text | 77s | 10.0s | 1 | 2.8523p | Pasta behind comic storage advice |
| Pip, DC text | 90s | 11.7s | 1 | 2.8442p | Food behind comic storage advice |

Choosing ChatGPT without an OpenAI key showed a clear explanation and switched to Claude. Haiku wrote Basil's next reel. Without Pexels, the potato reel used camera movement and picture effects without an error. Neither absent provider was called. Haiku returned 16 framing responses and seven sets of sound suggestions covering 11 picture inputs. Gemini returned 12 new images.

## What I fixed

The picture maker had treated every faceless page as a cooking page. It now asks for the requested subject and respects illustrated styles. The matcher skips unreviewed comic pictures made with the old cooking prompt. When a kitchen shot lacks a dish name it now requires the same full shot description to reuse a picture. That can mean buying a new image or stopping at the limit. On a copy of the test library the matcher rejected all five wrong choices. I did not pay to regenerate those videos.

Eyes checks all the pictures in each upload before charging for any of them. A damaged JPEG at the end of a group now stops that upload. The API explains the 20-picture limit, recognises repeat uploads from older Windows libraries and ignores a second click during a read.

Settings used to ask a separate Gemini text model for a short answer whenever it checked the keys. It now looks up the selected picture model for free. Provider errors give guidance without copying private request details. In a test with a simulated refusal, the app saved an input picture as a new one and counted a purchase. I fixed that too. No reference pictures were used in the live Gemini requests.

## Learning

Claude initially refused the screenshot form because it was too complex. I made the response fields predictable and kept blank values for missing details. The same screenshot then passed. The 30 synthetic images were ten each for cooking, Marvel and DC. Eyes matched all 30 hooks, topics and view counts. A duplicate did not trigger another call.

Successful reading took 44.3 seconds and cost 1.1984p. A hundred would take about 148 seconds and cost 3.99p at this rate. Reads ran one at a time with about 4,065 input tokens each. Listing the 30 results took 8 milliseconds. Learn for both NPCs added 9.2 seconds and 0.0606p.

Before Learn, the same topic returned built-in angles. Afterwards Basil counted ten cooking examples, six of them lists. The preview and queued batch both assigned four list openings out of ten, with seven familiar shapes and three experiments overall. Pip used the 20 comics examples. Nova's angles stayed unchanged. This confirms that examples affect the plan. It tells us nothing yet about what real viewers will like.

I also sent 100 new screenshots twice in overlapping uploads with simulated readers. Eyes ran exactly 100 reads and kept all 100 results. The updated version of Learn counted 50 for Basil, 50 for Pip and none for Nova. This tested duplicate handling at no cost.

## Batch and spending

The topic was crispy potatoes on a budget. Ten different hooks, ten templates and ten different shot plans went through the API in 8 minutes 55 seconds. The two completed reels used different pictures and cuts. Only three of four requested list openings actually read like lists. The two completed videos were 15.0s and 10.8s. Peak combined memory was about 1.15 GiB on an 8 GiB machine. The batch used 321 seconds of CPU time, averaging 0.60 of one core.

Gemini returned 14 busy errors in the batch. To protect the budget I allowed only one retry per image and held back 3.7p for each uncertain request. This prevented four further attempts. The batch used 9.7741p plus at most 51.8p reserved in this calculation. The preview had estimated 36p for ten completed videos.

I replayed the same ten plans through the factory offline with spending switched off. **All ten exported in 14 minutes 56 seconds** with audio, captions and download packages. They ran for 10–15 seconds each. All ten had different hooks, templates, cuts and sampled frames. One pair shared the same picture sequence. The app correctly held back all ten because the pictures were stand-ins. Peak memory was 1.58 GiB and average CPU use was 1.67 of two cores. This checks the queue and rendering. It does not establish that ten live videos will complete.

### Cost per finished video

| Type | Finished | Mean from usage | Mean in spending history | Range |
| --- | ---: | ---: | ---: | ---: |
| Text | 4 | 2.8846p | 2.8846p | 0.26–5.59p |
| Animation | 2 | 4.1907p | 4.1908p | 2.87–5.52p |
| Real-life style | 3 | 2.9154p | 2.9154p | 0.32–5.57p |

These are small samples. They include reels that used the wrong pictures and exclude failed jobs. A new picture typically cost 2.66p. The most expensive reel was 5.59p. Even counting the precaution for each unsuccessful image request, the largest individual total was 7.58p. [All 18 attempts](docs/qa/reels.csv) show what the app recorded alongside the independent calculation.

[All 102 generation requests](docs/qa/provider-calls.csv) include 85 responses with usage, 15 Gemini service errors and two rejected Eyes requests. I calculated each price from the provider's counts at the factory rates and £0.79 per US dollar. The result was £0.3665855565 against £0.366588 in the spend table. The tiny difference is rounding. These estimates have not been checked against invoices. I set a £1.50 ceiling and counted any starter pictures towards the 10p per reel.

I priced a new picture at $0.0336 plus $0.25 per million input tokens and $1.50 per million labelled thinking or extra text tokens. Haiku cost $0.10 per million input and $0.50 per million output tokens. No cache charges were reported. Free model lookups were separate.

### Can the 10p limit be trusted?

The normal factory can charge a picture to a page when the reel has no room left. I tested this on fresh pages with simulated replies and a 10p limit. No money changed hands in these checks. The figures cover pictures alone.

| Model and pictures requested | Charged to reel | Charged to page | Combined |
| --- | ---: | ---: | ---: |
| Nano Banana 2 Lite, four backgrounds | 7.98p | 0p | 7.98p, fourth stopped |
| Nano Banana 2 Lite, three backgrounds and a scene | 7.98p | 2.66p | 10.64p |
| Nano Banana 2, two backgrounds | 5.30p | 5.30p | 10.61p |
| Nano Banana Pro, one background | 0p | 10.63p | 10.63p |

I used 250 input tokens per picture and no thinking tokens. Each column is rounded separately. The mixed example tests a custom combination. I found no built-in template asking for those four new pictures together.

## Automated checks

I added tests that simulate the paid responses while exercising the real factory, including short video exports, sound, captions and the spending history. [Factory tests on GitHub](https://github.com/mmmahiii/content-lab/actions/runs/49723597503) passed on the first run. They now run without keys on relevant pull requests and changes to main.

In a separate copy of PR #71 at `001ba57`, the 61 web tests, 50 reel template tests, web lint and both TypeScript checks passed. The optional browser render was skipped during the factory renders.

## What still needs work

Gemini can be too busy to supply a whole batch. The spending history is more reliable than the £0 shown on failed videos. Videos already made keep their original pictures. When I reopened the test library with the latest PR #71, it also kept four older animation templates that drop the main character.

## What Mahi should do

Keep **Claude Haiku** and **Nano Banana 2 Lite** selected. Wait for the starter image fix before running unattended batches. For now, make one reel at a time, check its pictures and captions before posting and avoid the older Nova templates. There is no need to add OpenAI or Pexels keys for these checks.

For a free key check on Windows, open PowerShell in the Content Lab folder and run `.venv/Scripts/python.exe scripts/smoke_real_keys.py`. On Mac or Linux use `.venv/bin/python scripts/smoke_real_keys.py`. Both lookups passed here. They confirm model access without checking image quota or buying anything.

## For Claude

- Gemini returned 5,310 more output tokens than it labelled as image tokens across 12 pictures, with zero labelled thinking tokens. Check the invoice before treating these as billable. They would add 0.63p at the text rate. Save the token breakdown with spend entries, which currently store just the picture count and price.
- Include the calls made before a failure in the reel's cost. The eight unfinished batch jobs cost 6.5942p and the original kitchen failure cost 0.1395p. Their reels all said £0. Separate Eyes and Learn charges from reel spend.
- In `ReelLine._paid_by`, include starter pictures in the 10p job check even if the page pays. The separate QA guard counted both. The table above reproduces the gap by calling `_resolve_or_make` on a new page with distinct dish tags and mocked Gemini responses.
- Populate the dish for every shot showing food. The first tomato shot and all five pea soup shots had no dish. The scorer matched the kitchen and mood instead.
- Nova lost the inventor building a lamp. PR #71 at `001ba57` changed the new cartoon templates. On a copy of the live test library, `ensure_demo_templates` still skipped the existing ones. Nine beats in TPL_052 through TPL_055 kept `background_only` instead of `scene_still`. Update unchanged built-in copies on upgrade and preserve personal edits.
- The original Learn reports credited each NPC with all 30 screenshots. I checked the same 30 readings against `001ba57` offline, with fresh NPC memories. Basil correctly counted 10, Nova 0 and Pip 20. This part is fixed on PR #71.

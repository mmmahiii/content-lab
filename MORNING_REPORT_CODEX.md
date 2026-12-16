# Overnight factory checks

Interim results at 05:02 London time, 16 December 2026. [PR #72](https://github.com/mmmahiii/content-lab/pull/72) started from PR #71 at `6ae077a`.

1. **Check pictures before posting.** All seven requested single videos played, but the system approved toast for a tomato recipe, lemon for pea soup and food for both comics pages.
2. **Two of ten videos finished in the live batch.** Gemini was overloaded. All ten plans were different and the queue stayed up. I am replaying those exact plans offline to check the renderer separately.
3. **Eyes now works with Haiku.** After a fix, all 30 test hooks were read correctly. Learn changed the next ten openings. A hundred similar screenshots would take about 2½ minutes and cost 4p.
4. **Reported usage cost 36.66p.** I allowed another 55.50p for failed image requests as a precaution. Even together that is about 92.16p of the £2 maximum. No job reached 10p.
5. **Two separate cost displays disagree.** The spend table captured successful calls, but nine failed reels showed £0 despite 6.73p of work already paid for.

## What worked

I used a separate test database, ran one render at a time and posted nothing. The Cloud keys used different environment names, so I mapped them privately for the run. The factory installed, started and passed all 135 original tests in 14 minutes 49 seconds. A second clean install passed 40 provider, key, Eyes and Studio tests.

Every finished MP4 was 1080 × 1920 H.264 with AAC audio. I used ffprobe and checked sound levels, caption files, on-screen text, the cover, the download package and the app's quality checks. The soundtrack used effects with no music. The picture checks below include my own review of sample frames.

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

Choosing ChatGPT without an OpenAI key showed a clear explanation and switched to Claude. Haiku wrote Basil's next reel. Without Pexels, the potato reel used camera movement and picture effects without an error. Neither absent provider was called. Haiku returned 16 framing responses and seven sets of sound suggestions across the live run.

## Learning

Claude initially refused the screenshot form because it was too complex. I made the response fields predictable and kept blank values for missing details. The same screenshot then passed. The 30 synthetic images were ten each for cooking, Marvel and DC. Eyes matched all 30 hooks, topics and view counts. A duplicate did not trigger another call.

Successful reading took 44.3 seconds and cost 1.1984p. A hundred would take about 148 seconds and cost 3.99p at this rate. Reads ran one at a time with about 4,065 input tokens each. Listing the 30 results took 8 milliseconds. Learn for both NPCs added 9.2 seconds and 0.0606p.

Before Learn, the same topic returned built-in angles. Afterwards Basil counted ten cooking examples, six of them lists. The preview and queued batch both assigned four list openings out of ten, with seven familiar shapes and three experiments overall. Pip used the 20 comics examples. Nova's angles stayed unchanged. These are synthetic preferences, not proof that viewers will like them.

## Batch and spending

The topic was crispy potatoes on a budget. Ten different hooks, ten templates and ten separate angles went through the API in 8 minutes 55 seconds. The two completed videos were 15.0s and 10.8s. Peak combined memory was about 1.15 GiB on an 8 GiB machine. The batch used 321 seconds of CPU time, averaging 0.60 of one core.

Gemini returned 14 busy errors in the batch. To protect the budget I allowed only one retry per image and held back 3.7p for each uncertain request. This prevented four further attempts. The batch used 9.7741p plus at most 51.8p reserved in this calculation. The preview had estimated 36p for ten completed videos.

[All 102 generation requests](docs/qa/provider-calls.csv) include 85 responses with usage, 15 Gemini service errors and two rejected Eyes requests. I calculated each price from the provider's counts at the factory rates and £0.79 per US dollar. The result was £0.3665855565 against £0.366588 in the spend table. The tiny difference is rounding. This is a usage estimate, not a provider invoice. I set a £1.50 ceiling and counted any starter pictures towards the 10p per reel.

## What Mahi should do

Review every opening picture and caption before posting. Keep batches small until Gemini is reliable. There is no need to add OpenAI or Pexels keys for these checks.

## For Claude

- Include the calls made before a failure in the reel's cost. The eight unfinished batch jobs cost 6.5942p and the original kitchen failure cost 0.1395p. Their reels all said £0. Separate Eyes and Learn charges from reel spend.
- Keep starter pictures inside the job limit. The starter rule can move costs to a page once the reel runs out of room. Four new images alone cost at least 10.62p. The QA run prevented this.
- Populate the dish for every shot showing food. The first tomato shot and all five pea soup shots had no dish. The scorer matched the kitchen and mood instead.
- Nova's plan described an inventor building a lamp. The background-only route sent just the setting to the image maker. Pass the action and subject too. Learn reports also show both NPCs 30 new screenshots even though the relevant counts are ten and twenty.

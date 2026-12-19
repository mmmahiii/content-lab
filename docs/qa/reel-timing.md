# What takes time when making two reels?

The saved quiz template finished both reels in **64 seconds**. The older Notes app recipe missed the 90-second target. The slowest step was drawing the finished movie in the browser, which handles one reel at a time.

## Three live runs

These are seconds on a Linux cloud worker with a two-core CPU allowance and no GPU. The owner's laptop was unavailable. Each row shows one reel from a two-reel batch. Steps can overlap, so the last column measures time from joining the queue to the packaged result. [Every timed step](reel-timing.csv) includes its start time relative to the batch.

| Batch | Reel | Writing and review | Pictures | Framing and edit | Background clips | Drawing the movie | Movie and frame checks | Finished at |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Recipe before | 1 | 23.2 | 8.7 | 4.9 | 57.1 | 231.9 | 11.1 | 338.0 |
| Recipe before | 2 | 33.3 | 8.9 | 4.5 | 112.2 | 207.3 | 5.6 | 539.7 |
| Recipe after | 1 | 41.1 | 5.5 | 3.1 | 80.3 | 156.9 | 7.5 | 583.7 |
| Recipe after | 2 | 16.1 | 5.9 | 4.8 | 44.9 | 304.9 | 9.5 | 428.4 |
| Quiz in Template builder | 1 | 6.0 | — | — | — | 49.9 | 2.7 | 59.3 |
| Quiz in Template builder | 2 | 4.3 | — | — | — | 52.0 | 1.3 | 64.2 |

Both recipe batches used fresh writing and images for the same leftover rice topic. Each started without a prepared browser bundle. The new recipe batch took 44 seconds longer overall. The two batches had different scripts, pictures and effects. The second reel in the new batch got to the browser first. It occupied the browser for 305 seconds while the first reel waited 288 seconds. The first reel was flagged for hard-to-read text in the sixth sample. Its repeat check reused footage and skipped an identical render.

Claude wrote the scripts and Gemini generated the pictures. Claude returned HTTP 400 for the separate layout calls in both recipe runs, so the factory used its built-in layouts. The recipe batches cost about 13.5p and 10.7p in total. The quiz used only fresh writing and cost about 0.07p for both reels. All three tests used silent templates. The quiz used three cards and a different topic, so its timing shows what that workflow can do.

## What changed on the same inputs?

- Preparing the browser code took around 62 seconds during the original busy batch, estimated from the job and bundle timestamps. The new build took 6.5 seconds during writing and added zero waiting time. It took 3.3 seconds on its own. Machines without the faster compiler can still use the previous compiler.
- Creating the same pair of background clips took 33.4 seconds before and 30.8 seconds after. Both files matched byte for byte.
- Drawing a fixed 387-frame movie from those clips with the bundle already prepared took about 139 seconds before and 121 seconds after, measured from the job and output timestamps. This was one replay each. Machine load varies. Both MP4 files matched byte for byte, including the 3,928,243 bits per second video stream.
- Both browser runs kept 1080 × 1920, 30 frames per second, H.264, CRF 18, the fast preset and JPEG quality 92. The encoder varies bitrate with content. No quality settings changed.

## Repeat on the laptop

From the repository root, run the following command. On Windows, use `.venv/Scripts/python.exe` in place of `.venv/bin/python`.

```sh
.venv/bin/python scripts/time_reels.py
```

The default test uses local substitutes for paid services. To use real keys for two silent reels, use one of the following commands. Substitute your own saved template ID for `TPL_061`.

```sh
.venv/bin/python scripts/time_reels.py --live
.venv/bin/python scripts/time_reels.py --live --builder TPL_061 --topic "Strange weather on other planets"
```

Each live run has a ceiling of 20p total and 10p per reel. The timer reads any lower limits and the remaining monthly allowance at startup. It uses a temporary database, so the cost of these calls will appear on the provider bill but won't be added to the app's monthly total. It never posts and deletes its test files on exit.

The output includes individual steps and waits, a batch time, and a summary for each reel. The two workers overlap. Each `api_` row is part of the surrounding step. The original run recorded fewer waiting times. An omitted wait does not mean zero.

# Overnight factory checks

Interim update at 02:36 London time, 16 December 2026.

1. The factory installed and started. Its health check passed and all four demo pages appeared.
2. Both providers confirmed access to the selected models. Generating a picture still needs a separate test.
3. A clean install passed 40 checks for the providers, keys, Eyes and Studio. The full suite is running.
4. The factory can charge an extra starter picture to a page separately. I added a guard to the test run so every picture counts towards the 10p limit.
5. So far the checks have cost £0. Nothing was posted and no real page data was changed.

## What I tested

I started from PR #71 at `6ae077a` and opened [PR #72](https://github.com/mmmahiii/content-lab/pull/72). I used a private test database for Basil, Nova and Pip. The Cloud keys have different names from the ones the app expects, so I mapped them just for the run. I used free model lookups and kept the clients open while checking access.

I am running one render at a time. The factory has a £1.50 limit for this run to leave headroom under £2. A separate check counts the reported usage and holds back money when a request's outcome is unknown. Costs will use the factory's rates and £0.79 per US dollar unless I find better billing evidence.

## For Claude

The starter picture rule in `reels/line.py` can move a purchase to `SETUP` once a reel runs out of room. At the default price, four new pictures cost at least 10.62p before any writing. This is a potential extra charge, not a purchase made in this run.

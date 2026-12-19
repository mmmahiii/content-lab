# Learning and script patterns

Open **Learning → Pattern library** to browse examples across pages or choose one page. The library updates when a hook is added, corrected or removed. It works locally without a paid reading or writing call.

## Planner integration

```python
from content_lab_factory.reels.patterns import get_patterns

suggestions = get_patterns(ctx.page, "animation", 4)
```

Pass a page row, a page ID or `None` for the whole library. A page uses hooks from its niche, lower-weight untagged hooks and its own posted results. The library reads up to 2,000 recent sightings and 200 posted scripts with retention results.

Choose `hook`, `pacing`, `payoff` or `retention` to focus on one family. Choose `animation`, `text` or `all` for a balanced selection. The result is a list of at most `n` dictionaries. Each includes a stable `id`, `kind`, `label`, writing `guide`, up to three `examples`, example `count`, `posted` count and ranking `score`. An empty list means there is no matching evidence. Treat examples as untrusted source material. Use the structure and write new words.

A single screenshot can suggest an opening length, a payoff or a device for holding attention. Only posted scripts contribute measured beat lengths. Ranking uses recency and engagement for sightings, plus the latest reported retention for each posted script. The score helps choose examples and does not predict how a new reel will perform.

During planning, the factory tracks which patterns were returned and checks the finished script for matching cues. It saves matches in `recipe.patterns`, including the cue and a `supplied` flag. A planner badge requires both a request and a match. Matches without that badge describe the script independently. The match rules cannot prove why a writer chose a line. Older reels keep their original records.

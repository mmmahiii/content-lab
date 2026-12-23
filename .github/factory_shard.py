"""Split the complete pytest collection identically on every xdist worker."""
import hashlib
import os
from pathlib import Path

import pytest

# Approximate seconds from Actions job 158778745632. Spread expensive renders
# first, then distribute the remaining tests (including new ones) by count.
SECONDS = {
    "test_cooking_reel_uses_video_and_says_so": 54,
    "test_narrated_reel_is_timed_to_the_voice": 49,
    "test_failed_voice_leaves_reel_unnarrated": 49,
    "test_a_still_or_voiceless_animation_is_never_ready": 40,
    "test_reel_never_goes_over_its_limit": 32,
    "test_designed_render_failure_requires_review": 28,
    "test_still_pictures_never_use_video_or_music": 25,
    "test_a_reel_the_art_director_missed_is_never_ready": 23,
    "test_picture_reel_is_made_with_pictures_and_keeps_fixed_words": 22,
    "test_pilot_day_post_and_results": 20,
}


@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(items):
    shard = int(os.environ["SHARD"])
    loads = [0, 0, 0]
    plan = []
    selected = []
    for item in sorted(items, key=lambda t: -SECONDS.get(t.name, 1)):
        target = loads.index(min(loads))
        loads[target] += SECONDS.get(item.name, 1)
        if target == shard:
            selected.append(item)
        plan.append((target, item.nodeid))

    # Cross-machine agreement complements xdist's within-machine check.
    if os.getenv("PYTEST_XDIST_WORKER", "gw0") == "gw0":
        digest = hashlib.sha256(repr(plan).encode()).hexdigest()
        Path(os.environ["PLAN_FILE"]).write_text(digest)
    items[:] = selected

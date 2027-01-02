# Reels that tell what was typed, and the saved Quran

Asked for by the owner on 2 January 2027. Three parts, done in this order. No paid calls are approved.

1. **"What's it about?" decides the reel** (done): `reels/asked.py`. A brief of 8 words or more skips the
   idea pool, every script is compared with it (`asked.compare`) in the review and again before its facts are
   looked up, a missing point is written back in, and the facts check may reword the owner's point but never cut it.
   Tests: `tests/test_asked.py`.
2. **The Quran in Arabic** (to do): add the Arabic text to `faith.FILES`, use it as the only source of Arabic shown as a
   verse (`reels/kits.py`, the `also` fields), and answer verse counts and last letters from it.
3. **Hadith by meaning** (to do): a fair paraphrase passes the facts check; words in quotation marks must still be real.

Leave REEL_0116 as it is. Reposts are handled elsewhere.

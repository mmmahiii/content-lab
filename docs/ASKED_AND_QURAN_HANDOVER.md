# Reels that tell what was typed, and the saved Quran

Asked for by the owner on 2 January 2027. Three parts, done in this order. No paid calls are approved.

1. **"What's it about?" decides the reel** (done): `reels/asked.py`. A brief of 8 words or more skips the
   idea pool, every script is compared with it (`asked.compare`) in the review and again before its facts are
   looked up, a missing point is written back in, and the facts check may reword the owner's point but never cut it.
   Tests: `tests/test_asked.py`.
2. **The Quran in Arabic** (done): `reels/quran.py`, fetched and kept by `faith.texts` (Tanzil's text, pinned by SHA-256).
   It counts a surah's verses and the letter each ends in, for the writer (`faith.notes`) and the facts check
   (`Texts.counted`). Beside a line about the Quran, a style with Arabic shows the saved verse or nothing
   (`faith.real_arabic`, called from `design._glowing`). Tests: `tests/test_quran.py`.
3. **Hadith by meaning** (done): the rules in `faith.RULES`, `faith.FIND` and `faith.JUDGE`. A fair retelling passes; words in
   quotation marks must still be real, and a changed point, promise or ruling doesn't pass.

Not proven: none of this has run with the paid AI. Leave REEL_0116 as it is. Reposts are handled elsewhere.

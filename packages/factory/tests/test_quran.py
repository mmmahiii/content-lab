"""What the saved Quran answers by itself (reels/quran.py), and its Arabic on screen."""

from types import SimpleNamespace

import pytest
from test_facts import Writer
from test_faith import PAGE, books, check, ruled, says  # noqa: F401

from content_lab_factory.reels import design, faith, kits, quran

NUN, MIM, SAD = "يَعْمَلُونَ", "الْحَكِيمُ ۖ", "مَرْصُوصٌ"
SAFF = {n: MIM if n in (1, 10, 12) else SAD if n == 4 else NUN for n in range(1, 15)}


@pytest.fixture()
def saff():
    opening = "بِسْمِ اللَّهِ الرَّحْمَٰنِ الرَّحِيمِ "
    rows = [{"chapter": 61, "verse": n, "text": (opening if n == 1 else "") + t} for n, t in SAFF.items()]
    return faith.Texts(
        [faith.Passage(f"Quran 61:{n}", "Allah loves those who fight in a row, a structure joined firmly" if n == 4 else f"verse {n}") for n in SAFF],
        quran.Arabic.of(rows),
    )  # fmt: skip


@pytest.mark.parametrize(
    ("text", "surahs"),
    [
        ("every verse in surah Saf that ends in a sun letter", [61]), ("As-Saff has 14", [61]), ("Surah Al Imran", [3]),
        ("surah Yaseen and Surah Ya-Sin", [36]), ("chapter 61", [61]), ("surah al-kahf on friday", [18]),
        ("surahs are long", []), ("cook it al-dente", []), ("surah 200", []), ("the yusuf I know", []),
    ],
)  # fmt: skip
def test_a_surah_is_known_however_its_name_is_typed(text, surahs):
    assert quran.named(text) == surahs


def test_every_surah_has_a_name_of_its_own():
    assert len(quran.NAMES) == 114 and all(quran.named(f"surah {n}") == [i] for i, n in enumerate(quran.NAMES, 1))


def test_the_endings_are_counted(saff):
    told = saff.arabic.about(61)
    assert "has 14 verses" in told and "10 of its 14 verses end in the letter nun, a sun letter" in told
    assert "3 of its 14 verses end in the letter mim, a moon letter: verses 1, 10 and 12." in told
    assert "13 of its 14 verses end in nun or mim: all except verse 4." in told
    # The opening line isn't part of the first verse, and pause marks aren't shown.
    assert saff.arabic.shown(61, 1) == "الْحَكِيمُ"


def test_the_writer_gets_the_surah_it_is_asked_about(saff):
    topic = "how the verses in surah Saff that end in mim are about what is beyond creation"
    (notes,) = faith.notes(SimpleNamespace(page=PAGE, brief={"topic": topic}, texts=saff))
    assert "all except verse 4" in notes and "\n4. (sad) Allah loves" in notes


def test_what_is_counted_settles_a_claim_without_a_website(saff):
    line = "13 of the 14 verses in surah As-Saff end in nun or mim"
    writer = Writer(says(line), ruled("true", "13 of its 14 verses end in nun or mim: all except verse 4."))
    _, found = check(saff, writer, [line])
    assert (found.facts[0].status, found.facts[0].source, found.facts[0].url) == ("confirmed", "Quran 61", "https://quran.com/61")
    assert faith.credit(["x"], found) == ["x\n\nSources: Quran 61"]


def test_a_verse_named_by_its_number_is_read(saff):
    assert [p.name for p in saff.verses_of("Verses 4 and 10 differ", "surah As-Saff")] == ["Quran 61:4", "Quran 61:10"]
    assert not saff.verses_of("verse 4", "no surah is named")


def _shown(known, said, also, label=""):
    plan = {"scenes": [{"beat": 0, "also": [also], "pictures": [{"also": label, "items": []}]}]}
    scene = faith.real_arabic(plan, [{"said": said}], known)["scenes"][0]
    assert plan["scenes"][0]["also"] == [also]  # the plan that is kept stays as it was
    return scene["also"][0], scene["pictures"][0]["also"]


def test_arabic_beside_a_verse_is_the_real_one_or_none(saff):
    said = "It says Allah loves those who fight in a row, like a structure joined firmly."
    assert _shown(saff, said, "61:4") == (SAD, "")
    assert _shown(saff, said, "الله يحب الذين يقفون في صف", "الله يحب الصفوف كلها") == ("", "")
    assert _shown(saff, said, "مرصوص", "آية") == (SAD, "آية")  # its real words, with the saved vowel signs
    assert _shown(saff, said, "61:9")[0] == ""  # another verse
    assert _shown(saff, "Ten end the same way.", "عشر منها تنتهي بالطريقة نفسها")[0]
    # A page with no texts of its own never shows a made-up verse either.
    assert _shown(None, said, "61:4") == ("", "") and _shown(None, said, "الله يحب") == ("", "")


def test_every_style_with_arabic_goes_through_it(monkeypatch, saff):
    seen = {}
    monkeypatch.setattr(kits, "to_document", lambda filled, *_: seen.update(filled) or {})
    monkeypatch.setattr(design.neon, "draw_icons", lambda *_a, **_k: {})
    scenes = [{"said": "Verse 4 says so."}]
    filled = {"scenes": [{"beat": 0, "also": ["61:4"], "pictures": []}]}
    design._glowing(filled, scenes, {"line_kit": {"also": "Arabic", "shapes": {}}, "scripture": saff}, None)
    assert seen["scenes"][0]["also"] == [SAD]
    assert "61:4" in kits.told({"also": "Arabic"}) and "61:4" not in kits.told({"also": "French"})

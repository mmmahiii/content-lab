"""A page about Islam: its texts, its facts check, what it never draws, and the page itself."""

import hashlib
import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from test_facts import Writer, shelf

from content_lab_factory import server
from content_lab_factory.providers.llm import NoConnection, WriterUnavailable
from content_lab_factory.reels import design, explain, facts, faith, neon, redo, staging
from content_lab_factory.reels.facts import Claim, Claims, Rewrite, Rewrites, Verdict, Verdicts
from content_lab_factory.reels.planner import PlanContext, draft_plan, plan_prompt, police
from content_lab_factory.reels.spec import SOFT_LUXURY_POV
from content_lab_factory.studio import islam_page, routes
from content_lab_factory.studio.npcs import NpcError

EASE = "For indeed, with hardship [will be] ease"
STRONG = 'Allah\'s Messenger (ﷺ) said, "The strong is the one who controls himself while in anger'
FILES = {
    "quran.json": {"quran": [
        {"chapter": 94, "verse": 5, "text": EASE},
        {"chapter": 37, "verse": 142, "text": "Then the fish swallowed him, while he was blameworthy. Jonah"},
    ]},
    "quran-arabic.json": {"quran": [
        {"chapter": 94, "verse": 5, "text": "فَإِنَّ مَعَ الْعُسْرِ يُسْرًا"},
        {"chapter": 94, "verse": 7, "text": "فَإِذَا فَرَغْتَ فَانْصَبْ"},
        {"chapter": 94, "verse": 8, "text": "وَإِلَىٰ رَبِّكَ فَارْغَبْ"},
    ]},
    "bukhari.json": {"hadiths": [{"hadithnumber": 6114, "arabicnumber": 6114, "text": STRONG}]},
    "muslim.json": {"hadiths": [
        {"hadithnumber": 1, "text": ""},
        {"hadithnumber": 6541, "arabicnumber": "2564.01", "text": "Do not nurse a grudge"},
        {"hadithnumber": 6543, "arabicnumber": "2564.03", "text": "Allah looks to your heart and to your deeds"},
    ]},
}  # fmt: skip
PAGE = {"id": "P", "handle": "@x", "dna": {"niche_tags": ["islam"], "niche": "reminders"}}


@pytest.fixture()
def books(tmp_path, monkeypatch):
    bodies = {n: json.dumps(v).encode() for n, v in FILES.items()}
    monkeypatch.setattr(
        faith, "FILES", {n: (n, hashlib.sha256(b).hexdigest()) for n, b in bodies.items()}
    )
    return faith.texts(tmp_path, download=bodies.__getitem__)


def test_the_texts_are_found_by_reference_and_by_what_they_say(books):
    assert books.get("Quran 94:5").text == "For indeed, with hardship will be ease"
    assert "\n" in books.get("Sahih Muslim 2564").text  # both tellings of one hadith
    assert books.search("a strong man who controls his anger")[0].name == "Sahih al-Bukhari 6114"
    assert books.search("Yunus and the whale")[0].name == "Quran 37:142"  # the translation says Jonah, and fish
    found, missing = books.references("Quran 94:5, Sahih Bukhari, 6114 and 115:1")
    assert [p.name for p in found] == ["Quran 94:5", "Sahih al-Bukhari 6114"] and missing == ["Quran 115:1"]
    assert books.has("“with hardship … ease”") and not books.has("with hustle comes ease")


def test_changed_texts_are_refused_and_no_internet_waits(tmp_path):
    with pytest.raises(faith.TextsDamaged):
        faith.texts(tmp_path / "a", download=lambda _: b"{}")

    def offline(_):
        raise OSError("no route")

    with pytest.raises(NoConnection):
        faith.texts(tmp_path / "b", download=offline)


def check(books, writer, lines):
    return facts.settle(
        writer, list(lines),
        lines_of=lambda item: [facts.Line("said", t) for t in item],
        edit=lambda item, swaps: [swaps.get(t, t) for t in item],
        subject="R", fetch=shelf, texts=books,
    )  # fmt: skip


def says(claim, line=1):
    return Claims(claims=[Claim(line=line, claim=claim, serious=False, look_up=["Amazing Fantasy"])])


def ruled(verdict, words=""):
    return Verdicts(verdicts=[Verdict(claim=1, verdict=verdict, source_words=words, actually="")])


def test_a_verse_is_confirmed_by_the_quran_and_credited(books):
    writer = Writer(says("Allah says that with hardship comes ease"), ruled("true", "with hardship will be ease"))
    _, found = check(books, writer, ["the Quran says that with hardship comes ease"])
    fact = found.facts[0]
    assert (fact.status, fact.source, fact.url) == ("confirmed", "Quran 94:5", "https://quran.com/94/5")
    assert faith.credit(["a hard week?"], found) == ["a hard week?\n\nSources: Quran 94:5 (Saheeh International)"]


@pytest.mark.parametrize("words", ["", "Amazing Fantasy #15 (cover-dated Aug. 1962)"])
def test_a_hadith_known_only_from_memory_or_an_encyclopedia_stops_the_reel(books, words):
    claim = says("The Prophet said that cleanliness is next to godliness")
    same = Rewrites(correct_after_all=[1], rewrites=[])
    writer = Writer(claim, ruled("true", words), same, same)
    _, found = check(books, writer, ["the Prophet said cleanliness is next to godliness"])
    assert [level for level, _ in found.findings()] == ["blocker"]


def test_quotations_with_their_book_in_front_are_found():
    """What REEL_0098 really got back: right in every word, and refused."""

    sources = {
        "Sahih al-Bukhari 2466": ["he went down the well, quenched his thirst and came out. Allah thanked him for that deed and forgave him."],
        "Sahih al-Bukhari 6009": ["So he went down the well (again) and filled his shoe (with water) and held it in his mouth and watered the dog."],
    }
    deed, shoe = "Allah thanked him for that deed and forgave him.", "So he went down the well (again) and filled his shoe (with water)"
    assert facts._source_of(f'Sahih al-Bukhari 2466: "{deed}"', sources) == "Sahih al-Bukhari 2466"
    assert facts._source_of(f'Sahih al-Bukhari 6009: "{shoe}"\nSahih al-Bukhari 2466: “{deed}”', sources) == "Sahih al-Bukhari 6009"
    mars = {"Mars": ["Unlike Mars, Earth is the third planet from the Sun."]}
    assert not facts._source_of("Mars is the third planet from the Sun.", mars)  # its subject is not a label
    assert not facts._source_of('Sahih al-Bukhari 6009: "he carried the dog home and fed it"', sources)
    assert not facts._source_of(f'Sahih al-Bukhari 2466: "{deed}"\nSahih al-Bukhari 6009: "and nobody saw him"', sources)


def test_what_a_prophet_did_needs_the_texts_as_much_as_what_he_said(books):
    for line in ("The Prophet slept for forty days without waking", "Musa built a boat", "Allah's Messenger wept"):
        assert faith.needs_text(line), line
        same = Rewrites(correct_after_all=[], rewrites=[])
        for found in (Claims(claims=[]), says(line)):  # forgotten by the list, or backed by an encyclopedia
            writer = Writer(found, ruled("true", "Amazing Fantasy #15 (cover-dated Aug. 1962)"), same, same)
            assert [x for x, _ in check(books, writer, [line])[1].findings()] == ["blocker"], line
    for line in ("The Prophet’s Mosque was enlarged in 707", "Prophet Muhammad's uncle was a trader", "Baghdad had a great library"):
        assert not faith.needs_text(line), line


def test_invented_quotation_is_caught_without_a_model_and_put_right(books):
    line = "Allah says “I never give you more than a hustler can take”"
    writer = Writer(
        Claims(claims=[]),
        ruled("unsure"),
        Rewrites(correct_after_all=[], rewrites=[Rewrite(line=1, instead="Allah says “with hardship will be ease”")]),
        Claims(claims=[]),
        ruled("true", "with hardship will be ease"),
    )
    after, found = check(books, writer, [line])
    assert after == ["Allah says “with hardship will be ease”"] and not found.findings()
    assert faith.bad_quotes(["he said “this is my own long sentence”"], books) == []


def test_a_line_the_list_forgot_is_looked_up_all_the_same(books):
    same = Rewrites(correct_after_all=[], rewrites=[])
    writer = Writer(Claims(claims=[]), ruled("unsure"), same, same)
    _, found = check(books, writer, ["the Prophet said to always finish your tea"])
    assert [level for level, _ in found.findings()] == ["blocker"]


def test_a_check_that_breaks_stops_the_reel_here_and_only_here(books):
    for texts, level in ((books, "blocker"), (None, "warning")):
        _, found = check(texts, Writer(), ["the Prophet said to always finish your tea"])
        assert not found.checked and [x for x, _ in found.findings()] == [level]


def test_only_an_islam_page_gets_the_rules_and_real_passages(books):
    ctx = PlanContext(page=PAGE, brief={"topic": "controlling anger"}, texts=books)
    prompt = plan_prompt(SOFT_LUXURY_POV, ctx)
    assert faith.RULES in prompt and "Sahih al-Bukhari 6114" in prompt
    other = PlanContext(page={"dna": {"niche": "home cooking"}}, brief={"topic": "anger"})
    assert faith.RULES not in plan_prompt(SOFT_LUXURY_POV, other)


def test_a_long_brief_still_finds_its_passage(books):
    filler = " Keep it calm and short, with a clear first line and nothing that sounds like a lecture." * 6
    for topic in ("a strong man who controls his anger." + filler, filler + " A strong man who controls his anger."):
        found = faith.notes(SimpleNamespace(page=PAGE, brief={"topic": topic}, texts=books))[0]
        assert "Sahih al-Bukhari 6114" in found


def test_nobody_holy_is_drawn():
    document = {
        "cast": [{"name": "the man", "look": "Prophet Musa, white robe"}, {"name": "student", "look": "woman, headscarf"}],
        "scenes": [{"pictures": [
            {"how": "together", "contact": "", "items": [{"kind": "person", "name": "the man"}, {"kind": "person", "name": "student"}]},
            {"how": "one", "items": [{"kind": "thing", "name": "glow", "looks": "silhouette of the Prophet"}]},
            {"how": "one", "items": [{"kind": "thing", "name": "prophet's mosque", "looks": "green dome"}]},
            {"how": "one", "items": [{"kind": "words", "name": "Allah"}]},
        ]}],
    }  # fmt: skip
    gone = faith.cover(document)
    assert gone == ["the man", "glow"] and [m["name"] for m in document["cast"]] == ["student"]
    left = [[i["name"] for i in p["items"]] for p in document["scenes"][0]["pictures"]]
    assert left == [["student"], [], ["prophet's mosque"], ["Allah"]]


def test_the_planner_is_told_and_its_answer_is_covered():
    answer = explain.Explained.model_validate({
        "direction": {"name": "n", "palette": ["#112233", "#ffffff"]},
        "cast": [{"name": "Abu Bakr", "look": "man, beard"}],
        "scenes": [{"beat": 0, "pictures": [{"from_words": "", "items": [{"kind": "person", "name": "Abu Bakr"}, {"kind": "thing", "name": "cave"}]}]}],
    })  # fmt: skip
    asked = []

    class Planner:
        enabled, model = True, "claude-sonnet-5-5"

        def estimate_gbp(self, **_):
            return 0.01

        def structured(self, **kw):
            asked.append(kw)
            if kw["output"] is not explain.Explained:
                raise WriterUnavailable("only the plan is needed here")
            return answer.model_copy(deep=True)

    made, _, seed = design.design_reel(
        writer=Planner(), script={"explains": True, "subject": "cave"},
        scenes=[{"role": "hook", "seconds": 3.0, "lines": ["a cave"], "said": "a cave", "timed": [("a", 0.0), ("cave", 0.4)], "action": "a cave"}],
        kind="animation", reel_id="R", recent_looks=[], page=PAGE,
    )  # fmt: skip
    assert faith.DRAW in asked[0]["prompt"] and seed["left_out"] == "Abu Bakr"
    assert "abu" not in json.dumps(made["scenes"]).lower()


def test_what_allah_does_gets_no_prize_for_a_picture():
    def shown(name, words="", kind="thing"):
        return {"from_words": words, "how": "one", "items": [{"kind": kind, "name": name}]}

    def left(said, *pictures):
        document = {"cast": [], "scenes": [{"beat": 0, "pictures": list(pictures)}]}
        gone = faith.cover(document, [said])
        return gone, [[i["name"] for i in p["items"]] for p in document["scenes"][0]["pictures"]]

    said = "The dog drank. And the hadith says Allah thanked him for it, and forgave him."
    # The dog stays up; a scene that starts with one still starts with something: its place.
    assert left(said, shown("dog", kind="animal"), shown("gold star", "Allah thanked him")) == (["gold star"], [["dog"]])
    assert left("Allah forgave him. The dog slept.", shown("star"), shown("dog", "The dog slept", "animal")) == (["star"], [[], ["dog"]])
    # What is talked about, or has nothing to do with Him, is only itself.
    assert left("Allah made the stars to guide them.", shown("stars")) == ([], [["stars"]])
    assert left("The king put on his crown. Allah knows best.", shown("crown"), shown("palace", "Allah knows")) == ([], [["crown"], ["palace"]])
    assert left("They walked all night.", shown("stars")) == ([], [["stars"]])


def person(name="traveller", **more):
    return {"kind": "person", "name": name, "looks": "", "holding": "", **more}


def test_nobody_is_on_screen_while_the_prophet_is_named():
    said = "The Prophet, peace be upon him, told this story. A man was walking on a journey. He found a well."
    walk = {"from_words": "", "how": "one", "contact": "", "items": [person()]}
    well = {"from_words": "He found a", "how": "one", "contact": "", "items": [{"kind": "thing", "name": "well"}]}
    document = {"cast": [], "scenes": [{"beat": 0, "pictures": [walk, well]}]}
    faith.cover(document, [said])
    shown = [(p["from_words"], p["items"][0]["name"]) for p in document["scenes"][0]["pictures"]]
    assert shown == [("", "open book"), ("A man was walking", "traveller"), ("He found a", "well")]
    # Without his name nothing changes, and neither does a place that is named after him.
    for line in ("A man was walking on a journey.", "He prayed in the Prophet's mosque."):
        document = {"cast": [], "scenes": [{"beat": 0, "pictures": [dict(walk)]}]}
        faith.cover(document, [line])
        assert document["scenes"][0]["pictures"] == [walk]


def test_a_story_from_long_ago_has_nothing_of_today_in_it():
    def made(outfit):
        shoe = {"kind": "thing", "name": "shoe", "looks": "", "label": "full of water"}
        document = {"cast": [{"name": "traveller", "look": "man", "outfit": outfit}], "scenes": [
            {"place": place, "pictures": [{"how": "one", "items": [dict(shoe), person(holding="leather shoe")]}]}
            for place in ("dry road with sandy ground", "street", "cave")
        ]}  # fmt: skip
        faith.cover(document)
        return [s["place"] for s in document["scenes"]], document["scenes"][0]["pictures"][0]["items"]

    places, (shoe, man) = made("robe")
    assert places == ["desert", "", "cave"]
    assert (shoe["name"], man["holding"]) == ("leather slipper", "leather slipper") and "no laces" in shoe["looks"]
    assert shoe["looks"].endswith("full of water")
    places, (shoe, man) = made("hoodie")
    assert places[1] == "street" and shoe["name"] == "shoe"


def test_a_detail_the_quran_does_not_have_is_caught_inside_a_true_line_and_a_hadith_may_be_retold():
    told = "He went down the well again, filled his shoe with water, caught hold of it with his teeth and climbed up."
    texts = faith.Texts([faith.Passage(n, told) for n in ("Quran 105:1", "Sahih al-Bukhari 2363")])
    line = "There was no bucket. So he went down again, filled his shoe with water, and climbed back up."

    def fact(text, source="Quran 105:1"):
        return facts.Fact(claim="c", line=text, status="confirmed", serious=True, actually="", source=source, url="", source_words="", unmatched_words="")

    (added,) = facts._added([fact(line), fact(line)], texts)
    assert not facts._added([fact(line, "Sahih al-Bukhari 2363")], texts)
    assert (added.status, added.serious, added.line) == ("unsure", True, line) and "There was no bucket" in added.actually
    assert not facts._added([fact("So he went down again, filled his shoe with water, and climbed back up.")], texts)
    assert faith.not_told("Nobody was watching him.", told) and not faith.not_told("He went without hesitation.", told)
    assert not faith.not_told("There was no water left.", told)


def test_the_desert_is_an_arabian_one():
    made = {"set": [{"thing": "saguaro", "at": "right"}, {"thing": "skull"}, {"thing": "well"}]}
    faith.set_right({"scenes": [{"background": {"kind": "world", "made": made}}, {"background": {"kind": "solid"}}]})
    assert made["set"] == [{"thing": "palm", "at": "right"}, {"thing": "well"}] and staging.thing_name("palm")


def test_whoever_answers_in_a_hadith_is_named():
    line = "The people asked if there is reward even for serving animals. He said yes: any living being."
    assert faith.nameless(["The dog drank.", line]) == line
    assert not faith.nameless(["The Prophet, peace be upon him, told this story.", line])
    assert not faith.nameless(["People asked Umar for bread. He said yes.", "He said to himself: this dog is thirsty."])
    plan = draft_plan(SOFT_LUXURY_POV, PlanContext())
    plan.beats[0].say = line
    checks = lambda page: {f.check for f in police(plan, SOFT_LUXURY_POV, PlanContext(page=page))[1]}
    assert "who_speaks" in checks(PAGE) and "who_speaks" not in checks({"niche": "cooking"})


def test_a_script_that_asks_for_a_prophet_goes_back():
    plan = draft_plan(SOFT_LUXURY_POV, PlanContext())
    plan.beats[0].shot.action = "the Prophet's Mosque at night"
    checks = lambda: {f.check for f in police(plan, SOFT_LUXURY_POV, PlanContext(page=PAGE))[1]}
    assert "sacred" not in checks()
    plan.beats[0].shot.action = "Yusuf sitting at the bottom of a well"
    assert "sacred" in checks()


@pytest.fixture()
def store(factory, monkeypatch):
    monkeypatch.setattr(server, "factory", lambda: factory)
    TestClient(server.app)
    return routes._store()


def test_the_page_is_real_set_up_once_and_only_narrated(store, factory):
    page = next(p for p in store.pages.list() if p["niche"] == "islam")
    assert (page["handle"], page["test_page"], page["dna_status"]) == (islam_page.HANDLE, False, "approved")
    assert store.owner_of(page["id"])["name"] == "Noor" and faith.applies(page)
    assert not store.page_card(page["id"])["demo"] and islam_page.ensure(store) is None
    for choice in ({"telling": "acted"}, {"quality": "filmed"}):
        with pytest.raises(NpcError, match="narrator"):
            store.make(page_id=page["id"], count=1, topic="patience", kind="animation", dry_run=True, **choice)
    assert store.make(page_id=page["id"], count=1, topic="patience", kind="animation", dry_run=True)["count"] == 1
    assert faith.applies(SimpleNamespace(**PAGE).__dict__) and not faith.applies(None)


DOG = 'So, he went down the well, filled his shoe with water, caught hold of it with his teeth and climbed up and watered the dog. Allah thanked him for his (good) deed and forgave him.'  # fmt: skip


def test_words_between_the_quotation_marks_are_enough_from_a_hadith_only():
    """REEL_0099: one mark of punctuation, or The man for He, and a right quotation was refused."""

    said = 'The man said to himself "This dog is suffering from the same state of thirst as I did." He replied: "Yes, there is a reward for serving any animate (living being)."'  # fmt: skip
    asked = 'He replied, "Yes, there is a reward for serving any animate (living being)."\nHe said to himself "This dog is suffering from the same state of thirst as I did."'  # fmt: skip
    assert facts._source_of(asked, {"Sahih al-Bukhari 6009": [said]}) == "Sahih al-Bukhari 6009"
    assert not facts._source_of(asked, {"Some article": [said]})  # there, who said it matters too
    quoted = '"This dog is suffering from the same state of thirst as I did."'
    for added in ("He had no bucket. He said ", "The Prophet said ", "He said, with no bucket, "):
        assert not facts._source_of(added + quoted, {"Sahih al-Bukhari 6009": [said]}), added
    assert not facts._source_of(f"He said {quoted} Then he carried it home.", {"Sahih al-Bukhari 6009": [said]})
    assert not facts._source_of('He said "This dog is suffering and he had no bucket at all"', {"Sahih al-Bukhari 6009": [said]})


def test_a_script_stopped_at_one_line_is_put_right_and_not_bought_again(store, factory, monkeypatch):
    dog = faith.Texts([faith.Passage("Sahih al-Bukhari 2363", DOG)])
    monkeypatch.setattr(faith, "texts", lambda *_a, **_k: dog)
    page = next(p for p in store.pages.list() if p["niche"] == "islam")
    bad = "So he went back down. He had no bucket, so he filled his shoe with water and climbed up."
    good = "So he went back down. He filled his shoe with water and climbed up."
    say = ["He was already out of the well.", "But then he saw a dog, licking mud.", bad, "The dog drank."]
    plan = {
        "hook": "", "concept": "A man waters a dog.", "subject": "thirsty dog", "subject_visuals": ["a dog"],
        "music_mood": "no music", "voice_style": "warm", "hashtags": ["#a", "#b", "#c"], "cover_text": "The dog",
        "captions": ["a\n\nSources: Sahih al-Bukhari 2363", "b", "c"], "alt_text": "a well", "source": "brief",
        "beats": [
            {"role": f"scene {i}", "say": s, "text": "", "seconds": 4.0,
             "shot": {"action": "a well at dusk", "camera": "push_in", "setting": "desert"}}
            for i, s in enumerate(say)
        ],
    }  # fmt: skip
    [old] = factory.line.queue(template_id=None, page_id=page["id"], run=False, brief={"kind": "animation", "topic": "dog"})
    stop = {"findings": [{"check": "facts", "severity": "blocker", "message": "x"}]}
    factory.db.execute("UPDATE reels SET status='failed', plan=?, qa=? WHERE id=?", (json.dumps(plan), json.dumps(stop), old))
    factory.maker.spend.record(provider="anthropic", model="m", purpose="plan_reel", cost_usd=0.08, subject=old)
    paid = factory.maker.spend.spent_on(old)
    assert paid and redo.most_gbp(factory.line, factory.line.require(old)) == pytest.approx(factory.maker.spend.reel_cap_of(old) - paid)
    [made] = redo.redo(factory.line, [old], run=False)["made"]

    bucket = Claims(claims=[Claim(line=3, claim="he had no bucket", serious=True, look_up=[])])
    fine = Claims(claims=[])
    writer = Writer(bucket, ruled("unsure"), Rewrites(correct_after_all=[], rewrites=[Rewrite(line=3, instead=good)]), fine)
    heard = []

    def lost(plan, page, reel_id, *_):
        heard.extend(b.say for b in plan.beats)
        heard.extend(plan.captions)
        factory.line._voice_failed[reel_id] = "still busy"
        return [None] * len(plan.beats)

    monkeypatch.setattr(factory.line, "writer", writer)
    monkeypatch.setattr(factory.line, "_narrate", lost)
    row = factory.line.make(made["id"])
    assert "could not record" in row["error"], row["error"]
    assert good in heard and bad not in heard and "a" in heard
    left = factory.maker.spend.reel_left_gbp(made["id"])
    assert left == pytest.approx(factory.maker.spend.reel_cap_of(made["id"]) - paid)  # one limit for both


def test_a_person_can_put_the_stopped_line_right_themselves(store, factory, monkeypatch):
    """REEL_0115's redo: its own first wording put back, never rewritten, and 3p more to draw it with."""

    monkeypatch.setattr(faith, "texts", lambda *_a, **_k: faith.Texts([faith.Passage("Sahih al-Bukhari 2363", DOG)]))
    page = next(p for p in store.pages.list() if p["niche"] == "islam")
    beats = [
        {"role": f"scene {i}", "say": s, "text": "", "seconds": 4.0,
         "shot": {"action": "a well at dusk", "camera": "push_in", "setting": "desert"}}
        for i, s in enumerate(["The surah has 14 verses.", "[0.4s] It is a short one.", "Which one is next?"])
    ]  # fmt: skip
    plan = {
        "hook": "", "concept": "c", "subject": "a surah", "subject_visuals": ["a dial"], "music_mood": "no music",
        "voice_style": "warm", "hashtags": ["#a", "#b", "#c"], "cover_text": "x", "captions": ["a"], "alt_text": "x",
        "source": "brief", "beats": beats,
    }  # fmt: skip
    stop = {"findings": [{"check": "facts", "severity": "blocker", "message": "x"}]}
    brief = {"kind": "animation", "topic": "a surah"}
    [old, other] = [factory.line.queue(template_id=None, page_id=page["id"], run=False, brief=brief)[0] for _ in range(2)]
    factory.db.execute("UPDATE reels SET status='failed', plan=?, qa=? WHERE id=?", (json.dumps(plan), json.dumps(stop), old))
    factory.db.execute("UPDATE reels SET status='failed' WHERE id=?", (other,))
    factory.maker.spend.record(provider="anthropic", model="m", purpose="plan_reel", cost_usd=0.1, subject=old)
    mine = "13 of them end in nun or mim."
    with pytest.raises(redo.ReelError, match="stopped at a line"):
        redo.redo(factory.line, [other], run=False, lines={"It is a short one.": mine})
    left = redo.most_gbp(factory.line, factory.line.require(old))
    [made] = redo.redo(factory.line, [old], run=False, more_gbp=0.03, lines={"It is a short one.": mine})["made"]
    assert factory.maker.spend.reel_cap_of(made["id"]) == pytest.approx(0.1 + 0.03)

    doubt = Claims(claims=[Claim(line=2, claim=mine, serious=True, look_up=[])])
    monkeypatch.setattr(factory.line, "writer", Writer(doubt, ruled("unsure")))  # any third question would fail
    heard = []

    def lost(plan, page, reel_id, *_):
        heard.extend(b.say for b in plan.beats)
        factory.line._voice_failed[reel_id] = "still busy"
        return [None] * len(plan.beats)

    monkeypatch.setattr(factory.line, "_narrate", lost)
    factory.line.make(made["id"])
    assert mine in heard and not any("a short one" in h for h in heard)
    assert factory.maker.spend.reel_left_gbp(made["id"]) == pytest.approx(left + 0.03)


def test_a_picture_note_with_the_prophet_in_it_is_dropped_and_the_reel_still_made():
    shot = {"action": "The Prophet sits by a well", "cast_roles": ["Prophet", "a boy"], "setting": "desert"}
    clean = faith.without_them({"first_frame": "The Prophet at dusk", "beats": [{"say": "x", "shot": shot}]})
    assert not faith.shown_wrongly(clean)
    assert clean["beats"][0]["say"] == "x" and clean["beats"][0]["shot"]["setting"] == "desert"


def test_no_other_religions_signs_on_the_islam_page():
    icons = ["torii gate", "church", "zodiac leo", "flame", "mosque", "praying hands", "red cross mark"]
    document = {"scenes": [
        {"place": "old church: stained windows", "figures": [{"kind": "icons", "items": [{"icon": i, "label": i} for i in icons]}]},
        {"pictures": [{"how": "side-by-side", "items": [
            {"kind": "thing", "name": "temple gate", "looks": "red, wooden"}, {"kind": "thing", "name": "crucifix"}, {"kind": "thing", "name": "lamp"},
        ]}]},
    ]}  # fmt: skip
    faith.cover(document)
    first, second = document["scenes"]
    assert first["place"] == ""
    assert [i["icon"] for i in first["figures"][0]["items"]] == ["door-open", "", "", "flame", "mosque", "prayer-rug", "red cross mark"]
    assert [i["name"] for i in second["pictures"][0]["items"]] == ["door open", "lamp"]


def test_an_icon_filed_under_another_religion_is_not_shown_whatever_it_was_asked_for_as():
    shown = lambda name, **kw: neon.draw_icons([name], db=None, writer=None, model=None, reel_id="x", **kw)
    assert shown("om") and not shown("om", fitting=faith.fitting)
    door, rug = neon._bare("door-open"), neon._bare("prayer-rug")
    assert list(shown("torii", fitting=faith.fitting).values()) == [door]
    assert list(shown("pray", fitting=faith.fitting).values()) == [rug]
    assert shown("mosque", fitting=faith.fitting) == shown("mosque")
    ours = {n for n, icon in neon._lines().items() if faith.fitting(n, str(icon.get("t") or "")) == n}
    assert {"kaaba", "prayer-rug", "building-mosque", "moon", "star", "egg", "door"} <= ours
    assert not ours & {"torii", "torri-gate", "building-church", "church-side", "cross", "bible", "menorah", "jewish-star", "yin-yang", "hands-folded", "hand-prayer", "china-temple", "fish-christianity"}  # fmt: skip


def test_a_village_there_has_no_church():
    made = {"set": [{"thing": "church"}, {"thing": "well"}]}
    faith.set_right({"scenes": [{"background": {"made": made}}]})
    assert made["set"] == [{"thing": "well"}]


def test_a_drawing_picked_from_the_narration_isnt_one_either():
    scenes = [{"said": "You passed by the church today.", "seconds": 4.0, "lines": ["You passed by the church today."]}]
    church = json.dumps(neon._bare("building-church"))
    assert church in json.dumps(neon.plain(scenes)) and church not in json.dumps(neon.plain(scenes, None, faith.fitting))

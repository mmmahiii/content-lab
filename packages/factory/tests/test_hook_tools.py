import pytest

from content_lab_factory.studio.hookdrop import HookDrop, shape_of, shaped_openings


@pytest.mark.parametrize(
    ("hook", "tool"),
    [
        ("This is what rice looks like when you cook it twice", "result_first"),
        ("Guess the secret ingredient", "quiz"),
        ("Can you spot the mistake?", "quiz"),
        ("Tea or coffee?", "this_or_that"),
        ("Rice vs. pasta", "this_or_that"),
        ("Myth: every recipe needs salt", "myth_truth"),
        ("Actually, you can freeze it", "myth_truth"),
        ("You’ve been told to rinse it", "myth_truth"),
        ("This sounds fake but it works", "sounds_fake"),
        ("Me when the timer rings", "me_when"),
        ("When you burn the toast", "me_when"),
        ("And then it gets worse", "escalation"),
        ("3 dinners, each one worse", "escalation"),
        ("Top 5 pasta recipes", "countdown"),
        ("All the sauces ranked", "countdown"),
        ("Before vs after", "before_after"),
        ("3 easy dinners", "list"),
        ("When dinner hits different", "relatable"),
        ("Tea or coffee with breakfast", "other"),
    ],
)
def test_attention_tool(hook, tool):
    assert shape_of(hook) == tool


def test_winning_tools_explain_viewer_interest_and_planned_openings(factory):
    drop = HookDrop(factory.db)
    drop.drop("Guess the price\nCan you spot the error?\nPOV: dinner is ready")
    digest = drop.digest()
    findings = digest["findings"]
    assert (
        "Quiz (8 of the next 20 openings) gets viewers to guess so they stay for the answer."
        in findings
    )
    assert any(
        line.startswith("POV (5 of the next 20 openings) puts viewers in the scene")
        for line in findings
    )
    openings = shaped_openings(digest["next"]["shapes"], seed="dinner")
    assert openings.count("Quiz hook: gets viewers to guess so they stay for the answer") == 8


def test_a_picture_filed_as_other_is_sorted_by_the_free_rules(factory):
    drop = HookDrop(factory.db)
    drop.drop("HOW TO MAKE garlic parmesan chicken pasta\nHOT HONEY MAC & CHEESE\nSMASH BURGER TACOS")
    factory.db.execute("UPDATE sightings SET reading = json_set(reading, '$.hook_style', 'other')")
    shape = shape_of("HOW TO MAKE garlic parmesan chicken pasta")
    assert shape != "other"
    digest = drop.digest()
    assert digest["shares"] == {shape: 33, "other": 67}
    assert not any(line.lower().startswith(("other", "next is other")) for line in digest["findings"])
    assert "are the most common shape right now (33% of 3)" in digest["findings"][0]


def test_sorting_a_pile_leaves_the_reader_room_to_think(factory):
    asked = {}

    class Writer:
        enabled = True

        def structured(self, **kw):
            asked.update(kw)
            raise RuntimeError("offline")

    HookDrop(factory.db, Writer()).drop("\n".join(f"dinner idea {n}" for n in range(10)))
    assert asked["max_tokens"] >= 1500

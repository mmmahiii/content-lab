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

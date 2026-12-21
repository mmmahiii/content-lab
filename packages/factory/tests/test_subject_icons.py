from content_lab_factory.reels import design
from content_lab_factory.reels.subject_icons import ICONS, fallback


def test_subject_cues_and_original_path():
    assert set(ICONS) <= set(design.STICKERS)
    assert fallback("recovery", ["gym weights"], None) == "dumbbell"
    assert fallback("puppies", [], None) == "paw"
    assert fallback("unknown", [], "M12 12 L20 20<script>") is None
    path = "M100 12 L184 80 L142 166 H58 L16 80 Z"
    out, _ = design.police_design(
        {"direction": {"subject_path": path}, "scenes": [{"layers": []}]},
        [{"beat": 0, "seconds": 3, "lines": ["try this"], "media": 0}],
        media_count=0,
        kind="text",
        subject="pentagon",
    )
    assert design.to_props(out, media=[])["direction"]["subjectSticker"] == "outline:" + path

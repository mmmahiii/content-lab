from unittest.mock import Mock

from content_lab_factory.reels.outcomes import ideas


def test_page_ideas():
    db = Mock()
    rows = [
        {"plan": {"subject": "dogs" if i < 5 else "cats"}, "views": 100, "shares": i}
        for i in range(10)
    ]
    db.all.return_value = rows[:9]
    assert not ideas(db, "page")
    db.all.return_value = rows
    assert "cats (5 reels)" in ideas(db, "page")[0]
    assert "70.0 shares" in ideas(db, "page")[0]

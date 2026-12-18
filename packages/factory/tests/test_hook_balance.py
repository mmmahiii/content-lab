from content_lab_factory.studio.hookdrop import SHAPES, next_shapes


def test_lists_cannot_take_over():
    plan = next_shapes({"list": 100}, 20)
    assert plan[0] == {"id": "list", "label": "List / ranking", "count": 8, "why": "proven"}
    assert sum(p["count"] for p in plan if p["why"] == "explore") == 12


def test_balance_every_batch_size():
    for shares in (
        {},
        {"other": 70, "unknown": 30},
        {"list": 97, "story": 3},
        {k: 1 for k in SHAPES},
        {**dict.fromkeys(SHAPES, 1), "list": 95},
    ):
        assert next_shapes(shares, 0) == []
        for count in range(1, 101):
            plan = next_shapes(shares, count)
            assert sum(p["count"] for p in plan) == count
            assert len({p["id"] for p in plan}) == len(plan)
            assert all(0 < p["count"] <= max(1, round(count * 0.4)) for p in plan)
            exploring = sum(p["count"] for p in plan if p["why"] == "explore")
            assert exploring * 10 >= count * 3

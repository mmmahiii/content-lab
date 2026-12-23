"""Exercise real authorisation, provider wrappers and SQLite with local stand-ins."""

import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from pydantic import BaseModel

from content_lab_factory import scroll
from content_lab_factory.db import Database
from content_lab_factory.eyes import ReelReading
from content_lab_factory.factory import Factory
from content_lab_factory.providers.images import ImageBusy, ImageTimedOut, PlaceholderImageProvider
from content_lab_factory.providers.llm import ClaudeWriter, WriterUnavailable
from content_lab_factory.providers.openai_llm import OpenAIWriter
from content_lab_factory.spend import SpendBlocked, SpendGuard


class Answer(BaseModel):
    text: str


@pytest.fixture
def guard(tmp_path):
    db = Database(tmp_path / "safety.db")
    # One dollar to one pound makes costs directly checkable against published token rates.
    yield SpendGuard(db, usd_to_gbp=1, default_cap_gbp=1, tz="Europe/London")
    db.close()


def claude(guard, parse):
    client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(parse=parse)))
    return ClaudeWriter(spend=guard, model="claude-opus-5-5", enabled=True, client=client)


def reply(tokens, *, inputs=0, cut=False):
    answer = None if cut else Answer(text="demo")
    return SimpleNamespace(
        usage=SimpleNamespace(input_tokens=inputs, output_tokens=tokens),
        parsed_output=answer,
        output_parsed=answer,
        stop_reason="max_tokens" if cut else "end_turn",
    )


def ask(writer, subject, tokens=1000):
    return writer.structured(
        subject=subject,
        purpose="test_script",
        prompt="fiction",
        system="demo",
        max_tokens=tokens,
        estimate_input_tokens=0,
        output=Answer,
    )


def charges(guard):
    return [r for r in guard.ledger() if r["status"] != "blocked"]


@pytest.mark.parametrize("same_reel", [True, False])
def test_six_workers_compete_for_two_slots(guard, same_reel):
    # Room for two 5p calls and their few words of input, never three.
    guard.set_cap(1 if same_reel else 0.11)
    guard.set_reel_cap(0.11)
    start = Barrier(6)
    both_in_flight = Barrier(2, timeout=5)
    paid = []

    def worker(i):
        subject = "REEL_shared" if same_reel else f"REEL_{i}"

        def provider(**kwargs):
            paid.append(subject)
            both_in_flight.wait()
            return reply(2500)  # 5p

        start.wait(timeout=5)
        with suppress(SpendBlocked):
            ask(claude(guard, provider), subject, 2500)

    with ThreadPoolExecutor(max_workers=6) as pool:
        list(pool.map(worker, range(6)))
    assert len(paid) == 2
    assert Counter(row["subject"] for row in charges(guard)) == Counter(paid)
    assert guard.status().spent_gbp == pytest.approx(0.10)
    assert guard.status().blocked_calls == 4
    assert guard.reserved_gbp() == 0


@pytest.mark.parametrize("provider", ["claude", "openai", "image"])
def test_pause_stops_provider_before_dispatch(guard, factory, provider):
    guard.set_paused(True)
    client = Mock()
    if provider == "image":
        factory.maker.spend = guard
        factory.maker.provider = SimpleNamespace(
            name="fake", model="demo", estimate_usd=lambda n: 0.01, generate=client
        )
    with pytest.raises(SpendBlocked, match="paused"):
        if provider == "image":
            factory.maker.make(kind="scene", description="sky", subject="REEL_1")
        elif provider == "openai":
            ask(
                OpenAIWriter(
                    spend=guard, client=SimpleNamespace(responses=SimpleNamespace(parse=client))
                ),
                "REEL_1",
            )
        else:
            ask(claude(guard, client), "REEL_1")
    client.assert_not_called()
    assert not charges(guard)
    assert guard.status().blocked_calls == 1


@pytest.mark.parametrize("stop", ["pause", "reel", "month", "none"])
def test_cut_off_retry_has_its_own_permission_and_charge(guard, stop):
    if stop == "month":
        guard.set_cap(0.07)
    if stop == "reel":
        guard.record(
            provider="fake", model="demo", purpose="prior", subject="REEL_1", cost_usd=0.03
        )
    attempts = []

    def provider(max_tokens, **kwargs):
        attempts.append(max_tokens)
        if stop == "pause":
            guard.set_paused(True)
        return reply(max_tokens, cut=len(attempts) == 1)

    writer = claude(guard, provider)
    if stop == "none":
        assert ask(writer, "REEL_1").text == "demo"
    else:
        with pytest.raises(WriterUnavailable) as blocked:
            ask(writer, "REEL_1")
        assert isinstance(blocked.value.__cause__, SpendBlocked)
    assert attempts == ([1000, 3000] if stop == "none" else [1000])
    assert [
        r["cost_gbp"] for r in reversed(charges(guard)) if r["purpose"] == "test_script"
    ] == pytest.approx([t * 0.00002 for t in attempts])
    assert guard.reserved_gbp() == 0


@pytest.mark.parametrize("failure,price", [(ImageBusy, 0), (ImageTimedOut, 0.06)])
def test_image_error_and_retry(factory, failure, price):
    guard = factory.spend
    guard.usd_to_gbp = 1
    generate = Mock(side_effect=failure("offline"))
    factory.maker.provider = SimpleNamespace(
        name="fake", model="demo", estimate_usd=lambda n: 0.06, generate=generate
    )
    for error in (failure, SpendBlocked if price else failure):
        with pytest.raises(error):
            factory.maker.make(kind="scene", description="sky", subject="REEL_1")
    rows = charges(guard)
    assert generate.call_count == len(rows) == (1 if price else 2)
    assert all(r["status"] == "failed" and r["cost_gbp"] == price for r in rows)
    assert guard.reserved_gbp() == 0


def test_openai_success_then_no_usable_answer(guard, monkeypatch):
    monkeypatch.setitem(sys.modules, "openai", SimpleNamespace(OpenAIError=RuntimeError))
    parse = Mock(side_effect=[reply(1000), reply(500, cut=True)])
    writer = OpenAIWriter(
        spend=guard, client=SimpleNamespace(responses=SimpleNamespace(parse=parse))
    )
    ask(writer, "REEL_1")
    with pytest.raises(WriterUnavailable):
        ask(writer, "REEL_1")
    assert parse.call_count == len(charges(guard)) == 2
    assert [r["cost_gbp"] for r in charges(guard)] == pytest.approx([0.00025, 0.0005])
    assert guard.reserved_gbp() == 0


def test_watched_pages_and_recordings_share_three_pence(guard, image_file):
    guard.record(provider="fake", model="demo", purpose="prior", subject="IG_1", cost_usd=0.028)
    parse = Mock()
    with pytest.raises(SpendBlocked, match="3p"):
        scroll.read_sheet(SimpleNamespace(writer=claude(guard, parse)), image_file(), "clip")
    parse.assert_not_called()
    assert guard.learning_today() == pytest.approx(0.028)


def test_learning_retry_stays_inside_daily_limit(guard, image_file):
    guard.record(provider="fake", model="demo", purpose="prior", subject="IG_1", cost_usd=0.027)
    second = reply(9000, inputs=6000)
    second.parsed_output = ReelReading(is_reel=True)
    parse = Mock(side_effect=[reply(3000, inputs=6000, cut=True), second])
    with suppress(WriterUnavailable, SpendBlocked):
        scroll.read_sheet(SimpleNamespace(writer=claude(guard, parse)), image_file(), "clip")
    assert len(charges(guard)) == 1 + parse.call_count
    assert guard.learning_today() <= 0.03


def test_full_output_fits_month(guard):
    guard.set_cap(0.03)
    parse = Mock(return_value=reply(2500))
    with suppress(SpendBlocked):
        ask(claude(guard, parse), "SETUP:demo", 2500)
    assert guard.status().spent_gbp <= 0.03


def test_a_long_request_is_priced_by_its_real_length(guard):
    parse = Mock(return_value=reply(4900, inputs=1000))
    with pytest.raises(SpendBlocked):
        claude(guard, parse).structured(
            subject="REEL_1",
            purpose="test_script",
            prompt="word " * 800,
            system="demo",
            max_tokens=4900,
            estimate_input_tokens=0,
            output=Answer,
        )
    parse.assert_not_called()


@pytest.mark.parametrize(
    "crash",
    [
        False,
        True,
    ],
)
def test_resume_half_made_reel(config, crash, monkeypatch):
    def boot():
        app = Factory.build(config, image_provider=PlaceholderImageProvider(), resume=False)
        app.spend.usd_to_gbp = 1
        return app

    app = boot()
    parse = Mock(return_value=reply(3000))
    try:
        template = app.templates.text_templates(status="active")[0]
        [rid] = app.line.queue(template_id=template["id"], run=False)
        app.line._set(rid, status="planning")
        writer = claude(app.spend, parse)
        if crash:
            monkeypatch.setattr(app.spend, "record", Mock(side_effect=SystemExit))
            with pytest.raises(SystemExit):
                ask(writer, rid, 3000)
        else:
            ask(writer, rid, 3000)
    finally:
        app.db.close()
    resumed = boot()
    try:
        assert resumed.line.require(rid)["status"] == "queued"
        with suppress(SpendBlocked):
            ask(claude(resumed.spend, parse), rid, 3000)
        assert (parse.call_count, len(charges(resumed.spend)), resumed.spend.spent_on(rid)) == (
            1,
            1,
            pytest.approx(0.06, abs=0.001),
        )
    finally:
        resumed.db.close()


def test_two_processes_share_one_monthly_allowance(guard):
    guard.set_cap(0.10)
    other_db = Database(guard.db.path)
    other = SpendGuard(other_db, usd_to_gbp=1, default_cap_gbp=1, tz="Europe/London")
    calls = []

    def pay_second(**kwargs):
        calls.append("second")
        return reply(3000)

    def pay_first(**kwargs):
        calls.append("first")
        with suppress(SpendBlocked):
            ask(claude(other, pay_second), "REEL_2", 3000)
        return reply(3000)

    try:
        ask(claude(guard, pay_first), "REEL_1", 3000)
        assert guard.status().spent_gbp <= 0.10 and len(calls) == 1
    finally:
        other_db.close()


def test_failure_before_dispatch_releases_money(guard, tmp_path):
    parse = Mock()
    with pytest.raises(FileNotFoundError):
        claude(guard, parse).structured(
            subject="REEL_1",
            purpose="review",
            system="demo",
            prompt="demo",
            images=[tmp_path / "missing.png"],
            output=Answer,
            max_tokens=1000,
        )
    parse.assert_not_called()
    assert not charges(guard)
    assert guard.reserved_gbp() == 0


def test_a_second_copy_starting_mid_call_does_not_count_it_twice(guard):
    call = {"provider": "fake", "model": "demo", "purpose": "script", "subject": "REEL_1"}
    token = guard.authorize(**call, estimate_gbp=0.06)
    assert guard.settle_unfinished() == 1
    assert guard.spent_on("REEL_1") == pytest.approx(0.06)
    guard.record(**call, cost_usd=0.04, reservation=token)
    assert guard.spent_on("REEL_1") == pytest.approx(0.04)
    assert len(charges(guard)) == 1

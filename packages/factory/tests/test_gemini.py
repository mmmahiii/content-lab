"""The Gemini image maker, against a stand-in for the SDK's Interactions API."""

from __future__ import annotations

import base64
import io
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from google.genai import interactions
from PIL import Image

from content_lab_factory.providers.images import GeminiImageProvider, ImageProviderError
from content_lab_factory.spend import image_cost_usd


def _png(color=(200, 100, 50)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 112), color).save(buf, "PNG")
    return buf.getvalue()


class FakeInteractions:
    def __init__(self, reply=None, fail=None):
        self.calls: list[dict] = []
        self.reply = reply
        self.fail = fail

    def create(self, **kwargs):
        self.calls.append(kwargs)
        if self.fail and (len(self.calls) == 1):
            raise RuntimeError(self.fail)
        if self.reply is not None:
            return self.reply
        # Shape the reply exactly as the SDK parses it.
        return interactions.Interaction.model_validate(
            {
                "id": "int_1",
                "status": "completed",
                "steps": [
                    {
                        "type": "model_output",
                        "content": [
                            {
                                "type": "image",
                                "mime_type": "image/png",
                                "data": base64.b64encode(_png()).decode(),
                            }
                        ],
                    }
                ],
                "usage": {"total_input_tokens": 1900, "total_thought_tokens": 120},
            }
        )


def _provider(fake):
    return GeminiImageProvider(
        "test-key", "gemini-nano-banana-2.1", client=SimpleNamespace(interactions=fake)
    )


def test_generate_uses_interactions_api(tmp_path):
    ref = tmp_path / "ref.png"
    ref.write_bytes(_png((10, 20, 30)))
    fake = FakeInteractions()
    image = _provider(fake).generate("a soft-luxury cafe", references=[ref] * 6)
    call = fake.calls[0]
    assert call["model"] == "gemini-nano-banana-2.1"
    assert "response_modalities" not in call  # v1beta-only field; the API refuses it
    assert call["response_format"] == {"type": "image", "aspect_ratio": "9:16", "image_size": "1K"}
    assert call["store"] is False
    parts = call["input"]
    assert [p["type"] for p in parts] == ["image"] * 4 + ["text"]  # references capped at 4
    assert parts[-1]["text"] == "a soft-luxury cafe"
    with Image.open(io.BytesIO(image.png)) as img:
        assert img.format == "PNG" and img.size == (64, 112)
    # Cost from the real token counts, never more than the estimate reserved for it.
    assert image.cost_usd == pytest.approx(0.0336 + (1900 * 1.5 + 120 * 7.5) / 1e6)
    assert image.cost_usd <= _provider(fake).estimate_usd(1)


def test_transparent_falls_back_to_key_colour():
    fake = FakeInteractions(fail="background transparency is not supported")
    _provider(fake).generate("a hat", transparent=True)
    assert fake.calls[0]["response_format"]["background"] == "transparent"
    assert "background" not in fake.calls[1]["response_format"]
    assert "#00FF00" in fake.calls[1]["input"][-1]["text"]


def test_no_image_is_an_error():
    fake = FakeInteractions(reply=SimpleNamespace(output_image=None, steps=[], usage=None))
    with pytest.raises(ImageProviderError):
        _provider(fake).generate("x")


def test_check_looks_up_the_selected_picture_model_without_generating():
    client = Mock()
    model = "gemini-3.1-flash-lite-image"
    client.models.get.return_value.name = "models/" + model
    message = GeminiImageProvider("unused", model, client=client).check()
    assert model in message and "quota" in message
    client.models.get.assert_called_once_with(model=model)
    client.interactions.create.assert_not_called()


def test_a_picture_fits_well_inside_the_reel_limit():
    worst = image_cost_usd("gemini-nano-banana-2.1", references=4) * 0.79
    assert worst < 0.04  # under 4p even with four reference pictures


@pytest.fixture()
def stuck_provider():
    """Exercise the real timeout, then free the shared worker immediately."""
    import threading

    release = threading.Event()

    class Slow:
        def create(self, **kw):
            release.wait(timeout=5)

    try:
        yield _provider(Slow())
    finally:
        release.set()


def test_a_stuck_call_gives_up(monkeypatch, stuck_provider):
    p = stuck_provider
    monkeypatch.setattr(p, "DEADLINE_S", 0.2)
    with pytest.raises(ImageProviderError, match="billing"):
        p.generate("x")


def test_timed_out_picture_is_still_counted(factory, monkeypatch, stuck_provider):
    p = stuck_provider
    monkeypatch.setattr(p, "DEADLINE_S", 0.2)
    factory.maker.provider = p
    with pytest.raises(ImageProviderError):
        factory.maker.make(kind="background", description="a cafe", subject="REEL_0001")
    assert factory.spend.spent_on("REEL_0001") == pytest.approx(factory.maker.estimate_gbp(1))
    assert factory.spend.reserved_gbp() == 0


BUSY = "Error code: 503 - {'error': {'code': 'service_unavailable'}}"


def test_a_busy_service_is_tried_again(monkeypatch):
    fake = FakeInteractions(fail=BUSY)
    p = _provider(fake)
    monkeypatch.setattr(p, "BUSY_WAITS_S", (0, 0))
    assert p.generate("a cafe").png
    assert len(fake.calls) == 2


def test_a_service_that_stays_busy_gives_up(monkeypatch):
    class Down:
        calls = 0

        def create(self, **kw):
            self.calls += 1
            raise RuntimeError(BUSY)

    down = Down()
    p = _provider(down)
    monkeypatch.setattr(p, "BUSY_WAITS_S", (0, 0))
    with pytest.raises(ImageProviderError, match="503"):
        p.generate("a cafe")
    assert down.calls == 3


def test_other_errors_are_not_repeated():
    fake = FakeInteractions(fail="API key not valid")
    with pytest.raises(ImageProviderError):
        _provider(fake).generate("a cafe")
    assert len(fake.calls) == 1


@pytest.mark.parametrize(
    "message", ["429", "503", "overloaded", "rate limit", "RESOURCE_EXHAUSTED"]
)
def test_busy_signals_retry_with_capped_jitter(message, monkeypatch):
    from content_lab_factory.providers import gemini

    sleep = Mock()
    monkeypatch.setattr(gemini.time, "sleep", sleep)
    call = Mock(side_effect=[RuntimeError(message)] * 3 + ["done"])
    assert gemini.request(call) == "done"
    waits = [args.args[0] for args in sleep.call_args_list]
    assert len(waits) == 3
    assert 1 <= waits[0] <= 2 and 2.5 <= waits[1] <= 5 and 5 <= waits[2] <= 10


def test_gemini_shares_two_slots_across_callers():
    import threading
    from concurrent.futures import ThreadPoolExecutor

    from content_lab_factory.providers import gemini

    lock = threading.Lock()
    both_running = threading.Event()
    release = threading.Event()
    active = peak = 0

    def call():
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
            if active == 2:
                both_running.set()
        release.wait(timeout=10)
        with lock:
            active -= 1

    with ThreadPoolExecutor(max_workers=6) as callers:
        jobs = [callers.submit(gemini.request, call) for _ in range(6)]
        try:
            assert both_running.wait(timeout=10)
        finally:
            release.set()
        for job in jobs:
            job.result()
    assert peak == 2


@pytest.mark.parametrize(
    "message",
    [
        "429 RESOURCE_EXHAUSTED quota exceeded for metric free_tier_requests, limit: 0",
        "429 RESOURCE_EXHAUSTED GenerateRequestsPerDayPerProjectPerModel",
    ],
)
def test_lasting_quota_limits_are_not_waited_out(message):
    from content_lab_factory.providers import gemini

    # No picture quota at all (billing off) or a used-up daily quota: retrying won't help,
    # so the reel should say so instead of waiting as "busy" for ever.
    assert not gemini.is_busy(RuntimeError(message))
    assert gemini.is_busy(RuntimeError("429 RESOURCE_EXHAUSTED requests per minute"))


def test_request_that_never_got_a_slot_is_busy_not_charged(monkeypatch):
    import threading

    from content_lab_factory.providers import gemini
    from content_lab_factory.providers.images import ImageBusy

    release = threading.Event()
    blockers = [gemini._pool.submit(release.wait, 10) for _ in range(2)]
    fake = Mock()
    provider = _provider(fake)
    monkeypatch.setattr(provider, "DEADLINE_S", 0.2)
    try:
        with pytest.raises(ImageBusy) as caught:
            provider.generate("a cafe")
    finally:
        release.set()
        for b in blockers:
            b.result()
    assert not caught.value.maybe_charged
    assert fake.create.call_count == 0

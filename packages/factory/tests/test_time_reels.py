"""Safety checks for the optional local performance test."""

import runpy
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "time_reels.py"


def test_live_timing_respects_network_pause_and_remaining_allowance(config, factory):
    live_config = runpy.run_path(str(SCRIPT))["live_config"]
    factory.spend.set_cap(1)
    factory.spend.set_reel_cap(1)
    assert live_config(config).default_monthly_cap_gbp == 0.20
    assert live_config(config).default_reel_cap_gbp == 0.10
    factory.spend.set_reel_cap(0.04)
    factory.spend.set_cap(0.08)
    factory.spend.record(provider="test", model="model", purpose="test", cost_usd=0.05)
    live = live_config(config)
    assert live.default_monthly_cap_gbp == pytest.approx(0.08 - 0.05 * config.usd_to_gbp)
    assert live.default_reel_cap_gbp == 0.04
    factory.spend.set_paused(True)
    with pytest.raises(SystemExit, match="paused"):
        live_config(config)


def test_timer_is_offline_by_default_and_uses_an_isolated_queue(config, monkeypatch):
    monkeypatch.setattr(sys, "argv", [str(SCRIPT)])
    monkeypatch.setenv("CONTENT_LAB_DATA_DIR", str(config.data_dir))
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    main = runpy.run_path(str(SCRIPT))["main"]
    folders = []

    def check(factory, template_id, topic, kind):
        assert not factory.config.has_anthropic
        assert not factory.config.gemini_key
        assert factory.config.db_path != config.db_path
        assert factory.config.db_path.exists()
        folders.append(factory.config.data_dir)

    monkeypatch.setitem(main.__globals__, "run", check)
    main()
    assert len(folders) == 1
    assert not folders[0].exists()
    assert not config.data_dir.exists()


def test_timer_unwraps_methods_and_locks_after_errors(factory):
    measure = runpy.run_path(str(SCRIPT))["measure"]
    browser = factory.line._browser
    make = factory.line.make
    with pytest.raises(RuntimeError, match="interrupted"), measure(factory), factory.line._browser:
        raise RuntimeError("interrupted")
    assert factory.line.make == make
    assert factory.line._browser is browser
    assert not browser.locked()

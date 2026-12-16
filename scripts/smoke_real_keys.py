"""Check Claude and Gemini model access without generating or buying anything.

From the Content Lab folder, run `.venv/bin/python scripts/smoke_real_keys.py`
or on Windows `.venv/Scripts/python.exe scripts/smoke_real_keys.py`.
"""

from __future__ import annotations

import json
import logging
import sqlite3
from collections.abc import Callable
from contextlib import closing
from dataclasses import replace

try:
    from content_lab_factory.config import FactoryConfig
    from content_lab_factory.keys import KeyStore
except ImportError:
    raise SystemExit("Open Content Lab first, then use its .venv Python for this check.") from None


def _settings() -> FactoryConfig:
    config = FactoryConfig.from_env()
    env = KeyStore(config.data_dir).merged_env(config.env)
    # Building a Factory can resume unfinished paid jobs. Read just the model choices.
    models = {}
    if config.db_path.is_file():
        with closing(sqlite3.connect(config.db_path.as_uri() + "?mode=ro", uri=True)) as db:
            rows = db.execute(
                "SELECT key, value FROM settings WHERE key IN ('llm_model', 'image_model')"
            )
            models = {name: json.loads(value) for name, value in rows}
    return replace(config, env=env, **models)


def _claude(key: str, model: str) -> bool:
    from anthropic import Anthropic

    with Anthropic(api_key=key, timeout=20, max_retries=0) as client:
        return bool(client.models.retrieve(model).id)


def _gemini(key: str, model: str) -> bool:
    from google import genai

    options = {"timeout": 20_000, "retry_options": {"attempts": 1}}
    with genai.Client(api_key=key, http_options=options) as client:
        return bool(client.models.get(model=model).name)


def _check(name: str, key: str | None, model: str, lookup: Callable[[str, str], bool]) -> bool:
    if not key:
        print(f"{name} key missing. Add it in Content Lab Settings.")
        return False
    try:
        if lookup(key, model):
            print(f"{name} passed the model lookup.")
            return True
        message = "No model was returned. Check your selection in Settings."
    except ImportError:
        message = "Open Content Lab to install its Python packages, then try again."
    except Exception as exc:  # noqa: BLE001 - raw SDK errors can contain the key or request URL
        code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
        if code in (400, 401, 403):
            message = "Check your key in Settings and your account's model access."
        elif code == 404:
            message = "The selected model was unavailable. Check it in Settings."
        elif code == 429:
            message = "Request limit reached. Try again later or check your quota."
        else:
            message = "The lookup failed. Check your internet connection and try again."
    print(f"{name} failed. {message}")
    return False


def main() -> int:
    try:
        config = _settings()
    except (OSError, sqlite3.Error, ValueError, AttributeError):
        print("Could not read Content Lab Settings. Open the app and check your saved choices.")
        return 1
    print("Free model lookups only. Generation and billing are unchecked.")
    claude = _check("Claude", config.env.get("ANTHROPIC_API_KEY"), config.llm_model, _claude)
    gemini = _check("Gemini", config.gemini_key, config.image_model, _gemini)
    return 0 if claude and gemini else 1


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    raise SystemExit(main())

"""API keys pasted in the app's Settings screen.

Kept in one small file in the data folder (readable only by this user), never in the
database and never sent back to the browser: the app only ever sees the last 4 characters.
A key saved here wins over one set in the environment.
"""

from __future__ import annotations

import json
import os
import re
import threading
from pathlib import Path
from typing import Any

KEYS = {
    "anthropic": ("ANTHROPIC_API_KEY", "Claude"),
    "gemini": ("GEMINI_API_KEY", "Gemini"),
    "pexels": ("PEXELS_API_KEY", "Pexels (free stock video)"),
    "openai": ("OPENAI_API_KEY", "ChatGPT (OpenAI)"),
}
ENV_ALIASES = {
    "gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    "anthropic": ("ANTHROPIC_API_KEY",),
    "pexels": ("PEXELS_API_KEY",),
    "openai": ("OPENAI_API_KEY",),
}


_LOCK = threading.Lock()  # one save at a time, so two cards saved together keep both keys


class KeyError_(ValueError):
    pass


def _clean(value: str) -> str:
    value = value.strip().strip("'\"").strip()
    if value.lower().startswith("bearer "):
        value = value[7:].strip()
    if value and (len(value) < 20 or len(value) > 400 or re.search(r"\s", value)):
        raise KeyError_("that doesn't look like an API key (it should be one long line, no spaces)")
    return value


class KeyStore:
    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "keys.json"

    def saved(self) -> dict[str, str]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            return {}
        return {k: str(v) for k, v in data.items() if k in KEYS and v}

    def save(self, updates: dict[str, str | None]) -> dict[str, str]:
        cleaned_updates = {
            name: _clean(value)
            for name, value in updates.items()
            if name in KEYS and value is not None
        }
        with _LOCK:
            data = self.saved()
            for name, cleaned in cleaned_updates.items():
                if cleaned:
                    data[name] = cleaned
                else:
                    data.pop(name, None)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_name(f"keys.{os.getpid()}.{threading.get_ident()}.tmp")
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(data, fh)
            os.replace(tmp, self.path)
        return data

    def merged_env(self, env: dict[str, str]) -> dict[str, str]:
        """The environment with saved keys laid over it."""

        out = dict(env)
        for name, value in self.saved().items():
            out[KEYS[name][0]] = value
        return out

    def describe(self, env: dict[str, str]) -> dict[str, Any]:
        saved = self.saved()
        out: dict[str, Any] = {}
        for name, (_var, label) in KEYS.items():
            value = saved.get(name)
            source = "saved" if value else None
            if not value:
                value = next((env[v] for v in ENV_ALIASES[name] if env.get(v)), None)
                source = "environment" if value else "none"
            out[name] = {
                "label": label,
                "set": bool(value),
                "source": source,
                "hint": f"…{value[-4:]}" if value else None,
            }
        return out

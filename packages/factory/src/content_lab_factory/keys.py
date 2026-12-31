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
    "instagram": ("INSTAGRAM_ACCESS_TOKEN", "Meta access token"),
    "youtube": ("YOUTUBE_API_KEY", "YouTube search"),
    "anthropic": ("ANTHROPIC_API_KEY", "Claude"),
    "gemini": ("GEMINI_API_KEY", "Gemini"),
    "pexels": ("PEXELS_API_KEY", "Pexels (free stock video)"),
    "pixabay": ("PIXABAY_API_KEY", "Pixabay (free stock video)"),
    "openai": ("OPENAI_API_KEY", "ChatGPT (OpenAI)"),
    # Optional, read-only use: the account's daily cost report, for exact "money left".
    "anthropic_admin": ("ANTHROPIC_ADMIN_KEY", "Claude admin key"),
    "openai_admin": ("OPENAI_ADMIN_KEY", "OpenAI admin key"),
}
ENV_ALIASES = {
    "instagram": ("INSTAGRAM_ACCESS_TOKEN",),
    "youtube": ("YOUTUBE_API_KEY",),
    "gemini": ("GEMINI_API_KEY", "GOOGLE_API_KEY"),
    "anthropic": ("ANTHROPIC_API_KEY",),
    "pexels": ("PEXELS_API_KEY",),
    "pixabay": ("PIXABAY_API_KEY",),
    "openai": ("OPENAI_API_KEY",),
    "anthropic_admin": ("ANTHROPIC_ADMIN_KEY",),
    "openai_admin": ("OPENAI_ADMIN_KEY",),
}
# A normal key pasted where an admin key goes: say so plainly instead of failing later.
WRONG_KIND = {
    "anthropic_admin": (
        "sk-ant-api",
        "that's a normal Claude key. The admin key starts with sk-ant-admin",
    ),
    "openai_admin": (
        "sk-proj-",
        "that's a normal OpenAI project key. Make an admin key on the Admin keys page",
    ),
}


_LOCK = threading.Lock()  # one save at a time, so two cards saved together keep both keys


class KeyError_(ValueError):
    pass


def _clean(value: str, *, limit: int = 400) -> str:
    value = value.strip().strip("'\"").strip()
    if value.lower().startswith("bearer "):
        value = value[7:].strip()
    if value and (len(value) < 20 or len(value) > limit or re.search(r"\s", value)):
        raise KeyError_("that doesn't look like an API key (it should be one long line, no spaces)")
    return value


def write_private(path: Path, data: dict[str, str]) -> None:
    """Replace the file in one go, readable only by this user."""

    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.stem}.{os.getpid()}.{threading.get_ident()}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    os.replace(tmp, path)


class PageTokens:
    """One Instagram token per page of ours, kept like the keys and never sent to the browser."""

    def __init__(self, data_dir: Path) -> None:
        self.path = data_dir / "page-tokens.json"

    @staticmethod
    def clean(value: str) -> str:
        return _clean(value, limit=4096)

    def all(self) -> dict[str, str]:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            return {}
        return {str(k): str(v) for k, v in data.items() if v}

    def save(self, page_id: str, token: str) -> None:
        with _LOCK:
            data = self.all()
            data.pop(page_id, None)
            if token:
                data[page_id] = token
            write_private(self.path, data)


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
            name: _clean(value, limit=4096 if name == "instagram" else 400)
            for name, value in updates.items()
            if name in KEYS and value is not None
        }
        for name, cleaned in cleaned_updates.items():
            wrong = WRONG_KIND.get(name)
            if wrong and cleaned.startswith(wrong[0]):
                raise KeyError_(wrong[1])
        with _LOCK:
            data = self.saved()
            for name, cleaned in cleaned_updates.items():
                if cleaned:
                    data[name] = cleaned
                else:
                    data.pop(name, None)
            write_private(self.path, data)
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
                "hint": f"…{value[-4:]}" if value and name != "instagram" else None,
            }
        return out

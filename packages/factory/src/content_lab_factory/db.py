"""SQLite storage: one file, one user, no server to run.

JSON-shaped fields are stored as TEXT and decoded by the store helpers. Every write goes
through :class:`Database`, which serialises access with a lock (SQLite + threads).
"""

from __future__ import annotations

import json
import sqlite3
import threading
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager, suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS counters (prefix TEXT PRIMARY KEY, next INTEGER NOT NULL);

-- The asset bank. id is permanent and human-readable (BG_0001, SCENE_0042, HOOK_0007).
CREATE TABLE IF NOT EXISTS assets (
  id TEXT PRIMARY KEY,
  kind TEXT NOT NULL,
  title TEXT NOT NULL,
  status TEXT NOT NULL,                 -- draft | approved | rejected | retired
  page_id TEXT,                         -- NULL = usable by any page
  tags TEXT NOT NULL DEFAULT '{}',      -- {"niche": [...], "emotion": [...], ...}
  attrs TEXT NOT NULL DEFAULT '{}',     -- width/height/duration/has_alpha/text/spec
  cast_ids TEXT NOT NULL DEFAULT '[]',  -- characters shown in this asset
  rights TEXT NOT NULL DEFAULT '{}',    -- source, licence, expires, notes
  provenance TEXT NOT NULL DEFAULT '{}',-- how it was made: provider, model, prompt, sources, cost
  flags TEXT NOT NULL DEFAULT '[]',     -- e.g. "placeholder", "looks_fake"
  current_version INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS assets_kind ON assets(kind, status);

CREATE TABLE IF NOT EXISTS asset_versions (
  asset_id TEXT NOT NULL REFERENCES assets(id),
  version INTEGER NOT NULL,
  file TEXT,                            -- path relative to the files dir
  sha256 TEXT,
  mime TEXT,
  bytes INTEGER,
  note TEXT,
  created_at TEXT NOT NULL,
  PRIMARY KEY (asset_id, version)
);

-- Which assets suit each other (set by hand or learned later). Stored once per pair (a < b).
CREATE TABLE IF NOT EXISTS compatibility (
  a TEXT NOT NULL, b TEXT NOT NULL, score REAL NOT NULL, reason TEXT,
  PRIMARY KEY (a, b)
);

-- Every time an asset goes into a reel, and how it was transformed there.
CREATE TABLE IF NOT EXISTS asset_usage (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  asset_id TEXT NOT NULL,
  reel_id TEXT NOT NULL,
  page_id TEXT,
  role TEXT,
  decision TEXT,                        -- reuse | reuse_with_transform | create
  transform TEXT NOT NULL DEFAULT '{}',
  used_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS usage_asset ON asset_usage(asset_id, used_at);

CREATE TABLE IF NOT EXISTS pages (
  id TEXT PRIMARY KEY,
  handle TEXT NOT NULL,
  platform TEXT NOT NULL,
  status TEXT NOT NULL,                 -- active | paused
  dna TEXT NOT NULL DEFAULT '{}',
  dna_status TEXT NOT NULL DEFAULT 'none', -- none | draft | approved
  daily_target INTEGER NOT NULL DEFAULT 3,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS page_sources (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  page_id TEXT NOT NULL,
  kind TEXT NOT NULL,                   -- screenshot | caption | note | insights
  file TEXT,
  text TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS characters (
  id TEXT PRIMARY KEY,                  -- PERSON_001
  page_id TEXT,
  name TEXT NOT NULL,
  status TEXT NOT NULL,                 -- draft | approved | retired
  profile TEXT NOT NULL DEFAULT '{}',
  reference_asset_ids TEXT NOT NULL DEFAULT '[]',
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS templates (
  id TEXT PRIMARY KEY,                  -- TPL_001
  name TEXT NOT NULL,
  page_id TEXT,
  status TEXT NOT NULL,                 -- draft | active | archived
  description TEXT NOT NULL DEFAULT '',
  spec TEXT NOT NULL DEFAULT '{}',
  version INTEGER NOT NULL DEFAULT 1,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reels (
  id TEXT PRIMARY KEY,                  -- REEL_0001
  page_id TEXT,
  template_id TEXT,
  family_id TEXT,
  variant TEXT,
  status TEXT NOT NULL,                 -- planned | rendering | ready | failed | approved | killed | posted
  plan TEXT NOT NULL DEFAULT '{}',
  recipe TEXT NOT NULL DEFAULT '{}',
  qa TEXT NOT NULL DEFAULT '{}',
  package_dir TEXT,
  cost_gbp REAL NOT NULL DEFAULT 0,
  error TEXT,
  for_date TEXT,
  posted_at TEXT,
  post_url TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS reels_page ON reels(page_id, status, for_date);

CREATE TABLE IF NOT EXISTS repost_sources (
  page_id TEXT NOT NULL, handle TEXT NOT NULL, reason TEXT NOT NULL,
  state TEXT NOT NULL DEFAULT 'ask', confirmed TEXT, note TEXT DEFAULT '',
  last_day TEXT, error TEXT, PRIMARY KEY(page_id,handle)
);
CREATE TABLE IF NOT EXISTS repost_items (
  id TEXT PRIMARY KEY, page_id TEXT NOT NULL, handle TEXT NOT NULL,
  original TEXT NOT NULL, link TEXT NOT NULL, multiple REAL NOT NULL,
  stage TEXT NOT NULL, reason TEXT NOT NULL DEFAULT '', caption TEXT DEFAULT '',
  scripture INTEGER DEFAULT 0, cleared INTEGER DEFAULT 0, credited INTEGER DEFAULT 0, digest TEXT,
  owners_unknown INTEGER DEFAULT 0,
  UNIQUE(page_id,original)
);
CREATE TABLE IF NOT EXISTS repost_owners (
  item TEXT NOT NULL, handle TEXT NOT NULL, PRIMARY KEY(item,handle)
);
-- Keep the receipt even if a restored database no longer has the reel.
CREATE TABLE IF NOT EXISTS instagram_posts (
  reel_id TEXT PRIMARY KEY, page_id TEXT NOT NULL, state TEXT NOT NULL,
  scheduled TEXT NOT NULL, caption TEXT NOT NULL, kind TEXT NOT NULL,
  attempts INTEGER NOT NULL DEFAULT 0, retry_at TEXT,
  container_id TEXT, media_id TEXT, posted_at TEXT, permalink TEXT, error TEXT
);
CREATE TABLE IF NOT EXISTS auto_candidates (reel_id TEXT PRIMARY KEY, page_id TEXT);
CREATE TRIGGER IF NOT EXISTS remember_new_reel AFTER INSERT ON reels
WHEN json_extract((SELECT value FROM settings WHERE key='posting:'||NEW.page_id),'$.mode')='auto'
BEGIN
  INSERT INTO auto_candidates VALUES(NEW.id,NEW.page_id);
END;
CREATE TRIGGER IF NOT EXISTS cancel_post AFTER UPDATE OF status,page_id ON reels
WHEN NEW.status NOT IN ('approved','posted') OR NEW.page_id IS NOT OLD.page_id
BEGIN
  DELETE FROM instagram_posts WHERE reel_id=NEW.id AND state IN ('queued','retry','failed','tested');
END;

-- A manual Mark posted is just as final as a successful API call.
CREATE TRIGGER IF NOT EXISTS remember_post AFTER UPDATE OF status ON reels
WHEN NEW.status='posted'
BEGIN
  INSERT INTO instagram_posts(reel_id,page_id,state,kind,scheduled,caption,posted_at,permalink)
  VALUES(NEW.id,coalesce(NEW.page_id,''),'posted','manual',NEW.updated_at,'',NEW.posted_at,NEW.post_url)
  ON CONFLICT(reel_id) DO UPDATE SET state='posted',posted_at=NEW.posted_at,
      permalink=NEW.post_url,error=NULL;
END;

CREATE TABLE IF NOT EXISTS results (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  reel_id TEXT NOT NULL,
  views INTEGER, reach INTEGER, likes INTEGER, comments INTEGER, shares INTEGER,
  saves INTEGER, follows INTEGER,
  avg_watch_seconds REAL, retention_pct REAL,
  skip_pct REAL,                        -- views that skipped in the first 3 seconds
  hours_after_post REAL,
  note TEXT,
  entered_at TEXT NOT NULL
);

-- Every paid call (or blocked attempt). cost_gbp is the estimate at call time.
CREATE TABLE IF NOT EXISTS spend (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  at TEXT NOT NULL,
  month TEXT NOT NULL,                  -- YYYY-MM in the configured timezone
  provider TEXT NOT NULL,
  model TEXT,
  purpose TEXT NOT NULL,
  units TEXT NOT NULL DEFAULT '{}',
  cost_gbp REAL NOT NULL,
  subject TEXT,                         -- asset / reel / page id it was for
  status TEXT NOT NULL DEFAULT 'ok'     -- ok | failed | blocked
);
CREATE INDEX IF NOT EXISTS spend_month ON spend(month);

-- Paid calls running right now and the most each can cost. Kept here, not in memory, so a
-- crash can't hide a call that was already paid for.
CREATE TABLE IF NOT EXISTS spend_holds (
  token TEXT PRIMARY KEY,
  gbp REAL NOT NULL,
  expires REAL NOT NULL,                -- seconds since 1970
  provider TEXT NOT NULL,
  model TEXT,
  purpose TEXT NOT NULL,
  subject TEXT
);

CREATE TABLE IF NOT EXISTS instagram_pages (
  handle TEXT PRIMARY KEY,
  niche TEXT NOT NULL,
  last_day TEXT,
  checked_at TEXT,
  error TEXT
);
CREATE TABLE IF NOT EXISTS instagram_reels (
  handle TEXT NOT NULL REFERENCES instagram_pages(handle) ON DELETE CASCADE,
  media_id TEXT NOT NULL,
  published TEXT NOT NULL,
  caption TEXT NOT NULL,
  likes INTEGER,
  comments INTEGER,
  views INTEGER,
  score REAL,
  learned INTEGER NOT NULL DEFAULT 0,
  PRIMARY KEY(handle, media_id)
);

CREATE TABLE IF NOT EXISTS sightings (
  id TEXT PRIMARY KEY,                  -- SEEN_0001
  source TEXT NOT NULL,                 -- screenshot | pasted | watchlist
  file TEXT,                            -- path relative to the files dir
  link TEXT,
  note TEXT,
  status TEXT NOT NULL,                 -- reading | read | waiting | failed | not_a_reel
  reading TEXT NOT NULL DEFAULT '{}',
  error TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS sightings_created ON sightings(created_at);

-- Things a page keeps returning to, and the posts planned for it (studio/routine.py).
CREATE TABLE IF NOT EXISTS storylines (
  id TEXT PRIMARY KEY,                  -- STORY_001
  page_id TEXT NOT NULL,
  name TEXT NOT NULL,
  premise TEXT NOT NULL DEFAULT '',     -- what keeps coming back, and why people would too
  who TEXT NOT NULL DEFAULT '',  -- who or what is always the same, and how it looks
  direction TEXT NOT NULL DEFAULT '',   -- where it could go next, loosely
  status TEXT NOT NULL,                 -- active | resting | ended
  made_by TEXT NOT NULL,                -- page | you
  locked INTEGER NOT NULL DEFAULT 0,    -- edited by the user: the planner can't change it
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS planned_posts (
  id TEXT PRIMARY KEY,                  -- POST_0001
  page_id TEXT NOT NULL,
  position REAL NOT NULL,               -- order in the queue; days are worked out from it
  topic TEXT NOT NULL,
  first_picture TEXT NOT NULL DEFAULT '',
  why TEXT NOT NULL DEFAULT '',
  this_time TEXT NOT NULL DEFAULT '',   -- what is new in its storyline
  storyline_id TEXT,
  kind TEXT NOT NULL,                   -- text | animation
  template_id TEXT,                     -- for a text reel; NULL = whichever rested longest
  only_on TEXT,                         -- a date it must go out on, else NULL
  status TEXT NOT NULL,                 -- planned | starting | made | again | removed
  made_by TEXT NOT NULL,                -- page | you
  locked INTEGER NOT NULL DEFAULT 0,    -- typed or edited by the user: never replanned
  reel_id TEXT,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS planned_posts_page ON planned_posts(page_id, status, position);

-- The paper trail: what happened, to what, and why.
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  at TEXT NOT NULL,
  subject TEXT NOT NULL,
  kind TEXT NOT NULL,
  detail TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS events_subject ON events(subject, at);
"""

JSON_COLUMNS = frozenset(
    {
        "left_out",
        "tags",
        "attrs",
        "cast_ids",
        "rights",
        "provenance",
        "flags",
        "transform",
        "dna",
        "profile",
        "reference_asset_ids",
        "spec",
        "plan",
        "recipe",
        "qa",
        "units",
        "detail",
        "reading",
    }
)


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def decode_row(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    out: dict[str, Any] = {}
    for key in row.keys():  # noqa: SIM118 - sqlite3.Row is not a mapping
        value = row[key]
        if key in JSON_COLUMNS and isinstance(value, str):
            with suppress(json.JSONDecodeError):
                value = json.loads(value)
        out[key] = value
    return out


class Database:
    @contextmanager
    def exclusive(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            yield self._conn

    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._lock = threading.RLock()
        with self._lock:
            # executescript manages its own transaction.
            self._conn.executescript(SCHEMA)
            # Added 2026-12-23: databases made before then lack the column.
            columns = {r[1] for r in self._conn.execute("PRAGMA table_info(results)")}
            if "skip_pct" not in columns:
                self._conn.execute("ALTER TABLE results ADD COLUMN skip_pct REAL")
            columns = {r[1] for r in self._conn.execute("PRAGMA table_info(repost_sources)")}
            for name, kind in {
                "add_credit": "INTEGER NOT NULL DEFAULT 1",
                "search_status": "TEXT",
                "searched_at": "TEXT",
                "checked": "INTEGER DEFAULT 0",
                "standouts": "INTEGER DEFAULT 0",
                "ready": "INTEGER DEFAULT 0",
                "left_out": "TEXT DEFAULT '{}'",
            }.items():
                if name not in columns:
                    self._conn.execute(f"ALTER TABLE repost_sources ADD COLUMN {name} {kind}")
            # Added 2026-12-31: reposts asked for by a button press, and what each video looks like.
            columns = {r[1] for r in self._conn.execute("PRAGMA table_info(repost_items)")}
            for name, kind in (
                ("route", "TEXT DEFAULT 'official'"),
                ("demand", "INTEGER DEFAULT 0"),
                ("look", "TEXT DEFAULT ''"),
            ):
                if name not in columns:
                    self._conn.execute(f"ALTER TABLE repost_items ADD COLUMN {name} {kind}")
            self._conn.execute(
                "INSERT OR IGNORE INTO meta(key, value) VALUES ('schema_version', ?)",
                (str(SCHEMA_VERSION),),
            )

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        """One transaction; nested calls join the outer one."""

        with self._lock:
            if self._conn.in_transaction:
                yield self._conn
                return
            self._conn.execute("BEGIN IMMEDIATE")
            try:
                yield self._conn
            except BaseException:
                self._conn.execute("ROLLBACK")
                raise
            self._conn.execute("COMMIT")

    def execute(self, sql: str, params: Sequence[Any] | Mapping[str, Any] = ()) -> sqlite3.Cursor:
        with self._lock:
            return self._conn.execute(sql, params)

    def one(
        self, sql: str, params: Sequence[Any] | Mapping[str, Any] = ()
    ) -> dict[str, Any] | None:
        with self._lock:
            return decode_row(self._conn.execute(sql, params).fetchone())

    def all(self, sql: str, params: Sequence[Any] | Mapping[str, Any] = ()) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(sql, params).fetchall()
        return [decode_row(r) for r in rows if r is not None]  # type: ignore[misc]

    def scalar(self, sql: str, params: Sequence[Any] = ()) -> Any:
        with self._lock:
            row = self._conn.execute(sql, params).fetchone()
        return None if row is None else row[0]

    def next_id(self, prefix: str, width: int = 4) -> str:
        """Permanent readable ids: BG_0001, BG_0002, ... never reused."""

        with self.tx() as conn:
            row = conn.execute("SELECT next FROM counters WHERE prefix = ?", (prefix,)).fetchone()
            number = int(row[0]) if row else 1
            conn.execute(
                "INSERT INTO counters(prefix, next) VALUES (?, ?) "
                "ON CONFLICT(prefix) DO UPDATE SET next = excluded.next",
                (prefix, number + 1),
            )
        return f"{prefix}_{number:0{width}d}"

    def get_setting(self, key: str, default: Any = None) -> Any:
        row = self.one("SELECT value FROM settings WHERE key = ?", (key,))
        if row is None:
            return default
        try:
            return json.loads(row["value"])
        except json.JSONDecodeError:
            return default

    def set_setting(self, key: str, value: Any) -> None:
        self.execute(
            "INSERT INTO settings(key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, json.dumps(value)),
        )

    def log_event(self, subject: str, kind: str, detail: Mapping[str, Any] | None = None) -> None:
        self.execute(
            "INSERT INTO events(at, subject, kind, detail) VALUES (?, ?, ?, ?)",
            (now_iso(), subject, kind, dumps(dict(detail or {}))),
        )

    def events_for(self, subject: str, limit: int = 100) -> list[dict[str, Any]]:
        return self.all(
            "SELECT at, kind, detail FROM events WHERE subject = ? ORDER BY id DESC LIMIT ?",
            (subject, limit),
        )

    def close(self) -> None:
        with self._lock:
            self._conn.close()

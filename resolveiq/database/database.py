"""SQLite connection and timestamp helpers (implemented in the foundation so everyone can develop).

Owner: Prakash. Other modules use `connect()` and the helpers below; they never
open their own connections with different settings.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from resolveiq.core.settings import get_settings

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def to_db_timestamp(value: datetime) -> str:
    """Aware datetime -> canonical UTC text. Naive datetimes are rejected."""
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("naive datetime: use timezone-aware UTC datetimes")
    return value.astimezone(timezone.utc).isoformat(timespec="seconds")


def from_db_timestamp(value: str | None) -> datetime | None:
    if value is None:
        return None
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        raise ValueError(f"stored timestamp without timezone: {value!r}")
    return parsed.astimezone(timezone.utc)


def _resolve_path(db_path: Path | str | None) -> Path | str:
    if db_path == ":memory:":
        return ":memory:"
    path = Path(db_path) if db_path is not None else get_settings().db_path
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def get_connection(db_path: Path | str | None = None) -> sqlite3.Connection:
    """Open a connection with the project-wide settings (Row factory, foreign keys on)."""
    conn = sqlite3.connect(_resolve_path(db_path), timeout=10, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def connect(db_path: Path | str | None = None) -> Iterator[sqlite3.Connection]:
    """Transaction scope: commits on success, rolls back on error, always closes."""
    conn = get_connection(db_path)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: Path | str | None = None) -> Path | str:
    """Create all tables if they do not exist. Safe to run repeatedly."""
    target = _resolve_path(db_path)
    with connect(target) as conn:
        conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))
    return target


if __name__ == "__main__":
    print(f"Initialised database at {init_db()}")

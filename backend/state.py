"""
backend/state.py
----------------
SQLite state store using aiosqlite (WAL mode).
Handles all DB reads/writes for keyword states, alert history, and
system health key-value pairs.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

import aiosqlite

logger = logging.getLogger(__name__)

# Default DB path — can be overridden via the DB_PATH env var or the
# StateStore constructor.
DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "mailbox.db"


class StateStore:
    """Async SQLite wrapper for all application state."""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # Internal helper — async context manager for a configured connection
    # ------------------------------------------------------------------

    @asynccontextmanager
    async def _db(self):
        """
        Yields an aiosqlite connection with row_factory + WAL mode set.
        Usage:  async with self._db() as db: ...
        """
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            await db.execute("PRAGMA journal_mode=WAL")
            await db.execute("PRAGMA synchronous=NORMAL")
            yield db

    # ------------------------------------------------------------------
    # Schema initialisation
    # ------------------------------------------------------------------

    async def init_db(self) -> None:
        """Create tables if they don't exist. Safe to call on every startup."""
        async with self._db() as db:
            await db.executescript("""
                CREATE TABLE IF NOT EXISTS keyword_state (
                    group_name        TEXT PRIMARY KEY,
                    mailbox_id        TEXT,
                    status            TEXT    DEFAULT 'OK',
                    last_seen_at      DATETIME,
                    last_checked_at   DATETIME,
                    last_alert_sent_at DATETIME,
                    alert_count       INTEGER DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS alert_history (
                    id           INTEGER PRIMARY KEY AUTOINCREMENT,
                    group_name   TEXT,
                    status       TEXT,
                    message      TEXT,
                    triggered_at DATETIME DEFAULT CURRENT_TIMESTAMP
                );

                CREATE TABLE IF NOT EXISTS system_health (
                    key        TEXT PRIMARY KEY,
                    value      TEXT,
                    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
                );
            """)
            await db.commit()
        logger.info("Database initialised at %s", self.db_path)

    # ------------------------------------------------------------------
    # keyword_state CRUD
    # ------------------------------------------------------------------

    async def get_keyword_state(self, group_name: str) -> dict[str, Any] | None:
        """Return the row for a single group, or None if not yet inserted."""
        async with self._db() as db:
            cursor = await db.execute(
                "SELECT * FROM keyword_state WHERE group_name = ?",
                (group_name,),
            )
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def upsert_keyword_state(self, group_name: str, **fields: Any) -> None:
        """
        Insert or update a keyword_state row.

        Only the columns explicitly passed as keyword arguments are written;
        the rest keep their existing values (or the column default on INSERT).
        """
        async with self._db() as db:
            # Check if the row exists first
            cursor = await db.execute(
                "SELECT 1 FROM keyword_state WHERE group_name = ?",
                (group_name,),
            )
            exists = await cursor.fetchone()

            if exists:
                if fields:
                    set_clause = ", ".join(f"{k} = ?" for k in fields)
                    values = list(fields.values()) + [group_name]
                    await db.execute(
                        f"UPDATE keyword_state SET {set_clause} WHERE group_name = ?",
                        values,
                    )
            else:
                # New row — include group_name plus any supplied fields
                cols = ["group_name"] + list(fields.keys())
                placeholders = ", ".join("?" for _ in cols)
                col_clause = ", ".join(cols)
                values = [group_name] + list(fields.values())
                await db.execute(
                    f"INSERT INTO keyword_state ({col_clause}) VALUES ({placeholders})",
                    values,
                )
            await db.commit()

    async def get_all_status(self) -> list[dict[str, Any]]:
        """Return all keyword_state rows as a list of dicts."""
        async with self._db() as db:
            cursor = await db.execute(
                "SELECT * FROM keyword_state ORDER BY group_name"
            )
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # alert_history
    # ------------------------------------------------------------------

    async def append_alert_history(
        self, group_name: str, status: str, message: str
    ) -> None:
        """Append an immutable alert event to the history table."""
        async with self._db() as db:
            await db.execute(
                """
                INSERT INTO alert_history (group_name, status, message, triggered_at)
                VALUES (?, ?, ?, ?)
                """,
                (group_name, status, message, datetime.utcnow().isoformat()),
            )
            await db.commit()

    async def get_recent_alerts(self, limit: int = 50) -> list[dict[str, Any]]:
        """Return the most recent alert events, newest first."""
        async with self._db() as db:
            cursor = await db.execute(
                """
                SELECT * FROM alert_history
                ORDER BY triggered_at DESC
                LIMIT ?
                """,
                (limit,),
            )
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]

    # ------------------------------------------------------------------
    # system_health key-value
    # ------------------------------------------------------------------

    async def set_health(self, key: str, value: str) -> None:
        """Upsert a system health key/value pair."""
        async with self._db() as db:
            await db.execute(
                """
                INSERT INTO system_health (key, value, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value      = excluded.value,
                    updated_at = excluded.updated_at
                """,
                (key, value, datetime.utcnow().isoformat()),
            )
            await db.commit()

    async def get_health(self, key: str) -> str | None:
        """Return the stored value for a health key, or None."""
        async with self._db() as db:
            cursor = await db.execute(
                "SELECT value FROM system_health WHERE key = ?",
                (key,),
            )
            row = await cursor.fetchone()
            return row["value"] if row else None

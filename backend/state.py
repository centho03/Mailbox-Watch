import aiosqlite
import os
from datetime import datetime
from typing import Optional, Any, Dict, List

def window_start(state: Dict[str, Any]) -> Optional[datetime]:
    """When the current arrival window began: the last email, or the start of monitoring if that is later"""
    times = [datetime.fromisoformat(state[key]) for key in ("last_seen_at", "monitoring_since") if state.get(key)]
    return max(times, default=None)

class SQLiteStateStore:
    def __init__(self, db_path: str = "data/mailbox.db"):
        self.db_path = db_path
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)

    def _connect(self) -> aiosqlite.Connection:
        # aiosqlite runs each connection in a thread. If a task is cancelled while connecting,
        # a non-daemon thread would be left behind and stop the process from exiting.
        connection = aiosqlite.connect(self.db_path)
        connection.daemon = True
        return connection

    async def init_db(self):
        async with self._connect() as db:
            await db.execute("PRAGMA journal_mode=WAL")
            await db.execute("PRAGMA synchronous=NORMAL")

            await db.execute("""
            CREATE TABLE IF NOT EXISTS keyword_state (
                group_name TEXT PRIMARY KEY,
                mailbox_id TEXT,
                status TEXT DEFAULT 'OK',
                last_seen_at DATETIME,
                last_checked_at DATETIME,
                last_alert_sent_at DATETIME,
                alert_count INTEGER DEFAULT 0,
                monitoring_since DATETIME
            )""")

            # Databases created before this column existed
            cursor = await db.execute("PRAGMA table_info(keyword_state)")
            if "monitoring_since" not in [row[1] for row in await cursor.fetchall()]:
                await db.execute("ALTER TABLE keyword_state ADD COLUMN monitoring_since DATETIME")

            await db.execute("""
            CREATE TABLE IF NOT EXISTS alert_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                group_name TEXT,
                status TEXT,
                message TEXT,
                triggered_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )""")

            await db.execute("""
            CREATE TABLE IF NOT EXISTS system_health (
                key TEXT PRIMARY KEY,
                value TEXT,
                updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )""")

            await db.commit()

    async def get_keyword_state(self, group_name: str) -> Optional[Dict[str, Any]]:
        async with self._connect() as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("SELECT * FROM keyword_state WHERE group_name = ?", (group_name,))
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def upsert_keyword_state(self, group_name: str, **fields):
        if not fields:
            return
            
        columns = list(fields.keys())
        values = list(fields.values())
        
        state = await self.get_keyword_state(group_name)
        async with self._connect() as db:
            if not state:
                col_names = ", ".join(["group_name"] + columns)
                placeholders = ", ".join(["?"] * (len(columns) + 1))
                query = f"INSERT INTO keyword_state ({col_names}) VALUES ({placeholders})"
                await db.execute(query, [group_name] + values)
            else:
                set_clause = ", ".join([f"{col} = ?" for col in columns])
                query = f"UPDATE keyword_state SET {set_clause} WHERE group_name = ?"
                await db.execute(query, values + [group_name])
            await db.commit()

    async def append_alert_history(self, group_name: str, status: str, message: str):
        async with self._connect() as db:
            await db.execute(
                "INSERT INTO alert_history (group_name, status, message) VALUES (?, ?, ?)",
                (group_name, status, message)
            )
            await db.commit()

    async def get_all_status(self) -> List[Dict[str, Any]]:
        async with self._connect() as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("SELECT * FROM keyword_state")
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def get_recent_alerts(self, limit: int = 50) -> List[Dict[str, Any]]:
        async with self._connect() as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM alert_history ORDER BY id DESC LIMIT ?", (limit,)
            )
            rows = await cursor.fetchall()
            return [dict(row) for row in rows]

    async def set_health(self, key: str, value: str):
        async with self._connect() as db:
            cursor = await db.execute("SELECT key FROM system_health WHERE key = ?", (key,))
            if await cursor.fetchone():
                await db.execute(
                    "UPDATE system_health SET value = ?, updated_at = CURRENT_TIMESTAMP WHERE key = ?",
                    (value, key)
                )
            else:
                await db.execute("INSERT INTO system_health (key, value) VALUES (?, ?)", (key, value))
            await db.commit()

    async def get_health(self, key: str) -> Optional[str]:
        async with self._connect() as db:
            cursor = await db.execute("SELECT value FROM system_health WHERE key = ?", (key,))
            row = await cursor.fetchone()
            return row[0] if row else None

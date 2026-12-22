import asyncio
import sqlite3

from backend.state import SQLiteStateStore


def test_upgrades_a_database_from_an_older_version(tmp_path):
    path = str(tmp_path / "old.db")
    with sqlite3.connect(path) as db:
        db.execute("""CREATE TABLE keyword_state (group_name TEXT PRIMARY KEY, mailbox_id TEXT, status TEXT DEFAULT 'OK',
                      last_seen_at DATETIME, last_checked_at DATETIME, last_alert_sent_at DATETIME,
                      alert_count INTEGER DEFAULT 0)""")
        db.execute("INSERT INTO keyword_state (group_name, last_seen_at) VALUES ('Report', '2026-01-01 10:00:00')")
    store = SQLiteStateStore(path)
    for _ in range(2):  # running it again must be harmless
        asyncio.run(store.init_db())
    state = asyncio.run(store.get_keyword_state("Report"))
    assert state["last_seen_at"] == "2026-01-01 10:00:00" and state["monitoring_since"] is None

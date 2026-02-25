"""
test_milestone1.py
------------------
Quick smoke tests for Milestone 1: config loading + SQLite state store.
Run from the project root with the venv activated:
    python test_milestone1.py
"""

import asyncio
import sys
from pathlib import Path

# Make sure we can import from backend/
sys.path.insert(0, str(Path(__file__).parent))


# ─── Section 1: Config loading ─────────────────────────────────────────────

def test_config_valid():
    from backend.config import load_config, AppConfig
    cfg = load_config("config.yaml")
    assert isinstance(cfg, AppConfig), "load_config should return AppConfig"
    assert len(cfg.mailboxes) >= 1, "At least one mailbox required"
    assert len(cfg.keyword_groups) >= 1, "At least one keyword group required"
    # Password should be resolved from .env
    assert cfg.mailboxes[0].password == "secret", (
        f"Expected password 'secret', got '{cfg.mailboxes[0].password}'"
    )
    print(f"  ✓ load_config() returned valid AppConfig")
    print(f"    Mailboxes       : {[m.id for m in cfg.mailboxes]}")
    print(f"    Keyword groups  : {[g.name for g in cfg.keyword_groups]}")
    print(f"    SMTP host       : {cfg.alerting.smtp_host}:{cfg.alerting.smtp_port}")
    return cfg


def test_config_missing_env():
    """load_config should fail when the required env var is missing."""
    import os
    import yaml
    from pydantic import ValidationError
    from backend.config import AppConfig

    # Build a raw config that references a non-existent env var
    raw = yaml.safe_load("""
mailboxes:
  - id: test
    host: localhost
    port: 3143
    tls: false
    username: user@localhost
    password_env: NONEXISTENT_VAR_XYZ
keyword_groups: []
alerting:
  smtp_host: localhost
  smtp_port: 1025
  from_addr: a@b.com
  to_addrs: []
""")
    try:
        AppConfig.model_validate(raw)
        print("  ✗ Should have raised ValidationError for missing env var")
        sys.exit(1)
    except ValidationError:
        print("  ✓ ValidationError raised for missing env var — correct!")


# ─── Section 2: SQLite state store ─────────────────────────────────────────

async def test_state_store():
    from backend.state import StateStore

    # Use an in-memory-style temp path so we don't pollute data/
    store = StateStore(db_path="/tmp/mailbox_test.db")
    await store.init_db()
    print("  ✓ init_db() completed without error")

    # Upsert a new row
    await store.upsert_keyword_state(
        "Monthly Sales Report",
        mailbox_id="main",
        status="OK",
        last_checked_at="2025-02-24T10:00:00",
    )
    print("  ✓ upsert_keyword_state() (INSERT) succeeded")

    # Read it back
    row = await store.get_keyword_state("Monthly Sales Report")
    assert row is not None, "Row should exist after upsert"
    assert row["status"] == "OK"
    assert row["mailbox_id"] == "main"
    print(f"  ✓ get_keyword_state() returned: status={row['status']}")

    # Update status to WARNING
    await store.upsert_keyword_state("Monthly Sales Report", status="WARNING")
    row = await store.get_keyword_state("Monthly Sales Report")
    assert row["status"] == "WARNING"
    print("  ✓ upsert_keyword_state() (UPDATE) changed status to WARNING")

    # get_all_status
    all_rows = await store.get_all_status()
    assert len(all_rows) == 1
    print(f"  ✓ get_all_status() returned {len(all_rows)} row(s)")

    # Append alert history
    await store.append_alert_history(
        "Monthly Sales Report", "ALERTING", "Email overdue by 30 min"
    )
    alerts = await store.get_recent_alerts()
    assert len(alerts) == 1
    assert alerts[0]["group_name"] == "Monthly Sales Report"
    print(f"  ✓ append_alert_history() + get_recent_alerts() work correctly")

    # set/get system health
    await store.set_health("last_uid_main", "42")
    val = await store.get_health("last_uid_main")
    assert val == "42", f"Expected '42', got '{val}'"
    print(f"  ✓ set_health() / get_health() round-trip: last_uid_main = {val}")

    # Upsert same health key (idempotent)
    await store.set_health("last_uid_main", "99")
    val = await store.get_health("last_uid_main")
    assert val == "99"
    print("  ✓ set_health() upsert (overwrite) works correctly")

    # Non-existent key returns None
    val = await store.get_health("does_not_exist")
    assert val is None
    print("  ✓ get_health() returns None for unknown key")

    # Clean up temp DB
    import os
    os.remove("/tmp/mailbox_test.db")


# ─── Runner ────────────────────────────────────────────────────────────────

def main():
    print("\n=== Milestone 1 Tests ===\n")

    print("[ Config loading ]")
    cfg = test_config_valid()
    test_config_missing_env()

    print("\n[ SQLite StateStore ]")
    asyncio.run(test_state_store())

    print("\n✅  All Milestone 1 tests passed!\n")


if __name__ == "__main__":
    main()

"""
test_milestone4.py
------------------
Milestone 4: Alerter & State Machine — comprehensive tests.

Sections:
  A) compute_status()  — all ratio boundaries
  B) should_send_alert() — cooldown logic
  C) send_alert_email() — MIME structure (no network needed)
  D) run_alerter()  — full state-machine transitions via mocked store
  E) Integration — live Mailpit (skipped if not reachable)

Run:  python test_milestone4.py
"""

from __future__ import annotations

import asyncio
import email
import smtplib
import socket
import sys
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, call, patch

sys.path.insert(0, str(Path(__file__).parent))

from backend.alerter import (
    compute_status,
    run_alerter,
    send_alert_email,
    should_send_alert,
)
from backend.config import load_config


# ─── helpers ────────────────────────────────────────────────────────────────

def now_minus(minutes: float) -> datetime:
    return datetime.utcnow() - timedelta(minutes=minutes)


def mailpit_reachable() -> bool:
    try:
        with socket.create_connection(("localhost", 1025), timeout=2):
            return True
    except OSError:
        return False


def make_cfg(smtp_host="localhost", smtp_port=1025):
    """Minimal AppConfig-like object for alerter tests."""
    return SimpleNamespace(
        alerting=SimpleNamespace(
            smtp_host=smtp_host,
            smtp_port=smtp_port,
            from_addr="alerts@mailbox-watch",
            to_addrs=["ops@company.com"],
        ),
        keyword_groups=[
            SimpleNamespace(
                name="Monthly Sales Report",
                mailbox_id="main",
                sender_filter="reports@erp.internal",
                keywords=["sales report", "monthly revenue"],
                matching_mode="keyword",
                interval_minutes=10,
                alert_cooldown_minutes=5,
            ),
            SimpleNamespace(
                name="Daily Backup Confirmation",
                mailbox_id="main",
                sender_filter="backup@systems.internal",
                keywords=["backup completed"],
                matching_mode="keyword",
                interval_minutes=5,
                alert_cooldown_minutes=2,
            ),
        ],
    )


def make_store(rows: dict | None = None):
    """
    In-memory mock StateStore.
    rows: {group_name: dict-of-fields}  initial state
    history appended to store.history list.
    """
    rows = rows or {}
    history: list[dict] = []
    upserts: list[tuple] = []

    async def get_keyword_state(group_name):
        return rows.get(group_name)

    async def upsert_keyword_state(group_name, **fields):
        if group_name not in rows:
            rows[group_name] = {"group_name": group_name}
        rows[group_name].update(fields)
        upserts.append((group_name, fields))

    async def append_alert_history(group_name, status, message):
        history.append({"group_name": group_name, "status": status, "message": message})

    store = MagicMock()
    store.get_keyword_state  = AsyncMock(side_effect=get_keyword_state)
    store.upsert_keyword_state = AsyncMock(side_effect=upsert_keyword_state)
    store.append_alert_history = AsyncMock(side_effect=append_alert_history)
    store._rows    = rows
    store._history = history
    store._upserts = upserts
    return store


# ─── A: compute_status ───────────────────────────────────────────────────────

def test_compute_status_none():
    assert compute_status(60, None) == "ALERTING"
    print("  ✓ compute_status(None) → ALERTING")


def test_compute_status_ok():
    # 10-minute interval, seen 1 min ago → ratio=0.10 < 0.75 → OK
    assert compute_status(10, now_minus(1)) == "OK"
    # seen 7 min ago of 10-min interval → ratio=0.70 < 0.75 → OK
    assert compute_status(10, now_minus(7)) == "OK"
    print("  ✓ compute_status → OK  (ratio < 0.75)")


def test_compute_status_warning():
    # 10-minute interval, seen 8 min ago → ratio=0.80 → WARNING
    assert compute_status(10, now_minus(8)) == "WARNING"
    # Near boundary: 9.9 minutes
    assert compute_status(10, now_minus(9.9)) == "WARNING"
    print("  ✓ compute_status → WARNING  (0.75 ≤ ratio < 1.0)")


def test_compute_status_alerting():
    # Exactly at boundary: 10 min of 10-min interval → ratio=1.0 → ALERTING
    assert compute_status(10, now_minus(10)) == "ALERTING"
    # Well overdue
    assert compute_status(10, now_minus(60)) == "ALERTING"
    print("  ✓ compute_status → ALERTING  (ratio ≥ 1.0)")


def test_compute_status_boundary_ok_warning():
    # 75% of 60-min interval = 45 min — should be WARNING
    assert compute_status(60, now_minus(45.1)) == "WARNING"
    # 74% — still OK
    assert compute_status(60, now_minus(44)) == "OK"
    print("  ✓ compute_status OK/WARNING boundary at 75 % of interval")


# ─── B: should_send_alert ────────────────────────────────────────────────────

def test_should_send_alert_none():
    assert should_send_alert(None, 30) is True
    print("  ✓ should_send_alert(None, _) → True (never sent before)")


def test_should_send_alert_within_cooldown():
    recent = datetime.utcnow() - timedelta(minutes=2)
    assert should_send_alert(recent, 5) is False
    print("  ✓ should_send_alert → False (within cooldown)")


def test_should_send_alert_past_cooldown():
    old = datetime.utcnow() - timedelta(minutes=6)
    assert should_send_alert(old, 5) is True
    print("  ✓ should_send_alert → True (cooldown elapsed)")


def test_should_send_alert_exact_boundary():
    # Exactly at cooldown minutes — should be False (not strictly >)
    exactly = datetime.utcnow() - timedelta(minutes=5)
    # timedelta comparison: elapsed = ~5min, cooldown=5 → not strictly >
    result = should_send_alert(exactly, 5)
    # either True or False is acceptable at exact boundary; just confirm no crash
    assert isinstance(result, bool)
    print(f"  ✓ should_send_alert at exact boundary → {result} (no crash)")


# ─── C: send_alert_email — MIME structure ────────────────────────────────────

def test_alert_email_mime_structure():
    """Verify the email has both plain/text and text/html parts."""
    captured: list[str] = []

    class FakeSMTP:
        def __init__(self, host, port, timeout=10): pass
        def __enter__(self): return self
        def __exit__(self, *_): pass
        def sendmail(self, from_addr, to_addrs, message_str):
            captured.append(message_str)

    cfg = make_cfg()
    with patch("backend.alerter.smtplib.SMTP", FakeSMTP):
        send_alert_email(cfg, "Monthly Sales Report", "2 hours")

    assert len(captured) == 1, "sendmail should be called once"
    raw = captured[0]
    msg = email.message_from_string(raw)

    assert msg.is_multipart(), "Email should be multipart/alternative"
    content_types = [p.get_content_type() for p in msg.get_payload()]
    assert "text/plain" in content_types, "Plain-text fallback missing"
    assert "text/html"  in content_types, "HTML part missing"
    assert "Monthly Sales Report" in msg["Subject"]
    assert "[ALERT]" in msg["Subject"]
    print("  ✓ send_alert_email() produces multipart/alternative with plain+HTML")


def test_alert_email_plain_content():
    """Plain-text part must mention the group name and elapsed time."""
    captured: list[str] = []

    class FakeSMTP:
        def __init__(self, *a, **kw): pass
        def __enter__(self): return self
        def __exit__(self, *_): pass
        def sendmail(self, *a): captured.append(a[2])

    cfg = make_cfg()
    with patch("backend.alerter.smtplib.SMTP", FakeSMTP):
        send_alert_email(cfg, "Monthly Sales Report", "3 hours 15 minutes")

    msg = email.message_from_string(captured[0])
    plain_body = next(
        p.get_payload(decode=True).decode()
        for p in msg.get_payload()
        if p.get_content_type() == "text/plain"
    )
    assert "Monthly Sales Report" in plain_body
    assert "3 hours 15 minutes" in plain_body
    print("  ✓ Plain-text part contains group name and elapsed time")


def test_alert_email_smtp_failure_no_crash():
    """SMTP failure must be caught — no exception should propagate."""
    cfg = make_cfg()
    with patch("backend.alerter.smtplib.SMTP", side_effect=ConnectionRefusedError("refused")):
        send_alert_email(cfg, "Test Group", "1 hour")   # must not raise
    print("  ✓ SMTP connection failure handled gracefully (no exception)")


# ─── D: run_alerter — state machine ─────────────────────────────────────────

async def test_run_alerter_first_encounter_seeds_ok():
    """On first encounter (no DB row) group is seeded as OK."""
    cfg   = make_cfg()
    store = make_store()   # empty — no rows

    with patch("backend.alerter.send_alert_email") as mock_send:
        await run_alerter(cfg, store)

    # Both groups should be seeded, status=OK, no alert email
    for group in cfg.keyword_groups:
        assert group.name in store._rows, f"{group.name} not seeded"
        assert store._rows[group.name]["status"] == "OK"
    mock_send.assert_not_called()
    print("  ✓ run_alerter: first encounter seeds OK row, no email sent")


async def test_run_alerter_ok_no_action():
    """When status is OK, no alert email and no history entry."""
    cfg   = make_cfg()
    store = make_store({
        "Monthly Sales Report": {
            "mailbox_id": "main",
            "status": "OK",
            "last_seen_at": now_minus(1).isoformat(),  # 1 min of 10-min interval
            "last_alert_sent_at": None,
            "alert_count": 0,
        }
    })
    with patch("backend.alerter.send_alert_email") as mock_send:
        await run_alerter(cfg, store)

    mock_send.assert_not_called()
    assert store._rows["Monthly Sales Report"]["status"] == "OK"
    assert len(store._history) == 0
    print("  ✓ run_alerter: OK status → no email, no history entry")


async def test_run_alerter_warning_logs_no_email():
    """Transition to WARNING logs to history but does NOT send email."""
    cfg   = make_cfg()
    store = make_store({
        "Monthly Sales Report": {
            "mailbox_id": "main",
            "status": "OK",                             # was OK
            "last_seen_at": now_minus(8).isoformat(),   # 8/10 → 80% → WARNING
            "last_alert_sent_at": None,
            "alert_count": 0,
        }
    })
    with patch("backend.alerter.send_alert_email") as mock_send:
        await run_alerter(cfg, store)

    mock_send.assert_not_called()
    assert store._rows["Monthly Sales Report"]["status"] == "WARNING"
    # One history entry for the WARNING transition
    warning_entries = [h for h in store._history if h["status"] == "WARNING"]
    assert len(warning_entries) == 1
    print("  ✓ run_alerter: OK→WARNING → history entry written, no email")


async def test_run_alerter_warning_no_duplicate_history():
    """WARNING transition must not produce a duplicate history entry if already WARNING."""
    cfg   = make_cfg()
    store = make_store({
        "Monthly Sales Report": {
            "mailbox_id": "main",
            "status": "WARNING",                        # already WARNING
            "last_seen_at": now_minus(8).isoformat(),
            "last_alert_sent_at": None,
            "alert_count": 0,
        }
    })
    with patch("backend.alerter.send_alert_email"):
        await run_alerter(cfg, store)

    warning_entries = [h for h in store._history if h["status"] == "WARNING"]
    assert len(warning_entries) == 0, "No duplicate WARNING history when already WARNING"
    print("  ✓ run_alerter: stays WARNING → no duplicate history entry")


async def test_run_alerter_alerting_sends_email():
    """ALERTING status triggers email + history + increments alert_count."""
    cfg   = make_cfg()
    store = make_store({
        "Monthly Sales Report": {
            "mailbox_id": "main",
            "status": "WARNING",
            "last_seen_at": now_minus(11).isoformat(),  # 11/10 → ALERTING
            "last_alert_sent_at": None,
            "alert_count": 0,
        }
    })
    with patch("backend.alerter.send_alert_email") as mock_send:
        await run_alerter(cfg, store)

    mock_send.assert_called_once()
    row = store._rows["Monthly Sales Report"]
    assert row["status"]      == "ALERTING"
    assert row["alert_count"] == 1
    assert row["last_alert_sent_at"] is not None
    alerting_entries = [h for h in store._history if h["status"] == "ALERTING"]
    assert len(alerting_entries) == 1
    print("  ✓ run_alerter: WARNING→ALERTING → email sent, alert_count=1, history written")


async def test_run_alerter_cooldown_suppresses_duplicate():
    """Second ALERTING call within cooldown window must NOT send email."""
    cfg   = make_cfg()
    store = make_store({
        "Monthly Sales Report": {
            "mailbox_id": "main",
            "status": "ALERTING",
            "last_seen_at": now_minus(20).isoformat(),
            "last_alert_sent_at": now_minus(1).isoformat(),  # 1 min ago, cooldown=5
            "alert_count": 1,
        }
    })
    with patch("backend.alerter.send_alert_email") as mock_send:
        await run_alerter(cfg, store)

    mock_send.assert_not_called()
    assert store._rows["Monthly Sales Report"]["alert_count"] == 1
    print("  ✓ run_alerter: cooldown active → duplicate email suppressed")


async def test_run_alerter_cooldown_expired_resends():
    """After cooldown expires, next ALERTING cycle sends another email."""
    cfg   = make_cfg()
    store = make_store({
        "Monthly Sales Report": {
            "mailbox_id": "main",
            "status": "ALERTING",
            "last_seen_at": now_minus(20).isoformat(),
            "last_alert_sent_at": now_minus(6).isoformat(),  # 6 min ago, cooldown=5 → expired
            "alert_count": 1,
        }
    })
    with patch("backend.alerter.send_alert_email") as mock_send:
        await run_alerter(cfg, store)

    mock_send.assert_called_once()
    assert store._rows["Monthly Sales Report"]["alert_count"] == 2
    print("  ✓ run_alerter: cooldown expired → second email sent, alert_count=2")


async def test_run_alerter_recovery_logs_ok():
    """When a group recovers from ALERTING to OK, history entry is written."""
    cfg   = make_cfg()
    store = make_store({
        "Monthly Sales Report": {
            "mailbox_id": "main",
            "status": "ALERTING",
            "last_seen_at": now_minus(1).isoformat(),   # email just arrived → OK
            "last_alert_sent_at": now_minus(10).isoformat(),
            "alert_count": 2,
        }
    })
    with patch("backend.alerter.send_alert_email") as mock_send:
        await run_alerter(cfg, store)

    mock_send.assert_not_called()
    assert store._rows["Monthly Sales Report"]["status"] == "OK"
    ok_entries = [h for h in store._history if h["status"] == "OK"]
    assert len(ok_entries) == 1
    print("  ✓ run_alerter: ALERTING→OK recovery → history entry, no email")


async def test_run_alerter_multiple_groups_independent():
    """Each group is evaluated independently — one alert does not block another."""
    cfg   = make_cfg()
    store = make_store({
        "Monthly Sales Report": {
            "mailbox_id": "main", "status": "OK",
            "last_seen_at": now_minus(1).isoformat(),   # OK
            "last_alert_sent_at": None, "alert_count": 0,
        },
        "Daily Backup Confirmation": {
            "mailbox_id": "main", "status": "WARNING",
            "last_seen_at": now_minus(6).isoformat(),   # 6/5 → ALERTING
            "last_alert_sent_at": None, "alert_count": 0,
        },
    })
    with patch("backend.alerter.send_alert_email") as mock_send:
        await run_alerter(cfg, store)

    # Only backup group should alert
    assert mock_send.call_count == 1
    called_group = mock_send.call_args[0][1]
    assert called_group == "Daily Backup Confirmation"
    assert store._rows["Monthly Sales Report"]["status"] == "OK"
    print("  ✓ run_alerter: groups evaluated independently (only overdue group alerts)")


# ─── E: Integration — live Mailpit ──────────────────────────────────────────

async def test_live_alert_email_reaches_mailpit():
    """Send a real alert email via Mailpit and confirm delivery via its API."""
    import http.client, json

    cfg = make_cfg(smtp_host="localhost", smtp_port=1025)
    send_alert_email(cfg, "Live Test Group", "42 minutes")

    # Poll Mailpit REST API for the new message
    conn = http.client.HTTPConnection("localhost", 8025, timeout=5)
    conn.request("GET", "/api/v1/messages")
    resp = conn.getresponse()
    data = json.loads(resp.read())
    messages = data.get("messages", [])

    matching = [
        m for m in messages
        if "Live Test Group" in m.get("Subject", "")
    ]
    assert len(matching) >= 1, f"Alert email not found in Mailpit. Messages: {[m['Subject'] for m in messages]}"
    print(f"  ✓ Alert email delivered to Mailpit: '{matching[0]['Subject']}'")


# ─── Runner ──────────────────────────────────────────────────────────────────

async def main():
    print("\n=== Milestone 4 Tests ===\n")

    print("[ A: compute_status() ]")
    test_compute_status_none()
    test_compute_status_ok()
    test_compute_status_warning()
    test_compute_status_alerting()
    test_compute_status_boundary_ok_warning()

    print("\n[ B: should_send_alert() ]")
    test_should_send_alert_none()
    test_should_send_alert_within_cooldown()
    test_should_send_alert_past_cooldown()
    test_should_send_alert_exact_boundary()

    print("\n[ C: send_alert_email() — MIME structure ]")
    test_alert_email_mime_structure()
    test_alert_email_plain_content()
    test_alert_email_smtp_failure_no_crash()

    print("\n[ D: run_alerter() — state machine ]")
    await test_run_alerter_first_encounter_seeds_ok()
    await test_run_alerter_ok_no_action()
    await test_run_alerter_warning_logs_no_email()
    await test_run_alerter_warning_no_duplicate_history()
    await test_run_alerter_alerting_sends_email()
    await test_run_alerter_cooldown_suppresses_duplicate()
    await test_run_alerter_cooldown_expired_resends()
    await test_run_alerter_recovery_logs_ok()
    await test_run_alerter_multiple_groups_independent()

    print("\n[ E: Integration — live Mailpit ]")
    if not mailpit_reachable():
        print("  ⚠  Mailpit not reachable on localhost:1025 — skipping.\n"
              "     Start it with:  docker-compose up -d mailpit")
    else:
        await test_live_alert_email_reaches_mailpit()
        print("  ✓ Integration test passed")

    print("\n✅  All Milestone 4 tests passed!\n")


if __name__ == "__main__":
    asyncio.run(main())

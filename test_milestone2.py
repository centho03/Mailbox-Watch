"""
test_milestone2.py
------------------
Tests for Milestone 2: IMAP Poller + email parsing.

Sections:
  A) Unit tests — parse_message, matcher tiers (no network needed)
  B) Integration test — requires Greenmail running on localhost:3143/3025
     Run:  docker-compose up -d greenmail mailpit
     Then: python test_milestone2.py

The integration section auto-skips if Greenmail is unreachable.
"""

import asyncio
import email
import smtplib
import socket
import sys
import time
from email.mime.text import MIMEText
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from backend.matcher import (
    ParsedEmail,
    match,
    parse_message,
    tier1_sender_match,
    tier2_regex_match,
)
from backend.config import load_config

# ─── helpers ────────────────────────────────────────────────────────────────

def make_raw_email(
    subject: str,
    body: str,
    from_addr: str = "reports@erp.internal",
    to_addr: str = "monitor@localhost",
) -> bytes:
    msg = MIMEText(body)
    msg["Subject"] = subject
    msg["From"] = from_addr
    msg["To"] = to_addr
    return msg.as_bytes()


def greenmail_reachable() -> bool:
    try:
        with socket.create_connection(("localhost", 3025), timeout=2):
            return True
    except OSError:
        return False


# ─── A: Unit tests ──────────────────────────────────────────────────────────

def test_parse_message():
    raw = make_raw_email(
        subject="Monthly Sales Report Q1",
        body="Please find the monthly revenue figures attached.",
    )
    parsed = parse_message(uid=101, raw_bytes=raw)
    assert parsed.uid == 101
    assert "Monthly Sales Report" in parsed.subject
    assert "monthly revenue" in parsed.body.lower()
    assert "reports@erp.internal" in parsed.sender
    print("  ✓ parse_message() correctly decodes subject, sender, body")


def test_tier1_sender_match():
    assert tier1_sender_match("Reports <reports@erp.internal>", "reports@erp.internal")
    assert tier1_sender_match("reports@erp.internal", "erp.internal")   # domain match
    assert not tier1_sender_match("boss@other.com", "reports@erp.internal")
    print("  ✓ tier1_sender_match() works correctly")


def test_tier2_regex_match():
    assert tier2_regex_match("Monthly Revenue Summary", ["sales report", "monthly revenue"])
    assert tier2_regex_match("sales report Q1", ["sales report"])
    assert tier2_regex_match("SALES REPORT", ["sales report"])          # case-insensitive
    assert not tier2_regex_match("hello world", ["sales report", "monthly revenue"])
    assert not tier2_regex_match("anything", [])                         # empty keywords
    print("  ✓ tier2_regex_match() works correctly (case-insensitive)")


async def test_match_pipeline():
    cfg = load_config("config.yaml")
    group = cfg.keyword_groups[0]   # Monthly Sales Report

    # Should match: right sender + keyword hit
    raw = make_raw_email("Monthly Sales Report Q1", "monthly revenue included")
    parsed = parse_message(1, raw)
    assert await match(parsed, group, llm_enabled=False)
    print("  ✓ match() returns True for correct sender + keyword")

    # Should NOT match: wrong sender (T1 blocks it)
    raw2 = make_raw_email(
        "Monthly Sales Report Q1", "monthly revenue",
        from_addr="random@other.com"
    )
    parsed2 = parse_message(2, raw2)
    assert not await match(parsed2, group, llm_enabled=False)
    print("  ✓ match() returns False when sender doesn't pass T1 filter")

    # Should NOT match: right sender but no keywords
    raw3 = make_raw_email("Hello", "nothing relevant here")
    parsed3 = parse_message(3, raw3)
    assert not await match(parsed3, group, llm_enabled=False)
    print("  ✓ match() returns False when keywords don't match")


# ─── B: Integration tests (Greenmail) ───────────────────────────────────────

def send_test_email_to_greenmail(
    subject: str,
    body: str,
    from_addr: str = "reports@erp.internal",
    to_addr: str = "monitor@localhost",
):
    msg = MIMEText(body)
    msg["Subject"] = subject
    msg["From"] = from_addr
    msg["To"] = to_addr
    with smtplib.SMTP("localhost", 3025, timeout=5) as s:
        s.sendmail(from_addr, [to_addr], msg.as_string())


async def test_imap_connection():
    """Verify we can connect, login, and search in Greenmail."""
    import asyncio
    from imapclient import IMAPClient

    loop = asyncio.get_event_loop()

    def _connect():
        c = IMAPClient("localhost", port=3143, ssl=False, timeout=5)
        c.login("monitor", "secret")
        c.select_folder("INBOX")
        return c

    client = await loop.run_in_executor(None, _connect)
    print("  ✓ IMAP connected and INBOX selected on Greenmail")

    def _search(c):
        return c.search(["ALL"])

    uids_before = await loop.run_in_executor(None, _search, client)
    print(f"  ✓ INBOX currently has {len(uids_before)} message(s)")

    # Send a matching test email via Greenmail SMTP
    send_test_email_to_greenmail(
        subject="Monthly Sales Report Q1",
        body="monthly revenue figures for Q1 are here",
    )
    print("  ✓ Test email delivered to Greenmail via SMTP")

    # Allow Greenmail a moment to process
    await asyncio.sleep(1)

    uids_after = await loop.run_in_executor(None, _search, client)
    new_count = len(uids_after) - len(uids_before)
    assert new_count >= 1, f"Expected at least 1 new message, got {new_count}"
    print(f"  ✓ Greenmail INBOX grew by {new_count} message(s) after SMTP delivery")

    def _logout(c):
        c.logout()
    await loop.run_in_executor(None, _logout, client)


async def test_full_poller_cycle():
    """
    Run one real poll cycle against Greenmail:
      1. Send a matching email
      2. Start poller, poll once
      3. Verify last_seen_at is updated in SQLite
    """
    from backend.state import StateStore
    from backend.poller import IMAPPoller

    cfg = load_config("config.yaml")

    # Point mailbox at localhost for local testing
    cfg.mailboxes[0].host = "localhost"
    cfg.mailboxes[0].port = 3143
    cfg.mailboxes[0].username = "monitor"   # GreenMail 2.x uses local-part only
    cfg.alerting.smtp_host = "localhost"

    store = StateStore("/tmp/poller_test.db")
    await store.init_db()

    # Send the matching email first
    send_test_email_to_greenmail(
        subject="Monthly Sales Report Q2",
        body="sales report and monthly revenue data enclosed",
    )
    await asyncio.sleep(1)

    # Create poller and run one poll cycle directly
    poller = IMAPPoller(cfg.mailboxes[0], cfg, store)
    await poller._ensure_connected()
    await poller._poll_once()
    await poller._disconnect()

    # Check SQLite for the match
    row = await store.get_keyword_state("Monthly Sales Report")
    assert row is not None, "keyword_state row should exist after poll"
    assert row["last_seen_at"] is not None, "last_seen_at should be set after match"
    assert row["status"] == "OK", f"Expected OK, got {row['status']}"

    print(f"  ✓ Poller poll cycle updated 'Monthly Sales Report':")
    print(f"    status       = {row['status']}")
    print(f"    last_seen_at = {row['last_seen_at']}")

    # Check UID watermark was advanced
    uid_val = await store.get_health("last_uid_main")
    assert uid_val is not None and int(uid_val) > 0
    print(f"  ✓ UID watermark advanced to {uid_val}")

    # Confirm restart safety: second poll should find no new messages
    await poller._ensure_connected()
    await poller._poll_once()
    await poller._disconnect()
    print("  ✓ Second poll cycle (no new messages) completed without error")

    import os
    os.remove("/tmp/poller_test.db")


# ─── Runner ─────────────────────────────────────────────────────────────────

async def main():
    print("\n=== Milestone 2 Tests ===\n")

    print("[ A: Unit tests — no network required ]")
    test_parse_message()
    test_tier1_sender_match()
    test_tier2_regex_match()
    await test_match_pipeline()

    print("\n[ B: Integration tests — Greenmail required ]")
    if not greenmail_reachable():
        print(
            "  ⚠  Greenmail not reachable on localhost:3025 — skipping integration tests.\n"
            "     Start it with:  docker-compose up -d greenmail mailpit\n"
            "     Then re-run this script."
        )
    else:
        await test_imap_connection()
        await test_full_poller_cycle()
        print("  ✓ All integration tests passed")

    print("\n✅  Milestone 2 tests complete!\n")


if __name__ == "__main__":
    asyncio.run(main())

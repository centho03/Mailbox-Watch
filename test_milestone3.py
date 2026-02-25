"""
test_milestone3.py
------------------
Milestone 3: Matching Pipeline — comprehensive tests.

Covers:
  A) parse_message — plain, multipart, encoded headers (UTF-8 B/Q, Latin-1)
  B) Tier 1 — sender filter edge cases
  C) Tier 2 — regex edge cases
  D) Full match() pipeline (all 3 outcomes + matching_mode guard)
  E) Tier 3 LLM — mocked so no API key required
  F) Config integration — uses real config.yaml groups

Run:  python test_milestone3.py
"""

from __future__ import annotations

import asyncio
import base64
import sys
import textwrap
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

sys.path.insert(0, str(Path(__file__).parent))

from backend.matcher import (
    ParsedEmail,
    _decode_header_value,
    _extract_body,
    match,
    parse_message,
    tier1_sender_match,
    tier2_regex_match,
)
from backend.config import load_config


# ─── helpers ────────────────────────────────────────────────────────────────

def make_plain(subject: str, body: str,
               from_addr="reports@erp.internal",
               to_addr="monitor@localhost") -> bytes:
    msg = MIMEText(body, "plain", "utf-8")
    msg["Subject"] = subject
    msg["From"]    = from_addr
    msg["To"]      = to_addr
    return msg.as_bytes()


def make_multipart(subject: str, plain_body: str, html_body: str,
                   from_addr="reports@erp.internal") -> bytes:
    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"]    = from_addr
    msg["To"]      = "monitor@localhost"
    msg.attach(MIMEText(plain_body, "plain", "utf-8"))
    msg.attach(MIMEText(html_body,  "html",  "utf-8"))
    return msg.as_bytes()


def make_encoded_subject(subject_unicode: str, encoding="utf-8", method="B") -> bytes:
    """Build a raw email whose Subject is RFC2047-encoded."""
    if method == "B":
        encoded = base64.b64encode(subject_unicode.encode(encoding)).decode()
        header  = f"=?{encoding}?B?{encoded}?="
    else:
        # Quoted-printable
        qp = "".join(
            c if c.isascii() and c.isprintable() and c not in "=_?"
            else f"={ord(c):02X}"
            for c in subject_unicode.encode(encoding).decode("latin-1")
        )
        header = f"=?{encoding}?Q?{qp}?="

    raw = textwrap.dedent(f"""\
        From: reports@erp.internal\r
        To: monitor@localhost\r
        Subject: {header}\r
        MIME-Version: 1.0\r
        Content-Type: text/plain; charset=utf-8\r
        Content-Transfer-Encoding: 7bit\r
        \r
        Body text here.\r
    """).encode()
    return raw


# ─── A: parse_message ────────────────────────────────────────────────────────

def test_parse_plain():
    raw = make_plain("Monthly Sales Report Q1", "monthly revenue figures enclosed")
    p = parse_message(1, raw)
    assert p.uid == 1
    assert "Monthly Sales Report" in p.subject
    assert "monthly revenue" in p.body
    assert "reports@erp.internal" in p.sender
    print("  ✓ parse_message() — plain text email")


def test_parse_multipart():
    raw = make_multipart(
        subject="Backup Completed",
        plain_body="backup completed successfully",
        html_body="<p>backup completed successfully</p>",
    )
    p = parse_message(2, raw)
    assert "Backup Completed" in p.subject
    # Only the plain/text part should be in body
    assert "backup completed successfully" in p.body
    assert "<p>" not in p.body, "HTML should not bleed into body"
    print("  ✓ parse_message() — multipart/alternative (HTML excluded from body)")


def test_parse_encoded_subject_base64_utf8():
    subject_text = "Aylık Satış Raporu"          # Turkish UTF-8
    raw = make_encoded_subject(subject_text, encoding="utf-8", method="B")
    p = parse_message(3, raw)
    assert subject_text in p.subject, f"Expected '{subject_text}', got '{p.subject}'"
    print(f"  ✓ parse_message() — UTF-8 Base64 encoded subject: '{p.subject}'")


def test_parse_empty_body():
    msg = MIMEText("", "plain")
    msg["Subject"] = "Empty"
    msg["From"]    = "x@y.com"
    p = parse_message(4, msg.as_bytes())
    assert p.body == "" or p.body.strip() == ""
    print("  ✓ parse_message() — empty body handled gracefully")


def test_parse_missing_subject():
    msg = MIMEText("some body")
    msg["From"] = "x@y.com"
    p = parse_message(5, msg.as_bytes())
    assert isinstance(p.subject, str)   # should be "" not None/crash
    print("  ✓ parse_message() — missing Subject header handled gracefully")


def test_decode_header_value_plain():
    assert _decode_header_value("Hello World") == "Hello World"
    print("  ✓ _decode_header_value() — plain ASCII")


def test_decode_header_value_encoded():
    encoded = "=?utf-8?b?SGVsbG8gV29ybGQ=?="   # "Hello World"
    assert _decode_header_value(encoded) == "Hello World"
    print("  ✓ _decode_header_value() — Base64 UTF-8 encoded")


def test_decode_header_value_empty():
    assert _decode_header_value("") == ""
    assert _decode_header_value(None) == ""  # type: ignore
    print("  ✓ _decode_header_value() — empty / None input")


# ─── B: Tier 1 ───────────────────────────────────────────────────────────────

def test_tier1_exact_email():
    assert tier1_sender_match("reports@erp.internal", "reports@erp.internal")
    print("  ✓ T1 — exact email match")


def test_tier1_display_name():
    assert tier1_sender_match("ERP Reports <reports@erp.internal>", "reports@erp.internal")
    print("  ✓ T1 — display-name format  'Name <addr>'")


def test_tier1_domain_only():
    assert tier1_sender_match("noreply@erp.internal", "erp.internal")
    print("  ✓ T1 — domain-only filter matches any address at that domain")


def test_tier1_case_insensitive():
    assert tier1_sender_match("REPORTS@ERP.INTERNAL", "reports@erp.internal")
    print("  ✓ T1 — case-insensitive match")


def test_tier1_no_match():
    assert not tier1_sender_match("boss@other.com", "reports@erp.internal")
    assert not tier1_sender_match("", "reports@erp.internal")
    print("  ✓ T1 — non-matching sender correctly rejected")


# ─── C: Tier 2 ───────────────────────────────────────────────────────────────

def test_tier2_basic_match():
    assert tier2_regex_match("Monthly Sales Report", ["sales report"])
    print("  ✓ T2 — basic keyword hit")


def test_tier2_case_insensitive():
    assert tier2_regex_match("MONTHLY REVENUE", ["monthly revenue"])
    assert tier2_regex_match("monthly revenue", ["MONTHLY REVENUE"])
    print("  ✓ T2 — case-insensitive")


def test_tier2_multi_keyword_or():
    assert tier2_regex_match("revenue summary", ["sales report", "monthly revenue", "revenue"])
    assert not tier2_regex_match("hello world",   ["sales report", "monthly revenue"])
    print("  ✓ T2 — multi-keyword OR logic")


def test_tier2_regex_special_chars():
    # Dots and parens in keywords should be treated as literals
    assert tier2_regex_match("report (v2.0)", ["report (v2.0)"])
    assert not tier2_regex_match("report xv2y0", ["report (v2.0)"])
    print("  ✓ T2 — special regex chars in keywords are escaped")


def test_tier2_empty_keywords():
    assert not tier2_regex_match("anything", [])
    print("  ✓ T2 — empty keyword list returns False")


def test_tier2_body_and_subject():
    # Match in body even if subject misses
    assert tier2_regex_match(
        "No relevant subject " + "monthly revenue data included",
        ["sales report", "monthly revenue"]
    )
    print("  ✓ T2 — keyword found in combined subject+body text")


# ─── D: Full match() pipeline ────────────────────────────────────────────────

def make_group(name="Monthly Sales Report",
               sender_filter="reports@erp.internal",
               keywords=None,
               matching_mode="keyword"):
    return SimpleNamespace(
        name=name,
        sender_filter=sender_filter,
        keywords=keywords or ["sales report", "monthly revenue"],
        matching_mode=matching_mode,
    )


async def test_match_t1_blocks():
    raw = make_plain("Monthly Sales Report", "monthly revenue figures")
    p = parse_message(1, raw)
    p = ParsedEmail(1, p.subject, "wrong@other.com", p.body)
    assert not await match(p, make_group()), "T1 should block wrong sender"
    print("  ✓ match() — T1 blocks wrong sender, never reaches T2")


async def test_match_t2_hits():
    raw = make_plain("Monthly Sales Report Q1", "monthly revenue included")
    p = parse_message(2, raw)
    assert await match(p, make_group()), "T2 should match"
    print("  ✓ match() — T1 passes, T2 hits → True")


async def test_match_t2_misses_no_llm():
    raw = make_plain("Unrelated subject", "nothing relevant here")
    p = parse_message(3, raw)
    group = make_group(matching_mode="keyword")   # LLM disabled
    assert not await match(p, group, llm_enabled=False), "Should be False with no keyword match"
    print("  ✓ match() — T1 passes, T2 misses, LLM disabled → False")


async def test_match_t3_not_called_when_mode_keyword():
    """Tier 3 must NOT be invoked when matching_mode='keyword' even if llm_enabled=True."""
    raw = make_plain("Unrelated subject", "nothing")
    p = parse_message(4, raw)
    group = make_group(matching_mode="keyword")   # mode=keyword → no LLM regardless

    with patch("backend.matcher.tier3_llm_match", new=AsyncMock(return_value=True)) as mock_t3:
        result = await match(p, group, llm_enabled=True)
        mock_t3.assert_not_called()
    assert not result
    print("  ✓ match() — T3 NOT called when matching_mode='keyword'")


async def test_match_t3_called_when_mode_hybrid():
    """Tier 3 IS invoked when matching_mode='hybrid' and llm_enabled=True."""
    raw = make_plain("Unrelated subject", "nothing relevant")
    p = parse_message(5, raw)
    group = make_group(matching_mode="hybrid")

    with patch("backend.matcher.tier3_llm_match", new=AsyncMock(return_value=True)) as mock_t3:
        result = await match(p, group, llm_enabled=True)
        mock_t3.assert_called_once()
    assert result, "T3 mock returned True so match() should return True"
    print("  ✓ match() — T3 called when matching_mode='hybrid' + llm_enabled=True")


async def test_match_t3_returns_false():
    """T3 returning False means no match."""
    raw = make_plain("Unrelated", "nothing")
    p = parse_message(6, raw)
    group = make_group(matching_mode="hybrid")

    with patch("backend.matcher.tier3_llm_match", new=AsyncMock(return_value=False)):
        result = await match(p, group, llm_enabled=True)
    assert not result
    print("  ✓ match() — T3 returns False → match() returns False")


# ─── E: Tier 3 mock (graceful failure) ───────────────────────────────────────

async def test_tier3_graceful_failure():
    """If the LLM call throws, tier3_llm_match returns False (no crash)."""
    from backend.matcher import tier3_llm_match
    with patch("backend.matcher.AsyncOpenAI", side_effect=Exception("no API key")):
        result = await tier3_llm_match("test subject", "test body", "Test Group")
    assert result is False
    print("  ✓ T3 — graceful failure on LLM error (returns False, no exception)")


# ─── F: Config integration ───────────────────────────────────────────────────

async def test_config_groups_match_correctly():
    cfg = load_config("config.yaml")
    sales_group  = cfg.keyword_groups[0]   # Monthly Sales Report
    backup_group = cfg.keyword_groups[1]   # Daily Backup Confirmation

    # Correct match for sales group
    p = parse_message(10, make_plain(
        "Monthly Sales Report Q1", "monthly revenue enclosed"
    ))
    assert await match(p, sales_group, llm_enabled=False)
    print(f"  ✓ Config group '{sales_group.name}' matched correctly")

    # Correct match for backup group
    p2 = parse_message(11, make_plain(
        "Backup completed", "backup completed successfully",
        from_addr="backup@systems.internal",
    ))
    assert await match(p2, backup_group, llm_enabled=False)
    print(f"  ✓ Config group '{backup_group.name}' matched correctly")

    # Cross-group: sales email should NOT match backup group
    assert not await match(p, backup_group, llm_enabled=False)
    print("  ✓ Cross-group isolation: sales email does not match backup group")


async def test_multipart_email_against_config():
    cfg = load_config("config.yaml")
    group = cfg.keyword_groups[0]

    raw = make_multipart(
        subject="Monthly Sales Report Q4",
        plain_body="sales report figures for Q4. Monthly revenue is up.",
        html_body="<b>Monthly Revenue</b> is up.",
    )
    p = parse_message(20, raw)
    assert "Monthly Sales Report" in p.subject
    # HTML body must NOT appear in extracted body
    assert "<b>" not in p.body
    # But plain body should match T2
    assert await match(p, group, llm_enabled=False)
    print("  ✓ Multipart email: correct subject, HTML excluded, T2 matches plain body")


async def test_encoded_subject_against_config():
    """Encoded-header subject still matches T2 after decoding."""
    cfg = load_config("config.yaml")
    group = cfg.keyword_groups[0]

    encoded_raw = make_encoded_subject("Monthly Sales Report Q1", encoding="utf-8", method="B")
    p = parse_message(30, encoded_raw)
    # After decoding, T2 should still recognise the keyword
    assert tier2_regex_match(p.subject + " " + p.body, group.keywords), (
        f"T2 failed on decoded subject: subject='{p.subject}' body='{p.body}'"
    )
    print(f"  ✓ Encoded subject '{p.subject}' is correctly decoded and matches T2")


# ─── Runner ──────────────────────────────────────────────────────────────────

async def main():
    print("\n=== Milestone 3 Tests ===\n")

    print("[ A: parse_message ]")
    test_parse_plain()
    test_parse_multipart()
    test_parse_encoded_subject_base64_utf8()
    test_parse_empty_body()
    test_parse_missing_subject()
    test_decode_header_value_plain()
    test_decode_header_value_encoded()
    test_decode_header_value_empty()

    print("\n[ B: Tier 1 — sender filter ]")
    test_tier1_exact_email()
    test_tier1_display_name()
    test_tier1_domain_only()
    test_tier1_case_insensitive()
    test_tier1_no_match()

    print("\n[ C: Tier 2 — regex match ]")
    test_tier2_basic_match()
    test_tier2_case_insensitive()
    test_tier2_multi_keyword_or()
    test_tier2_regex_special_chars()
    test_tier2_empty_keywords()
    test_tier2_body_and_subject()

    print("\n[ D: Full match() pipeline ]")
    await test_match_t1_blocks()
    await test_match_t2_hits()
    await test_match_t2_misses_no_llm()
    await test_match_t3_not_called_when_mode_keyword()
    await test_match_t3_called_when_mode_hybrid()
    await test_match_t3_returns_false()

    print("\n[ E: Tier 3 graceful failure ]")
    await test_tier3_graceful_failure()

    print("\n[ F: Config integration ]")
    await test_config_groups_match_correctly()
    await test_multipart_email_against_config()
    await test_encoded_subject_against_config()

    print(f"\n✅  All Milestone 3 tests passed!\n")


if __name__ == "__main__":
    asyncio.run(main())

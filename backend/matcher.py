"""
backend/matcher.py
------------------
Three-tier email matching pipeline.
Tier 1 — Sender filter
Tier 2 — Regex match on subject + body
Tier 3 — LLM semantic match (optional, flag-gated via LLM_ENABLED env + matching_mode=hybrid)
"""

from __future__ import annotations

import email
import logging
import re
from email.header import decode_header
from dataclasses import dataclass, field

# Optional — only needed when LLM tier is enabled
try:
    from openai import AsyncOpenAI
    _OPENAI_AVAILABLE = True
except ImportError:
    _OPENAI_AVAILABLE = False

logger = logging.getLogger(__name__)


@dataclass
class ParsedEmail:
    uid: int
    subject: str
    sender: str
    body: str
    raw: bytes = field(repr=False, default=b"")


def _decode_header_value(raw_header: str) -> str:
    """
    Safely decode an RFC2047-encoded header value (e.g. =?UTF-8?B?...?=).
    Returns a clean Unicode string regardless of encoding.
    """
    parts = decode_header(raw_header or "")
    decoded_parts = []
    for fragment, charset in parts:
        if isinstance(fragment, bytes):
            # charset can be None (plain ASCII fragment) or a charset name
            enc = charset or "utf-8"
            try:
                decoded_parts.append(fragment.decode(enc, errors="replace"))
            except (LookupError, UnicodeDecodeError):
                decoded_parts.append(fragment.decode("utf-8", errors="replace"))
        else:
            decoded_parts.append(fragment)
    return " ".join(p.strip() for p in decoded_parts if p.strip())


def _extract_body(msg: email.message.Message) -> str:
    """
    Extract the plain-text body from a (possibly multipart) RFC822 message.
    Respects the Content-Type charset of each MIME part.
    """
    body_parts: list[str] = []

    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain" and not part.get_filename():
                payload = part.get_payload(decode=True)
                if payload:
                    charset = part.get_content_charset() or "utf-8"
                    try:
                        body_parts.append(payload.decode(charset, errors="replace"))
                    except (LookupError, UnicodeDecodeError):
                        body_parts.append(payload.decode("utf-8", errors="replace"))
    else:
        payload = msg.get_payload(decode=True)
        if payload:
            charset = msg.get_content_charset() or "utf-8"
            try:
                body_parts.append(payload.decode(charset, errors="replace"))
            except (LookupError, UnicodeDecodeError):
                body_parts.append(payload.decode("utf-8", errors="replace"))

    return "\n".join(body_parts)


def parse_message(uid: int, raw_bytes: bytes) -> ParsedEmail:
    """Decode an RFC822 message into a ParsedEmail dataclass."""
    msg = email.message_from_bytes(raw_bytes)
    subject = _decode_header_value(msg.get("Subject", ""))
    sender  = msg.get("From", "")
    body    = _extract_body(msg)
    return ParsedEmail(uid=uid, subject=subject, sender=sender, body=body, raw=raw_bytes)


# ---------------------------------------------------------------------------
# Tier 1 — Sender filter
# ---------------------------------------------------------------------------

def tier1_sender_match(sender: str, sender_filter: str) -> bool:
    return sender_filter.lower() in sender.lower()


# ---------------------------------------------------------------------------
# Tier 2 — Regex keyword match
# ---------------------------------------------------------------------------

def tier2_regex_match(text: str, keywords: list[str]) -> bool:
    if not keywords:
        return False
    combined = "|".join(re.escape(kw) for kw in keywords)
    return bool(re.search(combined, text, re.IGNORECASE))


# ---------------------------------------------------------------------------
# Tier 3 — LLM match (optional)
# ---------------------------------------------------------------------------

async def tier3_llm_match(subject: str, body: str, group_name: str) -> bool:
    """Call GPT-4o-mini to decide if the email relates to the group."""
    try:
        if not _OPENAI_AVAILABLE:
            raise RuntimeError("openai package not installed")
        client = AsyncOpenAI()
        snippet = (subject + " " + body)[:200]
        prompt = (
            f'Does this email relate to "{group_name}"? '
            f'Reply with just YES or NO.\n\n{snippet}'
        )
        response = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=5,
        )
        return "YES" in response.choices[0].message.content.upper()
    except Exception as exc:
        logger.warning("LLM tier3 failed (%s) — treating as no match", exc)
        return False


# ---------------------------------------------------------------------------
# Main match function — runs T1 → T2 → T3
# ---------------------------------------------------------------------------

async def match(parsed: ParsedEmail, group, llm_enabled: bool = False) -> bool:
    """
    Return True if the email matches the keyword group.

    group is a KeywordGroupConfig instance.
    """
    # Tier 1: sender filter
    if not tier1_sender_match(parsed.sender, group.sender_filter):
        logger.debug(
            "UID %s filtered out by sender (from=%s, filter=%s)",
            parsed.uid, parsed.sender, group.sender_filter,
        )
        return False

    # Tier 2: regex against subject + body
    text = parsed.subject + " " + parsed.body
    if tier2_regex_match(text, group.keywords):
        logger.debug("UID %s matched via Tier 2 regex (group=%s)", parsed.uid, group.name)
        return True

    # Tier 3: LLM (only if enabled and mode is hybrid)
    if llm_enabled and group.matching_mode == "hybrid":
        result = await tier3_llm_match(parsed.subject, parsed.body, group.name)
        logger.debug(
            "UID %s Tier 3 LLM result=%s (group=%s)", parsed.uid, result, group.name
        )
        return result

    return False

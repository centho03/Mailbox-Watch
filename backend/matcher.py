import email
import re
import logging
from dataclasses import dataclass
from email.header import decode_header
from typing import List, Optional, Sequence
from datetime import datetime
from openai import AsyncOpenAI

from backend.config import llm_enabled

logger = logging.getLogger(__name__)

@dataclass
class EmailMessage:
    subject: str
    sender: str
    body: str

def parse_message(raw_bytes: bytes) -> EmailMessage:
    msg = email.message_from_bytes(raw_bytes)

    # Decode subject (may be encoded as =?UTF-8?...)
    subject_parts = decode_header(msg.get("Subject", ""))
    subject = " ".join(
        part.decode(enc or "utf-8") if isinstance(part, bytes) else part
        for part, enc in subject_parts
    )

    # Get sender
    sender = msg.get("From", "")

    # Extract body (handle multipart)
    body = ""
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain":
                part_payload = part.get_payload(decode=True)
                if part_payload:
                    body += part_payload.decode("utf-8", errors="ignore")
    else:
        part_payload = msg.get_payload(decode=True)
        if part_payload:
            body = part_payload.decode("utf-8", errors="ignore")

    return EmailMessage(subject=subject, sender=sender, body=body)

def tier1_sender_match(sender: str, sender_filter: Optional[str]) -> bool:
    if not sender_filter:
        return True
    return sender_filter.lower() in sender.lower()

def tier2_regex_match(text: str, keywords: List[str], patterns: Sequence[str] = ()) -> bool:
    if not keywords and not patterns:
        return True
    expressions = [re.escape(kw) for kw in keywords] + list(patterns)
    return any(re.search(expression, text, re.IGNORECASE) for expression in expressions)

async def tier3_llm_match(subject: str, body: str, group_name: str) -> bool:
    snippet = (subject + " " + body)[:200]
    prompt = f'Does this email relate to "{group_name}"? Reply with just YES or NO.\n\n{snippet}'
    try:
        client = AsyncOpenAI()  # uses OPENAI_API_KEY from env
        response = await client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[{"role": "user", "content": prompt}],
            max_tokens=5,
        )
        content = response.choices[0].message.content
        if content:
            return "YES" in content.upper()
        return False
    except Exception as e:
        logger.error(f"LLM match error: {e}")
        return False

class Matcher:
    def __init__(self, app_config, state_store):
        self.app_config = app_config
        self.state_store = state_store
        self.llm_enabled = llm_enabled()
        if not self.llm_enabled:
            for group in app_config.keyword_groups:
                if group.matching_mode == "semantic":
                    logger.error(f"Group '{group.name}' uses semantic matching but LLM_ENABLED is not true; it will never match.")

    async def match_and_process(self, mailbox_id: str, raw_bytes: bytes, received_at: Optional[datetime] = None):
        """received_at: when the mail server got the email (naive UTC); defaults to now"""
        try:
            parsed_email = parse_message(raw_bytes)
        except Exception as e:
            logger.error(f"Failed to parse email: {e}")
            return
            
        logger.debug(f"Matching email from {parsed_email.sender} with subject: {parsed_email.subject}")

        # Check against all keyword groups for this mailbox
        for group in self.app_config.keyword_groups:
            if group.mailbox_id != mailbox_id:
                continue
                
            matched = await self.match(parsed_email, group)
            if matched:
                logger.info(f"MATCH! Group '{group.name}' matched email from {parsed_email.sender}")
                await self._record_match(group.name, mailbox_id, received_at)

    async def _record_match(self, group_name: str, mailbox_id: str, received_at: Optional[datetime]):
        now = datetime.utcnow()
        arrived_at = min(received_at or now, now)  # guard against a mail server clock running ahead

        # Emails can be read out of order, so only ever move last_seen_at forward
        state = await self.state_store.get_keyword_state(group_name)
        last_seen = state.get("last_seen_at") if state else None
        if last_seen and datetime.fromisoformat(last_seen) >= arrived_at:
            return

        if not state:
            # First contact with this group: an old email must not trigger an alert straight away
            await self.state_store.upsert_keyword_state(group_name, monitoring_since=now)

        await self.state_store.upsert_keyword_state(
            group_name,
            mailbox_id=mailbox_id,
            last_seen_at=arrived_at,
            last_checked_at=now,
            last_alert_sent_at=None,  # the next missed window is a new incident
        )

    async def match(self, email_msg: EmailMessage, group) -> bool:
        # Tier 1
        if not tier1_sender_match(email_msg.sender, group.sender_filter):
            return False
            
        # Semantic mode skips the keywords and relies on the LLM alone
        if group.matching_mode == "semantic":
            return self.llm_enabled and await tier3_llm_match(email_msg.subject, email_msg.body, group.name)

        # Tier 2
        text_to_search = email_msg.subject + " " + email_msg.body
        if tier2_regex_match(text_to_search, group.keywords, group.patterns):
            return True
            
        # Tier 3 (LLM) if Tier 2 failed and mode is hybrid
        if group.matching_mode == "hybrid" and self.llm_enabled:
            is_match = await tier3_llm_match(email_msg.subject, email_msg.body, group.name)
            return is_match
            
        return False

"""
backend/poller.py
-----------------
IMAP polling loop per mailbox.

Key design decisions:
- imapclient is synchronous → every blocking call is run via run_in_executor
  so the asyncio event loop is never blocked.
- UID watermarking: after each poll the highest seen UID is stored in
  system_health so we never re-process messages after a restart.
- Exponential backoff (capped at 5 min) on any connection/fetch error.
- After fetching, each message runs through the matcher pipeline; matches
  update last_seen_at in SQLite.
- After matching, the alerter is called to recompute statuses.
"""

from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime
from typing import TYPE_CHECKING

from imapclient import IMAPClient
from imapclient.exceptions import IMAPClientError

from backend.matcher import match, parse_message
from backend.alerter import run_alerter

if TYPE_CHECKING:
    from backend.config import AppConfig, MailboxConfig
    from backend.state import StateStore

logger = logging.getLogger(__name__)

# Key template for storing the UID watermark in system_health
_UID_KEY = "last_uid_{mailbox_id}"


class IMAPPoller:
    """
    One poller instance per mailbox.
    Call `await poller.start()` as an asyncio task.
    """

    def __init__(
        self,
        mailbox_cfg: "MailboxConfig",
        app_config: "AppConfig",
        state_store: "StateStore",
    ):
        self.cfg = mailbox_cfg
        self.app_config = app_config
        self.store = state_store
        self._client: IMAPClient | None = None
        self._fail_count: int = 0
        self._loop = asyncio.get_event_loop()
        self._llm_enabled: bool = os.getenv("LLM_ENABLED", "false").lower() == "true"

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------

    async def start(self) -> None:
        """Main poll loop — designed to run forever as an asyncio task."""
        logger.info(
            "Poller starting for mailbox '%s' (%s:%s)",
            self.cfg.id, self.cfg.host, self.cfg.port,
        )
        while True:
            try:
                await self._poll_once()
                self._fail_count = 0  # reset backoff on success
            except asyncio.CancelledError:
                logger.info("Poller for '%s' cancelled — shutting down", self.cfg.id)
                return
            except Exception as exc:
                logger.error(
                    "Poller error for mailbox '%s': %s", self.cfg.id, exc, exc_info=True
                )
                await self._backoff()
            finally:
                await asyncio.sleep(self.app_config.polling_interval_seconds)

    # ------------------------------------------------------------------
    # IMAP connect / disconnect
    # ------------------------------------------------------------------

    def _blocking_connect(self) -> IMAPClient:
        """Open an IMAP connection (blocking — called via executor)."""
        client = IMAPClient(
            host=self.cfg.host,
            port=self.cfg.port,
            ssl=self.cfg.tls,
            timeout=30,
        )
        client.login(self.cfg.username, self.cfg.password)
        client.select_folder("INBOX")
        logger.info(
            "IMAP connected to %s:%s as %s", self.cfg.host, self.cfg.port, self.cfg.username
        )
        return client

    async def _ensure_connected(self) -> None:
        """Connect if not already connected."""
        if self._client is None:
            self._client = await self._loop.run_in_executor(
                None, self._blocking_connect
            )

    async def _disconnect(self) -> None:
        """Logout and discard the client reference."""
        if self._client is not None:
            try:
                def _logout(c):
                    try:
                        c.logout()
                    except Exception:
                        pass
                await self._loop.run_in_executor(None, _logout, self._client)
            finally:
                self._client = None

    # ------------------------------------------------------------------
    # Core poll cycle
    # ------------------------------------------------------------------

    async def _poll_once(self) -> None:
        """
        Fetch new messages since the UID watermark, run through matcher,
        update state, then call the alerter.
        """
        # ── 1. Determine UID watermark ──────────────────────────────────
        uid_key = _UID_KEY.format(mailbox_id=self.cfg.id)
        watermark_str = await self.store.get_health(uid_key)
        last_uid = int(watermark_str) if watermark_str else 0

        # ── 2. Connect fresh, search, fetch, disconnect — all in one blocking call
        #       so the IMAP server can't drop between connect and search.
        cfg = self.cfg

        def _search_and_fetch():
            client = IMAPClient(
                host=cfg.host,
                port=cfg.port,
                ssl=cfg.tls,
                timeout=30,
            )
            try:
                client.login(cfg.username, cfg.password)
                client.select_folder("INBOX")
                if last_uid == 0:
                    uids = client.search(["UNSEEN"])
                else:
                    uids = client.search(["UID", f"{last_uid + 1}:*"])
                    uids = [u for u in uids if u > last_uid]

                if not uids:
                    return {}

                logger.info(
                    "Mailbox '%s': found %d new message(s) — UIDs %s",
                    cfg.id, len(uids), uids,
                )
                return client.fetch(uids, ["RFC822"])
            finally:
                try:
                    client.logout()
                except Exception:
                    pass

        messages: dict = await self._loop.run_in_executor(None, _search_and_fetch)

        if not messages:
            logger.debug("Mailbox '%s': no new messages", self.cfg.id)
            # Still run alerter so statuses stay current
            await run_alerter(self.app_config, self.store)
            return

        # ── 3. Process each message ───────────────────────────────────────
        max_uid = last_uid
        for uid, data in messages.items():
            raw = data.get(b"RFC822", b"")
            if not raw:
                continue

            parsed = parse_message(uid, raw)
            logger.debug(
                "Processing UID %s: from=%r subject=%r",
                uid, parsed.sender, parsed.subject,
            )

            # Run through all keyword groups for this mailbox
            for group in self.app_config.keyword_groups:
                if group.mailbox_id != self.cfg.id:
                    continue

                matched = await match(parsed, group, llm_enabled=self._llm_enabled)
                if matched:
                    logger.info(
                        "MATCH — UID %s matches group '%s'", uid, group.name
                    )
                    await self.store.upsert_keyword_state(
                        group.name,
                        mailbox_id=self.cfg.id,
                        status="OK",
                        last_seen_at=datetime.utcnow().isoformat(),
                        last_checked_at=datetime.utcnow().isoformat(),
                    )

            max_uid = max(max_uid, uid)

        # ── 4. Advance watermark ──────────────────────────────────────────
        if max_uid > last_uid:
            await self.store.set_health(uid_key, str(max_uid))
            logger.debug("UID watermark for '%s' advanced to %s", self.cfg.id, max_uid)

        # ── 5. Run alerter ────────────────────────────────────────────────
        await run_alerter(self.app_config, self.store)

    # ------------------------------------------------------------------
    # Exponential backoff
    # ------------------------------------------------------------------

    async def _backoff(self) -> None:
        wait = min(2 ** self._fail_count, 300)   # max 5 minutes
        self._fail_count += 1
        logger.info(
            "Poller '%s': retrying in %ds (fail_count=%d)",
            self.cfg.id, wait, self._fail_count,
        )
        await asyncio.sleep(wait)

    # ------------------------------------------------------------------
    # Config hot-reload support (called from API layer in M5)
    # ------------------------------------------------------------------

    def reload_config(self, new_config: "AppConfig") -> None:
        """Replace the app config reference in place (no restart needed)."""
        self.app_config = new_config
        self._llm_enabled = os.getenv("LLM_ENABLED", "false").lower() == "true"
        logger.info("Poller '%s': config reloaded", self.cfg.id)

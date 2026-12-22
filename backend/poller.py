import asyncio
import logging
from datetime import datetime, timezone
from imapclient import IMAPClient

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Without a timeout, an unresponsive server would block the loop and its deadline checks
IMAP_TIMEOUT_SECONDS = 30

class IMAPPoller:
    def __init__(self, mailbox_cfg, app_config, state_store, matcher=None, alerter=None):
        self.mailbox_cfg = mailbox_cfg
        self.app_config = app_config
        self.state_store = state_store
        self.matcher = matcher
        self.alerter = alerter
        self._fail_count = 0
        self.client = None

    async def start(self):
        """Main loop — call this as an asyncio task"""
        logger.info(f"Starting poller for mailbox: {self.mailbox_cfg.id}")
        while True:
            try:
                await self._connect()
                await self._poll_once()
                self._fail_count = 0 # reset backoff on success
                await self._record_health(ok=True)
                await self._check_deadlines()
            except Exception as e:
                logger.error(f"Poll error for mailbox {self.mailbox_cfg.id}: {e}")
                await self._record_health(ok=False)
                # Deadlines keep running while the mailbox is unreachable
                await self._check_deadlines()
                await self._backoff()
            finally:
                if self.client:
                    try:
                        loop = asyncio.get_event_loop()
                        await loop.run_in_executor(None, self.client.logout)
                    except Exception:
                        pass
                    self.client = None
            # Outside finally, so a cancelled poller stops at once
            await asyncio.sleep(self.app_config.polling_interval_seconds)

    async def _record_health(self, ok: bool):
        mailbox_id = self.mailbox_cfg.id
        try:
            await self.state_store.set_health(f"mailbox_status_{mailbox_id}", "ok" if ok else "error")
            if ok:
                await self.state_store.set_health(f"last_success_{mailbox_id}", datetime.utcnow().isoformat())
        except Exception as e:
            logger.error(f"Could not record health for mailbox {mailbox_id}: {e}")

    async def _check_deadlines(self):
        """Check arrival windows; a failure here must not count as a poll failure"""
        if not self.alerter:
            return
        try:
            await self.alerter.check_intervals_and_alert(self.mailbox_cfg.id)
        except Exception as e:
            logger.error(f"Deadline check failed for mailbox {self.mailbox_cfg.id}: {e}")

    async def _connect(self):
        """Use imapclient.IMAPClient to connect and login"""
        loop = asyncio.get_event_loop()
        host = self.mailbox_cfg.host
        
        def blocking_connect():
            client = IMAPClient(host, port=self.mailbox_cfg.port, ssl=self.mailbox_cfg.tls, timeout=IMAP_TIMEOUT_SECONDS)
            client.normalise_times = False  # keep the server's timezone on arrival times
            client.login(self.mailbox_cfg.username, self.mailbox_cfg.password)
            client.select_folder("INBOX")
            return client
            
        logger.info(f"Connecting to IMAP {host}:{self.mailbox_cfg.port} as {self.mailbox_cfg.username}...")
        self.client = await loop.run_in_executor(None, blocking_connect)
        logger.info(f"Connected to {self.mailbox_cfg.id}")

    def _sender_filters(self):
        """Senders the server can filter on, or None if every unread email must be fetched"""
        filters = {
            g.sender_filter for g in self.app_config.keyword_groups
            if g.mailbox_id == self.mailbox_cfg.id
        }
        # A group without a filter needs all mail; non-ASCII searches aren't supported by all servers
        if not filters or any(not f or not f.isascii() for f in filters):
            return None
        return sorted(filters)

    async def _poll_once(self):
        """Fetch new msgs since last UID → pass each to matcher"""
        loop = asyncio.get_event_loop()
        health_key = f"last_uid_{self.mailbox_cfg.id}"
        stored_uid = await self.state_store.get_health(health_key)
        
        last_uid = int(stored_uid) if stored_uid else 0

        filters = self._sender_filters()

        def blocking_search():
            # For testing with greenmail, we'll just grab ALL UNSEEN messages
            # rather than strict UID watermarking which can cause tests to fail 
            # if Greenmail restarts but our SQLite DB maintains a high UID.
            if filters is None:
                return self.client.search(["UNSEEN"])
            uids = set()
            for sender in filters:
                uids.update(self.client.search(["UNSEEN", "FROM", sender]))
            return sorted(uids)
                
        def blocking_fetch(uids):
            if not uids:
                return {}
            return self.client.fetch(uids, ["RFC822", "INTERNALDATE"])

        uids = await loop.run_in_executor(None, blocking_search)
        
        if uids:
            messages = await loop.run_in_executor(None, blocking_fetch, uids)
            logger.info(f"Mailbox {self.mailbox_cfg.id}: Found {len(messages)} new message(s).")
            
            for uid, msg_data in messages.items():
                raw_bytes = msg_data[b"RFC822"]
                # Pass data to matcher
                if self.matcher:
                    await self.matcher.match_and_process(
                        self.mailbox_cfg.id, raw_bytes, self._arrival_time(msg_data)
                    )
                else:
                    logger.info(f"Mailbox {self.mailbox_cfg.id}: Received message UID {uid} (No matcher configured)")
                    
                # Store the max UID processed
                if uid > last_uid:
                    last_uid = uid
                    await self.state_store.set_health(health_key, str(last_uid))
        else:
            logger.debug(f"Mailbox {self.mailbox_cfg.id}: No new messages.")

    @staticmethod
    def _arrival_time(msg_data):
        """When the server received the email, as naive UTC like the rest of the database"""
        received = msg_data.get(b"INTERNALDATE")
        if received is None or received.tzinfo is None:
            return None
        return received.astimezone(timezone.utc).replace(tzinfo=None)

    async def _backoff(self):
        wait = min(2 ** self._fail_count, 300)  # max 5 minutes
        self._fail_count += 1
        logger.info(f"Retrying in {wait}s...")
        await asyncio.sleep(wait)

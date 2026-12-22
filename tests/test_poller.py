import asyncio
import time
from datetime import datetime, timedelta, timezone

import pytest

from backend.alerter import Alerter
from backend.config import KeywordGroupConfig
from backend.matcher import Matcher
from backend.poller import IMAPPoller
from tests.conftest import GROUP, make_config, minutes_ago, raw_email


class FakeIMAP:
    def __init__(self, messages):
        self.messages = messages
        self.searches = []

    def search(self, criteria):
        self.searches.append(criteria)
        return list(self.messages)

    def fetch(self, uids, fields):
        return {uid: self.messages[uid] for uid in uids}

    def logout(self):
        pass


def make_poller(store, client=None):
    config = make_config()
    alerter = Alerter(config, store)
    alerter.sent = []
    alerter.send_alert_email = lambda *args: alerter.sent.append(args)
    poller = IMAPPoller(config.mailboxes[0], config, store, Matcher(config, store), alerter)

    async def connect():
        if client is None:
            raise ConnectionRefusedError("down")
        poller.client = client
    poller._connect = connect
    return poller


async def run_until(poller, condition):
    task = asyncio.create_task(poller.start())
    try:
        for _ in range(100):
            if await condition():
                return
            await asyncio.sleep(0.05)
        pytest.fail("condition not reached")
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


def health(store, key):
    return asyncio.run(store.get_health(key))


def test_outage_still_alerts_and_shows_unhealthy(store):
    asyncio.run(store.upsert_keyword_state(GROUP, last_seen_at=minutes_ago(90)))
    poller = make_poller(store)

    async def alerted():
        return bool(poller.alerter.sent)
    asyncio.run(run_until(poller, alerted))
    assert health(store, "mailbox_status_main") == "error"
    assert health(store, "last_success_main") is None


def test_successful_poll_records_health_and_server_arrival_time(store):
    arrived = datetime.now(timezone(timedelta(hours=3))) - timedelta(minutes=20)
    client = FakeIMAP({1: {b"RFC822": raw_email(), b"INTERNALDATE": arrived}})
    poller = make_poller(store, client)

    async def healthy():
        return await store.get_health("last_success_main") is not None
    asyncio.run(run_until(poller, healthy))
    assert health(store, "mailbox_status_main") == "ok"
    assert client.searches[0] == ["UNSEEN", "FROM", "reports@erp.internal"]
    seen = datetime.fromisoformat(asyncio.run(store.get_keyword_state(GROUP))["last_seen_at"])
    assert seen == arrived.astimezone(timezone.utc).replace(tzinfo=None)


def test_cancelled_poller_stops_immediately(store):
    poller = make_poller(store, FakeIMAP({}))
    poller.app_config.polling_interval_seconds = 60

    async def hang():
        await asyncio.sleep(60)
    poller._connect = hang

    async def run():
        task = asyncio.create_task(poller.start())
        await asyncio.sleep(0.05)
        start = time.monotonic()
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        return time.monotonic() - start
    assert asyncio.run(run()) < 1


@pytest.mark.parametrize("filters,expected", [
    (["b@x", "a@x", "a@x"], ["a@x", "b@x"]),
    (["a@x", None], None),
    (["a@x", ""], None),
    (["ä@x"], None),
])
def test_server_side_filters(store, filters, expected):
    poller = make_poller(store)
    poller.app_config.keyword_groups = [
        KeywordGroupConfig(name=str(i), mailbox_id="main", sender_filter=f, keywords=[], matching_mode="keyword", interval_minutes=1)
        for i, f in enumerate(filters)
    ]
    assert poller._sender_filters() == expected

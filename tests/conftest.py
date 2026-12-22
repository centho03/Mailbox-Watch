import asyncio
from datetime import datetime, timedelta

import pytest
import yaml

from backend.config import AppConfig
from backend.state import SQLiteStateStore

GROUP = "Report"


def config_dict(**group):
    return {
        "mailboxes": [
            {"id": "main", "host": "imap.test", "port": 993, "tls": True, "username": "u", "password_env": "TEST_IMAP_PW"},
            {"id": "second", "host": "imap.test", "port": 993, "tls": True, "username": "u", "password_env": "TEST_IMAP_PW"},
        ],
        "keyword_groups": [{
            "name": GROUP, "mailbox_id": "main", "sender_filter": "reports@erp.internal",
            "keywords": ["sales report"], "matching_mode": "keyword", "interval_minutes": 60, **group,
        }],
        "alerting": {"smtp_host": "smtp.test", "smtp_port": 25, "from_addr": "a@test", "to_addrs": ["ops@test"]},
        "polling_interval_seconds": 1,
    }


def make_config(**group):
    return AppConfig.model_validate(config_dict(**group))


def minutes_ago(minutes):
    return datetime.utcnow() - timedelta(minutes=minutes)


def raw_email(subject="Sales report", sender="reports@erp.internal", body="hello"):
    return f"From: {sender}\r\nSubject: {subject}\r\n\r\n{body}".encode()


@pytest.fixture
def store(tmp_path):
    s = SQLiteStateStore(str(tmp_path / "test.db"))
    asyncio.run(s.init_db())
    return s


@pytest.fixture
def api(tmp_path, monkeypatch, store):
    """The real app, with pollers that do nothing and its own config.yaml and database"""
    from fastapi.testclient import TestClient
    import backend.main as main

    class IdlePoller:
        def __init__(self, **kwargs):
            pass

        async def start(self):
            await asyncio.sleep(3600)

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TEST_IMAP_PW", "s3cret-imap")
    monkeypatch.setenv("ADMIN_PASSWORD", "admin-pw")
    monkeypatch.setenv("LLM_ENABLED", "false")
    monkeypatch.setattr(main, "IMAPPoller", IdlePoller)
    monkeypatch.setattr(main, "state_store", store)
    monkeypatch.setattr(main, "poller_tasks", [])
    monkeypatch.setattr(main, "reload_lock", asyncio.Lock())
    (tmp_path / "config.yaml").write_text(yaml.safe_dump(config_dict()))
    with TestClient(main.app) as client:
        client.main = main
        yield client


@pytest.fixture
def auth(api):
    token = api.post("/api/login", json={"password": "admin-pw"}).json()["token"]
    return {"Authorization": f"Bearer {token}"}

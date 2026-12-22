import asyncio
import copy
from datetime import datetime, timedelta
from pathlib import Path

import pytest
import yaml

import backend.api.auth as auth_module
from tests.conftest import GROUP


def test_config_requires_a_valid_token(api, auth):
    assert api.get("/api/config").status_code in (401, 403)
    assert api.get("/api/config", headers={"Authorization": "Bearer dev_admin_token_xyz123"}).status_code == 401
    assert api.get("/api/config", headers=auth).status_code == 200


def test_login(api, monkeypatch):
    assert api.post("/api/login", json={"password": "wrong"}).status_code == 401
    monkeypatch.delenv("ADMIN_PASSWORD")
    assert api.post("/api/login", json={"password": "admin"}).status_code == 503


def test_tokens_expire(api, auth):
    auth_module._sessions[auth["Authorization"].split()[1]] = 0
    assert api.get("/api/config", headers=auth).status_code == 401


def test_password_never_leaves_the_server(api, auth):
    config = api.get("/api/config", headers=auth)
    assert "s3cret-imap" not in config.text
    assert api.put("/api/config", json=config.json(), headers=auth).status_code == 200
    assert "s3cret-imap" not in Path("config.yaml").read_text()


@pytest.mark.parametrize("change", [
    {"interval_minutes": 0},
    {"patterns": ["("]},
    {"mailbox_id": "missing"},
    {"matching_mode": "semantic"},  # LLM is disabled
])
def test_invalid_config_changes_nothing(api, auth, change):
    before = Path("config.yaml").read_text()
    tasks = list(api.main.poller_tasks)
    config = copy.deepcopy(api.get("/api/config", headers=auth).json())
    config["keyword_groups"][0].update(change)
    response = api.put("/api/config", json=config, headers=auth)
    assert response.status_code == 422
    assert not response.json()["detail"].startswith(":")
    assert Path("config.yaml").read_text() == before
    assert api.main.poller_tasks == tasks and not any(t.done() for t in tasks)


def test_broken_file_keeps_pollers_running(api):
    tasks = list(api.main.poller_tasks)
    Path("config.yaml").write_text("mailboxes: [")
    api.portal.call(api.main.reload_pollers, api.main.app)
    assert api.main.poller_tasks == tasks and not any(t.done() for t in tasks)


def test_overlapping_reloads_leave_one_poller_per_mailbox(api):
    old = list(api.main.poller_tasks)

    async def reload_three_times():
        await asyncio.gather(*(api.main.reload_pollers(api.main.app) for _ in range(3)))
        return [t for t in asyncio.all_tasks() if "IdlePoller.start" in repr(t.get_coro())]
    running = api.portal.call(reload_three_times)
    assert len(running) == len(api.main.poller_tasks) == 2
    assert all(t.cancelled() for t in old)


def test_health_reports_each_mailbox(api, store):
    assert [m["status"] for m in api.get("/api/health").json()["mailboxes"]] == ["pending", "pending"]
    asyncio.run(store.set_health("mailbox_status_main", "ok"))
    asyncio.run(store.set_health("last_success_main", "2026-01-01T10:00:00"))
    asyncio.run(store.set_health("mailbox_status_second", "error"))
    health = api.get("/api/health").json()
    assert health["status"] == "degraded"
    assert health["mailboxes"][0]["last_success_at"] == "2026-01-01T10:00:00+00:00"


def test_never_seen_group_has_no_last_email(api, store):
    asyncio.run(store.upsert_keyword_state(GROUP, monitoring_since=datetime.utcnow() - timedelta(minutes=7)))
    row = api.get("/api/status").json()[0]
    assert row["last_seen_at"] is None and row["elapsed_minutes"] == 7


def test_times_are_marked_as_utc(api, store):
    asyncio.run(store.upsert_keyword_state(GROUP, last_seen_at=datetime.utcnow(), last_checked_at=datetime.utcnow()))
    asyncio.run(store.append_alert_history(GROUP, "ALERTING", "x"))
    row = api.get("/api/status").json()[0]
    for value in (row["last_seen_at"], row["last_checked_at"], api.get("/api/alerts").json()[0]["triggered_at"]):
        assert value.endswith("+00:00")


def test_shipped_configs_are_valid():
    from backend.config import AppConfig
    root = Path(__file__).parent.parent
    for name in ("config.yaml", "config.demo.yaml"):
        AppConfig.model_validate(yaml.safe_load((root / name).read_text()))

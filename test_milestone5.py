"""
test_milestone5.py
------------------
Milestone 5: FastAPI Backend & API — comprehensive tests.

Sections:
  A) GET  /api/status   — returns enriched group list
  B) GET  /api/health   — correct alert/warning counts
  C) GET  /api/alerts   — returns recent history
  D) GET  /api/config   — redacts passwords
  E) PUT  /api/config   — validates YAML, writes, hot-reloads
  F) GET  /api/stream   — first SSE event carries correct JSON
  G) Integration        — server boots, all routes reachable

Run:  python test_milestone5.py
"""

from __future__ import annotations

import asyncio
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import httpx

sys.path.insert(0, str(Path(__file__).parent))

# ─── shared helpers ──────────────────────────────────────────────────────────

def _now_iso(delta_minutes: float = 0) -> str:
    return (datetime.utcnow() - timedelta(minutes=delta_minutes)).isoformat()


def _make_config():
    return SimpleNamespace(
        mailboxes=[
            SimpleNamespace(
                id="main", host="greenmail", port=3143,
                tls=False, username="monitor", password_env="IMAP_PASSWORD",
                password="secret",
            )
        ],
        keyword_groups=[
            SimpleNamespace(
                name="Monthly Sales Report",
                mailbox_id="main",
                sender_filter="reports@erp.internal",
                keywords=["sales report"],
                matching_mode="keyword",
                interval_minutes=60,
                alert_cooldown_minutes=5,
            ),
            SimpleNamespace(
                name="Daily Backup Confirmation",
                mailbox_id="main",
                sender_filter="backup@systems.internal",
                keywords=["backup completed"],
                matching_mode="keyword",
                interval_minutes=30,
                alert_cooldown_minutes=3,
            ),
        ],
        alerting=SimpleNamespace(
            smtp_host="localhost", smtp_port=1025,
            from_addr="alerts@mailbox-watch",
            to_addrs=["ops@company.com"],
        ),
    )


class _MockRow:
    """Minimal aiosqlite.Row-compatible dict-like object."""
    def __init__(self, data: dict):
        self._data = data
    def keys(self):
        return self._data.keys()
    def __getitem__(self, key):
        return self._data[key]
    def get(self, key, default=None):
        return self._data.get(key, default)
    def __contains__(self, key):
        return key in self._data


def _make_store(rows: list[dict] | None = None, history: list[dict] | None = None):
    rows    = rows    or []
    history = history or []

    async def get_all_status():
        return [_MockRow(r) for r in rows]

    async def get_recent_alerts(limit=50):
        return [_MockRow(h) for h in history[:limit]]

    store = MagicMock()
    store.get_all_status    = AsyncMock(side_effect=get_all_status)
    store.get_recent_alerts = AsyncMock(side_effect=get_recent_alerts)
    return store


def _row(name: str, mailbox_id: str = "main",
         last_seen_minutes_ago: float | None = None,
         status: str = "OK",
         alert_count: int = 0) -> dict:
    last_seen = _now_iso(last_seen_minutes_ago) if last_seen_minutes_ago is not None else None
    return {
        "group_name":         name,
        "mailbox_id":         mailbox_id,
        "status":             status,
        "last_seen_at":       last_seen,
        "last_checked_at":    _now_iso(0),
        "last_alert_sent_at": None,
        "alert_count":        alert_count,
    }


def _make_test_app(rows=None, history=None, config=None):
    """Build a minimal FastAPI app with our routers but NO lifespan."""
    from fastapi import FastAPI
    from fastapi.middleware.cors import CORSMiddleware
    from backend.api.alerts import router as alerts_router
    from backend.api.config_api import router as config_router
    from backend.api.status import router as status_router

    app = FastAPI()
    app.add_middleware(CORSMiddleware, allow_origins=["*"],
                       allow_methods=["*"], allow_headers=["*"])
    app.include_router(status_router)
    app.include_router(alerts_router)
    app.include_router(config_router)

    app.state.config      = config or _make_config()
    app.state.state_store = _make_store(rows, history)
    app.state.pollers     = []
    return app


async def _get(app, path: str):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        return await c.get(path)


async def _put(app, path: str, body: dict):
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        return await c.put(path, json=body)


# ─── A: GET /api/status ──────────────────────────────────────────────────────

async def test_status_returns_list():
    rows = [
        _row("Monthly Sales Report",    last_seen_minutes_ago=5),
        _row("Daily Backup Confirmation", last_seen_minutes_ago=10),
    ]
    app  = _make_test_app(rows=rows)
    resp = await _get(app, "/api/status")

    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)
    assert len(data) == 2
    print("  ✓ GET /api/status returns a list with all groups")


async def test_status_shape():
    rows = [_row("Monthly Sales Report", last_seen_minutes_ago=5)]
    app  = _make_test_app(rows=rows)
    resp = await _get(app, "/api/status")
    item = resp.json()[0]

    required_keys = {"group_name", "status", "last_seen_at",
                     "last_checked_at", "interval_minutes", "elapsed_minutes"}
    assert required_keys <= item.keys(), f"Missing keys: {required_keys - item.keys()}"
    print("  ✓ GET /api/status items have required keys")


async def test_status_computes_status_live():
    """Overdue group must show ALERTING regardless of DB status column."""
    rows = [_row("Monthly Sales Report", last_seen_minutes_ago=90, status="OK")]
    app  = _make_test_app(rows=rows)
    resp = await _get(app, "/api/status")
    item = resp.json()[0]

    # 90 min elapsed of 60-min interval → definitely ALERTING
    assert item["status"] == "ALERTING"
    print("  ✓ GET /api/status derives status from elapsed time, not DB column")


async def test_status_elapsed_minutes_populated():
    rows = [_row("Monthly Sales Report", last_seen_minutes_ago=10)]
    app  = _make_test_app(rows=rows)
    resp = await _get(app, "/api/status")
    item = resp.json()[0]

    assert item["elapsed_minutes"] is not None
    assert 9 <= item["elapsed_minutes"] <= 11
    print(f"  ✓ elapsed_minutes ≈ 10 min (got {item['elapsed_minutes']})")


# ─── B: GET /api/health ──────────────────────────────────────────────────────

async def test_health_counts():
    rows = [
        _row("Monthly Sales Report",      last_seen_minutes_ago=90),   # 90/60 → ALERTING
        _row("Daily Backup Confirmation",  last_seen_minutes_ago=25),   # 25/30 → WARNING
    ]
    app  = _make_test_app(rows=rows)
    resp = await _get(app, "/api/health")

    assert resp.status_code == 200
    data = resp.json()
    assert data["total_groups"]    == 2
    assert data["active_alerts"]   == 1
    assert data["active_warnings"] == 1
    assert data["ok_count"]        == 0
    print("  ✓ GET /api/health counts active_alerts=1, active_warnings=1 correctly")


async def test_health_all_ok():
    rows = [
        _row("Monthly Sales Report",      last_seen_minutes_ago=1),
        _row("Daily Backup Confirmation",  last_seen_minutes_ago=2),
    ]
    app  = _make_test_app(rows=rows)
    resp = await _get(app, "/api/health")
    data = resp.json()

    assert data["active_alerts"]   == 0
    assert data["active_warnings"] == 0
    assert data["ok_count"]        == 2
    print("  ✓ GET /api/health all-OK scenario correct")


async def test_health_last_checked_at_present():
    rows = [_row("Monthly Sales Report", last_seen_minutes_ago=5)]
    app  = _make_test_app(rows=rows)
    resp = await _get(app, "/api/health")
    data = resp.json()

    assert data.get("last_checked_at") is not None
    print("  ✓ GET /api/health includes last_checked_at")


# ─── C: GET /api/alerts ──────────────────────────────────────────────────────

async def test_alerts_returns_list():
    history = [
        {"id": 1, "group_name": "Monthly Sales Report", "status": "ALERTING",
         "message": "overdue", "triggered_at": _now_iso(5)},
    ]
    app  = _make_test_app(history=history)
    resp = await _get(app, "/api/alerts")

    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)
    assert len(data) == 1
    print("  ✓ GET /api/alerts returns list with correct length")


async def test_alerts_empty_when_no_history():
    app  = _make_test_app(history=[])
    resp = await _get(app, "/api/alerts")
    assert resp.json() == []
    print("  ✓ GET /api/alerts returns empty list when no history")


# ─── D: GET /api/config ──────────────────────────────────────────────────────

async def test_config_get_redacts_password():
    app  = _make_test_app()
    resp = await _get(app, "/api/config")

    assert resp.status_code == 200
    data = resp.json()
    for mb in data["mailboxes"]:
        assert mb.get("password") == "***", "Password should be redacted"
    print("  ✓ GET /api/config redacts mailbox passwords")


async def test_config_get_structure():
    app  = _make_test_app()
    resp = await _get(app, "/api/config")
    data = resp.json()

    assert "mailboxes"      in data
    assert "keyword_groups" in data
    assert "alerting"       in data
    assert isinstance(data["keyword_groups"], list)
    assert len(data["keyword_groups"]) == 2
    print("  ✓ GET /api/config structure: mailboxes, keyword_groups, alerting")


async def test_config_get_keyword_group_fields():
    app  = _make_test_app()
    resp = await _get(app, "/api/config")
    kg   = resp.json()["keyword_groups"][0]

    required = {"name", "mailbox_id", "sender_filter", "keywords",
                "matching_mode", "interval_minutes", "alert_cooldown_minutes"}
    assert required <= kg.keys()
    print("  ✓ GET /api/config keyword groups have all required fields")


# ─── E: PUT /api/config ──────────────────────────────────────────────────────

async def test_put_config_invalid_yaml_returns_400():
    app  = _make_test_app()
    resp = await _put(app, "/api/config", {"yaml_content": "key: [unclosed"})
    assert resp.status_code == 400
    assert "Invalid YAML" in resp.json()["detail"]
    print("  ✓ PUT /api/config with invalid YAML → 400")


async def test_put_config_valid_updates_and_reloads(tmp_path):
    """Valid YAML writes to CONFIG_PATH, validates, and hot-reloads pollers."""
    import backend.api.config_api as config_api_mod

    fake_cfg_path = tmp_path / "config.yaml"
    new_config    = _make_config()
    mock_poller   = MagicMock()

    app = _make_test_app(config=new_config)
    app.state.pollers = [mock_poller]

    new_yaml = """
mailboxes:
  - id: main
    host: greenmail
    port: 3143
    tls: false
    username: monitor
    password_env: IMAP_PASSWORD

keyword_groups:
  - name: Monthly Sales Report
    mailbox_id: main
    sender_filter: reports@erp.internal
    keywords:
      - sales report
      - monthly revenue
    matching_mode: keyword
    interval_minutes: 60
    alert_cooldown_minutes: 5

alerting:
  smtp_host: localhost
  smtp_port: 1025
  from_addr: alerts@mailbox-watch
  to_addrs:
    - ops@company.com
"""
    # Mock load_config so env-var validation is bypassed in the handler
    with patch.object(config_api_mod, "CONFIG_PATH", fake_cfg_path), \
         patch("backend.config.load_config", return_value=new_config):
        resp = await _put(app, "/api/config", {"yaml_content": new_yaml})

    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}: {resp.text}"
    assert resp.json()["ok"] is True
    mock_poller.reload_config.assert_called_once()
    # Confirm YAML was written to disk
    assert fake_cfg_path.exists()
    assert "Monthly Sales Report" in fake_cfg_path.read_text()
    print("  ✓ PUT /api/config with valid YAML → 200, hot-reload called, file written")


# ─── F: GET /api/stream ──────────────────────────────────────────────────────

async def test_stream_first_event():
    """
    Directly invoke the SSE handler, pull the first yielded chunk, and verify
    it contains valid JSON.  Avoids HTTP transport entirely (no hanging).
    """
    from starlette.requests import Request as StarletteRequest

    rows = [_row("Monthly Sales Report", last_seen_minutes_ago=2)]
    app  = _make_test_app(rows=rows)

    # Minimal scope — generator no longer uses request.is_disconnected()
    scope = {
        "type":         "http",
        "method":       "GET",
        "path":         "/api/stream",
        "query_string": b"",
        "headers":      [],
        "app":          app,
    }
    async def _dummy_receive():
        return {"type": "http.disconnect"}

    request = StarletteRequest(scope, _dummy_receive)

    async def _instant_sleep(*_):
        pass

    with patch("backend.api.status.asyncio.sleep", _instant_sleep):
        from backend.api.status import status_stream as _sse_handler
        response = await _sse_handler(request)

        gen = response.body_iterator
        try:
            first_chunk = await gen.__anext__()
        finally:
            await gen.aclose()

    chunk_str = first_chunk if isinstance(first_chunk, str) else first_chunk.decode()
    assert chunk_str.startswith("data: "), f"Unexpected SSE chunk: {chunk_str!r}"
    payload = json.loads(chunk_str[len("data: "):].strip())
    assert isinstance(payload, list)
    assert payload[0]["group_name"] == "Monthly Sales Report"
    print("  ✓ GET /api/stream first SSE event carries correct JSON")


# ─── G: Integration (import + instantiation) ─────────────────────────────────

async def test_main_app_importable():
    """backend/main.py should import without exceptions."""
    from backend import main as main_mod
    assert hasattr(main_mod, "app"), "main.py must expose 'app'"
    print("  ✓ backend/main.py imports cleanly and exposes 'app'")


async def test_all_routers_registered():
    """All expected routes are registered on the app."""
    from backend.main import app
    paths = {r.path for r in app.routes}
    expected = {"/api/status", "/api/health", "/api/stream",
                "/api/alerts", "/api/config"}
    missing = expected - paths
    assert not missing, f"Routes not registered: {missing}"
    print("  ✓ All 5 API routes are registered on the app")


# ─── Runner ──────────────────────────────────────────────────────────────────

async def main():
    print("\n=== Milestone 5 Tests ===\n")

    print("[ A: GET /api/status ]")
    await test_status_returns_list()
    await test_status_shape()
    await test_status_computes_status_live()
    await test_status_elapsed_minutes_populated()

    print("\n[ B: GET /api/health ]")
    await test_health_counts()
    await test_health_all_ok()
    await test_health_last_checked_at_present()

    print("\n[ C: GET /api/alerts ]")
    await test_alerts_returns_list()
    await test_alerts_empty_when_no_history()

    print("\n[ D: GET /api/config ]")
    await test_config_get_redacts_password()
    await test_config_get_structure()
    await test_config_get_keyword_group_fields()

    print("\n[ E: PUT /api/config ]")
    import tempfile, os
    with tempfile.TemporaryDirectory() as td:
        await test_put_config_invalid_yaml_returns_400()
        await test_put_config_valid_updates_and_reloads(Path(td))

    print("\n[ F: GET /api/stream ]")
    await test_stream_first_event()

    print("\n[ G: Integration ]")
    await test_main_app_importable()
    await test_all_routers_registered()

    print("\n✅  All Milestone 5 tests passed!\n")


if __name__ == "__main__":
    asyncio.run(main())

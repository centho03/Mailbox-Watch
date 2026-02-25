"""
backend/api/status.py
---------------------
Endpoints:
  GET  /api/status   — all keyword groups with live status
  GET  /api/health   — high-level health summary
  GET  /api/stream   — Server-Sent Events stream (pushes every 5 s)
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from backend.alerter import compute_status

router = APIRouter()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _enrich(row: dict, config) -> dict:
    """Merge a DB row with config-derived fields to produce the status shape."""
    group_cfg = next(
        (g for g in config.keyword_groups if g.name == row["group_name"]),
        None,
    )
    interval = group_cfg.interval_minutes if group_cfg else 0

    last_seen_str = row.get("last_seen_at")
    last_seen_dt  = datetime.fromisoformat(last_seen_str) if last_seen_str else None
    status = compute_status(interval, last_seen_dt)

    if last_seen_dt is not None:
        elapsed_minutes = round(
            (datetime.utcnow() - last_seen_dt).total_seconds() / 60, 1
        )
    else:
        elapsed_minutes = None

    return {
        "group_name":       row["group_name"],
        "mailbox_id":       row.get("mailbox_id"),
        "status":           status,
        "last_seen_at":     last_seen_str,
        "last_checked_at":  row.get("last_checked_at"),
        "last_alert_sent_at": row.get("last_alert_sent_at"),
        "alert_count":      row.get("alert_count", 0),
        "interval_minutes": interval,
        "elapsed_minutes":  elapsed_minutes,
    }


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.get("/api/status")
async def get_status(request: Request):
    """Return all keyword groups with their current status and timing info."""
    rows = await request.app.state.state_store.get_all_status()
    config = request.app.state.config
    return [_enrich(dict(r), config) for r in rows]


@router.get("/api/health")
async def get_health(request: Request):
    """Return a high-level health summary: alert counts and last check time."""
    rows = await request.app.state.state_store.get_all_status()
    config = request.app.state.config

    statuses: list[str] = []
    last_checks: list[str] = []

    for r in rows:
        row = dict(r)
        group_cfg = next(
            (g for g in config.keyword_groups if g.name == row["group_name"]),
            None,
        )
        interval = group_cfg.interval_minutes if group_cfg else 60
        last_seen_str = row.get("last_seen_at")
        last_seen_dt  = datetime.fromisoformat(last_seen_str) if last_seen_str else None
        statuses.append(compute_status(interval, last_seen_dt))

        lc = row.get("last_checked_at")
        if lc:
            last_checks.append(lc)

    return {
        "total_groups":    len(rows),
        "active_alerts":   statuses.count("ALERTING"),
        "active_warnings": statuses.count("WARNING"),
        "ok_count":        statuses.count("OK"),
        "last_checked_at": max(last_checks) if last_checks else None,
    }


@router.get("/api/stream")
async def status_stream(request: Request):
    """SSE endpoint — sends the current status JSON every 5 seconds."""
    state_store = request.app.state.state_store
    config      = request.app.state.config

    async def _generator():
        try:
            while True:
                rows = await state_store.get_all_status()
                data = [_enrich(dict(r), config) for r in rows]
                yield f"data: {json.dumps(data)}\n\n"
                await asyncio.sleep(5)
        except asyncio.CancelledError:
            return   # client disconnected or task cancelled — exit cleanly

    return StreamingResponse(
        _generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control":    "no-cache",
            "X-Accel-Buffering":"no",
        },
    )

"""
backend/api/alerts.py
---------------------
Endpoint:
  GET /api/alerts — most-recent 50 alert-history entries
"""

from __future__ import annotations

from fastapi import APIRouter, Request

router = APIRouter()


@router.get("/api/alerts")
async def get_alerts(request: Request):
    """Return the last 50 entries from alert_history, newest first."""
    rows = await request.app.state.state_store.get_recent_alerts(limit=50)
    return [dict(r) for r in rows]

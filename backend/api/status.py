from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
import asyncio
import json
from datetime import datetime

from backend.api.timefmt import to_utc_iso
from backend.state import window_start

router = APIRouter()

async def build_status(app):
    """Status rows for all configured keyword groups; reads the config each time, as it can be reloaded"""
    groups = {g.name: g for g in app.state.config.keyword_groups}
    rows = []
    for state in await app.state.store.get_all_status():
        group = groups.get(state["group_name"])
        if not group:
            continue
        started = window_start(state)
        rows.append({
            "group_name": group.name,
            "status": state["status"],
            "last_seen_at": to_utc_iso(state["last_seen_at"]),  # None if no email was ever seen
            "last_checked_at": to_utc_iso(state["last_checked_at"]),
            "interval_minutes": group.interval_minutes,
            "elapsed_minutes": int((datetime.utcnow() - started).total_seconds() / 60) if started else 0
        })
    return rows

@router.get("/api/status")
async def get_status(request: Request):
    return await build_status(request.app)

@router.get("/api/health")
async def get_health(request: Request):
    store = request.app.state.store
    startup = await store.get_health("startup_time")

    mailboxes = []
    for mailbox in request.app.state.config.mailboxes:
        mailboxes.append({
            "id": mailbox.id,
            "status": await store.get_health(f"mailbox_status_{mailbox.id}") or "pending",
            "last_success_at": to_utc_iso(await store.get_health(f"last_success_{mailbox.id}")),
        })

    return {
        "status": "degraded" if any(m["status"] == "error" for m in mailboxes) else "ok",
        "startup_time": to_utc_iso(startup),
        "mailboxes": mailboxes
    }

@router.get("/api/stream")
async def status_stream(request: Request):
    async def event_generator():
        while True:
            yield f"data: {json.dumps(await build_status(request.app))}\n\n"
            await asyncio.sleep(5)

    return StreamingResponse(event_generator(), media_type="text/event-stream")

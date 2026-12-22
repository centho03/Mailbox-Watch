from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
import asyncio
import json
from datetime import datetime

from backend.api.timefmt import to_utc_iso

router = APIRouter()

@router.get("/api/status")
async def get_status(request: Request):
    store = request.app.state.store
    app_config = request.app.state.config
    
    statuses = await store.get_all_status()
    # Enhance with config data
    enhanced = []
    
    config_groups = {g.name: g for g in app_config.keyword_groups}
    
    for row in statuses:
        name = row["group_name"]
        group_cfg = config_groups.get(name)
        if not group_cfg:
            continue
            
        last_seen = row.get("last_seen_at")
        elapsed_mins = 0
        if last_seen:
            last_seen_dt = datetime.fromisoformat(last_seen)
            elapsed = datetime.utcnow() - last_seen_dt
            elapsed_mins = int(elapsed.total_seconds() / 60)
            
        enhanced.append({
            "group_name": name,
            "status": row["status"],
            "last_seen_at": to_utc_iso(last_seen),
            "last_checked_at": to_utc_iso(row.get("last_checked_at")),
            "interval_minutes": group_cfg.interval_minutes,
            "elapsed_minutes": elapsed_mins
        })
    return enhanced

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
    store = request.app.state.store
    async def event_generator():
        while True:
            # Fetch latest config from app state each tick, in case of hot-reload!
            current_config = request.app.state.config
            statuses = await store.get_all_status()
            enhanced = []
            
            config_groups = {g.name: g for g in current_config.keyword_groups}
            
            for row in statuses:
                name = row["group_name"]
                group_cfg = config_groups.get(name)
                if not group_cfg:
                    continue
                    
                last_seen = row.get("last_seen_at")
                elapsed_mins = 0
                if last_seen:
                    try:
                        last_seen_dt = datetime.fromisoformat(last_seen)
                        elapsed = datetime.utcnow() - last_seen_dt
                        elapsed_mins = int(elapsed.total_seconds() / 60)
                    except:
                        pass
                
                enhanced.append({
                    "group_name": name,
                    "status": row["status"],
                    "last_seen_at": to_utc_iso(last_seen),
                    "last_checked_at": to_utc_iso(row.get("last_checked_at")),
                    "interval_minutes": group_cfg.interval_minutes,
                    "elapsed_minutes": elapsed_mins
                })

            yield f"data: {json.dumps(enhanced)}\n\n"
            await asyncio.sleep(5)

    return StreamingResponse(event_generator(), media_type="text/event-stream")

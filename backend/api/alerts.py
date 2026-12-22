from fastapi import APIRouter, Request

from backend.api.timefmt import to_utc_iso

router = APIRouter()

@router.get("/api/alerts")
async def get_alerts(request: Request):
    store = request.app.state.store
    alerts = await store.get_recent_alerts(limit=50)
    return [{**a, "triggered_at": to_utc_iso(a["triggered_at"])} for a in alerts]

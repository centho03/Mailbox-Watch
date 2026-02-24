from fastapi import APIRouter, Request

router = APIRouter()

@router.get("/api/alerts")
async def get_alerts(request: Request):
    store = request.app.state.store
    alerts = await store.get_recent_alerts(limit=50)
    return alerts

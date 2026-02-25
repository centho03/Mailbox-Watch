"""
backend/main.py
---------------
FastAPI application entry point.

Lifespan:
  startup  — load config, init SQLite, start one IMAPPoller task per mailbox,
             start the alerter loop
  shutdown — gracefully cancel all tasks
"""

from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from backend.alerter import run_alerter
from backend.config import load_config
from backend.poller import IMAPPoller
from backend.state import StateStore

logger = logging.getLogger(__name__)

CONFIG_PATH = Path(__file__).parent.parent / "config.yaml"


# ---------------------------------------------------------------------------
# Lifespan
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    # ── STARTUP ──────────────────────────────────────────────────────────
    config = load_config(CONFIG_PATH)

    state_store = StateStore()
    await state_store.init_db()

    app.state.config      = config
    app.state.state_store = state_store
    app.state.pollers     = []
    app.state.poller_tasks = []

    # One poller task per configured mailbox
    for mailbox in config.mailboxes:
        poller = IMAPPoller(mailbox, config, state_store)
        app.state.pollers.append(poller)
        task = asyncio.create_task(poller.start(), name=f"poller-{mailbox.id}")
        app.state.poller_tasks.append(task)

    # Alerter background loop — runs after each 30-second sleep
    async def _alerter_loop() -> None:
        while True:
            try:
                await run_alerter(app.state.config, app.state.state_store)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.error("Alerter loop error: %s", exc)
            await asyncio.sleep(30)

    app.state.alerter_task = asyncio.create_task(_alerter_loop(), name="alerter")

    logger.info(
        "Mailbox Watch started — %d mailbox(es), %d keyword group(s)",
        len(config.mailboxes),
        len(config.keyword_groups),
    )

    yield  # ← application runs here

    # ── SHUTDOWN ─────────────────────────────────────────────────────────
    app.state.alerter_task.cancel()
    for task in app.state.poller_tasks:
        task.cancel()
    await asyncio.gather(
        app.state.alerter_task,
        *app.state.poller_tasks,
        return_exceptions=True,
    )
    logger.info("Mailbox Watch shut down cleanly.")


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

app = FastAPI(
    title="Mailbox Watch",
    version="1.0.0",
    description="Monitor email inboxes for expected messages and alert when they are late.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Routers
from backend.api.alerts import router as alerts_router       # noqa: E402
from backend.api.config_api import router as config_router   # noqa: E402
from backend.api.status import router as status_router       # noqa: E402

app.include_router(status_router)
app.include_router(alerts_router)
app.include_router(config_router)

# Serve the compiled React dashboard (only if already built)
_dist = Path(__file__).parent.parent / "frontend" / "dist"
if _dist.exists():
    app.mount("/", StaticFiles(directory=str(_dist), html=True), name="static")

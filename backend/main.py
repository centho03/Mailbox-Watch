import os
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
import asyncio
from contextlib import asynccontextmanager

from backend.config import load_config
from backend.state import SQLiteStateStore
from backend.poller import IMAPPoller
from backend.matcher import Matcher
from backend.alerter import Alerter

from backend.api import status, alerts, config_api

poller_tasks = []
state_store = SQLiteStateStore()

@asynccontextmanager
async def lifespan(app: FastAPI):
    # STARTUP
    config = load_config()
    
    # Store globally for API access
    app.state.config = config
    app.state.store = state_store
    
    await state_store.init_db()
    
    matcher = Matcher(config, state_store)
    alerter = Alerter(config, state_store)
    
    for mailbox in config.mailboxes:
        poller = IMAPPoller(
            mailbox_cfg=mailbox,
            app_config=config,
            state_store=state_store,
            matcher=matcher,
            alerter=alerter
        )
        task = asyncio.create_task(poller.start())
        poller_tasks.append(task)
        
    yield
    
    # SHUTDOWN
    for task in poller_tasks:
        task.cancel()

app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"], # Use specific origins in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# APIs
app.include_router(status.router)
app.include_router(alerts.router)
app.include_router(config_api.router)

# Mount React build (it might not exist yet during initial testing, so fail gracefully)
try:
    if os.path.exists("frontend/dist"):
        app.mount("/", StaticFiles(directory="frontend/dist", html=True), name="static")
except Exception:
    pass

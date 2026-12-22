import os
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
import asyncio
import logging
from contextlib import asynccontextmanager

from backend.config import load_config
from backend.state import SQLiteStateStore
from backend.poller import IMAPPoller
from backend.matcher import Matcher
from backend.alerter import Alerter

from backend.api import status, alerts, config_api, auth

logger = logging.getLogger(__name__)

poller_tasks = []
reload_lock = asyncio.Lock()
state_store = SQLiteStateStore()

async def start_pollers(app: FastAPI):
    global poller_tasks
    config = app.state.config
    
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
    logger.info(f"Started {len(poller_tasks)} poller tasks.")

async def reload_pollers(app: FastAPI):
    global poller_tasks
    # One reload at a time: overlapping ones would leave duplicate pollers running
    async with reload_lock:
        logger.info("Reloading poller tasks due to config change...")

        # Load first: if the file is unusable, keep the current pollers running
        try:
            new_config = load_config()
        except Exception as e:
            logger.error(f"Config reload failed, keeping current config: {e}")
            return

        # Cancel existing tasks
        for task in poller_tasks:
            task.cancel()

        # Wait for them to truly cancel
        await asyncio.gather(*poller_tasks, return_exceptions=True)
        poller_tasks.clear()

        app.state.config = new_config

        # Start fresh pollers
        await start_pollers(app)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # STARTUP
    config = load_config()
    
    # Store globally for API access
    app.state.config = config
    app.state.store = state_store
    
    # Expose reload function to endpoints
    app.state.reload_pollers = lambda: asyncio.create_task(reload_pollers(app))
    
    await state_store.init_db()
    
    await start_pollers(app)
        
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
app.include_router(auth.router)

# Mount React build (it might not exist yet during initial testing, so fail gracefully)
try:
    if os.path.exists("frontend/dist"):
        app.mount("/", StaticFiles(directory="frontend/dist", html=True), name="static")
except Exception:
    pass

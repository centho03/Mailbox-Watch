from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import os
import logging
import secrets
import time

logger = logging.getLogger(__name__)

router = APIRouter()
security = HTTPBearer()

SESSION_SECONDS = 8 * 60 * 60

# token -> expiry (monotonic). In memory only, so a restart logs everyone out.
_sessions: dict[str, float] = {}

class LoginRequest(BaseModel):
    password: str

@router.post("/api/login")
def login(req: LoginRequest):
    admin_password = os.getenv("ADMIN_PASSWORD")
    
    if not admin_password:
        logger.error("ADMIN_PASSWORD is not set; admin login is disabled.")
        raise HTTPException(status_code=503, detail="Admin login is disabled: ADMIN_PASSWORD is not set")

    if not secrets.compare_digest(req.password.encode(), admin_password.encode()):
        raise HTTPException(status_code=401, detail="Invalid password")

    now = time.monotonic()
    for token in [t for t, expiry in _sessions.items() if expiry <= now]:
        _sessions.pop(token, None)

    token = secrets.token_urlsafe(32)
    _sessions[token] = now + SESSION_SECONDS
    return {"token": token}

def verify_token(credentials: HTTPAuthorizationCredentials = Depends(security)):
    expiry = _sessions.get(credentials.credentials)
    if expiry is None or expiry <= time.monotonic():
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    return True

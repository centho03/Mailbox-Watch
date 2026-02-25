from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
import os
import logging

logger = logging.getLogger(__name__)

router = APIRouter()
security = HTTPBearer()

class LoginRequest(BaseModel):
    password: str

@router.post("/api/login")
def login(req: LoginRequest):
    admin_password = os.getenv("ADMIN_PASSWORD")
    
    if not admin_password:
        logger.warning("ADMIN_PASSWORD not set in environment. Defaulting to insecure mode for prototype.")
        admin_password = "admin" # Fallback if not set
        
    if req.password == admin_password:
        return {"token": "dev_admin_token_xyz123"} # Static token for prototype challenge
    raise HTTPException(status_code=401, detail="Invalid password")

def verify_token(credentials: HTTPAuthorizationCredentials = Depends(security)):
    if credentials.credentials != "dev_admin_token_xyz123":
        raise HTTPException(status_code=401, detail="Invalid token")
    return True

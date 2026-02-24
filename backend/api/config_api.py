from fastapi import APIRouter, Request
from pydantic import BaseModel
import yaml

router = APIRouter()

@router.get("/api/config")
async def get_config(request: Request):
    # To redact passwords properly, we should load raw or manipulate dict
    config = request.app.state.config
    config_dict = config.model_dump()
    
    # Redact actual parsed password but keep password_env
    for m in config_dict.get("mailboxes", []):
        if "password" in m:
            m["password"] = "***"
            
    return config_dict

# Not fully implementing PUT rewrite for simplicity, just a skeleton for demonstration in M5
@router.put("/api/config")
async def update_config(request: Request, new_config: dict):
    # This would write to config.yaml and then hot-reload
    return {"status": "Not completely implemented dynamically in standard demo"}

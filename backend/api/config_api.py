from fastapi import APIRouter, Request, HTTPException, Depends
from pydantic import BaseModel
import yaml
import logging
from backend.api.auth import verify_token

logger = logging.getLogger(__name__)

router = APIRouter()

@router.get("/api/config", dependencies=[Depends(verify_token)])
async def get_config(request: Request):
    # To redact passwords properly, we should load raw or manipulate dict
    config = request.app.state.config
    config_dict = config.model_dump()
    
    # Redact actual parsed password but keep password_env
    for m in config_dict.get("mailboxes", []):
        if "password" in m:
            m["password"] = "***"
            
    return config_dict

@router.put("/api/config", dependencies=[Depends(verify_token)])
async def update_config(request: Request):
    try:
        new_config_dict = await request.json()
    except Exception as e:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")
        
    try:
        # We need to deeply merge/restore the passwords that were redacted as "***"
        # Since we don't want the frontend overwriting real passwords with "***"
        current_config_dict = request.app.state.config.model_dump()
        
        # Restore redacted passwords
        if "mailboxes" in new_config_dict:
            for i, mailbox in enumerate(new_config_dict["mailboxes"]):
                if mailbox.get("password") == "***":
                    try:
                        mailbox["password"] = current_config_dict["mailboxes"][i]["password"]
                    except IndexError:
                        pass # If they added a new mailbox with *** (unlikely)
                        
        # Dump back to config.yaml
        with open("config.yaml", "w") as f:
            yaml.dump(new_config_dict, f, default_flow_style=False, sort_keys=False)
            
        logger.info("Configuration updated via API.")
        
        # Trigger reload of pollers globally
        request.app.state.reload_pollers()
        
        return {"status": "success", "message": "Configuration updated and pollers restarting"}
    except Exception as e:
        logger.error(f"Failed to save config: {e}")
        raise HTTPException(status_code=500, detail=str(e))

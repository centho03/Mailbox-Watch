from fastapi import APIRouter, Request, HTTPException, Depends
from pydantic import ValidationError
import yaml
import logging
from backend.api.auth import verify_token
from backend.config import AppConfig, llm_enabled

logger = logging.getLogger(__name__)

router = APIRouter()

@router.get("/api/config", dependencies=[Depends(verify_token)])
async def get_config(request: Request):
    # Passwords are excluded by the model itself
    return request.app.state.config.model_dump()

@router.put("/api/config", dependencies=[Depends(verify_token)])
async def update_config(request: Request):
    try:
        new_config_dict = await request.json()
    except Exception as e:
        raise HTTPException(status_code=400, detail="Invalid JSON payload")
        
    # Validate before touching config.yaml, so a bad config can't replace a working one
    try:
        new_config = AppConfig.model_validate(new_config_dict)
    except ValidationError as e:
        # Report only location and message: the full error echoes submitted values
        problems = "; ".join(
            ": ".join(filter(None, [".".join(str(part) for part in err["loc"]), err["msg"]])) for err in e.errors()
        )
        raise HTTPException(status_code=422, detail=problems)

    if not llm_enabled() and any(g.matching_mode == "semantic" for g in new_config.keyword_groups):
        raise HTTPException(status_code=422, detail="Semantic matching needs LLM_ENABLED=true in .env")

    try:
        new_yaml = yaml.safe_dump(new_config.model_dump(), default_flow_style=False, sort_keys=False, allow_unicode=True)
        with open("config.yaml", "w", encoding="utf-8") as f:
            f.write(new_yaml)

        logger.info("Configuration updated via API.")
        
        # Trigger reload of pollers globally
        request.app.state.reload_pollers()
        
        return {"status": "success", "message": "Configuration updated and pollers restarting"}
    except Exception as e:
        logger.error(f"Failed to save config: {e}")
        raise HTTPException(status_code=500, detail=str(e))

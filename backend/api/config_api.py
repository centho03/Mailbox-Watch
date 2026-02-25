"""
backend/api/config_api.py
-------------------------
Endpoints:
  GET /api/config  — return current config (passwords redacted)
  PUT /api/config  — write new YAML, validate, hot-reload pollers
"""

from __future__ import annotations

from pathlib import Path

import yaml
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

router = APIRouter()

CONFIG_PATH = Path(__file__).parent.parent.parent / "config.yaml"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _redact(config) -> dict:
    """Serialize config to a dict, replacing passwords with '***'."""
    mailboxes = []
    for mb in config.mailboxes:
        mailboxes.append({
            "id":           mb.id,
            "host":         mb.host,
            "port":         mb.port,
            "tls":          mb.tls,
            "username":     mb.username,
            "password_env": mb.password_env,
            "password":     "***",           # never expose the actual secret
        })

    keyword_groups = []
    for kg in config.keyword_groups:
        keyword_groups.append({
            "name":                   kg.name,
            "mailbox_id":             kg.mailbox_id,
            "sender_filter":          kg.sender_filter,
            "keywords":               kg.keywords,
            "matching_mode":          kg.matching_mode,
            "interval_minutes":       kg.interval_minutes,
            "alert_cooldown_minutes": kg.alert_cooldown_minutes,
        })

    return {
        "mailboxes":      mailboxes,
        "keyword_groups": keyword_groups,
        "alerting": {
            "smtp_host":  config.alerting.smtp_host,
            "smtp_port":  config.alerting.smtp_port,
            "from_addr":  config.alerting.from_addr,
            "to_addrs":   config.alerting.to_addrs,
        },
    }


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.get("/api/config")
async def get_config(request: Request):
    """Return the active configuration with passwords redacted."""
    return _redact(request.app.state.config)


class ConfigUpdateBody(BaseModel):
    yaml_content: str


@router.put("/api/config")
async def put_config(body: ConfigUpdateBody, request: Request):
    """
    Replace config.yaml with new content, validate it, and hot-reload pollers.

    Request body:
        { "yaml_content": "<full YAML string>" }
    """
    # 1. Syntax check
    try:
        yaml.safe_load(body.yaml_content)
    except yaml.YAMLError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid YAML: {exc}")

    # 2. Write to disk
    CONFIG_PATH.write_text(body.yaml_content, encoding="utf-8")

    # 3. Parse + validate with Pydantic
    from backend.config import load_config   # late import to avoid circular ref
    try:
        new_config = load_config(CONFIG_PATH)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"Config validation failed: {exc}")

    # 4. Hot-reload
    request.app.state.config = new_config
    for poller in request.app.state.pollers:
        poller.reload_config(new_config)

    return {"ok": True, "message": "Config reloaded successfully."}

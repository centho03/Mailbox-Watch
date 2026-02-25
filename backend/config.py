"""
backend/config.py
-----------------
Pydantic v2 models for config.yaml + .env loading.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Literal

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field, model_validator


# ---------------------------------------------------------------------------
# Sub-models
# ---------------------------------------------------------------------------

class MailboxConfig(BaseModel):
    id: str
    host: str
    port: int = 143
    tls: bool = False
    username: str
    password_env: str          # name of the env-var that holds the password
    password: str = ""         # resolved at validation time — never put in YAML

    @model_validator(mode="after")
    def resolve_password(self) -> "MailboxConfig":
        """Replace password_env with the actual secret from the environment."""
        value = os.getenv(self.password_env)
        if not value:
            raise ValueError(
                f"Environment variable '{self.password_env}' is not set "
                f"(required for mailbox '{self.id}')."
            )
        self.password = value
        return self


class KeywordGroupConfig(BaseModel):
    name: str
    mailbox_id: str
    sender_filter: str
    keywords: list[str] = Field(default_factory=list)
    matching_mode: Literal["keyword", "hybrid"] = "keyword"
    interval_minutes: int = 60
    alert_cooldown_minutes: int = 30


class AlertingConfig(BaseModel):
    smtp_host: str
    smtp_port: int = 1025
    from_addr: str
    to_addrs: list[str] = Field(default_factory=list)


class AppConfig(BaseModel):
    mailboxes: list[MailboxConfig]
    keyword_groups: list[KeywordGroupConfig]
    alerting: AlertingConfig
    polling_interval_seconds: int = 30


# ---------------------------------------------------------------------------
# Loader
# ---------------------------------------------------------------------------

def load_config(path: str | Path = "config.yaml") -> AppConfig:
    """
    1. Load .env (if present) so env vars are available.
    2. Read and parse config.yaml.
    3. Validate into AppConfig (passwords resolved inside MailboxConfig validator).
    4. Return the validated model.
    """
    # Locate .env relative to the config file's directory so the function
    # works regardless of the current working directory.
    config_path = Path(path).resolve()
    env_path = config_path.parent / ".env"
    load_dotenv(dotenv_path=env_path, override=False)

    with open(config_path, "r") as fh:
        raw = yaml.safe_load(fh)

    return AppConfig.model_validate(raw)

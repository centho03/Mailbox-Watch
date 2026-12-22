import os
import yaml
from typing import List, Literal, Optional
from pydantic import BaseModel, Field, model_validator
from dotenv import load_dotenv

class MailboxConfig(BaseModel):
    id: str
    host: str
    port: int
    tls: bool
    username: str
    password_env: str
    # Always read from the environment; excluded so it never reaches the API or config.yaml
    password: Optional[str] = Field(default="", exclude=True, repr=False)

    @model_validator(mode='after')
    def resolve_password(self) -> 'MailboxConfig':
        self.password = os.getenv(self.password_env, "")
        return self

class KeywordGroupConfig(BaseModel):
    name: str
    mailbox_id: str
    sender_filter: Optional[str] = None
    keywords: List[str]
    matching_mode: Literal["keyword", "hybrid", "semantic"]
    interval_minutes: int = Field(gt=0)
    # Minutes between reminders while an email is still missing; unset = one alert only
    alert_cooldown_minutes: Optional[int] = Field(default=None, gt=0)

class AlertingConfig(BaseModel):
    smtp_host: str
    smtp_port: int
    from_addr: str
    to_addrs: List[str]

class AppConfig(BaseModel):
    mailboxes: List[MailboxConfig]
    keyword_groups: List[KeywordGroupConfig]
    alerting: AlertingConfig
    polling_interval_seconds: int = Field(default=30, gt=0)

def llm_enabled() -> bool:
    return os.getenv("LLM_ENABLED", "false").lower() == "true"

def load_config(path: str = "config.yaml") -> AppConfig:
    load_dotenv()
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return AppConfig(**data)

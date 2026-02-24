import os
import yaml
from typing import List, Optional
from pydantic import BaseModel, model_validator
from dotenv import load_dotenv

class MailboxConfig(BaseModel):
    id: str
    host: str
    port: int
    tls: bool
    username: str
    password_env: str
    password: Optional[str] = ""

    @model_validator(mode='after')
    def resolve_password(self) -> 'MailboxConfig':
        self.password = os.getenv(self.password_env, "")
        return self

class KeywordGroupConfig(BaseModel):
    name: str
    mailbox_id: str
    sender_filter: Optional[str] = None
    keywords: List[str]
    matching_mode: str
    interval_minutes: int
    alert_cooldown_minutes: int

class AlertingConfig(BaseModel):
    smtp_host: str
    smtp_port: int
    from_addr: str
    to_addrs: List[str]

class AppConfig(BaseModel):
    mailboxes: List[MailboxConfig]
    keyword_groups: List[KeywordGroupConfig]
    alerting: AlertingConfig
    polling_interval_seconds: int = 30

def load_config(path: str = "config.yaml") -> AppConfig:
    load_dotenv()
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return AppConfig(**data)

import os
import re
import yaml
from typing import List, Literal, Optional
from pydantic import BaseModel, Field, field_validator, model_validator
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
    keywords: List[str]                                # literal words or phrases
    patterns: List[str] = Field(default_factory=list)  # regular expressions
    matching_mode: Literal["keyword", "hybrid", "semantic"]
    interval_minutes: int = Field(gt=0)
    # Minutes between reminders while an email is still missing; unset = one alert only
    alert_cooldown_minutes: Optional[int] = Field(default=None, gt=0)

    @field_validator("keywords", "patterns")
    @classmethod
    def drop_blanks(cls, values: List[str]) -> List[str]:
        # A blank entry would match every email
        return [v for v in values if v.strip()]

    @field_validator("patterns")
    @classmethod
    def check_patterns(cls, values: List[str]) -> List[str]:
        for value in values:
            try:
                re.compile(value)
            except re.error as e:
                raise ValueError(f"invalid pattern '{value}': {e}")
        return values

class AlertingConfig(BaseModel):
    smtp_host: str
    smtp_port: int
    from_addr: str
    to_addrs: List[str]
    smtp_security: Literal["none", "starttls", "tls"] = "none"
    smtp_username: Optional[str] = None
    smtp_password_env: Optional[str] = None  # variable name in .env

    @model_validator(mode='after')
    def check_smtp_login(self) -> 'AlertingConfig':
        if self.smtp_username:
            if self.smtp_security == "none":
                raise ValueError("smtp_username needs smtp_security 'starttls' or 'tls', so the password isn't sent unencrypted")
            if not self.smtp_password_env:
                raise ValueError("smtp_username needs smtp_password_env")
        return self

class AppConfig(BaseModel):
    mailboxes: List[MailboxConfig]
    keyword_groups: List[KeywordGroupConfig]
    alerting: AlertingConfig
    polling_interval_seconds: int = Field(default=30, gt=0)

    @model_validator(mode='after')
    def check_references(self) -> 'AppConfig':
        mailbox_ids = [m.id for m in self.mailboxes]
        group_names = [g.name for g in self.keyword_groups]
        if len(set(mailbox_ids)) != len(mailbox_ids):
            raise ValueError("mailbox ids must be unique")
        if len(set(group_names)) != len(group_names):
            raise ValueError("keyword group names must be unique")
        for group in self.keyword_groups:
            if group.mailbox_id not in mailbox_ids:
                raise ValueError(f"keyword group '{group.name}' uses unknown mailbox '{group.mailbox_id}'")
        return self

def llm_enabled() -> bool:
    return os.getenv("LLM_ENABLED", "false").lower() == "true"

def load_config(path: str = "config.yaml") -> AppConfig:
    load_dotenv()
    with open(path, "r", encoding="utf-8") as f:
        data = yaml.safe_load(f)
    return AppConfig(**data)

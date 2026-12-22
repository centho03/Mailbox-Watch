import pytest
from pydantic import ValidationError

from backend.config import AlertingConfig, AppConfig
from tests.conftest import config_dict, make_config

SMTP = {"smtp_host": "h", "smtp_port": 587, "from_addr": "a", "to_addrs": ["b"]}


@pytest.mark.parametrize("change", [
    {"interval_minutes": 0},
    {"alert_cooldown_minutes": 0},
    {"matching_mode": "magic"},
    {"mailbox_id": "missing"},
    {"patterns": ["report-("]},
])
def test_rejects_invalid_group(change):
    with pytest.raises(ValidationError):
        make_config(**change)


@pytest.mark.parametrize("section", ["mailboxes", "keyword_groups"])
def test_rejects_duplicate_names(section):
    data = config_dict()
    data[section].append(dict(data[section][0]))
    with pytest.raises(ValidationError, match="unique"):
        AppConfig.model_validate(data)


def test_blank_keywords_and_patterns_are_dropped():
    group = make_config(keywords=["", "a"], patterns=[" ", "b"]).keyword_groups[0]
    assert (group.keywords, group.patterns) == (["a"], ["b"])


def test_password_is_never_dumped(monkeypatch):
    monkeypatch.setenv("TEST_IMAP_PW", "s3cret-imap")
    config = make_config()
    assert config.mailboxes[0].password == "s3cret-imap"
    assert "s3cret-imap" not in config.model_dump_json() + repr(config)


def test_smtp_login_requires_encryption_and_password_variable():
    with pytest.raises(ValidationError, match="unencrypted"):
        AlertingConfig(**SMTP, smtp_username="u", smtp_password_env="P")
    with pytest.raises(ValidationError, match="smtp_password_env"):
        AlertingConfig(**SMTP, smtp_security="tls", smtp_username="u")
    AlertingConfig(**SMTP, smtp_security="starttls", smtp_username="u", smtp_password_env="P")

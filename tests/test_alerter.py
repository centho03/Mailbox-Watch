import asyncio

import pytest

import backend.alerter as alerter_module
from backend.alerter import Alerter
from backend.config import AlertingConfig
from backend.matcher import Matcher
from tests.conftest import GROUP, make_config, minutes_ago, raw_email


def check(store, times=1, mailbox_id="main", **group):
    """Run the deadline check and return how many alert emails were sent"""
    sent = []
    alerter = Alerter(make_config(**group), store)
    alerter.send_alert_email = lambda *args: sent.append(args)

    async def run():
        for _ in range(times):
            await alerter.check_intervals_and_alert(mailbox_id)
    asyncio.run(run())
    return len(sent)


def set_state(store, **fields):
    asyncio.run(store.upsert_keyword_state(GROUP, **fields))


def status(store):
    return asyncio.run(store.get_keyword_state(GROUP))["status"]


@pytest.mark.parametrize("age,expected", [(10, "OK"), (50, "WARNING"), (61, "ALERTING")])
def test_status_follows_the_window(store, age, expected):
    set_state(store, last_seen_at=minutes_ago(age))
    check(store)
    assert status(store) == expected


def test_new_group_gets_a_full_window_even_long_after_first_startup(store):
    asyncio.run(store.set_health("startup_time", minutes_ago(100000).isoformat()))
    assert check(store) == 0
    assert status(store) == "OK"
    assert asyncio.run(store.get_keyword_state(GROUP))["last_seen_at"] is None


def test_never_seen_email_alerts_after_one_window(store):
    set_state(store, monitoring_since=minutes_ago(61))
    assert check(store, times=2) == 1
    assert "Last seen: never" in asyncio.run(store.get_recent_alerts())[0]["message"]


def test_old_email_found_at_first_start_does_not_alert(store):
    asyncio.run(Matcher(make_config(), store).match_and_process("main", raw_email(), minutes_ago(5000)))
    assert check(store) == 0


@pytest.mark.parametrize("mailbox_status,subject,history", [
    ("ok", "Missing email", "Missing email."),
    ("error", "Mailbox unreachable", "Mailbox unreachable"),
])
def test_alert_says_when_the_mailbox_could_not_be_checked(store, monkeypatch, mailbox_status, subject, history):
    messages = []
    monkeypatch.setattr(FakeSMTP, "sendmail", lambda self, sender, to, message: messages.append(message))
    monkeypatch.setattr(alerter_module.smtplib, "SMTP", FakeSMTP)
    asyncio.run(store.set_health("mailbox_status_main", mailbox_status))
    set_state(store, last_seen_at=minutes_ago(90))
    asyncio.run(Alerter(make_config(), store).check_intervals_and_alert("main"))
    assert f"Subject: [ALERT] {subject}: {GROUP}" in messages[0]
    assert asyncio.run(store.get_recent_alerts())[0]["message"].startswith(history)


def test_one_alert_per_missing_email(store):
    set_state(store, last_seen_at=minutes_ago(90))
    assert check(store, times=3) == 1


@pytest.mark.parametrize("alerted,expected", [(5, 0), (31, 1)])
def test_reminder_after_cooldown(store, alerted, expected):
    set_state(store, last_seen_at=minutes_ago(200), last_alert_sent_at=minutes_ago(alerted))
    assert check(store, times=2, alert_cooldown_minutes=30) == expected


def test_new_incident_alerts_when_email_was_found_late(store):
    # Arrived 70 min ago but only read now, after an alert sent 65 min ago
    set_state(store, last_seen_at=minutes_ago(200), last_alert_sent_at=minutes_ago(65))
    asyncio.run(Matcher(make_config(), store).match_and_process("main", raw_email(), minutes_ago(70)))
    assert check(store, times=2) == 1


def test_only_the_groups_own_mailbox_alerts(store):
    set_state(store, last_seen_at=minutes_ago(90))
    assert check(store, mailbox_id="second") == 0
    assert check(store, mailbox_id="main") == 1


def test_failed_alert_is_retried(store):
    set_state(store, last_seen_at=minutes_ago(90))
    alerter = Alerter(make_config(), store)

    def broken(*args):
        raise OSError("smtp down")
    alerter.send_alert_email = broken
    asyncio.run(alerter.check_intervals_and_alert("main"))
    assert check(store) == 1


class FakeSMTP:
    calls = []

    def __init__(self, *args, **kwargs):
        self.calls.append(type(self).__name__)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    def starttls(self, context):
        assert context.check_hostname
        self.calls.append("starttls")

    def login(self, user, password):
        self.calls.append((user, password))

    def sendmail(self, *args):
        self.calls.append("sendmail")


class FakeSMTPSSL(FakeSMTP):
    pass


@pytest.mark.parametrize("security,expected", [
    ("starttls", ["FakeSMTP", "starttls", ("u", "pw"), "sendmail"]),
    ("tls", ["FakeSMTPSSL", ("u", "pw"), "sendmail"]),
])
def test_encrypts_before_logging_in(store, monkeypatch, security, expected):
    monkeypatch.setattr(FakeSMTP, "calls", [])
    monkeypatch.setattr(alerter_module.smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(alerter_module.smtplib, "SMTP_SSL", FakeSMTPSSL)
    monkeypatch.setenv("TEST_SMTP_PW", "pw")
    config = make_config()
    config.alerting = AlertingConfig(smtp_host="h", smtp_port=1, from_addr="a", to_addrs=["b"], smtp_security=security,
                                     smtp_username="u", smtp_password_env="TEST_SMTP_PW")
    Alerter(config, store).send_alert_email(config, GROUP, "1 minute(s) ago")
    assert FakeSMTP.calls == expected

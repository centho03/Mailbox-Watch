import asyncio
from datetime import datetime, timedelta

import pytest

import backend.matcher as matcher_module
from backend.matcher import Matcher, parse_message, tier2_regex_match
from tests.conftest import GROUP, make_config, minutes_ago, raw_email


@pytest.mark.parametrize("text,keywords,patterns,expected", [
    ("The SALES Report", ["sales report"], [], True),
    ("cost (net)", ["(net)"], [], True),            # keywords are literal
    ("report-42 ready", ["other"], [r"report-\d+"], True),
    ("report-x ready", ["other"], [r"report-\d+"], False),
    ("anything", [], [], True),
    ("anything", [], ["nope"], False),
])
def test_keywords_and_patterns(text, keywords, patterns, expected):
    assert tier2_regex_match(text, keywords, patterns) is expected


def test_decodes_encoded_subject():
    assert parse_message(raw_email(subject="=?UTF-8?Q?P=C3=A4iv=C3=A4?=")).subject == "Päivä"


def process(store, raw, received_at=None, **group):
    asyncio.run(Matcher(make_config(**group), store).match_and_process("main", raw, received_at))
    return asyncio.run(store.get_keyword_state(GROUP))


def test_wrong_sender_does_not_match(store):
    assert process(store, raw_email(sender="other@test")) is None


def test_records_arrival_time_not_processing_time(store):
    arrived = minutes_ago(45)
    assert datetime.fromisoformat(process(store, raw_email(), arrived)["last_seen_at"]) == arrived


def test_older_email_does_not_move_last_seen_back(store):
    newer = minutes_ago(5)
    process(store, raw_email(), newer)
    assert datetime.fromisoformat(process(store, raw_email(), minutes_ago(50))["last_seen_at"]) == newer


def test_future_arrival_time_is_capped(store):
    state = process(store, raw_email(), datetime.utcnow() + timedelta(days=1))
    assert datetime.fromisoformat(state["last_seen_at"]) <= datetime.utcnow()


@pytest.mark.parametrize("enabled,answer,expected", [("true", True, True), ("true", False, False), ("false", True, False)])
def test_semantic_mode_ignores_keywords(store, monkeypatch, enabled, answer, expected):
    async def fake_llm(*args):
        return answer
    monkeypatch.setenv("LLM_ENABLED", enabled)
    monkeypatch.setattr(matcher_module, "tier3_llm_match", fake_llm)
    assert (process(store, raw_email(), matching_mode="semantic") is not None) is expected

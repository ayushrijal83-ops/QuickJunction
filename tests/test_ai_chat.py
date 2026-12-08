"""The assistant as a chat: saved thread, follow-up context, periods, the
HQ relay (HQ holds the Gemini key), and Branch Manager access."""

from __future__ import annotations

import urllib.error
from datetime import date
from io import BytesIO

import pytest

from app.extensions import db as _db
from app.models.ai_chat import MAX_MESSAGES, AIChatMessage
from app.services.ai_assistant import (
    PERIODS,
    answer,
    build_context,
    clear_conversation,
    conversation,
    period_range,
)
from app.services.ai_provider import AIUnavailable
from tests.test_ai_assistant import HTML, KEY, _as, _reply, ai_on, manager, transport, w  # noqa: F401


def test_exchange_is_saved_and_sent_back_as_history(w, ai_on, transport):
    admin = w.accounts["admin"]
    transport["next"] = _reply(text="Dal Bhat.")
    answer("Which dish sold best?", actor=admin)
    assert [(m.role, m.content) for m in conversation(admin)] == [
        ("user", "Which dish sold best?"), ("model", "Dal Bhat.")]

    answer("And the worst?", actor=admin)
    contents = transport["body"]["contents"]
    assert [(c["role"], c["parts"][0]["text"]) for c in contents] == [
        ("user", "Which dish sold best?"), ("model", "Dal Bhat."), ("user", "And the worst?")]


def test_failed_question_is_not_saved(w, ai_on, transport):
    transport["next"] = urllib.error.URLError("offline")
    with pytest.raises(AIUnavailable):
        answer("Anything?", actor=w.accounts["admin"])
    assert conversation(w.accounts["admin"]) == []


def test_threads_are_private_and_new_chat_clears_only_mine(w, ai_on, manager, transport):
    admin = w.accounts["admin"]
    answer("Admin question", actor=admin)
    answer("Manager question", actor=manager)
    answer("Manager follow-up", actor=manager)
    texts = [m.content for m in conversation(manager)]
    assert "Admin question" not in texts
    assert "Admin question" not in [c["parts"][0]["text"] for c in transport["body"]["contents"]]

    clear_conversation(manager)
    assert conversation(manager) == []
    assert len(conversation(admin)) == 2


def test_thread_is_capped(w, ai_on, transport):
    admin = w.accounts["admin"]
    for i in range(MAX_MESSAGES // 2 + 3):
        answer(f"Question {i}", actor=admin)
    messages = conversation(admin)
    assert len(messages) == MAX_MESSAGES
    assert messages[-1].role == "model" and messages[-2].content == f"Question {MAX_MESSAGES // 2 + 2}"


def test_manager_can_chat_through_the_page(w, ai_on, client, manager, transport):
    transport["next"] = _reply(text="Busiest at 13:00.")
    _as(client, manager)
    page = client.post("/admin/assistant", data={"question": "When are we busy?", "period": "7d"},
                       headers=HTML, follow_redirects=True).get_data(as_text=True)
    assert "Busiest at 13:00." in page and "When are we busy?" in page
    assert "(last 7 days)" in transport["body"]["systemInstruction"]["parts"][0]["text"]

    client.post("/admin/assistant/new", headers=HTML)
    assert _db.session.query(AIChatMessage).filter_by(user_id=manager.id).count() == 0


def test_suggestions_show_only_on_an_empty_chat(w, ai_on, client, transport):
    _as(client, w.accounts["admin"])
    assert "Or start with" in client.get("/admin/assistant", headers=HTML).get_data(as_text=True)
    client.post("/admin/assistant", data={"question": "Hi", "period": "month"}, headers=HTML)
    assert "Or start with" not in client.get("/admin/assistant", headers=HTML).get_data(as_text=True)


def test_unknown_period_is_refused(w, ai_on, transport):
    with pytest.raises(AIUnavailable):
        answer("x", actor=w.accounts["admin"], period="forever")
    assert "body" not in transport


@pytest.mark.parametrize("period, start", [
    ("today", date(2026, 12, 8)), ("7d", date(2026, 12, 2)), ("month", date(2026, 12, 1)),
    ("30d", date(2026, 11, 9)), ("90d", date(2026, 9, 10)),
])
def test_period_ranges(period, start):
    assert period_range(period, date(2026, 12, 8)) == (start, date(2026, 12, 8))
    assert period in PERIODS


def test_context_covers_the_chosen_and_previous_period(w):
    text = build_context(date(2026, 12, 8), "7d")
    assert "Period: 2026-12-02 to 2026-12-08" in text
    assert "Previous period of the same length (2026-11-25 to 2026-12-01)" in text


# --- HQ relay --------------------------------------------------------------------------

@pytest.fixture
def via_hq(app):
    app.config.update(AI_ENABLED=True, GEMINI_API_KEY=None, AI_MONTHLY_REQUEST_ALLOWANCE=0,
                      HQ_URL="https://hq.example.com", HQ_TOKEN="branch-token")
    yield app
    app.config.update(AI_ENABLED=False, HQ_URL=None, HQ_TOKEN=None)


def test_relay_sends_to_hq_with_branch_token_and_no_google_key(w, via_hq, transport):
    transport["next"] = {**_reply(text="Via HQ."), "modelVersion": "gemini-x"}
    # Local allowance is 0, but through HQ the limit is HQ's, so the call goes out.
    result = answer("Hello?", actor=w.accounts["admin"])
    assert result.text == "Via HQ." and result.event.model == "gemini-x"
    assert transport["url"] == "https://hq.example.com/api/v1/ai/generate"
    headers = {k.lower(): v for k, v in transport["headers"].items()}
    assert headers["authorization"] == "Bearer branch-token"
    assert "x-goog-api-key" not in headers


def test_hq_allowance_used_up_is_a_clear_message(w, via_hq, transport):
    transport["next"] = urllib.error.HTTPError("u", 402, "Payment Required", {}, BytesIO(b"{}"))
    with pytest.raises(AIUnavailable, match="allowance from HQ is used up"):
        answer("Hello?", actor=w.accounts["admin"])


def test_a_local_key_wins_over_hq(w, via_hq, transport):
    via_hq.config["GEMINI_API_KEY"] = KEY
    via_hq.config["AI_MONTHLY_REQUEST_ALLOWANCE"] = 10
    answer("Hello?", actor=w.accounts["admin"])
    assert transport["url"].startswith("https://generativelanguage.googleapis.com/")

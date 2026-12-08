"""DC8 — the Gemini business assistant.

What can and cannot be verified here, stated plainly up front:

* **Verified:** the permission gate (AI-004), the enable/disable and
  no-key states (AI-003), the restaurant-scoped instructions (AI-005), the
  aggregate context and the rule that **no personal data leaves the
  premises** (AI-006 under D-AI-01), the hard monthly allowance and the
  pause at 100%, local usage metering on every path including failures
  (AI-007), and the offline/unreachable behaviour (AI-009). The provider's
  HTTP layer is verified against a stubbed transport, including each
  failure mode and the rule that the API key never appears in output.
* **NOT verified:** a real call to Google Gemini. No API key is available
  in this environment, so no live request has ever been made, no live
  token count has been seen, and nothing here should be read as evidence
  that the provider integration works against the real service. That
  remains an outstanding verification requiring a key.

AI-008 (cost in USD/NPR) is deliberately absent: it is marked NOT DECIDED
(D-AI-03), so no price table or exchange rate exists to test against, and
inventing one is forbidden by §2.4 of the approved plan.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from datetime import date, timedelta
from io import BytesIO

import pytest
from flask import g

from app.extensions import db as _db
from app.models.ai_usage import AIOutcome, AIProvider, AIRequestKind, AIUsageEvent
from app.models.order import OrderStatus
from app.models.user import Role
from app.services import ai_provider
from app.services.ai_assistant import (
    AI_PERMISSION,
    allowance,
    answer,
    available_to,
    build_context,
    system_instruction,
    usage_summary,
)
from app.services.ai_provider import MAX_PROMPT_CHARS, AIUnavailable
from app.services.orders import update_order_status
from app.utils.permissions import PermissionDenied
from tests.authz_baseline_world import build_world, sign_in

HTML = {"Accept": "text/html"}
KEY = "test-key-not-a-real-credential"


@pytest.fixture
def w(db):
    return build_world()


@pytest.fixture
def ai_on(app):
    """Cloud AI switched on with a key and an allowance. Nothing reaches the
    network: every test that gets this far also stubs the transport."""
    app.config.update(AI_ENABLED=True, GEMINI_API_KEY=KEY,
                      AI_MONTHLY_REQUEST_ALLOWANCE=100, GEMINI_MODEL="gemini-2.0-flash")
    yield app
    app.config.update(AI_ENABLED=False, GEMINI_API_KEY=None, AI_MONTHLY_REQUEST_ALLOWANCE=0)


@pytest.fixture
def manager(w):
    """Made through the workforce process (AUTH-016), as the product does."""
    from app.services.workforce import change_role

    change_role(w.target_staff, Role.MANAGER.value, actor=w.accounts["admin"])
    _db.session.refresh(w.target_staff)
    return w.target_staff


def _as(client, user):
    sign_in(client, user)
    g.pop("current_user", None)


class _Response:
    def __init__(self, payload):
        self._body = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _reply(text="Dal Bhat earned the most this month.", prompt=120, completion=30, total=150):
    payload = {
        "candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": "STOP"}],
    }
    usage = {}
    if prompt is not None:
        usage["promptTokenCount"] = prompt
    if completion is not None:
        usage["candidatesTokenCount"] = completion
    if total is not None:
        usage["totalTokenCount"] = total
    if usage:
        payload["usageMetadata"] = usage
    return payload


@pytest.fixture
def transport(monkeypatch):
    """Captures the outbound request and returns a canned reply, so the
    body, the headers and the failure handling can all be asserted without
    a network."""
    sent = {}

    def fake_urlopen(request, timeout=None):
        sent["url"] = request.full_url
        sent["headers"] = dict(request.headers)
        sent["body"] = json.loads(request.data.decode("utf-8"))
        sent["timeout"] = timeout
        outcome = sent.get("next", _reply())
        if isinstance(outcome, Exception):
            raise outcome
        return _Response(outcome)

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    return sent


# ======================================================================================
# AI-004 — Owner and Organization Admin only
# ======================================================================================


def test_an_admin_holds_the_ai_permission(w):
    from app.services.access import holds

    assert holds(w.accounts["admin"], AI_PERMISSION) is True


def test_a_manager_does_too(w, manager):
    """Branch Managers were given the assistant; Branch Staff were not."""
    from app.services.access import holds

    assert holds(manager, AI_PERMISSION) is True


@pytest.mark.parametrize("actor", ["staff", "customer"])
def test_staff_and_customers_do_not(w, actor):
    from app.services.access import holds

    assert holds(w.accounts[actor], AI_PERMISSION) is False


def test_the_service_refuses_an_unauthorized_actor_before_anything_else(w, ai_on, transport):
    """Authorization comes first: no provider call, and -- because nothing
    was spent -- no usage row either."""
    before = _db.session.query(AIUsageEvent).count()
    with pytest.raises(PermissionDenied):
        answer("How did we do?", actor=w.accounts["staff"])
    assert "body" not in transport
    assert _db.session.query(AIUsageEvent).count() == before


@pytest.mark.parametrize("actor", ["staff", "customer"])
def test_the_page_is_gated(w, client, actor):
    _as(client, w.accounts[actor])
    assert client.get("/admin/assistant", headers=HTML).status_code == 403
    assert client.post("/admin/assistant", data={"question": "x"}, headers=HTML).status_code == 403


def test_the_nav_link_is_only_shown_to_those_who_hold_it(w, client, manager):
    _as(client, w.accounts["admin"])
    assert "/admin/assistant" in client.get("/admin/accounts", headers=HTML).get_data(as_text=True)
    _as(client, manager)
    assert "/admin/assistant" in client.get("/staff/orders", headers=HTML).get_data(as_text=True)
    _as(client, w.accounts["staff"])
    assert "/admin/assistant" not in client.get("/staff/orders", headers=HTML).get_data(as_text=True)


# ======================================================================================
# AI-003 / AI-009 — off, unkeyed, unreachable
# ======================================================================================


def test_cloud_ai_is_off_by_default(w, app):
    assert app.config["AI_ENABLED"] is False
    assert ai_provider.enabled() is False
    assert ai_provider.is_configured() is False


def test_asking_while_off_is_refused_recorded_and_not_sent(w, transport):
    before = _db.session.query(AIUsageEvent).count()
    with pytest.raises(AIUnavailable) as caught:
        answer("How did we do?", actor=w.accounts["admin"])
    assert caught.value.kind == "disabled"
    assert "body" not in transport                     # nothing left the premises

    rows = _db.session.query(AIUsageEvent).all()
    assert len(rows) == before + 1
    assert rows[-1].outcome is AIOutcome.REFUSED and rows[-1].reason == "disabled"


def test_switched_on_without_a_key_is_a_distinct_state(w, app, transport):
    app.config.update(AI_ENABLED=True, GEMINI_API_KEY=None, AI_MONTHLY_REQUEST_ALLOWANCE=10)
    try:
        with pytest.raises(AIUnavailable) as caught:
            answer("How did we do?", actor=w.accounts["admin"])
        assert caught.value.kind == "no_key"
        assert "body" not in transport
    finally:
        app.config.update(AI_ENABLED=False, AI_MONTHLY_REQUEST_ALLOWANCE=0)


def test_the_page_names_each_unavailable_state(w, client, app):
    _as(client, w.accounts["admin"])
    off = client.get("/admin/assistant", headers=HTML).get_data(as_text=True)
    assert "switched off" in off

    app.config.update(AI_ENABLED=True, GEMINI_API_KEY=None)
    try:
        unkeyed = client.get("/admin/assistant", headers=HTML).get_data(as_text=True)
        assert "No AI provider key is configured" in unkeyed
    finally:
        app.config.update(AI_ENABLED=False)


@pytest.mark.parametrize("failure, kind", [
    (urllib.error.URLError("no route to host"), "unreachable"),
    (TimeoutError(), "unreachable"),
])
def test_an_unreachable_provider_is_recorded_and_never_fatal(w, ai_on, transport, failure, kind):
    transport["next"] = failure
    with pytest.raises(AIUnavailable) as caught:
        answer("How did we do?", actor=w.accounts["admin"])
    assert caught.value.kind == kind
    row = _db.session.query(AIUsageEvent).order_by(AIUsageEvent.id.desc()).first()
    assert row.outcome is AIOutcome.FAILED and row.reason == kind
    assert row.total_tokens is None                    # nothing was reported, nothing invented


@pytest.mark.parametrize("status, kind", [
    (401, "auth"), (403, "auth"), (429, "rate_limited"), (500, "provider_error"),
    (503, "provider_error"), (400, "refused"),
])
def test_each_provider_refusal_has_its_own_reason(w, ai_on, transport, status, kind):
    transport["next"] = urllib.error.HTTPError(
        "https://example.invalid", status, "refused", {}, BytesIO(b"{}"))
    with pytest.raises(AIUnavailable) as caught:
        answer("How did we do?", actor=w.accounts["admin"])
    assert caught.value.kind == kind
    assert _db.session.query(AIUsageEvent).order_by(AIUsageEvent.id.desc()).first().reason == kind


def test_an_outage_does_not_break_the_page(w, ai_on, client, transport):
    transport["next"] = urllib.error.URLError("down")
    _as(client, w.accounts["admin"])
    response = client.post("/admin/assistant", data={"question": "How did we do?"}, headers=HTML)
    assert response.status_code == 200
    assert "Could not reach the AI provider" in response.get_data(as_text=True)


def test_nothing_else_is_affected_by_an_outage(w, ai_on, client, transport):
    """AI-009: the rest of the application does not depend on this."""
    transport["next"] = urllib.error.URLError("down")
    _as(client, w.accounts["admin"])
    client.post("/admin/assistant", data={"question": "x"}, headers=HTML)
    for path in ("/staff/orders", "/staff/kitchen", "/admin/reports"):
        assert client.get(path, headers=HTML).status_code == 200


# ======================================================================================
# The provider layer: what is sent, and the key
# ======================================================================================


def test_the_key_travels_in_a_header_not_the_url(w, ai_on, transport):
    """A URL is the part most likely to reach a proxy or access log."""
    answer("How did we do?", actor=w.accounts["admin"])
    assert KEY not in transport["url"]
    headers = {k.lower(): v for k, v in transport["headers"].items()}
    assert headers["x-goog-api-key"] == KEY


def test_the_call_is_always_bounded(w, ai_on, transport):
    answer("How did we do?", actor=w.accounts["admin"])
    assert transport["timeout"] == pytest.approx(20.0)


def test_the_instructions_ride_as_their_own_field(w, ai_on, transport):
    """AI-005: so a long question cannot displace them."""
    answer("How did we do?", actor=w.accounts["admin"])
    body = transport["body"]
    assert body["systemInstruction"]["parts"][0]["text"].startswith("You are the business assistant")
    assert body["contents"][0]["parts"][0]["text"] == "How did we do?"


def test_the_output_is_bounded_and_the_temperature_low(w, ai_on, transport):
    answer("How did we do?", actor=w.accounts["admin"])
    config = transport["body"]["generationConfig"]
    assert config["maxOutputTokens"] == 800
    assert config["temperature"] <= 0.3        # business analysis: an invented figure is the worst failure


def test_an_over_long_question_never_reaches_the_provider(w, ai_on, transport):
    with pytest.raises(AIUnavailable) as caught:
        answer("x" * (MAX_PROMPT_CHARS + 1), actor=w.accounts["admin"])
    assert caught.value.kind == "too_long"
    assert "body" not in transport


def test_an_empty_question_is_refused(w, ai_on, transport):
    with pytest.raises(AIUnavailable) as caught:
        answer("   ", actor=w.accounts["admin"])
    assert caught.value.kind == "empty_prompt"
    assert "body" not in transport


def test_a_blocked_answer_is_an_unavailability_not_a_crash(w, ai_on, transport):
    transport["next"] = {"promptFeedback": {"blockReason": "SAFETY"}}
    with pytest.raises(AIUnavailable) as caught:
        answer("How did we do?", actor=w.accounts["admin"])
    assert caught.value.kind == "blocked"


def test_an_empty_candidate_list_is_handled(w, ai_on, transport):
    transport["next"] = {"candidates": []}
    with pytest.raises(AIUnavailable) as caught:
        answer("How did we do?", actor=w.accounts["admin"])
    assert caught.value.kind == "empty"


def test_the_key_is_redacted_from_anything_that_could_be_logged(w, ai_on):
    assert ai_provider.redacted(f"error with {KEY} inside") == "error with [redacted] inside"
    assert KEY not in ai_provider.redacted(f"{KEY}{KEY}")


def test_no_failure_message_carries_the_key(w, ai_on, transport):
    for failure in (urllib.error.URLError(f"failed using {KEY}"),
                    urllib.error.HTTPError("u", 401, f"bad key {KEY}", {}, BytesIO(b"{}"))):
        transport["next"] = failure
        with pytest.raises(AIUnavailable) as caught:
            answer("How did we do?", actor=w.accounts["admin"])
        assert KEY not in str(caught.value)
        assert KEY not in caught.value.reason


def test_the_key_never_reaches_the_page(w, ai_on, client, transport):
    _as(client, w.accounts["admin"])
    page = client.get("/admin/assistant", headers=HTML).get_data(as_text=True)
    assert KEY not in page


# ======================================================================================
# AI-006 / D-AI-01 — what leaves the premises
# ======================================================================================


def test_the_context_is_aggregates_only(w):
    context = build_context()
    assert "Period:" in context
    assert "Completed orders:" in context and "Net revenue:" in context


def test_no_personal_data_can_appear_in_the_context(w):
    """D-AI-01, the rule that matters most here: no customer or member of
    staff is named, and no identifying field is assembled at all."""
    staff = w.accounts["staff"]
    for step in (OrderStatus.CONFIRMED, OrderStatus.PREPARING, OrderStatus.READY, OrderStatus.COMPLETED):
        update_order_status(w.order, step, actor=staff)

    context = build_context()

    for person in (w.accounts["customer"], w.customer_b, staff, w.accounts["admin"]):
        assert person.username not in context, person.username
        assert person.email not in context, person.email


def test_no_personal_data_can_appear_in_what_is_sent(w, ai_on, transport):
    """The same rule asserted on the actual outbound body, not only on the
    helper that builds part of it.

    Emails are checked against the whole body and usernames only against
    the figures: the world's usernames are generic words ("customer",
    "staff"), and the instructions legitimately contain the sentence "do
    not discuss individual customers". Matching a username as a substring
    of English prose would assert nothing about whether a record was sent.
    The figures section is where a leak could actually occur, and
    ``test_no_personal_data_can_appear_in_the_context`` checks it with the
    usernames too."""
    answer("How did we do?", actor=w.accounts["admin"])
    sent = json.dumps(transport["body"])
    figures = transport["body"]["systemInstruction"]["parts"][0]["text"].split(
        "The restaurant's figures:", 1)[1]

    for person in (w.accounts["customer"], w.customer_b, w.accounts["staff"],
                   w.accounts["admin"]):
        assert person.email not in sent, person.email
        assert person.username not in figures, person.username


def test_the_instructions_scope_the_model_to_this_restaurant(w):
    instruction = system_instruction()
    assert "business assistant" in instruction
    assert "Never" in instruction and "invent" in instruction      # no fabricated figures
    assert "NPR" in instruction                                     # no currency conversion
    assert "individual customers" in instruction                    # no personal discussion


def test_menu_performance_is_available_to_answer_with(w):
    """AI-006 names menu performance, which needs per-dish figures."""
    from app.services.sales import db_today, top_items

    staff = w.accounts["staff"]
    for step in (OrderStatus.CONFIRMED, OrderStatus.PREPARING, OrderStatus.READY, OrderStatus.COMPLETED):
        update_order_status(w.order, step, actor=staff)

    today = db_today()
    dishes = top_items(today, today)
    assert dishes and dishes[0].quantity >= 1
    assert w.item.name in build_context()


def test_a_quiet_restaurant_still_produces_a_usable_context(w):
    context = build_context(date(2001, 1, 1))
    assert "Period:" in context
    assert context.strip()


# ======================================================================================
# The hard monthly allowance
# ======================================================================================


def test_no_allowance_means_nothing_may_be_spent(w, app, transport):
    """An unset budget on a metered service reads as zero, not unlimited."""
    app.config.update(AI_ENABLED=True, GEMINI_API_KEY=KEY, AI_MONTHLY_REQUEST_ALLOWANCE=0)
    try:
        with pytest.raises(AIUnavailable) as caught:
            answer("How did we do?", actor=w.accounts["admin"])
        assert caught.value.kind == "over_allowance"
        assert "body" not in transport
    finally:
        app.config.update(AI_ENABLED=False, AI_MONTHLY_REQUEST_ALLOWANCE=0)


def test_the_allowance_pauses_at_one_hundred_percent(w, app, transport):
    """A hard limit, per §2.4: it pauses rather than warning and
    continuing."""
    app.config.update(AI_ENABLED=True, GEMINI_API_KEY=KEY, AI_MONTHLY_REQUEST_ALLOWANCE=2)
    try:
        admin = w.accounts["admin"]
        answer("one", actor=admin)
        answer("two", actor=admin)
        assert allowance().exhausted is True
        assert allowance().percent_used == 100

        transport.pop("body")
        with pytest.raises(AIUnavailable) as caught:
            answer("three", actor=admin)
        assert caught.value.kind == "over_allowance"
        assert "body" not in transport               # the third never went out
    finally:
        app.config.update(AI_ENABLED=False, AI_MONTHLY_REQUEST_ALLOWANCE=0)


def test_a_refusal_is_not_charged_but_a_failure_is(w, ai_on, transport):
    """A call this application declined was never billed. One the provider
    received may well have been, and undercounting an external bill is the
    more expensive mistake."""
    admin = w.accounts["admin"]
    transport["next"] = urllib.error.URLError("down")
    with pytest.raises(AIUnavailable):
        answer("one", actor=admin)
    assert allowance().used == 1                     # the failure counts

    ai_provider.current_app.config["AI_ENABLED"] = False
    try:
        with pytest.raises(AIUnavailable):
            answer("two", actor=admin)
    finally:
        ai_provider.current_app.config["AI_ENABLED"] = True
    assert allowance().used == 1                     # the refusal does not


def test_the_allowance_is_counted_per_calendar_month(w, ai_on, transport):
    admin = w.accounts["admin"]
    answer("this month", actor=admin)
    assert allowance().used == 1

    old = _db.session.query(AIUsageEvent).order_by(AIUsageEvent.id.desc()).first()
    old.created_at = old.created_at.replace(day=1) - timedelta(days=1)
    _db.session.commit()
    assert allowance().used == 0                     # last month is not this month's budget


def test_the_page_shows_the_allowance_and_pauses_visibly(w, app, client):
    app.config.update(AI_ENABLED=True, GEMINI_API_KEY=KEY, AI_MONTHLY_REQUEST_ALLOWANCE=1)
    try:
        _as(client, w.accounts["admin"])
        page = client.get("/admin/assistant", headers=HTML).get_data(as_text=True)
        assert "0 / 1" in page

        _db.session.add(AIUsageEvent(provider=AIProvider.GEMINI, model="m",
                                     request_kind=AIRequestKind.INSIGHT,
                                     outcome=AIOutcome.SUCCEEDED, actor_id=w.accounts["admin"].id))
        _db.session.commit()

        paused = client.get("/admin/assistant", headers=HTML).get_data(as_text=True)
        assert "allowance is used up" in paused
        # No way to ask while paused. Checked on the ask form specifically:
        # the page shell has its own forms (signing out), so their submit
        # buttons are not evidence either way.
        assert 'id="question"' not in paused
        assert "The assistant is not available right now." in paused
    finally:
        app.config.update(AI_ENABLED=False, AI_MONTHLY_REQUEST_ALLOWANCE=0)


# ======================================================================================
# AI-007 — metering
# ======================================================================================


def test_a_successful_request_records_what_the_provider_reported(w, ai_on, transport):
    result = answer("How did we do?", actor=w.accounts["admin"])
    event = result.event
    assert event.outcome is AIOutcome.SUCCEEDED
    assert event.provider is AIProvider.GEMINI
    assert event.request_kind is AIRequestKind.INSIGHT
    assert event.model == "gemini-2.0-flash"
    assert event.actor_id == w.accounts["admin"].id
    assert (event.prompt_tokens, event.completion_tokens, event.total_tokens) == (120, 30, 150)
    assert event.reason is None


def test_unreported_tokens_stay_unknown_rather_than_estimated(w, ai_on, transport):
    """§2.4: no fabricated usage data. A blank is honest; a guess is not."""
    transport["next"] = _reply(prompt=None, completion=None, total=None)
    event = answer("How did we do?", actor=w.accounts["admin"]).event
    assert (event.prompt_tokens, event.completion_tokens, event.total_tokens) == (None, None, None)
    assert event.outcome is AIOutcome.SUCCEEDED


def test_neither_the_question_nor_the_answer_is_stored(w, ai_on, transport):
    """A question may name a supplier or a commercial problem; storing it
    would make this table a second, unguarded copy of that."""
    secret = "should-our-supplier-be-replaced"
    transport["next"] = _reply(text="A memorable answer about margins.")
    answer(secret, actor=w.accounts["admin"])

    event = _db.session.query(AIUsageEvent).order_by(AIUsageEvent.id.desc()).first()
    stored = " ".join(str(getattr(event, column.name)) for column in AIUsageEvent.__table__.columns)
    assert secret not in stored
    assert "memorable answer" not in stored


def test_every_path_leaves_a_row(w, ai_on, transport):
    admin = w.accounts["admin"]
    before = _db.session.query(AIUsageEvent).count()

    answer("ok", actor=admin)                                   # succeeded
    transport["next"] = urllib.error.URLError("down")
    with pytest.raises(AIUnavailable):
        answer("fails", actor=admin)                            # failed
    ai_provider.current_app.config["AI_MONTHLY_REQUEST_ALLOWANCE"] = 0
    try:
        with pytest.raises(AIUnavailable):
            answer("refused", actor=admin)                      # refused
    finally:
        ai_provider.current_app.config["AI_MONTHLY_REQUEST_ALLOWANCE"] = 100

    assert _db.session.query(AIUsageEvent).count() == before + 3
    summary = usage_summary()
    assert summary["succeeded"] >= 1 and summary["failed"] >= 1 and summary["refused"] >= 1


def test_the_summary_adds_only_what_was_reported(w, ai_on, transport):
    admin = w.accounts["admin"]
    answer("one", actor=admin)
    transport["next"] = _reply(prompt=None, completion=None, total=None)
    answer("two", actor=admin)
    assert usage_summary()["tokens"] == 150        # the unreported one adds nothing


def test_usage_is_visible_to_an_admin(w, ai_on, client, transport):
    answer("How did we do?", actor=w.accounts["admin"])
    _as(client, w.accounts["admin"])
    page = client.get("/admin/assistant", headers=HTML).get_data(as_text=True)
    assert "Usage this month" in page
    assert "succeeded" in page and "150" in page


def test_the_page_shows_no_money(w, ai_on, client, transport):
    """AI-008 is NOT DECIDED (D-AI-03): there is no price table and no
    exchange rate, so no cost may be shown."""
    answer("How did we do?", actor=w.accounts["admin"])
    _as(client, w.accounts["admin"])
    page = client.get("/admin/assistant", headers=HTML).get_data(as_text=True)
    usage_panel = page.split("Usage this month", 1)[1]
    for token in ("Rs.", "NPR ", "$", "USD"):
        assert token not in usage_panel, token


# ======================================================================================
# The page itself
# ======================================================================================


def test_an_answer_is_shown_and_escaped(w, ai_on, client, transport):
    transport["next"] = _reply(text="<script>alert(1)</script> Dal Bhat sold best.")
    _as(client, w.accounts["admin"])
    page = client.post("/admin/assistant", data={"question": "Which dish sold best?"},
                       headers=HTML, follow_redirects=True).get_data(as_text=True)
    assert "Dal Bhat sold best." in page
    assert "<script>alert(1)</script>" not in page              # the provider's text is untrusted
    assert "&lt;script&gt;" in page


def test_the_page_has_no_inline_script(w, ai_on, client):
    _as(client, w.accounts["admin"])
    page = client.get("/admin/assistant", headers=HTML).get_data(as_text=True)
    assert "onclick=" not in page and "onsubmit=" not in page


def test_the_page_says_what_is_sent_to_the_provider(w, ai_on, client):
    """An owner should know before typing a question."""
    _as(client, w.accounts["admin"])
    page = client.get("/admin/assistant", headers=HTML).get_data(as_text=True)
    assert "What is sent to Google" in page
    assert "No personal data of any kind is sent" in page


def test_available_to_tracks_both_permission_and_configuration(w, app, manager):
    assert available_to(w.accounts["admin"]) is False           # off by default
    app.config.update(AI_ENABLED=True, GEMINI_API_KEY=KEY)
    try:
        assert available_to(w.accounts["admin"]) is True
        assert available_to(manager) is True
        assert available_to(w.accounts["staff"]) is False
        assert available_to(None) is False
    finally:
        app.config.update(AI_ENABLED=False, GEMINI_API_KEY=None)

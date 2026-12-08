"""AI-004 / AI-005 / AI-006 / AI-007 — the business assistant.

`ai_provider.py` knows how to call Gemini. This module decides **whether a
call may be made at all**, what context goes with it, and records what it
cost. The order of those checks is the design:

    permission  →  configured  →  monthly allowance  →  provider call

Each gate is cheaper and more certain than the next, and each refusal is
recorded, so the usage table explains a quiet month as readily as a busy
one.

What leaves the premises (D-AI-01)
----------------------------------
**D-AI-01 — what restaurant data may be sent to the provider — is an open
product decision.** Something had to be chosen to build AI-006 at all, so
this module takes the most conservative reading that still answers a
business question, and states it here so the product owner can confirm or
narrow it:

* **Aggregates only.** Period totals, per-dish quantities, table turnover
  counts, stock quantities.
* **No personal data of any kind.** No customer name, username, email,
  phone, order history, or reservation; no member of staff is named. Not
  one row that identifies a person is assembled, so none can be sent.
* **No credentials, no identifiers.** No ids that could be used to look a
  person up later.
* **Only on request.** Nothing is sent in the background; a context is
  built when an Owner or Admin asks a question, and discarded after.

`build_context` is the single place this is enforced, and
`tests/test_ai_assistant.py` asserts that no personal field of a seeded
customer can appear in its output.

Cost (AI-008)
-------------
**Not built.** Estimating cost needs a price table and a USD→NPR rate
(D-AI-03, undecided). Tokens are recorded exactly as the provider reports
them and nothing is multiplied by a made-up rate — §2.4 of the approved
plan: never fabricate provider usage or cost data.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal

import sqlalchemy as sa
from flask import current_app

from app.extensions import db
from app.models.ai_chat import MAX_MESSAGES, AIChatMessage
from app.models.ai_usage import AIOutcome, AIProvider, AIRequestKind, AIUsageEvent
from app.models.user import User
from app.services.access import authorize_actor
from app.services.ai_provider import AIAnswer, AIUnavailable, ask, is_configured, model_name, via_hq
from app.utils.permissions import Permission

#: AI-004 is enforced through this one permission, which is
#: organization-scoped -- so branch roles (Manager, Staff) are excluded by
#: the existing scope rule rather than by a second list that could drift.
AI_PERMISSION = Permission.AI_USE

#: The periods a question can be about: key -> label.
PERIODS = {
    "today": "Today",
    "7d": "Last 7 days",
    "month": "This month",
    "30d": "Last 30 days",
    "90d": "Last 90 days",
}
DEFAULT_PERIOD = "month"

#: How much earlier conversation rides along with a question.
HISTORY_MESSAGES = 12
HISTORY_CHARS = 12000

SUGGESTED_QUESTIONS = (
    "How did this period compare with the one before?",
    "Which dishes should I promote, and which should I reconsider?",
    "Is anything being wasted, and what should I order less of?",
    "When are my busiest hours, and is the kitchen keeping up?",
    "How are customers paying, and is any money still owed?",
)


def period_range(period: str, today: date) -> tuple[date, date]:
    """Inclusive (start, end) for a ``PERIODS`` key."""
    if period == "today":
        return today, today
    if period == "month":
        return today.replace(day=1), today
    days = {"7d": 7, "30d": 30, "90d": 90}.get(period)
    if days is None:
        raise ValueError(f"unknown period {period!r}")
    return today - timedelta(days=days - 1), today


@dataclass(frozen=True)
class Allowance:
    """Where this installation stands against its monthly limit.

    A **hard** allowance, per §2.4 of the approved plan: at 100% the
    assistant pauses rather than warning and continuing. A soft limit on a
    metered external service is not a limit.
    """

    used: int
    limit: int
    month: date

    @property
    def remaining(self) -> int:
        return max(0, self.limit - self.used)

    @property
    def percent_used(self) -> int:
        if self.limit <= 0:
            return 100
        return min(100, int(self.used * 100 / self.limit))

    @property
    def exhausted(self) -> bool:
        return self.used >= self.limit


def monthly_limit() -> int:
    try:
        return int(current_app.config.get("AI_MONTHLY_REQUEST_ALLOWANCE", 0) or 0)
    except RuntimeError:
        return 0


def _month_start(today: date) -> datetime:
    return datetime.combine(today.replace(day=1), datetime.min.time())


def allowance(today: date | None = None) -> Allowance:
    """Requests **charged** against this month's allowance.

    A refused request is not charged: the restaurant was not billed for a
    call this application declined to make. A *failed* one is, because the
    provider was reached and may well have counted it -- undercounting an
    external bill would be the more expensive mistake.
    """
    from app.services.sales import db_today

    today = today or db_today()
    used = db.session.execute(
        sa.select(sa.func.count()).select_from(AIUsageEvent)
        .where(AIUsageEvent.created_at >= _month_start(today),
               AIUsageEvent.outcome != AIOutcome.REFUSED)
    ).scalar() or 0
    return Allowance(used=int(used), limit=monthly_limit(), month=today.replace(day=1))


def available_to(actor: User | None) -> bool:
    """Permission **and** configuration, as one answer.

    **The navigation deliberately does not use this.** `base.html` shows the
    assistant on `can("ai.use")` alone, so an Owner or Admin still reaches
    the page when cloud AI is switched off or unkeyed -- that page is where
    the difference between those two states is explained and where the
    feature is configured, and hiding the link would make configuring it
    undiscoverable. Kept as the honest "is this usable right now" predicate
    for a caller that wants both facts at once; `answer` re-checks
    everything itself regardless."""
    from app.services.access import holds

    return bool(holds(actor, AI_PERMISSION) and is_configured())


def _record(actor: User, outcome: AIOutcome, *, reason: str | None = None,
            answer: AIAnswer | None = None, model: str | None = None) -> AIUsageEvent:
    """AI-007: one row per attempt, written on every path including the
    failures. Committed on its own, so a provider failure still leaves
    evidence that the call was made."""
    event = AIUsageEvent(
        provider=AIProvider.GEMINI,
        model=(answer.model if answer else None) or model or model_name(),
        request_kind=AIRequestKind.INSIGHT,
        outcome=outcome,
        reason=reason,
        actor_id=actor.id,
        prompt_tokens=answer.prompt_tokens if answer else None,
        completion_tokens=answer.completion_tokens if answer else None,
        total_tokens=answer.total_tokens if answer else None,
    )
    db.session.add(event)
    db.session.commit()
    return event


# --- AI-005: what the model is told it is ---------------------------------------------

_INSTRUCTION = """You are the business assistant for {name}, a single restaurant in Nepal.

You help the owner, administrators and managers understand their own trading figures. \
Answer only questions about running this restaurant: sales, menu performance, \
pricing, stock and wastage, staffing patterns, table turnover and service times.

Rules you must follow:
- Use only the figures given to you below. They are the restaurant's own records.
- If the figures do not answer the question, say exactly what is missing. Never \
estimate, extrapolate or invent a number, and never present a guess as a figure.
- Amounts are in Nepalese rupees (NPR). Do not convert currencies.
- You have no customer records, and you must not ask for any. Do not discuss \
individual customers or individual members of staff.
- Decline anything unrelated to running this restaurant, briefly and politely.
- Be concise and practical. Prefer a short answer with one clear recommendation \
over a long one.
- This is a conversation: earlier messages may be follow-ups. The figures below \
are always the current ones.

Today is {today}.

The restaurant's figures:
{context}"""


def build_context(today: date | None = None, period: str = DEFAULT_PERIOD) -> str:
    """The aggregate figures sent with a question.

    **Aggregates only, and no personal data** -- see D-AI-01 in this
    module's docstring. Everything here is a total or a count; no row that
    identifies a person is assembled, so none can be sent.
    """
    from app.services.inventory import build_inventory_report
    from app.services.sales import (
        build_operations_report,
        build_report,
        db_today,
        top_items,
        totals_for,
    )

    today = today or db_today()
    start, end = period_range(period, today)
    label = PERIODS[period]

    totals = totals_for(start, end)
    report = build_report(start, end, label)
    operations = build_operations_report(start, end, label)
    stock = build_inventory_report(start, end, label)
    # The same number of days immediately before, for "compared with" questions.
    previous_end = start - timedelta(days=1)
    previous_start = previous_end - (end - start)
    previous = totals_for(previous_start, previous_end)

    lines = [
        f"Period: {start.isoformat()} to {end.isoformat()} ({label.lower()}).",
        f"Completed orders: {totals.orders}. Net revenue: NPR {totals.net}. "
        f"Average order: NPR {totals.average}.",
        f"Previous period of the same length ({previous_start.isoformat()} to "
        f"{previous_end.isoformat()}): {previous.orders} completed orders, net NPR {previous.net}, "
        f"average NPR {previous.average}.",
        f"Gross NPR {totals.gross}, discounts NPR {totals.discounts}, tax NPR {totals.tax}, "
        f"refunds NPR {totals.refunds}, collected NPR {totals.collected}.",
        f"Orders placed: {report.placed}. Cancelled: {report.cancelled}. "
        f"Still open: {report.active}.",
    ]
    if report.unpaid_completed:
        lines.append(f"Completed orders still owing money: {report.unpaid_completed}, "
                     f"totalling NPR {report.outstanding_completed}.")

    methods = payments_by_method(start, end)
    if methods:
        lines.append("Payments received by method (count, amount): "
                     + ", ".join(f"{method}: {count}, NPR {amount}" for method, count, amount in methods))

    dishes = top_items(start, end)
    if dishes:
        lines.append("Best-selling dishes (quantity sold, revenue):")
        for dish in dishes:
            lines.append(f"  - {dish.name}: {dish.quantity} sold, NPR {dish.revenue}")

    if report.by_source:
        lines.append("By order type (completed orders, net revenue):")
        for source, source_totals, _ in report.by_source:
            lines.append(f"  - {source.value}: {source_totals.orders} orders, "
                         f"NPR {source_totals.net}")

    if report.by_hour:
        busiest = sorted(report.by_hour, key=lambda row: -row[1].orders)[:5]
        lines.append("Busiest hours (hour of day, completed orders): "
                     + ", ".join(f"{hour:02d}:00 ({hour_totals.orders})"
                                 for hour, hour_totals in busiest))

    prep = operations.preparation
    if prep.prepared:
        lines.append(
            f"Kitchen: {prep.prepared} orders timed, average {prep.average_minutes} minutes, "
            f"slowest {prep.slowest_minutes} minutes, {prep.late} took over 30 minutes.")
    bookings = operations.reservations
    if bookings.booked:
        lines.append(
            f"Reservations: {bookings.booked} booked, {bookings.honoured} honoured, "
            f"{bookings.cancelled} cancelled, {bookings.no_show} no-shows, "
            f"{bookings.guests} guests in total.")
    if operations.tables:
        lines.append("Table turnover (completed orders, revenue):")
        for row in operations.tables[:10]:
            lines.append(f"  - {row.table_name}: {row.orders} orders, NPR {row.covers}")

    busy = [row for row in stock.rows if row.consumed or row.wasted][:10]
    if busy:
        lines.append("Ingredient usage (consumed, wasted, waste share):")
        for row in busy:
            lines.append(f"  - {row.ingredient.name} ({row.ingredient.unit.value}): "
                         f"{row.consumed} consumed, {row.wasted} wasted, "
                         f"{row.wastage_share}% waste")
    if stock.below_minimum:
        lines.append("At or below minimum stock: "
                     + ", ".join(i.name for i in stock.below_minimum))

    return "\n".join(lines)


def payments_by_method(start: date, end: date) -> list[tuple[str, int, Decimal]]:
    """Payment ledger entries in the range, grouped by method. Totals only."""
    from app.models.payment_ledger import LedgerEntryType, PaymentLedgerEntry

    lo = datetime.combine(start, datetime.min.time())
    hi = datetime.combine(end + timedelta(days=1), datetime.min.time())
    rows = db.session.execute(
        sa.select(PaymentLedgerEntry.method, sa.func.count(), sa.func.sum(PaymentLedgerEntry.amount))
        .where(PaymentLedgerEntry.entry_type == LedgerEntryType.PAYMENT,
               PaymentLedgerEntry.created_at >= lo, PaymentLedgerEntry.created_at < hi)
        .group_by(PaymentLedgerEntry.method)
        .order_by(PaymentLedgerEntry.method)
    ).all()
    return [(getattr(method, "value", method), int(count), Decimal(total or 0))
            for method, count, total in rows]


def system_instruction(today: date | None = None, period: str = DEFAULT_PERIOD) -> str:
    """AI-005: the restaurant-scoped instructions carried by every
    request."""
    from app.services.restaurant import get_restaurant
    from app.services.sales import db_today

    today = today or db_today()
    name = getattr(get_restaurant(), "name", None) or "the restaurant"
    return _INSTRUCTION.format(name=name, today=today.isoformat(),
                               context=build_context(today, period))


@dataclass(frozen=True)
class Insight:
    text: str
    event: AIUsageEvent


def conversation(actor: User) -> list[AIChatMessage]:
    """This account's thread, oldest first. Only ever its own."""
    return list(db.session.scalars(
        sa.select(AIChatMessage).where(AIChatMessage.user_id == actor.id).order_by(AIChatMessage.id)))


def clear_conversation(actor: User) -> None:
    db.session.execute(sa.delete(AIChatMessage).where(AIChatMessage.user_id == actor.id))
    db.session.commit()


def _history(actor: User) -> tuple[tuple[str, str], ...]:
    """The most recent messages that fit the budget, oldest first."""
    recent = list(db.session.scalars(
        sa.select(AIChatMessage).where(AIChatMessage.user_id == actor.id)
        .order_by(AIChatMessage.id.desc()).limit(HISTORY_MESSAGES)))
    kept, used = [], 0
    for message in recent:
        used += len(message.content)
        if used > HISTORY_CHARS:
            break
        kept.append((message.role, message.content))
    # Gemini expects a conversation to start with the user.
    while kept and kept[-1][0] != "user":
        kept.pop()
    return tuple(reversed(kept))


def _save_exchange(actor: User, question: str, reply: str) -> None:
    db.session.add_all([AIChatMessage(user_id=actor.id, role="user", content=question),
                        AIChatMessage(user_id=actor.id, role="model", content=reply)])
    db.session.flush()
    keep = sa.select(AIChatMessage.id).where(AIChatMessage.user_id == actor.id) \
        .order_by(AIChatMessage.id.desc()).limit(MAX_MESSAGES)
    # Materialised first: MySQL refuses LIMIT inside an IN subquery.
    keep_ids = list(db.session.scalars(keep))
    db.session.execute(sa.delete(AIChatMessage).where(AIChatMessage.user_id == actor.id,
                                                      AIChatMessage.id.not_in(keep_ids)))


def answer(question: str, *, actor: User | None, period: str = DEFAULT_PERIOD) -> Insight:
    """Ask the assistant a question.

    Raises ``PermissionDenied`` when the actor may not use it, and
    ``AIUnavailable`` for every other refusal or failure -- each of which is
    recorded first, so the usage table is complete even when the answer is
    not.
    """
    # 1. AI-004. The service authorizes its own actor (AUTH-009), so a
    #    route is not the only thing standing between a Manager and the
    #    provider. A denial here is *not* metered: nothing was spent and
    #    no provider was reached.
    authorize_actor(actor, AI_PERMISSION)

    # 2. AI-003 / AI-009. Off or unkeyed is an ordinary, expected state.
    if not is_configured():
        reason = "disabled" if not current_app.config.get("AI_ENABLED", False) else "no_key"
        _record(actor, AIOutcome.REFUSED, reason=reason)
        raise AIUnavailable("The AI assistant is not available on this installation.", reason)

    if period not in PERIODS:
        raise AIUnavailable("Choose a period from the list.", "bad_period")

    # 3. The hard monthly allowance. Pause at 100%, per §2.4. Through HQ the
    #    allowance is HQ's, per branch, and HQ refuses with 402 when it is used up.
    standing = allowance()
    if not via_hq() and standing.exhausted:
        _record(actor, AIOutcome.REFUSED, reason="over_allowance")
        raise AIUnavailable(
            f"This month's AI allowance is used up ({standing.used} of {standing.limit} "
            f"requests). It resets at the start of next month.", "over_allowance")

    # 4. The call itself.
    try:
        result = ask(question, system_instruction=system_instruction(period=period),
                     history=_history(actor))
    except AIUnavailable as exc:
        _record(actor, AIOutcome.FAILED, reason=exc.kind)
        raise

    # No separate audit row: ``AIUsageEvent`` already names the actor, the
    # time, the model and the outcome, and a second record of the same
    # facts would need its own CHECK-widening migration to say nothing new.
    # The question and the answer are recorded nowhere -- see the note on
    # the model about why.
    _save_exchange(actor, question.strip(), result.text)  # committed by _record below
    return Insight(text=result.text, event=_record(actor, AIOutcome.SUCCEEDED, answer=result))


def recent_usage(limit: int = 50) -> list[AIUsageEvent]:
    """The newest attempts, for the Owner/Admin usage panel (AI-007)."""
    return (db.session.query(AIUsageEvent)
            .order_by(AIUsageEvent.created_at.desc(), AIUsageEvent.id.desc())
            .limit(limit).all())


def usage_summary(today: date | None = None) -> dict:
    """This month's totals, from the recorded rows only.

    ``tokens`` is the sum of what the provider actually reported; requests
    it reported nothing for contribute nothing, rather than an estimate.
    """
    from app.services.sales import db_today

    today = today or db_today()
    since = _month_start(today)
    row = db.session.execute(
        sa.select(
            sa.func.count(),
            sa.func.coalesce(sa.func.sum(AIUsageEvent.total_tokens), 0),
            sa.func.sum(sa.case((AIUsageEvent.outcome == AIOutcome.SUCCEEDED, 1), else_=0)),
            sa.func.sum(sa.case((AIUsageEvent.outcome == AIOutcome.FAILED, 1), else_=0)),
            sa.func.sum(sa.case((AIUsageEvent.outcome == AIOutcome.REFUSED, 1), else_=0)),
        ).where(AIUsageEvent.created_at >= since)
    ).one()
    return {
        "attempts": int(row[0] or 0),
        "tokens": int(row[1] or 0),
        "succeeded": int(row[2] or 0),
        "failed": int(row[3] or 0),
        "refused": int(row[4] or 0),
    }

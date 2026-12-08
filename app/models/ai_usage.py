"""AI-007 — the local record of every AI request.

One row per attempt, written **whether or not the attempt succeeded**, so
the record answers the questions an owner paying for a cloud service
actually asks: how much am I using, who is using it, and how often does it
fail?

Three properties this table is designed around:

* **Append-only in practice.** Nothing updates or deletes these rows; they
  are evidence, like the payment ledger and the audit log.
* **Honest about what it does not know.** Token counts are nullable,
  because they come from the provider's own response and a failed request
  has none. They are never estimated — §2.4 of the approved plan forbids
  fabricating provider usage, and a guessed number in a cost record is
  worse than a blank one.
* **No prompt or answer text.** Only the shape of the request is kept. The
  question an owner asked may name a supplier, a member of staff or a
  commercial problem, and storing it would turn this table into a second,
  unguarded copy of that. The audit log records *that* the assistant was
  used; this records what it cost.
"""

from __future__ import annotations

import enum
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db
from app.models.enums import enum_column


class AIProvider(str, enum.Enum):
    """Who answered. Only Gemini exists today; the column is an enum rather
    than a constant so that adding a second provider is a migration, not a
    reinterpretation of old rows."""

    GEMINI = "gemini"


class AIRequestKind(str, enum.Enum):
    """What the request was for -- so usage can be attributed to a feature
    rather than appearing as one undifferentiated total."""

    INSIGHT = "insight"            # AI-006: business, sales, menu, operations


class AIOutcome(str, enum.Enum):
    """How the attempt ended.

    ``REFUSED`` is this application declining (over allowance, not
    permitted); ``FAILED`` is the provider or the network failing. Keeping
    them apart matters: one is a budget decision the restaurant made, the
    other is a fault.
    """

    SUCCEEDED = "succeeded"
    FAILED = "failed"
    REFUSED = "refused"


class AIUsageEvent(db.Model):
    """One AI request attempt."""

    __tablename__ = "ai_usage_events"
    __table_args__ = (
        sa.CheckConstraint("prompt_tokens IS NULL OR prompt_tokens >= 0",
                           name="ck_ai_usage_prompt_tokens_nonnegative"),
        sa.CheckConstraint("completion_tokens IS NULL OR completion_tokens >= 0",
                           name="ck_ai_usage_completion_tokens_nonnegative"),
        sa.CheckConstraint("total_tokens IS NULL OR total_tokens >= 0",
                           name="ck_ai_usage_total_tokens_nonnegative"),
        # The allowance is counted per calendar month per installation, so
        # that count must never be a table scan.
        sa.Index("ix_ai_usage_events_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    provider: Mapped[AIProvider] = mapped_column(
        enum_column(AIProvider, 16, name="ck_ai_usage_events_provider"), nullable=False)
    # The model string as sent, not an enum: the provider's model names are
    # theirs to change, and an old row must keep saying which one answered.
    model: Mapped[str] = mapped_column(sa.String(100), nullable=False)
    request_kind: Mapped[AIRequestKind] = mapped_column(
        enum_column(AIRequestKind, 16, name="ck_ai_usage_events_request_kind"), nullable=False)
    outcome: Mapped[AIOutcome] = mapped_column(
        enum_column(AIOutcome, 16, name="ck_ai_usage_events_outcome"), nullable=False)
    # Short machine tag for a failure or refusal (``no_key``, ``unreachable``,
    # ``over_allowance``...), never prose and never the provider's own message,
    # which could echo the key.
    reason: Mapped[str | None] = mapped_column(sa.String(40), nullable=True)

    # RESTRICT, like every other actor reference in this schema: a usage
    # record that cannot say who made the request is not a usage record.
    actor_id: Mapped[int] = mapped_column(
        sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)

    prompt_tokens: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    completion_tokens: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)
    total_tokens: Mapped[int | None] = mapped_column(sa.Integer, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime, server_default=sa.func.now(), nullable=False)

    actor = relationship("User", lazy="joined")

    def __repr__(self) -> str:  # pragma: no cover - debug aid only
        return (f"<AIUsageEvent id={self.id} {self.provider.value}/{self.model} "
                f"{self.outcome.value} tokens={self.total_tokens}>")

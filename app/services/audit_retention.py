"""Audit-log retention (STATUS known issue #8, PRODUCTION_READINESS S9).

The audit log only grows. Every sign-in, every order transition, every
price change and every refund adds a row, and nothing has ever removed one,
so on a long-lived installation the table becomes the largest in the
database and an operator eventually deletes rows by hand — which is the
worst possible outcome for a record whose value is that nobody edits it.

The design, and what it refuses to do
-------------------------------------
**Deleting an audit row destroys evidence**, so this is built to be
conservative rather than convenient:

* **Nothing is deleted unless an operator asks.** There is no scheduler, no
  startup hook and no default-on behaviour. It runs when somebody runs it.
* **A dry run is the default.** ``apply=False`` reports exactly what would
  go and writes nothing, so the first thing an operator sees is the size of
  the decision.
* **A floor on the retention period.** Nothing shorter than
  ``MINIMUM_RETENTION_DAYS`` is accepted, however it is asked for. An
  accidental ``--days 1`` must not be able to empty the table.
* **Security events are kept longer than operational ones.** A failed login
  from six months ago is exactly the row an investigation needs; a menu
  item's price change from six months ago is not. The two have separate
  periods and the security one cannot be set below the operational one.
* **The deletion is itself audited.** One ``audit_retention_applied`` row
  records how many were removed, of which kinds, and the cut-off — so the
  gap in the log explains itself. That row is written **in the same
  transaction** as the deletion, so there can be no deletion without its
  explanation.
* **Bounded batches.** A first run on a years-old installation could match
  hundreds of thousands of rows; deleting them in one statement would hold
  a long lock on the table every other write touches.

What it does not do, deliberately
---------------------------------
It does not archive. Exporting rows before deleting them needs a decision
about *where* — a file, an object store, another database — and an operator
who then has to look after it. Until that decision exists, the honest
options are "keep" and "delete", and pretending otherwise would leave
somebody believing they had an archive they did not have. The
`scripts/backup_database.py` backups are the archive: take one first, which
is what the CLI tells the operator to do.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import sqlalchemy as sa

from app.extensions import db
from app.models.audit_log import AuditEvent, AuditLog
from app.models.user import User
from app.services.access import authorize_actor
from app.services.errors import ValidationError
from app.utils.clock import db_now
from app.utils.permissions import Permission

#: No retention period shorter than this is accepted, however it is asked
#: for. Three months is long enough to cover a quarterly review and an
#: investigation that starts late.
MINIMUM_RETENTION_DAYS = 90

#: The default operational period: a year of ordinary activity.
DEFAULT_RETENTION_DAYS = 365

#: The default for security-relevant events, kept longer because they are
#: what an investigation reaches for. Two years.
DEFAULT_SECURITY_RETENTION_DAYS = 730

#: Rows deleted per statement, so a first run on an old installation does
#: not hold a long lock on a table every other write touches.
BATCH_SIZE = 1000

#: A safety ceiling on one invocation. A run that wants to remove more than
#: this stops and says so, rather than quietly working for an hour; the
#: operator runs it again, having seen the scale.
MAX_ROWS_PER_RUN = 200_000


def _security_events() -> frozenset[AuditEvent]:
    """Events an investigation would want, kept for the longer period.

    Chosen by what the event *is evidence of*, not by which module writes
    it: authentication, authorization, account lifecycle, and anything that
    moves money or permissions. Derived from the enum's own names so that a
    new security event added later is covered without anybody remembering
    to add it here -- the failure mode of a hand-maintained list is that it
    silently stops protecting the newest events.
    """
    keywords = ("login", "logout", "password", "session", "account", "staff",
                "owner", "role", "permission", "member", "admin", "token",
                "invite", "reset", "payment", "refund", "ledger", "discount",
                "retention", "privilege")
    return frozenset(
        event for event in AuditEvent
        if any(word in event.value for word in keywords)
    )


class RetentionError(ValidationError):
    """The request was refused. Nothing was deleted."""


def _fail(field_name: str, message: str):
    raise RetentionError({field_name: [message]})


@dataclass
class RetentionPlan:
    """What a run would remove, or did.

    ``applied`` distinguishes a dry run from a deletion, so a caller can
    never mistake one for the other.
    """

    applied: bool
    cutoff: datetime
    security_cutoff: datetime
    operational_removed: int = 0
    security_removed: int = 0
    by_event: dict[str, int] = field(default_factory=dict)
    capped: bool = False

    @property
    def total(self) -> int:
        return self.operational_removed + self.security_removed


def _coerce_days(raw, field_name: str, default: int) -> int:
    if raw is None or raw == "":
        return default
    try:
        days = int(raw)
    except (TypeError, ValueError):
        _fail(field_name, "The retention period must be a whole number of days.")
    if days < MINIMUM_RETENTION_DAYS:
        _fail(field_name,
              f"The retention period cannot be shorter than {MINIMUM_RETENTION_DAYS} days. "
              "Deleting an audit row destroys evidence.")
    return days


def plan(days=None, security_days=None, *, now: datetime | None = None) -> RetentionPlan:
    """What a run with these periods would remove. Reads only.

    Safe to call from anywhere, including a page, because it writes nothing
    and takes no lock.
    """
    now = now or db_now()
    operational_days = _coerce_days(days, "days", DEFAULT_RETENTION_DAYS)
    secure_days = _coerce_days(security_days, "security_days", DEFAULT_SECURITY_RETENTION_DAYS)
    if secure_days < operational_days:
        _fail("security_days",
              "Security events must be kept at least as long as operational ones.")

    cutoff = now - timedelta(days=operational_days)
    security_cutoff = now - timedelta(days=secure_days)
    security = _security_events()

    result = RetentionPlan(applied=False, cutoff=cutoff, security_cutoff=security_cutoff)
    rows = db.session.execute(
        sa.select(AuditLog.event_type, sa.func.count())
        .where(sa.or_(
            sa.and_(AuditLog.event_type.in_(security), AuditLog.created_at < security_cutoff),
            sa.and_(AuditLog.event_type.notin_(security), AuditLog.created_at < cutoff),
        ))
        .group_by(AuditLog.event_type)
    ).all()

    for event_type, count in rows:
        result.by_event[event_type.value] = int(count)
        if event_type in security:
            result.security_removed += int(count)
        else:
            result.operational_removed += int(count)
    result.capped = result.total > MAX_ROWS_PER_RUN
    return result


def apply_retention(days=None, security_days=None, *, actor: User | None = None,
                    now: datetime | None = None) -> RetentionPlan:
    """Delete the rows ``plan()`` names, in batches, and record that it
    happened.

    ``actor`` is the operator. It may be ``None`` only outside a request --
    this is a command-line operation, and ``authorize_actor`` enforces that
    distinction (AUTH-009). A run that would exceed ``MAX_ROWS_PER_RUN`` is
    refused with its own count, so the operator sees the scale before
    agreeing to it.
    """
    authorize_actor(actor, Permission.AUDIT_VIEW)

    intended = plan(days, security_days, now=now)
    if intended.capped:
        _fail("days",
              f"This would remove {intended.total:,} rows, more than the "
              f"{MAX_ROWS_PER_RUN:,} allowed in one run. Take a backup, then run it "
              "again -- repeatedly if necessary -- so each step stays small enough "
              "to be interrupted safely.")
    if intended.total == 0:
        return RetentionPlan(applied=True, cutoff=intended.cutoff,
                             security_cutoff=intended.security_cutoff)

    security = _security_events()
    removed = 0
    while True:
        # Select the ids first, then delete by id: a LIMIT on a DELETE is
        # not portable between SQLite and MySQL, and this keeps each
        # statement's lock footprint explicit.
        ids = db.session.execute(
            sa.select(AuditLog.id)
            .where(sa.or_(
                sa.and_(AuditLog.event_type.in_(security),
                        AuditLog.created_at < intended.security_cutoff),
                sa.and_(AuditLog.event_type.notin_(security),
                        AuditLog.created_at < intended.cutoff),
            ))
            .order_by(AuditLog.id)
            .limit(BATCH_SIZE)
        ).scalars().all()
        if not ids:
            break
        db.session.execute(sa.delete(AuditLog).where(AuditLog.id.in_(ids)))
        removed += len(ids)

    # The gap in the log explains itself -- and in the same transaction as
    # the deletion, so there cannot be one without the other.
    db.session.add(AuditLog(
        event_type=AuditEvent.AUDIT_RETENTION_APPLIED,
        user_id=actor.id if actor is not None else None,
        success=True,
        metadata_json=json.dumps({
            "removed": removed,
            "operational": intended.operational_removed,
            "security": intended.security_removed,
            "cutoff": intended.cutoff.isoformat(timespec="seconds"),
            "security_cutoff": intended.security_cutoff.isoformat(timespec="seconds"),
            "by_event": intended.by_event,
        }, sort_keys=True),
    ))
    db.session.commit()

    return RetentionPlan(
        applied=True, cutoff=intended.cutoff, security_cutoff=intended.security_cutoff,
        operational_removed=intended.operational_removed,
        security_removed=intended.security_removed,
        by_event=dict(intended.by_event),
    )

"""Read the O3.6 shadow-mode disagreement log so it can be reviewed.

**Why this exists.** AUTH-008 enforcement is deliberately switched off and
must stay off "until the shadow-mode disagreement log has been reviewed"
(`docs/STATUS.md`, `docs/RMS_FINAL_REMAINING_WORK.md` §3.1). Shadow mode
has recorded that evidence since O3.6, but the only way to read it was to
page `/admin/audit` filtered to one event type, one row at a time. A
reviewer deciding whether to enforce does not need rows; they need to know
**which way** the two answers differ, **where**, and **how often**. So the
milestone was blocked less by the decision than by the absence of anything
to decide from.

This module answers that and nothing else. It is **read-only**: it issues
one SELECT, writes nothing, changes no policy, and cannot switch
enforcement on. Reading a log must never be able to alter what the log
describes.

**The distinction the whole decision turns on.** A disagreement is not one
kind of thing:

* **WIDENS** — the policy would have *allowed* what the authoritative gate
  *denied*. Enforcing grants access that nobody has today. This is the
  direction that carries security risk, and the one to read first.
* **NARROWS** — the policy would have *denied* what the authoritative gate
  *allowed*. Enforcing takes away access that staff are using right now.
  This is the direction that carries operational risk: it is what breaks
  a dinner service.

Counting them together produces a number that means nothing. They are
counted, and shown, apart.

**Expected disagreements.** Since AUTH-006 the resolver recognises Owner
and Manager, but the authoritative gate (`require_role` on `users.role`)
lists only STAFF and ADMIN. Every workforce route such an account touches
therefore records a NARROWS disagreement *by design* — that is the
evidence D-AUTH-05 asked for, not a defect. They are tallied separately so
they cannot inflate the figure a reviewer judges.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import sqlalchemy as sa

from app.extensions import db
from app.models.audit_log import AuditEvent, AuditLog

#: Enforcing would grant access nobody has today.
WIDENS = "widens"
#: Enforcing would withdraw access that is in use today.
NARROWS = "narrows"

#: Global roles the authoritative gate does not admit. A disagreement from
#: one of these is expected until AUTH-007/AUTH-008 land; see the module
#: docstring.
ROLES_THE_AUTHORITATIVE_GATE_REFUSES = frozenset({"owner", "manager"})


@dataclass(frozen=True)
class DisagreementGroup:
    """One (direction, route, permission, membership role, reason) bucket."""

    direction: str
    route: str
    permission: str
    membership_role: str | None
    reason: str
    global_role: str
    count: int
    actors: int
    first_seen: datetime
    last_seen: datetime

    @property
    def expected(self) -> bool:
        """True when this is the documented Owner/Manager case."""
        return (self.direction == NARROWS
                and self.global_role in ROLES_THE_AUTHORITATIVE_GATE_REFUSES)


@dataclass(frozen=True)
class ReviewSummary:
    """Everything a reviewer needs to answer "can enforcement go on?"."""

    total: int
    widens: int
    narrows: int
    expected: int
    unexplained: int
    malformed: int
    groups: list[DisagreementGroup] = field(default_factory=list)
    window_days: int | None = None
    first_seen: datetime | None = None
    last_seen: datetime | None = None

    @property
    def safe_to_consider_enforcement(self) -> bool:
        """**Not** a recommendation, and deliberately narrow.

        True only when the log contains no WIDENS disagreement and no
        unexplained NARROWS one. It says the evidence holds no surprise —
        it does not say enforcement should be switched on, which is
        AUTH-008 and the owner's call. A log with nothing in it returns
        False, because no evidence is not the same as good evidence.
        """
        return self.total > 0 and self.widens == 0 and self.unexplained == 0


def _rows(window_days: int | None):
    query = db.session.query(AuditLog).filter(
        AuditLog.event_type == AuditEvent.AUTHZ_SHADOW_DISAGREEMENT
    )
    if window_days is not None:
        cutoff = datetime.utcnow() - timedelta(days=window_days)
        query = query.filter(AuditLog.created_at >= cutoff)
    return query.order_by(AuditLog.created_at.asc()).all()


def summarise(window_days: int | None = None) -> ReviewSummary:
    """Group the disagreement log. One SELECT; nothing is written.

    ``window_days`` limits the report to recent rows, because a log that
    spans a policy change is two populations mixed together.
    """
    buckets: dict[tuple, dict] = {}
    malformed = 0
    seen: list[datetime] = []

    for row in _rows(window_days):
        try:
            meta = json.loads(row.metadata_json or "{}")
            # Both answers must be present and genuinely boolean: a row
            # missing them cannot be placed in a direction, and guessing
            # one would corrupt the only number that matters.
            authoritative = meta["authoritative_allowed"]
            shadow = meta["shadow_allowed"]
            if not isinstance(authoritative, bool) or not isinstance(shadow, bool):
                raise TypeError("non-boolean decision")
            if authoritative == shadow:
                # Not a disagreement at all. Shadow mode should never have
                # written it, so it is counted as malformed rather than
                # silently dropped.
                raise ValueError("row records no disagreement")
        except (ValueError, TypeError, KeyError, json.JSONDecodeError):
            malformed += 1
            continue

        key = (
            WIDENS if shadow else NARROWS,
            meta.get("route", "?"),
            meta.get("permission", "?"),
            meta.get("membership_role"),
            meta.get("reason", "?"),
            meta.get("global_role", "?"),
        )
        bucket = buckets.setdefault(key, {"count": 0, "actors": set(),
                                          "first": row.created_at, "last": row.created_at})
        bucket["count"] += 1
        bucket["actors"].add(row.user_id)
        bucket["first"] = min(bucket["first"], row.created_at)
        bucket["last"] = max(bucket["last"], row.created_at)
        seen.append(row.created_at)

    groups = [
        DisagreementGroup(
            direction=k[0], route=k[1], permission=k[2], membership_role=k[3],
            reason=k[4], global_role=k[5], count=v["count"], actors=len(v["actors"]),
            first_seen=v["first"], last_seen=v["last"],
        )
        for k, v in buckets.items()
    ]
    # Widening first, then by weight: the order a reviewer should read.
    groups.sort(key=lambda g: (g.direction != WIDENS, g.expected, -g.count, g.route))

    tally = Counter()
    for g in groups:
        tally[g.direction] += g.count
        if g.expected:
            tally["expected"] += g.count
        elif g.direction == NARROWS:
            tally["unexplained"] += g.count

    return ReviewSummary(
        total=sum(g.count for g in groups),
        widens=tally[WIDENS],
        narrows=tally[NARROWS],
        expected=tally["expected"],
        unexplained=tally["unexplained"],
        malformed=malformed,
        groups=groups,
        window_days=window_days,
        first_seen=min(seen) if seen else None,
        last_seen=max(seen) if seen else None,
    )


def coverage() -> dict[str, int]:
    """How much of the shadowed surface the log actually covers.

    A review is only as good as the traffic behind it: a log with two
    routes in it says nothing about the other fifty-two, and a reviewer
    who is not told that will read silence as agreement. Imported lazily
    so this module stays importable without the policy loaded.
    """
    from app.services.authz_shadow import ROUTE_PERMISSIONS

    distinct = db.session.query(
        sa.func.count(sa.distinct(AuditLog.user_id))
    ).filter(AuditLog.event_type == AuditEvent.AUTHZ_SHADOW_DISAGREEMENT).scalar() or 0

    return {
        "shadowed_routes": len(ROUTE_PERMISSIONS),
        "routes_with_disagreements": len({g.route for g in summarise().groups}),
        "accounts_with_disagreements": int(distinct),
    }

"""Reading the O3.6 disagreement log (`app/services/authz_review.py`).

AUTH-008 enforcement is gated on a review of that log. These tests pin the
two things a review depends on being right:

* **Direction.** A disagreement that would *grant* access nobody holds is
  not the same event as one that would *withdraw* access in daily use.
  Summing them produces a number that means nothing, and the verdict this
  module prints is built on the split.
* **Read-only.** Reading evidence must not be able to change it, or the
  policy it describes.

The expected/unexplained split matters for the same reason: Owner and
Manager disagree with the authoritative gate *by design* since AUTH-006,
and letting those inflate the figure would make a clean log look alarming
(or, worse, train a reviewer to ignore the number).
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta

import pytest

from app.extensions import db as _db
from app.models.audit_log import AuditEvent, AuditLog
from app.services.authz_review import NARROWS, WIDENS, summarise
from app.models.user import Role
from tests.conftest import make_user


def disagreement(*, authoritative: bool, shadow: bool, route="GET /staff/orders",
                 permission="orders.view", global_role="staff",
                 membership_role="branch_staff", reason="policy",
                 user_id=None, created_at=None, metadata=None) -> AuditLog:
    """One row shaped exactly as `authz_shadow.record_disagreement` writes it."""
    payload = {
        "permission": permission, "route": route,
        "authoritative_allowed": authoritative, "shadow_allowed": shadow,
        "reason": reason, "global_role": global_role,
        "membership_role": membership_role,
        "organization_id": 1, "branch_id": 1,
        "target_user_id": None, "discount_cap": None,
    }
    if metadata is not None:
        payload = metadata
    row = AuditLog(
        event_type=AuditEvent.AUTHZ_SHADOW_DISAGREEMENT,
        user_id=user_id, success=True,
        metadata_json=json.dumps(payload),
        created_at=created_at or datetime.utcnow(),
    )
    _db.session.add(row)
    _db.session.commit()
    return row


@pytest.fixture
def actor(app, db):
    return make_user("cook", "cook@example.com", role=Role.STAFF)


# =============================================================================
# direction — the distinction the enforcement decision turns on
# =============================================================================


def test_an_empty_log_is_not_a_clean_bill_of_health(app, db):
    report = summarise()
    assert report.total == 0
    # No evidence is not good evidence.
    assert report.safe_to_consider_enforcement is False


def test_a_widening_disagreement_is_counted_as_widening(app, db, actor):
    """The policy would allow what the gate denied: enforcing grants access."""
    disagreement(authoritative=False, shadow=True, user_id=actor.id)

    report = summarise()
    assert (report.widens, report.narrows) == (1, 0)
    assert report.groups[0].direction == WIDENS
    assert report.safe_to_consider_enforcement is False


def test_a_narrowing_disagreement_is_counted_as_narrowing(app, db, actor):
    """The policy would deny what the gate allowed: enforcing takes access away."""
    disagreement(authoritative=True, shadow=False, user_id=actor.id)

    report = summarise()
    assert (report.widens, report.narrows) == (0, 1)
    assert report.groups[0].direction == NARROWS


def test_the_two_directions_are_never_summed_into_one_number(app, db, actor):
    disagreement(authoritative=False, shadow=True, user_id=actor.id, route="GET /admin/accounts")
    disagreement(authoritative=True, shadow=False, user_id=actor.id, route="GET /staff/orders")

    report = summarise()
    assert report.total == 2
    assert report.widens == 1 and report.narrows == 1


def test_widening_groups_are_reported_first(app, db, actor):
    """A reviewer reads from the top; the dangerous direction belongs there."""
    for _ in range(9):
        disagreement(authoritative=True, shadow=False, user_id=actor.id, route="GET /staff/orders")
    disagreement(authoritative=False, shadow=True, user_id=actor.id, route="GET /admin/audit")

    report = summarise()
    # Outnumbered nine to one and still first.
    assert report.groups[0].direction == WIDENS
    assert report.groups[0].count == 1


# =============================================================================
# expected vs unexplained
# =============================================================================


@pytest.mark.parametrize("role", ["owner", "manager"])
def test_owner_and_manager_narrowings_are_expected_not_alarming(app, db, actor, role):
    """`require_role` admits only STAFF and ADMIN, so these disagree by
    design since AUTH-006. Counting them as problems would bury the ones
    that are."""
    disagreement(authoritative=True, shadow=False, global_role=role, user_id=actor.id)

    report = summarise()
    assert report.expected == 1
    assert report.unexplained == 0
    assert report.groups[0].expected is True
    assert report.safe_to_consider_enforcement is True


def test_an_owner_widening_is_never_treated_as_expected(app, db, actor):
    """Only the *narrowing* Owner case is documented. An Owner the policy
    would grant something the gate refuses is a finding, not furniture."""
    disagreement(authoritative=False, shadow=True, global_role="owner", user_id=actor.id)

    report = summarise()
    assert report.groups[0].expected is False
    assert report.widens == 1
    assert report.safe_to_consider_enforcement is False


def test_a_staff_narrowing_is_unexplained_and_blocks_the_verdict(app, db, actor):
    disagreement(authoritative=True, shadow=False, global_role="staff", user_id=actor.id)

    report = summarise()
    assert report.unexplained == 1
    assert report.safe_to_consider_enforcement is False


# =============================================================================
# grouping, windows, and rows that cannot be trusted
# =============================================================================


def test_identical_disagreements_group_and_count_distinct_accounts(app, db):
    one = make_user("cook_one", "cook_one@example.com", role=Role.STAFF)
    two = make_user("cook_two", "cook_two@example.com", role=Role.STAFF)
    for user_id in (one.id, one.id, two.id):
        disagreement(authoritative=True, shadow=False, user_id=user_id)

    report = summarise()
    assert len(report.groups) == 1
    assert report.groups[0].count == 3
    assert report.groups[0].actors == 2


def test_different_routes_do_not_group_together(app, db, actor):
    disagreement(authoritative=True, shadow=False, route="GET /staff/orders", user_id=actor.id)
    disagreement(authoritative=True, shadow=False, route="GET /staff/kitchen", user_id=actor.id)

    assert len(summarise().groups) == 2


def test_a_window_excludes_rows_from_before_a_policy_change(app, db, actor):
    disagreement(authoritative=False, shadow=True, user_id=actor.id,
                 created_at=datetime.utcnow() - timedelta(days=40))
    disagreement(authoritative=True, shadow=False, user_id=actor.id)

    assert summarise().total == 2
    recent = summarise(window_days=7)
    assert recent.total == 1 and recent.widens == 0


@pytest.mark.parametrize("payload", [
    {},                                                      # no answers at all
    {"authoritative_allowed": True},                         # half a comparison
    {"authoritative_allowed": "yes", "shadow_allowed": "no"},  # not booleans
    {"authoritative_allowed": True, "shadow_allowed": True},   # not a disagreement
])
def test_a_row_that_cannot_be_placed_is_counted_not_guessed(app, db, actor, payload):
    """Guessing a direction would corrupt the only number that matters, so
    an unreadable row is reported as unreadable."""
    disagreement(authoritative=True, shadow=False, user_id=actor.id, metadata=payload)

    report = summarise()
    assert report.malformed == 1
    assert report.total == 0


def test_malformed_json_does_not_raise(app, db, actor):
    _db.session.add(AuditLog(event_type=AuditEvent.AUTHZ_SHADOW_DISAGREEMENT,
                             user_id=actor.id, success=True, metadata_json="{not json"))
    _db.session.commit()

    assert summarise().malformed == 1


def test_other_audit_events_are_ignored_entirely(app, db, actor):
    _db.session.add(AuditLog(event_type=AuditEvent.ORDER_CREATED, user_id=actor.id,
                             success=True, metadata_json=json.dumps({"order_id": 1})))
    _db.session.commit()

    assert summarise().total == 0


# =============================================================================
# reading evidence must not change it
# =============================================================================


def test_summarising_writes_nothing(app, db, actor):
    disagreement(authoritative=False, shadow=True, user_id=actor.id)
    before = _db.session.query(AuditLog).count()

    summarise()
    summarise(window_days=1)

    _db.session.expire_all()
    assert _db.session.query(AuditLog).count() == before


def test_reviewing_cannot_switch_route_enforcement_on(app, db, actor):
    """Reading the evidence must not move the boundary it describes.

    Note what this does *not* assert. An earlier draft checked the role
    grant maps were empty — they are not, and have not been since
    AUTH-007; service-level authorization decides from them. What is
    still off is **route-level** enforcement (AUTH-008), and that is what
    a report must not be able to change.
    """
    import inspect

    from app.utils import authorization
    from app.utils.permissions import BRANCH_ROLE_GRANTS, ORGANIZATION_ROLE_GRANTS

    before = (dict(ORGANIZATION_ROLE_GRANTS), dict(BRANCH_ROLE_GRANTS))

    disagreement(authoritative=False, shadow=True, user_id=actor.id)
    summarise()
    summarise(window_days=30)

    assert (dict(ORGANIZATION_ROLE_GRANTS), dict(BRANCH_ROLE_GRANTS)) == before
    # And the route gate still decides on the global role alone.
    assert "user.role in roles" in inspect.getsource(authorization.require_role)

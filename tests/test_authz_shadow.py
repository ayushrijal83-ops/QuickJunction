"""O3.6: workforce authorization shadow mode (AUTH-011, D-AUTH-05).

The existing ``require_role`` gate stays authoritative. These tests prove
that the shadow evaluator answers the approved O3.5 policy correctly, records
only genuine disagreements, and changes nothing at all about the request --
not the decision, not the status code, not a single row.

Layout:

- **S1** the route-to-permission map, pinned against the independently
  written one in tests/test_permissions.py.
- **S2** ``decide()``: the pure policy answer, for every role including the
  Owner and Manager the O3.4 resolver cannot yet produce from the database.
- **S3** ``evaluate()``: membership, branch and target context from real
  rows, each untrusted state failing closed.
- **S4** the integration: agreement is silent, disagreement is recorded, and
  the response is identical either way.
- **S5** the security properties, stated as tests rather than claims.
- **S6** failure handling and query cost.
"""

from __future__ import annotations

import dataclasses
import importlib.abc
import json
import logging
import sys

import pytest
import sqlalchemy as sa
from flask import g
from sqlalchemy import event

from app.extensions import db as _db
from app.models.audit_log import AuditEvent, AuditLog
from app.models.organization import BranchRole, OrganizationMembership, OrganizationRole
from app.models.user import Role
from app.services import authz_shadow
from app.services.auth_context import WorkforceContextError
from app.services.authz_shadow import (
    REASON_CONTEXT_PREFIX,
    REASON_DENIED_BY_POLICY,
    REASON_INELIGIBLE,
    REASON_MISSING_BRANCH,
    REASON_NO_MEMBERSHIP_ROLE,
    REASON_NOT_WORKFORCE,
    ROUTE_PERMISSIONS,
    ShadowDecision,
    decide,
    evaluate,
    permission_for,
    shadow_check,
)
from app.utils.permissions import AuthContext, Permission
from app.utils.role_matrix import BRANCH_ROLE_POLICY, ORGANIZATION_ROLE_POLICY
from tests.authz_baseline_world import build_world, sign_in
from tests.test_permissions import ROUTE_PERMISSION

P = Permission


# --- helpers ---------------------------------------------------------------------------------


def _context(role: Role, *, organization_role=None, branch_role=None, organization_id=1, branch_id=1,
             active=True, approved=True, user_id=7) -> AuthContext:
    return AuthContext(user_id=user_id, global_role=role, is_active=active, staff_approved=approved,
                       organization_id=organization_id, branch_id=branch_id,
                       organization_role=organization_role, branch_role=branch_role)


def _as(client, user):
    """Sign in as ``user`` for the next request.

    ``get_current_user()`` caches the account on ``g``, and the test client
    reuses the app context the fixtures already pushed, so a second sign-in
    inside one test would otherwise keep serving the first account. The
    baseline suite never hits this because it builds a fresh client per case.
    """
    sign_in(client, user)
    g.pop("current_user", None)


def _disagreements():
    return _db.session.execute(
        sa.select(AuditLog).where(AuditLog.event_type == AuditEvent.AUTHZ_SHADOW_DISAGREEMENT)
    ).scalars().all()


def _membership(user):
    return _db.session.execute(
        sa.select(OrganizationMembership).where(OrganizationMembership.user_id == user.id)).scalar_one()


def _snapshot():
    """Every row of every table, so a test can prove nothing moved."""
    rows = {}
    inspector = sa.inspect(_db.engine)
    for table in sorted(inspector.get_table_names()):
        if table in ("audit_logs", "alembic_version"):
            continue            # the audit trail is what shadow mode writes to
        columns = [c["name"] for c in inspector.get_columns(table)]
        with _db.engine.connect() as conn:
            rows[table] = sorted(
                (tuple(r) for r in conn.execute(sa.text(f"SELECT {', '.join(columns)} FROM {table}"))),
                key=repr)
    return rows


# --- S1: the route-to-permission map ----------------------------------------------------------


def test_the_shadow_route_map_matches_the_pinned_route_permissions():
    """tests/test_permissions.py pins its own copy against the O3.1 route
    baseline, so this equality is what keeps the application's map from
    drifting away from the routes it claims to cover."""
    assert dict(ROUTE_PERMISSIONS) == ROUTE_PERMISSION
    assert len(ROUTE_PERMISSIONS) == 83   # + QR table ordering (9, 2026-12-19), assistant new chat, DC1 role change, DC6 ledger, DC3 POS, DC5 admin, DC7 inventory, DC8 assistant, DC9 organization, DC10 booking times and logo


def test_every_mapped_route_is_actually_served(app):
    served = {f"{method} {rule.rule}"
              for rule in app.url_map.iter_rules()
              for method in rule.methods - {"HEAD", "OPTIONS"}}
    assert set(ROUTE_PERMISSIONS) <= served


def test_head_resolves_to_the_same_permission_as_get():
    """O3.6 review F2. Flask adds HEAD to every GET rule and dispatches it to
    the same view through the same gate, but reports ``request.method`` as
    "HEAD"; the GET-keyed map must answer it, or the request runs unshadowed."""
    get_rules = [key for key in ROUTE_PERMISSIONS if key.startswith("GET ")]
    assert get_rules, "the map must contain GET rules for this to mean anything"
    for key in get_rules:
        rule = key[len("GET "):]
        assert permission_for(f"HEAD {rule}") is ROUTE_PERMISSIONS[key], rule


def test_head_is_not_a_back_door_into_the_map():
    """Normalization answers HEAD *only* through a real GET entry: it invents
    no mapping for a route the map does not cover, and no other method
    borrows GET's answer."""
    assert permission_for("HEAD /account/") is None          # a real route, not workforce
    assert permission_for("HEAD /not-a-route") is None
    # POST-only in the map: no GET entry to borrow, so HEAD stays unmapped.
    assert "GET /admin/accounts/<int:user_id>/deactivate" not in ROUTE_PERMISSIONS
    assert permission_for("HEAD /admin/accounts/<int:user_id>/deactivate") is None
    for method in ("PUT", "DELETE", "PATCH", "OPTIONS", "head", "Head"):
        assert permission_for(f"{method} /admin/payments") is None, method


def test_get_and_post_lookups_are_unchanged():
    """The map itself did not move: every pinned pair still answers exactly
    as before, and nothing was duplicated into it."""
    assert len(ROUTE_PERMISSIONS) == 83   # + QR table ordering (9, 2026-12-19), assistant new chat, DC1 role change, DC6 ledger, DC3 POS, DC5 admin, DC7 inventory, DC8 assistant, DC9 organization, DC10 booking times and logo
    for key, permission in ROUTE_PERMISSIONS.items():
        assert permission_for(key) is permission, key


# --- S2: decide() -- the policy answer, by membership role ------------------------------------


@pytest.mark.parametrize("organization_role", list(OrganizationRole))
def test_an_organization_role_is_answered_by_its_own_policy(organization_role):
    policy = ORGANIZATION_ROLE_POLICY[organization_role]
    context = _context(Role.ADMIN, organization_role=organization_role)
    for permission in Permission:
        decision = decide(context, permission)
        assert decision.allowed is (permission in policy.allowed), permission
        assert decision.membership_role == organization_role.value


@pytest.mark.parametrize("branch_role", list(BranchRole))
def test_a_branch_role_is_answered_by_its_own_policy(branch_role):
    policy = BRANCH_ROLE_POLICY[branch_role]
    context = _context(Role.STAFF, branch_role=branch_role)
    for permission in Permission:
        decision = decide(context, permission)
        assert decision.allowed is (permission in policy.allowed), permission
        assert decision.membership_role == branch_role.value


def test_the_owner_policy_answers_every_permission(scratch_owner=None):
    """Owner: 26 allowed, 0 denied -- the role the resolver cannot yet
    produce from the database (AUTH-006), answered here directly."""
    context = _context(Role.OWNER, organization_role=OrganizationRole.OWNER)
    assert all(decide(context, p).allowed for p in Permission)
    assert decide(context, P.ORGANIZATION_OWNER_MANAGE).allowed is True


def test_the_admin_policy_denies_only_owner_management():
    context = _context(Role.ADMIN, organization_role=OrganizationRole.ADMIN)
    denied = [p for p in Permission if not decide(context, p).allowed]
    assert denied == [P.ORGANIZATION_OWNER_MANAGE]


def test_a_manager_never_reaches_an_admin_only_permission_through_the_global_role():
    """D-AUTH-02: membership-role grants are not unioned with compatibility
    grants. A Manager must not regain refunds.create (or any other
    Admin-only permission) through a global-role fallback."""
    manager = _context(Role.MANAGER, branch_role=BranchRole.MANAGER)
    assert decide(manager, P.REFUNDS_CREATE).allowed is False
    assert decide(manager, P.REFUNDS_CREATE).reason == REASON_DENIED_BY_POLICY
    # Even carrying the ADMIN global role, the branch policy is what answers.
    disguised = _context(Role.ADMIN, branch_role=BranchRole.MANAGER)
    assert decide(disguised, P.REFUNDS_CREATE).allowed is False
    for permission in ORGANIZATION_ROLE_POLICY[OrganizationRole.ADMIN].allowed:
        if permission not in BRANCH_ROLE_POLICY[BranchRole.MANAGER].allowed:
            assert decide(manager, permission).allowed is False, permission


def test_a_customer_is_never_workforce():
    decision = decide(_context(Role.CUSTOMER, organization_role=OrganizationRole.ADMIN), P.ORDERS_VIEW)
    assert (decision.allowed, decision.reason) == (False, REASON_NOT_WORKFORCE)


@pytest.mark.parametrize("role, active, approved", [
    (Role.STAFF, True, False),      # awaiting approval
    (Role.STAFF, False, True),      # deactivated
    (Role.ADMIN, False, True),      # deactivated admin
])
def test_an_ineligible_account_is_refused_whatever_its_membership_role(role, active, approved):
    """D-AUTH-10, unchanged: inactive accounts are never eligible and active
    Staff needs staff_approved; an active Admin does not."""
    context = _context(role, organization_role=OrganizationRole.ADMIN, active=active, approved=approved)
    decision = decide(context, P.ORDERS_VIEW)
    assert (decision.allowed, decision.reason) == (False, REASON_INELIGIBLE)


def test_an_active_admin_is_eligible_without_staff_approved():
    context = _context(Role.ADMIN, organization_role=OrganizationRole.ADMIN, approved=False)
    assert decide(context, P.ORDERS_VIEW).allowed is True


def test_a_workforce_account_with_no_membership_role_fails_closed():
    decision = decide(_context(Role.ADMIN), P.ORDERS_VIEW)
    assert (decision.allowed, decision.reason) == (False, REASON_NO_MEMBERSHIP_ROLE)


def test_a_branch_permission_without_a_branch_fails_closed():
    context = _context(Role.STAFF, branch_role=BranchRole.STAFF, branch_id=None)
    decision = decide(context, P.ORDERS_VIEW)
    assert (decision.allowed, decision.reason) == (False, REASON_MISSING_BRANCH)


def test_the_decision_records_the_discount_cap_without_applying_it():
    """R5 stays NOT_ENFORCED here: the cap is reported for the investigator,
    and the Manager's answer for discounts.apply is the policy's, unchanged."""
    manager = decide(_context(Role.MANAGER, branch_role=BranchRole.MANAGER), P.DISCOUNTS_APPLY)
    admin = decide(_context(Role.ADMIN, organization_role=OrganizationRole.ADMIN), P.DISCOUNTS_APPLY)
    assert manager.discount_cap == "staff_cap" and admin.discount_cap == "admin_maximum"
    assert manager.allowed is True and admin.allowed is True


# --- S3: evaluate() -- context resolved from real rows ----------------------------------------


def test_an_active_membership_resolves_and_is_allowed(db):
    w = build_world()
    decision = evaluate(w.accounts["admin"], P.ORDERS_VIEW)
    assert decision.allowed is True
    assert (decision.organization_id, decision.branch_id) == (w.organization.id, w.branch.id)
    assert decision.membership_role == OrganizationRole.ADMIN.value


def test_staff_resolves_to_the_branch_role(db):
    w = build_world()
    decision = evaluate(w.accounts["staff"], P.ORDERS_VIEW)
    assert decision.allowed is True
    assert decision.membership_role == BranchRole.STAFF.value
    assert decision.branch_id == w.branch.id


@pytest.mark.parametrize("damage, code", [
    ("revoke_membership", "revoked_membership"),
    ("delete_membership", "missing_membership"),
    ("unknown_role", "role_mismatch"),
    ("owner_role", "unexpected_owner"),
    ("revoke_assignment", "revoked_assignment"),
    ("delete_assignment", "missing_assignment"),
])
def test_an_untrusted_workforce_context_fails_closed(db, damage, code):
    """Every state the O3.4 resolver refuses is a shadow *deny* carrying its
    code -- never an allow, and never an error."""
    w = build_world()
    admin = w.accounts["admin"]
    membership = _membership(admin)
    if damage == "revoke_membership":
        _db.session.execute(sa.text("UPDATE organization_memberships SET status = 'revoked', "
                                    "revoked_at = CURRENT_TIMESTAMP WHERE id = :i"), {"i": membership.id})
    elif damage == "delete_membership":
        _db.session.execute(sa.text("DELETE FROM branch_assignments WHERE membership_id = :i"),
                            {"i": membership.id})
        _db.session.execute(sa.text("DELETE FROM organization_memberships WHERE id = :i"), {"i": membership.id})
    elif damage == "unknown_role":
        _db.session.execute(sa.text("UPDATE organization_memberships SET organization_role = NULL WHERE id = :i"),
                            {"i": membership.id})
    elif damage == "owner_role":
        _db.session.execute(sa.text("UPDATE organization_memberships SET organization_role = 'owner' "
                                    "WHERE id = :i"), {"i": membership.id})
    elif damage == "revoke_assignment":
        _db.session.execute(sa.text("UPDATE branch_assignments SET status = 'revoked', "
                                    "revoked_at = CURRENT_TIMESTAMP WHERE membership_id = :i"),
                            {"i": membership.id})
    else:                       # delete_assignment
        _db.session.execute(sa.text("DELETE FROM branch_assignments WHERE membership_id = :i"),
                            {"i": membership.id})
    _db.session.commit()

    decision = evaluate(admin, P.ORDERS_VIEW)
    assert decision.allowed is False
    assert decision.reason == f"{REASON_CONTEXT_PREFIX}{code}"


@pytest.mark.parametrize("code", [
    "missing_identity", "invalid_identity", "missing_membership", "ambiguous_membership",
    "wrong_organization", "revoked_membership", "unexpected_owner", "role_mismatch",
    "missing_assignment", "ambiguous_assignment", "wrong_branch", "revoked_assignment",
    "database_error",
])
def test_every_resolver_refusal_becomes_a_fail_closed_deny(db, monkeypatch, code):
    """Whatever the O3.4 resolver refuses -- including the cross-branch and
    wrong-organization states whose rows a composite foreign key and the
    single-branch identity rule make awkward to build -- is a deny carrying
    that code. Never an allow, never an error, never a raised exception."""
    w = build_world()

    def refuse(user):
        raise WorkforceContextError(code, "refused for the test")

    monkeypatch.setattr(authz_shadow, "resolve_auth_context", refuse)
    decision = evaluate(w.accounts["admin"], P.ORDERS_VIEW)
    assert decision.allowed is False
    assert decision.reason == f"{REASON_CONTEXT_PREFIX}{code}"
    assert decision.actor_id == w.accounts["admin"].id


def test_a_customer_account_is_denied_without_a_workforce_lookup(db):
    w = build_world()
    decision = evaluate(w.accounts["customer"], P.ORDERS_VIEW)
    assert (decision.allowed, decision.reason) == (False, REASON_NOT_WORKFORCE)


def test_an_inactive_account_is_denied(db):
    w = build_world()
    decision = evaluate(w.accounts["inactive_admin"], P.ORDERS_VIEW)
    assert (decision.allowed, decision.reason) == (False, REASON_INELIGIBLE)


def test_a_missing_installation_identity_fails_closed(db):
    w = build_world()
    _db.session.execute(sa.text("DELETE FROM installation"))
    _db.session.commit()
    decision = evaluate(w.accounts["admin"], P.ORDERS_VIEW)
    assert decision.allowed is False
    assert decision.reason == f"{REASON_CONTEXT_PREFIX}missing_identity"


# --- S3b: target context ----------------------------------------------------------------------


def test_a_target_sensitive_permission_records_its_target(db):
    w = build_world()
    decision = evaluate(w.accounts["admin"], P.ACCOUNTS_MANAGE, target_user_id=w.target_staff.id)
    assert decision.target_user_id == w.target_staff.id
    assert decision.allowed is True        # R1-R3 are NOT_ENFORCED; the target is recorded only


def test_a_non_target_permission_never_records_a_target(db):
    w = build_world()
    decision = evaluate(w.accounts["admin"], P.ORDERS_VIEW, target_user_id=w.target_staff.id)
    assert decision.target_user_id is None


@pytest.mark.parametrize("target", ["self", "unknown", "other_organization"])
def test_target_context_never_changes_the_shadow_answer(db, target):
    """R1-R3 enforcement is AUTH-012, not this milestone: the decision is the
    actor's policy answer whoever the target is, and the target is recorded
    for the investigation that enforcement work will need."""
    w = build_world()
    admin = w.accounts["admin"]
    target_id = {"self": admin.id, "unknown": 10 ** 7, "other_organization": w.customer_b.id}[target]
    decision = evaluate(admin, P.ACCOUNTS_MANAGE, target_user_id=target_id)
    assert decision.allowed is True
    assert decision.target_user_id == target_id


# --- S4: the integration -----------------------------------------------------------------------


def test_agreement_is_silent(db, client):
    """An admin allowed by both systems, and a customer denied by both:
    no audit row either way."""
    w = build_world()
    _as(client, w.accounts["admin"])
    assert client.get("/admin/payments").status_code == 200
    _as(client, w.accounts["customer"])
    assert client.get("/admin/payments").status_code == 403
    assert _disagreements() == []


def test_the_whole_workforce_route_matrix_agrees_on_a_healthy_installation(db, client):
    """No-noise check: on a correctly enrolled installation the new policy
    and today's gates agree on every workforce route, for both roles that
    can hold one. A disagreement here would mean real audit noise."""
    w = build_world()
    for account in ("admin", "staff", "customer"):
        _as(client, w.accounts[account])
        for key in ROUTE_PERMISSIONS:
            method, rule = key.split(" ", 1)
            if "<" in rule:
                continue        # the parameterised rules need live ids; covered by the baseline suite
            client.open(rule, method=method)
    assert _disagreements() == [], [
        (row.user_id, row.metadata_json) for row in _disagreements()]


def _revoke(user):
    _db.session.execute(sa.text("UPDATE organization_memberships SET status = 'revoked', "
                                "revoked_at = CURRENT_TIMESTAMP WHERE user_id = :u"), {"u": user.id})
    _db.session.commit()


def test_what_shadow_mode_recorded_is_now_refused(db, client):
    """**Before AUTH-008** (route enforcement): an admin whose membership was
    revoked was still admitted -- the gate read ``users.role`` -- and shadow
    mode recorded the disagreement. That was the signal D-AUTH-05 collected
    before enforcement.

    **After:** the gate *is* the membership policy, so the same request is
    refused with the D-AUTH-04 403, and there is no disagreement left to
    record: authoritative and policy answers are one decision now."""
    w = build_world()
    admin = w.accounts["admin"]
    _revoke(admin)

    sign_in(client, admin)
    response = client.get("/admin/payments")

    assert response.status_code == 403
    assert response.get_json()["error"]["code"] == "workplace_access_unverified"
    assert _disagreements() == []


def test_workforce_routes_no_longer_invoke_the_shadow_evaluator(db, client, monkeypatch):
    """**Before AUTH-008** this substituted an "allow everything" policy and
    proved the gate's denial stood while the disagreement was recorded.

    **After:** workforce routes are gated by ``permission_required`` and do
    not call the shadow evaluator at all (its evidence role ended when
    enforcement began, and the bidirectional parity tests now catch any
    policy/grant-map drift at test time). A substituted evaluator is never
    consulted and cannot change any answer."""
    w = build_world()
    calls = []

    def allow_everything(user, permission, *, target_user_id=None):
        calls.append(permission)
        return ShadowDecision(allowed=True, permission=permission, reason="allowed",
                              actor_id=user.id, global_role=user.role,
                              organization_id=1, branch_id=1, branch_role=BranchRole.MANAGER)

    monkeypatch.setattr(authz_shadow, "evaluate", allow_everything)
    sign_in(client, w.accounts["staff"])
    assert client.get("/admin/payments").status_code == 403, "the enforced denial stands"
    assert calls == []
    assert _disagreements() == []


def test_shadow_check_still_records_a_disagreement_when_called(db):
    """The evaluator itself is intact: handed an authoritative answer that
    differs from the policy, it writes exactly the row it always wrote."""
    w = build_world()
    admin = w.accounts["admin"]
    _revoke(admin)

    decision = shadow_check(admin, True, route="GET /admin/payments")

    assert decision.allowed is False
    (row,) = _disagreements()
    assert row.user_id == admin.id and row.success is True
    assert '"authoritative_allowed": true' in row.metadata_json
    assert '"shadow_allowed": false' in row.metadata_json
    assert '"reason": "context_revoked_membership"' in row.metadata_json
    assert '"permission": "payments.view"' in row.metadata_json
    assert '"route": "GET /admin/payments"' in row.metadata_json


def test_routes_with_no_mapped_permission_are_not_shadowed(db, client):
    """Customer, public and shared routes are outside the workforce map and
    are never evaluated at all."""
    w = build_world()
    sign_in(client, w.accounts["customer"])
    assert client.get("/account/").status_code == 200
    assert client.get("/preferences").status_code == 200
    assert client.get("/").status_code == 200
    assert _disagreements() == []


def test_an_anonymous_request_is_never_shadowed(db, client):
    build_world()
    assert client.get("/admin/payments").status_code in (302, 401)
    assert _disagreements() == []


# --- S5: the security properties ----------------------------------------------------------------


@pytest.mark.parametrize("account, path, expected", [
    ("admin", "/admin/payments", 200),
    ("staff", "/admin/payments", 403),
    ("customer", "/admin/payments", 403),
    ("staff", "/staff/orders", 200),
    ("customer", "/staff/orders", 403),
])
def test_status_codes_are_exactly_the_baseline(db, client, account, path, expected):
    w = build_world()
    sign_in(client, w.accounts[account])
    assert client.get(path).status_code == expected


def test_a_recorded_disagreement_changes_no_other_row(db, client):
    """The audit row is the only thing shadow mode may write: no permission,
    membership, assignment, role, account or financial row moves."""
    w = build_world()
    admin = w.accounts["admin"]
    _revoke(admin)
    before = _snapshot()

    # Called directly since AUTH-008 (workforce routes no longer shadow).
    shadow_check(admin, True, route="GET /admin/payments")
    assert len(_disagreements()) == 1

    assert _snapshot() == before


def test_shadow_mode_grants_nothing_at_runtime():
    """A shadow decision never becomes a grant.

    **Before AUTH-008** that was true because nothing read the runtime grant
    maps. Since AUTH-008 the maps *are* what routes and services enforce
    (through ``app.services.access``), so the guarantee is now that the
    shadow evaluator's own answer is never consulted by any gate -- it reads
    the policy module directly and only ever records -- and that the two
    agree, the Manager case D-AUTH-02 names refused on both sides."""
    from app.utils.permissions import BRANCH_ROLE_GRANTS, has_permission, permissions_for

    context = _context(Role.STAFF, branch_role=BranchRole.MANAGER)
    # The shadow evaluator and the permission layer now agree -- and agree on
    # a denial for the permission a Manager must never regain.
    assert P.REFUNDS_CREATE not in BRANCH_ROLE_GRANTS[BranchRole.MANAGER]
    assert P.REFUNDS_CREATE not in permissions_for(context)
    assert decide(context, P.REFUNDS_CREATE).allowed is False
    assert not has_permission(context, P.REFUNDS_CREATE)
    # A shadow decision is still a record, not an authorization: it carries
    # no grant of its own, and the authoritative gate never consults it.
    assert decide(context, P.ORDERS_VIEW).allowed is True


def test_a_refund_still_behaves_exactly_as_before(db, client):
    """A financial route, through the full stack with shadow mode live: the
    ledger result is the ordinary one and no extra row appears."""
    w = build_world()
    sign_in(client, w.accounts["admin"])
    entries_before = _db.session.execute(sa.text("SELECT COUNT(*) FROM payment_ledger_entries")).scalar()
    response = client.post(
        f"/staff/orders/{w.paid_order.id}/payments/{w.payment_entry.id}/refund",
        data={"amount": "10.00", "reason": "spilled"})
    assert response.status_code in (302, 303)
    entries_after = _db.session.execute(sa.text("SELECT COUNT(*) FROM payment_ledger_entries")).scalar()
    assert entries_after == entries_before + 1      # the refund, and nothing else
    assert _disagreements() == []


# --- S6: failure handling and cost ---------------------------------------------------------------


def test_an_evaluator_failure_leaves_the_request_untouched(db, client, monkeypatch):
    def explode(*args, **kwargs):
        raise RuntimeError("shadow evaluation is broken")

    monkeypatch.setattr(authz_shadow, "evaluate", explode)
    w = build_world()
    before = _snapshot()

    _as(client, w.accounts["admin"])
    assert client.get("/admin/payments").status_code == 200
    _as(client, w.accounts["customer"])
    assert client.get("/admin/payments").status_code == 403

    assert _disagreements() == []
    assert _snapshot() == before


def test_an_audit_failure_leaves_the_request_untouched(db, client, monkeypatch):
    """The disagreement cannot be written: the response, and the session the
    view goes on to use, must be unaffected."""
    def explode(*args, **kwargs):
        raise RuntimeError("the audit row cannot be written")

    monkeypatch.setattr(authz_shadow, "record_disagreement", explode)
    w = build_world()
    admin = w.accounts["admin"]
    _revoke(admin)

    # Called directly since AUTH-008; the failure is swallowed, not raised.
    assert shadow_check(admin, True, route="GET /admin/payments") is None
    assert _disagreements() == []
    # The session the caller goes on to use was not left broken.
    sign_in(client, w.accounts["staff"])
    assert client.get("/staff/orders").status_code == 200


def test_shadow_check_returns_none_outside_a_mapped_route(db):
    """No mapping, no evaluation: the service does not even resolve a
    context for a route it is not responsible for."""
    w = build_world()
    assert shadow_check(w.accounts["admin"], True, route="GET /not-a-route") is None
    assert shadow_check(w.accounts["admin"], True, route="DELETE /admin/payments") is None
    assert _disagreements() == []


def test_the_shadow_evaluation_costs_two_selects(db, client):
    """Performance, re-pointed by AUTH-008: the resolver's two column-only
    SELECTs used to be shadow mode's cost; they are now enforcement's -- and
    still exactly two per request, however many times the route gate and the
    services behind it ask (``app.services.access`` memoises per request).
    No N+1, no extra round trip per permission."""
    statements: list[str] = []

    def record(conn, cursor, statement, parameters, context, executemany):
        statements.append(" ".join(statement.split()))

    w = build_world()
    event.listen(_db.engine, "before_cursor_execute", record)
    try:
        sign_in(client, w.accounts["admin"])
        g.pop("current_user", None)
        # A page whose gate, whose services and whose navigation all ask.
        client.get("/admin/payments")
        workforce = [s for s in statements if s.upper().startswith("SELECT")]
        statements.clear()
        _as(client, w.accounts["customer"])
        client.get("/menu")              # a customer: no workforce context at all
        customer = [s for s in statements if s.upper().startswith("SELECT")]
    finally:
        event.remove(_db.engine, "before_cursor_execute", record)

    resolver_queries = [s for s in workforce
                        if "FROM organization_memberships" in s or "FROM installation" in s]
    assert len(resolver_queries) == 2, resolver_queries
    assert not [s for s in customer if "FROM organization_memberships" in s]


def test_a_denied_outsider_costs_no_query_at_all(db, client):
    """Shadow mode runs on denied requests too, to catch the deny-then-allow
    direction -- but a customer or anonymous caller hammering an admin URL
    resolves nothing: the context short-circuits before any workforce
    lookup, so there is no query an outsider can amplify."""
    statements: list[str] = []

    def record(conn, cursor, statement, parameters, context, executemany):
        statements.append(" ".join(statement.split()))

    w = build_world()
    _as(client, w.accounts["customer"])
    event.listen(_db.engine, "before_cursor_execute", record)
    try:
        assert client.get("/admin/payments").status_code == 403
    finally:
        event.remove(_db.engine, "before_cursor_execute", record)

    assert not [s for s in statements if "FROM organization_memberships" in s or "FROM installation" in s]
    assert _disagreements() == []


def test_the_decision_carries_no_sensitive_value(db, client):
    """The audit payload is ids, codes and role names -- nothing a password,
    token, session or request body could ride in on."""
    w = build_world()
    admin = w.accounts["admin"]
    _revoke(admin)
    shadow_check(admin, True, route="GET /admin/payments")    # directly, since AUTH-008

    (row,) = _disagreements()
    payload = row.metadata_json.lower()
    for forbidden in ("password", "token", "secret", "cookie", "session", "@", admin.email.lower()):
        assert forbidden not in payload, forbidden
    # Only ids, codes and role names, and every value a scalar an operator
    # can group by -- no free text that could carry a request value.
    import json
    for key, value in json.loads(row.metadata_json).items():
        assert isinstance(value, (bool, int, str, type(None))), key
    assert set(dataclasses.asdict(ShadowDecision(
        allowed=True, permission=P.ORDERS_VIEW, reason="allowed", actor_id=1,
        global_role=Role.ADMIN))) == {
        "allowed", "permission", "reason", "actor_id", "global_role", "organization_id",
        "branch_id", "organization_role", "branch_role", "target_user_id", "discount_cap"}


# --- S7: the O3.6 security review remediation (F1, F2, F6, F7) ----------------------------------


def _break_the_shadow_import(monkeypatch):
    """Make ``from app.services.authz_shadow import shadow_check`` raise, the
    way a policy that fails its own import-time validation does.

    ``app/utils/role_matrix.py`` runs ``_validate()`` when it is imported and
    raises ``PolicyDefinitionError`` for, say, a new ``Permission`` no role
    classifies. Neither it nor the shadow service is loaded when the
    application starts, so that import happens inside a live request -- which
    is exactly the stage F1 is about. Dropping the module from ``sys.modules``
    forces the real import machinery to run, where the finder refuses it.
    ``monkeypatch`` puts both back afterwards.
    """
    class RefusingFinder(importlib.abc.MetaPathFinder):
        def find_spec(self, name, path, target=None):
            if name == "app.services.authz_shadow":
                raise RuntimeError(
                    "PolicyDefinitionError: unclassified permissions: ['reports.export']")
            return None

    monkeypatch.delitem(sys.modules, "app.services.authz_shadow", raising=False)
    monkeypatch.setattr(sys, "meta_path", [RefusingFinder(), *sys.meta_path])


def test_a_broken_shadow_import_cannot_break_an_allowed_request(db, client, caplog, monkeypatch):
    """F1. The shadow module cannot even be loaded: an allowed request must
    still be allowed and must not become a 500.

    Since AUTH-008 workforce routes do not load the shadow module at all, so
    they are immune by construction (asserted first). The one gate that still
    calls the hook is ``require_role`` -- ``customer_required`` -- so the F1
    guarantee is now proved there: the failure is logged, with the account
    and traceback, and the request is untouched."""
    w = build_world()
    before = _snapshot()
    _break_the_shadow_import(monkeypatch)

    sign_in(client, w.accounts["admin"])
    assert client.get("/admin/payments").status_code == 200, "workforce routes never load it"
    assert client.get("/admin/reports").status_code == 200

    _as(client, w.accounts["customer"])
    with caplog.at_level(logging.WARNING, logger="app.utils.authorization"):
        response = client.get("/preferences")

    assert response.status_code == 200, "the authoritative allow must stand"
    assert response.get_data(as_text=True).strip(), "the protected view must have rendered"
    warnings = [r for r in caplog.records
                if r.name == "app.utils.authorization" and r.levelno == logging.WARNING]
    assert warnings, "a shadow failure must be logged"
    assert f"user_id={w.accounts['customer'].id}" in warnings[0].getMessage()
    assert warnings[0].exc_info is not None
    assert _disagreements() == []
    assert _snapshot() == before


def test_a_broken_shadow_import_cannot_turn_a_denial_into_access(db, client, monkeypatch):
    """F1, the other direction: a shadow that cannot start must not become a
    way in. Every class the gate refuses is refused exactly as before."""
    w = build_world()
    _break_the_shadow_import(monkeypatch)

    _as(client, w.accounts["staff"])
    assert client.get("/admin/payments").status_code == 403      # wrong role
    _as(client, w.accounts["customer"])
    assert client.get("/admin/payments").status_code == 403      # not workforce
    with client.session_transaction() as session:
        session.clear()                                          # anonymous: sign_in(None) is a no-op
    g.pop("current_user", None)
    assert client.get("/admin/payments").status_code in (302, 401)
    assert _disagreements() == []


def test_a_broken_shadow_import_leaves_a_customer_route_alone(db, client, monkeypatch):
    """F1 blast radius. ``customer_required`` is ``require_role`` too, so the
    failed import used to reach customer routes as well, although none of
    them is shadowed at all."""
    w = build_world()
    _break_the_shadow_import(monkeypatch)

    sign_in(client, w.accounts["customer"])
    assert client.get("/preferences").status_code == 200


def test_a_head_request_to_a_workforce_route_is_shadow_evaluated(db, client):
    """F2. HEAD is answered by the rule's GET entry. Since AUTH-008, through
    the real stack, a HEAD request is *enforced* like its GET (a revoked
    admin is refused, not served unshadowed); the evaluator's own HEAD
    normalisation is then checked directly."""
    w = build_world()
    admin = w.accounts["admin"]
    _revoke(admin)

    sign_in(client, admin)
    assert client.head("/admin/payments").status_code == 403, "HEAD is enforced like GET"
    assert _disagreements() == []

    shadow_check(admin, True, route="HEAD /admin/payments")
    (row,) = _disagreements()
    # The row names the method actually served, so HEAD traffic stays
    # distinguishable from GET in the log.
    assert '"route": "HEAD /admin/payments"' in row.metadata_json
    assert '"permission": "payments.view"' in row.metadata_json
    assert '"authoritative_allowed": true' in row.metadata_json
    assert '"shadow_allowed": false' in row.metadata_json


def test_a_head_request_outside_the_workforce_map_is_still_not_shadowed(db, client):
    """F2 stays narrow: HEAD on a customer or public route resolves to no
    permission and is not evaluated."""
    w = build_world()
    admin = w.accounts["admin"]
    _revoke(admin)

    sign_in(client, admin)
    assert client.head("/").status_code == 200
    # Since AUTH-008 the dashboard resolves the workforce context, so a
    # revoked admin gets the D-AUTH-04 403 there -- enforcement, not shadow.
    assert client.head("/account/").status_code == 403
    assert _disagreements() == []


def test_a_disagreement_records_the_target_id_from_the_url(db, client):
    """F6. End to end through ``require_role``: the audit payload's
    ``target_user_id`` must be the id Flask parsed out of
    ``/admin/accounts/<int:user_id>/deactivate``. Rename that parameter, or
    break the extraction, and this fails."""
    w = build_world()
    admin, target = w.accounts["admin"], w.target_staff
    _revoke(admin)

    sign_in(client, admin)
    # Since AUTH-008 the revoked admin is refused outright...
    assert client.post(f"/admin/accounts/{target.id}/deactivate", data={}).status_code == 403
    assert _disagreements() == []
    # ...so the target-id extraction is checked on the request adapter itself,
    # with the same URL rule Flask matched.
    from app.utils.authorization import _shadow_check
    with client.application.test_request_context(f"/admin/accounts/{target.id}/deactivate", method="POST"):
        from flask import request as _request
        _request.url_rule = client.application.url_map.bind("localhost").match(
            f"/admin/accounts/{target.id}/deactivate", method="POST", return_rule=True)[0]
        _request.view_args = {"user_id": target.id}
        _shadow_check(admin, True)

    (row,) = _disagreements()
    payload = json.loads(row.metadata_json)
    assert payload["target_user_id"] == target.id
    assert payload["target_user_id"] != admin.id        # the target, not the actor
    assert payload["permission"] == "accounts.manage"   # target-sensitive, so it is recorded
    assert payload["route"] == "POST /admin/accounts/<int:user_id>/deactivate"
    assert row.user_id == admin.id


def test_a_disagreement_on_a_state_changing_route_changes_nothing_about_it(db, client):
    """F7. The disagreement row commits *before* the view body runs. Prove
    the view still ran, its change landed exactly once, its own audit row is
    there, and the session it inherited was not left damaged."""
    w = build_world()
    admin, target = w.accounts["admin"], w.target_staff
    other_admin = w.accounts["pending_admin"]           # eligible, enrolled, untouched

    # Since AUTH-008: a revoked admin's state change is refused and changes
    # nothing at all.
    _revoke(admin)
    sign_in(client, admin)
    assert client.post(f"/admin/accounts/{target.id}/deactivate", data={}).status_code == 403
    _db.session.expire_all()
    assert _db.session.execute(sa.text("SELECT is_active FROM users WHERE id = :i"),
                               {"i": target.id}).scalar()

    # A valid admin's request runs the view exactly once, with its own audit
    # row, and the session it used is not left damaged.
    _as(client, other_admin)
    response = client.post(f"/admin/accounts/{target.id}/deactivate", data={})
    assert response.status_code == 302
    assert response.headers["Location"].startswith("/admin/accounts")
    _db.session.expire_all()
    assert not _db.session.execute(sa.text("SELECT is_active FROM users WHERE id = :i"),
                                   {"i": target.id}).scalar()
    assert _db.session.execute(
        sa.text("SELECT COUNT(*) FROM audit_logs WHERE event_type = 'account_deactivated'")).scalar() == 1
    assert _disagreements() == []                      # enforcement and policy are one decision

    # The session the view inherited was sound, and the next request works.
    assert client.get("/admin/accounts").status_code == 200
    # ...and re-activating still behaves normally.
    assert client.post(f"/admin/accounts/{target.id}/activate", data={}).status_code == 302
    _db.session.expire_all()
    assert _db.session.execute(sa.text("SELECT is_active FROM users WHERE id = :i"),
                               {"i": target.id}).scalar()

"""AUTH-016, AUTH-017, ADMIN-006 (D-AUTH-07): an authorized Owner or Admin
changes a workforce member's role, through the web interface, audited -- and
the Owner role is never assignable here."""

from __future__ import annotations

import contextlib
import json

import pytest
import sqlalchemy as sa
from flask import g

from app.extensions import db as _db
from app.models.audit_log import AuditEvent, AuditLog
from app.models.organization import BranchAssignment, OrganizationMembership, OrganizationRole, BranchRole
from app.models.user import Role, User
from app.services.access import TargetRefused
from app.services.auth_context import resolve_auth_context
from app.services.workforce import ASSIGNABLE_ROLES, WorkforceError, allowed_targets, change_role
from app.utils.permissions import Permission, PermissionDenied, permissions_for
from tests.authz_baseline_world import build_world, sign_in
from tests.conftest import make_user

HTML = {"Accept": "text/html"}


@pytest.fixture
def w(db):
    return build_world()


@contextlib.contextmanager
def refused(text):
    """A WorkforceError mentioning ``text`` (ValidationError's str() is
    generic; the messages live in .errors)."""
    with pytest.raises(WorkforceError) as exc:
        yield
    assert text in json.dumps(exc.value.errors), exc.value.errors


def _account(name, role, **kwargs):
    return make_user(username=name, email=f"{name}@example.com", role=role, **kwargs)


def _state(user):
    _db.session.expire_all()
    user = _db.session.get(User, user.id)
    membership = _db.session.query(OrganizationMembership).filter_by(user_id=user.id).one()
    branch_roles = {a.branch_role for a in _db.session.query(BranchAssignment).filter_by(
        membership_id=membership.id)}
    return user.role, membership.organization_role, branch_roles


def _as(client, user):
    sign_in(client, user)
    g.pop("current_user", None)


# --- the service ---------------------------------------------------------------------------


@pytest.mark.parametrize("new, expected", [
    (Role.MANAGER, (Role.MANAGER, None, {BranchRole.MANAGER})),
    (Role.ADMIN, (Role.ADMIN, OrganizationRole.ADMIN, {None})),
])
def test_a_staff_member_is_promoted_and_every_row_moves_together(w, new, expected):
    cook = w.target_staff
    assert change_role(cook, new.value, actor=w.accounts["admin"]) is True
    assert _state(cook) == expected
    # The account resolves afterwards -- never left in a role_mismatch.
    context = resolve_auth_context(_db.session.get(User, cook.id))
    assert (context.organization_role or context.branch_role) is not None
    assert permissions_for(context)


def test_a_manager_is_demoted_back_to_staff_and_stays_approved(w):
    manager = _account("themanager", Role.MANAGER)
    assert change_role(manager, "staff", actor=w.accounts["admin"]) is True
    assert _state(manager) == (Role.STAFF, None, {BranchRole.STAFF})
    assert _db.session.get(User, manager.id).staff_approved is True     # not left awaiting approval
    assert resolve_auth_context(_db.session.get(User, manager.id)).is_eligible


def test_no_change_is_a_no_op(w):
    assert change_role(w.target_staff, "staff", actor=w.accounts["admin"]) is False
    assert _db.session.query(AuditLog).filter_by(event_type=AuditEvent.WORKFORCE_ROLE_CHANGED).count() == 0


def test_the_change_is_audited_with_both_roles(w):
    change_role(w.target_staff, "manager", actor=w.accounts["admin"])
    (row,) = _db.session.query(AuditLog).filter_by(event_type=AuditEvent.WORKFORCE_ROLE_CHANGED).all()
    payload = json.loads(row.metadata_json)
    assert row.user_id == w.accounts["admin"].id
    assert (payload["from"], payload["to"]) == ("staff", "manager")
    assert payload["target_user_id"] == w.target_staff.id


def test_the_owner_role_is_never_assignable_here(w):
    assert Role.OWNER not in ASSIGNABLE_ROLES
    assert Role.OWNER not in allowed_targets(Role.ADMIN)
    with refused("command line"):
        change_role(w.target_staff, "owner", actor=w.accounts["admin"])
    assert _state(w.target_staff)[0] is Role.STAFF


def test_a_customer_is_never_re_roled(w):
    with pytest.raises(WorkforceError):
        change_role(w.accounts["customer"], "staff", actor=w.accounts["admin"])
    assert w.accounts["customer"].role is Role.CUSTOMER


def test_an_unknown_role_is_refused(w):
    with refused("Unknown role"):
        change_role(w.target_staff, "superuser", actor=w.accounts["admin"])


@pytest.mark.parametrize("actor", ["staff", "customer", "inactive_admin"])
def test_only_an_authorized_actor_may_change_a_role(w, actor):
    with pytest.raises(PermissionDenied):
        change_role(w.target_staff, "manager", actor=w.accounts[actor])
    assert _state(w.target_staff)[0] is Role.STAFF


def test_a_manager_cannot_promote_anyone(w):
    """A Branch Manager holds neither ``branch.members.manage`` nor
    ``organization.admins.manage`` (O3.5)."""
    manager = _account("themanager", Role.MANAGER)
    with pytest.raises(PermissionDenied):
        change_role(w.target_staff, "manager", actor=manager)


def test_no_self_promotion(w):
    """D-AUTH-09: the four target-sensitive permissions never manage one's
    own account -- so an Admin cannot make themselves the Owner's peer, and a
    Manager cannot promote itself."""
    admin = w.accounts["admin"]
    with pytest.raises(TargetRefused) as exc:
        change_role(admin, "manager", actor=admin)
    assert exc.value.rule == "self"


def test_r1_an_admin_cannot_demote_the_owner(w):
    """R1 answers first: the Owner is protected from an Admin whatever the
    requested role, so the refusal names the rule rather than the CLI."""
    owner = _account("theowner", Role.OWNER)
    with pytest.raises(TargetRefused) as exc:
        change_role(owner, "admin", actor=w.accounts["admin"])
    assert exc.value.rule == "R1_admin_cannot_act_on_owner"
    assert _state(owner) == (Role.OWNER, OrganizationRole.OWNER, {None})


def test_r3_once_an_owner_exists_only_the_owner_changes_an_admin_role(w):
    _account("theowner", Role.OWNER)
    with pytest.raises(TargetRefused) as exc:
        change_role(w.accounts["pending_admin"], "manager", actor=w.accounts["admin"])
    assert exc.value.rule == "R3_only_owner_manages_admins"


def test_the_owner_may_change_an_admin_role(w):
    owner = _account("theowner", Role.OWNER)
    assert change_role(w.accounts["pending_admin"], "manager", actor=owner) is True
    assert _state(w.accounts["pending_admin"])[0] is Role.MANAGER


def test_the_organization_can_never_lose_its_last_admin_through_a_role_change(w):
    """Structural, not a guard: demoting an Admin needs
    ``organization.admins.manage`` (Owner or Admin only) and D-AUTH-09
    forbids self-management, so the only account that can demote the last
    Admin is the Owner -- who holds every authority and can promote a
    replacement."""
    admin, peer = w.accounts["admin"], w.accounts["pending_admin"]
    assert change_role(peer, "manager", actor=admin) is True        # admin is now the only active one

    # The last Admin cannot demote itself...
    with pytest.raises(TargetRefused) as exc:
        change_role(admin, "manager", actor=admin)
    assert exc.value.rule == "self"
    # ...and no other role holds the permission to do it.
    for actor in (w.accounts["staff"], _account("themanager", Role.MANAGER), w.accounts["customer"]):
        with pytest.raises(PermissionDenied):
            change_role(admin, "manager", actor=actor)
    assert _state(admin)[0] is Role.ADMIN

    # The Owner may, because the Owner can appoint a new Admin.
    owner = _account("theowner", Role.OWNER)
    assert change_role(admin, "manager", actor=owner) is True
    assert change_role(_db.session.get(User, peer.id), "admin", actor=owner) is True


def test_a_member_without_an_active_membership_is_not_re_roled(w):
    cook = w.target_staff
    _db.session.execute(sa.text("UPDATE organization_memberships SET status = 'revoked', "
                                "revoked_at = CURRENT_TIMESTAMP WHERE user_id = :u"), {"u": cook.id})
    _db.session.commit()
    with refused("reinstate"):
        change_role(cook, "manager", actor=w.accounts["admin"])


# --- the web interface (AUTH-017) ------------------------------------------------------------


def test_an_admin_changes_a_role_from_the_accounts_page(w, client):
    _as(client, w.accounts["admin"])
    page = client.get("/admin/accounts", headers=HTML).get_data(as_text=True)
    assert f'action="/admin/accounts/{w.target_staff.id}/role"' in page
    assert '<option value="manager">Manager</option>' in page
    assert '"owner"' not in page                                   # never offered

    response = client.post(f"/admin/accounts/{w.target_staff.id}/role", data={"role": "manager"}, headers=HTML)
    assert response.status_code == 302
    assert _state(w.target_staff)[0] is Role.MANAGER


def test_the_page_offers_no_role_change_for_your_own_account(w, client):
    _as(client, w.accounts["admin"])
    page = client.get("/admin/accounts", headers=HTML).get_data(as_text=True)
    assert f'action="/admin/accounts/{w.accounts["admin"].id}/role"' not in page


@pytest.mark.parametrize("who, status", [("staff", 403), ("customer", 403), ("manager", 403), ("owner", 302)])
def test_the_route_is_gated(w, client, who, status):
    user = {"staff": lambda: w.accounts["staff"], "customer": lambda: w.accounts["customer"],
            "manager": lambda: _account("themanager", Role.MANAGER),
            "owner": lambda: _account("theowner", Role.OWNER)}[who]()
    _as(client, user)
    response = client.post(f"/admin/accounts/{w.target_staff.id}/role", data={"role": "manager"}, headers=HTML)
    assert response.status_code == status


def test_a_refused_change_flashes_and_writes_nothing(w, client):
    _account("theowner", Role.OWNER)
    _as(client, w.accounts["admin"])
    response = client.post(f"/admin/accounts/{w.accounts['pending_admin'].id}/role",
                           data={"role": "manager"}, headers=HTML)
    # R3 refuses: an authorization refusal, so the ordinary 403 -- not a flash.
    assert response.status_code == 403
    assert _state(w.accounts["pending_admin"])[0] is Role.ADMIN


def test_an_unknown_account_is_404(w, client):
    _as(client, w.accounts["admin"])
    assert client.post("/admin/accounts/999999/role", data={"role": "staff"}, headers=HTML).status_code == 404

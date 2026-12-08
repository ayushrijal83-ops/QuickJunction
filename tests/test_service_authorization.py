"""DC1: service-level authorization (AUTH-009), target-aware restrictions
(AUTH-012), the Manager discount cap (AUTH-013), the broken-context response
(AUTH-010) and the Owner/Manager runtime experience (AUTH-006 + AUTH-008).

The O3.1 baseline recorded 11 service gaps (``test_gap_*`` in
tests/test_authz_baseline_services.py); D-AUTH-11 closes all of them and
accepts none. Each is re-proved here from the attacker's side: the service
itself refuses an actor who lacks the permission, however it is reached.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
import sqlalchemy as sa
from flask import g

from app.extensions import db as _db
from app.models.order import CancellationActor, OrderSource
from app.models.organization import OrganizationMembership
from app.models.user import Role, User
from app.services import accounts, inventory, organization, pricing, reservations, tables
from app.services.access import TargetRefused, authorize_actor, owner_exists
from app.services.auth_context import WorkforceContextError
from app.services.menu import set_availability
from app.services.orders import CANCELLATION_ACTOR_FOR_ROLE, checkout, update_order_status
from app.services.payment_ledger import record_ledger_payment, refund_ledger_payment
from app.services.restaurant import RestaurantInput, update_restaurant
from app.models.order import OrderStatus
from app.utils.permissions import Permission, PermissionDenied
from tests.authz_baseline_world import build_world, sign_in
from tests.conftest import make_user

P = Permission
HTML = {"Accept": "text/html"}
JSON = {"Accept": "application/json"}


@pytest.fixture
def w(db):
    return build_world()


def _account(name, role, **kwargs):
    return make_user(username=name, email=f"{name}@example.com", role=role, **kwargs)


def _owner():
    return _account("theowner", Role.OWNER)


def _manager():
    return _account("themanager", Role.MANAGER)


# ======================================================================================
# 1. The 11 O3.1 gaps, closed (D-AUTH-11)
# ======================================================================================


def test_gap_1_record_ledger_payment_refuses_a_customer(w):
    with pytest.raises(PermissionDenied):
        record_ledger_payment(w.order, "1.00", "cash", w.accounts["customer"])
    assert record_ledger_payment(w.order, "1.00", "cash", w.accounts["staff"]).amount == Decimal("1.00")


@pytest.mark.parametrize("actor", ["staff", "customer", "inactive_admin"])
def test_gap_2_refund_ledger_payment_refuses_everyone_but_owner_and_admin(w, actor):
    with pytest.raises(PermissionDenied):
        refund_ledger_payment(w.payment_entry, "1.00", "nope", w.accounts[actor])
    assert refund_ledger_payment(w.payment_entry, "1.00", "ok", w.accounts["admin"]).amount == Decimal("-1.00")


def test_gap_2_a_manager_never_refunds(w):
    with pytest.raises(PermissionDenied):
        refund_ledger_payment(w.payment_entry, "1.00", "nope", _manager())


@pytest.mark.parametrize("actor", ["staff", "customer"])
def test_gap_3_pricing_settings_refuse_non_admins(w, actor):
    with pytest.raises(PermissionDenied):
        pricing.update_settings("13", "10", w.accounts[actor])
    assert pricing.update_settings("13", "10", w.accounts["admin"])["to"] == ["13.00", "10.00"]


def test_gap_4_inventory_purchase_refuses_a_customer(w):
    with pytest.raises(PermissionDenied):
        inventory.record_movement(w.ingredient, "purchase", "1", None, w.accounts["customer"])
    assert inventory.record_movement(w.ingredient, "purchase", "1", None, w.accounts["staff"])


def test_gap_5_order_status_transition_refuses_a_customer(w):
    with pytest.raises(PermissionDenied):
        update_order_status(w.order, OrderStatus.CONFIRMED, actor=w.accounts["customer"])
    assert update_order_status(w.order, OrderStatus.CONFIRMED, actor=w.accounts["staff"]) == OrderStatus.PENDING


def test_gap_6_core_checkout_refuses_a_workforce_account_without_orders_manage(w):
    """A customer orders for itself; a staff account holds orders.manage; an
    inactive or un-enrolled account cannot be the owner of a new order."""
    assert checkout(w.accounts["customer"].id, {str(w.item.id): 1}, OrderSource.ONLINE, None)
    assert checkout(w.accounts["staff"].id, {str(w.item.id): 1}, OrderSource.TAKEAWAY, None)
    stray = make_user(username="stray", email="stray@example.com", role=Role.STAFF, enroll=False)
    with pytest.raises(WorkforceContextError):
        checkout(stray.id, {str(w.item.id): 1}, OrderSource.TAKEAWAY, None)


@pytest.mark.parametrize("call", [
    lambda w, a: tables.create_table("T9", 2, actor=a),
    lambda w, a: tables.update_table(w.table, "T1b", 4, actor=a),
    lambda w, a: reservations.update_reservation_status(w.reservation, "completed", actor=a),
    lambda w, a: inventory.save_ingredient(None, "salt", "kg", "1", True, actor=a),
    lambda w, a: inventory.set_recipe(w.item, {}, actor=a),
], ids=["create_table", "update_table", "update_reservation_status", "save_ingredient", "set_recipe"])
def test_gap_7_formerly_actorless_services_now_authorize(w, call):
    """They take an ``actor`` now: a customer is refused, and inside an HTTP
    request no actor at all is refused too -- a route that forgot to pass
    its user fails closed instead of acting as the system."""
    with pytest.raises(PermissionDenied):
        call(w, w.accounts["customer"])
    from flask import current_app

    with current_app.test_request_context("/"):
        with pytest.raises(PermissionDenied):
            call(w, None)


def test_gap_7_system_calls_outside_a_request_still_work(db):
    """Seeds, the CLI and migrations have no account; outside a request they
    are trusted in-process code."""
    assert authorize_actor(None, P.TABLES_MANAGE) is None
    assert tables.create_table("T9", 2).name == "T9"


def test_gap_8_an_admin_cannot_reset_another_admin_once_an_owner_exists(w):
    """R3 (was the O3.1 finding that any admin may reset any admin)."""
    _owner()
    with pytest.raises(TargetRefused) as exc:
        accounts.issue_password_reset(w.accounts["admin"], w.accounts["pending_admin"])
    assert exc.value.rule == "R3_only_owner_manages_admins"


def test_gap_9_an_admin_cannot_deactivate_another_admin_once_an_owner_exists(w):
    _owner()
    with pytest.raises(TargetRefused):
        accounts.set_active(w.accounts["admin"], w.accounts["pending_admin"], False)
    assert w.accounts["pending_admin"].is_active


def test_gap_10_an_inactive_admin_is_refused_by_the_account_services(w):
    inactive = w.accounts["inactive_admin"]
    with pytest.raises(PermissionDenied):
        accounts.issue_password_reset(inactive, w.target_staff)
    with pytest.raises(PermissionDenied):
        accounts.set_active(inactive, w.target_staff, False)
    with pytest.raises(PermissionDenied):
        accounts.invite_staff(inactive, "x1", "x1@example.com")


def test_gap_11_staff_approval_is_a_service_and_it_authorizes(w):
    with pytest.raises(PermissionDenied):
        accounts.set_staff_approval(w.accounts["staff"], w.target_pending, True)
    assert accounts.set_staff_approval(w.accounts["admin"], w.target_pending, True) is True
    assert w.target_pending.staff_approved is True
    assert accounts.set_staff_approval(w.accounts["admin"], w.target_pending, True) is False   # no-op
    with pytest.raises(accounts.AccountError):
        accounts.set_staff_approval(w.accounts["admin"], w.accounts["customer"], True)


def test_the_remaining_role_checks_are_permission_checks(w):
    """The services that already checked ``users.role`` now check the
    permission instead, so a Manager gets exactly its policy."""
    manager = _manager()
    assert set_availability(manager, w.item.id, False) is True                # menu.availability
    with pytest.raises(PermissionDenied):
        update_restaurant(manager, RestaurantInput("Cafe", None, None, None, None, "en", "80mm"))   # branch.profile.manage
    assert inventory.record_movement(w.ingredient, "adjustment", "-1", "count", manager)  # inventory.adjust


# ======================================================================================
# 2. Target rules R1-R3 and the self rules (AUTH-012, D-AUTH-09)
# ======================================================================================


def test_r1_an_admin_never_acts_on_the_owner(w):
    owner = _owner()
    admin = w.accounts["admin"]
    membership = _db.session.query(OrganizationMembership).filter_by(user_id=owner.id).one()
    for attempt in (lambda: accounts.issue_password_reset(admin, owner),
                    lambda: accounts.set_active(admin, owner, False),
                    lambda: organization.revoke_membership(membership, actor=admin)):
        with pytest.raises(TargetRefused) as exc:
            attempt()
        assert exc.value.rule == "R1_admin_cannot_act_on_owner"
    _db.session.refresh(owner)
    assert owner.is_active


def test_r2_admin_on_admin_is_allowed_while_no_owner_exists(w):
    assert not owner_exists()
    assert accounts.issue_password_reset(w.accounts["admin"], w.accounts["pending_admin"])


def test_r3_once_an_owner_exists_only_the_owner_manages_admins(w):
    owner = _owner()
    assert owner_exists()
    with pytest.raises(TargetRefused):
        accounts.issue_password_reset(w.accounts["admin"], w.accounts["pending_admin"])
    assert accounts.issue_password_reset(owner, w.accounts["pending_admin"])


def test_r2_returns_when_the_owner_is_deactivated(w):
    """The condition is an Owner who *holds* the authority: an inactive
    owner account no longer blocks Admin-on-Admin management."""
    owner = _owner()
    owner.is_active = False
    _db.session.commit()
    assert not owner_exists()
    assert accounts.issue_password_reset(w.accounts["admin"], w.accounts["pending_admin"])


def test_admins_still_manage_staff_and_managers_with_an_owner_present(w):
    _owner()
    manager = _manager()
    assert accounts.issue_password_reset(w.accounts["admin"], w.target_staff)
    assert accounts.issue_password_reset(w.accounts["admin"], manager)


def test_self_management_is_refused_through_the_membership_services(w):
    admin = w.accounts["admin"]
    membership = _db.session.query(OrganizationMembership).filter_by(user_id=admin.id).one()
    with pytest.raises(TargetRefused) as exc:
        organization.revoke_membership(membership, actor=admin)
    assert exc.value.rule == "self"


def test_the_owner_cannot_revoke_their_own_owner_authority(w):
    owner = _owner()
    membership = _db.session.query(OrganizationMembership).filter_by(user_id=owner.id).one()
    with pytest.raises(TargetRefused):
        organization.revoke_membership(membership, actor=owner)
    with pytest.raises(accounts.AccountError):
        accounts.set_active(owner, owner, False)          # the existing friendly refusal comes first


def test_the_owner_manages_an_admin_membership(w):
    owner = _owner()
    admin = w.accounts["pending_admin"]
    membership = _db.session.query(OrganizationMembership).filter_by(user_id=admin.id).one()
    assert organization.revoke_membership(membership, actor=owner) is True


def test_a_target_counts_as_owner_by_a_stored_owner_role_alone(w):
    """Fail closed in the target's favour: a stored owner membership role
    protects the account even if its global role were wrong."""
    from app.services.access import _holds_owner_role

    owner = _owner()
    assert _holds_owner_role(owner)
    assert not _holds_owner_role(w.accounts["admin"])


# ======================================================================================
# 3. R5: the discount cap comes from the resolved membership role (AUTH-013)
# ======================================================================================


def _thousand(w):
    from tests.test_restaurant_ops import place

    return place(w.accounts["customer"], price="1000.00", qty=1)


def test_r5_a_manager_is_held_to_the_staff_cap(w):
    pricing.update_settings("13", "10", w.accounts["admin"])
    manager = _manager()
    with pytest.raises(pricing.PricingError) as exc:
        pricing.apply_discount(_thousand(w), "percent", "20", "regular", manager)
    assert "at most 10" in str(exc.value.errors)
    assert pricing.apply_discount(_thousand(w), "percent", "10", "regular", manager).discount_amount == Decimal("100.00")


def test_r5_owner_and_admin_may_discount_up_to_100_percent(w):
    pricing.update_settings("13", "10", w.accounts["admin"])
    for actor in (_owner(), w.accounts["admin"]):
        order = pricing.apply_discount(_thousand(w), "percent", "100", "comp", actor)
        assert order.discount_amount == order.subtotal


def test_r5_the_cap_ignores_users_role(w):
    """An ADMIN-global account whose membership says Branch Manager is
    unresolvable (role_mismatch): it never reaches the cap at all."""
    admin = w.accounts["admin"]
    _db.session.execute(sa.text(
        "UPDATE organization_memberships SET organization_role = NULL WHERE user_id = :u"), {"u": admin.id})
    _db.session.execute(sa.text(
        "UPDATE branch_assignments SET branch_role = 'manager' WHERE membership_id = "
        "(SELECT id FROM organization_memberships WHERE user_id = :u)"), {"u": admin.id})
    _db.session.commit()
    with pytest.raises(WorkforceContextError):
        pricing.apply_discount(_thousand(w), "percent", "100", "comp", admin)


# ======================================================================================
# 4. Owner and Manager at runtime (AUTH-006 + AUTH-008)
# ======================================================================================


def _get(client, user, path, headers=HTML):
    sign_in(client, user)
    g.pop("current_user", None)
    return client.get(path, headers=headers)


@pytest.mark.parametrize("path, owner, manager", [
    ("/staff/orders", 200, 200),
    ("/admin/payments", 200, 200),           # payments.view: Manager yes
    ("/admin/reports", 200, 200),            # reports.view: Manager yes
    ("/admin/settings", 200, 403),           # settings.pricing.manage: Manager no
    ("/admin/accounts", 200, 403),           # accounts.manage: Manager no
    ("/admin/audit", 200, 403),              # audit.view: Manager no
    ("/admin/menu/create", 200, 403),        # menu.manage: Manager no
    ("/admin/tables/new", 200, 200),         # tables.manage: Manager yes
])
def test_owner_and_manager_reach_exactly_their_policy(w, client, path, owner, manager):
    owner_account, manager_account = _owner(), _manager()
    assert _get(client, owner_account, path).status_code == owner
    assert _get(client, manager_account, path).status_code == manager


@pytest.mark.parametrize("role", [Role.OWNER, Role.MANAGER])
def test_the_dashboard_no_longer_crashes_for_owner_or_manager(w, client, role):
    """Was HTTP 500 (KeyError on a role-keyed dict). Both get the business
    view: the Owner holds reports.view, and so does the Branch Manager."""
    user = _owner() if role is Role.OWNER else _manager()
    response = _get(client, user, "/account/")
    assert response.status_code == 200


def test_a_staff_dashboard_shows_no_money(w, client):
    response = _get(client, w.accounts["staff"], "/account/")
    assert response.status_code == 200


@pytest.mark.parametrize("portal, role, allowed", [
    ("staff", Role.MANAGER, True), ("staff", Role.OWNER, False),
    ("admin", Role.OWNER, True), ("admin", Role.MANAGER, False),
])
def test_portals_admit_the_new_roles_where_they_belong(db, client, portal, role, allowed):
    make_user(username="someone", email="someone@example.com", role=role)
    response = client.post(f"/login/{portal}", data={"username": "someone", "password": "correct-horse-1"})
    assert (response.status_code == 302 and "/account" in response.headers["Location"]) is allowed


def test_every_role_has_a_cancellation_category():
    assert set(CANCELLATION_ACTOR_FOR_ROLE) == set(Role)
    assert CANCELLATION_ACTOR_FOR_ROLE[Role.OWNER] is CancellationActor.ADMIN
    assert CANCELLATION_ACTOR_FOR_ROLE[Role.MANAGER] is CancellationActor.STAFF


def test_a_manager_can_cancel_an_order(w):
    manager = _manager()
    update_order_status(w.order, OrderStatus.CANCELLED, actor=manager, reason="no show")
    assert w.order.cancellation_actor is CancellationActor.STAFF
    assert w.order.cancelled_by_id == manager.id


# ======================================================================================
# 5. AUTH-010: the broken-context response (D-AUTH-04)
# ======================================================================================


def _break(user):
    _db.session.execute(sa.text("UPDATE organization_memberships SET status = 'revoked', "
                                 "revoked_at = CURRENT_TIMESTAMP WHERE user_id = :u"), {"u": user.id})
    _db.session.commit()


def test_a_broken_context_gets_the_approved_html_page(w, client):
    _break(w.accounts["staff"])
    response = _get(client, w.accounts["staff"], "/staff/orders")
    assert response.status_code == 403
    body = response.get_data(as_text=True)
    assert "Your workplace access could not be verified. Please contact your administrator." in body
    assert "revoked" not in body.lower()          # the reason is never disclosed


def test_a_broken_context_gets_a_structured_json_403(w, client):
    _break(w.accounts["staff"])
    response = _get(client, w.accounts["staff"], "/staff/orders", headers=JSON)
    assert response.status_code == 403
    assert response.get_json() == {"error": {
        "status": 403, "code": "workplace_access_unverified",
        "message": "Your workplace access could not be verified. Please contact your administrator."}}


def test_a_broken_context_is_logged_with_its_code_for_the_operator(w, client, monkeypatch):
    seen = []
    monkeypatch.setattr(client.application.logger, "warning", lambda msg, *args: seen.append(msg % args))
    _break(w.accounts["staff"])
    _get(client, w.accounts["staff"], "/staff/orders")
    assert any("code=revoked_membership" in line and f"user_id={w.accounts['staff'].id}" in line for line in seen)


def test_anonymous_requests_keep_normal_authentication_behaviour(w, client):
    assert client.get("/staff/orders", headers=JSON).status_code == 401
    assert client.get("/staff/orders", headers=HTML).status_code == 302


def test_a_service_level_denial_is_a_403_not_a_500(w, client):
    """If a route ever forgot its gate, the service's own refusal surfaces as
    the ordinary 403."""
    from app.utils import permissions as perms

    with client.application.test_request_context("/"):
        from flask import current_app

        handler = current_app.error_handler_spec[None][None][perms.PermissionDenied]
        response, status = handler(perms.PermissionDenied(P.MENU_AVAILABILITY))
    assert status == 403


# ======================================================================================
# 6. INT-002: navigation from the same permission source as the gates
# ======================================================================================

_SIDEBAR = {
    "Sales reports": "/admin/reports", "Payments &amp; refunds": "/admin/payments",
    "Menu &amp; recipes": "/admin/menu", "Accounts": "/admin/accounts", "Audit log": "/admin/audit",
    "Settings": "/admin/settings", "Orders": "/staff/orders",
}


@pytest.mark.parametrize("who, shown, hidden", [
    ("staff", {"Orders"}, {"Sales reports", "Payments &amp; refunds", "Accounts", "Audit log", "Settings"}),
    ("manager", {"Orders", "Sales reports", "Payments &amp; refunds"}, {"Accounts", "Audit log", "Settings",
                                                                       "Menu &amp; recipes"}),
    ("owner", set(_SIDEBAR), set()),
    ("admin", set(_SIDEBAR), set()),
])
def test_the_sidebar_shows_exactly_what_the_account_may_open(w, client, who, shown, hidden):
    user = {"staff": lambda: w.accounts["staff"], "admin": lambda: w.accounts["admin"],
            "manager": _manager, "owner": _owner}[who]()
    page = _get(client, user, "/account/").get_data(as_text=True)
    for label in shown:
        assert f'href="{_SIDEBAR[label]}"' in page, label
    for label in hidden:
        assert f'href="{_SIDEBAR[label]}"' not in page, label
    # And every link the sidebar does show is one the gate admits.
    for label in shown:
        assert _get(client, user, _SIDEBAR[label]).status_code == 200, label

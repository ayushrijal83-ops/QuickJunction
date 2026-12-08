"""O3.1: the CURRENT authorization behaviour below the routes, pinned --
sign-in by account class, customer object ownership, and the sensitive
service functions called directly.

Records behaviour, it does not prescribe it. Several services have no
authorization check of their own and rely entirely on the route in front of
them; those are pinned by tests named ``test_gap_*`` that assert the call
*succeeds* for an actor the route would refuse. They are baseline findings
for later O3 milestones: when a milestone adds the missing check, the
matching ``test_gap_*`` test must be changed on purpose, never deleted
silently.

Every refusal is asserted by its message (``refused``), so a refusal for the
intended reason -- e.g. the role check -- can never be confused with an
unrelated validation failure.

**DC1 closed every finding (D-AUTH-11: close all 11, accept none).** Each
``test_gap_*`` below was changed on purpose into a ``test_closed_*`` refusal
test, with the gap it replaces named in its docstring. Service refusals of an
actor are now authorization refusals -- ``PermissionDenied`` (``denied``),
raised by ``app.services.access`` from the actor's resolved membership --
rather than each service's own role message, so a refusal for lack of
authority still cannot be confused with a business-rule refusal
(``refused``). Target-rule refusals (R1-R3, D-AUTH-09) are ``TargetRefused``,
a ``PermissionDenied`` naming its rule. tests/test_service_authorization.py
re-proves each closure from the attacker's side, Owner and Manager included.
"""

from __future__ import annotations

import inspect
from contextlib import contextmanager
from decimal import Decimal

import pytest
from flask import g

from app.extensions import db as _db
from app.models.ingredient import Ingredient
from app.models.order import Order, OrderStatus
from app.models.organization import OrganizationMembership
from app.models.reservation import Reservation, ReservationStatus
from app.models.user import Role, User
from app.services import inventory, orders, organization, payment_ledger, pricing, reservations, tables
from app.services.access import TargetRefused
from app.services.accounts import invite_staff, issue_password_reset, set_active, set_staff_approval
from app.services.errors import ValidationError
from app.services.menu import set_availability
from app.services.orders import checkout, place_staff_order, update_order_status
from app.services.restaurant import RestaurantInput, update_restaurant
from app.utils.permissions import Permission, PermissionDenied
from tests.authz_baseline_world import PASSWORD, build_world, sign_in
from tests.conftest import make_user

HTML = {"Accept": "text/html"}


@pytest.fixture
def w(db):
    return build_world()


def _reload(model, row_id):
    _db.session.expire_all()
    return _db.session.get(model, row_id)


@contextmanager
def refused(message: str):
    """A ValidationError whose messages contain ``message``."""
    with pytest.raises(ValidationError) as exc:
        yield
    assert message in str(exc.value.errors), exc.value.errors


@contextmanager
def denied(permission: Permission, rule: str | None = None):
    """An authorization refusal (DC1) for exactly ``permission`` -- and, for
    a target rule, exactly ``rule``."""
    with pytest.raises(PermissionDenied) as exc:
        yield
    assert exc.value.permission is permission, exc.value.permission
    if rule is not None:
        assert isinstance(exc.value, TargetRefused) and exc.value.rule == rule


# ======================================================================================
# Sign-in by account class (the login form, not a forged session)
# ======================================================================================


@pytest.mark.parametrize("account, portal, outcome", [
    ("customer", "", "signed_in"),
    ("staff", "/staff", "signed_in"),
    ("admin", "/admin", "signed_in"),
    ("pending_admin", "/admin", "signed_in"),         # staff_approved means nothing for ADMIN
    ("inactive_staff", "/staff", "Invalid username or password."),
    ("inactive_admin", "/admin", "Invalid username or password."),
    ("pending_staff", "/staff", "waiting for administrator approval"),
    ("staff", "/admin", "does not have admin access"),
    ("admin", "/staff", "does not have staff access"),
    ("customer", "/staff", "does not have staff access"),
])
def test_sign_in_by_account_class(app, w, account, portal, outcome):
    """With the correct password: inactive accounts get the same generic
    failure as a wrong password; pending staff are told to wait; a role that
    does not match the portal is refused. None of these creates a session."""
    client = app.test_client()
    resp = client.post(f"/login{portal}", data={"username": account, "password": PASSWORD}, headers=HTML)
    with client.session_transaction() as session:
        signed_in_as = session.get("user_id")
    if outcome == "signed_in":
        assert resp.status_code == 302 and resp.headers["Location"].endswith("/account/")
        assert signed_in_as == w.accounts[account].id
    else:
        assert resp.status_code == 200 and outcome in resp.get_data(as_text=True)
        assert signed_in_as is None


def test_a_session_dies_when_its_account_is_deactivated(app, w):
    """Deactivation bumps session_version: the existing session stops
    authenticating on its next request."""
    client = app.test_client()
    sign_in(client, w.accounts["staff"])
    assert client.get("/staff/orders", headers=HTML).status_code == 200
    g.pop("current_user", None)
    set_active(w.accounts["admin"], w.accounts["staff"], False)
    g.pop("current_user", None)
    assert client.get("/staff/orders", headers=HTML).status_code == 302


def test_a_session_dies_when_staff_approval_is_revoked(app, w):
    """No session_version bump here: get_current_user re-reads
    staff_approved on every request."""
    client = app.test_client()
    sign_in(client, w.accounts["staff"])
    assert client.get("/staff/orders", headers=HTML).status_code == 200
    w.accounts["staff"].staff_approved = False
    _db.session.commit()
    g.pop("current_user", None)
    assert client.get("/staff/orders", headers=HTML).status_code == 302


# ======================================================================================
# Customer object ownership (two customers, real persisted objects)
# ======================================================================================


def _as(app, user):
    client = app.test_client()
    sign_in(client, user)
    return client


def test_customers_see_only_their_own_orders(app, w):
    a = _as(app, w.accounts["customer"])
    assert a.get(f"/orders/{w.order.id}", headers=HTML).status_code == 200
    assert a.get(f"/orders/{w.order_b.id}", headers=HTML).status_code == 404  # same as a missing id
    assert a.get("/orders/999999", headers=HTML).status_code == 404
    page = a.get("/orders", headers=HTML).get_data(as_text=True)
    assert f"/orders/{w.order.id}" in page and f"/orders/{w.order_b.id}" not in page


def test_customers_cannot_cancel_another_customers_order(app, w):
    a = _as(app, w.accounts["customer"])
    assert a.post(f"/orders/{w.order_b.id}/cancel", data={"reason": "x"}, headers=HTML).status_code == 404
    assert _reload(Order, w.order_b.id).status == OrderStatus.PENDING
    assert a.post(f"/orders/{w.order.id}/cancel", data={"reason": "x"}, headers=HTML).status_code == 302
    assert _reload(Order, w.order.id).status == OrderStatus.CANCELLED


def test_customer_cancellation_is_also_ownership_scoped_in_the_service(w):
    """cancel_order_as_customer re-checks ownership inside its UPDATE, not
    only through the route's lookup."""
    with pytest.raises(ValidationError):
        orders.cancel_order_as_customer(w.order_b, w.accounts["customer"])
    assert _reload(Order, w.order_b.id).status == OrderStatus.PENDING


def test_customers_see_only_their_own_reservations(app, w):
    a = _as(app, w.accounts["customer"])
    assert a.get(f"/reservations/{w.reservation.id}", headers=HTML).status_code == 200
    assert a.get(f"/reservations/{w.reservation_b.id}", headers=HTML).status_code == 404
    page = a.get("/reservations", headers=HTML).get_data(as_text=True)
    assert f"/reservations/{w.reservation.id}" in page and f"/reservations/{w.reservation_b.id}" not in page


def test_customers_cannot_cancel_another_customers_reservation(app, w):
    a = _as(app, w.accounts["customer"])
    assert a.post(f"/reservations/{w.reservation_b.id}/cancel", headers=HTML).status_code == 404
    assert _reload(Reservation, w.reservation_b.id).status == ReservationStatus.CONFIRMED


@pytest.mark.parametrize("worker", ["staff", "admin"])
def test_workforce_roles_do_not_replace_customer_ownership(app, w, worker):
    """Staff and admins reach customer orders through /staff/orders, never
    through the customer routes: there the ownership filter still applies."""
    c = _as(app, w.accounts[worker])
    assert c.get(f"/orders/{w.order.id}", headers=HTML).status_code == 404
    assert c.post(f"/orders/{w.order.id}/cancel", data={"reason": "x"}, headers=HTML).status_code == 404
    assert _reload(Order, w.order.id).status == OrderStatus.PENDING
    assert c.get(f"/reservations/{w.reservation.id}", headers=HTML).status_code == 403  # customer_required


# ======================================================================================
# Payments, refunds, discounts, pricing
# ======================================================================================


def test_closed_record_ledger_payment_authorizes_its_actor(w):
    """Was ``test_gap_record_ledger_payment_has_no_actor_check``: the service
    recorded a payment for ANY actor (a customer); only the route stopped it.
    Now the service requires ``payments.record`` itself."""
    with denied(Permission.PAYMENTS_RECORD):
        payment_ledger.record_ledger_payment(w.order, str(w.order.total), "cash", w.accounts["customer"])
    entry = payment_ledger.record_ledger_payment(w.order, str(w.order.total), "cash", w.accounts["staff"])
    assert entry.recorded_by_id == w.accounts["staff"].id


@pytest.mark.parametrize("actor", ["staff", "customer"])
def test_closed_refund_ledger_payment_authorizes_its_actor(w, actor):
    """Was ``test_gap_refund_ledger_payment_has_no_actor_check``: refunds were
    Admin-only at the route, but the service accepted any actor. Now it
    requires ``refunds.create`` (Owner, Admin)."""
    with denied(Permission.REFUNDS_CREATE):
        payment_ledger.refund_ledger_payment(w.payment_entry, "1.00", "baseline", w.accounts[actor])
    refund = payment_ledger.refund_ledger_payment(w.payment_entry, "1.00", "baseline", w.accounts["admin"])
    assert refund.amount == Decimal("-1.00")


def test_discount_service_checks_the_permission_and_the_cap(w):
    """The role check became the ``discounts.apply`` permission; the cap now
    comes from the resolved membership role (AUTH-013): Branch Staff to the
    staff cap, Organization Admin to 100 %."""
    staff, admin, customer = w.accounts["staff"], w.accounts["admin"], w.accounts["customer"]
    with denied(Permission.DISCOUNTS_APPLY):
        pricing.apply_discount(w.order, "percent", "5", "x", customer)
    with refused("Your role may discount at most 20.00 % of the subtotal."):    # the staff cap
        pricing.apply_discount(w.order, "percent", "50", "x", staff)
    assert pricing.apply_discount(w.order, "percent", "20", "x", staff).discount_amount > 0
    assert pricing.apply_discount(w.order, "percent", "100", "x", admin).total == Decimal("0.00")


@pytest.mark.parametrize("actor", ["staff", "customer"])
def test_closed_update_pricing_settings_authorizes_its_actor(w, actor):
    """Was ``test_gap_update_pricing_settings_has_no_actor_check``: the tax
    rate and staff cap were Admin-only at the route only. Now the service
    requires ``settings.pricing.manage`` and nothing changes on refusal."""
    before = pricing.current_settings()
    with denied(Permission.SETTINGS_PRICING_MANAGE):
        pricing.update_settings("5", "30", w.accounts[actor])
    assert pricing.current_settings() == before
    pricing.update_settings("5", "30", w.accounts["admin"])
    assert pricing.current_settings() == (Decimal("5.00"), Decimal("30.00"))


def test_restaurant_profile_service_requires_the_permission(w):
    data = RestaurantInput("Cafe", None, None, None, None, "en", "80mm")
    with denied(Permission.BRANCH_PROFILE_MANAGE):
        update_restaurant(w.accounts["staff"], data)
    assert update_restaurant(w.accounts["admin"], data)


# ======================================================================================
# Inventory, menu, orders, tables, reservations
# ======================================================================================


def test_inventory_adjustment_needs_inventory_adjust_in_the_service(w):
    """An adjustment's quantity is a signed change, not an absolute count.
    Since DC1 the check is ``inventory.adjust`` (Owner, Admin, and by the
    approved policy Branch Manager), not ``users.role == ADMIN``."""
    with denied(Permission.INVENTORY_ADJUST):
        inventory.record_movement(w.ingredient, "adjustment", "100", "count", w.accounts["staff"])
    inventory.record_movement(w.ingredient, "adjustment", "100", "count", w.accounts["admin"])
    assert _reload(Ingredient, w.ingredient.id).current_quantity == Decimal("150")   # 50 + 100


def test_closed_inventory_purchase_authorizes_its_actor(w):
    """Was ``test_gap_inventory_purchase_has_no_actor_role_check``: only the
    adjustment type was checked, so a customer could record a purchase. Now
    every manual movement needs ``inventory.record``."""
    with denied(Permission.INVENTORY_RECORD):
        inventory.record_movement(w.ingredient, "purchase", "5", None, w.accounts["customer"])
    assert _reload(Ingredient, w.ingredient.id).current_quantity == Decimal("50")
    inventory.record_movement(w.ingredient, "purchase", "5", None, w.accounts["staff"])
    assert _reload(Ingredient, w.ingredient.id).current_quantity == Decimal("55")


def test_menu_availability_service_requires_the_permission(w):
    with denied(Permission.MENU_AVAILABILITY):
        set_availability(w.accounts["customer"], w.item.id, False)
    assert set_availability(w.accounts["staff"], w.item.id, False)


def test_closed_order_status_transition_authorizes_its_actor(w):
    """Was ``test_gap_order_status_transition_has_no_actor_role_check``: a
    customer actor could confirm an order. Now ``orders.manage`` is required
    and the order is untouched on refusal."""
    with denied(Permission.ORDERS_MANAGE):
        update_order_status(w.order, OrderStatus.CONFIRMED, actor=w.accounts["customer"])
    assert _reload(Order, w.order.id).status == OrderStatus.PENDING
    update_order_status(w.order, OrderStatus.CONFIRMED, actor=w.accounts["staff"])
    assert _reload(Order, w.order.id).status == OrderStatus.CONFIRMED


def test_order_entry_wrappers_check_the_actor(w):
    """Staff entry needs ``orders.manage`` (was a role check); customer
    checkout still admits customer accounts only."""
    cart = {str(w.item.id): 1}
    with denied(Permission.ORDERS_MANAGE):
        place_staff_order(w.accounts["customer"], cart, "takeaway", None)
    with refused("Only customer accounts can place orders here."):
        orders.checkout_as_customer(w.accounts["staff"], cart, "online", None)


def test_closed_core_checkout_authorizes_the_order_owner(w):
    """Was ``test_gap_core_checkout_has_no_role_check``: checkout() took a
    user id and checked nothing. Now a customer orders for itself, any other
    account needs ``orders.manage``, and an inactive account cannot own a new
    order at all."""
    assert checkout(w.accounts["staff"].id, {str(w.item.id): 1}, "online", None).user_id == w.accounts["staff"].id
    with refused("This account cannot place orders."):
        checkout(w.accounts["inactive_staff"].id, {str(w.item.id): 1}, "online", None)


@pytest.mark.parametrize("call", [
    lambda w, actor: tables.create_table("T9", 2, actor=actor),
    lambda w, actor: tables.update_table(w.table, "T1b", 4, actor=actor),
    lambda w, actor: reservations.update_reservation_status(w.reservation, "completed", actor=actor),
    lambda w, actor: inventory.save_ingredient(None, "salt", "kg", "1", True, actor=actor),
    lambda w, actor: inventory.set_recipe(w.item, {}, actor=actor),
], ids=["create_table", "update_table", "update_reservation_status", "save_ingredient", "set_recipe"])
def test_closed_services_that_had_no_actor_parameter(app, w, call):
    """Was ``test_gap_services_without_an_actor_parameter``: these took no
    actor at all, so they could not authorize. Each now takes ``actor`` and
    refuses an unauthorized one; and inside an HTTP request a missing actor
    is refused too, so a route that forgets to pass its user fails closed.
    (Outside a request ``actor=None`` is trusted system code: the CLI, the
    demo seed, migrations.)"""
    with pytest.raises(PermissionDenied):
        call(w, w.accounts["customer"])
    with app.test_request_context("/"):
        with pytest.raises(PermissionDenied):
            call(w, None)
    call(w, w.accounts["admin"])                     # an authorized actor proceeds


# ======================================================================================
# Account lifecycle
# ======================================================================================


def test_only_holders_of_members_manage_can_invite_staff(w):
    with denied(Permission.ORGANIZATION_MEMBERS_MANAGE):
        invite_staff(w.accounts["staff"], "newcook1", "newcook1@example.com")
    user, code = invite_staff(w.accounts["admin"], "newcook2", "newcook2@example.com")
    assert user.role == Role.STAFF and code


def test_password_reset_issuance_rules(w):
    admin, staff = w.accounts["admin"], w.accounts["staff"]
    with denied(Permission.ACCOUNTS_MANAGE):
        issue_password_reset(staff, w.target_staff)
    with refused("Use Change password for your own account."):
        issue_password_reset(admin, admin)
    with refused("is deactivated. Activate the account first."):
        issue_password_reset(admin, w.target_inactive)
    assert issue_password_reset(admin, w.target_staff)


def test_r2_an_admin_may_reset_another_admin_while_no_owner_exists(w):
    """Was ``test_gap_admin_can_issue_a_reset_code_for_another_admin`` (O3
    Task 1). The approved policy keeps exactly this while no Owner exists
    (R2); once one does, only the Owner may (R3, below)."""
    assert issue_password_reset(w.accounts["admin"], w.accounts["pending_admin"])


def test_r3_once_an_owner_exists_an_admin_may_not_reset_another_admin(w):
    owner = make_user(username="theowner", email="theowner@example.com", role=Role.OWNER)
    with denied(Permission.ACCOUNTS_MANAGE, "R3_only_owner_manages_admins"):
        issue_password_reset(w.accounts["admin"], w.accounts["pending_admin"])
    assert issue_password_reset(owner, w.accounts["pending_admin"])


def test_activation_rules(w):
    admin, staff = w.accounts["admin"], w.accounts["staff"]
    with denied(Permission.ACCOUNTS_MANAGE):
        set_active(staff, w.target_staff, False)
    with refused("You cannot deactivate your own account."):
        set_active(admin, admin, False)
    assert set_active(admin, w.target_staff, False) is True
    assert set_active(admin, w.target_staff, False) is False           # repeat: no-op


def test_r2_an_admin_may_deactivate_another_admin_while_one_remains_and_no_owner_exists(w):
    """Was ``test_gap_admin_can_deactivate_another_admin_while_one_remains``
    (O3 Task 1): approved as R2 while no Owner exists, still limited by
    'one other active admin must remain'."""
    assert set_active(w.accounts["admin"], w.accounts["pending_admin"], False) is True
    assert _reload(User, w.accounts["pending_admin"].id).is_active is False


def test_the_last_active_admin_cannot_be_deactivated(w):
    """Since DC1 an inactive admin cannot act at all (it holds no
    permission), so the last-active-admin guard is proved with the only
    actor that could still try: an Owner removing the last Admin is allowed
    by R3, and the guard is what stops it."""
    admin, peer = w.accounts["admin"], w.accounts["pending_admin"]
    assert set_active(admin, peer, False) is True        # `admin` is now the only active admin
    with denied(Permission.ACCOUNTS_MANAGE):
        set_active(w.accounts["inactive_admin"], admin, False)
    owner = make_user(username="theowner", email="theowner@example.com", role=Role.OWNER)
    with refused("At least one other active administrator must remain."):
        set_active(owner, admin, False)
    assert _reload(User, admin.id).is_active is True


def test_closed_account_services_require_an_active_actor(w):
    """Was ``test_gap_account_services_check_the_actor_role_but_not_that_it_is_active``:
    ``_require_admin`` checked the role only, so an inactive ADMIN was
    accepted by the service. Now an inactive account is ineligible and holds
    no permission."""
    inactive = w.accounts["inactive_admin"]
    with denied(Permission.ACCOUNTS_MANAGE):
        issue_password_reset(inactive, w.target_staff)
    with denied(Permission.ACCOUNTS_MANAGE):
        set_active(inactive, w.target_staff, False)
    assert _reload(User, w.target_staff.id).is_active is True


def test_closed_staff_approval_is_a_service_that_authorizes(w):
    """Was ``test_gap_staff_approval_has_no_service_function``: the route
    wrote ``staff_approved`` itself. Now ``set_staff_approval`` carries the
    check, and the route calls it."""
    from app.routes import admin_staff

    with denied(Permission.ACCOUNTS_MANAGE):
        set_staff_approval(w.accounts["staff"], w.target_pending, True)
    assert set_staff_approval(w.accounts["admin"], w.target_pending, True) is True
    assert "set_staff_approval" in inspect.getsource(admin_staff._set_approval)


# ======================================================================================
# O2 organization membership services
# ======================================================================================


def test_membership_services_require_the_permission_or_the_system(w):
    """Was "an active ADMIN actor or none"; now ``organization.members.manage``
    from the resolved membership, or ``None`` (the system) outside a request."""
    membership = _db.session.query(OrganizationMembership).filter_by(user_id=w.target_staff.id).one()
    for actor in (w.accounts["staff"], w.accounts["customer"], w.accounts["inactive_admin"]):
        with denied(Permission.ORGANIZATION_MEMBERS_MANAGE):
            organization.revoke_membership(membership, actor=actor)
    assert organization.revoke_membership(membership, actor=w.accounts["admin"]) is True
    assert organization.reinstate_membership(membership) is True        # actor None: CLI/system path


def test_membership_revocation_ends_workforce_access(app, w):
    """**Changed on purpose by AUTH-008** (D-AUTH-02, D-AUTH-04).

    Before: O2's boundary, re-pinned for O3 -- a revoked membership left
    sign-in and the role gate exactly as before, because the gate read
    ``users.role``.

    After: authority is the membership. Sign-in itself is unchanged (it is
    session authentication, not workforce authorization), but every
    workforce route answers the D-AUTH-04 403 on the very next request, with
    no fallback to the global role."""
    membership = _db.session.query(OrganizationMembership).filter_by(user_id=w.accounts["staff"].id).one()
    organization.revoke_membership(membership)
    client = app.test_client()
    sign_in(client, w.accounts["staff"])
    response = client.get("/staff/orders", headers=HTML)
    assert response.status_code == 403
    assert "Your workplace access could not be verified" in response.get_data(as_text=True)

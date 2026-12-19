"""O3.2: the permission foundation (app/utils/permissions.py).

Nothing in the application uses these helpers yet; the O3.1 baseline
(tests/test_authz_baseline_*.py) still pins the real routes. These tests pin
the foundation itself and prove its compatibility grants agree with today's
route gates and service checks, so a later milestone can move a check onto a
permission without changing who gets through.

**AUTH-007 (D-AUTH-02) changed what ``permissions_for`` answers from.**
Membership-role grants replaced the global-role compatibility grants; they
are not unioned, and there is no global-role fallback. So a context built by
``auth_context_for_user`` -- membership-blind by contract, which is every
context this module builds with ``ctx()`` -- now holds **nothing**, and a
permission answer needs a resolved context (``resolved()`` below).

``COMPATIBILITY_GRANTS`` is kept as reference evidence for the O3.1 gates,
and the tests that pin it against those gates still do, now by reading the
map directly instead of through a context. The membership-based rule itself
is pinned in tests/test_permission_resolution.py.
"""

from __future__ import annotations

import dataclasses
import itertools
import re
from urllib.parse import parse_qs, urlparse

import pytest
from flask import g

from app.extensions import db as _db
from app.models.organization import OrganizationMembership
from app.models.user import Role
from app.services import inventory, organization, pricing
from app.services.accounts import invite_staff, set_active
from app.services.errors import ValidationError
from app.services.menu import set_availability
from app.services.restaurant import RestaurantInput, update_restaurant
from app.utils.permissions import (
    BRANCH_ROLE_GRANTS,
    COMPATIBILITY_GRANTS,
    ORGANIZATION_ROLE_GRANTS,
    PERMISSION_SCOPES,
    AuthContext,
    BranchRole,
    OrganizationRole,
    Permission,
    PermissionDenied,
    PermissionScope,
    auth_context_for_user,
    current_auth_context,
    has_permission,
    permission_required,
    permissions_for,
    require_permission,
)
from tests.authz_baseline_world import CLASSES, build_world, sign_in
from tests.conftest import make_user
from tests.test_authz_baseline_routes import GATES, ROUTES

P = Permission
HTML = {"Accept": "text/html"}
JSON = {"Accept": "application/json"}

STAFF_GRANTS = {
    P.ORDERS_VIEW, P.ORDERS_MANAGE, P.PAYMENTS_RECORD, P.DISCOUNTS_APPLY, P.TABLES_OPERATE,
    P.RESERVATIONS_MANAGE, P.MENU_VIEW, P.MENU_AVAILABILITY, P.INVENTORY_VIEW, P.INVENTORY_RECORD,
}
ADMIN_ONLY_GRANTS = {
    P.REFUNDS_CREATE, P.PAYMENTS_VIEW, P.SETTINGS_PRICING_MANAGE, P.BRANCH_PROFILE_MANAGE, P.TABLES_MANAGE,
    P.MENU_MANAGE, P.INVENTORY_ADJUST, P.INVENTORY_MANAGE, P.REPORTS_VIEW, P.AUDIT_VIEW,
    P.ACCOUNTS_MANAGE, P.ORGANIZATION_MEMBERS_MANAGE, P.ORGANIZATION_ADMINS_MANAGE, P.BRANCH_MEMBERS_MANAGE,
}
NEVER_GRANTED = {P.ORGANIZATION_VIEW, P.ORGANIZATION_OWNER_MANAGE}


def ctx(role: Role, *, active: bool = True, approved: bool = True, **extra) -> AuthContext:
    """A membership-blind context, exactly what ``auth_context_for_user``
    builds. Since AUTH-007 it holds no permission unless ``extra`` carries a
    membership role."""
    return AuthContext(user_id=7, global_role=role, is_active=active, staff_approved=approved, **extra)


# The membership role each workforce global role resolves to (AUTH-006), so a
# test that needs a real permission answer can build the context the resolver
# would have produced without going to the database.
RESOLVES_TO = {
    Role.OWNER: {"organization_role": OrganizationRole.OWNER},
    Role.ADMIN: {"organization_role": OrganizationRole.ADMIN},
    Role.MANAGER: {"branch_role": BranchRole.MANAGER},
    Role.STAFF: {"branch_role": BranchRole.STAFF},
    Role.CUSTOMER: {},
}


def resolved(role: Role, *, active: bool = True, approved: bool = True, **extra) -> AuthContext:
    """The context the resolver builds for ``role``: its membership role, the
    local organization and branch."""
    return ctx(role, active=active, approved=approved, organization_id=1, branch_id=1,
               **RESOLVES_TO[role], **extra)


# ======================================================================================
# 1. Catalog
# ======================================================================================


def test_catalog_identifiers_are_pinned():
    """The identifiers are stable: renaming, adding or removing one fails
    here until it is done on purpose."""
    assert sorted(p.value for p in Permission) == sorted([
        "organization.view", "organization.owner.manage", "organization.admins.manage",
        "organization.members.manage", "branch.members.manage", "branch.profile.manage",
        "tables.manage", "tables.operate", "orders.view", "orders.manage", "payments.record",
        "payments.view", "refunds.create", "discounts.apply", "settings.pricing.manage", "menu.view",
        "menu.availability", "menu.manage", "inventory.view", "inventory.record", "inventory.adjust",
        "inventory.manage", "reservations.manage", "reports.view", "audit.view", "accounts.manage",
        "ai.use",            # DC8 / AI-004
    ])


def test_catalog_identifiers_are_unique_and_well_formed():
    values = [p.value for p in Permission]
    assert len(values) == len(set(values)) == len(Permission.__members__)  # no aliases
    for value in values:
        assert re.fullmatch(r"[a-z]+(\.[a-z]+)+", value) and len(value) <= 64, value


def test_a_duplicate_identifier_is_refused_at_definition():
    """``enum.unique`` turns a copy-pasted value into an error rather than a
    silent alias of another permission."""
    import enum

    with pytest.raises(ValueError):
        enum.unique(enum.Enum("Broken", {"A": "orders.view", "B": "orders.view"}))
    assert Permission.__members__.keys() == {p.name for p in Permission}


def test_every_permission_has_a_scope():
    assert set(PERMISSION_SCOPES) == set(Permission)
    assert all(isinstance(scope, PermissionScope) for scope in PERMISSION_SCOPES.values())
    # Both one-row local settings tables live in each branch's own database.
    assert PERMISSION_SCOPES[P.SETTINGS_PRICING_MANAGE] is PermissionScope.BRANCH
    assert PERMISSION_SCOPES[P.BRANCH_PROFILE_MANAGE] is PermissionScope.BRANCH


# ======================================================================================
# 2. AuthContext
# ======================================================================================


def test_context_is_immutable_and_hashable():
    context = ctx(Role.STAFF)
    with pytest.raises(dataclasses.FrozenInstanceError):
        context.global_role = Role.ADMIN
    with pytest.raises((AttributeError, TypeError)):  # slots: no new attributes either
        object.__setattr__(context, "permissions", frozenset(Permission))
    assert context == ctx(Role.STAFF) and hash(context) == hash(ctx(Role.STAFF))
    assert dataclasses.replace(context, global_role=Role.ADMIN) is not context


@pytest.mark.parametrize("bad", [
    dict(user_id="7"), dict(user_id=True), dict(global_role="admin"), dict(is_active=1),
    dict(staff_approved="yes"), dict(organization_id="1"), dict(branch_id=False),
    dict(organization_role="owner"), dict(branch_role="manager"),
])
def test_context_refuses_loosely_typed_values(bad):
    fields = dict(user_id=7, global_role=Role.STAFF, is_active=True, staff_approved=True)
    fields.update(bad)
    with pytest.raises(TypeError):
        AuthContext(**fields)


@pytest.mark.parametrize("cls", [c for c in CLASSES if c != "anonymous"])
def test_context_is_built_from_the_user_row(db, cls):
    w = build_world()
    user = w.accounts[cls]
    context = auth_context_for_user(user)
    role, active, approved, _ = CLASSES[cls]
    assert context == AuthContext(user_id=user.id, global_role=role, is_active=active, staff_approved=approved)
    assert context.organization_role is None and context.branch_role is None  # no storage in O3.2
    assert context.organization_id is None and context.branch_id is None      # not resolved in O3.2
    scoped = auth_context_for_user(user, organization_id=w.organization.id, branch_id=w.branch.id)
    assert (scoped.organization_id, scoped.branch_id) == (w.organization.id, w.branch.id)


def test_current_context_follows_the_existing_session_gate(app, db):
    """current_auth_context() is get_current_user() -- including its refusal
    of inactive and pending-staff sessions -- and stores nothing in the
    session."""
    w = build_world()
    for cls in CLASSES:
        g.pop("current_user", None)  # the fixture's app context is shared (known issue #29)
        with app.test_request_context("/"):
            from flask import session

            user = w.accounts.get(cls)
            if user is not None:
                session["user_id"], session["sv"] = user.id, user.session_version
            context = current_auth_context()
            if CLASSES[cls][3] == "anonymous":
                assert context is None, cls
            else:
                assert context == auth_context_for_user(user), cls
            assert set(session) <= {"user_id", "sv"}, cls


# ======================================================================================
# 3-5. Compatibility grants per global role
# ======================================================================================


def test_admin_compatibility_grants_are_exact():
    """The O3.1 evidence, unchanged. Before AUTH-007 this also asserted
    ``permissions_for(ctx(ADMIN)) == `` the same 24 permissions; the rule now
    answers from the membership role, so the membership-blind context holds
    nothing and the resolved one is checked instead (its set is this one plus
    ``organization.view`` -- see tests/test_permission_resolution.py)."""
    assert COMPATIBILITY_GRANTS[Role.ADMIN] == STAFF_GRANTS | ADMIN_ONLY_GRANTS
    assert permissions_for(ctx(Role.ADMIN)) == frozenset()
    assert permissions_for(resolved(Role.ADMIN)) >= STAFF_GRANTS | ADMIN_ONLY_GRANTS


def test_staff_compatibility_grants_are_exact():
    """As above. A resolved Staff account's answer is *identical* to the
    compatibility grant -- the Branch Staff policy is these same ten
    permissions -- so this keeps the full equality it always asserted."""
    assert COMPATIBILITY_GRANTS[Role.STAFF] == STAFF_GRANTS
    assert permissions_for(ctx(Role.STAFF)) == frozenset()
    assert permissions_for(resolved(Role.STAFF)) == STAFF_GRANTS
    for permission in ADMIN_ONLY_GRANTS | NEVER_GRANTED:
        assert not has_permission(resolved(Role.STAFF), permission), permission


def test_customers_hold_no_permission():
    assert COMPATIBILITY_GRANTS[Role.CUSTOMER] == frozenset()
    assert permissions_for(ctx(Role.CUSTOMER)) == frozenset()
    assert not any(has_permission(ctx(Role.CUSTOMER), p) for p in Permission)


def test_no_global_role_holds_owner_or_organization_view():
    for role in Role:
        assert not (COMPATIBILITY_GRANTS[role] & NEVER_GRANTED), role


def test_every_global_role_has_an_entry_and_the_tables_are_read_only():
    assert set(COMPATIBILITY_GRANTS) == set(Role)
    assert all(isinstance(grants, frozenset) for grants in COMPATIBILITY_GRANTS.values())
    with pytest.raises(TypeError):
        COMPATIBILITY_GRANTS[Role.CUSTOMER] = frozenset(Permission)
    with pytest.raises(TypeError):
        ORGANIZATION_ROLE_GRANTS[OrganizationRole.OWNER] = frozenset(Permission)


def test_pending_admin_keeps_admin_grants_as_today():
    """staff_approved is not consulted for ADMIN today (O3.1 ``pending_admin``).
    O3.2 preserved that and AUTH-007 does too (D-AUTH-10); the pending-ADMIN
    policy question stays open.

    Asserted on resolved contexts since AUTH-007: on membership-blind ones
    both sides would be the empty set, and the test would prove nothing."""
    assert permissions_for(resolved(Role.ADMIN, approved=False)) == permissions_for(resolved(Role.ADMIN))
    assert permissions_for(resolved(Role.ADMIN, approved=False)) != frozenset()


def test_pending_staff_hold_nothing():
    """Also on a resolved context, for the same reason: an unapproved STAFF
    account holds nothing even with its branch role and branch."""
    assert permissions_for(ctx(Role.STAFF, approved=False)) == frozenset()
    assert permissions_for(resolved(Role.STAFF, approved=False)) == frozenset()


# ======================================================================================
# 6-8. Unknown identifiers, missing context, inactive accounts
# ======================================================================================


@pytest.mark.parametrize("identifier", ["orders.view", "orders.delete", "", None, 42, Role.ADMIN, object()])
def test_unknown_or_raw_identifiers_are_denied(identifier):
    """Only Permission members are evaluated -- a raw string is denied even
    when it is spelled like a real permission.

    Against a *resolved* Admin context since AUTH-007: a membership-blind one
    now holds nothing, so the denial would no longer prove the type check is
    what refused."""
    assert permissions_for(resolved(Role.ADMIN)) != frozenset()
    assert has_permission(resolved(Role.ADMIN), identifier) is False
    with pytest.raises(PermissionDenied):
        require_permission(resolved(Role.ADMIN), identifier)


@pytest.mark.parametrize("missing", [None, "admin", {"global_role": Role.ADMIN}, Role.ADMIN])
def test_a_missing_or_fake_context_is_denied(missing):
    assert permissions_for(missing) == frozenset()
    assert not any(has_permission(missing, p) for p in Permission)
    with pytest.raises(PermissionDenied):
        require_permission(missing, P.ORDERS_VIEW)


def test_a_real_user_row_is_not_a_context(db):
    """Passing the User object itself (a likely mistake) is denied, not
    read for its role."""
    w = build_world()
    assert not has_permission(w.accounts["admin"], P.AUDIT_VIEW)


@pytest.mark.parametrize("role", list(Role))
@pytest.mark.parametrize("approved", [True, False])
def test_inactive_accounts_are_denied_everything(role, approved):
    """Both context shapes, so this stays meaningful after AUTH-007: an
    inactive account holds nothing whether or not its context carries the
    membership role that would otherwise grant it everything."""
    for context in (ctx(role, active=False, approved=approved),
                    resolved(role, active=False, approved=approved)):
        assert not context.is_eligible
        assert permissions_for(context) == frozenset()
        assert not any(has_permission(context, p) for p in Permission)


# ======================================================================================
# 9. Membership-role fields grant nothing in O3.2
# ======================================================================================


def test_membership_role_tables_are_populated_and_complete():
    """Before AUTH-007 both maps were deliberately empty, because storing a
    role (O3.3) must not grant anything. AUTH-007 (D-AUTH-02) makes them the
    *only* source of a permission, so they now mirror the approved O3.5
    policy -- pinned against it in both directions in
    tests/test_permission_resolution.py. Completeness is what this keeps: a
    role with no entry would resolve to nothing silently."""
    assert set(ORGANIZATION_ROLE_GRANTS) == set(OrganizationRole)
    assert set(BRANCH_ROLE_GRANTS) == set(BranchRole)
    assert all(grants and type(grants) is frozenset for grants in ORGANIZATION_ROLE_GRANTS.values())
    assert all(grants and type(grants) is frozenset for grants in BRANCH_ROLE_GRANTS.values())
    # Scope integrity: a branch role never carries organization authority.
    for grants in BRANCH_ROLE_GRANTS.values():
        assert all(PERMISSION_SCOPES[p] is PermissionScope.BRANCH for p in grants)


@pytest.mark.parametrize("role, org_role, branch_role", list(itertools.product(
    list(Role), [None, *OrganizationRole], [None, *BranchRole])))
def test_the_membership_role_replaces_the_global_role_and_never_unions_with_it(role, org_role, branch_role):
    """The replaced assertion, kept case for case (the same 45
    combinations).

    **Before AUTH-007:** every context held exactly
    ``COMPATIBILITY_GRANTS[global_role]`` -- membership roles could not widen
    access because the maps were empty.

    **After:** the membership role is the answer and the global role adds
    nothing. The organization role decides when present; otherwise the branch
    role; with neither, nothing at all (no fallback, D-AUTH-02). Stronger
    than what it replaces: it pins what *is* granted as well as what is
    not."""
    context = ctx(role, organization_role=org_role, branch_role=branch_role, organization_id=1, branch_id=1)
    if role is Role.CUSTOMER:
        expected = frozenset()                      # never workforce (D-AUTH-10)
    elif org_role is not None:
        expected = ORGANIZATION_ROLE_GRANTS[org_role]
    elif branch_role is not None:
        expected = BRANCH_ROLE_GRANTS[branch_role]
    else:
        expected = frozenset()

    assert permissions_for(context) == expected
    # The global role's own grants never leak in on top of the decision.
    assert not (permissions_for(context) & (COMPATIBILITY_GRANTS[role] - expected))
    # Only the Owner organization role may hold organization.owner.manage,
    # and only because the policy allows it -- never a global role, and never
    # a customer.
    assert has_permission(context, P.ORGANIZATION_OWNER_MANAGE) is (
        org_role is OrganizationRole.OWNER and role is not Role.CUSTOMER)
    inactive = dataclasses.replace(context, is_active=False)
    assert permissions_for(inactive) == frozenset()


# ======================================================================================
# 10. Enforcement helpers
# ======================================================================================


def test_require_permission_allows_and_denies():
    """On resolved contexts since AUTH-007 (a membership-blind one now holds
    nothing, so the "allows" half would fail). A resolved Staff account holds
    ``orders.manage`` and is denied ``refunds.create`` -- the same pair as
    before, now decided by the Branch Staff policy."""
    assert require_permission(resolved(Role.STAFF), P.ORDERS_MANAGE) is None
    with pytest.raises(PermissionDenied) as denied:
        require_permission(resolved(Role.STAFF), P.REFUNDS_CREATE)
    assert denied.value.permission is P.REFUNDS_CREATE
    assert str(denied.value) == "You do not have permission to do that."
    with pytest.raises(PermissionDenied):
        require_permission(resolved(Role.ADMIN, active=False), P.ORDERS_VIEW)
    # And the membership-blind context is refused everything, by the rule
    # rather than by eligibility.
    with pytest.raises(PermissionDenied):
        require_permission(ctx(Role.ADMIN), P.ORDERS_VIEW)


def test_permission_denied_is_not_a_validation_error():
    """Routes catch ValidationError and flash-and-redirect; a denial must
    never be absorbed that way."""
    assert not issubclass(PermissionDenied, ValidationError)


@pytest.mark.parametrize("bad", ["audit.view", None, Role.ADMIN])
def test_permission_required_refuses_a_non_permission_at_definition(bad):
    with pytest.raises(TypeError):
        permission_required(bad)


def _probe_app(app):
    """Two routes guarded only by permission_required, registered on this
    test's own app instance before its first request."""

    @permission_required(P.AUDIT_VIEW)
    def admin_probe():
        return "permission granted"

    @permission_required(P.ORDERS_VIEW)
    def staff_probe():
        return "permission granted"

    app.add_url_rule("/_test/perm/admin", "perm_admin_probe", admin_probe)
    app.add_url_rule("/_test/perm/staff", "perm_staff_probe", staff_probe)


def _shape(resp):
    where = urlparse(resp.headers.get("Location", ""))
    return resp.status_code, where.path, sorted(parse_qs(where.query)), resp.get_json(silent=True)


@pytest.mark.parametrize("cls", list(CLASSES))
@pytest.mark.parametrize("headers", [HTML, JSON], ids=["html", "json"])
@pytest.mark.parametrize("probe, legacy", [("admin", "/_test/admin"), ("staff", "/_test/staff")])
def test_permission_required_responds_exactly_like_require_role(app, db, cls, headers, probe, legacy):
    """For every account class, a permission-guarded route answers exactly
    as the matching require_role route does today (conftest's probes:
    require_role(ADMIN) and require_role(STAFF, ADMIN)): same status, same
    redirect, same JSON body.

    **AUTH-007 suspended this parity** for the classes the legacy gate
    admits: the decorator read the membership-blind ``current_auth_context()``,
    which since AUTH-007 holds nothing, so it refused them.

    **AUTH-008 restored it, strictly:** the decorator now authorizes from the
    resolved membership context (``app.services.access``), and every class
    gets exactly the legacy answer again -- 200 where ``require_role`` admits,
    the same 401/redirect/403 shapes everywhere else."""
    _probe_app(app)
    w = build_world()
    new_client, old_client = app.test_client(), app.test_client()
    sign_in(new_client, w.accounts.get(cls))
    sign_in(old_client, w.accounts.get(cls))
    g.pop("current_user", None)  # one app context per test (known issue #29): no carry-over
    new = new_client.get(f"/_test/perm/{probe}", headers=headers)
    g.pop("current_user", None)
    old = old_client.get(legacy, headers=headers)
    new_shape, old_shape = _shape(new), _shape(old)
    if old.status_code == 200:
        assert new.status_code == 200 and new.get_data(as_text=True) == "permission granted"
    else:
        assert new_shape[:2] == old_shape[:2], (cls, new_shape, old_shape)
        assert new_shape[2] == old_shape[2], (cls, new_shape, old_shape)  # `next` carried the same way
        assert new_shape[3] == old_shape[3], (cls, new_shape, old_shape)
    with new_client.session_transaction() as session:
        # Only keys the application already uses (csrf_token: the HTML 403
        # page renders a form) -- no context, role or permission is stored.
        assert set(session) <= {"user_id", "sv", "_flashes", "locale", "csrf_token"}


# ======================================================================================
# 11. Compatibility with today's route gates and service checks
# ======================================================================================

# The permission each workforce route would check, per the approved O3 design
# (§3). Used here only to prove the compatibility grants reproduce today's
# gates; no route uses a permission yet.
ROUTE_PERMISSION = {
    "GET /staff/orders": P.ORDERS_VIEW,
    "GET /staff/orders/<int:order_id>": P.ORDERS_VIEW,
    "GET /staff/kitchen": P.ORDERS_VIEW,
    "GET /staff/orders/new": P.ORDERS_MANAGE,
    "POST /staff/orders/new": P.ORDERS_MANAGE,
    "POST /staff/orders/<int:order_id>/status": P.ORDERS_MANAGE,
    "GET /staff/orders/<int:order_id>/receipt": P.ORDERS_VIEW,
    "POST /staff/orders/<int:order_id>/notes": P.ORDERS_MANAGE,
    "POST /staff/orders/<int:order_id>/items": P.ORDERS_MANAGE,
    "POST /staff/orders/<int:order_id>/items/<int:item_id>/notes": P.ORDERS_MANAGE,
    "POST /staff/orders/<int:order_id>/items/<int:item_id>/quantity": P.ORDERS_MANAGE,
    "POST /staff/orders/<int:order_id>/items/<int:item_id>/remove": P.ORDERS_MANAGE,
    "POST /staff/orders/<int:order_id>/discount": P.DISCOUNTS_APPLY,
    "POST /staff/orders/<int:order_id>/payment": P.PAYMENTS_RECORD,
    "POST /staff/orders/<int:order_id>/adjustment": P.PAYMENTS_RECORD,
    "POST /staff/orders/<int:order_id>/payments/<int:entry_id>/correction": P.PAYMENTS_RECORD,
    "POST /staff/orders/<int:order_id>/payments/<int:entry_id>/refund": P.REFUNDS_CREATE,
    "GET /staff/tables": P.TABLES_OPERATE,
    "POST /staff/tables/<int:table_id>/status": P.TABLES_OPERATE,
    "GET /admin/tables/new": P.TABLES_MANAGE,
    "POST /admin/tables/new": P.TABLES_MANAGE,
    "GET /admin/tables/<int:table_id>/edit": P.TABLES_MANAGE,
    "POST /admin/tables/<int:table_id>/edit": P.TABLES_MANAGE,
    # QR table ordering (2026-12-19).
    "GET /admin/tables/qr": P.TABLES_MANAGE,
    "GET /admin/tables/qr.pdf": P.TABLES_MANAGE,
    "POST /admin/tables/qr/generate": P.TABLES_MANAGE,
    "POST /admin/tables/qr/settings": P.SETTINGS_PRICING_MANAGE,
    "GET /admin/tables/<int:table_id>/qr": P.TABLES_MANAGE,
    "GET /admin/tables/<int:table_id>/qr.png": P.TABLES_MANAGE,
    "GET /admin/tables/<int:table_id>/qr.pdf": P.TABLES_MANAGE,
    "POST /admin/tables/<int:table_id>/qr/regenerate": P.TABLES_MANAGE,
    "POST /admin/tables/<int:table_id>/qr/active": P.TABLES_MANAGE,
    "GET /staff/reservations": P.RESERVATIONS_MANAGE,
    "POST /staff/reservations/<int:reservation_id>/status": P.RESERVATIONS_MANAGE,
    "GET /staff/menu": P.MENU_VIEW,
    "GET /admin/menu": P.MENU_VIEW,
    "POST /staff/menu/<int:item_id>/availability": P.MENU_AVAILABILITY,
    "GET /admin/menu/create": P.MENU_MANAGE,
    "POST /admin/menu/create": P.MENU_MANAGE,
    "GET /admin/menu/<int:item_id>/edit": P.MENU_MANAGE,
    "POST /admin/menu/<int:item_id>/edit": P.MENU_MANAGE,
    "GET /admin/menu/<int:item_id>/recipe": P.MENU_MANAGE,
    "POST /admin/menu/<int:item_id>/recipe": P.MENU_MANAGE,
    "GET /admin/categories": P.MENU_MANAGE,
    "GET /admin/categories/create": P.MENU_MANAGE,
    "POST /admin/categories/create": P.MENU_MANAGE,
    "GET /admin/categories/<int:category_id>/edit": P.MENU_MANAGE,
    "POST /admin/categories/<int:category_id>/edit": P.MENU_MANAGE,
    "GET /staff/inventory": P.INVENTORY_VIEW,
    "GET /staff/inventory/<int:ingredient_id>": P.INVENTORY_VIEW,
    "POST /staff/inventory/<int:ingredient_id>/movement": P.INVENTORY_RECORD,
    "GET /admin/inventory/new": P.INVENTORY_MANAGE,
    "POST /admin/inventory/new": P.INVENTORY_MANAGE,
    "GET /admin/inventory/<int:ingredient_id>/edit": P.INVENTORY_MANAGE,
    "POST /admin/inventory/<int:ingredient_id>/edit": P.INVENTORY_MANAGE,
    "GET /admin/settings": P.SETTINGS_PRICING_MANAGE,
    "POST /admin/settings": P.SETTINGS_PRICING_MANAGE,
    "GET /admin/settings/restaurant": P.BRANCH_PROFILE_MANAGE,
    "POST /admin/settings/restaurant": P.BRANCH_PROFILE_MANAGE,
    "GET /admin/payments": P.PAYMENTS_VIEW,
    "GET /admin/reports": P.REPORTS_VIEW,
    "GET /admin/reports/operations": P.REPORTS_VIEW,
    "GET /admin/reports/inventory": P.REPORTS_VIEW,
    # DC8 / AI-004. Organization-scoped, so Manager and Staff are refused
    # by the scope rule rather than by anything written here.
    # DC9 / ORG-004. The first route to use ORGANIZATION_VIEW: AUTH-007
    # granted it to the organization roles and nothing mapped it, which was
    # flagged at the time. This is what it is for.
    "GET /admin/organization": P.ORGANIZATION_VIEW,
    # DC10 / UX-006. ``settings.pricing.manage`` already means "the
    # operating settings of this branch"; a Manager is denied it, and when
    # the restaurant seats people is an owner's decision too.
    # DC10 / UX-002. The logo is part of the customer-facing restaurant
    # profile, so it takes that profile's capability.
    "POST /admin/settings/logo": P.BRANCH_PROFILE_MANAGE,
    "POST /admin/settings/logo/remove": P.BRANCH_PROFILE_MANAGE,
    "GET /admin/settings/reservations": P.SETTINGS_PRICING_MANAGE,
    "POST /admin/settings/reservations": P.SETTINGS_PRICING_MANAGE,
    "GET /admin/assistant": P.AI_USE,
    "POST /admin/assistant": P.AI_USE,
    "POST /admin/assistant/new": P.AI_USE,
    "GET /admin/accounts/<int:user_id>": P.ACCOUNTS_MANAGE,
    "GET /admin/audit": P.AUDIT_VIEW,
    "GET /admin/accounts": P.ACCOUNTS_MANAGE,
    "GET /admin/accounts/invite": P.ORGANIZATION_MEMBERS_MANAGE,
    "POST /admin/accounts/invite": P.ORGANIZATION_MEMBERS_MANAGE,
    "POST /admin/accounts/<int:user_id>/reset": P.ACCOUNTS_MANAGE,
    "POST /admin/accounts/<int:user_id>/deactivate": P.ACCOUNTS_MANAGE,
    "POST /admin/accounts/<int:user_id>/activate": P.ACCOUNTS_MANAGE,
    "POST /admin/accounts/<int:user_id>/role": P.ACCOUNTS_MANAGE,
    "GET /admin/staff": P.ACCOUNTS_MANAGE,
    "POST /admin/staff/<int:user_id>/approve": P.ACCOUNTS_MANAGE,
    "POST /admin/staff/<int:user_id>/revoke": P.ACCOUNTS_MANAGE,
}
WORKFORCE_GATES = {"staff", "admin"}


def test_every_workforce_route_has_a_permission():
    """Exactly the O3.1 rows gated by require_role(STAFF, ADMIN) or
    require_role(ADMIN) -- no more, no fewer."""
    assert set(ROUTE_PERMISSION) == {r.id for r in ROUTES if r.gate in WORKFORCE_GATES}


def _compatibility_today(cls) -> frozenset:
    """What the account class holds under the O3.1 gates, per global role --
    the eligibility rules applied to ``COMPATIBILITY_GRANTS``.

    This is what ``permissions_for`` returned for a membership-blind context
    before AUTH-007. Written out here because the function no longer answers
    that way, while the *evidence* it encodes -- which role gets through
    which gate today -- is exactly what AUTH-008 must preserve or change on
    purpose, route by route."""
    role, active, approved, _ = CLASSES[cls]
    if role is None or not active or (role is Role.STAFF and not approved):
        return frozenset()
    return COMPATIBILITY_GRANTS[role]


#: Permissions that **no** legacy global role holds, so there is no O3.1
#: gate for a route using one to reproduce.
#:
#: A route gated on one of these cannot be compared against the
#: compatibility baseline: the comparison below asks "does this class hold
#: the route's permission exactly when O3.1 allowed it?", and for these
#: there is no O3.1 answer -- either the capability did not exist, or the
#: permission was introduced by the membership policy itself.
#:
#: Listed by name so each exemption is a reviewed decision rather than a
#: silent gap, and
#: ``test_the_exempt_permissions_are_held_by_no_global_role`` below asserts
#: the premise instead of assuming it.
NO_COMPATIBILITY_BASELINE = frozenset({
    # AUTH-007 granted this to the organization roles; it is not in any
    # compatibility grant. It reached no route until DC9's ORG-004, and the
    # page it now gates is read-only.
    Permission.ORGANIZATION_VIEW,
    # DC8 / AI-004: cloud AI did not exist when the baseline was drawn.
    Permission.AI_USE,
})


def test_the_exempt_permissions_are_held_by_no_global_role():
    """The premise of the exemption above, asserted rather than assumed."""
    assert NO_COMPATIBILITY_BASELINE
    for permission in NO_COMPATIBILITY_BASELINE:
        for role in Role:
            assert permission not in COMPATIBILITY_GRANTS.get(role, frozenset()), (role, permission)


@pytest.mark.parametrize("cls", list(CLASSES))
@pytest.mark.parametrize("route", [r for r in ROUTES if r.gate in WORKFORCE_GATES], ids=lambda r: r.id)
def test_compatibility_grants_reproduce_the_pinned_route_gates(route, cls):
    """For every workforce route and every account class: the class holds
    the route's permission in the compatibility map exactly when O3.1 pins
    the route as allowed for it. Inactive accounts and pending staff (no
    session today) hold nothing; pending admins hold the admin set, as today.

    Before AUTH-007 the comparison ran through ``has_permission`` on a
    membership-blind context, which returned the compatibility set. That
    context now holds nothing, so the map is read directly -- the same
    comparisons over the same data. The runtime half, on resolved contexts,
    is the test below.

    Routes gated on a permission in ``NO_COMPATIBILITY_BASELINE`` are
    exempt: no legacy global role holds those, so there is no O3.1 gate to
    reproduce. The test above pins that premise."""
    permission = ROUTE_PERMISSION[route.id]
    if permission in NO_COMPATIBILITY_BASELINE:
        pytest.skip(f"{permission.value} is held by no legacy global role")
    allowed_today = GATES[route.gate][effective_of(cls)] == "ok"
    assert (permission in _compatibility_today(cls)) is allowed_today


def effective_of(cls) -> str:
    return CLASSES[cls][3]


# The classes with a workforce session today: anonymous, customer, inactive
# and pending-staff accounts never reach a workforce route at all.
_WORKFORCE_CLASSES = ["staff", "admin", "pending_admin"]


@pytest.mark.parametrize("cls", _WORKFORCE_CLASSES)
@pytest.mark.parametrize("route", [r for r in ROUTES if r.gate in WORKFORCE_GATES], ids=lambda r: r.id)
def test_the_resolved_membership_context_reproduces_the_same_route_gates(route, cls):
    """**New with AUTH-007, and the point of the milestone:** the same 54
    workforce routes, answered from the membership role instead of the global
    role, let exactly the same accounts through.

    This is what makes AUTH-008's migration safe for today's accounts -- no
    staff or admin loses a route when the gate moves onto its permission.
    (A resolved Admin additionally holds ``organization.view``, which no
    route maps, so no route answer changes.)"""
    role, active, approved, effective = CLASSES[cls]
    allowed_today = GATES[route.gate][effective] == "ok"

    context = resolved(role, active=active, approved=approved)

    assert has_permission(context, ROUTE_PERMISSION[route.id]) is allowed_today


@pytest.mark.parametrize("role", list(Role))
def test_the_service_checks_follow_the_resolved_membership_policy(db, role):
    """The services that authorize their actor, called for real: each call
    succeeds exactly when the actor's **resolved membership context** holds
    the matching permission.

    **Before DC1** (as ``test_compatibility_grants_reproduce_the_service_role_checks``)
    the services checked ``users.role``, so the expectation was the
    compatibility map for the actor's global role, and Owner and Manager were
    refused everywhere. **Since AUTH-009** every service authorizes through
    ``app.services.access``, so the expectation is the approved membership
    policy -- which for Staff and Admin is the same answer as before on all
    seven calls, and for Owner and Manager is their own policy."""
    from app.services.auth_context import resolve_auth_context

    w = build_world()
    existing = {Role.CUSTOMER: w.accounts["customer"], Role.STAFF: w.accounts["staff"],
                Role.ADMIN: w.accounts["admin"]}
    actor = existing.get(role) or make_user(username=f"wf_{role.value}",
                                            email=f"wf_{role.value}@example.com", role=role)
    membership = _db.session.query(OrganizationMembership).filter_by(user_id=w.target_staff.id).one()
    calls = [
        (P.MENU_AVAILABILITY, lambda: set_availability(actor, w.item.id, False)),
        (P.DISCOUNTS_APPLY, lambda: pricing.apply_discount(w.order, "percent", "5", "x", actor)),
        (P.INVENTORY_ADJUST, lambda: inventory.record_movement(w.ingredient, "adjustment", "1", "count", actor)),
        (P.BRANCH_PROFILE_MANAGE, lambda: update_restaurant(actor, RestaurantInput("Cafe", None, None, None,
                                                                                   None, "en", "80mm"))),
        (P.ORGANIZATION_MEMBERS_MANAGE, lambda: invite_staff(actor, f"cook{role.value}", f"c{role.value}@example.com")),
        (P.ORGANIZATION_MEMBERS_MANAGE, lambda: organization.revoke_membership(membership, actor=actor)),
        (P.ACCOUNTS_MANAGE, lambda: set_active(actor, w.target_inactive, True)),
    ]
    expected = permissions_for(resolve_auth_context(actor))
    # The membership-blind context still holds nothing (AUTH-007): the
    # answer comes from the resolved membership, not ``users.role``.
    assert permissions_for(auth_context_for_user(actor)) == frozenset()
    if role in (Role.STAFF, Role.ADMIN):
        # Regression: on these seven calls today's accounts get exactly the
        # answer the compatibility grants gave them before DC1.
        assert {p for p, _ in calls} & expected == {p for p, _ in calls} & COMPATIBILITY_GRANTS[role]
    for permission, call in calls:
        try:
            call()
            succeeded = True
        except (ValidationError, PermissionDenied):
            _db.session.rollback()
            succeeded = False
        assert succeeded is (permission in expected), (role, permission)

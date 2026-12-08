"""Permission foundation (O3.2): the permission catalog, an immutable
authorization context, one evaluation function and reusable enforcement
helpers.

**Nothing uses this module yet.** Every route and service still authorizes
through ``require_role`` / ``login_required`` / ``customer_required``
(app/utils/authorization.py) and its own role checks, exactly as the O3.1
baseline (tests/test_authz_baseline_*.py) pins. Later O3 milestones move
routes and services onto these helpers; this one only provides them.

Three ideas are kept apart:

- **The catalog** (``Permission``) names what can be authorized. Defining a
  permission grants it to nobody.
- **Compatibility grants** (``COMPATIBILITY_GRANTS``) say which permissions
  each *global* role (``users.role``) holds **today**, derived from the
  current route gates and service checks. They are not the final O3 role
  policy; they exist so a check written with a permission behaves exactly
  like the role check it replaces.
- **Membership roles** (``OrganizationRole``, ``BranchRole``) are the
  approved O3 roles, stored on the membership and assignment rows since O3.3
  (``app/models/organization.py``, which defines both enums; this module
  re-exports them). **Since AUTH-007 they are the only source of a
  permission** (``ORGANIZATION_ROLE_GRANTS`` / ``BRANCH_ROLE_GRANTS``), and
  only a context built by the resolver (``app/services/auth_context.py``,
  O3.4 + AUTH-006) carries one.

**AUTH-007 (DC1 S3, D-AUTH-02): membership grants replace compatibility
grants.** ``permissions_for()`` answers from exactly one membership role --
the organization role when the account holds one, otherwise the branch role
-- and from nothing else. There is **no union** with the global-role
compatibility grants and **no global-role fallback**: a context carrying no
membership role (which is every context ``auth_context_for_user`` builds, by
its own contract) holds nothing at all, whatever ``users.role`` says. A
Manager can therefore never regain an Admin-only permission such as
``refunds.create``, which the union this replaces made possible.

``COMPATIBILITY_GRANTS`` stays here as **reference evidence only**: the O3.1
route and service baseline written per global role, which AUTH-008 needs to
show route by route what it changes. No decision reads it.

**Enforcement is still off.** No route and no service calls anything in this
module -- ``require_role`` on ``users.role`` stays authoritative, as the O3.1
baseline pins -- and the O3.5 restrictions R1--R5 are enforced nowhere
(AUTH-012/013). ``permission_required`` reads the membership-blind
``current_auth_context()``, so it now refuses every account; it guards no
route, and AUTH-008 re-points it at the resolver.

**Eligibility (approved policy, 2026-11-14).** ``staff_approved`` applies to
STAFF only: an active STAFF account is eligible once approved; an active
ADMIN is eligible whatever ``staff_approved`` says (``flask create-admin``
creates every admin with it false); an inactive account never is; customers
hold no workforce permission.

The context is built from the server-side ``User`` row on every use. It is
never stored in the session, and no role, organization or branch is ever
taken from request data.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from functools import wraps
from types import MappingProxyType
from typing import Any, Callable, Mapping

from app.models.organization import BranchRole, OrganizationRole  # re-exported: defined beside their columns
from app.models.user import Role, User
from app.utils.authorization import _forbidden, _unauthorized, get_current_user

# --- catalog -------------------------------------------------------------------------------------


@enum.unique
class Permission(str, enum.Enum):
    """Every permission the application can check. The values are stable
    identifiers: they will be referenced from code, tests and audit data, so
    renaming one is a deliberate, reviewed change (tests pin the full list).
    ``enum.unique`` makes a duplicated value an import-time error instead of a
    silent alias."""

    # Organization
    ORGANIZATION_VIEW = "organization.view"
    ORGANIZATION_OWNER_MANAGE = "organization.owner.manage"
    ORGANIZATION_ADMINS_MANAGE = "organization.admins.manage"
    ORGANIZATION_MEMBERS_MANAGE = "organization.members.manage"
    # Branch
    BRANCH_MEMBERS_MANAGE = "branch.members.manage"
    BRANCH_PROFILE_MANAGE = "branch.profile.manage"
    TABLES_MANAGE = "tables.manage"
    TABLES_OPERATE = "tables.operate"
    # Orders and money
    ORDERS_VIEW = "orders.view"
    ORDERS_MANAGE = "orders.manage"
    PAYMENTS_RECORD = "payments.record"
    PAYMENTS_VIEW = "payments.view"
    REFUNDS_CREATE = "refunds.create"
    DISCOUNTS_APPLY = "discounts.apply"
    # The pricing settings at /admin/settings: the tax rate and the staff
    # discount cap (the one-row ``pricing_settings`` table). Not item prices
    # (MENU_MANAGE) and not the restaurant profile (BRANCH_PROFILE_MANAGE);
    # there is no general settings capability to name.
    SETTINGS_PRICING_MANAGE = "settings.pricing.manage"
    # Menu
    MENU_VIEW = "menu.view"
    MENU_AVAILABILITY = "menu.availability"
    MENU_MANAGE = "menu.manage"
    # Inventory
    INVENTORY_VIEW = "inventory.view"
    INVENTORY_RECORD = "inventory.record"
    INVENTORY_ADJUST = "inventory.adjust"
    INVENTORY_MANAGE = "inventory.manage"
    # Front of house
    RESERVATIONS_MANAGE = "reservations.manage"
    # Oversight and accounts
    REPORTS_VIEW = "reports.view"
    AUDIT_VIEW = "audit.view"
    ACCOUNTS_MANAGE = "accounts.manage"
    # Cloud AI (AI-004). Organization-scoped deliberately: branch roles
    # never receive an organization-scoped permission, so Manager and Staff
    # are excluded by that one existing rule rather than by a second list
    # that could drift out of step with it.
    AI_USE = "ai.use"


class PermissionScope(str, enum.Enum):
    """Where a permission applies once organization and branch roles exist:
    across the organization, or at one branch. With one branch per
    installation (O1) the two behave identically; nothing evaluates scope in
    O3.2."""

    ORGANIZATION = "organization"
    BRANCH = "branch"


_ORG = PermissionScope.ORGANIZATION
_BRANCH = PermissionScope.BRANCH

PERMISSION_SCOPES: Mapping[Permission, PermissionScope] = MappingProxyType({
    Permission.ORGANIZATION_VIEW: _ORG,
    Permission.ORGANIZATION_OWNER_MANAGE: _ORG,
    Permission.ORGANIZATION_ADMINS_MANAGE: _ORG,
    Permission.ORGANIZATION_MEMBERS_MANAGE: _ORG,
    Permission.BRANCH_MEMBERS_MANAGE: _BRANCH,
    Permission.BRANCH_PROFILE_MANAGE: _BRANCH,
    Permission.TABLES_MANAGE: _BRANCH,
    Permission.TABLES_OPERATE: _BRANCH,
    Permission.ORDERS_VIEW: _BRANCH,
    Permission.ORDERS_MANAGE: _BRANCH,
    Permission.PAYMENTS_RECORD: _BRANCH,
    Permission.PAYMENTS_VIEW: _BRANCH,
    Permission.REFUNDS_CREATE: _BRANCH,
    Permission.DISCOUNTS_APPLY: _BRANCH,
    # Branch: like the restaurant profile, the pricing_settings row lives in
    # each branch's own database and applies only to that branch's orders.
    Permission.SETTINGS_PRICING_MANAGE: _BRANCH,
    Permission.MENU_VIEW: _BRANCH,
    Permission.MENU_AVAILABILITY: _BRANCH,
    Permission.MENU_MANAGE: _ORG,
    Permission.INVENTORY_VIEW: _BRANCH,
    Permission.INVENTORY_RECORD: _BRANCH,
    Permission.INVENTORY_ADJUST: _BRANCH,
    Permission.INVENTORY_MANAGE: _ORG,
    Permission.RESERVATIONS_MANAGE: _BRANCH,
    Permission.REPORTS_VIEW: _BRANCH,
    Permission.AUDIT_VIEW: _ORG,
    Permission.ACCOUNTS_MANAGE: _ORG,
    Permission.AI_USE: _BRANCH,  # branch-scoped since Managers hold it
})


# --- membership roles (approved O3 roles; stored since O3.3, still no grants) --------------------

# OrganizationRole and BranchRole are defined in app/models/organization.py
# (beside the columns that store them, O3.3) and imported above, so
# ``from app.utils.permissions import OrganizationRole`` keeps working and
# names the very same class.

# AUTH-007 (D-AUTH-02): the runtime grant maps. Each one is the **approved
# O3.5 policy's** allowed set for that role, mirrored here deliberately
# rather than imported.
#
# Why mirrored. ``app/utils/role_matrix.py`` holds the authoritative policy
# and imports *this* module, so this module cannot import it back; and the
# policy validates itself at import and raises ``PolicyDefinitionError`` on a
# definition it cannot accept, which must not become an application-startup
# or authorization-path failure. ``tests/test_role_matrix.py`` keeps that
# separation (one allowed production reader: the shadow evaluator), and
# ``tests/test_permission_resolution.py`` pins every set below against its
# policy set **in both directions**, so the two cannot drift apart: changing
# either without the other fails the suite.
#
# Written out in full, like the policy, so each role can be reviewed on its
# own -- nothing is derived by set arithmetic from another role.

# Owner: all 26 permissions (O3.5 "Owner 26/0").
_OWNER_GRANTS = frozenset({
    Permission.ORGANIZATION_VIEW, Permission.ORGANIZATION_OWNER_MANAGE,
    Permission.ORGANIZATION_ADMINS_MANAGE, Permission.ORGANIZATION_MEMBERS_MANAGE,
    Permission.MENU_MANAGE, Permission.INVENTORY_MANAGE, Permission.AUDIT_VIEW,
    Permission.ACCOUNTS_MANAGE,
    Permission.BRANCH_MEMBERS_MANAGE, Permission.BRANCH_PROFILE_MANAGE,
    Permission.TABLES_MANAGE, Permission.TABLES_OPERATE,
    Permission.ORDERS_VIEW, Permission.ORDERS_MANAGE, Permission.PAYMENTS_RECORD,
    Permission.PAYMENTS_VIEW, Permission.REFUNDS_CREATE, Permission.DISCOUNTS_APPLY,
    Permission.SETTINGS_PRICING_MANAGE, Permission.MENU_VIEW, Permission.MENU_AVAILABILITY,
    Permission.INVENTORY_VIEW, Permission.INVENTORY_RECORD, Permission.INVENTORY_ADJUST,
    Permission.RESERVATIONS_MANAGE, Permission.REPORTS_VIEW,
    Permission.AI_USE,
})

# Organization Admin: 26 -- everything but ORGANIZATION_OWNER_MANAGE, which
# is Owner-only authority ("Admin 26/1", 25/1 before AI-004 added AI_USE).
_ORGANIZATION_ADMIN_GRANTS = frozenset({
    Permission.ORGANIZATION_VIEW,
    Permission.ORGANIZATION_ADMINS_MANAGE, Permission.ORGANIZATION_MEMBERS_MANAGE,
    Permission.MENU_MANAGE, Permission.INVENTORY_MANAGE, Permission.AUDIT_VIEW,
    Permission.ACCOUNTS_MANAGE,
    Permission.BRANCH_MEMBERS_MANAGE, Permission.BRANCH_PROFILE_MANAGE,
    Permission.TABLES_MANAGE, Permission.TABLES_OPERATE,
    Permission.ORDERS_VIEW, Permission.ORDERS_MANAGE, Permission.PAYMENTS_RECORD,
    Permission.PAYMENTS_VIEW, Permission.REFUNDS_CREATE, Permission.DISCOUNTS_APPLY,
    Permission.SETTINGS_PRICING_MANAGE, Permission.MENU_VIEW, Permission.MENU_AVAILABILITY,
    Permission.INVENTORY_VIEW, Permission.INVENTORY_RECORD, Permission.INVENTORY_ADJUST,
    Permission.RESERVATIONS_MANAGE, Permission.REPORTS_VIEW,
    Permission.AI_USE,
})

# Branch Manager: 15 -- the Branch Staff set plus five ("Manager 15/11"); AI_USE added
# when the assistant was opened to Managers.
# Branch-scoped only: no organization permission, and notably no
# REFUNDS_CREATE (D-AUTH-02's named case) and no SETTINGS_PRICING_MANAGE,
# which would otherwise raise the staff cap that limits the role.
_BRANCH_MANAGER_GRANTS = frozenset({
    Permission.TABLES_OPERATE, Permission.ORDERS_VIEW, Permission.ORDERS_MANAGE,
    Permission.PAYMENTS_RECORD, Permission.DISCOUNTS_APPLY, Permission.RESERVATIONS_MANAGE,
    Permission.MENU_VIEW, Permission.MENU_AVAILABILITY, Permission.INVENTORY_VIEW,
    Permission.INVENTORY_RECORD,
    Permission.TABLES_MANAGE, Permission.PAYMENTS_VIEW, Permission.REPORTS_VIEW,
    Permission.INVENTORY_ADJUST, Permission.AI_USE,
})

# Branch Staff: 10 ("Staff 10/16"). The same ten permissions
# COMPATIBILITY_GRANTS[Role.STAFF] records for today's staff gates, so a
# resolved Staff account's answer is unchanged by AUTH-007.
_BRANCH_STAFF_GRANTS = frozenset({
    Permission.TABLES_OPERATE, Permission.ORDERS_VIEW, Permission.ORDERS_MANAGE,
    Permission.PAYMENTS_RECORD, Permission.DISCOUNTS_APPLY, Permission.RESERVATIONS_MANAGE,
    Permission.MENU_VIEW, Permission.MENU_AVAILABILITY, Permission.INVENTORY_VIEW,
    Permission.INVENTORY_RECORD,
})

ORGANIZATION_ROLE_GRANTS: Mapping[OrganizationRole, frozenset[Permission]] = MappingProxyType({
    OrganizationRole.OWNER: _OWNER_GRANTS,
    OrganizationRole.ADMIN: _ORGANIZATION_ADMIN_GRANTS,
})
BRANCH_ROLE_GRANTS: Mapping[BranchRole, frozenset[Permission]] = MappingProxyType({
    BranchRole.MANAGER: _BRANCH_MANAGER_GRANTS,
    BranchRole.STAFF: _BRANCH_STAFF_GRANTS,
})


class GrantDefinitionError(Exception):
    """A grant map above is malformed. Raised at import time, so the
    application refuses to start rather than authorize from an incomplete
    map."""


def _validate_grants() -> None:
    """Completeness and scope integrity, checked when this module loads.

    An explicit ``raise``, never ``assert``, so it holds under ``python -O``
    too. A role added to ``OrganizationRole`` or ``BranchRole`` without a
    grant set is an import-time error here: a missing key would otherwise
    mean a new role silently resolving to no permission -- safe, but silent,
    and the kind of gap noticed only when someone is locked out."""
    for name, mapping, enum_cls in (("ORGANIZATION_ROLE_GRANTS", ORGANIZATION_ROLE_GRANTS, OrganizationRole),
                                    ("BRANCH_ROLE_GRANTS", BRANCH_ROLE_GRANTS, BranchRole)):
        if set(mapping) != set(enum_cls):
            missing = sorted(r.value for r in set(enum_cls) - set(mapping))
            extra = sorted(getattr(r, "value", repr(r)) for r in set(mapping) - set(enum_cls))
            raise GrantDefinitionError(
                f"{name} must cover exactly the {enum_cls.__name__} members (missing {missing}, extra {extra})")
        for role, grants in mapping.items():
            if type(grants) is not frozenset:
                raise GrantDefinitionError(f"{name}[{role.value}] must be a frozenset")
            strays = sorted(repr(p) for p in grants if not isinstance(p, Permission))
            if strays:
                raise GrantDefinitionError(f"{name}[{role.value}] holds non-Permission values: {strays}")
    # A branch role's authority is held at one branch, so it may never carry
    # an organization-scoped permission -- the same rule role_matrix._validate
    # enforces on the policy side. It is also what makes the branch-scope
    # filter in permissions_for() exact: with no organization-scoped
    # permission in the set, a branch role with no branch holds nothing.
    for role, grants in BRANCH_ROLE_GRANTS.items():
        org_scoped = sorted(p.value for p in grants if PERMISSION_SCOPES[p] is not PermissionScope.BRANCH)
        if org_scoped:
            raise GrantDefinitionError(
                f"branch role {role.value} is granted organization-scoped permissions: {org_scoped}")


_validate_grants()


# --- compatibility grants: reference evidence only, never a decision ------------------------------

# Each entry is a capability the role has today, through a route gate or a
# service check -- the O3.1 baseline, written per global role.
#
# **Nothing authorizes from this map.** Since AUTH-007 (D-AUTH-02)
# ``permissions_for()`` does not read it: membership-role grants replace
# these, are never unioned with them, and there is no global-role fallback.
# It stays because AUTH-008 has to state, route by route, how the permission
# it enforces differs from the gate it replaces, and this is the record of
# that gate. ``tests/test_permissions.py`` keeps pinning it against the O3.1
# route and service baselines for exactly that purpose.
_STAFF_GRANTS = frozenset({
    Permission.ORDERS_VIEW,           # /staff/orders, /staff/orders/<id>, /staff/kitchen
    Permission.ORDERS_MANAGE,         # /staff/orders/new, /staff/orders/<id>/status
    Permission.PAYMENTS_RECORD,       # /staff/orders/<id>/payment
    Permission.DISCOUNTS_APPLY,       # /staff/orders/<id>/discount (capped by the service)
    Permission.TABLES_OPERATE,        # /staff/tables, /staff/tables/<id>/status
    Permission.RESERVATIONS_MANAGE,   # /staff/reservations, /staff/reservations/<id>/status
    Permission.MENU_VIEW,             # /staff/menu, GET /admin/menu
    Permission.MENU_AVAILABILITY,     # /staff/menu/<id>/availability
    Permission.INVENTORY_VIEW,        # /staff/inventory, /staff/inventory/<id>
    Permission.INVENTORY_RECORD,      # /staff/inventory/<id>/movement (not adjustments)
})

_ADMIN_GRANTS = _STAFF_GRANTS | frozenset({
    Permission.REFUNDS_CREATE,               # /staff/orders/<id>/payments/<eid>/refund
    Permission.PAYMENTS_VIEW,                # /admin/payments
    Permission.SETTINGS_PRICING_MANAGE,      # /admin/settings (tax rate, staff discount cap)
    Permission.BRANCH_PROFILE_MANAGE,        # /admin/settings/restaurant, update_restaurant()
    Permission.TABLES_MANAGE,                # /admin/tables/new, /admin/tables/<id>/edit
    Permission.MENU_MANAGE,                  # /admin/menu/*, /admin/categories/*
    Permission.INVENTORY_ADJUST,             # adjustment movements (record_movement)
    Permission.INVENTORY_MANAGE,             # /admin/inventory/*
    Permission.REPORTS_VIEW,                 # /admin/reports, admin dashboard figures
    Permission.AUDIT_VIEW,                   # /admin/audit
    Permission.ACCOUNTS_MANAGE,              # /admin/accounts reset/activate/deactivate, /admin/staff
    Permission.ORGANIZATION_MEMBERS_MANAGE,  # invite_staff(); O2 membership services
    Permission.ORGANIZATION_ADMINS_MANAGE,   # an admin may reset/deactivate another admin today
    Permission.BRANCH_MEMBERS_MANAGE,        # O2 assign/revoke/reinstate assignment services
})
# Not granted to any global role: ORGANIZATION_VIEW (no such capability
# exists today) and ORGANIZATION_OWNER_MANAGE (no owner exists).

COMPATIBILITY_GRANTS: Mapping[Role, frozenset[Permission]] = MappingProxyType({
    Role.ADMIN: _ADMIN_GRANTS,
    Role.STAFF: _STAFF_GRANTS,
    Role.CUSTOMER: frozenset(),   # customers use ownership checks, never permissions
    # DC1 S1: no compatibility grant for the new global roles. Their permissions
    # come from membership policy only (AUTH-007, S3); no account holds them yet.
    Role.OWNER: frozenset(),
    Role.MANAGER: frozenset(),
})


# --- context ----------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class AuthContext:
    """The authenticated actor, as the server knows it. Immutable and
    hashable; built from the ``User`` row, never from request data, and never
    stored in the session.

    ``organization_id`` / ``branch_id`` / ``organization_role`` /
    ``branch_role`` are ``None`` unless a caller passes them. Since AUTH-007
    the two membership roles are what ``permissions_for()`` answers from, and
    ``branch_id`` is what a branch role's authority is held at, so a context
    built without them holds no permission at all. Only
    ``app/services/auth_context.py`` sets them, from database rows found by
    the account's id -- never from request data."""

    user_id: int
    global_role: Role
    is_active: bool
    staff_approved: bool
    organization_id: int | None = None
    branch_id: int | None = None
    organization_role: OrganizationRole | None = None
    branch_role: BranchRole | None = None

    def __post_init__(self) -> None:
        # Type checks, so a context can never be half-built from loose values
        # (a role name string, a truthy int) and evaluated as something else.
        if not _is_int(self.user_id):
            raise TypeError("user_id must be an int")
        if not isinstance(self.global_role, Role):
            raise TypeError("global_role must be a Role")
        if type(self.is_active) is not bool or type(self.staff_approved) is not bool:
            raise TypeError("is_active and staff_approved must be bool")
        for name in ("organization_id", "branch_id"):
            value = getattr(self, name)
            if value is not None and not _is_int(value):
                raise TypeError(f"{name} must be an int or None")
        if self.organization_role is not None and not isinstance(self.organization_role, OrganizationRole):
            raise TypeError("organization_role must be an OrganizationRole or None")
        if self.branch_role is not None and not isinstance(self.branch_role, BranchRole):
            raise TypeError("branch_role must be a BranchRole or None")

    @property
    def is_eligible(self) -> bool:
        """Whether this account may act at all -- exactly the rule
        ``get_current_user`` applies: active, and not a STAFF account
        awaiting approval. ``staff_approved`` is not consulted for ADMIN:
        by the approved policy (2026-11-14) an active ADMIN is eligible even
        when it is false, as every ``flask create-admin`` admin is."""
        return self.is_active and not (self.global_role == Role.STAFF and not self.staff_approved)


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def auth_context_for_user(user: User, *, organization_id: int | None = None,
                          branch_id: int | None = None) -> AuthContext:
    """The context for ``user``, from its database row. Organization and
    branch ids are taken only from the caller (server-side code), never
    looked up from request data; this function does not resolve them itself.
    It reads no membership role either -- that is ``resolve_auth_context``'s
    job (O3.4, AUTH-006), and tests/test_permissions.py pins this function as
    membership-blind.

    **Since AUTH-007 a context from here therefore holds no permission.**
    Membership grants replaced the global-role compatibility grants
    (D-AUTH-02) and there is no fallback, so a caller that needs an
    authorization answer must resolve the context instead. Nothing in the
    application authorizes through either function today."""
    return AuthContext(
        user_id=user.id,
        global_role=user.role,
        is_active=bool(user.is_active),
        staff_approved=bool(user.staff_approved),
        organization_id=organization_id,
        branch_id=branch_id,
    )


def current_auth_context() -> AuthContext | None:
    """The context for the signed-in user of this request, or ``None``. Uses
    ``get_current_user``, so the session, deactivation, pending-staff and
    session-version rules apply exactly as they do today."""
    user = get_current_user()
    return None if user is None else auth_context_for_user(user)


# --- evaluation -------------------------------------------------------------------------------------


def permissions_for(context: AuthContext | None) -> frozenset[Permission]:
    """Every permission ``context`` holds, from its **membership role alone**
    (AUTH-007, D-AUTH-02).

    One role decides. The organization role answers when the account holds
    one (Owner, Admin); otherwise the branch role does (Manager, Staff).
    There is no union of the two, no union with the global-role compatibility
    grants, and no fallback to ``users.role``: an account whose context
    carries no membership role holds nothing, however privileged its global
    role. ``global_role`` is still read for eligibility (D-AUTH-10), and for
    nothing else.

    Empty for a missing or fake context, an ineligible (inactive /
    pending-staff) account, a context with no membership role, and a branch
    role with no branch.

    The same rule, in the same order, as ``app/services/authz_shadow.py``'s
    ``_policy_for`` / ``decide`` -- which answers from the policy module
    directly and is unchanged by AUTH-007."""
    if not isinstance(context, AuthContext) or not context.is_eligible:
        return frozenset()
    if context.global_role is Role.CUSTOMER:
        # Customers are not workforce and hold no permission (D-AUTH-10):
        # ownership checks govern them. Guarded here, before any membership
        # role is read, so a context built by hand cannot confer one either.
        # No customer context can carry a membership role in the first place
        # -- CUSTOMER is not a workforce role (app/services/auth_context.py)
        # and may not hold a membership (app/services/organization.py
        # MEMBER_ROLES) -- so this is defence in depth, in the same order
        # ``authz_shadow.decide()`` takes it.
        return frozenset()
    if context.organization_role is not None:
        # Organization-scoped authority: it covers the organization, so it is
        # answered without a branch. ``.get`` rather than ``[]`` because an
        # unmapped role must deny inside an authorization path, not raise --
        # and ``_validate_grants`` has already made the maps complete, so
        # this cannot quietly hide a missing role.
        return ORGANIZATION_ROLE_GRANTS.get(context.organization_role, frozenset())
    if context.branch_role is not None:
        granted = BRANCH_ROLE_GRANTS.get(context.branch_role, frozenset())
        if context.branch_id is None:
            # A branch role's authority is held at the one branch its
            # assignment names; with no branch in the context there is
            # nothing for a branch-scoped permission to apply to. Written as
            # a scope filter rather than ``frozenset()`` so the rule survives
            # a future grant set that is not purely branch-scoped; today
            # ``_validate_grants`` makes the two identical.
            return frozenset(p for p in granted if PERMISSION_SCOPES[p] is not PermissionScope.BRANCH)
        return granted
    # No membership role: no permission. This is D-AUTH-02's "no broader
    # global-role fallback", and it is why every context
    # ``auth_context_for_user`` builds now holds nothing.
    return frozenset()


def has_permission(context: AuthContext | None, permission: Permission) -> bool:
    """True only if ``context`` is a real, eligible ``AuthContext`` and
    ``permission`` is a ``Permission`` member it holds. Everything else --
    no context, an unknown identifier, a raw string (even one spelled like a
    real permission), an inactive or pending-staff account -- is False."""
    if not isinstance(permission, Permission):
        return False
    return permission in permissions_for(context)


# --- enforcement -----------------------------------------------------------------------------------


class PermissionDenied(Exception):
    """Raised by ``require_permission``. Deliberately **not** a
    ``ValidationError``: routes catch those and flash-and-redirect, which
    would make a denial look like an ordinary business-rule refusal."""

    message = "You do not have permission to do that."

    def __init__(self, permission: Any) -> None:
        super().__init__(self.message)
        self.permission = permission


def require_permission(context: AuthContext | None, permission: Permission) -> None:
    """For services: return normally if allowed, else raise
    ``PermissionDenied``."""
    if not has_permission(context, permission):
        raise PermissionDenied(permission)


def permission_required(permission: Permission) -> Callable[[Callable], Callable]:
    """The route gate (AUTH-008): an anonymous (or signed-out-by-the-gate)
    request gets the login redirect / JSON 401, exactly as ``require_role``
    answers; a signed-in account is authorized from its **resolved
    membership context** (``app.services.access.authorize``) and gets the
    HTML / JSON 403 without the permission.

    A workforce account whose context is missing, revoked or inconsistent
    raises ``WorkforceContextError``, which the application answers with the
    D-AUTH-04 403 (AUTH-010) -- fail closed, never a fallback to
    ``users.role``. The same ``authorize`` is what services call (AUTH-009),
    so a route and the service behind it cannot disagree.

    An identifier that is not a ``Permission`` is a programming error,
    refused when the route is defined rather than denied at runtime."""
    if not isinstance(permission, Permission):
        raise TypeError(f"permission_required needs a Permission, not {permission!r}")

    def decorator(view: Callable) -> Callable:
        @wraps(view)
        def wrapped(*args, **kwargs):
            user = get_current_user()
            if user is None:
                return _unauthorized()
            # Imported here: app.services.access imports this module.
            from app.services.access import authorize

            try:
                authorize(user, permission)
            except PermissionDenied:
                return _forbidden()
            return view(*args, **kwargs)

        wrapped.required_permission = permission       # introspected by the route-coverage tests
        return wrapped

    return decorator

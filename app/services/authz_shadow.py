"""Workforce authorization shadow mode (O3.6, AUTH-011 / D-AUTH-05).

**The existing authorization system stays authoritative.** Every route is
still gated by ``require_role`` reading ``users.role``; this module computes
what the approved O3.5 membership-role policy *would* have answered, compares
the two, and records only the disagreements. It never grants, never denies,
never changes a response, and never writes anything but its own audit row.

How a decision is reached, for one request:

1. ``require_role`` has already computed the authoritative answer and already
   loaded the account (``get_current_user()``). Nothing is re-read for it.
2. ``ROUTE_PERMISSIONS`` maps this request's ``"METHOD /rule"`` to the one
   permission the route would enforce (``HEAD`` through the rule's ``GET``
   entry, since Flask dispatches it to the same view). A request with no
   mapping -- every customer, public and shared-account route -- is not
   shadowed at all.
3. ``app.services.auth_context.resolve_auth_context`` resolves the account's
   membership-aware context (two column-only SELECTs, read-only). Any state
   it refuses -- missing, revoked, ambiguous or inconsistent membership,
   wrong organization or branch, unreadable rows -- is a **fail-closed deny**
   carrying the resolver's own code, not an error.
4. The permission is answered from the approved policy in
   ``app/utils/role_matrix.py``, by the account's **membership role alone**:
   an organization role answers through ``ORGANIZATION_ROLE_POLICY``, a
   branch role through ``BRANCH_ROLE_POLICY``. Compatibility grants are
   **not** consulted and **not** unioned in (D-AUTH-02), which is what keeps
   a Branch Manager from reaching an Admin-only permission such as
   ``refunds.create`` through a global-role fallback.
5. Agreement is silent. A disagreement writes one ``authz_shadow_disagreement``
   audit row. An internal error writes none and is logged.

What this module deliberately does **not** do:

- **It does not enforce** -- meaning *this module* reaches no decision: the
  shadow answer is compared, recorded and then discarded, and ``require_role``
  decides on ``users.role`` alone (AUTH-008, still off).

  *Corrected 2026-11-22:* this bullet used to add that the role grant maps
  "stay empty" and ``permissions_for()`` "is untouched". Both were true at
  O3.6 and stopped being true when AUTH-007 and AUTH-009 landed -- the maps
  are populated and service-level ``authorize()`` decides from them. Route
  enforcement being off is a narrower claim than the one this bullet made,
  and it is the accurate one. ``tests/test_o3_enforcement_state.py`` pins
  both halves.
- **It does not apply R1-R3 or R5.** Those restrictions are
  ``Enforcement.NOT_ENFORCED`` metadata in the policy, and turning them into
  decisions is AUTH-012 / AUTH-013, not this milestone. The target account id
  and the resolved role's discount cap are *recorded* on the decision so the
  disagreement log already carries what that work will need; neither changes
  the shadow answer.
- **It does not enforce for an Owner or a Manager either.** Since AUTH-006
  the resolver *does* recognize both from the database, so a request from one
  reaches ``decide()`` with a real ``owner`` or ``manager`` membership role
  and is answered from that role's policy. Nothing else changed: the
  authoritative gate is still ``require_role`` on ``users.role``, which lists
  only STAFF and ADMIN, so an Owner or Manager is **refused** the route while
  the policy would allow it -- a genuine disagreement, recorded on every
  workforce route such an account touches. That is the evidence D-AUTH-05
  asks for before enforcement, not a defect; granting those roles anything is
  AUTH-007/AUTH-008.

Audit content. The row names the permission, the route, both answers, the
reason code, and the organization, branch, membership-role and target
context. It carries no username, email, password, token, session value or
request body -- ``record_event`` refuses the sensitive key names outright,
and nothing here goes near them.
"""

from __future__ import annotations

import dataclasses
import logging
from typing import Mapping

from types import MappingProxyType

from app.extensions import db
from app.models.audit_log import AuditEvent
from app.models.organization import BranchRole, OrganizationRole
from app.models.user import Role, User
from app.services.audit import record_event
from app.services.auth_context import WorkforceContextError, resolve_auth_context
from app.utils.permissions import (
    PERMISSION_SCOPES,
    AuthContext,
    Permission,
    PermissionScope,
)
from app.utils.role_matrix import (
    BRANCH_ROLE_POLICY,
    ORGANIZATION_ROLE_POLICY,
    TARGET_SENSITIVE_PERMISSIONS,
)

logger = logging.getLogger(__name__)

P = Permission

# The permission each workforce route would enforce -- the 83 (method, rule)
# pairs (54 until 2026-11-22, 74 until the QR table-ordering routes on
# 2026-12-19; tests/test_o3_enforcement_state.py pins this count)
# pairs gated by require_role(STAFF, ADMIN) or require_role(ADMIN), keyed the
# way Flask reports them at request time ("METHOD /rule").
#
# tests/test_authz_shadow.py pins this against tests/test_permissions.py's
# independently written ROUTE_PERMISSION, and tests/test_permissions.py pins
# that one against the O3.1 route baseline, so neither can drift alone.
ROUTE_PERMISSIONS: Mapping[str, Permission] = MappingProxyType({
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
    # QR table ordering (2026-12-19): a table's QR codes are table management;
    # whether guests may order at all is an operating setting.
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
})

# Denial and failure reasons. Codes, not prose: they are what an investigator
# groups a disagreement log by, and they never reach a user.
REASON_ALLOWED = "allowed"
REASON_NOT_WORKFORCE = "not_workforce"          # a customer account
REASON_INELIGIBLE = "ineligible"                # inactive, or staff awaiting approval
REASON_NO_MEMBERSHIP_ROLE = "no_membership_role"
REASON_MISSING_BRANCH = "missing_branch"        # branch-scoped permission, no branch context
REASON_DENIED_BY_POLICY = "denied_by_policy"
REASON_CONTEXT_PREFIX = "context_"              # + the resolver's own code


@dataclasses.dataclass(frozen=True, slots=True)
class ShadowDecision:
    """What the new policy would have answered, and why. A plain record: it
    is compared, optionally logged, and discarded."""

    allowed: bool
    permission: Permission
    reason: str
    actor_id: int
    global_role: Role
    organization_id: int | None = None
    branch_id: int | None = None
    organization_role: OrganizationRole | None = None
    branch_role: BranchRole | None = None
    target_user_id: int | None = None
    discount_cap: str | None = None

    @property
    def membership_role(self) -> str | None:
        """The role the decision was actually taken on."""
        role = self.organization_role or self.branch_role
        return None if role is None else role.value


def _policy_for(context: AuthContext):
    """The one role policy that answers for this context.

    The organization role answers when the account holds one (Owner, Admin);
    otherwise the branch role does (Manager, Staff). Each policy classifies
    every permission, so exactly one lookup decides -- no union, no fallback
    to the global role, and no second chance for a role the first policy
    denied."""
    if context.organization_role is not None:
        return ORGANIZATION_ROLE_POLICY[context.organization_role]
    if context.branch_role is not None:
        return BRANCH_ROLE_POLICY[context.branch_role]
    return None


def decide(context: AuthContext, permission: Permission, *,
           target_user_id: int | None = None) -> ShadowDecision:
    """Answer ``permission`` for ``context`` under the approved policy.

    Pure: no database access, no logging, no audit row. Fails closed on any
    context it cannot answer from a membership role."""
    def decision(allowed: bool, reason: str, *, cap: str | None = None) -> ShadowDecision:
        return ShadowDecision(
            allowed=allowed, permission=permission, reason=reason,
            actor_id=context.user_id, global_role=context.global_role,
            organization_id=context.organization_id, branch_id=context.branch_id,
            organization_role=context.organization_role, branch_role=context.branch_role,
            target_user_id=target_user_id if permission in TARGET_SENSITIVE_PERMISSIONS else None,
            discount_cap=cap)

    if context.global_role is Role.CUSTOMER:
        # Customers are not workforce and hold no permission; ownership
        # checks govern them (O3.5). Not an anomaly, just a deny.
        return decision(False, REASON_NOT_WORKFORCE)
    if not context.is_eligible:
        return decision(False, REASON_INELIGIBLE)

    policy = _policy_for(context)
    if policy is None:
        return decision(False, REASON_NO_MEMBERSHIP_ROLE)
    if (PERMISSION_SCOPES[permission] is PermissionScope.BRANCH
            and context.branch_id is None and context.organization_role is None):
        # A branch-scoped permission held through a branch role needs the
        # branch it applies to. An organization role carries organization-wide
        # authority and is answered without one.
        return decision(False, REASON_MISSING_BRANCH)

    allowed = permission in policy.allowed
    return decision(allowed, REASON_ALLOWED if allowed else REASON_DENIED_BY_POLICY,
                    cap=policy.discount_cap.value)


def evaluate(user: User, permission: Permission, *,
             target_user_id: int | None = None) -> ShadowDecision:
    """Resolve ``user``'s membership context and answer ``permission``.

    A context the O3.4 resolver refuses is a deny carrying its code, because
    an untrusted workforce state must fail closed in the new policy -- the
    same direction the resolver itself takes."""
    try:
        context = resolve_auth_context(user)
    except WorkforceContextError as exc:
        return ShadowDecision(
            allowed=False, permission=permission, reason=f"{REASON_CONTEXT_PREFIX}{exc.code}",
            actor_id=user.id, global_role=user.role,
            target_user_id=target_user_id if permission in TARGET_SENSITIVE_PERMISSIONS else None)
    return decide(context, permission, target_user_id=target_user_id)


def permission_for(route: str) -> Permission | None:
    """The permission a ``"METHOD /rule"`` route would enforce, or ``None``
    when it is not a workforce route (and so is not shadowed).

    ``HEAD`` is answered by the rule's ``GET`` entry (O3.6 review F2).
    Flask adds HEAD to every GET rule and dispatches it to the same view
    through the same ``require_role`` gate, but reports ``request.method``
    as ``"HEAD"``; without this, a HEAD request ran the view under the
    authoritative decision and was never shadowed -- a blind spot in the
    very evidence this module exists to collect. The map itself stays
    GET-keyed: one entry per route, no duplicated rows to drift apart."""
    permission = ROUTE_PERMISSIONS.get(route)
    if permission is None and route.startswith("HEAD "):
        return ROUTE_PERMISSIONS.get(f"GET {route[len('HEAD '):]}")
    return permission


def record_disagreement(decision: ShadowDecision, authoritative_allowed: bool, *, route: str,
                        ip_address: str | None = None, user_agent: str | None = None) -> None:
    """Write the one audit row a disagreement earns, and commit it.

    Called before the view body runs, with nothing else pending in the
    session, so this commit covers the audit row and nothing else."""
    record_event(
        AuditEvent.AUTHZ_SHADOW_DISAGREEMENT,
        # The *authoritative* decision stood, so nothing failed from the
        # user's side; success records that this is an observation, not a
        # refusal. The payload carries which way the two answers differed.
        success=True,
        user_id=decision.actor_id,
        ip_address=ip_address,
        user_agent=user_agent,
        metadata={
            "permission": decision.permission.value,
            "route": route,
            "authoritative_allowed": authoritative_allowed,
            "shadow_allowed": decision.allowed,
            "reason": decision.reason,
            "global_role": decision.global_role.value,
            "membership_role": decision.membership_role,
            "organization_id": decision.organization_id,
            "branch_id": decision.branch_id,
            "target_user_id": decision.target_user_id,
            "discount_cap": decision.discount_cap,
        },
        commit=True,
    )


def shadow_check(user: User, authoritative_allowed: bool, *, route: str,
                 target_user_id: int | None = None, ip_address: str | None = None,
                 user_agent: str | None = None) -> ShadowDecision | None:
    """Shadow-evaluate one authorization decision and record a disagreement.

    Takes plain values, never a Flask request (see app/services/__init__.py):
    ``route`` is ``"METHOD /rule"``, and the caller supplies the request
    detail it already has. Returns the decision for tests and callers that
    want it; the return value has no effect on authorization. **Nothing it
    does may change the authoritative outcome**, so every failure inside -- a
    missing route mapping, a policy lookup error, an unwritable audit row --
    is swallowed and logged rather than raised."""
    try:
        permission = permission_for(route)
        if permission is None:
            return None
        decision = evaluate(user, permission, target_user_id=target_user_id)
        if decision.allowed != authoritative_allowed:
            record_disagreement(decision, authoritative_allowed, route=route,
                                ip_address=ip_address, user_agent=user_agent)
        return decision
    except Exception:            # noqa: BLE001 -- deliberately total: see the docstring
        # A failed audit commit leaves the session needing a rollback, and the
        # view that runs next would inherit it. Clearing it here is what keeps
        # a shadow failure invisible to the request. The rollback discards
        # only this function's own work: the view body has not run yet.
        try:
            db.session.rollback()
        except Exception:        # noqa: BLE001 -- a broken session must not escape either
            logger.warning("Could not roll back after a failed shadow evaluation", exc_info=True)
        # No identifiers beyond the account id, and no exception message in
        # the audit trail: this is an operator-facing application log.
        logger.warning("Authorization shadow evaluation failed for user_id=%s",
                       getattr(user, "id", None), exc_info=True)
        return None

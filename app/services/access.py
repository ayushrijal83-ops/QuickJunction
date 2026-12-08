"""Service-level workforce authorization (DC1: AUTH-008, AUTH-009).

One way to ask "may this account do that?", used by route decorators and by
services alike, so a route and the service behind it can never disagree:

- ``context_for(actor)`` -- the account's **resolved** membership context
  (``app/services/auth_context.py``: O3.4 + AUTH-006). Raises
  ``WorkforceContextError`` when an eligible workforce account's context is
  missing, revoked or inconsistent; the application answers that with the
  D-AUTH-04 403 (``app/utils/errors.py``, AUTH-010).
- ``authorize(actor, permission)`` -- the context, or ``PermissionDenied``.
  Permissions come from the membership role alone (AUTH-007, D-AUTH-02):
  never from ``users.role``, never a fallback.
- ``holds(actor, permission)`` -- the same answer as a bool, for templates
  and navigation; a broken context is simply "no".

**Why services check again** (D-AUTH-03, D-AUTH-11): the route gate is the
first line; the service is the second, so a route bypass -- a new caller, a
CLI path, a future API -- still cannot act without the permission.
``PermissionDenied`` is deliberately not a ``ValidationError``: a denial must
never be absorbed into a flash-and-redirect as if it were a business rule.
The application maps it to a 403.

Resolution is memoised **per request** (in the WSGI environ, not ``g``,
which tests share across requests) because a route gate and the service it
calls resolve the same account; outside a request every call resolves fresh.
"""

from __future__ import annotations

from flask import has_request_context, request

from app.models.user import User
from app.services.auth_context import WorkforceContextError, resolve_auth_context
from app.utils.permissions import AuthContext, Permission, PermissionDenied, has_permission

_ENVIRON_KEY = "quickjunction.auth_contexts"


def context_for(actor: User | None) -> AuthContext:
    """The resolved context for ``actor``. ``PermissionDenied`` for no actor."""
    if not isinstance(actor, User):
        raise PermissionDenied(None)
    if not has_request_context():
        return resolve_auth_context(actor)
    cache = request.environ.setdefault(_ENVIRON_KEY, {})
    context = cache.get(actor.id)
    if context is None:
        context = resolve_auth_context(actor)
        cache[actor.id] = context
    return context


def forget(actor: User | None) -> None:
    """Drop the memoised context for ``actor`` -- after a change to that
    account's own membership inside the same request."""
    if has_request_context() and actor is not None:
        request.environ.get(_ENVIRON_KEY, {}).pop(getattr(actor, "id", None), None)


def authorize(actor: User | None, permission: Permission) -> AuthContext:
    """Return ``actor``'s context if it holds ``permission``; otherwise raise
    ``PermissionDenied`` (or ``WorkforceContextError`` for a broken workforce
    context). Fails closed for every input it cannot vouch for."""
    if not isinstance(permission, Permission):
        raise PermissionDenied(permission)
    context = context_for(actor)
    if not has_permission(context, permission):
        raise PermissionDenied(permission)
    return context


def authorize_actor(actor: User | None, permission: Permission) -> AuthContext | None:
    """For services that are also called by trusted in-process system code
    -- the CLI, ``scripts/seed_demo.py``, migrations, test fixtures -- which
    have no account to act as.

    ``actor=None`` means *system* and is accepted **only outside an HTTP
    request**. Inside a request it is refused: every request has a signed-in
    account, so a route that forgot to pass its user fails closed instead of
    silently acting as the system. Any account given is authorized exactly
    as ``authorize`` does."""
    if actor is None:
        if has_request_context():
            raise PermissionDenied(permission)
        return None
    return authorize(actor, permission)


# --- AUTH-012: target-aware restrictions R1-R3, and D-AUTH-09 self rules ---------------------

# The four permissions through which one workforce member acts on another
# account or membership (the same set the O3.5 policy names). A restriction
# that covered fewer could be bypassed through the others.
TARGET_SENSITIVE = frozenset({
    Permission.ACCOUNTS_MANAGE,
    Permission.ORGANIZATION_ADMINS_MANAGE,
    Permission.ORGANIZATION_MEMBERS_MANAGE,
    Permission.BRANCH_MEMBERS_MANAGE,
})


def _holds_owner_role(user: User) -> bool:
    """Whether ``user`` is an Owner -- by its global role *or* any stored
    owner membership. Either signal is enough: a target is protected if
    there is any doubt (fail closed in the target's favour)."""
    from sqlalchemy import select

    from app.extensions import db
    from app.models.organization import OrganizationMembership, OrganizationRole
    from app.models.user import Role

    if user.role is Role.OWNER:
        return True
    return db.session.execute(
        select(OrganizationMembership.id).where(OrganizationMembership.user_id == user.id,
                                                OrganizationMembership.organization_role == OrganizationRole.OWNER)
    ).first() is not None


def _holds_admin_role(user: User) -> bool:
    from sqlalchemy import select

    from app.extensions import db
    from app.models.organization import OrganizationMembership, OrganizationRole
    from app.models.user import Role

    if user.role is Role.ADMIN:
        return True
    return db.session.execute(
        select(OrganizationMembership.id).where(OrganizationMembership.user_id == user.id,
                                                OrganizationMembership.organization_role == OrganizationRole.ADMIN)
    ).first() is not None


def owner_exists() -> bool:
    """Whether the organization has an Owner who still holds the authority:
    an active owner membership on an active account (R2/R3's condition)."""
    from sqlalchemy import select

    from app.extensions import db
    from app.models.organization import OrganizationMembership, OrganizationRole

    return db.session.execute(
        select(OrganizationMembership.id).join(User, User.id == OrganizationMembership.user_id).where(
            OrganizationMembership.organization_role == OrganizationRole.OWNER,
            OrganizationMembership.status == "active",
            User.is_active.is_(True))
    ).first() is not None


class TargetRefused(PermissionDenied):
    """A target-aware restriction (R1-R3) or a self rule (D-AUTH-09) refused
    an action the actor's static permission would otherwise allow. ``rule``
    names which, for the log; the user sees the ordinary refusal."""

    def __init__(self, permission: Permission, rule: str) -> None:
        super().__init__(permission)
        self.rule = rule


def authorize_target(actor: User | None, permission: Permission, target: User) -> AuthContext:
    """``authorize`` plus the approved target-aware rules (D-AUTH-03
    direction, enforced in the service layer; D-AUTH-09):

    - **self**: no one uses a target-sensitive permission on their own
      account or membership -- an Admin may not manage themselves, and the
      Owner may not remove, deactivate, demote or revoke their own Owner
      authority (ownership transfer stays CLI-only, AUTH-014);
    - **R1**: an Organization Admin may never act on the Owner;
    - **R2**: an Admin may act on another Admin only while no Owner exists;
    - **R3**: once an Owner exists, only the Owner manages Admin targets.

    Only the four target-sensitive permissions carry a target rule; any
    other permission is ``authorize`` unchanged. Fails closed: the target
    counts as an Owner or Admin if *either* its global role or a stored
    membership role says so."""
    context = authorize(actor, permission)
    if permission not in TARGET_SENSITIVE:
        return context
    if not isinstance(target, User):
        raise TargetRefused(permission, "no_target")
    if target.id == actor.id:
        raise TargetRefused(permission, "self")
    from app.models.organization import OrganizationRole

    actor_is_owner = context.organization_role is OrganizationRole.OWNER
    if actor_is_owner:
        return context
    if _holds_owner_role(target):
        raise TargetRefused(permission, "R1_admin_cannot_act_on_owner")
    if _holds_admin_role(target) and owner_exists():
        raise TargetRefused(permission, "R3_only_owner_manages_admins")
    return context                              # R2: no Owner exists, Admin on Admin allowed


def holds(actor: User | None, permission: Permission) -> bool:
    """``authorize`` as a bool: any refusal, including a broken context, is
    ``False``. For navigation and display decisions only -- never as the gate
    itself, which must raise so the refusal is answered and logged."""
    try:
        authorize(actor, permission)
    except (PermissionDenied, WorkforceContextError):
        return False
    return True

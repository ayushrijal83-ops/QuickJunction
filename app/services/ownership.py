"""Organization Owner designation, transfer and recovery (DC1: AUTH-014,
AUTH-015; D-AUTH-06, approved 2026-11-17).

**CLI-only.** No route imports this module (pinned by
tests/test_ownership.py); the only callers are the ``flask owner ...``
commands in ``app/cli.py``, which run on the restaurant's own server --
the "trusted local-server access" D-AUTH-06 requires.

The approved rules, each enforced here:

- **At most one Owner per organization.** Checked before writing, and
  enforced by the database regardless (the Owner slot unique index,
  migration 6c2d9e4f7a13).
- **Designation** requires an existing *active, eligible Admin* with a
  valid membership, and no current Owner.
- **Transfer** is atomic and explicitly confirmed: the current Owner becomes
  an Admin and the new Owner -- again an active, eligible Admin -- becomes
  the Owner in one transaction, or nothing changes.
- **Recovery** (the Owner account is lost, deactivated, or its holder has
  left) moves Owner authority to an existing eligible Admin whatever the
  current Owner's state; the former Owner is demoted to Admin. **If no
  eligible Admin exists, it stops** and says supervised recovery is required
  -- it never creates an account or bypasses eligibility.
- **Recorded:** previous Owner, new Owner, operator, timestamp and reason,
  in one audit row committed with the change.

An Owner is the pair "global role ``owner``" + "membership role ``owner``"
(AUTH-006); both change together, or the account would fail its own
resolution (``role_mismatch``). Sessions are not ended: authority is
re-resolved from the database on every request (AUTH-008), so the change
takes effect on the next request by itself.
"""

from __future__ import annotations

from dataclasses import dataclass

import sqlalchemy as sa

from app.extensions import db
from app.models.audit_log import AuditEvent
from app.models.organization import OrganizationMembership, OrganizationRole
from app.models.user import Role, User
from app.services.audit import record_event
from app.services.auth_context import WorkforceContextError, resolve_auth_context
from app.services.errors import ValidationError
from app.services.organization import local_organization_and_branch

MAX_REASON = 255
MAX_OPERATOR = 80


class OwnershipError(ValidationError):
    pass


def _fail(message: str):
    db.session.rollback()
    raise OwnershipError({"owner": [message]})


@dataclass(frozen=True)
class OwnershipChange:
    event: AuditEvent
    previous_owner: str | None
    new_owner: str


def current_owner() -> User | None:
    """The account holding the organization's owner membership, in any
    state (the slot is unique whatever the status), or ``None``."""
    organization, _ = local_organization_and_branch()
    return db.session.execute(
        sa.select(User).join(OrganizationMembership, OrganizationMembership.user_id == User.id).where(
            OrganizationMembership.organization_id == organization.id,
            OrganizationMembership.organization_role == OrganizationRole.OWNER)
    ).scalar_one_or_none()


def eligible_admins() -> list[User]:
    """Admins who could take ownership: active, eligible, and resolving to a
    valid Organization Admin context."""
    admins = db.session.execute(
        sa.select(User).where(User.role == Role.ADMIN, User.is_active.is_(True)).order_by(User.username)
    ).scalars().all()
    return [a for a in admins if _is_eligible_admin(a)]


def _is_eligible_admin(user: User) -> bool:
    if user.role is not Role.ADMIN or not user.is_active:
        return False
    try:
        context = resolve_auth_context(user)
    except WorkforceContextError:
        return False
    return context.is_eligible and context.organization_role is OrganizationRole.ADMIN


def _clean(reason: str | None, operator: str | None) -> tuple[str, str]:
    reason = (reason or "").strip()
    operator = (operator or "").strip()
    if not reason:
        _fail("A reason is required.")
    if len(reason) > MAX_REASON:
        _fail(f"Keep the reason under {MAX_REASON} characters.")
    if not operator:
        _fail("Name the operator carrying this out.")
    if len(operator) > MAX_OPERATOR:
        _fail(f"Keep the operator name under {MAX_OPERATOR} characters.")
    return reason, operator


def _admin_named(username: str) -> User:
    user = db.session.execute(sa.select(User).where(User.username == (username or "").strip())).scalar_one_or_none()
    if user is None:
        _fail(f"No account named {username!r}.")
    if not _is_eligible_admin(user):
        _fail(f"{user.username} is not an active, eligible Organization Admin with a valid membership; "
              "only such an Admin can become the Owner.")
    return user


def _membership(user: User) -> OrganizationMembership:
    return db.session.execute(
        sa.select(OrganizationMembership).where(OrganizationMembership.user_id == user.id)
    ).scalar_one()


def _set_role(user: User, role: Role, organization_role: OrganizationRole) -> None:
    user.role = role
    _membership(user).organization_role = organization_role
    db.session.flush()        # the Owner slot index is checked per statement: demote before promote


def _record(event: AuditEvent, previous: User | None, new: User, operator: str, reason: str) -> None:
    record_event(event, success=True, user_id=None, metadata={
        "previous_owner_user_id": previous.id if previous else None,
        "previous_owner_username": previous.username if previous else None,
        "new_owner_user_id": new.id,
        "new_owner_username": new.username,
        "operator": operator,
        "reason": reason,
        "channel": "cli",
    })


def designate_owner(username: str, *, operator: str, reason: str) -> OwnershipChange:
    """Make an eligible Admin the organization's first Owner."""
    reason, operator = _clean(reason, operator)
    existing = current_owner()
    if existing is not None:
        _fail(f"The organization already has an Owner ({existing.username}). Use transfer or recovery.")
    new = _admin_named(username)
    _set_role(new, Role.OWNER, OrganizationRole.OWNER)
    _record(AuditEvent.OWNER_DESIGNATED, None, new, operator, reason)
    db.session.commit()
    return OwnershipChange(AuditEvent.OWNER_DESIGNATED, None, new.username)


def transfer_ownership(username: str, *, operator: str, reason: str, confirm: str) -> OwnershipChange:
    """Hand ownership from the current, active Owner to an eligible Admin.
    ``confirm`` must equal the new Owner's username (explicit confirmation)."""
    reason, operator = _clean(reason, operator)
    previous = current_owner()
    if previous is None:
        _fail("The organization has no Owner to transfer from. Use designate.")
    if not previous.is_active:
        _fail(f"The current Owner ({previous.username}) is deactivated. Use recovery.")
    new = _admin_named(username)
    if (confirm or "").strip() != new.username:
        _fail("Confirmation does not match the new Owner's username. Nothing was changed.")
    _set_role(previous, Role.ADMIN, OrganizationRole.ADMIN)
    _set_role(new, Role.OWNER, OrganizationRole.OWNER)
    _record(AuditEvent.OWNER_TRANSFERRED, previous, new, operator, reason)
    db.session.commit()
    return OwnershipChange(AuditEvent.OWNER_TRANSFERRED, previous.username, new.username)


def recover_ownership(username: str, *, operator: str, reason: str, confirm: str) -> OwnershipChange:
    """Move Owner authority to an eligible Admin when the Owner cannot act --
    whatever the current Owner's state. Stops if no eligible Admin exists."""
    reason, operator = _clean(reason, operator)
    if not eligible_admins():
        _fail("No eligible Organization Admin exists. Supervised recovery is required; nothing was changed.")
    previous = current_owner()
    new = _admin_named(username)
    if (confirm or "").strip() != new.username:
        _fail("Confirmation does not match the new Owner's username. Nothing was changed.")
    if previous is not None:
        _set_role(previous, Role.ADMIN, OrganizationRole.ADMIN)
    _set_role(new, Role.OWNER, OrganizationRole.OWNER)
    _record(AuditEvent.OWNER_RECOVERED, previous, new, operator, reason)
    db.session.commit()
    return OwnershipChange(AuditEvent.OWNER_RECOVERED, previous.username if previous else None, new.username)

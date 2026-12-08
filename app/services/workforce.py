"""Workforce role management (DC1: AUTH-016, AUTH-017, ADMIN-006;
D-AUTH-07, approved 2026-11-17).

An authorized Owner or Admin changes a workforce member's role among
**Staff, Branch Manager and Organization Admin** -- the Owner role is never
reachable here (CLI only, ``app/services/ownership.py``), and customers are
never workforce.

What a role change touches, in one transaction with its audit row:

- ``users.role`` (the account type, D-AUTH-01);
- the membership's ``organization_role`` and every assignment's
  ``branch_role``, set by the same rule account creation uses
  (``organization_role_for`` / ``branch_role_for``) -- so the account always
  resolves afterwards (AUTH-006) and never sits in a ``role_mismatch``.

Authorization (D-AUTH-07, D-AUTH-03):

- changing a role to or from **Admin** is ``organization.admins.manage``;
- **Staff <-> Manager** is ``branch.members.manage``;
- both obey the target rules R1-R3 and D-AUTH-09 (no self-promotion, no
  action on the Owner, Admin targets only while no Owner exists or by the
  Owner), through ``app.services.access.authorize_target``.

Safety rules carried over from account management: the last active Admin
cannot be demoted unless an Owner holds the organization, and a member must
hold an active membership to be re-roled (revoked access is reinstated
first, on purpose, as its own audited step).
"""

from __future__ import annotations

import sqlalchemy as sa

from app.extensions import db
from app.models.audit_log import AuditEvent
from app.models.organization import BranchAssignment, OrganizationMembership
from app.models.user import Role, User
from app.services.access import authorize_target, owner_exists
from app.services.audit import record_event
from app.services.errors import ValidationError
from app.services.organization import branch_role_for, organization_role_for
from app.utils.permissions import Permission

ASSIGNABLE_ROLES = (Role.STAFF, Role.MANAGER, Role.ADMIN)


class WorkforceError(ValidationError):
    pass


def _fail(message: str):
    db.session.rollback()
    raise WorkforceError({"role": [message]})


def permission_for_change(old: Role, new: Role) -> Permission:
    if Role.ADMIN in (old, new):
        return Permission.ORGANIZATION_ADMINS_MANAGE
    return Permission.BRANCH_MEMBERS_MANAGE


def allowed_targets(old: Role) -> tuple[Role, ...]:
    """The roles a member holding ``old`` may be moved to here."""
    if old not in ASSIGNABLE_ROLES:
        return ()
    return tuple(r for r in ASSIGNABLE_ROLES if r is not old)


def change_role(target: User, raw_new_role, *, actor: User) -> bool:
    """Move ``target`` to ``raw_new_role``. Returns False when it already
    holds it (nothing written). Raises ``PermissionDenied`` / ``TargetRefused``
    for an actor without the authority, ``WorkforceError`` for a rule."""
    try:
        new = Role(raw_new_role)
    except ValueError:
        _fail("Unknown role.")
    old = target.role
    if old not in ASSIGNABLE_ROLES or new not in ASSIGNABLE_ROLES:
        # Authorize first anyway, so an unauthorized caller learns nothing
        # about the target beyond the refusal.
        authorize_target(actor, Permission.ORGANIZATION_ADMINS_MANAGE, target)
        _fail("Only Staff, Branch Manager and Organization Admin roles are assigned here. "
              "The Owner is designated on the server's command line.")
    authorize_target(actor, permission_for_change(old, new), target)
    if new is old:
        db.session.rollback()
        return False

    membership = db.session.execute(
        sa.select(OrganizationMembership).where(OrganizationMembership.user_id == target.id).with_for_update()
    ).scalar_one_or_none()
    if membership is None or membership.status.value != "active":
        _fail(f"{target.username} has no active membership; reinstate it before changing the role.")
    # No "last active Admin" guard is needed here, and adding one would be
    # unreachable code. Demoting an Admin needs
    # ``organization.admins.manage``, which only an Owner or an Admin holds,
    # and D-AUTH-09 forbids acting on oneself -- so the only account that can
    # demote an Admin is a *different* Admin (who then remains) or the Owner
    # (who holds every authority and can promote a replacement). An
    # organization can therefore never be left with neither an Owner nor an
    # active Admin through this path. Deactivation is the other way to lose
    # the last Admin, and ``accounts.set_active`` guards that case itself.

    target.role = new
    if new is Role.STAFF:
        target.staff_approved = True       # a demotion must not leave the account awaiting approval
    membership.organization_role = organization_role_for(new)
    for assignment in db.session.execute(
            sa.select(BranchAssignment).where(BranchAssignment.membership_id == membership.id)).scalars():
        assignment.branch_role = branch_role_for(new)
    record_event(AuditEvent.WORKFORCE_ROLE_CHANGED, success=True, user_id=actor.id, metadata={
        "target_user_id": target.id, "from": old.value, "to": new.value,
        "membership_id": membership.id,
    })
    db.session.commit()
    return True

"""O3.3: stored organization and branch membership roles -- the services,
the database CHECKs, the consistency check and CLI, and the guarantee that a
stored role changes no one's access.

The fixed rule: an ADMIN's membership is ``admin`` and its assignments carry
no branch role; a STAFF member's membership has no organization role and its
assignments are ``staff``. Nothing writes ``owner`` or ``manager``.
Migration 9a3e6c1d7b54 is covered by tests/test_membership_roles_migration.py.
"""

from __future__ import annotations

import importlib

import pytest
import sqlalchemy as sa
from sqlalchemy.dialects import mysql as mysql_dialect
from sqlalchemy.dialects import sqlite as sqlite_dialect
from sqlalchemy.schema import CreateTable

from app.extensions import db as _db
from app.models import organization as org_models
from app.models.organization import BranchAssignment, BranchRole, OrganizationMembership, OrganizationRole
from app.models.user import Role, User
from app.services import organization as org
from app.services.accounts import invite_staff
from app.services.auth import RegistrationInput, create_admin
from app.utils import permissions
from app.utils.permissions import (
    BRANCH_ROLE_GRANTS, COMPATIBILITY_GRANTS, ORGANIZATION_ROLE_GRANTS, AuthContext, auth_context_for_user,
    permissions_for)
from tests.conftest import make_user, rejected_by_check_constraint

PASSWORD = "correct-horse-1"
_MIGRATION = importlib.import_module("migrations.versions.9a3e6c1d7b54_add_membership_roles")


@pytest.fixture
def boss(installation_identity):
    return make_user(enroll=False, username="boss", email="boss@example.com", password=PASSWORD, role=Role.ADMIN)


def _enroll(user, actor=None):
    _, branch = org.local_organization_and_branch()
    membership = org.add_member(user, actor=actor)
    assignment = org.assign_branch(membership, branch, actor=actor)
    return membership, assignment


def _roles(user):
    _db.session.rollback()
    membership = _db.session.execute(sa.select(OrganizationMembership).filter_by(user_id=user.id)).scalar_one()
    branch_roles = [a.branch_role for a in _db.session.execute(sa.select(BranchAssignment).filter_by(
        membership_id=membership.id)).scalars()]
    return membership.organization_role, branch_roles


# --- the enums: one class, two import paths --------------------------------------------------------


def test_role_enums_live_with_their_columns_and_keep_their_permissions_import():
    assert permissions.OrganizationRole is org_models.OrganizationRole is OrganizationRole
    assert permissions.BranchRole is org_models.BranchRole is BranchRole
    assert [r.value for r in OrganizationRole] == ["owner", "admin"]
    assert [r.value for r in BranchRole] == ["manager", "staff"]


def test_role_rule_maps_each_global_role():
    assert org.organization_role_for(Role.ADMIN) == OrganizationRole.ADMIN
    assert org.organization_role_for(Role.STAFF) is None
    assert org.branch_role_for(Role.STAFF) == BranchRole.STAFF
    assert org.branch_role_for(Role.ADMIN) is None  # no branch manager is inferred


# --- every creation path ---------------------------------------------------------------------------


def test_create_admin_stores_the_admin_role_for_a_pending_admin(installation_identity):
    admin = create_admin(RegistrationInput(username="newadmin", email="newadmin@example.com",
                                           password=PASSWORD, password_confirm=PASSWORD))
    assert admin.role == Role.ADMIN and admin.staff_approved is False  # create-admin leaves it false
    assert _roles(admin) == (OrganizationRole.ADMIN, [None])


def test_invite_staff_stores_the_staff_branch_role(boss):
    _enroll(boss)
    staff, _ = invite_staff(boss, "newcook", "newcook@example.com")
    assert staff.is_active is False  # invited: inactive until the code is redeemed
    assert _roles(staff) == (None, [BranchRole.STAFF])


def test_seed_demo_stores_roles(app, installation_identity, monkeypatch):
    import scripts.seed_demo as seed_demo

    monkeypatch.setattr(seed_demo, "create_app", lambda: app)  # never the .env database
    assert seed_demo.main() == 0
    _db.session.rollback()
    by_name = {u.username: u for u in _db.session.execute(sa.select(User)).scalars()}
    assert _roles(by_name["admin"]) == (OrganizationRole.ADMIN, [None])
    assert _roles(by_name["staff"]) == (None, [BranchRole.STAFF])


@pytest.mark.parametrize("role, approved, active, expected", [
    (Role.ADMIN, True, True, (OrganizationRole.ADMIN, [None])),
    (Role.ADMIN, False, True, (OrganizationRole.ADMIN, [None])),     # pending admin
    (Role.ADMIN, False, False, (OrganizationRole.ADMIN, [None])),    # inactive admin
    (Role.STAFF, True, True, (None, [BranchRole.STAFF])),
    (Role.STAFF, False, True, (None, [BranchRole.STAFF])),           # pending staff
    (Role.STAFF, True, False, (None, [BranchRole.STAFF])),           # inactive staff
])
def test_add_member_and_assign_branch_derive_the_role(boss, role, approved, active, expected):
    user = make_user(enroll=False, username="member1", email="member1@example.com", role=role, staff_approved=approved,
                     is_active=active)
    _enroll(boss)              # DC1: the acting admin holds a real membership (AUTH-009 authorizes it)
    _enroll(user, actor=boss)
    assert _roles(user) == expected


def test_reinstating_keeps_the_stored_roles(boss):
    cook = make_user(enroll=False, username="cook", email="cook@example.com", role=Role.STAFF)
    for user in (boss, cook):
        membership, assignment = _enroll(user)
        before = _roles(user)
        org.revoke_membership(membership)
        assert _roles(user) == before  # revocation keeps the role on both rows
        org.reinstate_membership(membership)
        org.reinstate_assignment(assignment)
        assert _roles(user) == before


def test_no_path_writes_owner_or_manager(boss):
    _enroll(boss)
    invite_staff(boss, "newcook", "newcook@example.com")
    create_admin(RegistrationInput(username="second", email="second@example.com", password=PASSWORD,
                                   password_confirm=PASSWORD))
    _db.session.rollback()
    assert _db.session.scalar(sa.select(sa.func.count()).select_from(OrganizationMembership).where(
        OrganizationMembership.organization_role == OrganizationRole.OWNER)) == 0
    assert _db.session.scalar(sa.select(sa.func.count()).select_from(BranchAssignment).where(
        BranchAssignment.branch_role == BranchRole.MANAGER)) == 0


# --- database CHECKs --------------------------------------------------------------------------------


@pytest.mark.parametrize("table, column, value", [
    ("organization_memberships", "organization_role", "manager"),
    ("organization_memberships", "organization_role", "staff"),
    ("organization_memberships", "organization_role", "Admin"),
    ("organization_memberships", "organization_role", "ADMIN"),
    ("organization_memberships", "organization_role", "admin "),       # trailing space (PAD SPACE collations)
    ("organization_memberships", "organization_role", "ádmin"),   # accent (accent-insensitive collations)
    ("organization_memberships", "organization_role", ""),
    ("branch_assignments", "branch_role", "admin"),
    ("branch_assignments", "branch_role", "owner"),
    ("branch_assignments", "branch_role", "Staff"),
    ("branch_assignments", "branch_role", "STAFF"),
    ("branch_assignments", "branch_role", "staff "),
    ("branch_assignments", "branch_role", "stáff"),
    ("branch_assignments", "branch_role", ""),
])
def test_role_checks_reject_values_outside_their_allow_list(boss, table, column, value):
    """The same exact-value policy on SQLite and on MySQL (whose collations
    would otherwise accept case, accent and trailing-space variants)."""
    _enroll(boss)
    with rejected_by_check_constraint():
        _db.session.execute(sa.text(f"UPDATE {table} SET {column} = :v"), {"v": value})
    _db.session.rollback()


@pytest.mark.parametrize("table, column, values", [
    ("organization_memberships", "organization_role", ("owner", "admin", None)),
    ("branch_assignments", "branch_role", ("manager", "staff", None)),
])
def test_role_checks_accept_their_values_and_null(boss, table, column, values):
    """The database allows 'owner' and 'manager' (D4); only the application
    never writes them. Rolled back each time."""
    _enroll(boss)
    for value in values:
        _db.session.execute(sa.text(f"UPDATE {table} SET {column} = :v"), {"v": value})
        assert _db.session.execute(sa.text(f"SELECT {column} FROM {table}")).scalar() == value
        _db.session.rollback()


@pytest.mark.parametrize("dialect", [sqlite_dialect.dialect(), mysql_dialect.dialect()], ids=["sqlite", "mysql"])
def test_model_and_migration_emit_the_same_exact_value_check_per_dialect(dialect):
    """Each dialect gets exactly one CHECK per role column, with the same
    text the migration adds for that dialect: ``col IN (...)`` on SQLite,
    ``CAST(col AS BINARY) IN (...)`` on MySQL. Compiled offline, so both
    dialects are checked on every backend."""
    for model, rc in ((OrganizationMembership, _MIGRATION.ORGANIZATION_ROLE),
                      (BranchAssignment, _MIGRATION.BRANCH_ROLE)):
        ddl = str(CreateTable(model.__table__).compile(dialect=dialect))
        lines = [line.strip().rstrip(",") for line in ddl.splitlines() if rc.check in line]
        assert lines == [f"CONSTRAINT {rc.check} CHECK ({rc.check_sql(dialect.name)})"]
        assert lines[0] == f"CONSTRAINT {rc.check} CHECK ({org_models.role_check_sql(rc.column, rc.values, dialect.name)})"
    assert "AS BINARY" in _MIGRATION.ORGANIZATION_ROLE.check_sql("mysql")
    assert "AS BINARY" not in _MIGRATION.ORGANIZATION_ROLE.check_sql("sqlite")


# --- consistency check and CLI ----------------------------------------------------------------------


def test_correctly_enrolled_members_are_consistent(boss):
    _enroll(boss)
    _enroll(make_user(enroll=False, username="cook", email="cook@example.com", role=Role.STAFF), actor=boss)
    assert org.check_consistency() == []


def test_consistency_reports_role_mismatches_and_an_owner(boss):
    cook = make_user(enroll=False, username="cook", email="cook@example.com", role=Role.STAFF)
    boss_membership, boss_assignment = _enroll(boss)
    cook_membership, cook_assignment = _enroll(cook)
    sets = [("organization_memberships", "organization_role", "owner", boss_membership.id),
            ("branch_assignments", "branch_role", "manager", boss_assignment.id),
            ("organization_memberships", "organization_role", "admin", cook_membership.id),
            ("branch_assignments", "branch_role", None, cook_assignment.id)]
    for table, column, value, row_id in sets:
        _db.session.execute(sa.text(f"UPDATE {table} SET {column} = :v WHERE id = :i"), {"v": value, "i": row_id})
    _db.session.commit()
    issues = org.check_consistency()
    assert sorted(i.kind for i in issues) == ["role_mismatch", "role_mismatch", "role_mismatch", "unexpected_owner"]
    text = "\n".join(i.message for i in issues)
    assert f"assignment {boss_assignment.id} has branch role manager, expected none" in text
    assert f"membership {cook_membership.id} has organization role admin, expected none" in text
    assert f"assignment {cook_assignment.id} has branch role none, expected staff" in text


def test_consistency_reports_a_revoked_membership_without_an_assignment_row(boss):
    membership = org.add_member(boss)  # add_member alone writes no assignment
    assert [i.kind for i in org.check_consistency()] == ["missing_assignment"]
    org.revoke_membership(membership)
    assert [i.kind for i in org.check_consistency()] == ["membership_without_assignment"]


def test_customer_member_is_reported_once_not_as_a_role_mismatch(boss):
    organization, _ = org.local_organization_and_branch()
    diner = make_user(enroll=False, username="diner", email="diner@example.com", role=Role.CUSTOMER)
    _enroll(boss)
    _db.session.execute(sa.text("INSERT INTO organization_memberships (organization_id, user_id, status, created_at)"
                                " VALUES (:o, :u, 'active', CURRENT_TIMESTAMP)"),
                        {"o": organization.id, "u": diner.id})
    _db.session.commit()
    assert sorted(i.kind for i in org.check_consistency()) == ["customer_member", "missing_assignment"]


def test_cli_prints_the_stored_roles(app, boss):
    _enroll(boss)
    _enroll(make_user(enroll=False, username="cook", email="cook@example.com", role=Role.STAFF), actor=boss)
    result = app.test_cli_runner().invoke(args=["organization", "members"])
    assert result.exit_code == 0, result.output
    out = result.output
    assert "boss  (account: admin, active)" in out
    assert "Membership:  active (organization role: admin)" in out
    assert "Branch:      TAVORA -- active (branch role: none)" in out
    assert "Membership:  active (organization role: none)" in out
    assert "Branch:      TAVORA -- active (branch role: staff)" in out
    assert "Workforce access follows the membership" in out   # DC1: the old "grant nothing yet" line is no longer true


def test_cli_exits_1_on_a_role_mismatch(app, boss):
    membership, _ = _enroll(boss)
    _db.session.execute(sa.text("UPDATE organization_memberships SET organization_role = NULL WHERE id = :i"),
                        {"i": membership.id})
    _db.session.commit()
    result = app.test_cli_runner().invoke(args=["organization", "members"])
    assert result.exit_code == 1
    assert "[role_mismatch] boss (admin)" in result.output


# --- stored roles grant nothing -----------------------------------------------------------------------


def test_membership_role_grant_maps_are_populated_since_auth_007():
    """**Before AUTH-007:** both maps were empty, so storing a role (O3.3)
    could not grant anything -- which is what this file's "stored roles grant
    nothing" section proved.

    **After AUTH-007 (D-AUTH-02):** the maps mirror the approved O3.5 policy
    and are the only source of a permission. What O3.3 still guarantees, and
    what the test below now states, is narrower and still true: *storing* a
    role changes no permission by itself, because the context this module's
    enrollment path produces carries no membership role at all.

    Parity between these maps and the policy is pinned in
    tests/test_permission_resolution.py (both directions, per role)."""
    assert set(ORGANIZATION_ROLE_GRANTS) == set(OrganizationRole)
    assert set(BRANCH_ROLE_GRANTS) == set(BranchRole)
    assert all(grants and type(grants) is frozenset for grants in ORGANIZATION_ROLE_GRANTS.values())
    assert all(grants and type(grants) is frozenset for grants in BRANCH_ROLE_GRANTS.values())


ACCOUNT_STATES = [  # role, staff_approved, is_active, eligible under the approved policy
    (Role.ADMIN, True, True, True),
    (Role.ADMIN, False, True, True),     # pending ADMIN: eligible
    (Role.ADMIN, False, False, False),   # inactive ADMIN
    (Role.STAFF, True, True, True),
    (Role.STAFF, False, True, False),    # pending STAFF
    (Role.STAFF, True, False, False),    # inactive / invited STAFF
]


@pytest.mark.parametrize("role, approved, active, eligible", ACCOUNT_STATES)
def test_storing_a_role_changes_no_permission_by_itself(boss, role, approved, active, eligible):
    """O3.3's guarantee, restated for AUTH-007.

    **Before:** the enrolled account held its global role's compatibility
    grants, and putting the stored roles into a context by hand added
    nothing (the grant maps were empty), so "stored roles change no
    permission" meant "the answer is unchanged either way".

    **After (D-AUTH-02):** the membership role is the *only* source of a
    permission, so the sentence splits in two, and both halves are pinned
    here:

    1. Writing the rows still changes nothing on its own: the context
       ``auth_context_for_user`` produces is membership-blind, so it now
       holds nothing at all -- not even the compatibility grants it used to.
    2. A context that *does* carry the stored role holds that role's policy
       set, and only while the account is eligible and (for a branch role)
       the branch it is held at is known."""
    user = make_user(enroll=False, username="member1", email="member1@example.com", role=role, staff_approved=approved,
                     is_active=active)
    _enroll(boss)              # DC1: the acting admin holds a real membership (AUTH-009 authorizes it)
    _enroll(user, actor=boss)
    stored_org_role, stored_branch_roles = _roles(user)
    context = auth_context_for_user(user)

    # 1. The context does not read the stored roles, and holds nothing.
    assert (context.organization_role, context.branch_role) == (None, None)
    assert context.is_eligible is eligible
    assert permissions_for(context) == frozenset()
    assert COMPATIBILITY_GRANTS[role] or role is not Role.ADMIN     # the map itself is untouched evidence

    # 2. Carrying the stored role, with the branch it was assigned at.
    def built(**extra):
        return AuthContext(user_id=user.id, global_role=role, is_active=active, staff_approved=approved,
                           organization_role=stored_org_role, branch_role=stored_branch_roles[0], **extra)

    if stored_org_role is not None:
        granted = ORGANIZATION_ROLE_GRANTS[stored_org_role]
    else:
        granted = BRANCH_ROLE_GRANTS[stored_branch_roles[0]]
    assert permissions_for(built(organization_id=1, branch_id=1)) == (granted if eligible else frozenset())
    # A branch role with no branch in the context holds nothing; an
    # organization role is organization-wide and does not need one.
    expected_without_branch = granted if (eligible and stored_org_role is not None) else frozenset()
    assert permissions_for(built()) == expected_without_branch

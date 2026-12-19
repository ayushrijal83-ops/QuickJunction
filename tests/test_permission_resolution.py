"""AUTH-007 (DC1 S3, D-AUTH-02): membership-based permission resolution.

``permissions_for()`` answers from the account's **membership role alone**.
The approved decision this pins:

    Membership-role grants **replace** compatibility grants; they are not
    unioned. No broader global-role fallback when membership resolution
    fails. A Manager must not regain Admin-only permissions such as
    ``refunds.create``.  -- D-AUTH-02, approved 2026-11-17 (G1)

The MRDR's acceptance criterion for AUTH-007 is "a test proving no role
holds a permission its O3.5 policy denies": that is the 104-case matrix
below (4 membership roles x 26 permissions), which checks the *whole*
classification -- every allowed permission held, every denied permission
not held -- so neither half can pass by accident.

Two layers are tested separately on purpose:

- **The rule** (most of this file) is exercised on contexts built directly,
  because ``permissions_for`` is a pure function of a context and that is
  where the decision is made. No database is needed to prove a Manager
  cannot reach ``refunds.create``.
- **The path** (§7) resolves real enrolled accounts through
  ``resolve_auth_context`` (O3.4, AUTH-006, unchanged here) and checks that
  a context the resolver refuses yields no permission at all.

**Enforcement is not enabled** and this milestone does not enable it: no
route and no service reads any of these helpers (§10 pins that), the O3.5
restrictions R1-R5 are enforced nowhere, and ``require_role`` on
``users.role`` is still the only authoritative gate.
"""

from __future__ import annotations

import ast
import dataclasses
import itertools
from pathlib import Path

import pytest

from app.extensions import db as _db
from app.models.organization import BranchRole, OrganizationRole
from app.models.user import Role
from app.services import organization as org
from app.services.auth_context import WorkforceContextError, resolve_auth_context
from app.services.authz_shadow import decide
from app.utils import permissions as perms
from app.utils.permissions import (
    BRANCH_ROLE_GRANTS,
    COMPATIBILITY_GRANTS,
    ORGANIZATION_ROLE_GRANTS,
    PERMISSION_SCOPES,
    AuthContext,
    GrantDefinitionError,
    Permission,
    PermissionDenied,
    PermissionScope,
    auth_context_for_user,
    has_permission,
    permissions_for,
    require_permission,
)
from app.utils.role_matrix import BRANCH_ROLE_POLICY, ORGANIZATION_ROLE_POLICY, Enforcement, POLICY_RESTRICTIONS
from tests.conftest import make_user
from tests.test_auth_context import _foreign_keys_off

P = Permission
REPO_ROOT = Path(__file__).resolve().parents[1]

# The four workforce roles, each with the global role that resolves to it
# (AUTH-006's expected-role rule) -- Owner and Admin organization-scoped,
# Manager and Staff held at a branch.
POLICY_ROLES = [
    (OrganizationRole.OWNER, Role.OWNER),
    (OrganizationRole.ADMIN, Role.ADMIN),
    (BranchRole.MANAGER, Role.MANAGER),
    (BranchRole.STAFF, Role.STAFF),
]
MEMBERSHIP_ROLES = [membership_role for membership_role, _ in POLICY_ROLES]


def policy_for(membership_role):
    """The approved O3.5 policy for a membership role."""
    if isinstance(membership_role, OrganizationRole):
        return ORGANIZATION_ROLE_POLICY[membership_role]
    return BRANCH_ROLE_POLICY[membership_role]


def grants_for(membership_role):
    """The runtime grant set for a membership role."""
    if isinstance(membership_role, OrganizationRole):
        return ORGANIZATION_ROLE_GRANTS[membership_role]
    return BRANCH_ROLE_GRANTS[membership_role]


def ctx(global_role=Role.ADMIN, *, membership_role=None, active=True, approved=True,
        organization_id=1, branch_id=1, **extra):
    """A context as the resolver would build it: at most one membership role,
    the organization role on an organization-scoped account and the branch
    role on a branch-scoped one."""
    if membership_role is not None:
        key = "organization_role" if isinstance(membership_role, OrganizationRole) else "branch_role"
        extra[key] = membership_role
    return AuthContext(user_id=7, global_role=global_role, is_active=active, staff_approved=approved,
                       organization_id=organization_id, branch_id=branch_id, **extra)


def resolved(membership_role, global_role, **extra):
    return ctx(global_role, membership_role=membership_role, **extra)


# ======================================================================================
# 1. The acceptance matrix: 4 membership roles x 26 permissions = 104 cases
# ======================================================================================

_MATRIX = [
    pytest.param(membership_role, global_role, permission,
                 id=f"{membership_role.value}-{permission.value}")
    for membership_role, global_role in POLICY_ROLES
    for permission in sorted(Permission, key=lambda p: p.value)
]


def test_the_acceptance_matrix_has_104_distinct_cases():
    # 4 roles x 27 permissions. 104 before DC8, when AI-004 added AI_USE.
    assert len(_MATRIX) == 4 * 27 == 108
    assert len({case.id for case in _MATRIX}) == 108


@pytest.mark.parametrize("membership_role, global_role, permission", _MATRIX)
def test_no_role_holds_a_permission_its_policy_denies(membership_role, global_role, permission):
    """**The AUTH-007 acceptance criterion** (MRDR: "a test proving no role
    holds a permission its O3.5 policy denies").

    Checked in both directions for all 104 cases, so the test cannot pass by
    granting nothing: a permission the policy *denies* is not held, and one
    it *allows* is."""
    policy = policy_for(membership_role)
    context = resolved(membership_role, global_role)

    if permission in policy.denied:
        assert not has_permission(context, permission)
        assert permission not in permissions_for(context)
        with pytest.raises(PermissionDenied):
            require_permission(context, permission)
    else:
        assert permission in policy.allowed, "every permission is allowed or denied (O3.5)"
        assert has_permission(context, permission)
        assert require_permission(context, permission) is None


@pytest.mark.parametrize("membership_role, global_role", POLICY_ROLES,
                         ids=[r.value for r in MEMBERSHIP_ROLES])
def test_each_role_holds_exactly_its_policy_set(membership_role, global_role):
    """The same matrix stated as four set equalities, which is what makes the
    104 cases above exhaustive rather than merely numerous."""
    policy = policy_for(membership_role)
    held = permissions_for(resolved(membership_role, global_role))

    assert held == policy.allowed
    assert held & policy.denied == frozenset()
    assert held | policy.denied == frozenset(Permission)


def test_the_policy_counts_are_the_approved_ones():
    """O3.5, as the MRDR records it: Owner 26/0, Admin 25/1, Manager 14/12,
    Staff 10/16 -- **plus one each** since DC8's AI-004 added ``ai.use``,
    an organization-scoped permission the two organization roles hold and
    the two branch roles are denied: Owner 27/0, Admin 26/1,
    Manager 14/13, Staff 10/17."""
    counts = {role.value: (len(grants_for(role)), len(policy_for(role).denied)) for role in MEMBERSHIP_ROLES}
    # Manager 15/12 since Branch Managers were given the assistant (ai.use).
    assert counts == {"owner": (27, 0), "admin": (26, 1), "manager": (15, 12), "staff": (10, 17)}


def test_the_managers_denied_set_names_the_decisions_case():
    """D-AUTH-02 names ``refunds.create`` specifically: a Manager must never
    regain it. It is denied by policy and absent from the runtime grant."""
    assert P.REFUNDS_CREATE in BRANCH_ROLE_POLICY[BranchRole.MANAGER].denied
    assert P.REFUNDS_CREATE not in BRANCH_ROLE_GRANTS[BranchRole.MANAGER]
    for global_role in Role:
        # Whatever the global role on the account -- including ADMIN, the
        # combination the union used to let through.
        assert not has_permission(ctx(global_role, membership_role=BranchRole.MANAGER), P.REFUNDS_CREATE)


# ======================================================================================
# 2. Policy <-> runtime parity (Option A), in both directions, plus completeness
# ======================================================================================


@pytest.mark.parametrize("membership_role", MEMBERSHIP_ROLES, ids=[r.value for r in MEMBERSHIP_ROLES])
def test_the_runtime_grant_set_equals_its_policy_set_in_both_directions(membership_role):
    """The grant maps mirror the approved policy deliberately rather than
    importing it (``app/utils/role_matrix.py`` imports
    ``app/utils/permissions.py``, so the dependency cannot be reversed, and
    the policy's import-time validation must not reach application startup).

    Mirroring is only safe if drift fails the suite, which is what this
    asserts -- subset in both directions, so neither a permission added to
    the policy nor one added to the runtime map can pass unnoticed."""
    policy_allowed, runtime = policy_for(membership_role).allowed, grants_for(membership_role)

    assert runtime <= policy_allowed, f"runtime grants {membership_role.value} more than the policy allows"
    assert policy_allowed <= runtime, f"the policy allows {membership_role.value} more than the runtime grants"
    assert runtime == policy_allowed
    assert type(runtime) is frozenset


def test_the_grant_maps_cover_every_membership_role():
    assert set(ORGANIZATION_ROLE_GRANTS) == set(OrganizationRole)
    assert set(BRANCH_ROLE_GRANTS) == set(BranchRole)
    assert set(ORGANIZATION_ROLE_POLICY) == set(ORGANIZATION_ROLE_GRANTS)
    assert set(BRANCH_ROLE_POLICY) == set(BRANCH_ROLE_GRANTS)
    for mapping in (ORGANIZATION_ROLE_GRANTS, BRANCH_ROLE_GRANTS):
        for role, grants in mapping.items():
            assert grants, f"{role.value} would resolve to no permission at all"
            assert all(isinstance(p, Permission) for p in grants)


def test_the_grant_maps_are_read_only():
    with pytest.raises(TypeError):
        ORGANIZATION_ROLE_GRANTS[OrganizationRole.OWNER] = frozenset()
    with pytest.raises(TypeError):
        BRANCH_ROLE_GRANTS[BranchRole.STAFF] = frozenset(Permission)


def test_an_incomplete_grant_map_is_refused_at_import():
    """A role added to either enum without a grant set must be an error, not
    a silent empty grant -- the failure mode that is noticed only when
    somebody is locked out. Checked by calling the module's own validator
    against a deliberately broken map."""
    complete = dict(ORGANIZATION_ROLE_GRANTS)
    incomplete = {role: grants for role, grants in complete.items() if role is not OrganizationRole.OWNER}
    original = perms.ORGANIZATION_ROLE_GRANTS
    try:
        perms.ORGANIZATION_ROLE_GRANTS = incomplete
        with pytest.raises(GrantDefinitionError) as caught:
            perms._validate_grants()
        assert "must cover exactly the OrganizationRole members" in str(caught.value)
        assert "owner" in str(caught.value)
    finally:
        perms.ORGANIZATION_ROLE_GRANTS = original
    perms._validate_grants()      # the shipped maps still validate


def test_a_branch_grant_holding_an_organization_permission_is_refused_at_import():
    """Scope integrity, enforced where the grants live: a branch role may
    never carry organization-scoped authority (the same rule
    ``role_matrix._validate`` applies on the policy side)."""
    original = perms.BRANCH_ROLE_GRANTS
    try:
        perms.BRANCH_ROLE_GRANTS = {BranchRole.MANAGER: frozenset({P.ACCOUNTS_MANAGE}),
                                    BranchRole.STAFF: BRANCH_ROLE_GRANTS[BranchRole.STAFF]}
        with pytest.raises(GrantDefinitionError) as caught:
            perms._validate_grants()
        assert "organization-scoped" in str(caught.value) and "accounts.manage" in str(caught.value)
    finally:
        perms.BRANCH_ROLE_GRANTS = original
    perms._validate_grants()


def test_a_non_frozenset_grant_is_refused_at_import():
    original = perms.BRANCH_ROLE_GRANTS
    try:
        perms.BRANCH_ROLE_GRANTS = {BranchRole.MANAGER: {P.ORDERS_VIEW},   # a mutable set
                                    BranchRole.STAFF: BRANCH_ROLE_GRANTS[BranchRole.STAFF]}
        with pytest.raises(GrantDefinitionError) as caught:
            perms._validate_grants()
        assert "must be a frozenset" in str(caught.value)
    finally:
        perms.BRANCH_ROLE_GRANTS = original


def test_the_validator_raises_instead_of_asserting():
    """``python -O`` strips ``assert``; a grant-map guard that vanished under
    optimization would be worse than none."""
    source = (REPO_ROOT / "app" / "utils" / "permissions.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    validator = next(node for node in ast.walk(tree)
                     if isinstance(node, ast.FunctionDef) and node.name == "_validate_grants")
    assert not any(isinstance(node, ast.Assert) for node in ast.walk(validator))
    assert any(isinstance(node, ast.Raise) for node in ast.walk(validator))


# ======================================================================================
# 3. Replace, never union: the global role adds nothing
# ======================================================================================

_UNION_CASES = [
    pytest.param(global_role, organization_role, branch_role,
                 id=f"{global_role.value}-org_{organization_role.value if organization_role else 'none'}"
                    f"-branch_{branch_role.value if branch_role else 'none'}")
    for global_role, organization_role, branch_role in itertools.product(
        list(Role), [None, *OrganizationRole], [None, *BranchRole])
]


def test_the_union_matrix_has_45_cases():
    assert len(_UNION_CASES) == 5 * 3 * 3 == 45


@pytest.mark.parametrize("global_role, organization_role, branch_role", _UNION_CASES)
def test_the_membership_role_decides_and_the_global_role_adds_nothing(global_role, organization_role, branch_role):
    """Every context shape, including ones the resolver would refuse to build:
    the answer is the deciding membership role's set exactly -- never a union
    with ``COMPATIBILITY_GRANTS``, never a union of the two membership roles,
    never the global role's set as a fallback."""
    context = AuthContext(user_id=7, global_role=global_role, is_active=True, staff_approved=True,
                          organization_id=1, branch_id=1,
                          organization_role=organization_role, branch_role=branch_role)
    if global_role is Role.CUSTOMER:
        expected = frozenset()                                           # never workforce (D-AUTH-10)
    elif organization_role is not None:
        expected = ORGANIZATION_ROLE_GRANTS[organization_role]          # organization role decides first
    elif branch_role is not None:
        expected = BRANCH_ROLE_GRANTS[branch_role]
    else:
        expected = frozenset()                                           # no fallback at all

    held = permissions_for(context)

    assert held == expected
    # Nothing the global role holds today leaks in on top of the decision.
    compatibility_only = COMPATIBILITY_GRANTS[global_role] - expected
    assert not (held & compatibility_only), compatibility_only
    if organization_role is not None and branch_role is not None and global_role is not Role.CUSTOMER:
        # Both roles present (the resolver never builds this): the
        # organization role answers and the branch role is not consulted --
        # no second chance for what the first policy denied.
        assert held == ORGANIZATION_ROLE_GRANTS[organization_role]


@pytest.mark.parametrize("membership_role", MEMBERSHIP_ROLES, ids=[r.value for r in MEMBERSHIP_ROLES])
def test_a_customer_global_role_holds_nothing_whatever_membership_role_is_attached(membership_role):
    """D-AUTH-10: "customers hold no workforce permission." Guarded
    explicitly in ``permissions_for``, before any membership role is read.

    The context is unbuildable in practice -- CUSTOMER is not a workforce
    role, so the resolver never resolves one, and ``MEMBER_ROLES`` forbids a
    customer membership row -- but the guarantee is made structural rather
    than left to that impossibility, and it keeps ``permissions_for`` in step
    with ``authz_shadow.decide``, which answers ``not_workforce`` first."""
    context = ctx(Role.CUSTOMER, membership_role=membership_role)

    assert context.is_eligible is True, "an active customer is eligible; the denial is not eligibility"
    assert permissions_for(context) == frozenset()
    assert not any(has_permission(context, p) for p in Permission)
    assert decide(context, P.ORDERS_VIEW).reason == "not_workforce"


@pytest.mark.parametrize("global_role", list(Role), ids=[r.value for r in Role])
def test_a_context_with_no_membership_role_holds_nothing(global_role):
    """D-AUTH-02's "no broader global-role fallback", stated directly: this is
    every context ``auth_context_for_user`` builds."""
    assert permissions_for(ctx(global_role)) == frozenset()
    assert not any(has_permission(ctx(global_role), p) for p in Permission)


def test_the_admin_global_role_no_longer_carries_its_compatibility_grants():
    """The before/after of AUTH-007 in one assertion: a membership-blind
    ADMIN context held 24 permissions under the union and holds none now."""
    assert len(COMPATIBILITY_GRANTS[Role.ADMIN]) == 24
    assert permissions_for(ctx(Role.ADMIN)) == frozenset()
    assert permissions_for(ctx(Role.STAFF)) == frozenset()


# ======================================================================================
# 4. Legacy global role versus membership role
# ======================================================================================

_CONFLICTS = [
    # A branch role on an account whose global role is ADMIN: the Manager
    # (or Staff) set answers, never the Admin one. This is the exact
    # combination D-AUTH-02 identified as the union's defect.
    (Role.ADMIN, BranchRole.MANAGER),
    (Role.ADMIN, BranchRole.STAFF),
    (Role.OWNER, BranchRole.MANAGER),
    (Role.OWNER, BranchRole.STAFF),
    # An organization role on an account whose global role is STAFF or
    # MANAGER: the organization set answers only because the *membership* row
    # says so; the global role neither adds nor subtracts.
    (Role.STAFF, OrganizationRole.ADMIN),
    (Role.MANAGER, OrganizationRole.ADMIN),
    (Role.STAFF, OrganizationRole.OWNER),
    (Role.MANAGER, OrganizationRole.OWNER),
]


@pytest.mark.parametrize("global_role, membership_role", _CONFLICTS,
                         ids=[f"{g.value}-{m.value}" for g, m in _CONFLICTS])
def test_a_contradictory_global_role_neither_widens_nor_narrows_the_answer(global_role, membership_role):
    """``users.role`` is not the authority and not a fallback. These pairs are
    *unresolvable* -- AUTH-006 refuses every one of them with
    ``role_mismatch`` or ``unexpected_owner`` (tests/test_auth_context.py
    case 15), and a customer is never resolved at all -- so they can only be
    built by hand. Built by hand, the membership role still answers alone:
    defence in depth, one layer behind the resolver."""
    held = permissions_for(ctx(global_role, membership_role=membership_role))

    assert held == grants_for(membership_role)
    assert held == policy_for(membership_role).allowed
    assert not (held & policy_for(membership_role).denied)


def test_an_admin_global_role_under_a_manager_membership_cannot_reach_admin_permissions():
    """The regression D-AUTH-02 exists to prevent, named permission by
    permission: everything the Admin compatibility grant holds and the
    Manager policy denies."""
    context = ctx(Role.ADMIN, membership_role=BranchRole.MANAGER)
    admin_only = COMPATIBILITY_GRANTS[Role.ADMIN] & BRANCH_ROLE_POLICY[BranchRole.MANAGER].denied

    assert admin_only, "the Manager policy must deny something an Admin holds today, or this proves nothing"
    assert P.REFUNDS_CREATE in admin_only
    for permission in admin_only:
        assert not has_permission(context, permission), permission


# ======================================================================================
# 5. Organization versus branch scope
# ======================================================================================

_BRANCH_SCOPED = sorted((p for p in Permission if PERMISSION_SCOPES[p] is PermissionScope.BRANCH),
                        key=lambda p: p.value)
_ORGANIZATION_SCOPED = sorted((p for p in Permission if PERMISSION_SCOPES[p] is PermissionScope.ORGANIZATION),
                              key=lambda p: p.value)


def test_the_catalog_splits_8_organization_and_18_branch_permissions():
    """8/18 at the O3.5 review; 9/18 when AI-004 added an
    organization-scoped ``ai.use``; 8/19 since ``ai.use`` became
    branch-scoped so Branch Managers could hold it."""
    assert (len(_ORGANIZATION_SCOPED), len(_BRANCH_SCOPED)) == (8, 19)


@pytest.mark.parametrize("permission", _BRANCH_SCOPED, ids=[p.value for p in _BRANCH_SCOPED])
@pytest.mark.parametrize("branch_role", list(BranchRole), ids=[r.value for r in BranchRole])
def test_a_branch_role_without_a_branch_holds_no_branch_scoped_permission(branch_role, permission):
    """A branch role's authority is held at the one branch its assignment
    names (D-AUTH-07). With no branch in the context there is nothing for it
    to apply to, so it is refused -- the permission-layer counterpart of the
    shadow evaluator's ``missing_branch``."""
    without_branch = ctx(Role.STAFF, membership_role=branch_role, branch_id=None)
    with_branch = ctx(Role.STAFF, membership_role=branch_role, branch_id=1)

    assert not has_permission(without_branch, permission)
    assert permissions_for(without_branch) == frozenset()
    assert has_permission(with_branch, permission) is (permission in grants_for(branch_role))


@pytest.mark.parametrize("permission", _ORGANIZATION_SCOPED, ids=[p.value for p in _ORGANIZATION_SCOPED])
@pytest.mark.parametrize("branch_role", list(BranchRole), ids=[r.value for r in BranchRole])
def test_a_branch_role_never_holds_an_organization_scoped_permission(branch_role, permission):
    assert permission not in grants_for(branch_role)
    assert not has_permission(ctx(Role.STAFF, membership_role=branch_role), permission)
    assert permission in policy_for(branch_role).denied


@pytest.mark.parametrize("organization_role", list(OrganizationRole), ids=[r.value for r in OrganizationRole])
def test_an_organization_role_is_answered_without_a_branch(organization_role):
    """Organization-scoped authority covers the organization, so it does not
    depend on a branch assignment's branch -- the same way
    ``authz_shadow.decide`` answers it."""
    with_branch = ctx(Role.OWNER, membership_role=organization_role, branch_id=1)
    without_branch = ctx(Role.OWNER, membership_role=organization_role, branch_id=None)

    assert permissions_for(without_branch) == permissions_for(with_branch) == grants_for(organization_role)


# ======================================================================================
# 6. Eligibility (D-AUTH-10) is preserved exactly
# ======================================================================================

_ELIGIBILITY = [
    pytest.param(global_role, membership_role, active, approved,
                 id=f"{global_role.value}-{membership_role.value}-"
                    f"{'active' if active else 'inactive'}-{'approved' if approved else 'unapproved'}")
    for (membership_role, global_role), active, approved in itertools.product(
        POLICY_ROLES, [True, False], [True, False])
]


@pytest.mark.parametrize("global_role, membership_role, active, approved", _ELIGIBILITY)
def test_eligibility_still_gates_every_resolved_role(global_role, membership_role, active, approved):
    """The approved 2026-11-14 policy, unchanged by AUTH-007: an inactive
    account holds nothing whatever its membership role; ``staff_approved``
    gates STAFF only, so an unapproved Owner, Admin or Manager keeps its full
    set."""
    context = resolved(membership_role, global_role, active=active, approved=approved)
    eligible = active and not (global_role is Role.STAFF and not approved)

    assert context.is_eligible is eligible
    assert permissions_for(context) == (grants_for(membership_role) if eligible else frozenset())


def test_an_unapproved_owner_admin_or_manager_keeps_its_permissions():
    for membership_role, global_role in POLICY_ROLES:
        if global_role is Role.STAFF:
            continue
        unapproved = resolved(membership_role, global_role, approved=False)
        assert permissions_for(unapproved) == grants_for(membership_role)


def test_an_unapproved_staff_account_holds_nothing_even_with_its_branch_role():
    assert permissions_for(resolved(BranchRole.STAFF, Role.STAFF, approved=False)) == frozenset()


@pytest.mark.parametrize("membership_role", MEMBERSHIP_ROLES, ids=[r.value for r in MEMBERSHIP_ROLES])
def test_an_inactive_account_holds_nothing_whatever_its_membership_role(membership_role):
    for global_role in Role:
        context = ctx(global_role, membership_role=membership_role, active=False)
        assert not context.is_eligible
        assert permissions_for(context) == frozenset()


# ======================================================================================
# 7. The resolved path: real accounts, and contexts the resolver refuses
# ======================================================================================


@pytest.fixture
def local(installation_identity):
    organization, branch = installation_identity
    return organization, branch


def _enroll(local, name, role, **kwargs):
    organization, branch = local
    user = make_user(enroll=False, username=name, email=f"{name}@example.com", role=role, **kwargs)
    org.enroll_new_account(user, organization, branch)
    _db.session.commit()
    return user


@pytest.mark.parametrize("membership_role, global_role", POLICY_ROLES,
                         ids=[r.value for r in MEMBERSHIP_ROLES])
def test_an_enrolled_account_resolves_to_exactly_its_policy_set(local, membership_role, global_role):
    """End to end: enrolled by the ordinary account-creation path, resolved by
    AUTH-006's resolver, answered by AUTH-007's rule."""
    user = _enroll(local, "member1", global_role)

    context = resolve_auth_context(user)
    held = permissions_for(context)

    assert (context.organization_role or context.branch_role) is membership_role
    assert held == grants_for(membership_role) == policy_for(membership_role).allowed
    assert not (held & policy_for(membership_role).denied)


@pytest.mark.parametrize("global_role", [Role.OWNER, Role.ADMIN, Role.MANAGER, Role.STAFF],
                         ids=["owner", "admin", "manager", "staff"])
def test_a_revoked_membership_leaves_no_context_and_so_no_permission(local, global_role):
    user = _enroll(local, "member1", global_role)
    membership = org.OrganizationMembership.query.filter_by(user_id=user.id).one()
    org.revoke_membership(membership)

    with pytest.raises(WorkforceContextError) as caught:
        resolve_auth_context(user)
    assert caught.value.code == "revoked_membership"
    # No context, so nothing to hold: the failure is the refusal itself. The
    # global-only context a caller might reach for instead holds nothing.
    assert permissions_for(auth_context_for_user(user)) == frozenset()


@pytest.mark.parametrize("global_role", [Role.OWNER, Role.MANAGER], ids=["owner", "manager"])
def test_a_missing_membership_leaves_no_context_and_so_no_permission(local, global_role):
    user = _enroll(local, "member1", global_role)
    membership_id = org.OrganizationMembership.query.filter_by(user_id=user.id).one().id
    _db.session.execute(org.sa.text("DELETE FROM branch_assignments WHERE membership_id = :m"), {"m": membership_id})
    _db.session.execute(org.sa.text("DELETE FROM organization_memberships WHERE id = :m"), {"m": membership_id})
    _db.session.commit()

    with pytest.raises(WorkforceContextError) as caught:
        resolve_auth_context(user)
    assert caught.value.code == "missing_membership"
    assert permissions_for(auth_context_for_user(user)) == frozenset()


@pytest.mark.parametrize("global_role", [Role.MANAGER, Role.STAFF], ids=["manager", "staff"])
def test_a_missing_branch_assignment_leaves_no_context_and_so_no_permission(local, global_role):
    user = _enroll(local, "member1", global_role)
    membership_id = org.OrganizationMembership.query.filter_by(user_id=user.id).one().id
    _db.session.execute(org.sa.text("DELETE FROM branch_assignments WHERE membership_id = :m"), {"m": membership_id})
    _db.session.commit()

    with pytest.raises(WorkforceContextError) as caught:
        resolve_auth_context(user)
    assert caught.value.code == "missing_assignment"
    assert permissions_for(auth_context_for_user(user)) == frozenset()


def test_an_assignment_to_another_branch_leaves_no_context_and_so_no_permission(local):
    """A Manager's authority is the assigned branch (D-AUTH-07): an
    assignment naming any other branch fails closed, and no permission is
    reachable through it. Foreign keys are stepped around because the
    composite key forbids the row (the pattern tests/test_auth_context.py
    uses for the same case)."""
    user = _enroll(local, "themanager", Role.MANAGER)
    membership_id = org.OrganizationMembership.query.filter_by(user_id=user.id).one().id
    with _foreign_keys_off() as connection:
        connection.execute(org.sa.text("UPDATE branch_assignments SET branch_id = 999 WHERE membership_id = :m"),
                           {"m": membership_id})

    with pytest.raises(WorkforceContextError) as caught:
        resolve_auth_context(user)
    assert caught.value.code == "wrong_branch"
    assert permissions_for(auth_context_for_user(user)) == frozenset()


def test_an_inactive_enrolled_account_resolves_but_holds_nothing(local):
    """Not a refusal -- an inactive account is simply ineligible, keeps the
    global-only context and holds nothing (D-AUTH-10)."""
    user = _enroll(local, "member1", Role.OWNER, is_active=False)

    context = resolve_auth_context(user)

    assert context.is_eligible is False
    assert context.organization_role is None and context.branch_role is None
    assert permissions_for(context) == frozenset()


def test_a_customer_is_never_resolved_and_holds_nothing(local):
    customer = make_user(enroll=False, username="buyer", email="buyer@example.com", role=Role.CUSTOMER)
    _db.session.commit()

    context = resolve_auth_context(customer)

    assert context == auth_context_for_user(customer)
    assert context.organization_role is None and context.branch_role is None
    assert permissions_for(context) == frozenset()
    assert not any(has_permission(context, p) for p in Permission)
    assert Role.CUSTOMER not in org.MEMBER_ROLES


# ======================================================================================
# 8. Admin and Staff regression: the measured delta
# ======================================================================================


def test_a_resolved_staff_account_holds_exactly_what_it_held_before_auth_007():
    """Staff is the strongest regression statement available: the Branch
    Staff policy set and the STAFF compatibility grant are the same ten
    permissions, so a resolved Staff account's answer is byte-for-byte what
    it was."""
    held = permissions_for(resolved(BranchRole.STAFF, Role.STAFF))
    assert held == COMPATIBILITY_GRANTS[Role.STAFF]
    assert len(held) == 10


def test_a_resolved_admin_account_gains_only_organization_view_and_loses_nothing():
    """What an Organization Admin holds over the old global-ADMIN grant,
    named exactly. AUTH-007 added ``organization.view``; DC8's AI-004 added
    ``ai.use``, which is **new capability** rather than a change to
    anything the compatibility grant covered -- cloud AI did not exist when
    that baseline was drawn. Nothing is removed, which is the half that
    guarantees no existing access was lost."""
    held = permissions_for(resolved(OrganizationRole.ADMIN, Role.ADMIN))

    assert held - COMPATIBILITY_GRANTS[Role.ADMIN] == frozenset({P.ORGANIZATION_VIEW, P.AI_USE})
    assert COMPATIBILITY_GRANTS[Role.ADMIN] - held == frozenset()
    assert len(held) == 26        # 25 before DC8 added AI_USE


def test_organization_view_now_gates_exactly_one_read_only_route():
    """``organization.view`` reached nothing when AUTH-007 granted it, which
    was recorded at the time as something for the product owner to resolve
    rather than an invention to make. DC9's ORG-004 is the resolution: it
    gates the organization overview page, and **only** that page.

    The list is pinned so that a second use has to be a deliberate
    addition. The page is read-only, so holding this permission still
    grants no authority to change anything -- which is why the Admin
    widening AUTH-007 introduced remains observationally harmless."""
    from app.services.authz_shadow import ROUTE_PERMISSIONS

    gated = {rule for rule, permission in ROUTE_PERMISSIONS.items()
             if permission is P.ORGANIZATION_VIEW}
    assert gated == {"GET /admin/organization"}

    readers = [path.relative_to(REPO_ROOT).as_posix()
               for path in sorted((REPO_ROOT / "app").rglob("*.py"))
               if "ORGANIZATION_VIEW" in path.read_text(encoding="utf-8")]
    assert readers == [
        "app/routes/organization.py",      # the page itself
        "app/services/authz_shadow.py",    # the route map above
        "app/utils/permissions.py",
        "app/utils/role_matrix.py",
    ]


def test_the_new_roles_gained_their_whole_set_from_nothing():
    """Owner and Manager held nothing before AUTH-007 (no compatibility
    grant, empty role maps). Their permissions now come from membership
    policy alone."""
    assert COMPATIBILITY_GRANTS[Role.OWNER] == frozenset()
    assert COMPATIBILITY_GRANTS[Role.MANAGER] == frozenset()
    assert len(permissions_for(resolved(OrganizationRole.OWNER, Role.OWNER))) == 27
    assert len(permissions_for(resolved(BranchRole.MANAGER, Role.MANAGER))) == 15  # 14 + ai.use


# ======================================================================================
# 9. Unknown identifiers and fake contexts, against a context that holds things
# ======================================================================================


@pytest.mark.parametrize("identifier", ["orders.view", "accounts.manage", "", None, 42, Role.OWNER, object()])
def test_an_unknown_or_raw_identifier_is_denied_to_an_owner(identifier):
    """Checked against the most privileged context there is, so the denial
    is the type check and not an empty grant: only ``Permission`` members are
    evaluated, even a string spelled like a real one."""
    owner = resolved(OrganizationRole.OWNER, Role.OWNER)
    assert permissions_for(owner) == ORGANIZATION_ROLE_GRANTS[OrganizationRole.OWNER]
    assert has_permission(owner, identifier) is False
    with pytest.raises(PermissionDenied):
        require_permission(owner, identifier)


@pytest.mark.parametrize("fake", [None, "owner", {"organization_role": OrganizationRole.OWNER},
                                  OrganizationRole.OWNER, Role.OWNER])
def test_a_missing_or_fake_context_holds_nothing(fake):
    assert permissions_for(fake) == frozenset()
    assert not any(has_permission(fake, p) for p in Permission)


def test_a_membership_role_as_a_loose_value_is_refused_by_the_context_itself():
    """A role name string can never become a grant: the context refuses it
    before any evaluation."""
    with pytest.raises(TypeError):
        AuthContext(user_id=7, global_role=Role.OWNER, is_active=True, staff_approved=True,
                    organization_role="owner")
    with pytest.raises(TypeError):
        AuthContext(user_id=7, global_role=Role.STAFF, is_active=True, staff_approved=True,
                    branch_role="manager")


# ======================================================================================
# 10. Enforcement (AUTH-008): on, complete, and through one path
# ======================================================================================
#
# **Before AUTH-008** this section asserted the opposite: no production module
# imported any evaluator, so populating the grant maps (AUTH-007) could not
# change a response. AUTH-008 broke that on purpose -- every workforce route
# now authorizes through ``permission_required`` and the services behind them
# through ``app.services.access`` -- so the guarantees are restated as what
# must now hold instead.

_GRANT_MAPS = {"ORGANIZATION_ROLE_GRANTS", "BRANCH_ROLE_GRANTS", "COMPATIBILITY_GRANTS"}
_PRODUCTION_SOURCES = ["app", "scripts", "migrations", "run.py", "config.py"]


def _production_python_files():
    for entry in _PRODUCTION_SOURCES:
        path = REPO_ROOT / entry
        if path.is_file():
            yield path
        elif path.is_dir():
            yield from sorted(path.rglob("*.py"))


def _workforce_views(app):
    from app.services.authz_shadow import ROUTE_PERMISSIONS

    for rule in app.url_map.iter_rules():
        if not rule.rule.startswith(("/staff", "/admin")):
            continue
        for method in sorted(rule.methods - {"HEAD", "OPTIONS"}):
            yield f"{method} {rule.rule}", app.view_functions[rule.endpoint], ROUTE_PERMISSIONS[f"{method} {rule.rule}"]


def test_every_workforce_route_is_gated_by_exactly_its_mapped_permission(app):
    """All 73 workforce (rule, method) pairs (54 at the O3.1 baseline, plus
    DC1's role-change route, DC6's adjustment and correction routes, DC3's
    notes, item-editing and receipt routes, DC5's operations report and
    account detail, DC7's inventory report, DC8's assistant on both
    methods, DC9's organization overview and DC10's booking times on both
    methods plus the two logo routes): the outermost gate is
    ``permission_required`` with the permission the O3.1 baseline mapped to
    that route -- not a role, not a different permission."""
    pairs = list(_workforce_views(app))
    assert len(pairs) == 83  # + POST /admin/assistant/new; + 9 QR table-ordering routes (2026-12-19)
    for key, view, expected in pairs:
        assert getattr(view, "required_permission", None) is expected, key


def test_no_workforce_view_is_gated_by_a_global_role_any_longer():
    """``require_role`` survives only for customer routes
    (``customer_required``) and the test probes. A workforce view still
    gated on ``users.role`` would reintroduce the global-role authority
    D-AUTH-02 removed."""
    offenders = []
    for path in sorted((REPO_ROOT / "app" / "routes").glob("*.py")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("@require_role("):
                offenders.append(f"{path.name}: {line}")
    assert offenders == []


def test_nothing_reads_the_grant_maps_around_the_evaluator():
    """The runtime grant maps are read through ``permissions_for`` only. A
    module importing a map directly could compute its own answer -- a second
    policy that the parity tests would not see."""
    own = REPO_ROOT / "app" / "utils" / "permissions.py"
    offenders = []
    for path in _production_python_files():
        if path == own:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom) and node.module and "permissions" in node.module:
                imported = {alias.name for alias in node.names} & _GRANT_MAPS
                if imported:
                    offenders.append((path.relative_to(REPO_ROOT).as_posix(), sorted(imported)))
    assert offenders == []


def test_the_policy_restrictions_are_still_enforced_nowhere():
    """R1-R5 remain metadata: target-aware enforcement is AUTH-012, the
    discount cap AUTH-013. Holding a permission listed in a restriction is
    not limited by it anywhere."""
    assert POLICY_RESTRICTIONS
    assert all(restriction.enforcement is Enforcement.NOT_ENFORCED for restriction in POLICY_RESTRICTIONS)
    # The Owner holds the four target-sensitive permissions unconditionally
    # here: no target is consulted, because no target rule is enforced yet.
    owner = resolved(OrganizationRole.OWNER, Role.OWNER)
    admin = resolved(OrganizationRole.ADMIN, Role.ADMIN)
    for permission in (P.ACCOUNTS_MANAGE, P.ORGANIZATION_ADMINS_MANAGE,
                       P.ORGANIZATION_MEMBERS_MANAGE, P.BRANCH_MEMBERS_MANAGE):
        assert has_permission(owner, permission)
        assert has_permission(admin, permission)      # R1-R3 would narrow this; they do not run


def test_the_discount_cap_is_not_read_from_the_permission_layer():
    """R5 (AUTH-013) is untouched: ``permissions_for`` returns permissions,
    not caps, and both branch roles simply hold ``discounts.apply``."""
    assert P.DISCOUNTS_APPLY in BRANCH_ROLE_GRANTS[BranchRole.MANAGER]
    assert P.DISCOUNTS_APPLY in BRANCH_ROLE_GRANTS[BranchRole.STAFF]
    assert all(isinstance(p, Permission) for p in permissions_for(resolved(BranchRole.MANAGER, Role.MANAGER)))


# ======================================================================================
# 11. Shadow mode answers exactly as before
# ======================================================================================


@pytest.mark.parametrize("membership_role, global_role", POLICY_ROLES,
                         ids=[r.value for r in MEMBERSHIP_ROLES])
def test_shadow_decisions_are_unchanged_and_now_agree_with_the_runtime_answer(membership_role, global_role):
    """``authz_shadow.decide`` reads the policy module directly and was not
    touched by AUTH-007, so its answers are the same as before. What is new
    is that ``permissions_for`` now agrees with it for every permission --
    which is the point of the milestone, and is checked here rather than
    assumed."""
    context = resolved(membership_role, global_role)
    held = permissions_for(context)

    for permission in Permission:
        assert decide(context, permission).allowed is (permission in held), permission


def test_shadow_mode_still_denies_a_context_with_no_membership_role():
    context = ctx(Role.ADMIN)
    decision = decide(context, P.AUDIT_VIEW)

    assert decision.allowed is False
    assert decision.reason == "no_membership_role"
    assert permissions_for(context) == frozenset()      # the two agree on the fail-closed answer too


def test_shadow_mode_still_denies_a_customer_as_not_workforce():
    decision = decide(ctx(Role.CUSTOMER), P.ORDERS_VIEW)
    assert decision.allowed is False
    assert decision.reason == "not_workforce"


# ======================================================================================
# 12. The context is still built only from the server-side row
# ======================================================================================


def test_a_resolved_context_is_immutable_and_carries_one_membership_role(local):
    user = _enroll(local, "themanager", Role.MANAGER)

    context = resolve_auth_context(user)

    with pytest.raises(dataclasses.FrozenInstanceError):
        context.branch_role = BranchRole.STAFF          # type: ignore[misc]
    assert (context.organization_role is None) != (context.branch_role is None)

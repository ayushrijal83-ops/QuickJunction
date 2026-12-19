"""Where O3 authorization enforcement actually is, pinned.

**Why this module exists.** On 2026-11-22 the O3 review found that two
security modules described the system as it had been, not as it was.
`app/services/auth_context.py` said "Nothing calls this module yet", that
the role grant maps were empty, and that `permissions_for()` "still unions
the global-role compatibility grants". The first two were stale; the third
stated the **opposite** of the rule `permissions_for()` follows. Anyone
answering "is membership authorization live?" from that file got the wrong
answer — in a module whose whole job is authorization.

Prose goes stale silently. These tests do not. They assert the thing the
docstrings assert, so the next person to move the boundary has to come
here and say so.

The boundary today, and what each half means:

* **Route level is ON (AUTH-008).** Every one of the 83 workforce routes is
  gated by `permission_required`, which authorizes from the resolved
  membership context. `require_role` survives only as `customer_required`
  on customer routes, which the shadow evaluator does not map, so shadow
  mode is inert and writes no disagreement rows. (Corrected 2026-12-19: this
  bullet said route level was OFF long after DC1 had switched it on.)
* **Service level is ON.** `authorize()` → `has_permission()` →
  `permissions_for()` decides from the membership role, and services such
  as `place_staff_order` call it. This is AUTH-007 + AUTH-009, and it
  shipped deliberately — designed so that no existing account's effective
  permissions changed.

Both halves are load-bearing. A test that only pinned "enforcement is off"
would be false, and one that only pinned "enforcement is on" would be
false in the other direction.
"""

from __future__ import annotations

import inspect

import pytest

from app.models.organization import BranchRole, OrganizationRole
from app.models.user import Role
from app.utils.permissions import (
    BRANCH_ROLE_GRANTS,
    COMPATIBILITY_GRANTS,
    ORGANIZATION_ROLE_GRANTS,
    Permission,
    permissions_for,
)


# =============================================================================
# the grant maps are populated — the docstrings said "empty"
# =============================================================================


def test_the_role_grant_maps_are_populated():
    """AUTH-007 filled these. Two modules went on describing them as empty
    for long enough that a reviewer could have concluded the membership
    policy was inert. It is not."""
    assert all(grants for grants in ORGANIZATION_ROLE_GRANTS.values())
    assert all(grants for grants in BRANCH_ROLE_GRANTS.values())


@pytest.mark.parametrize("role, expected", [
    (OrganizationRole.OWNER, 27),
    (OrganizationRole.ADMIN, 26),
])
def test_organization_grant_sizes(role, expected):
    """Pinned so a grant appearing or vanishing is a decision, not a diff."""
    assert len(ORGANIZATION_ROLE_GRANTS[role]) == expected


@pytest.mark.parametrize("role, expected", [
    (BranchRole.MANAGER, 15),  # 14 + ai.use
    (BranchRole.STAFF, 10),
])
def test_branch_grant_sizes(role, expected):
    assert len(BRANCH_ROLE_GRANTS[role]) == expected


# =============================================================================
# one membership role decides — no union, no global-role fallback
# =============================================================================


def test_a_branch_manager_cannot_reach_an_admin_only_permission():
    """The concrete case the no-union rule exists for. If compatibility
    grants were unioned in, or a global-role fallback existed, a Branch
    Manager would inherit `refunds.create` — money out of the till on an
    authority nobody granted."""
    assert Permission.REFUNDS_CREATE in COMPATIBILITY_GRANTS[Role.ADMIN]
    assert Permission.REFUNDS_CREATE not in BRANCH_ROLE_GRANTS[BranchRole.MANAGER]


def test_permissions_for_does_not_read_the_compatibility_grants():
    """Asserted against the source, because the behavioural version is
    undecidable for Staff — its two sets are deliberately identical."""
    source = inspect.getsource(permissions_for)
    assert "COMPATIBILITY_GRANTS" not in source


def test_auth007_changed_no_staff_account_s_effective_permissions():
    """The property that made AUTH-007 safe to ship while enforcement was
    still being decided: a resolved Staff account answers exactly as the
    old global-role gate did."""
    assert BRANCH_ROLE_GRANTS[BranchRole.STAFF] == COMPATIBILITY_GRANTS[Role.STAFF]


def test_a_context_with_no_membership_role_holds_nothing(app, db):
    """No fallback to `users.role`, however privileged it is."""
    from app.utils.permissions import AuthContext

    context = AuthContext(user_id=1, global_role=Role.ADMIN, is_active=True,
                          staff_approved=True, organization_id=1, branch_id=1,
                          organization_role=None, branch_role=None)
    assert permissions_for(context) == frozenset()


# =============================================================================
# route level is ON — every workforce route goes through permission_required
# =============================================================================


def test_every_workforce_route_is_enforced_by_its_mapped_permission(app):
    """AUTH-008: each workforce (method, rule) pair is gated by
    ``permission_required`` with exactly the permission the policy maps to
    it, and no permission-gated route is missing from that map."""
    from app.services.authz_shadow import ROUTE_PERMISSIONS

    seen = {}
    for rule in app.url_map.iter_rules():
        permission = getattr(app.view_functions[rule.endpoint], "required_permission", None)
        for method in rule.methods - {"HEAD", "OPTIONS"}:
            key = f"{method} {rule.rule}"
            if key in ROUTE_PERMISSIONS or permission is not None:
                seen[key] = permission
    assert seen == dict(ROUTE_PERMISSIONS)


def test_require_role_decides_on_the_global_role_alone(app, db):
    """`require_role` now gates customer routes only (`customer_required`);
    it must stay a plain global-role check so a customer gate never starts
    answering from a workforce policy."""
    from app.utils import authorization

    source = inspect.getsource(authorization.require_role)
    assert "user.role in roles" in source
    for forbidden in ("permissions_for", "has_permission", "authorize("):
        assert forbidden not in source, (
            f"require_role now reaches {forbidden}; workforce routes use "
            "permission_required, customer routes must not."
        )


def test_the_shadow_answer_cannot_reach_a_decision(app, db):
    """`_shadow_check` returns None, so there is nothing for the decorator
    to act on even by accident."""
    from app.utils.authorization import _shadow_check

    assert inspect.signature(_shadow_check).return_annotation in (None, "None")
    source = inspect.getsource(_shadow_check)
    assert "return shadow" not in source and "allowed =" not in source


def test_shadow_mode_failure_can_never_reach_the_response(app, db):
    """A broken shadow evaluator must cost a log line, not a 500. This is
    the F1 finding from the earlier review, kept pinned."""
    from app.utils import authorization

    source = inspect.getsource(authorization._shadow_check)
    body = source.split('"""', 2)[-1]
    # The import is inside the guard, not above it: that was the bug.
    assert body.index("try:") < body.index("from app.services.authz_shadow import")
    assert "except Exception" in body


# =============================================================================
# service level is ON — and that is deliberate
# =============================================================================


def test_service_authorization_decides_from_the_membership_policy(app, db):
    from app.services.access import authorize

    source = inspect.getsource(authorize)
    assert "has_permission(context, permission)" in source


def test_a_service_on_the_money_path_authorizes_its_own_actor(app, db):
    """AUTH-009: a route bypass must not be an authorization bypass."""
    from app.services import orders

    source = inspect.getsource(orders.place_staff_order)
    assert "authorize(actor, Permission.ORDERS_MANAGE)" in source


def test_a_staff_account_still_passes_the_service_gate(app, db):
    """The end-to-end consequence of the grant equality above: enforcement
    at the service layer did not lock working staff out."""
    from app.services.access import authorize
    from app.models.user import Role as R
    from tests.conftest import make_user

    staff = make_user("o3_cook", "o3_cook@example.com", role=R.STAFF)
    assert authorize(staff, Permission.ORDERS_MANAGE) is not None


def test_a_customer_holds_no_workforce_permission(app, db):
    from app.utils.permissions import PermissionDenied
    from app.services.access import authorize
    from tests.conftest import make_user

    customer = make_user("o3_guest", "o3_guest@example.com", role=Role.CUSTOMER)
    with pytest.raises(PermissionDenied):
        authorize(customer, Permission.ORDERS_MANAGE)


# =============================================================================
# the roles the register says cannot exist
# =============================================================================


def test_no_code_path_creates_an_owner_or_manager_account():
    """`docs/RMS_FINAL_REMAINING_WORK.md` and the UI report both rest on
    this. If it ever stops being true, those documents are wrong and the
    Owner/Manager disagreements in the shadow log change meaning."""
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "app"
    writers = []
    for path in list(root.rglob("*.py")) + [root.parent / "scripts" / "seed_demo.py"]:
        text = path.read_text(encoding="utf-8")
        for role in ("Role.OWNER", "Role.MANAGER"):
            # An assignment into a User row is what "creates" one.
            if f"role={role}" in text or f"role = {role}" in text:
                writers.append(f"{path.name}: role={role}")
    assert not writers, f"something now creates these accounts: {writers}"


def test_the_shadowed_route_count_in_the_docstring_matches_the_map():
    """The comment above `ROUTE_PERMISSIONS` said 54 while the map held 73,
    and the review CLI repeated the stale figure to the operator reading
    the evidence. A count in prose beside the thing it counts is worth
    exactly one test."""
    from app.services import authz_shadow

    source = inspect.getsource(authz_shadow)
    actual = len(authz_shadow.ROUTE_PERMISSIONS)
    header = source.split("ROUTE_PERMISSIONS: Mapping")[0]
    assert f"the {actual} (method, rule)" in header, (
        f"the map holds {actual} routes; its comment says otherwise"
    )

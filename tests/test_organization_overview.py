"""DC9 / ORG-004 — the organization and branch overview page.

The page's whole value is that it is **read-only**: it shows an owner or
administrator what `flask installation show` and
`flask organization members` show, without giving them a way to change an
identity relationship through a browser. Most of what follows asserts that
property rather than the rendering, because the rendering is the easy part.

Also recorded here: `organization.view` reached no route when AUTH-007
granted it, and this is the requirement that gives it one. Holding it still
grants no authority to change anything.

ORG-005, ORG-006 and ORG-007 are **not** tested here because they are not
built: each states its acceptance criteria are still to be written from an
unresolved decision (D-ORG-01, D-ORG-02, D-ORG-03). See the MRDR.
"""

from __future__ import annotations

import pytest
from flask import g

from app.extensions import db as _db
from app.models.audit_log import AuditLog
from app.models.organization import BranchAssignment, OrganizationMembership
from app.models.user import Role
from app.services.installation import get_installation
from app.utils.permissions import Permission
from tests.authz_baseline_world import build_world, sign_in

HTML = {"Accept": "text/html"}
PATH = "/admin/organization"


@pytest.fixture
def w(db):
    return build_world()


@pytest.fixture
def manager(w):
    from app.services.workforce import change_role

    change_role(w.target_staff, Role.MANAGER.value, actor=w.accounts["admin"])
    _db.session.refresh(w.target_staff)
    return w.target_staff


def _as(client, user):
    sign_in(client, user)
    g.pop("current_user", None)


def _page(client, user):
    _as(client, user)
    response = client.get(PATH, headers=HTML)
    assert response.status_code == 200, response.status_code
    return response.get_data(as_text=True)


# --- the identity ----------------------------------------------------------------------


def test_the_page_shows_the_organization_branch_and_installation(w, client):
    identity = get_installation()
    page = _page(client, w.accounts["admin"])

    assert identity.organization_name in page
    assert identity.organization_public_id in page
    assert identity.branch_name in page
    assert identity.branch_public_id in page
    assert identity.installation_public_id in page


def test_it_shows_the_same_identity_the_cli_does(w, app):
    """ORG-004 exists so that reading this does not require shell access;
    the two must not be able to disagree, so both read one service."""
    runner = app.test_cli_runner()
    printed = runner.invoke(args=["installation", "show"]).output
    identity = get_installation()

    assert identity.organization_public_id in printed
    assert identity.branch_public_id in printed
    assert identity.installation_public_id in printed


def test_an_unlinked_installation_says_so_rather_than_showing_a_blank(w, client):
    """HQ synchronization is deferred (§C.2); the field exists only to say
    whether this installation has ever been linked."""
    page = _page(client, w.accounts["admin"])
    assert "not linked" in page
    assert "Linked to a head office" in page
    assert "No" in page


def test_rendering_the_page_contacts_nothing(w, client, monkeypatch):
    """Local-first: no synchronization, so no outbound request. If one were
    ever added, this fails rather than quietly reaching the network."""
    import urllib.request

    def refuse(*args, **kwargs):
        raise AssertionError("the organization page must not make a network request")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)
    assert "Organization" in _page(client, w.accounts["admin"])


# --- read-only -------------------------------------------------------------------------


def test_the_page_offers_no_way_to_change_anything(w, client):
    """The property that makes this page safe to show. Every change to this
    data has its own gated route, or is CLI-only by decision (D-AUTH-06)."""
    page = _page(client, w.accounts["admin"])
    body = page.split("qj-page-header", 1)[1]
    assert 'method="post"' not in body.lower()
    assert "<form" not in body.lower()


def test_only_the_one_read_only_route_exists_under_the_prefix(w, app):
    rules = [r for r in app.url_map.iter_rules() if str(r).startswith("/admin/organization")]
    assert len(rules) == 1
    assert sorted(rules[0].methods - {"HEAD", "OPTIONS"}) == ["GET"]


def test_opening_the_page_writes_nothing(w, client):
    before = (_db.session.query(AuditLog).count(),
              _db.session.query(OrganizationMembership).count(),
              _db.session.query(BranchAssignment).count())
    for _ in range(3):
        _page(client, w.accounts["admin"])
    assert (_db.session.query(AuditLog).count(),
            _db.session.query(OrganizationMembership).count(),
            _db.session.query(BranchAssignment).count()) == before


def test_it_points_at_the_routes_that_do_change_things(w, client):
    """Rather than offering the action itself, it says where the authority
    lives -- roles on the accounts page, ownership on the command line."""
    page = _page(client, w.accounts["admin"])
    assert "/admin/accounts" in page
    assert "command line" in page


# --- membership ------------------------------------------------------------------------


def test_every_member_is_listed_with_their_roles(w, client):
    page = _page(client, w.accounts["admin"])
    assert "Members" in page
    for name in ("staff", "admin"):
        assert w.accounts[name].username in page
    assert "Organization role" in page and "Branch assignments" in page


def test_a_customer_is_not_a_member(w, client):
    """Customers hold no workforce membership (D-AUTH-10), so they must not
    appear in an organization's member list."""
    page = _page(client, w.accounts["admin"])
    members = page.split("Members", 1)[1]
    assert w.accounts["customer"].username not in members
    assert w.customer_b.username not in members


def test_an_account_awaiting_approval_is_flagged(w, client):
    page = _page(client, w.accounts["admin"])
    assert "awaiting approval" in page            # the world has a pending staff account


def test_a_deactivated_account_is_flagged(w, client):
    page = _page(client, w.accounts["admin"])
    assert "deactivated" in page                  # the world has inactive accounts


def test_a_manager_appears_with_their_branch_role(w, client, manager):
    page = _page(client, w.accounts["admin"])
    assert manager.username in page
    assert "Manager" in page


# --- consistency: reported, never repaired ---------------------------------------------


def test_an_inconsistency_is_reported_and_not_repaired(w, client):
    """Repairing an identity relationship automatically would be a change
    no audit could later explain, so the page tells an operator instead."""
    from app.services.organization import check_consistency

    # An active membership with no branch assignment -- one of the
    # inconsistencies check_consistency() reports. Assignments key on the
    # membership, not the user.
    orphan = _db.session.query(OrganizationMembership).first()
    assert orphan is not None
    _db.session.query(BranchAssignment).filter_by(membership_id=orphan.id).delete()
    _db.session.commit()
    assert check_consistency()                     # there is now something to report

    before = _db.session.query(BranchAssignment).count()
    page = _page(client, w.accounts["admin"])

    assert "Needs an operator's attention" in page
    assert "Nothing has been changed" in page
    assert _db.session.query(BranchAssignment).count() == before    # nothing was repaired


def test_a_healthy_installation_shows_no_warning(w, client):
    from app.services.organization import check_consistency

    assert check_consistency() == []
    page = _page(client, w.accounts["admin"])
    assert "Needs an operator's attention" not in page


def test_a_broken_identity_is_reported_rather_than_a_server_error(w, client, monkeypatch):
    """The administrator who needs to see that the identity is unhealthy is
    exactly the person this page is for; a 500 would tell them less."""
    from app.services.installation import InstallationIdentityError
    import app.routes.organization as route_module

    def broken():
        raise InstallationIdentityError("no installation row found")

    monkeypatch.setattr(route_module, "get_installation", broken)
    page = _page(client, w.accounts["admin"])

    assert "identity could not be read" in page
    assert "no installation row found" in page
    assert "Nothing has been changed" in page


# --- authorization ---------------------------------------------------------------------


def test_it_is_gated_on_organization_view(w):
    """The permission AUTH-007 granted and nothing used until now."""
    from app.services.access import holds

    assert holds(w.accounts["admin"], Permission.ORGANIZATION_VIEW) is True


def test_a_branch_role_cannot_reach_it(w, client, manager):
    """``organization.view`` is organization-scoped, so a branch role never
    receives it -- the same single rule that keeps Managers out of the AI
    assistant."""
    from app.services.access import holds

    assert holds(manager, Permission.ORGANIZATION_VIEW) is False
    _as(client, manager)
    assert client.get(PATH, headers=HTML).status_code == 403


@pytest.mark.parametrize("actor", ["staff", "customer"])
def test_staff_and_customers_cannot_reach_it(w, client, actor):
    _as(client, w.accounts[actor])
    assert client.get(PATH, headers=HTML).status_code == 403


def test_an_anonymous_visitor_is_sent_to_sign_in(w, client):
    response = client.get(PATH, headers=HTML)
    assert response.status_code in (302, 401, 403)
    if response.status_code == 302:
        assert "/login" in response.headers["Location"]


def test_the_nav_link_follows_the_permission(w, client, manager):
    _as(client, w.accounts["admin"])
    assert PATH in client.get("/admin/accounts", headers=HTML).get_data(as_text=True)
    _as(client, manager)
    assert PATH not in client.get("/staff/orders", headers=HTML).get_data(as_text=True)

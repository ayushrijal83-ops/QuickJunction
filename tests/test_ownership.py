"""AUTH-014/015 (D-AUTH-06): Owner designation, transfer and recovery --
CLI-only, at most one Owner, eligible Admins only, atomic, audited."""

from __future__ import annotations

import contextlib
import json
from pathlib import Path

import pytest
import sqlalchemy as sa

from app.extensions import db as _db
from app.models.audit_log import AuditEvent, AuditLog
from app.models.organization import OrganizationMembership, OrganizationRole
from app.models.user import Role, User
from app.services import ownership
from app.services.auth_context import resolve_auth_context
from app.services.ownership import OwnershipError
from tests.conftest import make_user

REPO_ROOT = Path(__file__).resolve().parents[1]
WHO = {"operator": "site engineer", "reason": "restaurant opening"}


@contextlib.contextmanager
def refused(text):
    with pytest.raises(OwnershipError) as exc:
        yield
    assert text in json.dumps(exc.value.errors), exc.value.errors


def _admin(name, **kwargs):
    return make_user(username=name, email=f"{name}@example.com", role=Role.ADMIN, **kwargs)


def _roles(user):
    _db.session.expire_all()
    user = _db.session.get(User, user.id)
    membership = _db.session.query(OrganizationMembership).filter_by(user_id=user.id).one()
    return user.role, membership.organization_role


def _events(event):
    return [json.loads(r.metadata_json) for r in _db.session.query(AuditLog).filter_by(event_type=event)]


@pytest.fixture
def admins(installation_identity):
    return _admin("alice"), _admin("bob")


# --- designation ---------------------------------------------------------------------------


def test_an_eligible_admin_is_designated_owner_and_resolves_as_one(admins):
    alice, _ = admins
    change = ownership.designate_owner("alice", **WHO)
    assert change.new_owner == "alice" and change.previous_owner is None
    assert _roles(alice) == (Role.OWNER, OrganizationRole.OWNER)
    assert resolve_auth_context(_db.session.get(User, alice.id)).organization_role is OrganizationRole.OWNER
    (row,) = _events(AuditEvent.OWNER_DESIGNATED)
    assert row["new_owner_username"] == "alice" and row["previous_owner_user_id"] is None
    assert row["operator"] == "site engineer" and row["reason"] == "restaurant opening"
    assert row["channel"] == "cli"


def test_at_most_one_owner(admins):
    ownership.designate_owner("alice", **WHO)
    with refused("already has an Owner"):
        ownership.designate_owner("bob", **WHO)
    assert _roles(admins[1]) == (Role.ADMIN, OrganizationRole.ADMIN)


@pytest.mark.parametrize("make", [
    lambda: make_user(username="cook", email="cook@example.com", role=Role.STAFF),
    lambda: _admin("gone", is_active=False),
    lambda: _admin("stray", enroll=False),
    lambda: make_user(username="diner", email="diner@example.com"),
], ids=["staff", "inactive_admin", "unenrolled_admin", "customer"])
def test_only_an_active_eligible_admin_can_become_owner(installation_identity, make):
    user = make()
    with refused("eligible Organization Admin"):
        ownership.designate_owner(user.username, **WHO)
    assert ownership.current_owner() is None


def test_reason_and_operator_are_required(admins):
    with refused("reason"):
        ownership.designate_owner("alice", operator="x", reason=" ")
    with refused("operator"):
        ownership.designate_owner("alice", operator="", reason="why")


# --- transfer ------------------------------------------------------------------------------


def test_transfer_is_atomic_and_swaps_both_roles(admins):
    alice, bob = admins
    ownership.designate_owner("alice", **WHO)
    change = ownership.transfer_ownership("bob", confirm="bob", **WHO)
    assert (change.previous_owner, change.new_owner) == ("alice", "bob")
    assert _roles(alice) == (Role.ADMIN, OrganizationRole.ADMIN)
    assert _roles(bob) == (Role.OWNER, OrganizationRole.OWNER)
    (row,) = _events(AuditEvent.OWNER_TRANSFERRED)
    assert (row["previous_owner_username"], row["new_owner_username"]) == ("alice", "bob")


def test_transfer_needs_the_exact_confirmation(admins):
    ownership.designate_owner("alice", **WHO)
    with refused("Confirmation"):
        ownership.transfer_ownership("bob", confirm="bobb", **WHO)
    assert _roles(admins[0]) == (Role.OWNER, OrganizationRole.OWNER)


def test_transfer_from_a_deactivated_owner_points_to_recovery(admins):
    ownership.designate_owner("alice", **WHO)
    _db.session.get(User, admins[0].id).is_active = False
    _db.session.commit()
    with refused("recovery"):
        ownership.transfer_ownership("bob", confirm="bob", **WHO)


def test_a_failed_transfer_leaves_everything_as_it_was(admins, monkeypatch):
    ownership.designate_owner("alice", **WHO)

    def boom(*args, **kwargs):
        raise RuntimeError("audit store down")

    monkeypatch.setattr(ownership, "record_event", boom)
    with pytest.raises(RuntimeError):
        ownership.transfer_ownership("bob", confirm="bob", **WHO)
    _db.session.rollback()
    assert _roles(admins[0]) == (Role.OWNER, OrganizationRole.OWNER)
    assert _roles(admins[1]) == (Role.ADMIN, OrganizationRole.ADMIN)


# --- recovery ------------------------------------------------------------------------------


def test_recovery_moves_ownership_from_a_deactivated_owner(admins):
    alice, bob = admins
    ownership.designate_owner("alice", **WHO)
    _db.session.get(User, alice.id).is_active = False
    _db.session.commit()
    change = ownership.recover_ownership("bob", confirm="bob", **WHO)
    assert change.event is AuditEvent.OWNER_RECOVERED
    assert _roles(alice) == (Role.ADMIN, OrganizationRole.ADMIN)
    assert _roles(bob) == (Role.OWNER, OrganizationRole.OWNER)


def test_recovery_stops_when_no_eligible_admin_exists(installation_identity):
    owner = make_user(username="theowner", email="theowner@example.com", role=Role.OWNER)
    with refused("Supervised recovery is required"):
        ownership.recover_ownership("theowner", confirm="theowner", **WHO)
    assert _roles(owner) == (Role.OWNER, OrganizationRole.OWNER)


# --- CLI-only ------------------------------------------------------------------------------


def test_no_route_or_template_reaches_the_ownership_service():
    offenders = [p.relative_to(REPO_ROOT).as_posix() for p in (REPO_ROOT / "app" / "routes").glob("*.py")
                 if "services.ownership" in p.read_text(encoding="utf-8")
                 or "import ownership" in p.read_text(encoding="utf-8")]
    assert offenders == []


def test_cli_designate_transfer_and_show(app, admins):
    runner = app.test_cli_runner()
    result = runner.invoke(args=["owner", "designate", "alice", "--operator", "eng", "--reason", "opening"])
    assert result.exit_code == 0, result.output
    assert "owner_designated: - -> alice" in result.output
    result = runner.invoke(args=["owner", "transfer", "bob", "--operator", "eng", "--reason", "sold"], input="bob\n")
    assert result.exit_code == 0, result.output
    assert "owner_transferred: alice -> bob" in result.output
    result = runner.invoke(args=["owner", "show"])
    assert "Owner:            bob (active)" in result.output and "alice" in result.output


def test_cli_refusal_exits_1_and_changes_nothing(app, admins):
    runner = app.test_cli_runner()
    result = runner.invoke(args=["owner", "transfer", "bob", "--operator", "eng", "--reason", "x"], input="bob\n")
    assert result.exit_code == 1
    assert "Nothing was changed" in result.output
    assert ownership.current_owner() is None

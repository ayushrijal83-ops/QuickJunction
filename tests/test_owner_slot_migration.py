"""DC1 S1: migration 6c2d9e4f7a13 (the Owner slot, and the Owner/Manager roles).

The approved S1 acceptance criteria, in the order Revision 3.3 lists them:

- P1-P4: the read-only preflight refuses an existing Owner membership, two
  Owners in one organization, a Manager assignment, an inexact ``users.role``
  value and an audit row of a new type -- each leaving the version, the schema
  and every row exactly as they were.
- S-a..S-g: the Owner slot. One Owner per organization whatever its status; a
  revoked Owner still blocks a second; non-Owner and NULL rows never collide;
  two organizations may each have one.
- I-1/I-2: the slot's behaviour with the role CHECK disabled, which is what
  makes it an independent guarantee rather than a restatement of the CHECK.
  Its documented boundary (tabs and internal spaces are *not* folded) is
  pinned here rather than claimed as covered.
- F-1..F-4: a failure part-way through the MySQL DDL, then a rerun that
  completes -- the approved deviation (D-S1-MIGRATION-RECOVERY, option B)
  from O3.3's refuse-and-recover precedent. MySQL only; FK5-FK7 below cover
  the same ground on SQLite.
- D-1..D-3: a clean upgrade, an upgrade over populated data, and a downgrade
  that refuses while owner or manager data exists.
- FK1..FK9: SQLite foreign-key handling around the two table rebuilds
  (D-S1-SQLITE-FK) -- a populated upgrade with enforcement on, the SET NULL
  and CASCADE children that a rebuild would silently destroy, a fresh
  connection, failure injection at five points with the enforcement that must
  come back, the partial states a rerun recovers from and the ambiguous ones
  it refuses, and an upgrade/downgrade/upgrade cycle. These tests force
  enforcement on themselves; the section comment above them says why the rest
  of the suite cannot see it.

SQLite does leave partial migration state. Alembic reports non-transactional
DDL for SQLite, and ``CREATE TABLE`` runs outside pysqlite's implicit
transaction, so an interrupted rebuild leaves its ``_alembic_tmp_<table>``
working copy behind. An earlier version of this file claimed otherwise.

Runs on the TEST_DATABASE_URL MySQL database when one is set, otherwise on a
scratch SQLite file; the ``test_mysql_*`` tests run only on MySQL.
"""

from __future__ import annotations

import contextlib
import importlib

import pytest
import sqlalchemy as sa
from flask_migrate import downgrade, upgrade

from app.extensions import db
from app.models.user import Role
from tests.conftest import wipe_mysql_schema
from tests.test_installation_migration import MYSQL_URL, _app, _release, _snapshot, _tables
from tests.test_organization_migration import _account, _seed_every_kind_of_account

MIG = importlib.import_module("migrations.versions.6c2d9e4f7a13_add_owner_slot_and_manager_roles")
S1 = "6c2d9e4f7a13"
O3 = "9a3e6c1d7b54"

mysql_only = pytest.mark.skipif(not MYSQL_URL, reason="needs TEST_DATABASE_URL=mysql+pymysql://...*_test")


@pytest.fixture(autouse=True)
def _leave_shared_mysql_schema_empty():
    yield
    wipe_mysql_schema(MYSQL_URL)


@pytest.fixture
def scratch(tmp_path):
    application = _app(tmp_path, "owner_slot.db")
    with application.app_context():
        try:
            yield tmp_path / "owner_slot.db"
        finally:
            db.session.remove()
            db.engine.dispose()


# --- helpers ----------------------------------------------------------------------------------


def _scalar(sql, **params):
    with db.engine.connect() as conn:
        return conn.execute(sa.text(sql), params).scalar()


def _rows(sql, **params):
    with db.engine.connect() as conn:
        return conn.execute(sa.text(sql), params).all()


def _exec(sql, **params):
    with db.engine.begin() as conn:
        conn.execute(sa.text(sql), params)


def _version():
    return _scalar("SELECT version_num FROM alembic_version")


def _is_mysql():
    return db.engine.dialect.name == "mysql"


def _structure():
    """Columns, indexes and CHECK names of every table S1 touches -- enough to
    prove a rerun lands on exactly the schema a clean upgrade produces, with
    nothing duplicated."""
    inspector = sa.inspect(db.engine)
    shape = {}
    for table in ("organization_memberships", "users", "audit_logs"):
        shape[table] = (
            sorted((c["name"], str(c["type"])) for c in inspector.get_columns(table)),
            sorted((i["name"], tuple(i["column_names"]), bool(i["unique"]))
                   for i in inspector.get_indexes(table)),
            sorted(c["name"] for c in inspector.get_check_constraints(table)),
            sorted(tuple(u["column_names"]) for u in inspector.get_unique_constraints(table)),
        )
    return shape


def _data(tables):
    """Every row of every listed table, by name, ignoring the generated slot
    column. ``_snapshot``'s ``SELECT *`` would report the new (always NULL)
    column as a difference, which is a schema change, not a data change."""
    snap = {}
    with db.engine.connect() as conn:
        inspector = sa.inspect(conn)
        for table in sorted(tables):
            columns = [c["name"] for c in inspector.get_columns(table) if c["name"] != MIG.SLOT_COLUMN]
            rows = conn.execute(sa.text(f"SELECT {', '.join(columns)} FROM {table}")).all()
            snap[table] = (columns, sorted((tuple(r) for r in rows), key=repr))
    return snap


def _slot_present():
    with db.engine.connect() as conn:
        return (MIG._column_present(conn, MIG.ORG, MIG.SLOT_COLUMN),
                MIG._index_present(conn, MIG.ORG, MIG.SLOT_INDEX))


def _at_o3():
    """A database migrated to the revision before S1, with representative data:
    accounts in every state, each workforce one carrying the membership and
    assignment the O2 services would have given it (the accounts are created
    after the backfill ran, so they are written here the same way it would)."""
    _release()
    upgrade(revision=O3)
    _seed_every_kind_of_account()
    _release()
    _seed_memberships()


def _seed_memberships():
    """One membership per workforce account, plus its branch assignment, with
    the roles migration 9a3e6c1d7b54 backfills: ``admin``/NULL for an ADMIN,
    NULL/``staff`` for a STAFF account."""
    organization = _local_organization_id()
    branch = _scalar("SELECT id FROM branches ORDER BY id LIMIT 1")
    accounts = _rows("SELECT id, role FROM users WHERE role IN ('admin', 'staff') ORDER BY id")
    for user_id, role in accounts:
        if _scalar("SELECT COUNT(*) FROM organization_memberships WHERE user_id = :u", u=user_id):
            continue
        organization_role = "admin" if role == "admin" else None
        _insert_membership(organization, user_id, organization_role)
        membership = _scalar("SELECT id FROM organization_memberships WHERE user_id = :u", u=user_id)
        _exec("INSERT INTO branch_assignments (organization_id, membership_id, branch_id, status, "
              "branch_role, created_at) VALUES (:o, :m, :b, 'active', :r, CURRENT_TIMESTAMP)",
              o=organization, m=membership, b=branch, r=None if role == "admin" else "staff")


def _membership_ids():
    with db.engine.connect() as conn:
        return [r[0] for r in conn.execute(sa.text(
            "SELECT id FROM organization_memberships ORDER BY id")).all()]


def _insert_membership(organization_id, user_id, role, status="active", revoked_at=None):
    """A membership row written directly: the services refuse an owner role, and
    these tests need the states only raw SQL (or a future stage) can produce."""
    _exec("INSERT INTO organization_memberships (organization_id, user_id, status, organization_role, "
          "created_at, revoked_at) VALUES (:o, :u, :s, :r, CURRENT_TIMESTAMP, :ra)",
          o=organization_id, u=user_id, s=status, r=role, ra=revoked_at)


def _new_user(username, role=Role.STAFF):
    user = _account(username, role)
    db.session.commit()
    uid = user.id
    _release()
    return uid


def _local_organization_id():
    return _scalar("SELECT id FROM organizations ORDER BY id LIMIT 1")


@contextlib.contextmanager
def _fail_on(fragment):
    """Make the first statement containing ``fragment`` fail, through the engine
    Flask-Migrate's env.py uses (the same mechanism tests/test_membership_roles_
    migration.py uses: Alembic loads a revision file without registering it in
    sys.modules, so the migration module itself cannot be patched)."""
    fired: list[str] = []

    def raise_on(conn, cursor, statement, parameters, context, executemany):
        if fragment in statement:
            fired.append(statement)
            raise RuntimeError(f"simulated failure at: {fragment}")
    sa.event.listen(db.engine, "before_cursor_execute", raise_on)
    try:
        # Yields the list of statements the injection fired on. Flask-Migrate
        # turns a migration error into ``SystemExit``, which carries only the
        # exit status -- so the message is gone by the time a test sees it, and
        # asserting the injection fired has to be done here rather than by
        # matching on the exception text.
        yield fired
    finally:
        sa.event.remove(db.engine, "before_cursor_execute", raise_on)


#: The membership role CHECK, declared by 9a3e6c1d7b54 (not by S1), named
#: here because the slot test has to switch off *this* constraint -- the one
#: on the table it writes to.
MEMBERSHIP_ROLE_CHECK = "ck_organization_memberships_organization_role"


@contextlib.contextmanager
def _check_not_enforced():
    """MySQL 8.0.16+: turn the **membership** role CHECK off, so what refuses a
    collision is the slot's own doing. Restored even when the test fails.

    This used to disable ``ck_users_role`` on ``users`` instead, which is a
    different constraint on a different table from the one the test writes to
    (``organization_memberships``). The consequence was worse than a failure:
    the ``collides=True`` variants passed because the *membership* CHECK
    rejected them, so a test whose whole purpose is to show the slot works on
    its own was in fact demonstrating the CHECK. It only came to light the
    first time this file ran on MySQL, since the SQLite path skips it.
    """
    _exec(f"ALTER TABLE organization_memberships ALTER CHECK {MEMBERSHIP_ROLE_CHECK} NOT ENFORCED")
    try:
        yield
    finally:
        _exec(f"ALTER TABLE organization_memberships ALTER CHECK {MEMBERSHIP_ROLE_CHECK} ENFORCED")


def _refused(sql_callable):
    """A unique-index violation, whichever driver reports it."""
    from sqlalchemy.exc import IntegrityError, OperationalError
    with pytest.raises((IntegrityError, OperationalError)) as exc:
        sql_callable()
    return str(exc.value)


# --- P1-P4: the preflight refuses, and changes nothing -----------------------------------------


def _assert_refused_without_changing_anything(fragment):
    tables = _tables() - {"alembic_version"}
    before = _snapshot(tables)
    structure = _structure()

    with db.engine.connect() as conn, pytest.raises(MIG.OwnerSlotRefused) as exc:
        MIG._preflight(conn)
    message = str(exc.value)
    assert "Nothing was changed." in message
    assert fragment in message, message

    assert _version() == O3
    assert _snapshot(tables) == before
    assert _structure() == structure
    assert _slot_present() == (False, False)
    return message


def test_p1_an_existing_owner_membership_is_refused(scratch):
    _at_o3()
    membership = _membership_ids()[0]
    _exec("UPDATE organization_memberships SET organization_role = 'owner' WHERE id = :i", i=membership)
    message = _assert_refused_without_changing_anything("already hold the owner role")
    assert str(membership) in message        # the row is named, so an operator can find it


def test_p2_two_owners_in_one_organization_are_refused(scratch):
    _at_o3()
    first, second = _membership_ids()[:2]
    _exec("UPDATE organization_memberships SET organization_role = 'owner' WHERE id IN (:a, :b)",
          a=first, b=second)
    message = _assert_refused_without_changing_anything("more than one Owner membership")
    assert "already hold the owner role" in message


def test_p3_a_manager_assignment_is_refused(scratch):
    _at_o3()
    assignment = _scalar("SELECT id FROM branch_assignments ORDER BY id LIMIT 1")
    _exec("UPDATE branch_assignments SET branch_role = 'manager' WHERE id = :i", i=assignment)
    _assert_refused_without_changing_anything("hold the manager branch role")


def test_p3b_an_audit_row_of_a_new_event_type_is_refused(scratch):
    _at_o3()
    # The O3 CHECK does not list it, so the row has to go in with the CHECK off;
    # on SQLite a direct INSERT of an unlisted value is refused, so this is the
    # MySQL-shaped case. Both dialects are covered by the preflight query itself.
    if not _is_mysql():
        pytest.skip("the narrower CHECK refuses the row on SQLite; covered on MySQL")
    _exec(f"ALTER TABLE audit_logs ALTER CHECK {MIG.AUDIT_CHECK} NOT ENFORCED")
    try:
        _exec("INSERT INTO audit_logs (event_type, success, created_at) "
              "VALUES ('owner_designated', 1, CURRENT_TIMESTAMP)")
        _assert_refused_without_changing_anything("already carry a new event type")
    finally:
        _exec("DELETE FROM audit_logs WHERE event_type = 'owner_designated'")
        _exec(f"ALTER TABLE audit_logs ALTER CHECK {MIG.AUDIT_CHECK} ENFORCED")


def test_p4_the_refusal_names_the_repair_route_and_never_repairs_anything(scratch):
    _at_o3()
    membership = _membership_ids()[0]
    before_role = _scalar("SELECT organization_role FROM organization_memberships WHERE id = :i", i=membership)
    _exec("UPDATE organization_memberships SET organization_role = 'owner' WHERE id = :i", i=membership)

    message = _assert_refused_without_changing_anything("already hold the owner role")
    assert MIG.RECOVERY_GUIDE in message
    # Still 'owner': the migration demoted nothing to make itself pass.
    assert _scalar("SELECT organization_role FROM organization_memberships WHERE id = :i",
                   i=membership) == "owner"
    assert before_role != "owner"


# --- D-1/D-2: the upgrade itself ---------------------------------------------------------------


def test_d1_upgrade_adds_the_slot_the_index_and_both_widened_checks(scratch):
    _release()
    upgrade(revision=S1)
    assert _version() == S1
    assert _slot_present() == (True, True)
    with db.engine.connect() as conn:
        assert MIG._check_state(MIG._check_clause(conn, MIG.USERS, MIG.ROLE_CHECK),
                                MIG.ROLES_BEFORE, MIG.ROLES_AFTER) == "new"
        assert MIG._check_state(MIG._check_clause(conn, MIG.AUDIT, MIG.AUDIT_CHECK),
                                MIG.EVENTS_BEFORE, MIG.EVENTS_AFTER) == "new"


def test_d2_upgrading_populated_data_changes_no_row(scratch):
    _at_o3()
    tables = _tables() - {"alembic_version"}
    before = _data(tables)

    _release()
    upgrade(revision=S1)

    assert _version() == S1
    assert _data(tables) == before, "S1 must not change any existing row"


def test_the_migration_event_list_matches_the_model_enum(scratch):
    """The revision hard-codes its allow-list (revisions never import app code),
    so this is what keeps the two from drifting. Since the completion
    campaign's migration (7d3e1f5a9c20) widened the list again, the chain is
    checked link by link: S1's list is exactly what that revision starts
    from, and its list is exactly the model enum."""
    from app.models.audit_log import AuditEvent

    campaign = importlib.import_module("migrations.versions.7d3e1f5a9c20_add_completion_campaign_audit_events")
    assert tuple(MIG.EVENTS_AFTER) == tuple(campaign.EVENTS_BEFORE)
    assert set(campaign.EVENTS_AFTER) == {e.value for e in AuditEvent}
    assert len(set(MIG.EVENTS_AFTER)) == len(MIG.EVENTS_AFTER)
    assert tuple(MIG.EVENTS_BEFORE) + MIG.EVENTS_NEW == MIG.EVENTS_AFTER


def test_n3_the_undecided_denial_event_is_not_in_the_migration(scratch):
    """D-S10 is open: no refusal event type may be created by S1."""
    assert not any("denied" in event for event in MIG.EVENTS_AFTER)


def test_n4_the_new_roles_exist_but_nothing_writes_them(scratch):
    assert [r.value for r in Role] == ["admin", "staff", "customer", "owner", "manager"]
    _at_o3()
    _release()
    upgrade(revision=S1)
    assert _scalar("SELECT COUNT(*) FROM users WHERE role IN ('owner', 'manager')") == 0
    assert _scalar("SELECT COUNT(*) FROM organization_memberships WHERE organization_role = 'owner'") == 0
    assert _scalar("SELECT COUNT(*) FROM branch_assignments WHERE branch_role = 'manager'") == 0


# --- S-a..S-e: the Owner slot, on either dialect -----------------------------------------------


def test_s_a_to_c_one_owner_per_organization_whatever_its_status(scratch):
    _at_o3()
    _release()
    upgrade(revision=S1)
    organization = _local_organization_id()

    first = _new_user("slot_one")
    _insert_membership(organization, first, "owner")                       # S-a
    assert _scalar("SELECT owner_organization_id FROM organization_memberships "
                   "WHERE user_id = :u", u=first) == organization

    second = _new_user("slot_two")
    message = _refused(lambda: _insert_membership(organization, second, "owner"))   # S-b
    assert "owner" in message.lower() or "unique" in message.lower()

    # S-c: revoking the first Owner does not free the slot.
    _exec("UPDATE organization_memberships SET status = 'revoked', revoked_at = CURRENT_TIMESTAMP "
          "WHERE user_id = :u", u=first)
    _refused(lambda: _insert_membership(organization, second, "owner"))


def test_s_d_non_owner_and_null_rows_never_collide(scratch):
    _at_o3()
    _release()
    upgrade(revision=S1)
    organization = _local_organization_id()

    for name, role in (("slot_admin_a", "admin"), ("slot_admin_b", "admin"),
                       ("slot_null_a", None), ("slot_null_b", None)):
        _insert_membership(organization, _new_user(name), role)

    assert _scalar("SELECT COUNT(*) FROM organization_memberships "
                   "WHERE owner_organization_id IS NOT NULL") == 0


def test_s_e_each_organization_may_have_its_own_owner(scratch):
    """Not a state one installation can reach (one database serves one
    organization), but the index must be scoped per organization, not global."""
    _at_o3()
    _release()
    upgrade(revision=S1)
    first_org = _local_organization_id()
    _exec("INSERT INTO organizations (public_id, name, created_at) "
          "VALUES ('slot-test-org-public-id-0000000000', 'Second', CURRENT_TIMESTAMP)")
    second_org = _scalar("SELECT id FROM organizations WHERE name = 'Second'")

    _insert_membership(first_org, _new_user("slot_owner_a"), "owner")
    _insert_membership(second_org, _new_user("slot_owner_b"), "owner")

    assert _scalar("SELECT COUNT(*) FROM organization_memberships "
                   "WHERE owner_organization_id IS NOT NULL") == 2


# --- S-f / I-1 / I-2: the CHECK is canonical; the slot folds case and spaces --------------------


@pytest.mark.parametrize("variant", ["OWNER", "Owner", "owner ", " owner", "ówner", "owner\t"])
def test_s_f_the_role_check_refuses_every_variant_of_the_canonical_value(scratch, variant):
    _at_o3()
    _release()
    upgrade(revision=S1)
    organization = _local_organization_id()
    user = _new_user("slot_variant")
    _refused(lambda: _insert_membership(organization, user, variant))


@pytest.mark.parametrize("variant, collides", [
    ("OWNER", True), ("Owner", True), ("owner ", True), (" owner", True),
    # The documented boundary: TRIM/LOWER fold case and ordinary spaces only.
    ("owner\t", False), ("ow ner", False),
])
def test_i1_i2_the_slot_stands_on_its_own_with_the_check_disabled(scratch, variant, collides):
    """With the CHECK off, a collision is the slot's doing alone. This pins what
    the slot does and does not catch (D-S1-OWNER-SLOT)."""
    _at_o3()
    _release()
    upgrade(revision=S1)
    organization = _local_organization_id()
    canonical = _new_user("slot_canonical")
    _insert_membership(organization, canonical, "owner")
    other = _new_user("slot_other")

    if _is_mysql():
        context = _check_not_enforced()
    else:
        pytest.skip("SQLite cannot disable a CHECK in place; MySQL covers this")
    with context:
        if collides:
            message = _refused(lambda: _insert_membership(organization, other, variant))
            # The slot, not a CHECK: with the CHECK switched off the only thing
            # left to refuse this is the unique index on the generated column.
            assert MIG.SLOT_INDEX in message, message
        else:
            _insert_membership(organization, other, variant)
            assert _scalar("SELECT owner_organization_id FROM organization_memberships "
                           "WHERE user_id = :u", u=other) is None
            # Remove it before the CHECK is switched back on. MySQL validates
            # the rows already in the table when a CHECK is re-enabled, and
            # this row is non-canonical on purpose -- leaving it behind makes
            # the context manager's own restore fail, which is how this case
            # first failed on MySQL. Deleting it changes nothing about what
            # was just asserted: the slot had already ignored the value.
            _exec("DELETE FROM organization_memberships WHERE user_id = :u", u=other)


def test_i2_sqlite_slot_behaviour_without_a_check(scratch):
    """The same independence on SQLite, which cannot disable a CHECK: a table
    carrying the slot and its index but no role CHECK at all."""
    if _is_mysql():
        pytest.skip("MySQL is covered by the ALTER CHECK NOT ENFORCED test")
    _exec("CREATE TABLE slot_probe (id INTEGER PRIMARY KEY, organization_id INT NOT NULL, "
          "organization_role TEXT, owner_organization_id INT GENERATED ALWAYS AS "
          "(CASE WHEN TRIM(LOWER(organization_role)) = 'owner' THEN organization_id END) VIRTUAL)")
    _exec("CREATE UNIQUE INDEX uq_slot_probe_one_owner ON slot_probe (owner_organization_id)")
    _exec("INSERT INTO slot_probe (organization_id, organization_role) VALUES (1, 'owner')")

    for variant in ("OWNER", "Owner", "owner ", " owner"):
        _refused(lambda v=variant: _exec(
            "INSERT INTO slot_probe (organization_id, organization_role) VALUES (1, :r)", r=v))
    # The documented boundary, pinned rather than claimed.
    _exec("INSERT INTO slot_probe (organization_id, organization_role) VALUES (1, 'owner\t')")
    _exec("INSERT INTO slot_probe (organization_id, organization_role) VALUES (1, 'ow ner')")


# --- D-3: downgrade ----------------------------------------------------------------------------


def test_d3_downgrade_removes_exactly_what_the_upgrade_added(scratch):
    _at_o3()
    structure_o3 = _structure()
    _release()
    upgrade(revision=S1)
    assert _structure() != structure_o3

    _release()
    downgrade(revision=O3)
    assert _version() == O3
    assert _slot_present() == (False, False)
    assert _structure() == structure_o3


@pytest.mark.parametrize("setup, fragment", [
    ("owner_membership", "hold the owner role"),
    ("owner_user", "hold the owner or manager role"),
    ("manager_assignment", "hold the manager branch role"),
])
def test_d3_downgrade_refuses_data_it_cannot_represent(scratch, setup, fragment):
    _at_o3()
    _release()
    upgrade(revision=S1)
    organization = _local_organization_id()

    if setup == "owner_membership":
        _insert_membership(organization, _new_user("down_owner"), "owner")
    elif setup == "owner_user":
        _exec("UPDATE users SET role = 'owner' WHERE username = 'mig_admin'")
    else:
        _exec("UPDATE branch_assignments SET branch_role = 'manager' WHERE id = "
              "(SELECT id FROM (SELECT MIN(id) AS id FROM branch_assignments) t)")

    tables = _tables() - {"alembic_version"}
    before = _snapshot(tables)
    with db.engine.connect() as conn, pytest.raises(MIG.OwnerSlotDowngradeRefused) as exc:
        MIG._downgrade_preflight(conn)
    assert fragment in str(exc.value)
    assert "Nothing was dropped." in str(exc.value)
    assert _snapshot(tables) == before
    assert _slot_present() == (True, True)


# --- F-1..F-4: a partial MySQL failure, and the rerun that completes ----------------------------


@mysql_only
@pytest.mark.parametrize("fragment, expect_after_failure", [
    # F-1: the column committed, its index never ran.
    (f"CREATE UNIQUE INDEX {MIG.SLOT_INDEX}", (True, False)),
    # F-2: column and index committed, the users CHECK never ran.
    (f"ADD CONSTRAINT {MIG.ROLE_CHECK}", (True, True)),
    # F-3: everything but the audit allow-list.
    (f"ADD CONSTRAINT {MIG.AUDIT_CHECK}", (True, True)),
])
def test_mysql_f1_to_f3_a_partial_failure_reruns_to_a_clean_schema(scratch, fragment,
                                                                   expect_after_failure):
    _at_o3()
    tables = _tables() - {"alembic_version"}
    rows_before = _data(tables)

    # ``SystemExit``, not ``Exception``: Flask-Migrate catches the migration
    # error and exits, and SystemExit derives from BaseException, so
    # ``pytest.raises(Exception)`` does not catch it. These tests are
    # MySQL-only, so that mistake stayed invisible until the suite first ran
    # on MySQL.
    with _fail_on(fragment) as fired:
        with pytest.raises(SystemExit):
            _release()
            upgrade(revision=S1)
        assert fired, "the injected failure never fired, so this proves nothing"

    # MySQL commits each DDL statement, so the earlier ones survive; the version
    # is not stamped, because the migration did not finish.
    assert _version() == O3
    assert _slot_present() == expect_after_failure
    assert _data(tables) == rows_before, "a failed run must not change data"

    # The rerun completes: each step adds only what is missing.
    _release()
    upgrade(revision=S1)
    assert _version() == S1
    assert _slot_present() == (True, True)
    assert _data(tables) == rows_before

    partial = _structure()

    # ... and lands on exactly the schema a clean upgrade produces.
    wipe_mysql_schema(MYSQL_URL)
    _release()
    upgrade(revision=O3)
    _seed_every_kind_of_account()
    _release()
    upgrade(revision=S1)
    assert partial == _structure(), "a rerun's schema must equal a clean upgrade's"


@mysql_only
def test_mysql_f4_a_second_run_after_success_changes_nothing(scratch):
    _at_o3()
    _release()
    upgrade(revision=S1)
    structure, rows = _structure(), _snapshot(_tables() - {"alembic_version"})

    _release()
    upgrade(revision=S1)          # already at head: Alembic runs nothing

    assert _version() == S1
    assert _structure() == structure
    assert _snapshot(_tables() - {"alembic_version"}) == rows


@mysql_only
def test_mysql_no_object_is_duplicated_after_a_rerun(scratch):
    _at_o3()
    with _fail_on(f"CREATE UNIQUE INDEX {MIG.SLOT_INDEX}") as fired:
        with pytest.raises(SystemExit):          # see the note in F-1..F-3 above
            _release()
            upgrade(revision=S1)
        assert fired, "the injected failure never fired, so this proves nothing"
    _release()
    upgrade(revision=S1)

    assert _scalar("SELECT COUNT(*) FROM information_schema.COLUMNS WHERE TABLE_SCHEMA = DATABASE() "
                   "AND TABLE_NAME = 'organization_memberships' AND COLUMN_NAME = :c",
                   c=MIG.SLOT_COLUMN) == 1
    assert _scalar("SELECT COUNT(DISTINCT SEQ_IN_INDEX) FROM information_schema.STATISTICS "
                   "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = 'organization_memberships' "
                   "AND INDEX_NAME = :i AND NON_UNIQUE = 0", i=MIG.SLOT_INDEX) == 1
    for table, check in (("users", MIG.ROLE_CHECK), ("audit_logs", MIG.AUDIT_CHECK)):
        assert _scalar("SELECT COUNT(*) FROM information_schema.TABLE_CONSTRAINTS "
                       "WHERE CONSTRAINT_SCHEMA = DATABASE() AND TABLE_NAME = :t "
                       "AND CONSTRAINT_NAME = :n AND CONSTRAINT_TYPE = 'CHECK'",
                       t=table, n=check) == 1


@mysql_only
def test_mysql_the_role_check_is_byte_exact_after_the_upgrade(scratch):
    """The widened CHECK must still refuse case, accent and padding variants --
    the property the CAST(... AS BINARY) form exists for."""
    _at_o3()
    _release()
    upgrade(revision=S1)
    for variant in ("Admin", "ADMIN", "ádmin", "admin ", "Owner", "OWNER", "owner "):
        _refused(lambda v=variant: _exec(
            "INSERT INTO users (username, email, password_hash, role, is_active, session_version, "
            "staff_approved, created_at, updated_at) VALUES (:n, :e, 'x', :r, 1, 0, 0, "
            "CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
            n=f"exact_{variant.strip()}_{len(variant)}", e=f"exact{len(variant)}@example.com", r=variant))
    # The canonical values are accepted.
    for value in ("admin", "staff", "customer", "owner", "manager"):
        _exec("INSERT INTO users (username, email, password_hash, role, is_active, session_version, "
              "staff_approved, created_at, updated_at) VALUES (:n, :e, 'x', :r, 1, 0, 0, "
              "CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
              n=f"canon_{value}", e=f"canon_{value}@example.com", r=value)


# --- FK1-FK9: SQLite foreign-key handling around the table rebuilds ----------------------------
#
# S1 replaces two CHECKs, which SQLite can only do by rebuilding the table:
# Alembic batch mode copies it, DROPs the original and renames the copy. With
# foreign-key enforcement on, that DROP runs an implicit DELETE FROM and fires
# every ON DELETE action pointing at ``users`` -- 9 RESTRICT (the drop fails),
# 8 SET NULL and 1 CASCADE (rows silently nulled or deleted, with the migration
# reporting success). The migration therefore holds enforcement off around each
# rebuild and proves, at every step, that the pragma did what it was told.
#
# These tests have to force enforcement on themselves. The suite's pooled
# SQLite connection is not enforcing anything: migration c2d5f8a1b3e6 turns the
# pragma off for its own batch copies and its re-enabling is silently ignored,
# because by then the copy's INSERT has opened a transaction and SQLite refuses
# a foreign_keys change inside one. A real installation is past that revision
# and upgrades on a connection app/extensions.py has set to ON -- which is what
# ``_foreign_keys_enforced`` and ``_fresh_connection`` reproduce here.


sqlite_only = pytest.mark.skipif(bool(MYSQL_URL), reason="SQLite-only foreign-key handling")

SET_NULL_CHILDREN = (("audit_logs", "user_id"), ("organization_memberships", "created_by_id"),
                     ("organization_memberships", "revoked_by_id"),
                     ("branch_assignments", "revoked_by_id"))
CASCADE_CHILDREN = (("customer_preferences", "user_id"),)
RESTRICT_CHILDREN = (("organization_memberships", "user_id"), ("orders", "user_id"),
                     ("payment_ledger_entries", "recorded_by_id"), ("payments", "recorded_by_id"),
                     ("reservations", "user_id"), ("stock_movements", "actor_id"),
                     ("account_tokens", "user_id"))


def _populated_at_o3():
    """A trading installation at the revision before S1: accounts of every kind
    with memberships and assignments of every lifecycle variant, plus orders,
    ledger payments and a refund, a legacy payment, a reservation, inventory, an
    account token and a customer preference -- the child rows that make a
    ``users`` rebuild dangerous."""
    from tests.test_membership_roles_migration import _populated_o2

    _populated_o2()
    _release()
    upgrade(revision=O3)
    _release()


@contextlib.contextmanager
def _fresh_connection():
    """Drop every pooled connection, so the next one is created by the engine
    and configured by app/extensions.py exactly as an installation's would be."""
    _release()
    db.engine.dispose()
    yield
    _release()


@contextlib.contextmanager
def _foreign_keys_enforced():
    """Every connection the engine hands out enforces foreign keys. Yields the
    list of pragma values connections carried as they went back to the pool, so
    a test can prove S1 restored enforcement before releasing its connection."""
    returned = []
    if _is_mysql():
        yield returned
        return

    def _on_checkout(dbapi_connection, record, proxy):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    def _on_checkin(dbapi_connection, record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys")
        returned.append(cursor.fetchone()[0])
        cursor.close()

    _release()
    db.engine.dispose()
    sa.event.listen(db.engine, "checkout", _on_checkout)
    sa.event.listen(db.engine, "checkin", _on_checkin)
    try:
        yield returned
    finally:
        sa.event.remove(db.engine, "checkout", _on_checkout)
        sa.event.remove(db.engine, "checkin", _on_checkin)


@contextlib.contextmanager
def _raw_sqlite():
    """A DBAPI handle with no transaction open, for the pragmas and the partial
    states SQLAlchemy's own ``begin()`` cannot produce. Enforcement is left on
    afterwards, so this connection cannot poison the pool."""
    _release()
    with db.engine.connect() as conn:
        raw = conn.connection.dbapi_connection
        if raw.in_transaction:
            raw.commit()
        try:
            yield raw
        finally:
            if raw.in_transaction:
                raw.commit()
            cursor = raw.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()


def _pragma(statement):
    with db.engine.connect() as conn:
        return conn.execute(sa.text(statement)).scalar()


def _fk_check():
    with db.engine.connect() as conn:
        return conn.execute(sa.text("PRAGMA foreign_key_check")).all()


def _child_rows():
    """Every child column that references ``users``, with its values -- what an
    ON DELETE SET NULL or CASCADE fired by the rebuild would change."""
    return {(table, column): _rows(f"SELECT id, {column} FROM {table} ORDER BY id")
            for table, column in SET_NULL_CHILDREN + CASCADE_CHILDREN + RESTRICT_CHILDREN}


def _upgrade_fails_at(fragment, capfd=None):
    """Run an upgrade that must fail inside ``fragment``. Flask-Migrate logs the
    migration's RuntimeError and exits 1; Alembic's logging config writes that
    straight to stderr (the same shape tests/test_membership_roles_migration.py
    relies on)."""
    if capfd is not None:
        capfd.readouterr()
    with _fail_on(fragment):
        with pytest.raises(SystemExit):
            _release()
            upgrade(revision=S1)
    if capfd is not None:
        assert f"simulated failure at: {fragment}" in capfd.readouterr().err


def _make_tmp_copy(raw, table, columns_sql=None):
    """A stand-in for the working copy Alembic batch mode leaves behind when a
    rebuild is interrupted."""
    tmp = f"_alembic_tmp_{table}"
    if columns_sql:
        raw.execute(f"CREATE TABLE {tmp} ({columns_sql})")
    else:
        raw.execute(f"CREATE TABLE {tmp} AS SELECT * FROM {table} WHERE 0 = 1")
    return tmp


@sqlite_only
def test_fk1_populated_upgrade_with_enforcement_on_keeps_every_row(scratch):
    """The defect this fixes: a populated installation upgrading the way a real
    one does, with foreign keys enforced."""
    _populated_at_o3()
    tables = _tables() - {"alembic_version"}
    before = _data(tables)
    children_before = _child_rows()
    user_ids = {r[0] for r in _rows("SELECT id FROM users")}
    membership_ids = _membership_ids()
    assert user_ids and membership_ids
    assert any(value is not None for _, value in children_before[("audit_logs", "user_id")])
    assert children_before[("customer_preferences", "user_id")]

    with _foreign_keys_enforced() as returned:
        assert _pragma("PRAGMA foreign_keys") == 1
        upgrade(revision=S1)

        assert _version() == S1
        # Every row of every table, exactly as it was.
        assert _data(tables) == before
        assert {r[0] for r in _rows("SELECT id FROM users")} == user_ids
        assert _membership_ids() == membership_ids
        # No attribution nulled, no child row deleted.
        assert _child_rows() == children_before
        # The schema S1 promises.
        assert _slot_present() == (True, True)
        with db.engine.connect() as conn:
            assert MIG._check_state(MIG._check_clause(conn, MIG.USERS, MIG.ROLE_CHECK),
                                    MIG.ROLES_BEFORE, MIG.ROLES_AFTER) == "new"
            assert MIG._check_state(MIG._check_clause(conn, MIG.AUDIT, MIG.AUDIT_CHECK),
                                    MIG.EVENTS_BEFORE, MIG.EVENTS_AFTER) == "new"
        # Referential integrity, and enforcement, intact.
        assert _fk_check() == []
        assert _pragma("PRAGMA foreign_keys") == 1
        _release()

    assert returned and set(returned) == {1}, \
        "every connection must go back to the pool enforcing foreign keys"


@sqlite_only
def test_fk2_no_schema_object_is_lost_and_an_orphan_is_still_refused(scratch):
    """Indexes, unique constraints, foreign keys and CHECKs survive the rebuild,
    and enforcement is live afterwards -- not merely reported as on."""
    _populated_at_o3()

    def _shape():
        with db.engine.connect() as conn:
            inspector = sa.inspect(conn)
            names = sorted(inspector.get_table_names())
            return names, (
                sorted((t, tuple(fk["constrained_columns"]), fk["referred_table"],
                        fk.get("options", {}).get("ondelete"))
                       for t in names for fk in inspector.get_foreign_keys(t)),
                sorted((t, i["name"]) for t in names for i in inspector.get_indexes(t)),
                sorted((t, tuple(u["column_names"]))
                       for t in names for u in inspector.get_unique_constraints(t)),
                sorted((t, c["name"]) for t in names for c in inspector.get_check_constraints(t)),
            )

    names_before, (fks, indexes, uniques, checks) = _shape()

    with _foreign_keys_enforced():
        upgrade(revision=S1)
        names_after, (fks_after, indexes_after, uniques_after, checks_after) = _shape()

    assert names_after == names_before
    assert fks_after == fks, "a foreign key was lost or changed by the rebuild"
    assert indexes_after == sorted(indexes + [(MIG.ORG, MIG.SLOT_INDEX)])
    assert uniques_after == uniques
    assert checks_after == checks

    with _fresh_connection():
        assert _pragma("PRAGMA foreign_keys") == 1
        _refused(lambda: _exec("INSERT INTO organization_memberships (organization_id, user_id, "
                               "status, created_at) VALUES (1, 999999, 'active', CURRENT_TIMESTAMP)"))


@sqlite_only
@pytest.mark.parametrize("action", ["set_null", "cascade"])
def test_fk3_set_null_and_cascade_children_are_never_fired(scratch, action):
    """The silent half of the defect: with enforcement on and no RESTRICT child
    in the way, the rebuild's implicit DELETE nulls or deletes these rows while
    the migration still reports success."""
    _at_o3()
    user = _new_user("fk_child_owner", Role.CUSTOMER)
    if action == "set_null":
        _exec("INSERT INTO audit_logs (event_type, user_id, success, created_at) "
              "VALUES ('login_success', :u, 1, CURRENT_TIMESTAMP)", u=user)
        read = "SELECT id, user_id FROM audit_logs WHERE user_id IS NOT NULL ORDER BY id"
    else:
        _exec("INSERT INTO customer_preferences (user_id, created_at, updated_at) "
              "VALUES (:u, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)", u=user)
        read = "SELECT id, user_id FROM customer_preferences ORDER BY id"
    before = _rows(read)
    assert before, "the child row the rebuild would destroy must exist"

    with _foreign_keys_enforced():
        upgrade(revision=S1)
        assert _version() == S1
        assert _rows(read) == before, "the rebuild fired an ON DELETE action"
        assert _fk_check() == []


@sqlite_only
def test_fk4_a_fresh_connection_upgrades_without_relying_on_pool_state(scratch):
    """No listener and no forcing: a connection the engine has just created,
    which app/extensions.py configures the way an installation's is."""
    _populated_at_o3()
    tables = _tables() - {"alembic_version"}
    before = _data(tables)
    children_before = _child_rows()

    with _fresh_connection():
        assert _pragma("PRAGMA foreign_keys") == 1, "a new connection must enforce foreign keys"
        upgrade(revision=S1)

        assert _version() == S1
        assert _data(tables) == before
        assert _child_rows() == children_before
        assert _fk_check() == []
        assert _pragma("PRAGMA foreign_keys") == 1


@sqlite_only
@pytest.mark.parametrize("fragment, expect_working_copy", [
    (f"CREATE UNIQUE INDEX {MIG.SLOT_INDEX}", False),   # before any rebuild
    ("CREATE TABLE _alembic_tmp_users", False),         # the rebuild never started
    ("DROP TABLE users", True),                         # mid-rebuild: the dangerous one
    ("ALTER TABLE _alembic_tmp_users RENAME TO users", True),
    ("CREATE TABLE _alembic_tmp_audit_logs", False),    # after the users rebuild
])
def test_fk5_a_failed_run_keeps_the_data_and_restores_enforcement(scratch, capfd, fragment,
                                                                  expect_working_copy):
    _populated_at_o3()
    tables = _tables() - {"alembic_version"}
    before = _data(tables)
    children_before = _child_rows()

    with _foreign_keys_enforced() as returned:
        _upgrade_fails_at(fragment, capfd)
        _release()

        # The version was not stamped, and no row moved.
        assert _version() == O3
        assert _data(tables) == before, "a failed run must not change a row"
        assert _child_rows() == children_before
        assert _fk_check() == []
        # Enforcement came back before the connection was released.
        assert _pragma("PRAGMA foreign_keys") == 1
        # The partial state is classified, not guessed at.
        with db.engine.connect() as conn:
            verdict, _ = MIG._stale_rebuild(conn, MIG.USERS)
        assert verdict in ("absent", "recoverable"), verdict
        assert (verdict == "recoverable") is expect_working_copy, verdict
        _release()

    assert returned and set(returned) == {1}, \
        "a failed run must still hand the connection back enforcing foreign keys"


@sqlite_only
@pytest.mark.parametrize("fragment", [
    f"CREATE UNIQUE INDEX {MIG.SLOT_INDEX}",
    "DROP TABLE users",
    "ALTER TABLE _alembic_tmp_users RENAME TO users",
    "CREATE TABLE _alembic_tmp_audit_logs",
])
def test_fk6_a_rerun_after_a_failure_completes(scratch, fragment):
    """D-S1-MIGRATION-RECOVERY option B on SQLite: the rerun finishes what is
    missing, including clearing the interrupted rebuild's working copy."""
    _populated_at_o3()
    tables = _tables() - {"alembic_version"}
    before = _data(tables)
    children_before = _child_rows()

    with _foreign_keys_enforced():
        _upgrade_fails_at(fragment)
        _release()
        upgrade(revision=S1)                                   # the rerun

        assert _version() == S1
        assert _slot_present() == (True, True)
        assert _data(tables) == before
        assert _child_rows() == children_before
        assert _fk_check() == []
        with db.engine.connect() as conn:
            assert MIG._stale_rebuild(conn, MIG.USERS)[0] == "absent"
            assert MIG._stale_rebuild(conn, MIG.AUDIT)[0] == "absent"
        _release()


@sqlite_only
def test_fk7_a_reruns_schema_equals_a_clean_upgrades(scratch, tmp_path):
    """The schema a recovered rerun lands on, against a clean run's, in a second
    database -- nothing duplicated, nothing missing."""
    _at_o3()
    with _foreign_keys_enforced():
        _upgrade_fails_at("DROP TABLE users")
        _release()
        upgrade(revision=S1)
        after_rerun = _structure()
        _release()
    db.engine.dispose()

    clean = _app(tmp_path, "owner_slot_clean.db")
    with clean.app_context():
        try:
            _at_o3()
            _release()
            upgrade(revision=S1)
            assert _structure() == after_rerun, "a rerun's schema must equal a clean upgrade's"
        finally:
            db.session.remove()
            db.engine.dispose()


@sqlite_only
@pytest.mark.parametrize("state, fragment", [
    ("extra_rows", "row(s) that users does not"),
    ("other_columns", "are not users's"),
    ("table_gone", "may hold the only copy"),
])
def test_fk8_an_ambiguous_working_copy_is_refused_and_nothing_is_dropped(scratch, state, fragment):
    """Recovery never guesses: a leftover table that cannot be *shown* to be
    this migration's working copy is an operator's problem, not the
    migration's."""
    _at_o3()
    columns = ", ".join(c["name"] for c in sa.inspect(db.engine).get_columns("users"))

    with _raw_sqlite() as raw:
        if state == "other_columns":
            _make_tmp_copy(raw, MIG.USERS, "id INTEGER PRIMARY KEY, note TEXT")
        else:
            _make_tmp_copy(raw, MIG.USERS)
            raw.execute(f"INSERT INTO _alembic_tmp_users ({columns}) SELECT {columns} FROM users")
            if state == "extra_rows":
                raw.execute("UPDATE _alembic_tmp_users SET id = id + "
                            "(SELECT MAX(id) FROM users) WHERE id = "
                            "(SELECT MIN(id) FROM _alembic_tmp_users)")
            else:                                   # table_gone: the DROP/RENAME window
                raw.execute("PRAGMA foreign_keys=OFF")
                raw.execute("DROP TABLE users")
            raw.commit()

    tables = _tables() - {"alembic_version", "users"}
    before = _snapshot(tables)
    with db.engine.connect() as conn:
        verdict, detail = MIG._stale_rebuild(conn, MIG.USERS)
        assert verdict == "operator", (verdict, detail)
        assert fragment in detail, detail
        if state != "table_gone":
            # ... and the whole preflight refuses on it, naming the repair route.
            with pytest.raises(MIG.OwnerSlotRefused) as exc:
                MIG._preflight(conn)
            message = str(exc.value)
            assert fragment in message, message
            assert "Nothing was changed." in message and MIG.RECOVERY_GUIDE in message

    # Nothing was dropped: the leftover table is still there for the operator.
    assert "_alembic_tmp_users" in sa.inspect(db.engine).get_table_names()
    assert _version() == O3
    assert _snapshot(tables) == before
    with db.engine.connect() as conn:
        MIG._clear_stale_rebuilds(conn)
    assert "_alembic_tmp_users" in sa.inspect(db.engine).get_table_names(), \
        "an ambiguous working copy must survive a recovery pass"


@sqlite_only
def test_fk9_populated_upgrade_downgrade_upgrade_with_enforcement_on(scratch):
    _populated_at_o3()
    tables = _tables() - {"alembic_version"}
    data_o3 = _data(tables)
    structure_o3 = _structure()
    children_o3 = _child_rows()

    with _foreign_keys_enforced() as returned:
        upgrade(revision=S1)
        assert (_version(), _slot_present()) == (S1, (True, True))
        structure_s1 = _structure()
        assert structure_s1 != structure_o3
        assert _data(tables) == data_o3 and _child_rows() == children_o3
        assert _fk_check() == []

        _release()
        downgrade(revision=O3)
        assert (_version(), _slot_present()) == (O3, (False, False))
        assert _structure() == structure_o3
        assert _data(tables) == data_o3 and _child_rows() == children_o3
        assert _fk_check() == []

        _release()
        upgrade(revision=S1)
        assert (_version(), _slot_present()) == (S1, (True, True))
        assert _structure() == structure_s1
        assert _data(tables) == data_o3 and _child_rows() == children_o3
        assert _fk_check() == []
        _release()

    assert returned and set(returned) == {1}

"""DC1 S1: the Owner slot, and the Owner and Manager global roles.

Revision ID: 6c2d9e4f7a13
Revises: 9a3e6c1d7b54
Create Date: 2026-11-17 00:00:00.000000

Behaviour-neutral. No existing row changes, and no code path reads or writes
the new objects yet. What it adds, each one an approved decision:

- ``organization_memberships.owner_organization_id``: a VIRTUAL generated slot,
  ``CASE WHEN TRIM(LOWER(organization_role)) = 'owner' THEN organization_id END``,
  and the unique index ``uq_organization_memberships_one_owner`` on it. At most
  one Owner membership per organization, whatever its status (D-AUTH-06).
  TRIM(LOWER(...)) folds case and ordinary-space (U+0020) variants onto 'owner';
  it does not fold tabs, newlines, no-break spaces or internal spaces. The
  binary role CHECK is the canonical role-value enforcement (D-S1-OWNER-SLOT).
- ``users.role`` accepts ``owner`` and ``manager`` (D-AUTH-01). Its CHECK is
  made exact on MySQL as well: ``CAST(role AS BINARY) IN (...)``, the same
  byte-exact form the O3.3 role CHECKs use.
- ``audit_logs.event_type`` accepts ``owner_designated``, ``owner_transferred``
  and ``owner_recovered`` (D-AUTH-06) and ``authz_shadow_disagreement``
  (D-AUTH-05). ``authz_denied`` is deliberately absent: denial recording is an
  open decision (D-S10).

SQLite rebuilds, and foreign keys (D-S1-SQLITE-FK). SQLite has no
``ALTER TABLE ... DROP CONSTRAINT``, so replacing the two CHECKs means
rebuilding ``users`` and ``audit_logs`` through Alembic's batch mode: create a
working copy, copy every row, ``DROP`` the original, rename. ``users`` is the
parent of 18 foreign keys (9 RESTRICT/NO ACTION, 8 SET NULL, 1 CASCADE), and
SQLite's ``DROP TABLE`` performs an implicit ``DELETE FROM`` when enforcement
is on: the RESTRICT children make the drop fail, and -- worse -- the SET NULL
and CASCADE children would have their rows silently nulled or deleted while
the migration reported success. ``PRAGMA foreign_keys`` is therefore turned
off around each rebuild, which is the procedure SQLite documents for this, and:

- the pragma is written *and read back*; SQLite ignores the write inside a
  transaction and reports no error, so only the read-back proves it took. The
  migration refuses before any destructive DDL if enforcement cannot be turned
  off, and never continues in an unknown state;
- any transaction pysqlite has opened is ended first, because of that rule;
- ``PRAGMA foreign_key_check`` runs while the rebuild is still uncommitted; a
  violation rolls the rebuild back and refuses;
- enforcement is restored, and read back, before the connection can return to
  the application's pool -- on the success path and the failure path alike. A
  restore failure is reported, never swallowed, and never allowed to hide the
  original error.

This is the opposite of what migration c2d5f8a1b3e6 does: that revision turns
the pragma off the same way, but its re-enabling runs inside the transaction
its own batch copy opened, so it is ignored and the pooled connection stays
unenforced for the rest of its life. That historical defect is not fixed here
(it is a separate decision); S1 only guarantees the state of its own
connection when it hands it back.

Recovery (D-S1-MIGRATION-RECOVERY, option B). Each step first checks what is
already present and completes only what is missing, so a rerun after a partial
DDL failure finishes without manual repair. This is a deliberate deviation
from the O3.3 precedent (9a3e6c1d7b54), which refuses a plain retry. MySQL DDL
is not transactional, so a failure between two statements can leave the first
one committed; on SQLite, ``CREATE TABLE`` runs outside pysqlite's implicit
transaction, so an interrupted rebuild leaves its working copy behind. The
rerun handles both. Recoverable without an operator:

- the generated slot column, or its unique index, already present;
- a CHECK already carrying the new list;
- the version still at 9a3e6c1d7b54 after any of the above;
- a leftover ``_alembic_tmp_users`` or ``_alembic_tmp_audit_logs`` that is
  provably this migration's working copy -- same columns as the real table,
  and holding no id the real table does not.

Requiring an operator (refused, nothing dropped, see the recovery guide):

- a working copy whose real table is gone: the rebuild stopped between the
  DROP and the RENAME, and the working copy may be the only copy of the data;
- a working copy whose columns differ from the real table's, or which holds
  rows the real table does not; the migration will not guess;
- anything the data preflight already refuses.

Validation before any DDL. The preflight reads the data and refuses, changing
nothing, on: an existing Owner membership (none can exist before S11), two
Owners in one organization, a Manager assignment, a users.role value that is not
byte-exact, a users.role of owner or manager, a CHECK whose text is neither the
old nor the new form, or an audit row of a new event type. It never demotes,
deletes or rewrites data; repair is an operator step on a verified backup.

Downgrade refuses while any owner or manager data or new-type audit row exists,
and deletes nothing.
"""
from __future__ import annotations

import contextlib
import logging
import re

import sqlalchemy as sa
from alembic import op

logger = logging.getLogger("alembic.runtime.migration")


# revision identifiers, used by Alembic.
revision = '6c2d9e4f7a13'
down_revision = '9a3e6c1d7b54'
branch_labels = None
depends_on = None

RECOVERY_GUIDE = "docs/DATABASE_SETUP_GUIDE.md section 19"
_SUPPORTED_DIALECTS = ("sqlite", "mysql")

ORG = "organization_memberships"
USERS = "users"
AUDIT = "audit_logs"

SLOT_COLUMN = "owner_organization_id"
SLOT_INDEX = "uq_organization_memberships_one_owner"
SLOT_EXPRESSION = "CASE WHEN TRIM(LOWER(organization_role)) = 'owner' THEN organization_id END"

ROLE_CHECK = "ck_users_role"
ROLES_BEFORE = ("admin", "staff", "customer")
ROLES_AFTER = ("admin", "staff", "customer", "owner", "manager")

AUDIT_CHECK = "ck_audit_logs_event_type"
# The allow-list at revision 9a3e6c1d7b54: every AuditEvent member before DC1 S1.
EVENTS_BEFORE = (
    'register_success', 'login_success', 'login_failure', 'login_rate_limited', 'logout',
    'category_created', 'category_updated', 'category_deactivated',
    'menu_item_created', 'menu_item_updated', 'menu_item_availability_changed', 'ingredient_changed',
    'order_created', 'order_creation_failed', 'order_status_changed', 'order_status_change_rejected',
    'staff_registered', 'staff_approved', 'staff_approval_revoked',
    'table_created', 'table_updated', 'table_status_changed',
    'reservation_created', 'reservation_status_changed',
    'payment_recorded', 'payment_refunded', 'order_discount_applied', 'pricing_settings_changed',
    'stock_item_saved', 'stock_movement_recorded', 'recipe_updated',
    'admin_created', 'password_changed', 'password_reset_issued', 'password_reset',
    'staff_invited', 'staff_invitation_accepted', 'account_token_rejected',
    'account_deactivated', 'account_activated', 'restaurant_profile_changed',
    'membership_created', 'membership_revoked', 'membership_reinstated',
    'branch_assignment_created', 'branch_assignment_revoked', 'branch_assignment_reinstated',
)
EVENTS_NEW = ('owner_designated', 'owner_transferred', 'owner_recovered', 'authz_shadow_disagreement')
EVENTS_AFTER = EVENTS_BEFORE + EVENTS_NEW

_QUOTED = re.compile(r"'([^']*)'")


class OwnerSlotRefused(RuntimeError):
    """The data or schema is not one this migration may change; nothing was changed."""


class OwnerSlotDowngradeRefused(RuntimeError):
    """Owner or manager data, or new-type audit rows, exist; nothing was dropped."""


class OwnerSlotForeignKeysNotRestored(RuntimeError):
    """SQLite foreign-key enforcement could not be turned back on. The schema
    change itself succeeded; the connection must not be used further."""


# --- SQL text -------------------------------------------------------------------------------


def _users_check_sql(dialect: str, values) -> str:
    listed = ", ".join(f"'{value}'" for value in values)
    if dialect == "mysql":
        return f"CAST(role AS BINARY) IN ({listed})"
    return f"role IN ({listed})"


def _users_check_before(dialect: str, values) -> str:
    """Downgrade restores the text the previous revision left on each dialect:
    a plain IN on both (migration 8d5ba0171efe)."""
    listed = ", ".join(f"'{value}'" for value in values)
    return f"role IN ({listed})"


def _audit_check_sql(dialect: str, events) -> str:
    return "event_type IN (" + ", ".join(f"'{event}'" for event in events) + ")"


# --- reading the schema ---------------------------------------------------------------------


def _require_dialect(conn) -> None:
    if conn.dialect.name not in _SUPPORTED_DIALECTS:
        raise OwnerSlotRefused(f"unsupported database dialect {conn.dialect.name!r}")


def _column_present(conn, table: str, column: str) -> bool:
    return column in {c["name"] for c in sa.inspect(conn).get_columns(table)}


def _index_present(conn, table: str, name: str) -> bool:
    return name in {i["name"] for i in sa.inspect(conn).get_indexes(table)}


def _unescape_mysql_clause(clause: str) -> str:
    r"""Undo the escaping MySQL applies to ``CHECK_CONSTRAINTS.CHECK_CLAUSE``.

    MySQL 8 stores the normalised expression with its string literals
    **escaped** and charset-introduced, so the allow-list above comes back as::

        (`role` in (_utf8mb4\'admin\',_utf8mb4\'staff\'))

    Read literally, ``_QUOTED`` then captures ``admin\`` -- the value plus the
    trailing backslash -- so every comparison below fails and this migration
    refuses a database that is in fact perfectly fine. That is exactly what
    happened the first time the revision was run on MySQL 8.0.46: the
    allow-list values are correct, but the text they are read from is escaped.

    Only the two sequences MySQL actually emits here are undone, in the right
    order (backslash-backslash before backslash-quote), and nothing else about
    the expression is rewritten: the charset introducers and the ``cast(...)``
    wrapper MySQL may add are harmless, because only the quoted values are
    compared.
    """
    return clause.replace("\\\\", "\\").replace("\\'", "'")


def _check_clause(conn, table: str, name: str):
    """The stored text of a named CHECK on ``table``, or None when absent."""
    if conn.dialect.name == "mysql":
        row = conn.execute(sa.text(
            "SELECT cc.CHECK_CLAUSE FROM information_schema.CHECK_CONSTRAINTS cc "
            "JOIN information_schema.TABLE_CONSTRAINTS tc "
            "ON tc.CONSTRAINT_SCHEMA = cc.CONSTRAINT_SCHEMA AND tc.CONSTRAINT_NAME = cc.CONSTRAINT_NAME "
            "WHERE cc.CONSTRAINT_SCHEMA = DATABASE() AND cc.CONSTRAINT_NAME = :n AND tc.TABLE_NAME = :t"),
            {"n": name, "t": table}).first()
        return None if row is None else _unescape_mysql_clause(str(row[0]))
    for check in sa.inspect(conn).get_check_constraints(table):
        if check["name"] == name:
            return str(check["sqltext"])
    return None


def _check_state(clause, old, new) -> str:
    """'absent', 'old', 'new', or 'other' (text this migration does not recognise)."""
    if clause is None:
        return "absent"
    found = set(_QUOTED.findall(clause))
    if found == set(new):
        return "new"
    if found == set(old):
        return "old"
    return "other"


def _ids(conn, sql: str) -> list:
    return [row[0] for row in conn.execute(sa.text(sql)).all()]


# --- SQLite: foreign-key enforcement around a table rebuild ----------------------------------


def _raw_connection(conn):
    """The DBAPI connection behind ``conn``. SQLite's pragma state and its real
    transaction state live there: SQLAlchemy's ``Connection.in_transaction()``
    reports its own logical transaction, which pysqlite does not share."""
    return conn.connection.dbapi_connection


def _pragma(conn, statement: str):
    """Run one PRAGMA on the DBAPI connection and return its first value (None
    for a write). Deliberately not routed through SQLAlchemy, so that nothing
    between here and SQLite can open a transaction on the way."""
    cursor = _raw_connection(conn).cursor()
    try:
        cursor.execute(statement)
        row = cursor.fetchone()
    finally:
        cursor.close()
    return None if row is None else row[0]


def _foreign_keys_on(conn) -> bool:
    return bool(_pragma(conn, "PRAGMA foreign_keys"))


def _end_transaction(conn, *, rollback: bool) -> None:
    """End pysqlite's implicit transaction, if it opened one. ``conn.commit()``
    is not used: Alembic owns the SQLAlchemy-level transaction."""
    raw = _raw_connection(conn)
    if raw.in_transaction:
        if rollback:
            raw.rollback()
        else:
            raw.commit()


def _set_foreign_keys(conn, enabled: bool) -> bool:
    """Write ``PRAGMA foreign_keys`` and read it back. SQLite ignores the write
    while a transaction is open and reports no error, so the read-back is the
    only proof that the state actually changed. Returns whether it did."""
    _pragma(conn, f"PRAGMA foreign_keys={'ON' if enabled else 'OFF'}")
    return _foreign_keys_on(conn) is enabled


def _refuse(*problems: str) -> OwnerSlotRefused:
    return OwnerSlotRefused(
        "S1 owner-slot migration refused. Nothing was changed.\n"
        + "\n".join(f"  - {p}" for p in problems)
        + f"\nRepair happens outside this migration, on a verified backup, with the application "
          f"stopped; see {RECOVERY_GUIDE}.")


def _assert_referential_integrity(conn, table: str) -> None:
    """``PRAGMA foreign_key_check`` while the rebuild is still uncommitted, so a
    violation can be undone rather than shipped."""
    cursor = _raw_connection(conn).cursor()
    try:
        cursor.execute("PRAGMA foreign_key_check")
        violations = cursor.fetchall()
    finally:
        cursor.close()
    if violations:
        _end_transaction(conn, rollback=True)
        raise OwnerSlotRefused(
            f"S1 owner-slot migration refused: rebuilding {table} left {len(violations)} "
            f"referential violation(s), the first being {violations[0]}. The rebuild was rolled "
            f"back and foreign-key enforcement restored.\nSee {RECOVERY_GUIDE}.")


@contextlib.contextmanager
def _foreign_keys_disabled(conn, table: str):
    """Turn SQLite foreign-key enforcement off for one table rebuild, prove it
    went off, prove the rebuild left no violation, and put enforcement back.

    SQLite's ``DROP TABLE`` runs an implicit ``DELETE FROM`` when enforcement is
    on, which fires the parent's ON DELETE actions: a batch rebuild of ``users``
    either fails on a RESTRICT child or silently nulls and deletes rows through
    the SET NULL and CASCADE ones. No-op on MySQL, which alters in place."""
    if conn.dialect.name != "sqlite":
        yield
        return

    def _refuse_before_the_rebuild(reason: str) -> OwnerSlotRefused:
        # Not "nothing was changed": an earlier step of this run may have added
        # the slot column or its index. Nothing of *this* table was touched, and
        # every step completes only what is missing, so a rerun picks up here.
        return OwnerSlotRefused(
            f"S1 owner-slot migration refused before rebuilding {table}; {table} was not "
            f"touched.\n  - {reason}\nSee {RECOVERY_GUIDE}.")

    _end_transaction(conn, rollback=False)
    if _raw_connection(conn).in_transaction:
        raise _refuse_before_the_rebuild(
            "a transaction is still open on the migration connection, and SQLite silently "
            "ignores a PRAGMA foreign_keys change inside one")
    if not _set_foreign_keys(conn, False):
        raise _refuse_before_the_rebuild(
            "SQLite foreign-key enforcement could not be turned off, so the rebuild would fire "
            "ON DELETE actions on every table referencing it")

    failed = False
    try:
        yield
        _assert_referential_integrity(conn, table)
    except BaseException:
        failed = True
        raise
    finally:
        try:
            _end_transaction(conn, rollback=failed)
            if not _set_foreign_keys(conn, True):
                raise OwnerSlotForeignKeysNotRestored(
                    f"S1 owner-slot migration: SQLite foreign-key enforcement could not be "
                    f"restored after rebuilding {table}. The schema change is in place, but this "
                    f"connection must not be reused; restart the application and see "
                    f"{RECOVERY_GUIDE}.")
        except BaseException as restore_error:
            if not failed:
                raise
            # An error is already on its way out; it is the one the operator
            # needs. Report this one rather than replacing it.
            logger.critical(
                "S1 owner-slot migration: the %s rebuild failed AND SQLite foreign-key "
                "enforcement could not be restored (%s). This connection is not enforcing "
                "foreign keys; stop the application and see %s.", table, restore_error,
                RECOVERY_GUIDE)


# --- SQLite: what an interrupted rebuild leaves behind ---------------------------------------


def _tmp_name(table: str) -> str:
    """Alembic batch mode's working copy of ``table``. ``CREATE TABLE`` runs
    outside pysqlite's implicit transaction, so an interrupted rebuild leaves
    this behind, and a plain rerun would fail on it."""
    return f"_alembic_tmp_{table}"


def _row_ids(conn, table: str) -> set:
    return {row[0] for row in conn.execute(sa.text(f"SELECT id FROM {table}")).all()}


def _stale_rebuild(conn, table: str) -> tuple:
    """Classify a leftover working copy of ``table``: ``('absent', '')``,
    ``('recoverable', why)`` -- provably this migration's and holding nothing
    the real table does not -- or ``('operator', why)``. Read-only."""
    if conn.dialect.name != "sqlite":
        return "absent", ""
    tmp = _tmp_name(table)
    inspector = sa.inspect(conn)
    tables = set(inspector.get_table_names())
    if tmp not in tables:
        return "absent", ""
    if table not in tables:
        return "operator", (f"{tmp} exists but {table} does not: a rebuild stopped between the "
                            f"DROP and the RENAME, so {tmp} may hold the only copy of {table}'s "
                            f"rows; this migration will not rename, drop or guess at it")
    columns = {c["name"] for c in inspector.get_columns(table)}
    tmp_columns = {c["name"] for c in inspector.get_columns(tmp)}
    if tmp_columns != columns:
        return "operator", (f"{tmp} exists but its columns {sorted(tmp_columns)} are not "
                            f"{table}'s {sorted(columns)}, so it cannot be shown to be this "
                            f"migration's working copy")
    if "id" not in columns:
        return "operator", f"{tmp} exists and {table} has no id column to compare it by"
    extra = _row_ids(conn, tmp) - _row_ids(conn, table)
    if extra:
        return "operator", (f"{tmp} holds {len(extra)} row(s) that {table} does not (ids "
                            f"{sorted(extra)[:10]}), so dropping it would lose data")
    return "recoverable", f"{tmp} duplicates nothing {table} does not already hold"


def _stale_rebuild_problems(conn) -> list:
    return [detail for table in (USERS, AUDIT)
            for verdict, detail in [_stale_rebuild(conn, table)] if verdict == "operator"]


def _clear_stale_rebuilds(conn) -> None:
    """Drop only the working copies the preflight proved to be exactly that."""
    for table in (USERS, AUDIT):
        verdict, _ = _stale_rebuild(conn, table)
        if verdict == "recoverable":
            conn.execute(sa.text(f"DROP TABLE {_tmp_name(table)}"))


# --- preflight (read-only, before the first DDL) --------------------------------------------


def _preflight(conn) -> None:
    problems = []

    owners = _ids(conn, "SELECT id FROM organization_memberships WHERE organization_role = 'owner' ORDER BY id")
    if owners:
        problems.append(f"{len(owners)} membership(s) already hold the owner role (membership ids {owners}); "
                        "no Owner can exist before the designation stage (S11)")
    doubled = _ids(conn, "SELECT organization_id FROM organization_memberships "
                         "WHERE organization_role = 'owner' GROUP BY organization_id HAVING COUNT(*) > 1")
    if doubled:
        problems.append(f"more than one Owner membership in organization(s) {doubled}")

    managers = _ids(conn, "SELECT id FROM branch_assignments WHERE branch_role = 'manager' ORDER BY id")
    if managers:
        problems.append(f"{len(managers)} assignment(s) hold the manager branch role (assignment ids {managers})")

    if conn.dialect.name == "mysql":
        inexact = _ids(conn, "SELECT id FROM users WHERE CAST(role AS BINARY) NOT IN ('admin', 'staff', 'customer') "
                             "ORDER BY id")
    else:
        inexact = _ids(conn, "SELECT id FROM users WHERE role NOT IN ('admin', 'staff', 'customer') ORDER BY id")
    if inexact:
        problems.append(f"{len(inexact)} user(s) hold a role value that is not an exact existing role "
                        f"(user ids {inexact}); the byte-exact CHECK would fail")

    new_events = conn.execute(sa.text(
        "SELECT COUNT(*) FROM audit_logs WHERE event_type IN ("
        + ", ".join(f"'{e}'" for e in EVENTS_NEW) + ")")).scalar()
    if new_events:
        problems.append(f"{new_events} audit row(s) already carry a new event type")

    role_state = _check_state(_check_clause(conn, USERS, ROLE_CHECK), ROLES_BEFORE, ROLES_AFTER)
    if role_state == "other":
        problems.append(f"the {ROLE_CHECK} CHECK on users has text this migration does not recognise")
    audit_state = _check_state(_check_clause(conn, AUDIT, AUDIT_CHECK), EVENTS_BEFORE, EVENTS_AFTER)
    if audit_state == "other":
        problems.append(f"the {AUDIT_CHECK} CHECK on audit_logs has text this migration does not recognise")

    if _index_present(conn, ORG, SLOT_INDEX) and not _column_present(conn, ORG, SLOT_COLUMN):
        problems.append(f"index {SLOT_INDEX} exists without its column {SLOT_COLUMN}")

    problems.extend(_stale_rebuild_problems(conn))

    if problems:
        raise _refuse(*problems)


# --- DDL (each step completes only what is missing) ------------------------------------------


def _replace_check(conn, table: str, name: str, *, old, new, sql_for) -> None:
    """Make ``name`` on ``table`` carry the ``new`` values. On MySQL the drop and
    the add are one ALTER TABLE statement; on SQLite the table is rebuilt by
    Alembic's batch mode (SQLite cannot drop a CHECK in place), with foreign-key
    enforcement held off around the rebuild -- see ``_foreign_keys_disabled``."""
    state = _check_state(_check_clause(conn, table, name), old, new)
    if state == "new":
        return
    if state == "other":
        raise OwnerSlotRefused(f"{table}.{name} has unrecognised text; nothing was changed")
    if conn.dialect.name == "mysql":
        drop = f"DROP CHECK {name}, " if state == "old" else ""
        conn.execute(sa.text(f"ALTER TABLE {table} {drop}ADD CONSTRAINT {name} CHECK ({sql_for('mysql', new)})"))
        return
    with _foreign_keys_disabled(conn, table):
        with op.batch_alter_table(table, schema=None) as batch_op:
            if state == "old":
                batch_op.drop_constraint(name, type_="check")
            batch_op.create_check_constraint(name, sql_for("sqlite", new))


def _add_slot(conn) -> None:
    if not _column_present(conn, ORG, SLOT_COLUMN):
        conn.execute(sa.text(
            f"ALTER TABLE {ORG} ADD COLUMN {SLOT_COLUMN} INTEGER "
            f"GENERATED ALWAYS AS ({SLOT_EXPRESSION}) VIRTUAL"))


def _add_slot_index(conn) -> None:
    if not _index_present(conn, ORG, SLOT_INDEX):
        conn.execute(sa.text(f"CREATE UNIQUE INDEX {SLOT_INDEX} ON {ORG} ({SLOT_COLUMN})"))


def _verify(conn) -> None:
    problems = []
    if not _column_present(conn, ORG, SLOT_COLUMN):
        problems.append(f"{SLOT_COLUMN} is missing")
    index = [i for i in sa.inspect(conn).get_indexes(ORG) if i["name"] == SLOT_INDEX]
    if not index or not index[0].get("unique") or list(index[0]["column_names"]) != [SLOT_COLUMN]:
        problems.append(f"{SLOT_INDEX} is missing or is not a unique index on {SLOT_COLUMN}")
    if _check_state(_check_clause(conn, USERS, ROLE_CHECK), ROLES_BEFORE, ROLES_AFTER) != "new":
        problems.append(f"{ROLE_CHECK} does not carry the new role list")
    if _check_state(_check_clause(conn, AUDIT, AUDIT_CHECK), EVENTS_BEFORE, EVENTS_AFTER) != "new":
        problems.append(f"{AUDIT_CHECK} does not carry the new event list")
    if problems:
        raise OwnerSlotRefused("S1 owner-slot migration verification failed: " + "; ".join(problems))


def upgrade():
    conn = op.get_bind()
    _require_dialect(conn)
    _preflight(conn)                                    # 1. read-only, before any DDL
    _clear_stale_rebuilds(conn)                         # 2. an interrupted run's working copies
    _add_slot(conn)                                     # 3. the generated column
    _add_slot_index(conn)                               # 4. its unique index
    _replace_check(conn, USERS, ROLE_CHECK, old=ROLES_BEFORE, new=ROLES_AFTER,
                   sql_for=_users_check_sql)            # 5. users.role
    _replace_check(conn, AUDIT, AUDIT_CHECK, old=EVENTS_BEFORE, new=EVENTS_AFTER,
                   sql_for=_audit_check_sql)            # 6. audit event allow-list
    _verify(conn)                                       # 7. read-only verification


def _downgrade_preflight(conn) -> None:
    problems = []
    owners = _ids(conn, "SELECT id FROM organization_memberships WHERE organization_role = 'owner' ORDER BY id")
    if owners:
        problems.append(f"{len(owners)} membership(s) hold the owner role (membership ids {owners})")
    if conn.dialect.name == "mysql":
        roles = _ids(conn, "SELECT id FROM users WHERE CAST(role AS BINARY) IN ('owner', 'manager') ORDER BY id")
    else:
        roles = _ids(conn, "SELECT id FROM users WHERE role IN ('owner', 'manager') ORDER BY id")
    if roles:
        problems.append(f"{len(roles)} user(s) hold the owner or manager role (user ids {roles})")
    managers = _ids(conn, "SELECT id FROM branch_assignments WHERE branch_role = 'manager' ORDER BY id")
    if managers:
        problems.append(f"{len(managers)} assignment(s) hold the manager branch role (assignment ids {managers})")
    new_events = conn.execute(sa.text(
        "SELECT COUNT(*) FROM audit_logs WHERE event_type IN ("
        + ", ".join(f"'{e}'" for e in EVENTS_NEW) + ")")).scalar()
    if new_events:
        problems.append(f"{new_events} audit row(s) carry a new event type, which the narrower list cannot hold")
    problems.extend(_stale_rebuild_problems(conn))
    if problems:
        raise OwnerSlotDowngradeRefused(
            "S1 owner-slot downgrade refused. Nothing was dropped.\n"
            + "\n".join(f"  - {p}" for p in problems)
            + f"\nSee {RECOVERY_GUIDE}.")


def downgrade():
    conn = op.get_bind()
    _require_dialect(conn)
    _downgrade_preflight(conn)
    _clear_stale_rebuilds(conn)
    if _index_present(conn, ORG, SLOT_INDEX):
        if conn.dialect.name == "mysql":
            conn.execute(sa.text(f"DROP INDEX {SLOT_INDEX} ON {ORG}"))
        else:
            conn.execute(sa.text(f"DROP INDEX {SLOT_INDEX}"))
    if _column_present(conn, ORG, SLOT_COLUMN):
        conn.execute(sa.text(f"ALTER TABLE {ORG} DROP COLUMN {SLOT_COLUMN}"))
    _replace_check(conn, USERS, ROLE_CHECK, old=ROLES_AFTER, new=ROLES_BEFORE,
                   sql_for=_users_check_before)
    _replace_check(conn, AUDIT, AUDIT_CHECK, old=EVENTS_AFTER, new=EVENTS_BEFORE,
                   sql_for=_audit_check_sql)

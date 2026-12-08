"""DC campaign: the audit event types the remaining approved work records.

Revision ID: 7d3e1f5a9c20
Revises: 6c2d9e4f7a13
Create Date: 2026-11-19 00:00:00.000000

Behaviour-neutral: no row changes. ``audit_logs.event_type`` is a constrained
string (VARCHAR + a named CHECK listing every allowed value), so each new
kind of audited action needs the allow-list widened. They are added here
together, once, rather than one table rebuild per milestone:

- ``workforce_role_changed`` -- AUTH-016/017, ADMIN-006 (D-AUTH-07)
- ``ledger_adjustment_recorded``, ``ledger_correction_recorded`` -- FIN-004
- ``order_items_changed``, ``order_notes_changed`` -- POS-005, POS-006
- ``customer_profile_changed`` -- CUST-003
- ``reservation_settings_changed``, ``branding_changed`` -- UX-006, UX-002
- ``ai_settings_changed``, ``ai_plan_changed`` -- AI-003, AI allowance
- ``menu_template_changed`` -- ORG-007
- ``audit_retention_applied`` -- audit-log retention (security hardening)

Procedure: exactly S1's (migration 6c2d9e4f7a13), reused for one table. On
MySQL the CHECK is dropped and re-added in one ``ALTER TABLE``. On SQLite the
table is rebuilt in batch mode with foreign-key enforcement turned off and
*read back* around the rebuild, ``PRAGMA foreign_key_check`` before the
rebuild commits, and enforcement restored and read back before the
connection can return to the pool. A CHECK already carrying the new list is
left alone, so a rerun after a partial failure completes. Text the migration
does not recognise is refused with nothing changed.

Downgrade refuses while any row carries a new event type, and deletes
nothing.
"""
from __future__ import annotations

import contextlib
import logging
import re

import sqlalchemy as sa
from alembic import op

logger = logging.getLogger("alembic.runtime.migration")

revision = "7d3e1f5a9c20"
down_revision = "6c2d9e4f7a13"
branch_labels = None
depends_on = None

AUDIT = "audit_logs"
AUDIT_CHECK = "ck_audit_logs_event_type"

# The allow-list at revision 6c2d9e4f7a13.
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
    'owner_designated', 'owner_transferred', 'owner_recovered', 'authz_shadow_disagreement',
)
EVENTS_NEW = (
    'workforce_role_changed',
    'ledger_adjustment_recorded', 'ledger_correction_recorded',
    'order_items_changed', 'order_notes_changed',
    'customer_profile_changed',
    'reservation_settings_changed', 'branding_changed',
    'ai_settings_changed', 'ai_plan_changed',
    'menu_template_changed',
    'audit_retention_applied',
)
EVENTS_AFTER = EVENTS_BEFORE + EVENTS_NEW

_QUOTED = re.compile(r"'([^']*)'")


class CampaignEventsRefused(RuntimeError):
    """The schema or data is not one this migration may change; nothing was changed."""


class CampaignEventsForeignKeysNotRestored(RuntimeError):
    """SQLite foreign-key enforcement could not be turned back on."""


def _check_sql(events) -> str:
    return "event_type IN (" + ", ".join(f"'{e}'" for e in events) + ")"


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


def _check_clause(conn):
    if conn.dialect.name == "mysql":
        row = conn.execute(sa.text(
            "SELECT cc.CHECK_CLAUSE FROM information_schema.CHECK_CONSTRAINTS cc "
            "JOIN information_schema.TABLE_CONSTRAINTS tc "
            "ON tc.CONSTRAINT_SCHEMA = cc.CONSTRAINT_SCHEMA AND tc.CONSTRAINT_NAME = cc.CONSTRAINT_NAME "
            "WHERE cc.CONSTRAINT_SCHEMA = DATABASE() AND cc.CONSTRAINT_NAME = :n AND tc.TABLE_NAME = :t"),
            {"n": AUDIT_CHECK, "t": AUDIT}).first()
        return None if row is None else _unescape_mysql_clause(str(row[0]))
    for check in sa.inspect(conn).get_check_constraints(AUDIT):
        if check["name"] == AUDIT_CHECK:
            return str(check["sqltext"])
    return None


def _state(clause, old, new) -> str:
    if clause is None:
        return "absent"
    found = set(_QUOTED.findall(clause))
    if found == set(new):
        return "new"
    if found == set(old):
        return "old"
    return "other"


# --- SQLite foreign-key handling: S1's procedure, unchanged ------------------------------------

def _raw(conn):
    return conn.connection.dbapi_connection


def _pragma(conn, statement: str):
    cursor = _raw(conn).cursor()
    try:
        cursor.execute(statement)
        row = cursor.fetchone()
    finally:
        cursor.close()
    return None if row is None else row[0]


def _end_transaction(conn, *, rollback: bool) -> None:
    raw = _raw(conn)
    if raw.in_transaction:
        raw.rollback() if rollback else raw.commit()


def _set_foreign_keys(conn, enabled: bool) -> bool:
    _pragma(conn, f"PRAGMA foreign_keys={'ON' if enabled else 'OFF'}")
    return bool(_pragma(conn, "PRAGMA foreign_keys")) is enabled


@contextlib.contextmanager
def _foreign_keys_disabled(conn):
    if conn.dialect.name != "sqlite":
        yield
        return
    _end_transaction(conn, rollback=False)
    if _raw(conn).in_transaction or not _set_foreign_keys(conn, False):
        raise CampaignEventsRefused(
            "audit_logs was not touched: SQLite foreign-key enforcement could not be turned off "
            "for the rebuild")
    failed = False
    try:
        yield
        cursor = _raw(conn).cursor()
        try:
            cursor.execute("PRAGMA foreign_key_check")
            violations = cursor.fetchall()
        finally:
            cursor.close()
        if violations:
            raise CampaignEventsRefused(
                f"rebuilding audit_logs left {len(violations)} referential violation(s), the first "
                f"being {violations[0]}; the rebuild was rolled back")
    except BaseException:
        failed = True
        raise
    finally:
        try:
            _end_transaction(conn, rollback=failed)
            if not _set_foreign_keys(conn, True):
                raise CampaignEventsForeignKeysNotRestored(
                    "SQLite foreign-key enforcement could not be restored after rebuilding audit_logs; "
                    "restart the application before using this connection")
        except BaseException as restore_error:
            if not failed:
                raise
            logger.critical("audit_logs rebuild failed AND foreign-key enforcement could not be "
                            "restored (%s)", restore_error)


def _stale_working_copy(conn) -> None:
    """Drop an interrupted rebuild's working copy only when it provably holds
    nothing the real table does not; otherwise refuse."""
    if conn.dialect.name != "sqlite":
        return
    tmp = f"_alembic_tmp_{AUDIT}"
    tables = set(sa.inspect(conn).get_table_names())
    if tmp not in tables:
        return
    if AUDIT not in tables:
        raise CampaignEventsRefused(f"{tmp} exists but {AUDIT} does not; an operator must recover it")
    extra = ({r[0] for r in conn.execute(sa.text(f"SELECT id FROM {tmp}"))}
             - {r[0] for r in conn.execute(sa.text(f"SELECT id FROM {AUDIT}"))})
    if extra:
        raise CampaignEventsRefused(f"{tmp} holds {len(extra)} row(s) {AUDIT} does not")
    conn.execute(sa.text(f"DROP TABLE {tmp}"))


def _replace(conn, old, new) -> None:
    state = _state(_check_clause(conn), old, new)
    if state == "new":
        return
    if state == "other":
        raise CampaignEventsRefused(f"{AUDIT}.{AUDIT_CHECK} has text this migration does not recognise; "
                                    "nothing was changed")
    if conn.dialect.name == "mysql":
        drop = f"DROP CHECK {AUDIT_CHECK}, " if state == "old" else ""
        conn.execute(sa.text(f"ALTER TABLE {AUDIT} {drop}ADD CONSTRAINT {AUDIT_CHECK} CHECK ({_check_sql(new)})"))
        return
    with _foreign_keys_disabled(conn):
        with op.batch_alter_table(AUDIT, schema=None) as batch_op:
            if state == "old":
                batch_op.drop_constraint(AUDIT_CHECK, type_="check")
            batch_op.create_check_constraint(AUDIT_CHECK, _check_sql(new))


def _require_supported(conn) -> None:
    if conn.dialect.name not in ("sqlite", "mysql"):
        raise CampaignEventsRefused(f"unsupported database dialect {conn.dialect.name!r}")


def upgrade():
    conn = op.get_bind()
    _require_supported(conn)
    _stale_working_copy(conn)
    _replace(conn, EVENTS_BEFORE, EVENTS_AFTER)
    if _state(_check_clause(conn), EVENTS_BEFORE, EVENTS_AFTER) != "new":
        raise CampaignEventsRefused("verification failed: the audit allow-list does not carry the new events")


def _downgrade_preflight(conn) -> None:
    """Read-only. Refuses while any row carries an event type the narrower
    list cannot hold; such a row would make the restored CHECK unsatisfiable,
    and this migration never deletes audit history to fit."""
    count = conn.execute(sa.text(
        f"SELECT COUNT(*) FROM {AUDIT} WHERE event_type IN ("
        + ", ".join(f"'{e}'" for e in EVENTS_NEW) + ")")).scalar()
    if count:
        raise CampaignEventsRefused(
            f"downgrade refused: {count} audit row(s) carry an event type the narrower list cannot hold; "
            "nothing was dropped")


def downgrade():
    conn = op.get_bind()
    _require_supported(conn)
    _downgrade_preflight(conn)
    _stale_working_copy(conn)
    _replace(conn, EVENTS_AFTER, EVENTS_BEFORE)

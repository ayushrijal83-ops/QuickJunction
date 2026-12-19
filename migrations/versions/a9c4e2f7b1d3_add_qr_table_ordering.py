"""QR table ordering: table QR tokens, guest table sessions, guest-owned orders.

Revision ID: a9c4e2f7b1d3
Revises: d5f1a8c3e297
Create Date: 2026-12-19 00:00:00.000000

Additive only; no existing row loses data.

- ``table_sessions``: one guest's ordering session at one table (the secret
  lives on the phone; only its SHA-256 is stored).
- ``restaurant_tables``: ``qr_token`` (unique), ``qr_active``,
  ``qr_updated_at``. Every existing table gets a fresh random token, so QR
  codes can be printed straight after upgrading.
- ``orders``: ``user_id`` becomes nullable; ``table_session_id`` and
  ``client_token`` are added; ``ck_orders_owner`` requires one of
  ``user_id`` / ``table_session_id``. Every existing order has a user, so
  the new CHECK holds for all of them.
- ``restaurant_profile``: four QR settings, ordering **off** by default.

On SQLite, ``batch_alter_table`` rebuilds ``orders`` and ``restaurant_tables``
(drop + recreate). With foreign keys enforced, dropping ``orders`` would
cascade-delete every ``order_items`` row, so the rebuilds run with
enforcement off (proved by reading the pragma back), followed by
``PRAGMA foreign_key_check`` before enforcement is restored -- the same
procedure as e39e6dffcb5d. ``tests/test_qr_ordering_migration.py`` asserts the
child rows and every named CHECK survive both directions.

Downgrade refuses while any guest order exists: making ``user_id`` NOT NULL
again would have to delete or reassign financial records.
"""
from __future__ import annotations

import contextlib
import secrets

import sqlalchemy as sa
from alembic import op

revision = "a9c4e2f7b1d3"
down_revision = "d5f1a8c3e297"
branch_labels = None
depends_on = None

class QROrderingMigrationRefused(RuntimeError):
    """Nothing was changed."""


def _raw(bind):
    return bind.connection.dbapi_connection


def _pragma(bind, statement):
    # Straight on the DBAPI connection: inside a transaction SQLite ignores a
    # foreign_keys write silently, so nothing may open one on the way.
    cursor = _raw(bind).cursor()
    try:
        cursor.execute(statement)
        row = cursor.fetchone()
    finally:
        cursor.close()
    return None if row is None else row[0]


@contextlib.contextmanager
def _sqlite_foreign_keys_off(bind):
    """No-op on MySQL, which alters in place. On SQLite: end the implicit
    transaction, turn enforcement off and prove it, then run the rebuilds in
    **one explicit transaction** -- pysqlite would otherwise run DDL in
    autocommit, so a failure between ``DROP TABLE orders`` and the rename
    would lose the table. Any failure (or a dangling reference found by
    ``PRAGMA foreign_key_check``) rolls the whole write phase back;
    enforcement is restored either way."""
    if bind.dialect.name != "sqlite":
        yield
        return
    raw = _raw(bind)
    if raw.in_transaction:
        raw.commit()
    _pragma(bind, "PRAGMA foreign_keys=OFF")
    if _pragma(bind, "PRAGMA foreign_keys"):
        raise QROrderingMigrationRefused("SQLite foreign-key enforcement could not be turned off; rebuilding "
                                         "orders would cascade-delete order_items. Nothing was changed.")
    failed = False
    try:
        _pragma(bind, "BEGIN")
        yield
        cursor = raw.cursor()
        try:
            cursor.execute("PRAGMA foreign_key_check")
            violations = cursor.fetchall()
        finally:
            cursor.close()
        if violations:
            raise QROrderingMigrationRefused(f"foreign-key violations after the rebuild: {violations[:5]}; "
                                             "rolled back, nothing was changed.")
    except BaseException:
        failed = True
        raise
    finally:
        if raw.in_transaction:
            raw.rollback() if failed else raw.commit()
        _pragma(bind, "PRAGMA foreign_keys=ON")


PROFILE_FLAGS = (("qr_ordering_enabled", False), ("qr_bill_enabled", True),
                 ("qr_pdf_enabled", True), ("qr_shared_sessions", False))


def upgrade() -> None:
    bind = op.get_bind()
    with _sqlite_foreign_keys_off(bind):
        _upgrade_rebuilds(bind)


def _upgrade_rebuilds(bind) -> None:
    op.create_table(
        "table_sessions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("table_id", sa.Integer(), sa.ForeignKey("restaurant_tables.id", ondelete="RESTRICT",
                                                          name="fk_table_sessions_table_id"), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("cart_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("token_hash", name="uq_table_sessions_token_hash"),
    )
    op.create_index("ix_table_sessions_table_id", "table_sessions", ["table_id"])

    with op.batch_alter_table("restaurant_tables") as batch:
        batch.add_column(sa.Column("qr_token", sa.String(64), nullable=True))
        batch.add_column(sa.Column("qr_active", sa.Boolean(), nullable=False, server_default=sa.true()))
        batch.add_column(sa.Column("qr_updated_at", sa.DateTime(), nullable=True))
        batch.create_unique_constraint("uq_restaurant_tables_qr_token", ["qr_token"])
    tables = sa.table("restaurant_tables", sa.column("id", sa.Integer), sa.column("qr_token", sa.String))
    for (table_id,) in bind.execute(sa.select(tables.c.id)).all():
        bind.execute(tables.update().where(tables.c.id == table_id)
                     .values(qr_token=secrets.token_urlsafe(24)))

    with op.batch_alter_table("orders") as batch:
        batch.alter_column("user_id", existing_type=sa.Integer(), nullable=True)
        batch.add_column(sa.Column("table_session_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("client_token", sa.String(64), nullable=True))
        batch.create_foreign_key("fk_orders_table_session_id", "table_sessions", ["table_session_id"], ["id"],
                                 ondelete="RESTRICT")
        batch.create_index("ix_orders_table_session_id", ["table_session_id"])
        batch.create_unique_constraint("uq_orders_client_token", ["client_token"])
        batch.create_check_constraint("ck_orders_owner", "user_id IS NOT NULL OR table_session_id IS NOT NULL")

    with op.batch_alter_table("restaurant_profile") as batch:
        for name, default in PROFILE_FLAGS:
            batch.add_column(sa.Column(name, sa.Boolean(), nullable=False,
                                       server_default=sa.true() if default else sa.false()))


def downgrade() -> None:
    bind = op.get_bind()
    guest_orders = bind.execute(sa.text("SELECT COUNT(*) FROM orders WHERE user_id IS NULL")).scalar()
    if guest_orders:
        raise QROrderingMigrationRefused(
            f"Refusing to downgrade: {guest_orders} QR guest orders have no user account, and removing table "
            "sessions would orphan financial records. Nothing was changed.")
    with _sqlite_foreign_keys_off(bind):
        _downgrade_rebuilds()
        op.drop_table("table_sessions")


def _downgrade_rebuilds() -> None:
    with op.batch_alter_table("restaurant_profile") as batch:
        for name, _ in reversed(PROFILE_FLAGS):
            batch.drop_column(name)
    with op.batch_alter_table("orders") as batch:
        batch.drop_constraint("ck_orders_owner", type_="check")
        batch.drop_constraint("uq_orders_client_token", type_="unique")
        batch.drop_constraint("fk_orders_table_session_id", type_="foreignkey")
        batch.drop_index("ix_orders_table_session_id")
        batch.drop_column("client_token")
        batch.drop_column("table_session_id")
        batch.alter_column("user_id", existing_type=sa.Integer(), nullable=False)
    with op.batch_alter_table("restaurant_tables") as batch:
        batch.drop_constraint("uq_restaurant_tables_qr_token", type_="unique")
        batch.drop_column("qr_updated_at")
        batch.drop_column("qr_active")
        batch.drop_column("qr_token")

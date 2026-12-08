"""DC13: restaurant_profile.receipt_paper_width (POS-010 / D-POS-02).

Revision ID: c3a9e5d17f64
Revises: b7d1f4a9c382
Create Date: 2026-11-20 00:00:00.000000

The owner's D-POS-02 decision approved supporting both thermal roll sizes,
58 mm and 80 mm. Which one a till holds is a property of that installation's
hardware, so it is stored on the restaurant profile rather than in
configuration, and read by ``app/services/receipt.py`` to size the receipt's
print page box.

**No existing installation changes behaviour.** The column is NOT NULL with
``server_default='80mm'``, which is exactly the width the receipt was already
laid out for, so every existing row gets the layout it already printed and no
repair step is needed. A NOT NULL column with a server default is an in-place
``ALTER TABLE ADD COLUMN`` on both SQLite and MySQL.

Why ``batch_alter_table`` with ``copy_from``
--------------------------------------------
The new column carries a CHECK constraint, the pattern every constrained
string in this schema uses (``app/models/enums.py::enum_column``). SQLite
cannot add a CHECK to an existing table, so Alembic rebuilds the table -- and
a rebuild is only safe here if the rebuilt definition carries the table's
*other* constraints too. SQLAlchemy cannot reflect CHECK constraints, so a
plain batch rebuild would silently drop ``ck_restaurant_profile_singleton``
and ``ck_restaurant_profile_default_locale``: the singleton guard that is the
only thing stopping a second restaurant row, lost without an error anywhere.
``copy_from`` therefore passes the full table definition explicitly, and the
test module asserts all three CHECK constraints exist afterwards and that
downgrade leaves the original two.

On MySQL the same batch runs in place (ADD COLUMN, ADD CHECK) with no
rebuild, because MySQL supports both operations directly.

This migration adds no invoice-number sequence, and never will: the owner
decided the order id *is* the bill number, so there is nothing to allocate
and no second series to keep gapless.
"""
from __future__ import annotations

import logging

import sqlalchemy as sa
from alembic import op

logger = logging.getLogger("alembic.runtime.migration")

revision = "c3a9e5d17f64"
down_revision = "b7d1f4a9c382"
branch_labels = None
depends_on = None

TABLE = "restaurant_profile"
COLUMN = "receipt_paper_width"
LENGTH = 8
DEFAULT = "80mm"
WIDTHS = ("58mm", "80mm")
CHECK = "ck_restaurant_profile_receipt_paper_width"
SINGLETON = "ck_restaurant_profile_singleton"
LOCALE_CHECK = "ck_restaurant_profile_default_locale"
LOCALES = ("en", "ne")

_SUPPORTED_DIALECTS = ("sqlite", "mysql")


class ReceiptPaperMigrationRefused(RuntimeError):
    """The schema is not one this migration may change; nothing was changed."""


def _require_dialect(conn) -> None:
    if conn.dialect.name not in _SUPPORTED_DIALECTS:
        raise ReceiptPaperMigrationRefused(f"unsupported database dialect {conn.dialect.name!r}")


def _columns(conn, table: str) -> set[str]:
    return {c["name"] for c in sa.inspect(conn).get_columns(table)}


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN (" + ", ".join(f"'{v}'" for v in values) + ")"


def _exact_in(column: str, values: tuple[str, ...], dialect: str) -> str:
    """Byte-exact CHECK text for ``dialect``.

    SQLite compares strings byte by byte, so a plain ``IN`` is already exact
    there. MySQL compares using the column's collation -- case- and
    accent-insensitive both in production (``utf8mb4_unicode_ci``) and on a
    default MySQL 8 server (``utf8mb4_0900_ai_ci``) -- so a plain ``IN``
    would also accept ``'58MM'`` and ``'58mm '``. SQLAlchemy cannot map
    either back to a ``ReceiptPaperWidth`` when the row is read, so the
    receipt, and every page that reads the profile, would fail on a value the
    database had accepted. Casting to binary first makes the comparison
    byte-exact.

    This mirrors ``role_check_sql`` in 9a3e6c1d7b54 and the model's
    ``exact_value_checks``; ``tests/test_migrations.py`` compares the migrated
    schema against the models on both engines, so the three must agree.
    """
    listed = ", ".join(f"'{v}'" for v in values)
    if dialect == "mysql":
        return f"CAST({column} AS BINARY) IN ({listed})"
    return _in(column, values)


def _table(*, with_width: bool, dialect: str = "sqlite") -> sa.Table:
    """The table as it is *before* the change, for ``copy_from``.

    Hand-written rather than reflected so SQLite's rebuild keeps the CHECK
    constraints SQLAlchemy cannot reflect (see the module docstring). The
    column types and defaults match b1c4e7f9a2d5 and b7d1f4a9c382, which are
    the only revisions that have touched this table.
    """
    columns = [
        sa.Column("id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("tagline", sa.String(length=200), nullable=True),
        sa.Column("address", sa.String(length=255), nullable=True),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("default_locale", sa.String(length=8), server_default="en", nullable=False),
        sa.Column("logo_filename", sa.String(length=128), nullable=True),
        sa.Column("updated_by_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
    ]
    constraints = [
        sa.CheckConstraint("id = 1", name=SINGLETON),
        sa.CheckConstraint(_in("default_locale", LOCALES), name=LOCALE_CHECK),
        sa.ForeignKeyConstraint(["updated_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    ]
    if with_width:
        columns.append(sa.Column(COLUMN, sa.String(length=LENGTH), server_default=DEFAULT, nullable=False))
        constraints.append(sa.CheckConstraint(_exact_in(COLUMN, WIDTHS, dialect), name=CHECK))
    return sa.Table(TABLE, sa.MetaData(), *columns, *constraints)


def upgrade() -> None:
    conn = op.get_bind()
    _require_dialect(conn)

    if TABLE not in sa.inspect(conn).get_table_names():
        raise ReceiptPaperMigrationRefused(f"{TABLE} does not exist")

    if COLUMN in _columns(conn, TABLE):
        logger.info("receipt paper: %s.%s already exists; nothing to add", TABLE, COLUMN)
        return

    dialect = conn.dialect.name
    with op.batch_alter_table(TABLE, copy_from=_table(with_width=False, dialect=dialect)) as batch_op:
        batch_op.add_column(
            sa.Column(COLUMN, sa.String(length=LENGTH), server_default=DEFAULT, nullable=False))
        batch_op.create_check_constraint(CHECK, _exact_in(COLUMN, WIDTHS, dialect))
    logger.info("receipt paper: added %s.%s (every existing row defaults to %s)", TABLE, COLUMN, DEFAULT)


def downgrade() -> None:
    conn = op.get_bind()
    _require_dialect(conn)

    if COLUMN not in _columns(conn, TABLE):
        logger.info("receipt paper: %s.%s is already absent", TABLE, COLUMN)
        return

    narrow = conn.execute(
        sa.text(f"SELECT COUNT(*) FROM {TABLE} WHERE {COLUMN} <> :d"), {"d": DEFAULT}).scalar() or 0
    if narrow:
        # Not a refusal: the application falls back to 80 mm without the
        # column, which is the layout it had before this revision. Worth a
        # warning because a till configured for a 58 mm roll will start
        # printing the wide layout until the column is restored.
        logger.warning(
            "receipt paper: dropping %s.%s forgets a non-default roll width on %d row(s); "
            "the receipt reverts to the %s layout", TABLE, COLUMN, narrow, DEFAULT)

    with op.batch_alter_table(TABLE, copy_from=_table(with_width=True, dialect=conn.dialect.name)) as batch_op:
        batch_op.drop_constraint(CHECK, type_="check")
        batch_op.drop_column(COLUMN)
    logger.info("receipt paper: dropped %s.%s", TABLE, COLUMN)

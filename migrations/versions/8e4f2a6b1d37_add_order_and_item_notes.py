"""DC3: order and item notes (POS-006), and the open-order edit stamp (POS-005).

Revision ID: 8e4f2a6b1d37
Revises: 7d3e1f5a9c20
Create Date: 2026-11-19 00:00:00.000000

Behaviour-neutral: three nullable columns, no existing row changes, no
constraint on any existing column.

- ``orders.notes`` -- one free-text note for the whole order (allergy,
  "no onions", a table's request), bounded to 500 characters by the column
  and by the service.
- ``order_items.notes`` -- the same, per line, bounded to 255: a note that
  belongs to one dish ("extra spicy") rather than the order.
- ``orders.items_changed_at`` -- when the order's lines were last edited
  after it was placed (POS-005), so the kitchen board can show that a
  ticket it may already be cooking has changed. NULL means "never edited",
  which is every existing order.

Both note columns are plain text and are escaped at render time like every
other value (Jinja autoescaping; no template in this project uses ``|safe``).
Adding a nullable column is an in-place ``ALTER TABLE ADD COLUMN`` on both
SQLite and MySQL -- no table rebuild, so no foreign-key handling is needed
here, unlike the CHECK replacements in 6c2d9e4f7a13 and 7d3e1f5a9c20.

Each step completes only what is missing, so a rerun after a partial failure
finishes without manual repair. Downgrade drops the three columns; it refuses
nothing, because dropping them loses only the notes themselves -- and it
warns in the log when any are populated, so an operator doing it on a live
database sees what is about to go.
"""
from __future__ import annotations

import logging

import sqlalchemy as sa
from alembic import op

logger = logging.getLogger("alembic.runtime.migration")

revision = "8e4f2a6b1d37"
down_revision = "7d3e1f5a9c20"
branch_labels = None
depends_on = None

ORDERS = "orders"
ORDER_ITEMS = "order_items"

ORDER_NOTES = "notes"
ITEM_NOTES = "notes"
ITEMS_CHANGED_AT = "items_changed_at"

ORDER_NOTES_LENGTH = 500
ITEM_NOTES_LENGTH = 255

_SUPPORTED_DIALECTS = ("sqlite", "mysql")


class NotesMigrationRefused(RuntimeError):
    """The schema is not one this migration may change; nothing was changed."""


def _require_dialect(conn) -> None:
    if conn.dialect.name not in _SUPPORTED_DIALECTS:
        raise NotesMigrationRefused(f"unsupported database dialect {conn.dialect.name!r}")


def _columns(conn, table: str) -> set[str]:
    return {c["name"] for c in sa.inspect(conn).get_columns(table)}


def upgrade():
    conn = op.get_bind()
    _require_dialect(conn)

    if ORDER_NOTES not in _columns(conn, ORDERS):
        op.add_column(ORDERS, sa.Column(ORDER_NOTES, sa.String(ORDER_NOTES_LENGTH), nullable=True))
    if ITEMS_CHANGED_AT not in _columns(conn, ORDERS):
        op.add_column(ORDERS, sa.Column(ITEMS_CHANGED_AT, sa.DateTime(), nullable=True))
    if ITEM_NOTES not in _columns(conn, ORDER_ITEMS):
        op.add_column(ORDER_ITEMS, sa.Column(ITEM_NOTES, sa.String(ITEM_NOTES_LENGTH), nullable=True))

    missing = [name for table, name in ((ORDERS, ORDER_NOTES), (ORDERS, ITEMS_CHANGED_AT),
                                        (ORDER_ITEMS, ITEM_NOTES))
               if name not in _columns(conn, table)]
    if missing:
        raise NotesMigrationRefused(f"verification failed: {missing} missing after the upgrade")


def downgrade():
    conn = op.get_bind()
    _require_dialect(conn)

    for table, column in ((ORDERS, ORDER_NOTES), (ORDER_ITEMS, ITEM_NOTES)):
        if column in _columns(conn, table):
            populated = conn.execute(
                sa.text(f"SELECT COUNT(*) FROM {table} WHERE {column} IS NOT NULL")).scalar()
            if populated:
                logger.warning("Dropping %s.%s discards %s note(s).", table, column, populated)
    for table, column in ((ORDERS, ORDER_NOTES), (ORDERS, ITEMS_CHANGED_AT), (ORDER_ITEMS, ITEM_NOTES)):
        if column in _columns(conn, table):
            op.drop_column(table, column)

"""DC10: configurable reservation slots and booking horizon (UX-006).

Revision ID: a4c8e2f6b905
Revises: 9b7c3e5d8f21
Create Date: 2026-11-20 00:00:00.000000

One new table, ``reservation_settings``, holding a single row. No existing
table is touched and no existing row changes.

**Behaviour-neutral on upgrade.** The table is created *empty*, and
``app/services/reservations.py`` falls back to the constants it replaced
(11:00–21:00 in two-hour slots, 60 days ahead) when no row exists. A
restaurant that never opens the settings page therefore behaves exactly as
it did before this migration, and no row is written merely by someone
reading the booking page.

**Existing reservations are unaffected, by design rather than by luck.**
The settings are consulted when a *new* booking is validated and nowhere
else, so a booking already in the table keeps its time, still appears in
every list, and can still be seated or cancelled — even if an administrator
later stops offering that sitting. Nothing here migrates, rewrites or
validates an existing reservation.

**The double-booking guarantee is untouched.** It rests on the unique
constraint ``(table_id, reservation_date, reservation_time, holds_slot)``
on ``reservations``, which this migration does not go near. The settings
store a first sitting, a last sitting and a slot length rather than an
arbitrary list of times, so the slots derived from them cannot overlap —
an administrator cannot configure a schedule that lets two parties hold the
same table.

The CHECK constraints below mirror the bounds in the model and the service,
so a row inserted by any route — including a future one, or a hand-written
``UPDATE`` — is held to the same rules.

Each step completes only what is missing, so a rerun after a partial
failure finishes without manual repair. Downgrade drops the table, which
returns the restaurant to the built-in defaults; it warns in the log if a
configuration is being discarded.
"""
from __future__ import annotations

import logging

import sqlalchemy as sa
from alembic import op

logger = logging.getLogger("alembic.runtime.migration")

revision = "a4c8e2f6b905"
down_revision = "9b7c3e5d8f21"
branch_labels = None
depends_on = None

TABLE = "reservation_settings"

# Kept in step with app/models/reservation_settings.py.
FIRST_DEFAULT = 11
LAST_DEFAULT = 21
LENGTH_DEFAULT = 2
DAYS_DEFAULT = 60

MIN_HOUR, MAX_HOUR = 0, 23
MIN_LENGTH, MAX_LENGTH = 1, 12
MIN_DAYS, MAX_DAYS = 1, 365

_SUPPORTED_DIALECTS = ("sqlite", "mysql")


class ReservationSettingsMigrationRefused(RuntimeError):
    """The schema is not one this migration may change; nothing was changed."""


def _require_dialect(conn) -> None:
    if conn.dialect.name not in _SUPPORTED_DIALECTS:
        raise ReservationSettingsMigrationRefused(
            f"unsupported database dialect {conn.dialect.name!r}")


def _tables(conn) -> set[str]:
    return set(sa.inspect(conn).get_table_names())


def upgrade() -> None:
    conn = op.get_bind()
    _require_dialect(conn)

    if TABLE in _tables(conn):
        logger.info("reservation settings: %s already exists; nothing to create", TABLE)
        return

    op.create_table(
        TABLE,
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("first_slot_hour", sa.Integer(), nullable=False,
                  server_default=str(FIRST_DEFAULT)),
        sa.Column("last_slot_hour", sa.Integer(), nullable=False,
                  server_default=str(LAST_DEFAULT)),
        sa.Column("slot_length_hours", sa.Integer(), nullable=False,
                  server_default=str(LENGTH_DEFAULT)),
        sa.Column("max_days_ahead", sa.Integer(), nullable=False,
                  server_default=str(DAYS_DEFAULT)),
        sa.Column("updated_by_id", sa.Integer(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["updated_by_id"], ["users.id"], ondelete="SET NULL",
                                name="fk_reservation_settings_updated_by_id_users"),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(f"first_slot_hour >= {MIN_HOUR} AND first_slot_hour <= {MAX_HOUR}",
                           name="ck_reservation_settings_first_slot_hour"),
        sa.CheckConstraint(f"last_slot_hour >= {MIN_HOUR} AND last_slot_hour <= {MAX_HOUR}",
                           name="ck_reservation_settings_last_slot_hour"),
        # Equality is allowed: one sitting a day is a real restaurant.
        sa.CheckConstraint("last_slot_hour >= first_slot_hour",
                           name="ck_reservation_settings_slot_order"),
        sa.CheckConstraint(f"slot_length_hours >= {MIN_LENGTH} AND slot_length_hours <= {MAX_LENGTH}",
                           name="ck_reservation_settings_slot_length"),
        sa.CheckConstraint(f"max_days_ahead >= {MIN_DAYS} AND max_days_ahead <= {MAX_DAYS}",
                           name="ck_reservation_settings_max_days_ahead"),
    )
    # Deliberately no seed row: an absent row means "the built-in defaults",
    # which is how upgrading changes nothing. Writing one here would also
    # record an `updated_by` of nobody for a change nobody made.
    logger.info("reservation settings: created %s (empty -- defaults apply)", TABLE)


def downgrade() -> None:
    conn = op.get_bind()
    _require_dialect(conn)

    if TABLE not in _tables(conn):
        logger.info("reservation settings: %s is already absent", TABLE)
        return

    rows = conn.execute(sa.text(f"SELECT COUNT(*) FROM {TABLE}")).scalar() or 0
    if rows:
        # Not a refusal: dropping this returns the restaurant to the
        # built-in slot times, and no reservation depends on the row. But an
        # operator should see that a configuration is going.
        logger.warning(
            "reservation settings: dropping %s discards this restaurant's configured "
            "slots; bookings are unaffected and the built-in defaults apply again", TABLE)

    op.drop_table(TABLE)
    logger.info("reservation settings: dropped %s", TABLE)

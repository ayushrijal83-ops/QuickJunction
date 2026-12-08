"""UX-006 — the restaurant's reservation slot configuration.

One row, like ``pricing_settings``: this is a single restaurant's
configuration, not a collection.

**Why three numbers rather than a list of times.** The slots could have
been stored as an arbitrary list, but the application's double-booking
guarantee is a unique constraint on
``(table_id, reservation_date, reservation_time, holds_slot)`` — it holds
only because every booking lands on an exact slot start and slots do not
overlap. Deriving the slots from a first sitting, a last sitting and a slot
length makes non-overlap true **by construction**, so an administrator
cannot configure a schedule that quietly lets two parties hold the same
table. An arbitrary list would have made that an invariant to police
rather than one to rely on.

The defaults reproduce the constants this replaced exactly — 11:00 to 21:00
in two-hour slots, 60 days ahead — so an installation that never touches
the settings behaves as it did before.
"""

from __future__ import annotations

from datetime import datetime, time

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.extensions import db

#: The behaviour before UX-006, preserved as the defaults.
DEFAULT_FIRST_SLOT_HOUR = 11
DEFAULT_LAST_SLOT_HOUR = 21
DEFAULT_SLOT_LENGTH_HOURS = 2
DEFAULT_MAX_DAYS_AHEAD = 60

#: Bounds an administrator is held to. The hour bounds are the day itself;
#: the horizon's upper bound keeps the booking calendar finite, since every
#: open day is a page a customer can request.
MIN_HOUR = 0
MAX_HOUR = 23
MIN_SLOT_LENGTH_HOURS = 1
MAX_SLOT_LENGTH_HOURS = 12
MIN_DAYS_AHEAD = 1
MAX_DAYS_AHEAD_LIMIT = 365


class ReservationSettings(db.Model):
    """When this restaurant takes bookings, and how far ahead."""

    __tablename__ = "reservation_settings"
    __table_args__ = (
        sa.CheckConstraint(
            f"first_slot_hour >= {MIN_HOUR} AND first_slot_hour <= {MAX_HOUR}",
            name="ck_reservation_settings_first_slot_hour"),
        sa.CheckConstraint(
            f"last_slot_hour >= {MIN_HOUR} AND last_slot_hour <= {MAX_HOUR}",
            name="ck_reservation_settings_last_slot_hour"),
        # The last sitting cannot precede the first. Equality is allowed: a
        # restaurant that takes one sitting a day is a real restaurant.
        sa.CheckConstraint("last_slot_hour >= first_slot_hour",
                           name="ck_reservation_settings_slot_order"),
        sa.CheckConstraint(
            f"slot_length_hours >= {MIN_SLOT_LENGTH_HOURS} "
            f"AND slot_length_hours <= {MAX_SLOT_LENGTH_HOURS}",
            name="ck_reservation_settings_slot_length"),
        sa.CheckConstraint(
            f"max_days_ahead >= {MIN_DAYS_AHEAD} AND max_days_ahead <= {MAX_DAYS_AHEAD_LIMIT}",
            name="ck_reservation_settings_max_days_ahead"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    first_slot_hour: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default=str(DEFAULT_FIRST_SLOT_HOUR))
    last_slot_hour: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default=str(DEFAULT_LAST_SLOT_HOUR))
    slot_length_hours: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default=str(DEFAULT_SLOT_LENGTH_HOURS))
    max_days_ahead: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default=str(DEFAULT_MAX_DAYS_AHEAD))

    updated_by_id: Mapped[int | None] = mapped_column(
        sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        sa.DateTime, server_default=sa.func.now(), onupdate=sa.func.now(), nullable=False)

    @property
    def slot_starts(self) -> tuple[time, ...]:
        """The sitting times this configuration offers, earliest first.

        Non-overlapping by construction, which is what the unique
        constraint behind the double-booking guarantee relies on.
        """
        return tuple(
            time(hour) for hour in
            range(self.first_slot_hour, self.last_slot_hour + 1, self.slot_length_hours)
        )

    def __repr__(self) -> str:  # pragma: no cover - debug aid only
        return (f"<ReservationSettings {self.first_slot_hour}:00-{self.last_slot_hour}:00 "
                f"every {self.slot_length_hours}h, {self.max_days_ahead}d ahead>")

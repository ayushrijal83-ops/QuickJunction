"""Table reservations.

**Slot model** (no slot policy existed before, so this is the smallest one
that is deterministic and database-enforceable): the day is split into fixed,
non-overlapping two-hour slots starting at ``SLOT_STARTS``. A reservation
books exactly one table for exactly one slot, so two bookings conflict iff
they share (table, date, slot) -- which ``uq_reservations_table_slot`` makes
impossible to commit twice, even under concurrency.

**Table status vs reservations.** ``RestaurantTable.status`` is *current*
floor state (who is sitting there now). Future availability is answered only
from this module's slot bookings; the one current status that also blocks
future bookings is OUT_OF_SERVICE. A table being OCCUPIED or CLEANING right
now says nothing about 19:00 next Friday, and a booking never changes the
table's current status.

**Ownership.** Every write takes the owning ``User`` from the caller, which
takes it from the session -- no function here accepts a user id from a form.

**Per-customer cap (M2).** A customer may hold at most
``RESERVATION_ACTIVE_LIMIT`` (default 2) *active future* reservations: status
CONFIRMED and a slot that has not started yet. CANCELLED, COMPLETED and
NO_SHOW rows never count, nor does a CONFIRMED row whose slot has begun.
The check and the insert are serialised per customer by locking that
customer's ``users`` row (``SELECT ... FOR UPDATE``) before counting, so two
simultaneous requests cannot both see "one left" (see _enforce_active_limit).
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import selectinload

from flask import current_app

from app.extensions import db
from app.models.reservation_settings import (
    DEFAULT_FIRST_SLOT_HOUR,
    DEFAULT_LAST_SLOT_HOUR,
    DEFAULT_MAX_DAYS_AHEAD,
    DEFAULT_SLOT_LENGTH_HOURS,
    MAX_DAYS_AHEAD_LIMIT,
    MAX_HOUR,
    MAX_SLOT_LENGTH_HOURS,
    MIN_DAYS_AHEAD,
    MIN_HOUR,
    MIN_SLOT_LENGTH_HOURS,
    ReservationSettings,
)
from app.models.reservation import Reservation, ReservationStatus
from app.models.restaurant_table import RestaurantTable, TableStatus
from app.models.user import User
from app.services.audit import commit_with
from app.services.errors import ValidationError
from app.utils.clock import db_now
from app.services.access import authorize, authorize_actor
from app.utils.permissions import Permission

# The behaviour before UX-006 made these configurable. They remain as the
# defaults (see app/models/reservation_settings.py), so an installation
# that never changes anything behaves exactly as it did. Read the *current*
# rules through ``slot_starts()`` and ``max_days_ahead()`` below, never
# these names directly.
SLOT_STARTS = tuple(time(hour) for hour in (11, 13, 15, 17, 19, 21))
MAX_DAYS_AHEAD = 60

R = ReservationStatus
ALLOWED_RESERVATION_TRANSITIONS: dict[ReservationStatus, frozenset[ReservationStatus]] = {
    R.CONFIRMED: frozenset({R.COMPLETED, R.NO_SHOW, R.CANCELLED}),
    R.COMPLETED: frozenset(),
    R.NO_SHOW: frozenset(),
    R.CANCELLED: frozenset(),
}


class ReservationError(ValidationError):
    pass


def _fail(field: str, message: str):
    raise ReservationError({field: [message]})


def parse_slot(raw_date, raw_time, raw_guests) -> tuple[date, time, int]:
    """Validate the requested slot and party size. Accepts strings (query
    string / form) or already-typed values."""
    try:
        day = raw_date if isinstance(raw_date, date) else date.fromisoformat(str(raw_date or ""))
    except ValueError:
        _fail("reservation_date", "Choose a valid date.")
    try:
        slot = raw_time if isinstance(raw_time, time) else time.fromisoformat(str(raw_time or ""))
    except ValueError:
        _fail("reservation_time", "Choose a valid time.")
    # UX-006: the configured sittings, which default to SLOT_STARTS.
    if slot not in slot_starts():
        _fail("reservation_time", "Choose one of the listed booking times.")
    try:
        guests = int(raw_guests)
    except (TypeError, ValueError):
        _fail("guest_count", "Enter the number of guests.")
    if guests < 1:
        _fail("guest_count", "At least one guest is required.")

    now = db_now()
    if datetime.combine(day, slot) <= now:
        _fail("reservation_date", "That time has already passed.")
    horizon = max_days_ahead()
    if day > now.date() + timedelta(days=horizon):
        _fail("reservation_date", f"Bookings open at most {horizon} days ahead.")
    return day, slot, guests


def _booked_table_ids(day: date, slot: time) -> set[int]:
    return set(db.session.scalars(
        sa.select(Reservation.table_id).where(
            Reservation.reservation_date == day, Reservation.reservation_time == slot,
            Reservation.holds_slot.is_(True),
        )
    ))


def available_tables(day: date, slot: time, guests: int) -> list[RestaurantTable]:
    """Tables that can take this party in this slot: in service, big enough,
    and not already booked for the slot. Current floor status is ignored."""
    booked = _booked_table_ids(day, slot)
    return [
        t for t in db.session.query(RestaurantTable).order_by(RestaurantTable.capacity, RestaurantTable.name)
        if t.status != TableStatus.OUT_OF_SERVICE and t.capacity >= guests and t.id not in booked
    ]


def active_future_filter(now: datetime):
    """CONFIRMED and the slot has not started -- what counts toward the cap."""
    return sa.and_(
        Reservation.status == ReservationStatus.CONFIRMED,
        sa.or_(Reservation.reservation_date > now.date(),
               sa.and_(Reservation.reservation_date == now.date(), Reservation.reservation_time > now.time())),
    )


def _enforce_active_limit(owner: User) -> None:
    """Serialise this customer's bookings, then count their active ones.

    1. End the current transaction. Nothing has been written yet in this
       call; this only drops the REPEATABLE READ snapshot an earlier read in
       the request may have opened, which could predate a booking the other
       request is about to commit.
    2. Lock the customer's ``users`` row (``SELECT ... FOR UPDATE``): a
       concurrent booking by the same customer waits here until the first
       commits or rolls back.
    3. Count with a plain read. It is the transaction's first consistent
       read, so its snapshot is taken *after* the lock was granted and sees
       every booking the previous lock holder committed.

    A locking read (``FOR UPDATE``) on ``reservations`` is deliberately not
    used for the count: its gap locks on the user index made two *different*
    customers' inserts deadlock each other (found by the MySQL slot-race test).
    """
    # Read the id first: after the rollback ``owner`` is expired, and touching
    # it would reload it with a plain SELECT -- opening the snapshot before
    # the lock and defeating step 3 (found by the MySQL cap-race test).
    owner_id = owner.id
    db.session.rollback()
    db.session.execute(sa.select(User.id).where(User.id == owner_id).with_for_update())
    taken = db.session.scalar(
        sa.select(sa.func.count(Reservation.id))
        .where(Reservation.user_id == owner_id, active_future_filter(db_now()))
    )
    limit = current_app.config["RESERVATION_ACTIVE_LIMIT"]
    if taken >= limit:
        db.session.rollback()  # release the lock
        _fail("reservation", f"You already have {limit} upcoming reservations. "
                             "Cancel one before booking another.")


def create_reservation(owner: User, raw_table_id, raw_date, raw_time, raw_guests, *, audit=None) -> Reservation:
    """``audit(reservation)`` adds the audit row in the booking's transaction."""
    day, slot, guests = parse_slot(raw_date, raw_time, raw_guests)
    try:
        table = db.session.get(RestaurantTable, int(raw_table_id))
    except (TypeError, ValueError):
        table = None
    if table is None:
        _fail("table_id", "Choose a table.")
    if table.status == TableStatus.OUT_OF_SERVICE:
        _fail("table_id", f"{table.name} is out of service.")
    if guests > table.capacity:
        _fail("guest_count", f"{table.name} seats at most {table.capacity}.")
    _enforce_active_limit(owner)

    reservation = Reservation(
        user_id=owner.id, table_id=table.id, reservation_date=day, reservation_time=slot,
        guest_count=guests, status=ReservationStatus.CONFIRMED, holds_slot=True,
    )
    db.session.add(reservation)
    try:
        # No pre-check for a clash: the unique index is the check, and it is
        # the only one that holds when two customers submit at once.
        commit_with(audit, reservation)
    except IntegrityError:
        db.session.rollback()
        _fail("table_id", f"{table.name} has just been booked for that time. Please choose another table or time.")
    return reservation


def _apply(reservation: Reservation, from_status: ReservationStatus, new_status: ReservationStatus,
           owner_id: int | None = None, audit=None) -> bool:
    """Conditional UPDATE -- same concurrency pattern as order transitions.
    ``audit(previous)`` runs only for the winner, in the same transaction."""
    stmt = (
        sa.update(Reservation)
        .where(Reservation.id == reservation.id, Reservation.status == from_status)
        .values(status=new_status, holds_slot=None if new_status == ReservationStatus.CANCELLED else True)
        .execution_options(synchronize_session=False)
    )
    if owner_id is not None:
        stmt = stmt.where(Reservation.user_id == owner_id)
    try:
        won = db.session.execute(stmt).rowcount == 1
        commit_with(audit if won else None, from_status)
    except SQLAlchemyError:
        db.session.rollback()
        _fail("status", "Could not update the reservation. Please try again.")
    db.session.refresh(reservation)
    return won


def customer_can_cancel(reservation: Reservation) -> bool:
    return (reservation.status == ReservationStatus.CONFIRMED
            and datetime.combine(reservation.reservation_date, reservation.reservation_time) > db_now())


def cancel_reservation_as_customer(reservation: Reservation, owner: User, *, audit=None) -> ReservationStatus:
    previous = reservation.status
    if reservation.user_id != owner.id:
        _fail("status", "Reservation not found.")
    if not customer_can_cancel(reservation) or not _apply(
        reservation, ReservationStatus.CONFIRMED, ReservationStatus.CANCELLED, owner_id=owner.id, audit=audit
    ):
        _fail("status", f"This reservation is {reservation.status.value.replace('_', ' ')} "
                        "and can no longer be cancelled online.")
    return previous


def update_reservation_status(reservation: Reservation, raw_status, *, actor: User | None = None, audit=None) -> ReservationStatus:
    # AUTH-009: the service authorizes its actor itself (route bypass resistance).
    authorize_actor(actor, Permission.RESERVATIONS_MANAGE)
    try:
        new_status = ReservationStatus(raw_status)
    except ValueError:
        _fail("status", "Unknown reservation status.")
    previous = reservation.status
    if new_status not in ALLOWED_RESERVATION_TRANSITIONS[previous] or not _apply(
        reservation, previous, new_status, audit=audit
    ):
        _fail("status", f"Cannot change a reservation from {reservation.status.value} to {new_status.value}.")
    return previous


def get_reservation_for_user(reservation_id: int, user_id: int) -> Reservation | None:
    """Ownership in the query, as with orders: someone else's id and a
    nonexistent id are indistinguishable (both None -> 404)."""
    return db.session.query(Reservation).filter_by(id=reservation_id, user_id=user_id).first()


def list_reservations_for_user(user_id: int) -> list[Reservation]:
    return (
        db.session.query(Reservation).options(selectinload(Reservation.table))
        .filter_by(user_id=user_id)
        .order_by(Reservation.reservation_date.desc(), Reservation.reservation_time.desc())
        .all()
    )


def list_reservations_for_staff(since: date) -> list[Reservation]:
    return (
        db.session.query(Reservation)
        .options(selectinload(Reservation.table), selectinload(Reservation.user))
        .filter(Reservation.reservation_date >= since)
        .order_by(Reservation.reservation_date, Reservation.reservation_time, Reservation.id)
        .all()
    )

# --- UX-006: configurable slots and booking horizon -------------------------------------
#
# These three functions replace the module constants ``SLOT_STARTS`` and
# ``MAX_DAYS_AHEAD`` as the *source* of the booking rules. The constants
# remain, as the defaults an installation that never configures anything
# keeps -- so behaviour before and after UX-006 is identical until an
# administrator changes something.
#
# Two guarantees the rest of this module depends on, and which configuring
# must not weaken:
#
# 1. **Double booking.** The unique constraint
#    ``(table_id, reservation_date, reservation_time, holds_slot)`` holds
#    because bookings land on exact slot starts that do not overlap. The
#    settings model derives its slots from a first sitting, a last sitting
#    and a length, so non-overlap is true by construction rather than
#    something an administrator could configure away.
# 2. **Existing bookings.** Settings are consulted when a *new* booking is
#    validated, and nowhere else. A booking already in the table keeps its
#    time, still appears in every list, and can still be seated or
#    cancelled, even if its time is no longer one the restaurant offers.

_RESERVATION_SETTINGS_ID = 1


def reservation_settings() -> ReservationSettings:
    """The stored configuration, or an unsaved row carrying the defaults.

    Nothing is written here: a read must never create a row, or the first
    person to look at the booking page becomes its author.
    """
    row = db.session.get(ReservationSettings, _RESERVATION_SETTINGS_ID)
    if row is not None:
        return row
    return ReservationSettings(
        id=_RESERVATION_SETTINGS_ID,
        first_slot_hour=DEFAULT_FIRST_SLOT_HOUR,
        last_slot_hour=DEFAULT_LAST_SLOT_HOUR,
        slot_length_hours=DEFAULT_SLOT_LENGTH_HOURS,
        max_days_ahead=DEFAULT_MAX_DAYS_AHEAD,
    )


def slot_starts() -> tuple[time, ...]:
    """The sitting times currently offered."""
    return reservation_settings().slot_starts


def max_days_ahead() -> int:
    """How far ahead bookings are open."""
    return reservation_settings().max_days_ahead


def _int_setting(raw, field: str, label: str) -> int:
    try:
        return int(str(raw).strip())
    except (TypeError, ValueError):
        _fail(field, f"{label} must be a whole number.")


def update_reservation_settings(raw_first, raw_last, raw_length, raw_days,
                                actor: User, *, audit=None) -> dict:
    """UX-006. Requires ``settings.pricing.manage`` -- the capability that
    already covers "the operating settings of this branch" (Owner and
    Admin; a Manager is denied it so that it cannot raise the cap limiting
    its own discounts).

    Authorized here as well as at the route (AUTH-009), returns
    ``{"from": ..., "to": ...}``, and ``audit(change)`` writes the audit row
    in the same transaction.

    Existing bookings are untouched: this writes one settings row and
    nothing else.
    """
    authorize(actor, Permission.SETTINGS_PRICING_MANAGE)

    first = _int_setting(raw_first, "first_slot_hour", "The first sitting")
    last = _int_setting(raw_last, "last_slot_hour", "The last sitting")
    length = _int_setting(raw_length, "slot_length_hours", "The slot length")
    days = _int_setting(raw_days, "max_days_ahead", "The booking horizon")

    if not MIN_HOUR <= first <= MAX_HOUR:
        _fail("first_slot_hour", f"The first sitting must be between {MIN_HOUR}:00 and {MAX_HOUR}:00.")
    if not MIN_HOUR <= last <= MAX_HOUR:
        _fail("last_slot_hour", f"The last sitting must be between {MIN_HOUR}:00 and {MAX_HOUR}:00.")
    if last < first:
        _fail("last_slot_hour", "The last sitting cannot be earlier than the first.")
    if not MIN_SLOT_LENGTH_HOURS <= length <= MAX_SLOT_LENGTH_HOURS:
        _fail("slot_length_hours",
              f"A slot must be between {MIN_SLOT_LENGTH_HOURS} and {MAX_SLOT_LENGTH_HOURS} hours.")
    if not MIN_DAYS_AHEAD <= days <= MAX_DAYS_AHEAD_LIMIT:
        _fail("max_days_ahead",
              f"Bookings must open between {MIN_DAYS_AHEAD} and {MAX_DAYS_AHEAD_LIMIT} days ahead.")

    before = reservation_settings()
    change = {
        "from": [before.first_slot_hour, before.last_slot_hour,
                 before.slot_length_hours, before.max_days_ahead],
        "to": [first, last, length, days],
    }

    row = db.session.get(ReservationSettings, _RESERVATION_SETTINGS_ID)
    if row is None:
        row = ReservationSettings(id=_RESERVATION_SETTINGS_ID)
    row.first_slot_hour, row.last_slot_hour = first, last
    row.slot_length_hours, row.max_days_ahead = length, days
    row.updated_by_id = actor.id
    db.session.add(row)
    change["slots"] = [slot.strftime("%H:%M") for slot in row.slot_starts]
    commit_with(audit, change)
    return change

def upcoming_outside_the_slots() -> list[Reservation]:
    """Future confirmed bookings whose time the restaurant no longer offers.

    Shown on the settings page so that narrowing the hours has a visible
    consequence rather than a silent one. These bookings remain entirely
    valid -- they keep their time, appear in every list, and can be seated
    or cancelled as usual -- but somebody should probably telephone the
    guest, and an administrator cannot act on what they are not told.
    """
    offered = set(slot_starts())
    today = db_now().date()
    return [
        booking for booking in db.session.execute(
            sa.select(Reservation).where(
                Reservation.reservation_date >= today,
                Reservation.status == ReservationStatus.CONFIRMED,
            ).order_by(Reservation.reservation_date, Reservation.reservation_time)
        ).scalars().all()
        if booking.reservation_time not in offered
    ]

"""Restaurant table management.

Table status is operational state with an explicit transition allow-list,
the same pattern as ``ALLOWED_STATUS_TRANSITIONS`` for orders. No function
here ever touches an order: freeing a table leaves every historical order's
``table_id`` exactly where it was.
"""

from __future__ import annotations

import secrets

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from app.extensions import db
from app.models.order import Order, OrderStatus
from app.models.payment_ledger import LedgerEntryType, PaymentLedgerEntry
from app.models.restaurant_table import MAX_CAPACITY, MIN_CAPACITY, RestaurantTable, TableStatus
from app.models.table_session import TableSession
from app.models.user import User
from app.services.audit import commit_with
from app.services.errors import ValidationError
from app.services.access import authorize, authorize_actor
from app.utils.clock import db_now
from app.utils.permissions import Permission

S = TableStatus
ALLOWED_TABLE_TRANSITIONS: dict[TableStatus, frozenset[TableStatus]] = {
    S.AVAILABLE: frozenset({S.OCCUPIED, S.RESERVED, S.OUT_OF_SERVICE}),
    S.RESERVED: frozenset({S.OCCUPIED, S.AVAILABLE, S.OUT_OF_SERVICE}),
    S.OCCUPIED: frozenset({S.CLEANING, S.AVAILABLE}),
    S.CLEANING: frozenset({S.AVAILABLE, S.OUT_OF_SERVICE}),
    S.OUT_OF_SERVICE: frozenset({S.AVAILABLE}),
}

# Statuses from which a new party may be seated (M3): exactly those the
# lifecycle above allows to move to OCCUPIED -- AVAILABLE and RESERVED (staff
# seating the party the table was held for). OCCUPIED, CLEANING and
# OUT_OF_SERVICE are refused. Derived, so the two can never disagree.
SEATABLE_STATUSES = frozenset(s for s, targets in ALLOWED_TABLE_TRANSITIONS.items() if S.OCCUPIED in targets)

ACTIVE_ORDER_STATUSES = (
    OrderStatus.PENDING, OrderStatus.CONFIRMED, OrderStatus.PREPARING, OrderStatus.READY, OrderStatus.SERVED,
)


class TableError(ValidationError):
    pass


def new_qr_token() -> str:
    """A table's QR token: 192 random bits, URL-safe (app/services/table_qr.py)."""
    return secrets.token_urlsafe(24)


def _validated(name: str | None, capacity) -> tuple[str, int]:
    errors: dict[str, list[str]] = {}
    name = (name or "").strip()
    if not name or len(name) > 40:
        errors["name"] = ["Table name is required (max 40 characters)."]
    try:
        capacity = int(capacity)
    except (TypeError, ValueError):
        capacity = None
    if capacity is None or not MIN_CAPACITY <= capacity <= MAX_CAPACITY:
        errors["capacity"] = [f"Capacity must be a whole number from {MIN_CAPACITY} to {MAX_CAPACITY}."]
    if errors:
        raise TableError(errors)
    return name, capacity


def _commit_or_duplicate(name: str, audit=None, *args) -> None:
    try:
        commit_with(audit, *args)
    except IntegrityError:
        db.session.rollback()
        raise TableError({"name": [f"A table named {name!r} already exists."]})


def create_table(name: str | None, capacity, *, actor: User | None = None, audit=None) -> RestaurantTable:
    # AUTH-009: the service authorizes its actor itself (route bypass resistance).
    authorize_actor(actor, Permission.TABLES_MANAGE)
    name, capacity = _validated(name, capacity)
    # Every new table gets its QR code at once (the column's default); renaming keeps it.
    table = RestaurantTable(name=name, capacity=capacity, status=TableStatus.AVAILABLE)
    db.session.add(table)
    _commit_or_duplicate(name, audit, table)
    return table


def update_table(table: RestaurantTable, name: str | None, capacity, *, actor: User | None = None, audit=None) -> None:
    # AUTH-009: the service authorizes its actor itself (route bypass resistance).
    authorize_actor(actor, Permission.TABLES_MANAGE)
    table.name, table.capacity = _validated(name, capacity)
    _commit_or_duplicate(table.name, audit, table)


def change_table_status(table: RestaurantTable, raw_status: str | None, *, actor: User | None = None, audit=None) -> TableStatus:
    """Returns the previous status; raises ``TableError`` on an unknown value
    or a transition outside the allow-list. ``audit(previous)`` adds the
    audit row in the same transaction."""
    # AUTH-009: the service authorizes its actor itself (route bypass resistance).
    authorize_actor(actor, Permission.TABLES_OPERATE)
    try:
        new_status = TableStatus(raw_status)
    except ValueError:
        raise TableError({"status": ["Unknown table status."]})
    previous = table.status
    if new_status not in ALLOWED_TABLE_TRANSITIONS[previous]:
        raise TableError({"status": [f"Cannot change a table from {previous.value} to {new_status.value}."]})
    if previous is S.AVAILABLE:
        # Before the table row is written: guest checkout locks session, then table.
        end_finished_visits(table.id)
    table.status = new_status
    commit_with(audit, previous)
    return previous


def release_table_if_idle(table_id: int) -> None:
    """OCCUPIED -> CLEANING once no active order remains on the table. Called
    inside the order transition's transaction (no commit here), so the table
    and the order change together."""
    table = db.session.get(RestaurantTable, table_id)
    still_busy = db.session.query(Order.id).filter(
        Order.table_id == table_id, Order.status.in_(ACTIVE_ORDER_STATUSES)
    ).first()
    if table.status == S.OCCUPIED and still_busy is None:
        table.status = S.CLEANING


def finished_visits(session_ids, *, lock: bool = False) -> set[int]:
    """Which of these QR guest sessions are done: something was served, and
    every order that was not cancelled is completed and paid. Paid means the
    guest handed the money over: a later refund does not reopen the visit.

    Completed alone is not enough. An order is completed when the food is out,
    with the guest still at the table and often still to pay."""
    orders = sa.select(Order.id, Order.table_session_id, Order.status, Order.total, Order.amount_settled).where(
        Order.table_session_id.in_(session_ids))
    if lock:                                    # the latest committed rows, not this transaction's snapshot
        orders = orders.with_for_update(read=True)
    live = [o for o in db.session.execute(orders) if o.status is not OrderStatus.CANCELLED]
    refunded = dict(db.session.execute(
        sa.select(PaymentLedgerEntry.order_id, -sa.func.sum(PaymentLedgerEntry.amount))
        .where(PaymentLedgerEntry.order_id.in_([o.id for o in live]),
               PaymentLedgerEntry.entry_type == LedgerEntryType.REFUND)
        .group_by(PaymentLedgerEntry.order_id)).all()) if live else {}
    unfinished = {o.table_session_id for o in live
                  if o.status is not OrderStatus.COMPLETED or o.amount_settled + refunded.get(o.id, 0) < o.total}
    return {o.table_session_id for o in live} - unfinished


def end_finished_visits(table_id: int) -> None:
    """The table is being taken from AVAILABLE, so the parties before it are
    gone: their finished QR visits may not order to it again. (While the table
    is still AVAILABLE, ``table_qr.visit_ended`` works this out itself.) A
    session another transaction holds is placing an order, so it is not
    finished: skipped, never waited for. No commit here."""
    ids = db.session.scalars(
        sa.select(TableSession.id).where(TableSession.table_id == table_id, TableSession.revoked_at.is_(None),
                                         TableSession.expires_at > db_now()).with_for_update(skip_locked=True)
    ).all()
    if ids and (done := finished_visits(ids, lock=True)):
        db.session.execute(sa.update(TableSession).where(TableSession.id.in_(done)).values(revoked_at=db_now()))


def takes_guest_orders(table: RestaurantTable, session_id: int) -> bool:
    """May this QR guest order at this table now? CLEANING is where a table
    goes by itself once its orders are completed, which is also when a seated
    guest asks for dessert: a guest who already ordered here may go on. For
    anyone else it needs a member of staff first."""
    if not table.qr_active:
        return False
    if table.status is S.CLEANING:
        return db.session.scalar(sa.select(Order.id).where(Order.table_session_id == session_id).limit(1)) is not None
    return table.status in (S.AVAILABLE, S.OCCUPIED)


def list_tables() -> list[RestaurantTable]:
    return db.session.query(RestaurantTable).order_by(RestaurantTable.name).all()


def has_active_order(table_id: int) -> bool:
    return db.session.query(Order.id).filter(
        Order.table_id == table_id, Order.status.in_(ACTIVE_ORDER_STATUSES)
    ).first() is not None


def is_free_to_seat(table: RestaurantTable) -> bool:
    """A new dine-in party may sit here: the lifecycle allows the move to
    OCCUPIED and no unfinished order is still on the table (a table set back
    to AVAILABLE by hand while an order was open must not be seated twice).
    Authoritative only when ``table`` was read under a row lock -- see
    app/services/orders.py::_lock_table_for_seating."""
    return table.status in SEATABLE_STATUSES and not has_active_order(table.id)


def seatable_tables() -> list[RestaurantTable]:
    """Tables a new dine-in party could be seated at right now -- what the
    staff order-entry page offers. Display only; checkout re-checks."""
    busy = set(active_orders_by_table())
    return [t for t in list_tables() if t.status in SEATABLE_STATUSES and t.id not in busy]


def active_orders_by_table() -> dict[int, Order]:
    """Newest unfinished order per table, items eager-loaded, for the board."""
    orders = (
        db.session.query(Order)
        .options(selectinload(Order.items))
        .filter(Order.table_id.isnot(None), Order.status.in_(ACTIVE_ORDER_STATUSES))
        .order_by(Order.created_at, Order.id)
        .all()
    )
    return {order.table_id: order for order in orders}  # later rows overwrite: newest wins

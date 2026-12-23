"""Checkout, order history, and staff order management.

Checkout is the one place in the codebase that turns a session cart into a
persisted, money-bearing record. The cart (app/utils/cart.py) never held
anything but a menu item id and a quantity; every price used below is
re-read from ``MenuItem`` inside this module's own transaction. Nothing
supplied by a client -- a unit price, a line total, a subtotal, a total --
is ever accepted as authoritative here or anywhere upstream of it.

The staff-facing half (bottom of this module) never touches money at all:
a status change moves one column and must never recalculate a historical
price from the current menu -- the ``OrderItem`` snapshots written at
checkout are the only prices an order ever has.

The whole validate-then-create sequence runs as one transaction: either a
complete, correctly-priced ``Order`` + its ``OrderItem`` rows commit
together, or nothing is written at all (``checkout`` rolls back and raises
``CheckoutError`` on any failure -- see the try/except around the write
below). No flask.request or flask.session here; callers (app/routes/orders.py)
own the HTTP layer and the session cart.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

import sqlalchemy as sa
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import selectinload

from app.extensions import db
from app.utils.paging import MAX_PAGE_SIZE, PAGE_SIZE, Page, coerce_page, paged
from app.models.order import CancellationActor, Order, OrderItem, OrderSource, OrderStatus
from app.models.restaurant_table import RestaurantTable, TableStatus
from app.models.user import Role, User
from app.services.audit import commit_with
from app.services.cart import MAX_QUANTITY_PER_ITEM, MIN_QUANTITY, get_available_menu_item
from app.services.errors import ValidationError
from app.services.inventory import InventoryError, deduct_for_order, shortages
from app.services.pricing import current_settings, price
from app.services.tables import (
    ACTIVE_ORDER_STATUSES, end_finished_visits, is_free_to_seat, release_table_if_idle, takes_guest_orders)
from app.services.access import authorize, authorize_actor
from app.utils.clock import db_now
from app.utils.permissions import Permission

MAX_DISTINCT_LINES = 30


class CheckoutError(ValidationError):
    pass


@dataclass
class _Line:
    menu_item_id: int
    quantity: int


def _parse_cart(cart: dict[str, int]) -> list[_Line]:
    lines: list[_Line] = []
    for key, quantity in cart.items():
        try:
            menu_item_id = int(key)
            quantity = int(quantity)
        except (TypeError, ValueError):
            raise CheckoutError({"cart": ["Your cart contains an invalid item and cannot be checked out."]})
        lines.append(_Line(menu_item_id, quantity))
    return lines


def resolve_order_channel(raw_source, raw_table_id) -> tuple[OrderSource, int | None]:
    """Validate a client-supplied (source, table) pair.

    DINE_IN requires an existing table; every other source must not carry
    one. Both are re-checked by ``ck_orders_source_table`` in the database,
    so a bypass of this function still cannot store a mismatch. Whether the
    table is free to seat is decided later, under a row lock
    (``_lock_table_for_seating``).
    """
    try:
        source = OrderSource(raw_source or OrderSource.ONLINE.value)
    except ValueError:
        raise CheckoutError({"source": ["Unknown order type."]})

    table_id = None
    if raw_table_id not in (None, ""):
        try:
            table_id = int(raw_table_id)
        except (TypeError, ValueError):
            raise CheckoutError({"table_id": ["Unknown table."]})

    if source != OrderSource.DINE_IN:
        if table_id is not None:
            raise CheckoutError({"table_id": ["Only dine-in orders can be assigned a table."]})
        return source, None

    if table_id is None:
        raise CheckoutError({"table_id": ["Choose your table for a dine-in order."]})
    table = db.session.get(RestaurantTable, table_id)
    if table is None:
        raise CheckoutError({"table_id": ["Unknown table."]})
    return source, table.id


def _lock_table_for_seating(table_id: int) -> None:
    """Lock the table row (``SELECT ... FOR UPDATE``, re-read from the
    database) and refuse unless a new party may be seated there.

    This is the guard for two staff seating one table at once: the second
    waits on the lock until the first commits, then reads OCCUPIED and is
    refused. A locking read sees the latest committed status even under
    MySQL's REPEATABLE READ, so a page rendered while the table was free
    cannot overwrite a later state. On refusal the transaction is rolled
    back, releasing the lock."""
    table = db.session.execute(
        sa.select(RestaurantTable).where(RestaurantTable.id == table_id).with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one()
    if not is_free_to_seat(table):
        name = table.name
        db.session.rollback()
        raise CheckoutError({"table_id": [f"Table {name} is not free to seat right now. Choose another table."]})


def _lock_table_for_guest(table_id: int, session_id: int) -> None:
    """The QR counterpart of ``_lock_table_for_seating``: a guest orders at
    the table they are sitting at, so an OCCUPIED table is fine (their own
    party, or another guest ordering separately); a free one becomes
    OCCUPIED in ``checkout``. ``tables.takes_guest_orders`` is the rule."""
    table = db.session.execute(
        sa.select(RestaurantTable).where(RestaurantTable.id == table_id).with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one()
    if not takes_guest_orders(table, session_id):
        db.session.rollback()
        raise CheckoutError({"table_id": ["This table is not taking orders right now. Please ask our staff."]})


# What a customer may order through the customer checkout (M2). DINE_IN is
# excluded because it seats a party at a table and marks it OCCUPIED -- floor
# state that only staff manage. DELIVERY is out of the pilot (O10).
CUSTOMER_ORDER_SOURCES = frozenset({OrderSource.TAKEAWAY, OrderSource.ONLINE})


def checkout_as_customer(customer: User, cart: dict[str, int], source=None, table_id=None, *,
                         audit=None) -> Order:
    """The customer checkout: ``checkout`` restricted to what a customer may
    create. Rejects a non-CUSTOMER account, any table, and any source outside
    ``CUSTOMER_ORDER_SOURCES`` -- before anything is read or written, so a
    crafted POST cannot reach the table at all, whatever its status."""
    if customer.role != Role.CUSTOMER:
        raise CheckoutError({"account": ["Only customer accounts can place orders here."]})
    if table_id not in (None, ""):
        raise CheckoutError({"table_id": ["Tables are assigned by our staff when you are seated."]})
    try:
        source = OrderSource(source or OrderSource.ONLINE.value)
    except ValueError:
        raise CheckoutError({"source": ["Unknown order type."]})
    if source not in CUSTOMER_ORDER_SOURCES:
        raise CheckoutError({"source": ["Choose takeaway or online. For dine-in, our staff will take your order."]})
    return checkout(customer.id, cart, source, None, audit=audit)


# What staff may enter at the till (M3): a seated party or a collection
# order. ONLINE is the customer's own channel; DELIVERY is out of the pilot.
STAFF_ORDER_SOURCES = frozenset({OrderSource.DINE_IN, OrderSource.TAKEAWAY})


def place_staff_order(actor: User, cart: dict[str, int], source=None, table_id=None, *,
                      audit=None) -> Order:
    """Staff order entry: ``checkout`` for a STAFF/ADMIN actor, DINE_IN or
    TAKEAWAY only. The order is owned by the acting staff account (walk-in
    guests have no account). Prices, availability, stock, the table lock and
    the seating transition are all ``checkout``'s -- nothing is duplicated."""
    # AUTH-009: the service authorizes its actor itself (route bypass resistance).
    authorize(actor, Permission.ORDERS_MANAGE)
    try:
        source = OrderSource(source or "")
    except ValueError:
        raise CheckoutError({"source": ["Choose dine-in or takeaway."]})
    if source not in STAFF_ORDER_SOURCES:
        raise CheckoutError({"source": ["Choose dine-in or takeaway."]})
    return checkout(actor.id, cart, source, table_id, audit=audit)


def _authorize_order_owner(user_id: int) -> None:
    account = db.session.get(User, user_id)
    if account is None or not account.is_active:
        raise CheckoutError({"account": ["This account cannot place orders."]})
    if account.role != Role.CUSTOMER:
        authorize(account, Permission.ORDERS_MANAGE)


def checkout(
    user_id: int | None,
    cart: dict[str, int],
    source: OrderSource | str = OrderSource.ONLINE,
    table_id: int | None = None,
    *,
    audit=None,
    table_session=None,
    notes=None,
    client_token: str | None = None,
) -> Order:
    """Validate ``cart`` against the live menu and create an ``Order`` with
    its ``OrderItem`` rows in a single transaction.

    Steps (all server-side, none trusting the caller): parse the cart,
    reload each menu item from the database, verify it is still available,
    verify each quantity is in bounds, recompute every unit price and line
    total, sum the subtotal/total, then write the order. Any failure raises
    ``CheckoutError`` and leaves no partial order behind.

    Accepts any source, including DINE_IN with a table: this is the
    staff-side primitive. Customer-facing callers use
    ``checkout_as_customer``. ``audit(order)`` adds the ORDER_CREATED row in
    the same transaction as the order.

    QR ordering: ``table_session`` (with ``user_id=None``) places the order
    for a guest session at that session's own table; only
    ``app/services/table_qr.py`` passes it, after resolving the session from
    its secret. Everything else -- prices, stock, tax, audit -- is unchanged.
    """
    # AUTH-009 (O3.1 gap: the shared core checked no role). A customer orders
    # for itself; any other account must hold orders.manage. An unknown or
    # inactive account is refused before the cart is even read.
    if table_session is None:
        _authorize_order_owner(user_id)
    elif user_id is not None or table_id != table_session.table_id:
        raise CheckoutError({"table_id": ["A table order is placed for its own table only."]})
    if not cart:
        raise CheckoutError({"cart": ["Your cart is empty."]})

    lines = _parse_cart(cart)
    if len(lines) > MAX_DISTINCT_LINES:
        raise CheckoutError({"cart": ["Your cart has too many distinct items."]})

    problems: list[str] = []
    resolved: list[tuple[_Line, "MenuItem"]] = []  # noqa: F821
    for line in lines:
        if line.quantity < MIN_QUANTITY or line.quantity > MAX_QUANTITY_PER_ITEM:
            problems.append(f"Invalid quantity for item {line.menu_item_id}.")
            continue
        item = get_available_menu_item(line.menu_item_id)
        if item is None:
            problems.append(f"Item {line.menu_item_id} is no longer available.")
            continue
        resolved.append((line, item))

    if problems:
        raise CheckoutError({"cart": problems})

    short = shortages({line.menu_item_id: line.quantity for line, _ in resolved})
    if short:
        raise CheckoutError({"cart": [f"Sorry, we are out of {', '.join(short)} for this order right now."]})

    # Re-validated here, not only in the route: the channel rule is a
    # business rule, and callers other than the checkout route exist.
    source, table_id = resolve_order_channel(source, table_id)
    clean_notes = _clean_note(notes, limit=500, field="notes") if notes else None
    if table_session is not None:
        _lock_table_for_guest(table_id, table_session.id)
    elif table_id is not None:
        _lock_table_for_seating(table_id)  # held until the commit below
    # Read before the order is built: a query here would autoflush a
    # half-priced order row and trip ck_orders_total_formula.
    tax_rate = current_settings()[0]

    order = Order(
        user_id=user_id,
        status=OrderStatus.PENDING,
        source=source,
        table_id=table_id,
        table_session_id=None if table_session is None else table_session.id,
        client_token=client_token,
        notes=clean_notes,
        subtotal=Decimal("0.00"),
        total=Decimal("0.00"),
    )
    subtotal = Decimal("0.00")

    try:
        db.session.add(order)
        db.session.flush()  # assigns order.id for the OrderItem FK below

        for line, item in resolved:
            line_total = (item.price * line.quantity).quantize(Decimal("0.01"))
            subtotal += line_total
            db.session.add(
                OrderItem(
                    order_id=order.id,
                    menu_item_id=item.id,
                    item_name_snapshot=item.name,
                    unit_price_snapshot=item.price,
                    quantity=line.quantity,
                    line_total=line_total,
                )
            )

        # Tax at today's configured rate, snapshotted on the order (M12);
        # checkout never discounts -- only staff can, later, on an unpaid order.
        tax_amount, total = price(subtotal, Decimal("0.00"), tax_rate)
        order.subtotal, order.tax_rate, order.tax_amount, order.total = subtotal, tax_rate, tax_amount, total
        if table_id is not None:
            # The seating transition (AVAILABLE/RESERVED -> OCCUPIED), on the
            # row locked above. Freeing it again (CLEANING -> AVAILABLE) is a
            # staff action on the table board.
            table = db.session.get(RestaurantTable, table_id)
            if table.status is TableStatus.AVAILABLE:
                end_finished_visits(table_id)  # a new party: the last one's QR visits are over
            table.status = TableStatus.OCCUPIED
        commit_with(audit, order)
    except SQLAlchemyError:
        db.session.rollback()
        raise CheckoutError({"cart": ["Could not place your order. Please try again."]})

    return order


def list_orders_for_user(user_id: int) -> list[Order]:
    """Every order this customer has placed. **Unbounded**: for the small,
    internally-capped reads (the dashboard's recent-orders panel), never for
    a page that grows with history -- that is
    ``list_orders_for_user_page`` (POS-014/NFR-001)."""
    return db.session.query(Order).filter_by(user_id=user_id).order_by(Order.created_at.desc()).all()


def get_order_for_user(order_id: int, user_id: int) -> Order | None:
    """Ownership is enforced in the query itself, not checked after the
    fact -- the IDOR-safe way to answer "does this order belong to this
    user": a mismatched id and a non-existent id both return ``None``."""
    return db.session.query(Order).filter_by(id=order_id, user_id=user_id).first()


# --- staff order management -------------------------------------------------

# The kitchen workflow, as an explicit allow-list. Anything not named here
# is rejected -- including same-status "changes" and every backwards step
# (COMPLETED -> PREPARING, PENDING -> COMPLETED, ...). Both terminal states
# map to an empty set, so an order that is finished or cancelled can never
# move again.
ALLOWED_STATUS_TRANSITIONS: dict[OrderStatus, frozenset[OrderStatus]] = {
    OrderStatus.PENDING: frozenset({OrderStatus.CONFIRMED, OrderStatus.CANCELLED}),
    OrderStatus.CONFIRMED: frozenset({OrderStatus.PREPARING, OrderStatus.CANCELLED}),
    OrderStatus.PREPARING: frozenset({OrderStatus.READY, OrderStatus.CANCELLED}),
    # SERVED is the dine-in step; takeaway/delivery go READY -> COMPLETED.
    OrderStatus.READY: frozenset({OrderStatus.SERVED, OrderStatus.COMPLETED}),
    OrderStatus.SERVED: frozenset({OrderStatus.COMPLETED}),
    OrderStatus.COMPLETED: frozenset(),
    OrderStatus.CANCELLED: frozenset(),
}


class OrderStatusError(ValidationError):
    pass


def is_valid_transition(current: OrderStatus, new: OrderStatus) -> bool:
    return new in ALLOWED_STATUS_TRANSITIONS.get(current, frozenset())


def allowed_next_statuses(current: OrderStatus) -> list[OrderStatus]:
    """Drives the staff UI's status buttons. The template rendering these is
    a convenience only -- ``update_order_status`` re-checks the transition
    server-side regardless of what was rendered or posted."""
    return sorted(ALLOWED_STATUS_TRANSITIONS.get(current, frozenset()), key=lambda s: s.value)


def list_orders_for_staff() -> list[Order]:
    """Every order, newest first, with items eagerly loaded so the queue's
    per-order item count does not fire one query per row.

    **Unbounded, and no page uses it any more**: the staff queue is
    ``list_orders_for_staff_page`` (POS-014). Kept for tests and for callers
    that genuinely want the whole set on a small database."""
    return (
        db.session.query(Order)
        .options(selectinload(Order.items), selectinload(Order.customer), selectinload(Order.table),
                 selectinload(Order.payment))
        .order_by(Order.created_at.desc(), Order.id.desc())
        .all()
    )


def get_order_for_staff(order_id: int) -> Order | None:
    """Staff are authorized against *any* order (that is the job), so there
    is no ownership filter here -- unlike ``get_order_for_user``. The role
    check lives in the route decorator, never in a client-supplied value."""
    return db.session.get(Order, order_id)


# The cancellation *category* per global role. The exact account is always
# recorded too (``cancelled_by_id`` and the audit row), so mapping the DC1
# roles onto the existing categories loses nothing: an Owner cancels with
# organization-scoped authority (``admin``), a Branch Manager as branch staff
# (``staff``). Every role must be listed -- an unmapped one used to raise
# KeyError (HTTP 500); the test suite pins that the table covers ``Role``.
CANCELLATION_ACTOR_FOR_ROLE: dict[Role, CancellationActor] = {
    Role.CUSTOMER: CancellationActor.CUSTOMER,
    Role.STAFF: CancellationActor.STAFF,
    Role.MANAGER: CancellationActor.STAFF,
    Role.ADMIN: CancellationActor.ADMIN,
    Role.OWNER: CancellationActor.ADMIN,
}


def _actor_for(user: User) -> CancellationActor:
    return CANCELLATION_ACTOR_FOR_ROLE[user.role]


def _apply_transition(order: Order, from_statuses: frozenset[OrderStatus], new_status: OrderStatus,
                      *, actor: User | None, reason: str | None, owner_id: int | None = None,
                      audit=None) -> bool:
    """Move ``order`` to ``new_status`` **only if its current database row is
    still in ``from_statuses``**, in one conditional UPDATE.

    This is the concurrency guard. A read-then-write would let a customer's
    cancel and a cook's "start preparing" both pass their checks against the
    same stale PENDING read, and the later write would win. Here the status
    check happens inside the UPDATE itself, so the database (a row lock on
    InnoDB) serialises the two: exactly one matches, the other updates zero
    rows. Returns whether this caller won; ``order`` is refreshed either way.

    Cancelling also requires that no unrefunded payment exists -- checked in
    the same UPDATE, against the same order row ``record_ledger_payment``/
    ``refund_ledger_payment`` lock, so a paid order can never be cancelled
    while still holding the money. This checks ``orders.amount_settled``
    (the payment ledger's own running balance -- see app/services/
    payment_ledger.py) exclusively, not the legacy ``payments`` table:
    those two must never both be live sources for this guard at once (one
    would go stale the moment the other's writer runs), so this only holds
    once every payment/refund route writes through the ledger and
    ``amount_settled`` is always current -- see the M7.5.3 report.
    Finishing a dine-in order (completed/cancelled) releases its table to
    CLEANING in the same transaction when nothing else is active there.
    ``audit()`` runs only for the winner, inside that same transaction.
    """
    values: dict = {"status": new_status}
    if new_status == OrderStatus.PREPARING:
        values["preparing_at"] = sa.func.now()
    elif new_status == OrderStatus.READY:
        values["ready_at"] = sa.func.now()
    if new_status == OrderStatus.CANCELLED:
        values.update(
            cancelled_at=sa.func.now(),
            cancelled_by_id=actor.id if actor else None,
            cancellation_actor=_actor_for(actor) if actor else None,
            cancellation_reason=(reason or "").strip()[:255] or None,
        )
    stmt = (
        sa.update(Order)
        .where(Order.id == order.id, Order.status.in_(from_statuses))
        .values(**values)
        .execution_options(synchronize_session=False)
    )
    if owner_id is not None:
        stmt = stmt.where(Order.user_id == owner_id)
    if new_status == OrderStatus.CANCELLED:
        stmt = stmt.where(Order.amount_settled == 0)
    try:
        won = db.session.execute(stmt).rowcount == 1
        if won and order.table_id is not None and new_status in (OrderStatus.COMPLETED, OrderStatus.CANCELLED):
            release_table_if_idle(order.table_id)
        if won and new_status == OrderStatus.COMPLETED:
            # The sale's stock deduction commits with the completion or not at
            # all; idempotent (M13, app/services/inventory.py). M7.4: if stock
            # is insufficient, deduct_for_order raises InventoryError instead
            # of deducting anything, and the except clause below rolls back
            # this status change along with it -- completion and its stock
            # deduction succeed together or not at all.
            deduct_for_order(order.id, actor.id if actor else None)
        commit_with(audit if won else None)
    except InventoryError as exc:
        db.session.rollback()
        raise OrderStatusError({"status": next(iter(exc.errors.values()))})
    except SQLAlchemyError:
        db.session.rollback()
        raise OrderStatusError({"status": ["Could not update the order. Please try again."]})
    db.session.refresh(order)
    return won


def holds_payment(order: Order) -> bool:
    """True while ``order`` has settled, unrefunded money on the payment
    ledger (``orders.amount_settled`` -- see app/services/payment_ledger.py).
    Exclusively ledger-based: see the M7.5.3 cancellation-guard note on
    ``_apply_transition`` for why this cannot also check the legacy
    ``payments`` table once that table may be stale for ledger-paid orders.
    """
    return order.amount_settled > 0


def update_order_status(order: Order, new_status: OrderStatus, *, actor: User | None = None,
                        reason: str | None = None, audit=None) -> OrderStatus:
    """Move ``order`` to ``new_status`` if the workflow permits it.

    Returns the previous status (the caller needs it for the audit record).
    Raises ``OrderStatusError`` on any disallowed transition -- including one
    that *was* allowed from the status the caller loaded but no longer is,
    because someone else changed the order in between. Nothing about the
    order's money is recalculated here: a status change must never rewrite a
    stored price snapshot.
    """
    # AUTH-009: the service authorizes its actor itself (route bypass resistance).
    authorize_actor(actor, Permission.ORDERS_MANAGE)
    previous = order.status
    if not is_valid_transition(previous, new_status):
        raise OrderStatusError(
            {"status": [f"Cannot change an order from {previous.value} to {new_status.value}."]}
        )
    if not _apply_transition(order, frozenset({previous}), new_status, actor=actor, reason=reason, audit=audit):
        if new_status == OrderStatus.CANCELLED and holds_payment(order):
            raise OrderStatusError(
                {"status": [f"Order #{order.id} has been paid. Refund the payment in full before cancelling."]}
            )
        raise OrderStatusError(
            {"status": [f"Order #{order.id} was changed by someone else (now {order.status.value}). "
                        "Nothing was updated."]}
        )
    return previous


# --- customer self-service cancellation --------------------------------------

# The customer rule: cancellable only until the kitchen starts. Deliberately
# narrower than staff's (who may also cancel PREPARING); both are subsets of
# ALLOWED_STATUS_TRANSITIONS, so neither path can create a new transition.
CUSTOMER_CANCELLABLE_STATUSES = frozenset({OrderStatus.PENDING, OrderStatus.CONFIRMED})


def customer_can_cancel(order: Order) -> bool:
    return order.status in CUSTOMER_CANCELLABLE_STATUSES and not holds_payment(order)


def cancel_order_as_customer(order: Order, customer: User, reason: str | None = None, *,
                             audit=None) -> OrderStatus:
    """Cancel ``customer``'s own ``order``. Returns the previous status.

    Ownership is enforced twice: callers load the order with
    ``get_order_for_user`` (404 otherwise), and the UPDATE itself is scoped to
    ``user_id``. The status rule is enforced inside that same UPDATE, so a
    cook starting preparation a moment earlier wins and this raises.
    """
    previous = order.status
    if order.user_id != customer.id:
        raise OrderStatusError({"status": ["Order not found."]})
    if previous == OrderStatus.CANCELLED:
        raise OrderStatusError({"status": ["This order is already cancelled."]})
    if previous not in CUSTOMER_CANCELLABLE_STATUSES or not _apply_transition(
        order, CUSTOMER_CANCELLABLE_STATUSES, OrderStatus.CANCELLED,
        actor=customer, reason=reason, owner_id=customer.id, audit=audit,
    ):
        if holds_payment(order):
            raise OrderStatusError(
                {"status": ["This order has already been paid, so it cannot be cancelled online. "
                            "Please speak to our staff."]}
            )
        raise OrderStatusError(
            {"status": [f"This order is already {order.status.value} and can no longer be cancelled. "
                        "Please speak to our staff."]}
        )
    return previous


def coerce_status(raw: str) -> OrderStatus:
    """Parse a client-supplied status string against the enum's allow-list.
    A value outside the vocabulary never reaches the transition check."""
    try:
        return OrderStatus(raw)
    except ValueError:
        raise OrderStatusError({"status": ["Unknown order status."]})

# --- POS-006: notes, and POS-005: editing an open order --------------------------------
#
# **Which statuses may be edited** (the rule D-POS-03 left to this plan,
# derived from the invariants already in force rather than invented):
#
#   PENDING, CONFIRMED, PREPARING  -- editable. The kitchen may already be
#       cooking, so every edit stamps ``items_changed_at`` and the board
#       shows the ticket as changed (KITCHEN-005).
#   READY, SERVED                  -- not editable: the food is out.
#   COMPLETED, CANCELLED           -- not editable: terminal.
#
# **Money.** Editing re-prices the order from the *current* menu for the
# lines it touches, and recomputes the total with the order's own
# snapshotted tax rate -- never today's rate, which would silently re-tax a
# past order. An order that holds money (``amount_settled > 0``) or carries a
# discount is **refused**: pricing is locked once payment exists (the same
# rule ``apply_discount`` enforces), and re-pricing underneath a discount or
# a taken payment is exactly the sort of silent change the financial
# invariants forbid. Refund first, then edit -- the same order of operations
# cancellation already requires.
#
# **Stock.** Nothing is deducted here: deduction happens once, at completion
# (INV-004), from whatever lines the order has then. An edit that pushes the
# order past available stock is refused at completion, as it always was.

EDITABLE_STATUSES = frozenset({OrderStatus.PENDING, OrderStatus.CONFIRMED, OrderStatus.PREPARING})
MAX_ORDER_NOTE_LENGTH = 500
MAX_ITEM_NOTE_LENGTH = 255


class OrderEditError(ValidationError):
    pass


def _clean_note(raw, *, limit: int, field: str) -> str | None:
    """A trimmed note, or ``None`` for an empty one. Length-bounded here as
    well as by the column; the value is escaped at render time."""
    note = (raw or "").strip()
    if not note:
        return None
    if len(note) > limit:
        raise OrderEditError({field: [f"Keep the note under {limit} characters."]})
    return note


def can_edit_items(order: Order) -> bool:
    """Whether POS-005 editing is open for this order *by status and money*.
    Authorization is separate and belongs to the caller."""
    return (order.status in EDITABLE_STATUSES
            and order.amount_settled == 0
            and order.discount_amount == 0)


def _require_editable(order: Order) -> None:
    if order.status not in EDITABLE_STATUSES:
        raise OrderEditError({"items": [
            f"A {order.status.value} order cannot be edited."]})
    if order.amount_settled > 0:
        raise OrderEditError({"items": [
            "This order has been paid. Refund the payment before changing the items."]})
    if order.discount_amount > 0:
        raise OrderEditError({"items": [
            "This order is discounted. Remove the discount before changing the items."]})


def set_order_notes(order: Order, raw_notes, *, actor: User, audit=None) -> bool:
    """POS-006: set (or clear) the whole-order note. Returns False when it is
    already that. Allowed on any order that is not finished -- a note is not
    money and not a line, so it is not restricted the way editing is, but
    there is nothing to tell the kitchen about a finished order."""
    authorize(actor, Permission.ORDERS_MANAGE)
    note = _clean_note(raw_notes, limit=MAX_ORDER_NOTE_LENGTH, field="notes")
    if order.status in (OrderStatus.COMPLETED, OrderStatus.CANCELLED):
        raise OrderEditError({"notes": [f"A {order.status.value} order cannot be annotated."]})
    if order.notes == note:
        db.session.rollback()
        return False
    order.notes = note
    commit_with(audit, order)
    return True


def set_item_notes(item: OrderItem, raw_notes, *, actor: User, audit=None) -> bool:
    """POS-006: set (or clear) one line's note."""
    authorize(actor, Permission.ORDERS_MANAGE)
    note = _clean_note(raw_notes, limit=MAX_ITEM_NOTE_LENGTH, field="notes")
    order = db.session.get(Order, item.order_id)
    if order.status in (OrderStatus.COMPLETED, OrderStatus.CANCELLED):
        raise OrderEditError({"notes": [f"A {order.status.value} order cannot be annotated."]})
    if item.notes == note:
        db.session.rollback()
        return False
    item.notes = note
    commit_with(audit, order)
    return True


def _reprice(order: Order) -> None:
    """Recompute subtotal, tax and total from the order's current lines,
    using the order's **own** snapshotted tax rate. Never reads today's
    settings: a past order keeps the rate it was placed under (M12)."""
    subtotal = sum((line.line_total for line in order.items), Decimal("0.00"))
    tax_amount, total = price(subtotal, order.discount_amount, order.tax_rate)
    order.subtotal, order.tax_amount, order.total = subtotal, tax_amount, total


def add_order_item(order: Order, menu_item_id, raw_quantity, raw_notes=None, *, actor: User,
                   audit=None) -> OrderItem:
    """POS-005: add a line to an open order, priced from the current menu.

    The item must be on the public menu now -- the same ``get_available_menu_item``
    checkout uses -- so a sold-out or withdrawn dish cannot be added. Adding
    the same dish twice adds to that line's quantity rather than creating a
    duplicate line, which is what the till expects and what keeps the kitchen
    ticket readable."""
    authorize(actor, Permission.ORDERS_MANAGE)
    locked = db.session.execute(
        sa.select(Order).where(Order.id == order.id).with_for_update().execution_options(populate_existing=True)
    ).scalar_one()
    _require_editable(locked)

    try:
        menu_item_id = int(menu_item_id)
    except (TypeError, ValueError):
        raise OrderEditError({"menu_item_id": ["Choose an item."]})
    try:
        quantity = int(raw_quantity)
    except (TypeError, ValueError):
        raise OrderEditError({"quantity": ["Enter a whole number."]})
    if quantity < MIN_QUANTITY or quantity > MAX_QUANTITY_PER_ITEM:
        raise OrderEditError({"quantity": [
            f"Quantity must be between {MIN_QUANTITY} and {MAX_QUANTITY_PER_ITEM}."]})
    note = _clean_note(raw_notes, limit=MAX_ITEM_NOTE_LENGTH, field="notes")

    item = get_available_menu_item(menu_item_id)
    if item is None:
        raise OrderEditError({"menu_item_id": ["That item is not available."]})

    existing = next((line for line in locked.items if line.menu_item_id == item.id), None)
    if existing is not None:
        if existing.quantity + quantity > MAX_QUANTITY_PER_ITEM:
            raise OrderEditError({"quantity": [
                f"That line cannot exceed {MAX_QUANTITY_PER_ITEM}."]})
        existing.quantity += quantity
        existing.line_total = (existing.unit_price_snapshot * existing.quantity).quantize(Decimal("0.01"))
        if note:
            existing.notes = note
        line = existing
    else:
        if len(locked.items) >= MAX_DISTINCT_LINES:
            raise OrderEditError({"menu_item_id": [
                f"An order cannot hold more than {MAX_DISTINCT_LINES} different items."]})
        line = OrderItem(
            order_id=locked.id, menu_item_id=item.id, item_name_snapshot=item.name,
            unit_price_snapshot=item.price, quantity=quantity,
            line_total=(item.price * quantity).quantize(Decimal("0.01")), notes=note,
        )
        db.session.add(line)
        locked.items.append(line)

    locked.items_changed_at = db_now()
    _reprice(locked)
    commit_with(audit, line)
    return line


def remove_order_item(item: OrderItem, *, actor: User, audit=None) -> None:
    """POS-005: remove a line from an open order. The last line cannot be
    removed -- an order with no items is not an order; cancel it instead,
    which is an audited transition with its own rules."""
    authorize(actor, Permission.ORDERS_MANAGE)
    locked = db.session.execute(
        sa.select(Order).where(Order.id == item.order_id).with_for_update().execution_options(
            populate_existing=True)
    ).scalar_one()
    _require_editable(locked)
    if len(locked.items) <= 1:
        raise OrderEditError({"items": [
            "An order must keep at least one item. Cancel the order instead."]})

    removed = {"menu_item_id": item.menu_item_id, "name": item.item_name_snapshot,
               "quantity": item.quantity, "line_total": str(item.line_total)}
    locked.items.remove(item)
    db.session.delete(item)
    db.session.flush()
    locked.items_changed_at = db_now()
    _reprice(locked)
    commit_with(audit, removed)


def change_item_quantity(item: OrderItem, raw_quantity, *, actor: User, audit=None) -> OrderItem:
    """POS-005: set a line's quantity. Zero is not a quantity -- use
    ``remove_order_item``, so removal is always the explicit, audited act."""
    authorize(actor, Permission.ORDERS_MANAGE)
    locked = db.session.execute(
        sa.select(Order).where(Order.id == item.order_id).with_for_update().execution_options(
            populate_existing=True)
    ).scalar_one()
    _require_editable(locked)
    try:
        quantity = int(raw_quantity)
    except (TypeError, ValueError):
        raise OrderEditError({"quantity": ["Enter a whole number."]})
    if quantity < MIN_QUANTITY or quantity > MAX_QUANTITY_PER_ITEM:
        raise OrderEditError({"quantity": [
            f"Quantity must be between {MIN_QUANTITY} and {MAX_QUANTITY_PER_ITEM}."]})
    if quantity == item.quantity:
        db.session.rollback()
        return item
    item.quantity = quantity
    item.line_total = (item.unit_price_snapshot * quantity).quantize(Decimal("0.01"))
    locked.items_changed_at = db_now()
    _reprice(locked)
    commit_with(audit, item)
    return item


def get_order_item(order_id: int, item_id: int) -> OrderItem | None:
    """A line of *this* order, or None -- the ownership filter in the query,
    as everywhere else, so a line id from another order is a 404 and not a
    cross-order edit."""
    return db.session.execute(
        sa.select(OrderItem).where(OrderItem.id == item_id, OrderItem.order_id == order_id)
    ).scalar_one_or_none()

# --- POS-014 / NFR-001: bounded, paged order lists --------------------------------------
#
# Both list queries used to return **every** row -- every order ever placed
# for the staff queue, every order a customer ever made for their history --
# with eager loads attached. That is the unbounded per-page query NFR-001
# forbids a milestone from introducing and this one removes: each page now
# asks for one page plus one row, and the extra row is what tells the page
# there is another one (no second COUNT(*) query).

# Paging lives in app/utils/paging.py: the admin lists (ADMIN-017) need
# exactly this contract, and one implementation is better than two.
_paged = paged


# The queue's filters. ``active`` is the one staff need most -- everything
# still on the floor -- and is the default, so the page a cook opens shows
# work rather than history.
QUEUE_FILTERS = {
    "active": ACTIVE_ORDER_STATUSES,
    "unpaid": None,          # handled below: completed orders that still owe
    "all": None,
}


def list_orders_for_staff_page(page: int = 1, *, status: str | None = None, table_id: int | None = None,
                               query_text: str | None = None, page_size: int = PAGE_SIZE) -> Page:
    """POS-014: one page of the staff queue, newest first.

    ``status`` is one of ``QUEUE_FILTERS`` or a single ``OrderStatus``
    value; anything else is ignored rather than queried. ``query_text``
    matches an order number (``#12`` or ``12``) -- the way staff actually
    look one up at the till."""
    selected = (status or "active").strip()
    query = (
        db.session.query(Order)
        .options(selectinload(Order.items), selectinload(Order.customer), selectinload(Order.table),
                 selectinload(Order.payment))
    )
    filters: dict = {}
    if selected in QUEUE_FILTERS:
        if selected == "active":
            query = query.filter(Order.status.in_(ACTIVE_ORDER_STATUSES))
        elif selected == "unpaid":
            # FIN-005: completed orders that still owe money -- the list a
            # manager chases at the end of a shift.
            query = query.filter(Order.status == OrderStatus.COMPLETED, Order.amount_settled < Order.total)
        filters["status"] = selected
    else:
        try:
            filters["status"] = OrderStatus(selected).value
            query = query.filter(Order.status == OrderStatus(selected))
        except ValueError:
            filters["status"] = "active"
            query = query.filter(Order.status.in_(ACTIVE_ORDER_STATUSES))
    if table_id is not None:
        query = query.filter(Order.table_id == table_id)
        filters["table_id"] = table_id
    number = (query_text or "").strip().lstrip("#")
    if number:
        filters["q"] = (query_text or "").strip()
        if number.isdigit():
            query = query.filter(Order.id == int(number))
        else:
            query = query.filter(sa.false())     # not an order number: no match, not an error
    query = query.order_by(Order.created_at.desc(), Order.id.desc())
    return _paged(query, page, page_size, filters)


def list_orders_for_user_page(user_id: int, page: int = 1, *, page_size: int = PAGE_SIZE) -> Page:
    """CUST-012 / NFR-001: one page of a customer's own order history. The
    ownership filter stays in the query, as it always was."""
    query = (
        db.session.query(Order)
        .filter_by(user_id=user_id)
        .order_by(Order.created_at.desc(), Order.id.desc())
    )
    return _paged(query, page, page_size, {})

"""Customer orders.

Trust boundary: every price on an Order/OrderItem is computed server-side
from the current MenuItem row at checkout time (see app/services/orders.py)
and then frozen as a snapshot. A client-submitted price, subtotal, or total
is never accepted as authoritative anywhere in this module or its callers.
Money is ``Numeric`` end to end, never ``float`` -- same rule as
``MenuItem.price`` (app/models/menu_item.py).

``OrderStatus`` already carries the full restaurant lifecycle even though
this milestone only ever writes ``PENDING`` and exposes no status-change
route -- so Milestone 05's staff status-management feature is a new
endpoint on top of an already-correct column, not a schema change.
"""

from __future__ import annotations

import enum
from datetime import datetime
from decimal import Decimal

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.extensions import db
from app.models.enums import enum_column


class OrderStatus(str, enum.Enum):
    PENDING = "pending"
    CONFIRMED = "confirmed"
    PREPARING = "preparing"
    READY = "ready"
    SERVED = "served"  # dine-in: food at the table, bill not yet settled
    COMPLETED = "completed"
    CANCELLED = "cancelled"


class OrderSource(str, enum.Enum):
    """Where an order came from. Only DINE_IN carries a table -- enforced by
    ``ck_orders_source_table`` below as well as in the checkout service."""

    DINE_IN = "dine_in"
    TAKEAWAY = "takeaway"
    DELIVERY = "delivery"
    ONLINE = "online"


class CancellationActor(str, enum.Enum):
    """Who cancelled. Recorded from the acting account's server-side role,
    never from anything the client sent."""

    CUSTOMER = "customer"
    STAFF = "staff"
    ADMIN = "admin"


class DiscountType(str, enum.Enum):
    PERCENT = "percent"
    FIXED = "fixed"


class Order(db.Model):
    __tablename__ = "orders"
    __table_args__ = (
        sa.CheckConstraint("subtotal >= 0", name="ck_orders_subtotal_nonnegative"),
        sa.CheckConstraint("total >= 0", name="ck_orders_total_nonnegative"),
        # Backs "my orders, newest first" -- the only query GET /orders runs.
        sa.Index("ix_orders_user_created", "user_id", "created_at"),
        # Backs the date-range scans in app/services/sales.py.
        sa.Index("ix_orders_created_at", "created_at"),
        # A dine-in order always names its table; no other source ever does.
        sa.CheckConstraint(
            "(source = 'dine_in' AND table_id IS NOT NULL) OR (source <> 'dine_in' AND table_id IS NULL)",
            name="ck_orders_source_table",
        ),
        # M12 pricing: the stored figures must always add up, whoever writes them.
        # Half-cent tolerance, not "=": SQLite stores NUMERIC as binary float
        # (498.00 + 64.74 can miss by one ulp); MySQL DECIMAL is exact, and any
        # real pricing error is at least a cent, so the guard loses nothing.
        sa.CheckConstraint(
            "discount_amount >= 0 AND discount_amount <= subtotal", name="ck_orders_discount_within_subtotal"
        ),
        sa.CheckConstraint("tax_amount >= 0", name="ck_orders_tax_nonnegative"),
        sa.CheckConstraint(
            "ABS(total - (subtotal - discount_amount + tax_amount)) < 0.005", name="ck_orders_total_formula"
        ),
        # M7.5.1: the payment-ledger settlement projection (see
        # app/models/payment_ledger.py and app/services/payment_ledger.py).
        sa.CheckConstraint("amount_settled >= 0", name="ck_orders_amount_settled_nonnegative"),
        sa.CheckConstraint("amount_settled <= total", name="ck_orders_amount_settled_within_total"),
        # QR ordering: an order belongs to an account or to a guest table session.
        sa.CheckConstraint("user_id IS NOT NULL OR table_session_id IS NOT NULL", name="ck_orders_owner"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    # RESTRICT, not CASCADE/SET NULL: an order is a financial record and
    # must never be silently orphaned or deleted as a side effect of
    # something happening to the account. There is no user-delete route in
    # this codebase, so this is a documented invariant, not yet exercised.
    # NULL only for a QR guest order, which belongs to its table session
    # instead (ck_orders_owner).
    user_id: Mapped[int | None] = mapped_column(
        sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    # QR ordering: the guest session that placed it. RESTRICT: a financial
    # record keeps its origin; sessions expire but are never deleted.
    table_session_id: Mapped[int | None] = mapped_column(
        sa.ForeignKey("table_sessions.id", ondelete="RESTRICT"), nullable=True, index=True
    )
    # The one-time token of the QR order form: a resubmission (double tap,
    # retry after the Wi-Fi dropped) finds the order it already created.
    client_token: Mapped[str | None] = mapped_column(sa.String(64), unique=True, nullable=True)

    status: Mapped[OrderStatus] = mapped_column(
        enum_column(OrderStatus, 16, name="ck_orders_status"),
        nullable=False,
        server_default=OrderStatus.PENDING.value,
    )

    subtotal: Mapped[Decimal] = mapped_column(sa.Numeric(10, 2), nullable=False)
    # subtotal - discount_amount + tax_amount (M12; ck_orders_total_formula).
    # The amount a payment is taken for.
    total: Mapped[Decimal] = mapped_column(sa.Numeric(10, 2), nullable=False)

    # Pricing snapshot (M12). Written at checkout / when staff discount the
    # order and never recomputed from current settings, so a later change to
    # the tax rate or discount cap cannot alter a past order. Orders placed
    # before M12 carry zero discount and zero tax -- which is what they were
    # charged.
    discount_type: Mapped[DiscountType | None] = mapped_column(
        enum_column(DiscountType, 16, name="ck_orders_discount_type"), nullable=True
    )
    discount_value: Mapped[Decimal | None] = mapped_column(sa.Numeric(10, 2), nullable=True)  # % or amount
    discount_amount: Mapped[Decimal] = mapped_column(
        sa.Numeric(10, 2), nullable=False, server_default="0", default=Decimal("0.00")
    )
    discount_reason: Mapped[str | None] = mapped_column(sa.String(255), nullable=True)
    discounted_by_id: Mapped[int | None] = mapped_column(
        sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    tax_rate: Mapped[Decimal] = mapped_column(
        sa.Numeric(5, 2), nullable=False, server_default="0", default=Decimal("0.00")
    )  # percent charged on this order
    tax_amount: Mapped[Decimal] = mapped_column(
        sa.Numeric(10, 2), nullable=False, server_default="0", default=Decimal("0.00")
    )

    # POS-006: one free-text note for the whole order -- an allergy, "no
    # onions", a request from the table. Entered by staff at the till or by
    # the customer at checkout, bounded here and in the service, escaped at
    # render time like every other value. Shown on the staff order page and
    # on the kitchen board (KITCHEN-005).
    notes: Mapped[str | None] = mapped_column(sa.String(500), nullable=True)

    # POS-005: when the order's lines were last edited after it was placed.
    # NULL means never. The kitchen board uses it to mark a ticket that
    # changed while it may already have been cooking.
    items_changed_at: Mapped[datetime | None] = mapped_column(sa.DateTime, nullable=True)

    # Orders placed before sources existed were all web checkouts, hence the
    # ONLINE default (also what the migration backfills).
    source: Mapped[OrderSource] = mapped_column(
        enum_column(OrderSource, 16, name="ck_orders_source"),
        nullable=False,
        server_default=OrderSource.ONLINE.value,
    )
    # RESTRICT for the same reason as user_id: a table with order history can
    # be taken out of service but never deleted out from under its orders.
    table_id: Mapped[int | None] = mapped_column(
        sa.ForeignKey("restaurant_tables.id", ondelete="RESTRICT"), nullable=True, index=True
    )

    # Cancellation record. All four stay NULL unless status is CANCELLED
    # (and for orders cancelled before these columns existed).
    cancelled_at: Mapped[datetime | None] = mapped_column(sa.DateTime, nullable=True)

    # Kitchen timing (M14): stamped by the database clock inside the same
    # conditional UPDATE that moves the order to PREPARING / READY, so only
    # the transition that actually wins sets them. NULL for orders that never
    # reached that step (and for orders prepared before M14).
    preparing_at: Mapped[datetime | None] = mapped_column(sa.DateTime, nullable=True)
    ready_at: Mapped[datetime | None] = mapped_column(sa.DateTime, nullable=True)
    cancelled_by_id: Mapped[int | None] = mapped_column(
        sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
    )
    cancellation_actor: Mapped[CancellationActor | None] = mapped_column(
        enum_column(CancellationActor, 16, name="ck_orders_cancellation_actor"), nullable=True
    )
    cancellation_reason: Mapped[str | None] = mapped_column(sa.String(255), nullable=True)

    created_at: Mapped[datetime] = mapped_column(sa.DateTime, server_default=sa.func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        sa.DateTime, server_default=sa.func.now(), onupdate=sa.func.now(), nullable=False
    )

    # Net amount settled: payments, less refunds, plus corrections and
    # adjustments. **A projection, not a source** -- the authoritative
    # record is payment_ledger_entries, and
    # app/services/payment_ledger.py is the only writer of either. The
    # M7.5.1 migration backfilled this once from the legacy payments
    # table; every change since comes from the ledger service, which
    # maintains the two together under an order row lock.
    #
    # Every interface that shows what an order owes reads this column
    # (FIN-001/005/008), so nothing else may move it.
    # tests/test_cross_role_consistency.py re-derives it from the ledger
    # rows independently and asserts the two agree.
    #
    # (Corrected 2026-11-20, INT-005 DOC-09: this comment previously said
    # orders going through "the legacy app/services/payments.py" keep a
    # stale backfilled value. That service was retired in M7.5.4.7 and the
    # file no longer exists.)
    amount_settled: Mapped[Decimal] = mapped_column(
        sa.Numeric(10, 2), nullable=False, server_default="0", default=Decimal("0.00")
    )

    items: Mapped[list["OrderItem"]] = relationship(
        back_populates="order", cascade="all, delete-orphan", order_by="OrderItem.id"
    )
    # Read-only convenience for the staff queue, which shows *whose* order
    # each row is. Deliberately exposes the account, not a copy of any
    # personal detail -- the template renders username only.
    customer: Mapped["User | None"] = relationship(foreign_keys=[user_id])  # noqa: F821
    table: Mapped["RestaurantTable | None"] = relationship()  # noqa: F821
    payment: Mapped["Payment | None"] = relationship(back_populates="order", uselist=False)  # noqa: F821
    ledger_entries: Mapped[list["PaymentLedgerEntry"]] = relationship(  # noqa: F821
        back_populates="order", order_by="PaymentLedgerEntry.created_at"
    )

    def __repr__(self) -> str:  # pragma: no cover - debug aid only
        return f"<Order id={self.id} user_id={self.user_id} status={self.status.value} total={self.total}>"


class OrderItem(db.Model):
    __tablename__ = "order_items"
    __table_args__ = (
        sa.CheckConstraint("quantity > 0", name="ck_order_items_quantity_positive"),
        sa.CheckConstraint("unit_price_snapshot >= 0", name="ck_order_items_unit_price_nonnegative"),
        sa.CheckConstraint("line_total >= 0", name="ck_order_items_line_total_nonnegative"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)

    order_id: Mapped[int] = mapped_column(
        sa.ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # RESTRICT: menu items are never deleted in this codebase (only
    # deactivated via is_available), and a historical order line must never
    # be allowed to lose its reference even if that changes later.
    menu_item_id: Mapped[int] = mapped_column(
        sa.ForeignKey("menu_items.id", ondelete="RESTRICT"), nullable=False, index=True
    )

    # Frozen at checkout time (app/services/orders.py) -- a later menu item
    # rename or price change must never rewrite a historical order.
    item_name_snapshot: Mapped[str] = mapped_column(sa.String(120), nullable=False)
    unit_price_snapshot: Mapped[Decimal] = mapped_column(sa.Numeric(10, 2), nullable=False)

    quantity: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    line_total: Mapped[Decimal] = mapped_column(sa.Numeric(10, 2), nullable=False)

    # POS-006: a note for this line only ("extra spicy"), as opposed to
    # Order.notes which is about the whole order.
    notes: Mapped[str | None] = mapped_column(sa.String(255), nullable=True)

    order: Mapped[Order] = relationship(back_populates="items")
    menu_item: Mapped["MenuItem"] = relationship()  # noqa: F821

    def __repr__(self) -> str:  # pragma: no cover - debug aid only
        return f"<OrderItem id={self.id} order_id={self.order_id} qty={self.quantity}>"

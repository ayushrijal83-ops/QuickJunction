"""Sales reporting, derived from the transactional ``orders`` + payment
ledger rows.

There is no sales table: every figure is recomputed from ``Order`` and its
``payment_ledger_entries`` on each request, so a report can never disagree
with the records it describes. Money comes only from the order's own
``subtotal`` (the checkout-time snapshot, never current menu prices) and
the ledger (M7.5.3 -- this module no longer reads the legacy ``payments``
table, which stops receiving new rows once a route is cut over to the
ledger; a payment/refund recorded only there would otherwise be invisible
here).

Financial definitions (these are SALES/REVENUE, not profit -- TAVORA
records no costs, so profit cannot be computed):

- **Recognised sale** -- an order with status ``COMPLETED`` (served/handed
  over). Pending and in-progress orders are not sales yet; cancelled orders
  never are -- and cannot hold money, since a paid order must be refunded in
  full before it can be cancelled.
- **Gross sales** -- sum of ``subtotal`` over recognised sales.
- **Discounts** -- sum of the order's ``discount_amount`` snapshot (M12).
- **Tax** -- sum of the order's ``tax_amount`` snapshot (M12), at the rate
  each order was charged -- never recomputed from the current setting. Tax is
  collected on behalf of the tax authority, so it is not part of net sales.
- **Refunds** -- sum of the order's linked 'refund' ledger entries (gross,
  not netted against what was collected) over recognised sales.
- **Net sales** -- gross - discounts - refunds (excludes tax).
- **Paid orders** -- recognised sales with at least one 'payment' ledger entry.
- **Collected** -- sum of ``orders.amount_settled`` (payments minus refunds,
  maintained by app/services/payment_ledger.py) over recognised sales.
  ``Report.prepaid`` separately shows money already taken for orders that
  are not completed yet (e.g. takeaway paid at the counter).
- **Unpaid completed** -- recognised sales with no payment: money owed.
- **Average order value** -- net sales / recognised order count.

Dates are the order's ``created_at`` (when it was placed), compared against
the database's own clock, so "today" always means the same day the database
stamped on the order.
"""

from __future__ import annotations

import calendar
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import Decimal

import sqlalchemy as sa

from app.extensions import db
from app.models.order import Order, OrderItem, OrderSource, OrderStatus
from app.models.payment_ledger import LedgerEntryType, PaymentLedgerEntry
from app.models.restaurant_table import RestaurantTable
from app.services.errors import ValidationError
from app.services.tables import ACTIVE_ORDER_STATUSES
from app.utils.clock import db_today

ZERO = Decimal("0.00")
MAX_RANGE_DAYS = 366
PRESETS = ("today", "week", "month", "last_month", "custom")


class ReportRangeError(ValidationError):
    pass


@dataclass
class Totals:
    orders: int = 0  # recognised (completed) orders
    gross: Decimal = ZERO
    discounts: Decimal = ZERO
    tax: Decimal = ZERO
    refunds: Decimal = ZERO
    collected: Decimal = ZERO
    paid: int = 0  # recognised orders with a payment

    @property
    def net(self) -> Decimal:
        return self.gross - self.discounts - self.refunds

    @property
    def average(self) -> Decimal:
        return (self.net / self.orders).quantize(Decimal("0.01")) if self.orders else ZERO

    def add(self, row) -> None:
        self.orders += 1
        self.gross += row.subtotal
        self.discounts += row.discount_amount
        self.tax += row.tax_amount
        if row.paid_total is not None:
            self.paid += 1
            self.refunds += row.refunded_total or ZERO
            self.collected += row.amount_settled


@dataclass
class Report:
    start: date
    end: date  # inclusive
    label: str
    totals: Totals = field(default_factory=Totals)
    placed: int = 0
    cancelled: int = 0
    active: int = 0
    # FIN-005: completed orders that still owe money, and how much in total.
    # Before DC6 ``unpaid_completed`` counted only completed orders with *no*
    # payment at all; a partly paid completed order -- the stranded-balance
    # case the approved per-order design exists to prevent -- was invisible
    # here. It now counts every completed order whose balance is above zero,
    # and ``outstanding_completed`` is that balance summed, so a report can
    # never show a settled business while an obligation is outstanding.
    unpaid_completed: int = 0
    outstanding_completed: Decimal = ZERO
    # FIN-009: corrections and adjustments (FIN-004) summed over the range.
    # Reported separately from payments and refunds: they are neither money
    # received nor money returned, and folding them into either would
    # misstate both.
    corrections: Decimal = ZERO
    corrections_count: int = 0
    prepaid: Decimal = ZERO  # net payments on orders not completed yet
    daily: list[tuple[date, int, Totals]] = field(default_factory=list)
    by_source: list[tuple[OrderSource, Totals, Decimal]] = field(default_factory=list)
    by_table: list[tuple[RestaurantTable, Totals]] = field(default_factory=list)
    by_hour: list[tuple[int, Totals]] = field(default_factory=list)


def resolve_range(preset: str | None, start: str | None = None, end: str | None = None,
                  month: str | None = None) -> tuple[date, date, str]:
    """Turn query-string input into an inclusive (start, end, label).
    ``month=YYYY-MM`` (a monthly statement) takes precedence over presets."""
    today = db_today()
    if month:
        try:
            first = datetime.strptime(month, "%Y-%m").date()
        except ValueError:
            raise ReportRangeError({"month": ["Month must look like 2026-09."]})
        last = first.replace(day=calendar.monthrange(first.year, first.month)[1])
        return first, last, first.strftime("%B %Y")

    preset = preset or "month"
    if preset == "today":
        return today, today, "Today"
    if preset == "week":
        monday = today - timedelta(days=today.weekday())
        return monday, today, "This week"
    if preset == "month":
        return today.replace(day=1), today, today.strftime("%B %Y") + " (to date)"
    if preset == "last_month":
        last = today.replace(day=1) - timedelta(days=1)
        return last.replace(day=1), last, last.strftime("%B %Y")
    if preset == "custom":
        try:
            first, last = date.fromisoformat(start or ""), date.fromisoformat(end or "")
        except ValueError:
            raise ReportRangeError({"range": ["Choose a valid start and end date."]})
        if first > last:
            raise ReportRangeError({"range": ["The start date must be on or before the end date."]})
        if (last - first).days >= MAX_RANGE_DAYS:
            raise ReportRangeError({"range": [f"Choose a range of at most {MAX_RANGE_DAYS} days."]})
        return first, last, f"{first:%d %b %Y} – {last:%d %b %Y}"
    raise ReportRangeError({"range": ["Unknown date range."]})


def _rows(start: date, end: date):
    lo = datetime.combine(start, datetime.min.time())
    hi = datetime.combine(end + timedelta(days=1), datetime.min.time())
    # An order may have more than one 'payment' ledger entry (M7.5.3), so the
    # per-order figures are aggregates. All three come from **one grouped pass
    # over payment_ledger_entries**, outer-joined to the order.
    #
    # ``sum(case(...))`` with no ``else_`` is what preserves the "unpaid"
    # signal the callers depend on: a non-matching entry contributes NULL,
    # SUM ignores NULLs, and SUM over no matching rows is NULL -- so
    # ``paid_total`` is NULL (not 0) for an order with no payment entry,
    # exactly as the previous correlated subquery returned. The outer join
    # supplies NULL for an order with no ledger entries at all. Both
    # callers (``Totals.add`` and ``build_report``) branch on
    # ``paid_total is not None``, so that distinction is load-bearing: a 0
    # here would silently reclassify an unpaid order as paid and count it in
    # ``Totals.paid``.
    #
    # The subquery is restricted to the report's own date range through the
    # join to orders, so its cost scales with the range rather than with the
    # whole ledger.
    entry = PaymentLedgerEntry

    def summed(condition, value):
        return sa.func.sum(sa.case((condition, value), else_=sa.null()))

    ledger = (
        sa.select(
            entry.order_id.label("order_id"),
            summed(entry.entry_type == LedgerEntryType.PAYMENT, entry.amount).label("paid_total"),
            summed(entry.entry_type == LedgerEntryType.REFUND, -entry.amount).label("refunded_total"),
            # FIN-009: corrections and adjustments (FIN-004), signed, as their
            # own figure -- never folded into payments or refunds.
            summed(entry.entry_type.in_((LedgerEntryType.ADJUSTMENT, LedgerEntryType.CORRECTION)),
                   entry.amount).label("corrected_total"),
        )
        .join(Order, Order.id == entry.order_id)
        .where(Order.created_at >= lo, Order.created_at < hi)
        .group_by(entry.order_id)
        .subquery()
    )
    # Remaining aggregation is in Python over one column-only query.
    #
    # **Measured, 2026-11-20 (10,000 orders over a year, local SQLite,
    # scripts/capacity_probe.py; medians of five warm runs):** this query
    # takes ~153 ms over twelve months against ~254 ms for the three
    # correlated scalar subqueries it replaces -- about 1.7x, and it removes
    # roughly 30,000 subquery executions per report (three per order). The
    # saving should be larger on MySQL, where correlated subqueries are a
    # well-known optimiser weakness; that is worth re-timing during the MySQL
    # verification rather than assumed.
    #
    # **What this does not fix, stated honestly.** A twelve-month
    # ``build_report`` is ~250 ms warm (the ~778 ms first recorded included
    # cold query-compilation). Of that, this query is roughly a third; most of
    # the rest is row materialisation plus ``Totals.add``, which runs about
    # 35,000 times because every completed order is added to four buckets
    # (overall, day, source, hour) and sometimes a fifth (table). Pushing
    # those breakdowns into SQL would mean several more grouped queries over
    # the most financially sensitive data in the application, for a bounded
    # gain; it is deliberately not attempted here and is recorded as deferred
    # work with these figures.
    return db.session.execute(
        sa.select(Order.status, Order.created_at, Order.subtotal, Order.discount_amount, Order.tax_amount,
                  Order.source, Order.table_id, Order.amount_settled,
                  ledger.c.paid_total, ledger.c.refunded_total, ledger.c.corrected_total)
        .outerjoin(ledger, ledger.c.order_id == Order.id)
        .where(Order.created_at >= lo, Order.created_at < hi)
    ).all()


def totals_for(start: date, end: date) -> Totals:
    totals = Totals()
    for row in _rows(start, end):
        if row.status == OrderStatus.COMPLETED:
            totals.add(row)
    return totals


def build_report(start: date, end: date, label: str) -> Report:
    report = Report(start=start, end=end, label=label)
    daily: dict[date, Totals] = defaultdict(Totals)
    placed_per_day: dict[date, int] = defaultdict(int)
    sources: dict[OrderSource, Totals] = defaultdict(Totals)
    tables: dict[int, Totals] = defaultdict(Totals)
    hours: dict[int, Totals] = defaultdict(Totals)

    for row in _rows(start, end):
        report.placed += 1
        placed_per_day[row.created_at.date()] += 1
        if row.status == OrderStatus.CANCELLED:
            report.cancelled += 1
        elif row.status in ACTIVE_ORDER_STATUSES:
            report.active += 1
        if row.status != OrderStatus.COMPLETED:
            if row.paid_total is not None:
                report.prepaid += row.amount_settled
            continue
        if row.corrected_total is not None:
            report.corrections += row.corrected_total
            report.corrections_count += 1
        outstanding = (row.subtotal - row.discount_amount + row.tax_amount) - row.amount_settled
        if outstanding > 0:
            report.unpaid_completed += 1
            report.outstanding_completed += outstanding
        for bucket in (report.totals, daily[row.created_at.date()], sources[row.source], hours[row.created_at.hour]):
            bucket.add(row)
        if row.table_id is not None:
            tables[row.table_id].add(row)

    day = start
    while day <= end:
        report.daily.append((day, placed_per_day[day], daily[day]))
        day += timedelta(days=1)

    net = report.totals.net
    report.by_source = [
        (source, sources[source], (sources[source].net * 100 / net).quantize(Decimal("0.1")) if net else ZERO)
        for source in OrderSource
    ]
    report.by_table = [(table, tables[table.id]) for table in db.session.query(RestaurantTable).order_by(RestaurantTable.name)]
    report.by_hour = sorted(hours.items())
    return report

# --- ADMIN-013: operational reporting ---------------------------------------------------
#
# Sales answer "what did we take?"; these answer "how did service go?" --
# the three the existing data supports honestly, and no more:
#
#   preparation   -- how long the kitchen took, and how many were late
#   tables        -- turnover: covers and orders per table over the range
#   reservations  -- booked, honoured (completed), cancelled, no-shows
#
# Every figure comes from rows the application already writes (the kitchen
# timestamps KITCHEN-002 stamps, orders, reservations). Nothing is
# estimated, and a period with no data reports zero rather than a guess.

LATE_PREPARATION_MINUTES = 30


@dataclass
class PreparationStats:
    prepared: int
    average_minutes: Decimal | None
    slowest_minutes: Decimal | None
    late: int                       # took longer than LATE_PREPARATION_MINUTES


@dataclass
class TableTurnover:
    table_name: str
    orders: int
    covers: Decimal                 # money taken at that table, net of refunds
    average_order: Decimal


@dataclass
class ReservationStats:
    booked: int
    honoured: int
    cancelled: int
    no_show: int
    guests: int


@dataclass
class OperationsReport:
    start: date
    end: date
    label: str
    preparation: PreparationStats
    tables: list
    reservations: ReservationStats


def _minutes(delta) -> Decimal:
    return (Decimal(delta.total_seconds()) / Decimal("60")).quantize(Decimal("0.1"))


def build_operations_report(start: date, end: date, label: str) -> OperationsReport:
    from app.models.reservation import Reservation, ReservationStatus

    lo = datetime.combine(start, datetime.min.time())
    hi = datetime.combine(end + timedelta(days=1), datetime.min.time())

    # Preparation: orders the kitchen actually timed (KITCHEN-002 stamps
    # both ends; an order that never started cooking has no duration).
    timed = db.session.execute(
        sa.select(Order.preparing_at, Order.ready_at)
        .where(Order.ready_at >= lo, Order.ready_at < hi, Order.preparing_at.isnot(None))
    ).all()
    durations = [ready - started for started, ready in timed if ready >= started]
    preparation = PreparationStats(
        prepared=len(durations),
        average_minutes=_minutes(sum(durations, timedelta()) / len(durations)) if durations else None,
        slowest_minutes=_minutes(max(durations)) if durations else None,
        late=sum(1 for d in durations if d > timedelta(minutes=LATE_PREPARATION_MINUTES)),
    )

    # Turnover per table, over completed orders only -- an abandoned or
    # cancelled order did not turn the table.
    rows = db.session.execute(
        sa.select(RestaurantTable.name, sa.func.count(Order.id), sa.func.coalesce(sa.func.sum(Order.total), 0))
        .join(Order, Order.table_id == RestaurantTable.id)
        .where(Order.created_at >= lo, Order.created_at < hi, Order.status == OrderStatus.COMPLETED)
        .group_by(RestaurantTable.id, RestaurantTable.name)
        .order_by(sa.func.count(Order.id).desc(), RestaurantTable.name)
    ).all()
    tables = []
    for name, count, total in rows:
        total = Decimal(str(total or "0.00"))
        tables.append(TableTurnover(
            table_name=name, orders=count, covers=total,
            average_order=(total / count).quantize(Decimal("0.01")) if count else Decimal("0.00"),
        ))

    booked = db.session.execute(
        sa.select(Reservation.status, sa.func.count(), sa.func.coalesce(sa.func.sum(Reservation.guest_count), 0))
        .where(Reservation.reservation_date >= start, Reservation.reservation_date <= end)
        .group_by(Reservation.status)
    ).all()
    by_status = {status: (count, guests) for status, count, guests in booked}

    def count_of(*statuses) -> int:
        return sum(by_status.get(s, (0, 0))[0] for s in statuses)

    reservations = ReservationStats(
        booked=sum(count for count, _ in by_status.values()),
        honoured=count_of(ReservationStatus.COMPLETED),
        cancelled=count_of(ReservationStatus.CANCELLED),
        no_show=count_of(ReservationStatus.NO_SHOW),
        guests=sum(guests for _, guests in by_status.values()),
    )
    return OperationsReport(start=start, end=end, label=label, preparation=preparation,
                            tables=tables, reservations=reservations)

# --- menu performance: what actually sold ---------------------------------------------


@dataclass
class ItemSales:
    name: str
    quantity: int
    revenue: Decimal           # at the prices the orders were charged


def top_items(start: date, end: date, limit: int = 10) -> list[ItemSales]:
    """Best-selling dishes over a period, by quantity.

    Computed from the order lines' **snapshots**, so a dish whose price has
    since changed -- or which has been renamed or withdrawn from the menu --
    still reports what it actually earned. Completed orders only: an
    abandoned order sold nothing.
    """
    rows = db.session.execute(
        sa.select(OrderItem.item_name_snapshot,
                  sa.func.sum(OrderItem.quantity),
                  sa.func.coalesce(sa.func.sum(OrderItem.line_total), 0))
        .join(Order, Order.id == OrderItem.order_id)
        .where(Order.created_at >= datetime.combine(start, datetime.min.time()),
               Order.created_at < datetime.combine(end + timedelta(days=1), datetime.min.time()),
               Order.status == OrderStatus.COMPLETED)
        .group_by(OrderItem.item_name_snapshot)
        .order_by(sa.func.sum(OrderItem.quantity).desc(), OrderItem.item_name_snapshot)
        .limit(limit)
    ).all()
    return [ItemSales(name=name, quantity=int(quantity or 0),
                      revenue=Decimal(str(revenue or "0.00")))
            for name, quantity, revenue in rows]

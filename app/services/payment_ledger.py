"""Ledger-backed payment recording and refunds (M7.5.2, wired into the live
staff routes by M7.5.3).

``payment_ledger_entries`` is the source of truth for every payment/refund
``app/routes/staff_orders.py`` records now -- see
``app/models/payment_ledger.py``. ``record_order_payment``/
``refund_order_payment`` call ``record_ledger_payment``/
``refund_ledger_payment`` directly; ``PaymentForm`` carries a real amount
field and ``RefundForm.reason`` is mandatory, and the refund route takes
the target payment entry's id in its URL (``/orders/<id>/payments/<entry_id>/
refund``) rather than assuming one payment per order. The legacy
``app/services/payments.py`` writer (``record_payment``/``refund_payment``,
one row per order, always for the order's full total) was retired outright
in M7.5.4.7, once it was confirmed unreachable from any live route -- this
module is now the *only* supported payment-writing path. The legacy
``Payment``/``payments`` table itself is untouched and remains for
historical data and reconciliation (see ``app/models/payment.py`` and
``scripts/reconcile_payment_ledger.py``). See the M7.5.3 report for the
cutover's full scope, including the still-open reconciliation gap for
orders paid through the legacy route between the M7.5.1 migration and the
M7.5.3 cutover actually deploying (``app/templates/partials/_payment_badge.html``
and ``app/templates/staff/order_detail.html`` carry the UI-side
mitigation, and it is not yet safe to remove -- see M7.5.4's "Known
limitations").

Locking, same rule the retired ``app/services/payments.py`` also followed,
and ``app/services/orders.py`` still does: every operation here locks the
order row first (``SELECT ...
FOR UPDATE``) and holds it for the whole transaction, before it ever
touches a ``payment_ledger_entries`` row. That single lock is what makes
multiple payments/refunds against the same order safe without a second,
separate lock on the payment entry: every concurrent call against the same
order serializes behind it, so ``orders.amount_settled`` and a payment
entry's ``refunded_amount`` projection can both be moved with an ordinary
SQL-computed ``UPDATE ... SET x = x + :delta`` (never a Python-side
read-then-write) and still be race-free. The payment entry itself is only
ever touched by such a conditional ``UPDATE`` -- never its own
``SELECT ... FOR UPDATE`` -- so a payment lock is never acquired before the
order lock.

Audit (M7.5.2 correction): unlike every other service in this codebase
(``app/services/payments.py`` included), neither function here takes an
``audit`` callback. A caller-supplied callback can be omitted, swapped, or
made a no-op, which does not satisfy "payment/refund audit events are
unconditional" -- so each function writes its own fixed
``PAYMENT_RECORDED``/``PAYMENT_REFUNDED`` event directly, through
``record_event``, inside the same ``commit_with`` transaction as the
ledger write and the ``amount_settled``/``refunded_amount`` projection
update. There is nothing for a caller to bypass.

Cross-path note (resolved by M7.5.3's cutover and M7.5.4.7's retirement of
the legacy writer, with one residual historical gap): ``app/
services/orders.py``'s cancellation guard (``holds_payment`` /
``_apply_transition``) and ``app/services/pricing.py``'s discount guard
check ``orders.amount_settled`` exclusively, not the legacy ``payments``
table -- safe because nothing can write to ``payments`` for those guards
to miss, now that ``app/services/payments.py`` no longer exists. The one
remaining gap is historical: an order paid through the legacy route
*after* the M7.5.1 migration ran but *before* the M7.5.3 cutover actually
deployed has a ``payments`` row with no corresponding ledger entry, and
``amount_settled`` stuck at 0 for it. See the M7.5.3 report for the
required reconciliation procedure (``scripts/reconcile_payment_ledger.py``,
not yet executed against any real database) and
``_payment_badge.html``/``order_detail.html`` for the interim UI guard
against double-collecting such an order.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation

import sqlalchemy as sa
from sqlalchemy.exc import SQLAlchemyError

from app.extensions import db
from app.models.audit_log import AuditEvent
from app.models.order import Order, OrderStatus
from app.models.payment import PaymentMethod
from app.models.payment_ledger import LedgerEntryType, PaymentLedgerEntry
from app.models.user import User
from app.services.audit import commit_with, record_event
from app.services.errors import ValidationError
from app.services.access import authorize, authorize_actor
from app.utils.paging import Page, coerce_page, paged
from app.utils.permissions import Permission

_CENTS = Decimal("0.01")


class LedgerPaymentError(ValidationError):
    pass


def _fail(message: str):
    raise LedgerPaymentError({"payment": [message]})


def _parse_amount(raw_amount, *, what: str) -> Decimal:
    try:
        amount = Decimal(str(raw_amount).strip()).quantize(_CENTS)
    except (InvalidOperation, ValueError):
        _fail(f"Enter a valid {what} amount.")
    if not amount.is_finite() or amount <= 0:
        _fail(f"The {what} amount must be greater than zero.")
    return amount


def _lock_order(order_id: int) -> Order:
    return db.session.execute(
        sa.select(Order).where(Order.id == order_id).with_for_update().execution_options(populate_existing=True)
    ).scalar_one()


def get_payment_entry_for_order(order_id: int, entry_id: int) -> PaymentLedgerEntry | None:
    """The 'payment' entry a refund route targets, scoped to its order so
    an entry id from a different order -- or a non-payment entry, such as
    a refund's own id -- can never be looked up as a refund target by
    guessing it. (``refund_ledger_payment`` re-checks ``entry_type`` itself
    regardless; this filter makes the contract the name promises true one
    layer earlier.)"""
    return db.session.query(PaymentLedgerEntry).filter_by(
        id=entry_id, order_id=order_id, entry_type=LedgerEntryType.PAYMENT
    ).first()


def record_ledger_payment(order: Order, raw_amount, raw_method, actor: User) -> PaymentLedgerEntry:
    """Record one 'payment' ledger entry against ``order``.

    Unlike the retired ``app.services.payments.record_payment`` (exactly one payment,
    always the full total), this supports partial and multiple payments:
    ``raw_amount`` may be anything greater than zero and up to the order's
    current balance due (``total - amount_settled``).

    **A completed order may still be paid** (FIN-005, the approved per-order
    design): finishing preparation does not settle the bill, so a balance
    left at completion stays collectable here and stays visible in the
    reports until it is. Only a *cancelled* order refuses payment -- it owes
    nothing. The rule the service enforces either way is the same one: a
    payment never exceeds ``total - amount_settled``.

    Writes its own fixed ``PAYMENT_RECORDED`` audit event every time the
    payment is accepted, in the same transaction -- there is no caller
    callback to omit, replace, or bypass it with.
    """
    # AUTH-009 (O3.1 gap: any actor, even a customer, could record a payment).
    authorize(actor, Permission.PAYMENTS_RECORD)
    try:
        method = PaymentMethod(raw_method)
    except ValueError:
        _fail("Unknown payment method.")

    amount = _parse_amount(raw_amount, what="payment")

    locked = _lock_order(order.id)
    if locked.status == OrderStatus.CANCELLED:
        db.session.rollback()
        _fail("A cancelled order cannot be paid.")

    # The balance-due check happens here, computed in SQL against the row
    # this call already holds locked -- not against a value read earlier in
    # Python -- so it is correct even if ``order`` is a stale in-memory copy.
    update = (
        sa.update(Order)
        .where(Order.id == locked.id, Order.amount_settled + amount <= Order.total)
        .values(amount_settled=Order.amount_settled + amount)
        .execution_options(synchronize_session=False)
    )
    entry = None
    audit_fn = None
    try:
        won = db.session.execute(update).rowcount == 1
        if won:
            entry = PaymentLedgerEntry(
                order_id=locked.id, entry_type=LedgerEntryType.PAYMENT, amount=amount, method=method,
                refunded_amount=Decimal("0.00"), corrected_amount=Decimal("0.00"), recorded_by_id=actor.id,
            )
            db.session.add(entry)

            def audit_fn():
                return record_event(
                    AuditEvent.PAYMENT_RECORDED, success=True, user_id=actor.id,
                    metadata={"order_id": locked.id, "payment_ledger_entry_id": entry.id,
                              "method": method.value, "amount": str(amount)},
                )
        commit_with(audit_fn)
    except SQLAlchemyError:
        db.session.rollback()
        _fail("Could not record the payment. Please try again.")
    db.session.refresh(order)
    if not won:
        _fail(f"Payment exceeds the balance due ({order.total - order.amount_settled}).")
    return entry


def refund_ledger_payment(payment_entry: PaymentLedgerEntry, raw_amount, reason: str | None,
                           actor: User) -> PaymentLedgerEntry:
    """Refund ``raw_amount`` (<= what remains unrefunded) against
    ``payment_entry``, which must be a 'payment' ledger row. Returns the new
    'refund' entry. A non-empty ``reason`` is mandatory (stricter than the
    retired legacy ``refund_payment``'s optional one).

    Writes its own fixed ``PAYMENT_REFUNDED`` audit event every time the
    refund is accepted, in the same transaction -- there is no caller
    callback to omit, replace, or bypass it with.
    """
    # AUTH-009 (O3.1 gap: refunds were Owner/Admin-only at the route alone).
    authorize(actor, Permission.REFUNDS_CREATE)
    if payment_entry.entry_type != LedgerEntryType.PAYMENT:
        _fail("Only a payment entry can be refunded.")

    amount = _parse_amount(raw_amount, what="refund")
    reason = (reason or "").strip()[:255]
    if not reason:
        _fail("A refund reason is required.")

    locked = _lock_order(payment_entry.order_id)

    # Same shape as the retired app.services.payments.refund_payment's conditional
    # UPDATE: the comparison runs against the current database row, so a
    # caller holding a stale in-memory refunded_amount cannot over-refund.
    update_payment = (
        sa.update(PaymentLedgerEntry)
        .where(PaymentLedgerEntry.id == payment_entry.id, PaymentLedgerEntry.entry_type == LedgerEntryType.PAYMENT,
               PaymentLedgerEntry.refunded_amount + amount <= PaymentLedgerEntry.amount)
        .values(refunded_amount=PaymentLedgerEntry.refunded_amount + amount)
        .execution_options(synchronize_session=False)
    )
    refund_entry = None
    audit_fn = None
    try:
        won = db.session.execute(update_payment).rowcount == 1
        if won:
            refund_entry = PaymentLedgerEntry(
                order_id=locked.id, entry_type=LedgerEntryType.REFUND, amount=-amount,
                reversed_entry_id=payment_entry.id, reason=reason, recorded_by_id=actor.id,
            )
            db.session.add(refund_entry)
            db.session.execute(
                sa.update(Order)
                .where(Order.id == locked.id)
                .values(amount_settled=Order.amount_settled - amount)
                .execution_options(synchronize_session=False)
            )

            def audit_fn():
                return record_event(
                    AuditEvent.PAYMENT_REFUNDED, success=True, user_id=actor.id,
                    metadata={"order_id": locked.id, "payment_ledger_entry_id": refund_entry.id,
                              "reversed_entry_id": payment_entry.id, "amount": str(amount), "reason": reason},
                )
        commit_with(audit_fn)
    except SQLAlchemyError:
        db.session.rollback()
        _fail("Could not record the refund. Please try again.")
    db.session.refresh(payment_entry)
    db.session.refresh(locked)
    if not won:
        _fail(f"Refund exceeds what remains refundable ({payment_entry.amount - payment_entry.refunded_amount}).")
    return refund_entry

# --- FIN-004: corrections and adjustments ---------------------------------------------------
#
# Both are *new append-only entries*, never an edit of an existing row, and
# both need ``payments.record``-level authority plus a reason and an actor
# (the approved design: "mandatory actor and reason for new financial
# operations"; the historical backfilled refunds are the only exception, and
# they are history, not new work).
#
#   adjustment -- a standalone correction to the order's settled figure, tied
#                 to no particular payment (``reversed_entry_id`` NULL): a
#                 cash drawer counted short, a till keyed twice.
#   correction -- a correction *to a specific payment* (``reversed_entry_id``
#                 names it), carried on that payment's ``corrected_amount``
#                 projection: the amount was mis-keyed.
#
# Signed either way, and bounded exactly as payments and refunds are: the
# settled total never goes below zero and never above the order total, and a
# correction never pushes its payment's effective amount below what has been
# refunded against it (the ``effective_nonnegative`` CHECK, enforced here as
# a write-time conditional UPDATE so a stale in-memory copy cannot beat it).


def _parse_signed_amount(raw, *, what: str) -> Decimal:
    """A non-zero signed amount, two decimals -- _parse_amount's rule
    without the positive-only restriction: a correction or an adjustment may
    move the figure either way."""
    try:
        amount = Decimal(str(raw).strip()).quantize(_CENTS)
    except (InvalidOperation, ValueError):
        _fail(f"Enter a valid {what} amount.")
    if not amount.is_finite() or amount == 0:
        _fail(f"The {what} amount cannot be zero.")
    return amount


def _require_reason(reason: str | None, *, what: str) -> str:
    reason = (reason or "").strip()[:255]
    if not reason:
        _fail(f"A reason is required for every {what}.")
    return reason


def record_ledger_adjustment(order: Order, raw_amount, reason: str | None, actor: User) -> PaymentLedgerEntry:
    """Record a standalone 'adjustment' against ``order``: a signed change to
    what the order counts as settled, tied to no particular payment.

    Bounded by the order itself -- the settled total stays between zero and
    the order total -- so an adjustment can neither overpay an order nor make
    it owe more than its total. Audited as ``ledger_adjustment_recorded`` in
    the same transaction."""
    authorize(actor, Permission.PAYMENTS_RECORD)
    amount = _parse_signed_amount(raw_amount, what="adjustment")
    reason = _require_reason(reason, what="adjustment")

    locked = _lock_order(order.id)
    if locked.status == OrderStatus.CANCELLED:
        db.session.rollback()
        _fail("A cancelled order cannot be adjusted.")

    update = (
        sa.update(Order)
        .where(Order.id == locked.id,
               Order.amount_settled + amount >= 0,
               Order.amount_settled + amount <= Order.total)
        .values(amount_settled=Order.amount_settled + amount)
        .execution_options(synchronize_session=False)
    )
    entry = None
    audit_fn = None
    try:
        won = db.session.execute(update).rowcount == 1
        if won:
            entry = PaymentLedgerEntry(
                order_id=locked.id, entry_type=LedgerEntryType.ADJUSTMENT, amount=amount,
                reason=reason, recorded_by_id=actor.id,
            )
            db.session.add(entry)

            def audit_fn():
                return record_event(
                    AuditEvent.LEDGER_ADJUSTMENT_RECORDED, success=True, user_id=actor.id,
                    metadata={"order_id": locked.id, "payment_ledger_entry_id": entry.id,
                              "amount": str(amount), "reason": reason},
                )
        commit_with(audit_fn)
    except SQLAlchemyError:
        db.session.rollback()
        _fail("Could not record the adjustment. Please try again.")
    db.session.refresh(order)
    if not won:
        _fail(f"That adjustment would put the settled amount outside 0.00 - {order.total} "
              f"(it is {order.amount_settled} now).")
    return entry


def correct_ledger_payment(payment_entry: PaymentLedgerEntry, raw_amount, reason: str | None,
                           actor: User) -> PaymentLedgerEntry:
    """Record a 'correction' to ``payment_entry``: a signed change to what
    that payment is treated as having been.

    Bounded three ways, all against the current database rows: the payment's
    effective amount (``amount - refunded_amount + corrected_amount``) never
    goes below zero, so a correction can never fall behind what has already
    been refunded against that payment; and the order's settled total stays
    between zero and the order total. Audited as
    ``ledger_correction_recorded`` in the same transaction."""
    authorize(actor, Permission.PAYMENTS_RECORD)
    if payment_entry.entry_type != LedgerEntryType.PAYMENT:
        _fail("Only a payment entry can be corrected.")
    amount = _parse_signed_amount(raw_amount, what="correction")
    reason = _require_reason(reason, what="correction")

    locked = _lock_order(payment_entry.order_id)
    if locked.status == OrderStatus.CANCELLED:
        db.session.rollback()
        _fail("A cancelled order cannot be corrected.")

    update_payment = (
        sa.update(PaymentLedgerEntry)
        .where(PaymentLedgerEntry.id == payment_entry.id,
               PaymentLedgerEntry.entry_type == LedgerEntryType.PAYMENT,
               PaymentLedgerEntry.amount - PaymentLedgerEntry.refunded_amount
               + PaymentLedgerEntry.corrected_amount + amount >= 0)
        .values(corrected_amount=PaymentLedgerEntry.corrected_amount + amount)
        .execution_options(synchronize_session=False)
    )
    update_order = (
        sa.update(Order)
        .where(Order.id == locked.id,
               Order.amount_settled + amount >= 0,
               Order.amount_settled + amount <= Order.total)
        .values(amount_settled=Order.amount_settled + amount)
        .execution_options(synchronize_session=False)
    )
    entry = None
    audit_fn = None
    payment_won = order_won = False
    try:
        payment_won = db.session.execute(update_payment).rowcount == 1
        if payment_won:
            order_won = db.session.execute(update_order).rowcount == 1
        if payment_won and order_won:
            entry = PaymentLedgerEntry(
                order_id=locked.id, entry_type=LedgerEntryType.CORRECTION, amount=amount,
                reversed_entry_id=payment_entry.id, reason=reason, recorded_by_id=actor.id,
            )
            db.session.add(entry)

            def audit_fn():
                return record_event(
                    AuditEvent.LEDGER_CORRECTION_RECORDED, success=True, user_id=actor.id,
                    metadata={"order_id": locked.id, "payment_ledger_entry_id": entry.id,
                              "reversed_entry_id": payment_entry.id, "amount": str(amount),
                              "reason": reason},
                )
            commit_with(audit_fn)
        else:
            # Either bound refused: neither half may stand.
            db.session.rollback()
    except SQLAlchemyError:
        db.session.rollback()
        _fail("Could not record the correction. Please try again.")
    db.session.refresh(locked)
    if not payment_won:
        _fail("That correction would put the payment's effective amount below what has "
              "already been refunded against it.")
    if not order_won:
        _fail(f"That correction would put the settled amount outside 0.00 - {locked.total}.")
    return entry


# --- CUST-014: a customer's own payment history across their orders ---------


def payment_history_for_user(user_id: int, page: int = 1) -> Page:
    """One page of this customer's payment and refund entries, newest first.

    CUST-014 asks that a customer can see what they paid and what was
    refunded. The order page already shows that for **one** order; this is
    the same facts across their orders, which is the part that did not
    exist.

    Three deliberate limits:

    * **Ownership is in the query**, joined through the order, exactly as
      ``get_order_for_user`` does it -- so another account's entries cannot
      be reached by editing a URL, and there is no post-hoc filter to forget.
    * **Payments and refunds only.** Adjustments and corrections (FIN-004)
      are internal bookkeeping between staff and the ledger; showing a
      customer a signed "correction" line would invite a question no
      customer-facing page can answer. The amounts they settled and the
      money returned to them are what CUST-014 names.
    * **No customer-level total.** Aggregating a balance across orders is
      FIN-007 and depends on D-FIN-05, which is undecided; this page lists
      entries and leaves each order's balance on that order, where
      D-FIN-01 put it.
    """
    query = (
        db.session.query(PaymentLedgerEntry)
        .join(Order, Order.id == PaymentLedgerEntry.order_id)
        .filter(Order.user_id == user_id,
                PaymentLedgerEntry.entry_type.in_((LedgerEntryType.PAYMENT, LedgerEntryType.REFUND)))
        .order_by(PaymentLedgerEntry.created_at.desc(), PaymentLedgerEntry.id.desc())
    )
    return paged(query, coerce_page(page), filters={})

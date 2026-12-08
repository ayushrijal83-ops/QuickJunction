"""FIN-005, FIN-008 (the approved per-order, ledger-first design): a
completed order keeps its balance, that balance stays collectable and
visible to staff, customer, admin and the reports, and the four interfaces
agree on every figure.

The integrity requirement this pins: **a completed order never silently
loses an outstanding obligation.**
"""

from __future__ import annotations

from decimal import Decimal as D

import pytest
from flask import g

from app.extensions import db as _db
from app.models.order import OrderStatus
from app.models.user import Role
from app.services import sales
from app.services.payment_ledger import LedgerPaymentError, record_ledger_payment, refund_ledger_payment
from app.services.orders import update_order_status
from app.utils.clock import db_today
from tests.authz_baseline_world import build_world, sign_in
from tests.conftest import admin_actor

HTML = {"Accept": "text/html"}


@pytest.fixture
def w(db):
    return build_world()


def _as(client, user):
    sign_in(client, user)
    g.pop("current_user", None)


def _complete(order, actor):
    for status in (OrderStatus.CONFIRMED, OrderStatus.PREPARING, OrderStatus.READY, OrderStatus.COMPLETED):
        update_order_status(order, status, actor=actor)
    _db.session.refresh(order)
    return order


def _page(client, user, path):
    _as(client, user)
    response = client.get(path, headers=HTML)
    assert response.status_code == 200, path
    return response.get_data(as_text=True)


# --- the service: a completed order keeps a collectable balance ------------------------------


def test_a_balance_survives_completion_and_is_still_collectable(w):
    order, staff = w.order, w.accounts["staff"]
    record_ledger_payment(order, "5.00", "cash", staff)
    _complete(order, staff)

    assert order.status is OrderStatus.COMPLETED
    assert order.total - order.amount_settled > 0          # the obligation survived

    # ...and the remainder can still be taken.
    record_ledger_payment(order, order.total - order.amount_settled, "card", staff)
    _db.session.refresh(order)
    assert order.amount_settled == order.total             # exact-zero settlement


def test_a_completed_order_that_was_never_paid_can_still_be_paid(w):
    order = _complete(w.order, w.accounts["staff"])
    record_ledger_payment(order, order.total, "cash", w.accounts["staff"])
    _db.session.refresh(order)
    assert order.total - order.amount_settled == D("0.00")


def test_overpayment_is_still_refused_after_completion(w):
    order = _complete(w.order, w.accounts["staff"])
    with pytest.raises(LedgerPaymentError, match="validation failed"):
        record_ledger_payment(order, order.total + D("0.01"), "cash", w.accounts["staff"])
    _db.session.refresh(order)
    assert order.amount_settled == D("0.00")


def test_a_cancelled_order_still_refuses_payment(w):
    update_order_status(w.order, OrderStatus.CANCELLED, actor=w.accounts["staff"], reason="walked out")
    with pytest.raises(LedgerPaymentError):
        record_ledger_payment(w.order, "1.00", "cash", w.accounts["staff"])


def test_a_refund_after_completion_reopens_the_balance(w):
    """The ledger stays authoritative in both directions: refunding a settled
    completed order puts the balance back, where it stays visible."""
    order, staff = w.order, w.accounts["staff"]
    entry = record_ledger_payment(order, order.total, "cash", staff)
    _complete(order, staff)
    refund_ledger_payment(entry, "10.00", "spilled", admin_actor())
    _db.session.refresh(order)
    assert order.total - order.amount_settled == D("10.00")


# --- the report: the obligation is an amount, not just a count --------------------------------


def test_the_report_shows_the_outstanding_amount_on_completed_orders(w):
    staff = w.accounts["staff"]
    partly = w.order
    record_ledger_payment(partly, "5.00", "cash", staff)
    _complete(partly, staff)
    unpaid = _complete(w.order_b, staff)
    settled = w.paid_order                                  # already fully paid in the world
    _complete(settled, staff)

    today = db_today()
    report = sales.build_report(today, today, "today")

    expected = (partly.total - partly.amount_settled) + unpaid.total
    assert report.outstanding_completed == expected
    assert report.unpaid_completed == 2                     # both, not only the never-paid one
    assert report.totals.collected == partly.amount_settled + settled.amount_settled


def test_a_fully_settled_day_reports_nothing_outstanding(w):
    staff = w.accounts["staff"]
    order = w.order
    record_ledger_payment(order, order.total, "cash", staff)
    _complete(order, staff)
    today = db_today()

    report = sales.build_report(today, today, "today")

    assert report.unpaid_completed == 0 and report.outstanding_completed == D("0.00")


# --- FIN-008: every interface shows the same figure -------------------------------------------


def test_staff_customer_and_admin_agree_on_a_partly_paid_completed_order(w, client):
    staff, customer = w.accounts["staff"], w.accounts["customer"]
    order = w.order
    record_ledger_payment(order, "5.00", "cash", staff)
    _complete(order, staff)
    _db.session.refresh(order)
    balance = order.total - order.amount_settled
    assert balance > 0

    # Staff: the balance, and the collection form -- completion no longer
    # hides it (that was what stranded the obligation).
    staff_page = _page(client, staff, f"/staff/orders/{order.id}")
    assert "Balance due" in staff_page
    assert f'action="/staff/orders/{order.id}/payment"' in staff_page
    assert "still due" in staff_page

    # The customer: what is paid and what is left.
    customer_page = _page(client, customer, f"/orders/{order.id}")
    assert "Still to pay" in customer_page
    assert "Partially paid" in customer_page

    # The admin report: the same amount.
    today = db_today()
    assert sales.build_report(today, today, "today").outstanding_completed == balance


def test_a_completed_unpaid_order_is_labelled_balance_due_everywhere(w, client):
    order = _complete(w.order, w.accounts["staff"])

    assert "Balance due" in _page(client, w.accounts["staff"], f"/staff/orders/{order.id}")
    customer_page = _page(client, w.accounts["customer"], f"/orders/{order.id}")
    assert "Balance due" in customer_page
    assert "still to pay" in customer_page


def test_a_ledger_order_paid_then_fully_refunded_reads_fully_refunded(w, client):
    """The documented wording gap (DOC-13): it used to read "Unpaid"."""
    order, staff = w.order, w.accounts["staff"]
    entry = record_ledger_payment(order, order.total, "cash", staff)
    refund_ledger_payment(entry, order.total, "returned", admin_actor())
    _db.session.refresh(order)
    assert order.amount_settled == D("0.00")

    for user, path in ((staff, f"/staff/orders/{order.id}"), (w.accounts["customer"], f"/orders/{order.id}")):
        page = _page(client, user, path)
        assert "Fully refunded" in page
        assert "Unpaid" not in page


def test_the_customer_sees_refunds_as_well_as_payments(w, client):
    """CUST-014: refund entries used to be omitted from the customer page."""
    order, staff = w.order, w.accounts["staff"]
    entry = record_ledger_payment(order, order.total, "cash", staff)
    refund_ledger_payment(entry, "10.00", "staff note not for the customer", admin_actor())

    page = _page(client, w.accounts["customer"], f"/orders/{order.id}")

    assert "Refunded" in page
    assert "staff note not for the customer" not in page      # the reason stays internal


def test_an_unreconciled_legacy_payment_still_warns_not_balance_due(w, client):
    """The C1 guard outranks the new label: a completed order with a legacy
    payment and no ledger entry must never invite a second charge."""
    from tests.conftest import make_legacy_payment

    order = w.order_b
    make_legacy_payment(order, w.accounts["staff"])
    _complete(order, w.accounts["staff"])

    page = _page(client, w.accounts["staff"], f"/staff/orders/{order.id}")

    assert "Needs reconciliation" in page
    assert "Balance due" not in page
    assert f'action="/staff/orders/{order.id}/payment"' not in page

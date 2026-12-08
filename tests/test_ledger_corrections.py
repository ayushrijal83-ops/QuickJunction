"""FIN-004 / FIN-009: ledger adjustments and corrections.

The approved design, each clause pinned: a new append-only entry (never an
edit), a mandatory actor and reason, bounded by the original payment and by
the order, atomic with its audit row, and reported as its own figure --
never folded into payments or refunds.
"""

from __future__ import annotations

import json
from decimal import Decimal as D

import pytest
from flask import g

from app.extensions import db as _db
from app.models.audit_log import AuditEvent, AuditLog
from app.models.order import OrderStatus
from app.models.payment_ledger import LedgerEntryType, PaymentLedgerEntry
from app.services import sales
from app.services.orders import update_order_status
from app.services.payment_ledger import (
    LedgerPaymentError,
    correct_ledger_payment,
    record_ledger_adjustment,
    record_ledger_payment,
    refund_ledger_payment,
)
from app.utils.clock import db_today
from app.utils.permissions import PermissionDenied
from tests.authz_baseline_world import build_world, sign_in
from tests.conftest import admin_actor

HTML = {"Accept": "text/html"}


@pytest.fixture
def w(db):
    return build_world()


def _refused(text):
    class _Ctx:
        def __enter__(self):
            self._cm = pytest.raises(LedgerPaymentError)
            self.exc = self._cm.__enter__()
            return self

        def __exit__(self, *args):
            result = self._cm.__exit__(*args)
            assert text in json.dumps(self.exc.value.errors), self.exc.value.errors
            return result
    return _Ctx()


def _entries(order, kind):
    _db.session.refresh(order)
    return [e for e in order.ledger_entries if e.entry_type is kind]


def _audit(event):
    return [json.loads(r.metadata_json) for r in _db.session.query(AuditLog).filter_by(event_type=event)]


# --- adjustments ------------------------------------------------------------------------


def test_an_adjustment_is_a_new_entry_that_moves_the_settled_figure(w):
    order, staff = w.paid_order, w.accounts["staff"]
    before = order.amount_settled

    entry = record_ledger_adjustment(order, "-5.00", "drawer counted short", staff)

    assert entry.entry_type is LedgerEntryType.ADJUSTMENT
    assert entry.amount == D("-5.00") and entry.reversed_entry_id is None
    assert entry.method is None and entry.recorded_by_id == staff.id
    _db.session.refresh(order)
    assert order.amount_settled == before - D("5.00")
    (row,) = _audit(AuditEvent.LEDGER_ADJUSTMENT_RECORDED)
    assert row["amount"] == "-5.00" and row["reason"] == "drawer counted short"


def test_a_positive_adjustment_is_bounded_by_the_order_total(w):
    order, staff = w.paid_order, w.accounts["staff"]       # already fully settled
    with _refused("outside"):
        record_ledger_adjustment(order, "1.00", "too much", staff)
    _db.session.refresh(order)
    assert order.amount_settled == order.total
    assert _entries(order, LedgerEntryType.ADJUSTMENT) == []


def test_a_negative_adjustment_cannot_push_the_settled_figure_below_zero(w):
    order, staff = w.order, w.accounts["staff"]            # nothing settled
    with _refused("outside"):
        record_ledger_adjustment(order, "-1.00", "nope", staff)
    _db.session.refresh(order)
    assert order.amount_settled == D("0.00")


@pytest.mark.parametrize("bad, text", [("0", "cannot be zero"), ("0.00", "cannot be zero"),
                                       ("abc", "valid"), ("", "valid")])
def test_an_adjustment_amount_must_be_a_non_zero_number(w, bad, text):
    with _refused(text):
        record_ledger_adjustment(w.paid_order, bad, "why", w.accounts["staff"])


def test_an_adjustment_needs_a_reason(w):
    with _refused("reason"):
        record_ledger_adjustment(w.paid_order, "-1.00", "   ", w.accounts["staff"])


def test_a_cancelled_order_cannot_be_adjusted(w):
    update_order_status(w.order, OrderStatus.CANCELLED, actor=w.accounts["staff"], reason="walked out")
    with _refused("cancelled"):
        record_ledger_adjustment(w.order, "1.00", "why", w.accounts["staff"])


def test_an_adjustment_needs_the_permission(w):
    with pytest.raises(PermissionDenied):
        record_ledger_adjustment(w.paid_order, "-1.00", "why", w.accounts["customer"])


# --- corrections ------------------------------------------------------------------------


def test_a_correction_carries_on_its_payment_and_moves_the_order(w):
    order, staff = w.paid_order, w.accounts["staff"]
    payment = w.payment_entry
    before = order.amount_settled

    entry = correct_ledger_payment(payment, "-7.00", "mis-keyed", staff)

    assert entry.entry_type is LedgerEntryType.CORRECTION
    assert entry.reversed_entry_id == payment.id and entry.amount == D("-7.00")
    _db.session.refresh(payment)
    _db.session.refresh(order)
    assert payment.corrected_amount == D("-7.00")
    assert order.amount_settled == before - D("7.00")
    (row,) = _audit(AuditEvent.LEDGER_CORRECTION_RECORDED)
    assert row["reversed_entry_id"] == payment.id


def test_a_correction_cannot_fall_behind_what_was_refunded(w):
    """The ``effective_nonnegative`` rule, enforced at write time: a payment
    of 100 with 40 refunded cannot be corrected down by more than 60."""
    order, staff = w.order, w.accounts["staff"]
    payment = record_ledger_payment(order, "100.00", "cash", staff)
    refund_ledger_payment(payment, "40.00", "partial", admin_actor())

    with _refused("already been refunded"):
        correct_ledger_payment(payment, "-61.00", "too far", staff)
    _db.session.refresh(payment)
    assert payment.corrected_amount == D("0.00")

    entry = correct_ledger_payment(payment, "-60.00", "exactly to the bound", staff)
    assert entry.amount == D("-60.00")
    _db.session.refresh(payment)
    assert payment.amount - payment.refunded_amount + payment.corrected_amount == D("0.00")


def test_a_correction_is_also_bounded_by_the_order(w):
    order, staff = w.paid_order, w.accounts["staff"]       # settled == total
    with _refused("outside"):
        correct_ledger_payment(w.payment_entry, "1.00", "would overpay", staff)
    _db.session.refresh(w.payment_entry)
    _db.session.refresh(order)
    assert w.payment_entry.corrected_amount == D("0.00")
    assert order.amount_settled == order.total
    assert _entries(order, LedgerEntryType.CORRECTION) == []


def test_only_a_payment_entry_can_be_corrected(w):
    refund = refund_ledger_payment(w.payment_entry, "1.00", "x", admin_actor())
    with _refused("Only a payment entry"):
        correct_ledger_payment(refund, "-1.00", "why", w.accounts["staff"])


def test_a_correction_needs_a_reason_and_the_permission(w):
    with _refused("reason"):
        correct_ledger_payment(w.payment_entry, "-1.00", "", w.accounts["staff"])
    with pytest.raises(PermissionDenied):
        correct_ledger_payment(w.payment_entry, "-1.00", "why", w.accounts["customer"])


def test_corrections_are_append_only(w):
    """Two corrections accumulate on the projection; neither rewrites the
    other, and the payment's own ``amount`` never changes."""
    payment, staff = w.payment_entry, w.accounts["staff"]
    original = payment.amount
    correct_ledger_payment(payment, "-5.00", "first", staff)
    correct_ledger_payment(payment, "-3.00", "second", staff)
    _db.session.refresh(payment)
    assert payment.amount == original
    assert payment.corrected_amount == D("-8.00")
    assert len(_entries(w.paid_order, LedgerEntryType.CORRECTION)) == 2


def test_a_failed_audit_write_rolls_back_the_whole_correction(w, monkeypatch):
    import app.services.payment_ledger as module

    def boom(*args, **kwargs):
        raise RuntimeError("audit store down")

    payment, staff = w.payment_entry, w.accounts["staff"]
    settled_before = w.paid_order.amount_settled
    monkeypatch.setattr(module, "record_event", boom)
    with pytest.raises(RuntimeError):
        correct_ledger_payment(payment, "-5.00", "why", staff)
    _db.session.rollback()
    _db.session.refresh(payment)
    _db.session.refresh(w.paid_order)
    assert payment.corrected_amount == D("0.00")
    assert w.paid_order.amount_settled == settled_before
    assert _db.session.query(PaymentLedgerEntry).filter_by(entry_type=LedgerEntryType.CORRECTION).count() == 0


# --- FIN-009: the report, and the interfaces ---------------------------------------------


def test_the_report_shows_corrections_as_their_own_figure(w):
    staff = w.accounts["staff"]
    order = w.paid_order
    for status in (OrderStatus.CONFIRMED, OrderStatus.PREPARING, OrderStatus.READY, OrderStatus.COMPLETED):
        update_order_status(order, status, actor=staff)
    record_ledger_adjustment(order, "-5.00", "drawer short", staff)
    correct_ledger_payment(w.payment_entry, "-2.00", "mis-keyed", staff)

    today = db_today()
    report = sales.build_report(today, today, "today")

    assert report.corrections == D("-7.00") and report.corrections_count == 1
    # Not folded into either: gross and refunds are untouched by a correction.
    assert report.totals.refunds == D("0.00")
    assert report.outstanding_completed == D("7.00")      # the order now owes it


def test_the_staff_page_lists_corrections_and_offers_the_forms(w, client):
    staff = w.accounts["staff"]
    record_ledger_adjustment(w.paid_order, "-5.00", "drawer counted short", staff)
    sign_in(client, staff)
    g.pop("current_user", None)

    page = client.get(f"/staff/orders/{w.paid_order.id}", headers=HTML).get_data(as_text=True)

    assert "Adjustment" in page and "drawer counted short" in page
    assert f'action="/staff/orders/{w.paid_order.id}/adjustment"' in page
    assert f'/payments/{w.payment_entry.id}/correction"' in page


def test_the_routes_record_through_the_service(w, client):
    sign_in(client, w.accounts["staff"])
    g.pop("current_user", None)
    response = client.post(f"/staff/orders/{w.paid_order.id}/adjustment",
                           data={"amount": "-3.00", "reason": "till keyed twice"}, headers=HTML)
    assert response.status_code == 302
    assert [e.amount for e in _entries(w.paid_order, LedgerEntryType.ADJUSTMENT)] == [D("-3.00")]

    response = client.post(f"/staff/orders/{w.paid_order.id}/payments/{w.payment_entry.id}/correction",
                           data={"amount": "-2.00", "reason": "mis-keyed"}, headers=HTML)
    assert response.status_code == 302
    assert [e.amount for e in _entries(w.paid_order, LedgerEntryType.CORRECTION)] == [D("-2.00")]


def test_a_customer_cannot_reach_the_correction_routes(w, client):
    sign_in(client, w.accounts["customer"])
    g.pop("current_user", None)
    assert client.post(f"/staff/orders/{w.paid_order.id}/adjustment",
                       data={"amount": "-1.00", "reason": "x"}, headers=HTML).status_code == 403
    assert client.post(f"/staff/orders/{w.paid_order.id}/payments/{w.payment_entry.id}/correction",
                       data={"amount": "-1.00", "reason": "x"}, headers=HTML).status_code == 403
    assert _entries(w.paid_order, LedgerEntryType.ADJUSTMENT) == []

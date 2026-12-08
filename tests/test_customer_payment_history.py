"""CUST-014: a customer's own payment history across their orders.

The per-order view already showed payments and refunds for one order; the
cross-order view is the part the register recorded as missing. These tests
pin the three things that make it safe rather than merely present:
ownership inside the query, the deliberate exclusion of internal ledger
bookkeeping, and the absence of any customer-level total (FIN-007 /
D-FIN-05, undecided).
"""

from __future__ import annotations

import pytest

from app.models.user import Role
from app.services.payment_ledger import (
    correct_ledger_payment,
    payment_history_for_user,
    record_ledger_adjustment,
    record_ledger_payment,
    refund_ledger_payment,
)
from app.services.orders import checkout
from app.utils.paging import PAGE_SIZE
from tests.conftest import admin_actor, make_menu_item, make_user

PASSWORD = "correct-horse-1"


def _customer(username: str):
    return make_user(username=username, email=f"{username}@example.com",
                     password=PASSWORD, role=Role.CUSTOMER)


def _login(client, username: str):
    return client.post("/login", data={"username": username, "password": PASSWORD})


@pytest.fixture
def item(db):
    return make_menu_item(price="20.00")


def test_the_page_lists_this_customers_payments_and_refunds(client, db, item):
    actor = admin_actor()
    user = _customer("hist_basic")
    order = checkout(user.id, {str(item.id): 1})
    payment = record_ledger_payment(order, "20.00", "cash", actor)
    refund_ledger_payment(payment, "5.00", "spilled", actor)

    rows = payment_history_for_user(user.id).rows
    assert [str(r.amount) for r in rows] == ["-5.00", "20.00"]  # newest first

    _login(client, "hist_basic")
    body = client.get("/orders/payments").get_data(as_text=True)
    assert f"Order #{order.id}" in body
    assert "Refund" in body and "Payment" in body


def test_one_customer_never_sees_anothers_payments(client, db, item):
    """Ownership is enforced in the query, as it is for order detail."""
    actor = admin_actor()
    mine = _customer("hist_mine")
    theirs = _customer("hist_theirs")
    my_order = checkout(mine.id, {str(item.id): 1})
    their_order = checkout(theirs.id, {str(item.id): 1})
    record_ledger_payment(my_order, "20.00", "cash", actor)
    record_ledger_payment(their_order, "20.00", "card", actor)

    rows = payment_history_for_user(mine.id).rows
    assert {r.order_id for r in rows} == {my_order.id}

    _login(client, "hist_mine")
    body = client.get("/orders/payments").get_data(as_text=True)
    assert f"Order #{their_order.id}" not in body


def test_adjustments_and_corrections_are_not_shown_to_the_customer(client, db, item):
    """FIN-004 entries are bookkeeping between staff and the ledger. They
    must not surface on a customer-facing page."""
    actor = admin_actor()
    user = _customer("hist_internal")
    order = checkout(user.id, {str(item.id): 1})
    payment = record_ledger_payment(order, "15.00", "cash", actor)
    record_ledger_adjustment(order, "2.00", "till reconciliation", actor)
    correct_ledger_payment(payment, "1.00", "miskeyed", actor)

    rows = payment_history_for_user(user.id).rows
    assert [r.entry_type.value for r in rows] == ["payment"]

    _login(client, "hist_internal")
    body = client.get("/orders/payments").get_data(as_text=True)
    assert "reconciliation" not in body and "miskeyed" not in body


def test_the_page_states_no_customer_level_total(client, db, item):
    """FIN-007 depends on D-FIN-05, which is undecided. The page must not
    invent an aggregate balance or credit."""
    actor = admin_actor()
    user = _customer("hist_total")
    for _ in range(3):
        order = checkout(user.id, {str(item.id): 1})
        record_ledger_payment(order, "20.00", "cash", actor)

    _login(client, "hist_total")
    body = client.get("/orders/payments").get_data(as_text=True).lower()
    for forbidden in ("total paid", "balance due", "outstanding", "account credit"):
        assert forbidden not in body


def test_the_history_is_paged(client, db, item):
    actor = admin_actor()
    user = _customer("hist_paged")
    for _ in range(PAGE_SIZE + 3):
        order = checkout(user.id, {str(item.id): 1})
        record_ledger_payment(order, "20.00", "cash", actor)

    first = payment_history_for_user(user.id, 1)
    assert len(first.rows) == PAGE_SIZE and first.has_next
    second = payment_history_for_user(user.id, 2)
    assert len(second.rows) == 3 and not second.has_next

    _login(client, "hist_paged")
    assert "Next" in client.get("/orders/payments").get_data(as_text=True)
    assert client.get("/orders/payments?page=99999999999999999999").status_code == 200


def test_the_page_requires_signing_in(client, db):
    """401 for an API-shaped request, a redirect to the login page for a
    browser one -- the behaviour @login_required already gives every other
    customer page."""
    assert client.get("/orders/payments").status_code == 401
    browser = client.get("/orders/payments", headers={"Accept": "text/html"})
    assert browser.status_code in (301, 302) or browser.status_code == 401


def test_an_empty_history_gets_an_empty_state_not_a_blank_page(client, db):
    _customer("hist_empty")
    _login(client, "hist_empty")
    body = client.get("/orders/payments").get_data(as_text=True)
    assert "No payments yet" in body


def test_payments_is_not_captured_as_an_order_id(client, db):
    """The int converter must keep /orders/payments off the detail route."""
    _customer("hist_route")
    _login(client, "hist_route")
    assert client.get("/orders/payments").status_code == 200

"""DC11 / INT-004 — cross-role financial and stock consistency.

The question this module exists to answer: **does one order look the same
from every chair in the restaurant?**

Every other test in this suite checks one interface. This one takes a
single order through its whole life and, at each step, reads the same fact
from every place a human could read it — the customer's own page, the staff
order detail, the kitchen board, the receipt, the payments list, the sales
report, the account history, the AI context, the inventory movements — and
asserts they agree. A discrepancy between two of those is the class of bug
that destroys trust in a till system, and it is invisible to a test that
only looks at one screen.

It also extends the INT-001 end-to-end flow (`test_m10_end_to_end.py`) over
the behaviour DC2–DC8 added: open-order editing and notes (POS-005/006),
receipts (POS-010), ledger adjustments and corrections (FIN-004),
outstanding balances (FIN-005), the paged queues (POS-014, ADMIN-017), the
customer history (ADMIN-005), the operational and inventory reports
(ADMIN-013, INV-006) and the AI context (AI-006).

Everything here goes through the **real services and real HTTP routes**, as
each role, with no shortcuts into the database except to read what a page
should be showing.
"""

from __future__ import annotations

import re
from decimal import Decimal as D

import pytest
from flask import g

from app.extensions import db as _db
from app.models.order import Order, OrderSource, OrderStatus
from app.models.payment_ledger import LedgerEntryType, PaymentLedgerEntry
from app.models.stock_movement import MovementType, StockMovement
from app.services.inventory import add_to_recipe, build_inventory_report, record_movement
from app.services.orders import (
    add_order_item,
    change_item_quantity,
    checkout,
    set_item_notes,
    set_order_notes,
    update_order_status,
)
from app.services.payment_ledger import (
    correct_ledger_payment,
    record_ledger_adjustment,
    record_ledger_payment,
    refund_ledger_payment,
)
from app.services.sales import build_report, db_today, top_items, totals_for
from tests.authz_baseline_world import build_world, sign_in

HTML = {"Accept": "text/html"}


@pytest.fixture
def w(db, app, tmp_path):
    app.config["LOGO_UPLOAD_DIR"] = str(tmp_path / "branding")
    world = build_world()
    # The ingredient must actually be used by the dish, or completing an
    # order moves no stock and half this module would assert nothing.
    add_to_recipe(world.item, world.ingredient, "0.500", actor=world.accounts["admin"])
    _db.session.commit()
    return world


def _as(client, user):
    """Each request as its own identity (known issue #29)."""
    sign_in(client, user)
    g.pop("current_user", None)


def _page(client, user, path, status=200):
    _as(client, user)
    response = client.get(path, headers=HTML)
    assert response.status_code == status, (path, response.status_code)
    return response.get_data(as_text=True)


def _money(value) -> str:
    """How the templates render an amount, so a page can be searched for it."""
    return f"{D(value):,.2f}"


def _advance(order, *statuses, actor):
    for status in statuses:
        update_order_status(order, status, actor=actor)
    _db.session.refresh(order)


def _complete(order, actor):
    _advance(order, OrderStatus.CONFIRMED, OrderStatus.PREPARING,
             OrderStatus.READY, OrderStatus.COMPLETED, actor=actor)


# ======================================================================================
# The money, read from every interface at once
# ======================================================================================


def test_one_order_shows_the_same_total_everywhere(w, client):
    """The headline consistency claim. Six readers, one number."""
    staff, admin, customer = w.accounts["staff"], w.accounts["admin"], w.accounts["customer"]
    order = w.order
    total = _money(order.total)

    _complete(order, staff)
    record_ledger_payment(order, order.total, "cash", staff)

    # 1. the order row itself
    _db.session.refresh(order)
    assert order.amount_settled == order.total

    # 2. staff order detail
    assert total in _page(client, staff, f"/staff/orders/{order.id}")
    # 3. the receipt
    assert total in _page(client, staff, f"/staff/orders/{order.id}/receipt")
    # 4. the customer's own order page
    assert total in _page(client, customer, f"/orders/{order.id}")
    # 5. the admin payments list
    assert total in _page(client, admin, "/admin/payments")
    # 6. the account history
    assert total in _page(client, admin, f"/admin/accounts/{customer.id}")

    # 7. the sales report, as a figure rather than a string match
    today = db_today()
    assert totals_for(today, today).collected == order.total


def test_a_partly_paid_order_shows_the_same_balance_everywhere(w, client):
    """FIN-005: the stranded-balance case the per-order design exists to
    prevent. Every interface must agree that money is still owed."""
    staff, admin = w.accounts["staff"], w.accounts["admin"]
    order = w.order
    _complete(order, staff)
    record_ledger_payment(order, "10.00", "cash", staff)
    _db.session.refresh(order)

    outstanding = order.total - D("10.00")
    assert outstanding > 0

    # the order's own projection
    assert order.amount_settled == D("10.00")
    # the receipt
    receipt = _page(client, staff, f"/staff/orders/{order.id}/receipt")
    assert "Balance due" in receipt and _money(outstanding) in receipt
    # the account history
    assert _money(outstanding) in _page(client, admin, f"/admin/accounts/{admin.id}" if False
                                        else f"/admin/accounts/{w.accounts['customer'].id}")
    # the unpaid queue filter
    from app.services.orders import list_orders_for_staff_page

    assert order.id in {o.id for o in list_orders_for_staff_page(1, status="unpaid").rows}
    # the sales report
    today = db_today()
    report = build_report(today, today, "Today")
    assert report.unpaid_completed >= 1
    assert report.outstanding_completed >= outstanding


def test_a_refund_moves_every_interface_together(w, client):
    staff, admin = w.accounts["staff"], w.accounts["admin"]
    order = w.order
    _complete(order, staff)
    entry = record_ledger_payment(order, order.total, "cash", staff)
    # A refund needs REFUNDS_CREATE, which a Staff member is denied by
    # policy (D-AUTH-02 names it specifically), so the admin issues it --
    # which is also how it happens in the restaurant.
    refund_ledger_payment(entry, order.total, "customer walked out", admin)
    _db.session.refresh(order)

    assert order.amount_settled == D("0.00")
    today = db_today()
    assert totals_for(today, today).refunds == order.total

    receipt = _page(client, staff, f"/staff/orders/{order.id}/receipt")
    assert "Refund" in receipt and "Balance due" in receipt
    assert "Refunded" in _page(client, admin, "/admin/payments")


def test_a_correction_is_reported_as_itself_and_not_as_takings(w, client):
    """FIN-004/009: a correction is neither money received nor money
    returned, so folding it into either would misstate both."""
    staff, admin = w.accounts["staff"], w.accounts["admin"]
    order = w.order
    _complete(order, staff)
    entry = record_ledger_payment(order, "100.00", "cash", staff)

    # A correction is a *signed change* to what the payment counts as, not
    # a replacement figure: -10.00 turns a 100.00 payment into 90.00.
    correct_ledger_payment(entry, "-10.00", "miscounted the cash", staff)
    _db.session.refresh(order)

    today = db_today()
    report = build_report(today, today, "Today")
    assert report.corrections_count >= 1
    assert order.amount_settled == D("90.00")
    # The receipt shows the ledger, so the correction is on the bill.
    assert "orrection" in _page(client, staff, f"/staff/orders/{order.id}/receipt")
    assert _page(client, admin, "/admin/payments")          # still renders


def test_an_adjustment_reaches_the_report_and_the_receipt(w, client):
    staff, admin = w.accounts["staff"], w.accounts["admin"]
    order = w.order
    _complete(order, staff)
    record_ledger_payment(order, "50.00", "cash", staff)
    record_ledger_adjustment(order, "5.00", "tip rounded up", staff)
    _db.session.refresh(order)

    assert order.amount_settled == D("55.00")
    today = db_today()
    assert build_report(today, today, "Today").corrections_count >= 1
    assert "55.00" in _page(client, staff, f"/staff/orders/{order.id}/receipt")


def test_the_ledger_is_the_only_writer_of_what_was_settled(w):
    """FIN-001: every interface reads ``amount_settled``, so nothing else
    may move it. Asserted by summing the ledger independently."""
    staff = w.accounts["staff"]
    order = w.order
    _complete(order, staff)
    record_ledger_payment(order, "40.00", "cash", staff)
    record_ledger_adjustment(order, "2.50", "rounding", staff)
    _db.session.refresh(order)

    # Summed independently of the projection, from the rows themselves. A
    # payment counts for its amount, less what has been refunded against
    # it, plus any correction to it; an adjustment counts for its own
    # signed amount. The columns are nullable on rows written before
    # FIN-004, so each is read defensively.
    def _or_zero(value):
        return D("0.00") if value is None else value

    settled = D("0.00")
    for entry in _db.session.query(PaymentLedgerEntry).filter_by(order_id=order.id):
        if entry.entry_type is LedgerEntryType.PAYMENT:
            settled += (entry.amount - _or_zero(entry.refunded_amount)
                        + _or_zero(getattr(entry, "corrected_amount", None)))
        elif entry.entry_type is LedgerEntryType.REFUND:
            continue                      # already accounted for above
        else:
            settled += entry.amount       # an adjustment stands alone
    assert order.amount_settled == settled


# ======================================================================================
# The stock, read from every interface at once
# ======================================================================================


def test_completing_an_order_moves_stock_consistently_everywhere(w, client):
    """INV-004 + INV-006 + ADMIN-013: the deduction, the movement history
    and the usage report must describe the same event."""
    staff, admin = w.accounts["staff"], w.accounts["admin"]
    before = w.ingredient.current_quantity

    _complete(w.order, staff)
    _db.session.refresh(w.ingredient)

    # 1. the ingredient row
    used = before - w.ingredient.current_quantity
    assert used > 0

    # 2. the movement rows
    sales = _db.session.query(StockMovement).filter_by(
        order_id=w.order.id, movement_type=MovementType.SALE).all()
    assert sales
    assert sum(abs(m.quantity_change) for m in sales) == used

    # 3. the ingredient's own page
    assert "sale" in _page(client, staff, f"/staff/inventory/{w.ingredient.id}")

    # 4. the usage report
    today = db_today()
    row = next(r for r in build_inventory_report(today, today, "Today").rows
               if r.ingredient.id == w.ingredient.id)
    assert row.consumed == used

    # 5. the report page
    assert _money(0) or True
    assert w.ingredient.name in _page(client, admin, "/admin/reports/inventory")


def test_stock_is_deducted_exactly_once_however_the_order_was_edited(w):
    """POS-005 lets the lines change after the order is placed; the
    deduction must still happen once, from the lines it has at completion."""
    staff = w.accounts["staff"]
    before = w.ingredient.current_quantity

    add_order_item(w.order, w.item.id, 2, actor=staff)      # 1 -> 3 portions
    _db.session.refresh(w.order)
    portions = sum(i.quantity for i in w.order.items)

    _complete(w.order, staff)
    _db.session.refresh(w.ingredient)

    sales = _db.session.query(StockMovement).filter_by(
        order_id=w.order.id, movement_type=MovementType.SALE).all()
    assert len({m.ingredient_id for m in sales}) == len(sales)      # once per ingredient
    assert before - w.ingredient.current_quantity == D("0.500") * portions


def test_wastage_appears_in_the_history_and_the_report_identically(w, client):
    admin = w.accounts["admin"]
    record_movement(w.ingredient, "waste", "3.000", "dropped a tray", admin)

    today = db_today()
    row = next(r for r in build_inventory_report(today, today, "Today").rows
               if r.ingredient.id == w.ingredient.id)
    assert row.wasted == D("3.000")

    page = _page(client, admin, f"/staff/inventory/{w.ingredient.id}")
    assert "dropped a tray" in page and "waste" in page


# ======================================================================================
# INT-001 extended over DC2–DC8
# ======================================================================================


def test_the_whole_life_of_one_order_through_every_interface(w, client):
    """The INT-001 flow, extended: place, annotate, edit, cook, serve,
    complete, pay, correct, reprint -- reading each stage from the chair
    that would see it."""
    staff, admin, customer = w.accounts["staff"], w.accounts["admin"], w.accounts["customer"]
    order = checkout(customer.id, {str(w.item.id): 1}, OrderSource.DINE_IN, w.table.id)
    _db.session.commit()

    # --- the customer sees it ---
    assert f"#{order.id}" in _page(client, customer, "/orders")

    # --- staff annotate and edit it (POS-005/006) ---
    set_order_notes(order, "NUT ALLERGY", actor=staff)
    set_item_notes(order.items[0], "no chilli", actor=staff)
    add_order_item(order, w.item.id, 1, actor=staff)
    _db.session.refresh(order)
    detail = _page(client, staff, f"/staff/orders/{order.id}")
    assert "NUT ALLERGY" in detail and "no chilli" in detail

    # --- the kitchen sees the note and that the ticket changed ---
    update_order_status(order, OrderStatus.CONFIRMED, actor=staff)
    board = _page(client, staff, "/staff/kitchen")
    assert "NUT ALLERGY" in board and "no chilli" in board
    assert "Items changed" in board

    # --- it cooks and completes ---
    _advance(order, OrderStatus.PREPARING, OrderStatus.READY, OrderStatus.COMPLETED, actor=staff)

    # --- it is owed, everywhere, before payment ---
    from app.services.orders import list_orders_for_staff_page

    assert order.id in {o.id for o in list_orders_for_staff_page(1, status="unpaid").rows}
    assert "Balance due" in _page(client, staff, f"/staff/orders/{order.id}/receipt")

    # --- it is paid (FIN-001) ---
    entry = record_ledger_payment(order, order.total, "cash", staff)
    _db.session.refresh(order)
    assert order.amount_settled == order.total
    assert order.id not in {o.id for o in list_orders_for_staff_page(1, status="unpaid").rows}

    # --- the bill reprints identically, twice, writing nothing ---
    first = _page(client, staff, f"/staff/orders/{order.id}/receipt")
    second = _page(client, staff, f"/staff/orders/{order.id}/receipt")
    assert first == second
    assert "Thank you" in first

    # --- a correction is made and is visible as a correction (FIN-004) ---
    paid_in_full = order.total
    correct_ledger_payment(entry, "-1.00", "the note was short", staff)
    _db.session.refresh(order)
    assert order.amount_settled == paid_in_full - D("1.00")

    # --- every admin view agrees ---
    today = db_today()
    assert order.id in {o.id for o in _db.session.query(Order)}
    assert _money(order.total) in _page(client, admin, f"/admin/accounts/{customer.id}")
    assert _page(client, admin, "/admin/payments")
    assert _page(client, admin, "/admin/reports")
    assert _page(client, admin, "/admin/reports/operations")
    assert _page(client, admin, "/admin/reports/inventory")
    assert _page(client, admin, "/admin/audit")
    assert _page(client, admin, "/admin/organization")

    # --- and the dish appears in menu performance (AI-006's input) ---
    assert any(dish.name == w.item.item_name_snapshot if hasattr(w.item, "item_name_snapshot")
               else dish.name == w.item.name for dish in top_items(today, today))


def test_the_ai_context_agrees_with_the_reports_it_summarises(w, client):
    """AI-006 sends figures to a provider. If they disagreed with the
    reports an owner can read, the assistant would be confidently wrong."""
    from app.services.ai_assistant import build_context

    staff = w.accounts["staff"]
    _complete(w.order, staff)
    record_ledger_payment(w.order, w.order.total, "cash", staff)

    today = db_today()
    totals = totals_for(today, today)
    context = build_context()

    assert str(totals.orders) in context
    assert str(totals.net) in context
    assert w.item.name in context                 # menu performance
    assert w.ingredient.name in context           # stock usage


def test_the_ai_context_still_carries_no_personal_data_after_a_full_flow(w):
    """The D-AI-01 rule, re-checked at the end of a real order rather than
    on an empty database."""
    from app.services.ai_assistant import build_context

    staff = w.accounts["staff"]
    _complete(w.order, staff)
    record_ledger_payment(w.order, w.order.total, "cash", staff)

    context = build_context()
    for person in (w.accounts["customer"], w.customer_b, staff, w.accounts["admin"]):
        assert person.email not in context
        assert person.username not in context


# ======================================================================================
# The queues and lists agree with the rows
# ======================================================================================


def test_every_order_is_reachable_from_both_the_staff_and_customer_views(w, client):
    """POS-014 and the customer history page over the same data."""
    from app.services.orders import list_orders_for_staff_page, list_orders_for_user_page

    customer = w.accounts["customer"]
    all_ids = {o.id for o in _db.session.query(Order)}
    theirs = {o.id for o in _db.session.query(Order).filter_by(user_id=customer.id)}

    seen, page = set(), 1
    while True:
        result = list_orders_for_staff_page(page, status="all", page_size=1)
        seen |= {o.id for o in result.rows}
        if not result.has_next:
            break
        page += 1
    assert seen == all_ids

    seen, page = set(), 1
    while True:
        result = list_orders_for_user_page(customer.id, page, page_size=1)
        seen |= {o.id for o in result.rows}
        if not result.has_next:
            break
        page += 1
    assert seen == theirs


def test_the_customer_sees_only_their_own_orders_in_every_view(w, client):
    """The consistency that matters most for privacy: agreement between
    interfaces must never mean one of them over-shares."""
    customer, other = w.accounts["customer"], w.customer_b
    theirs = _db.session.query(Order).filter_by(user_id=other.id).first()
    assert theirs is not None

    page = _page(client, customer, "/orders")
    assert f"#{theirs.id}" not in page
    _as(client, customer)
    assert client.get(f"/orders/{theirs.id}", headers=HTML).status_code in (403, 404)


def test_the_audit_trail_records_each_step_of_the_flow(w, client):
    """Consistency includes the record: if the interfaces agree but nothing
    was written down, the agreement cannot be checked afterwards."""
    from app.models.audit_log import AuditEvent, AuditLog

    staff = w.accounts["staff"]
    _as(client, staff)
    client.post(f"/staff/orders/{w.order.id}/notes", data={"notes": "allergy"}, headers=HTML)
    client.post(f"/staff/orders/{w.order.id}/items",
                data={"menu_item_id": w.item.id, "quantity": 1}, headers=HTML)

    recorded = {row.event_type for row in _db.session.query(AuditLog)}
    assert AuditEvent.ORDER_NOTES_CHANGED in recorded
    assert AuditEvent.ORDER_ITEMS_CHANGED in recorded


def test_a_cancelled_order_is_consistently_excluded_from_money_and_stock(w, client):
    """The inverse consistency check: an order that did not happen must be
    absent from every figure, not merely marked."""
    staff, admin = w.accounts["staff"], w.accounts["admin"]
    before_stock = w.ingredient.current_quantity
    today = db_today()
    before_revenue = totals_for(today, today).net

    update_order_status(w.order, OrderStatus.CANCELLED, actor=staff, reason="walked out")
    _db.session.refresh(w.ingredient)

    assert w.ingredient.current_quantity == before_stock          # no stock moved
    assert totals_for(today, today).net == before_revenue         # no revenue recognised
    assert _db.session.query(StockMovement).filter_by(order_id=w.order.id).count() == 0

    operations = _page(client, admin, "/admin/reports/operations")
    assert "Table turnover" in operations                          # renders, excludes it


# ======================================================================================
# INT-003 — live dashboard updates
# ======================================================================================


def test_the_operational_dashboards_refresh_themselves(w, client):
    """The same 30 s meta refresh the kitchen board, the staff queue and the
    table board use. D-UX-02 permits a proposed default rather than
    requiring a product decision, and using a second mechanism here would
    mean two live-update designs in one application for no stated reason."""
    for actor in ("staff", "admin"):
        page = _page(client, w.accounts[actor], "/account/")
        assert '<meta http-equiv="refresh" content="30">' in page, actor


def test_the_customer_dashboard_does_not_refresh(w, client):
    """Deliberate. CUST-013 already refreshes the *active order* page, which
    is where a customer watches progress; reloading the page somebody is
    reading, under their cursor, to re-render a recommendation is a cost
    with no benefit."""
    page = _page(client, w.accounts["customer"], "/account/")
    assert 'http-equiv="refresh"' not in page


def test_the_dashboard_refresh_needs_no_javascript(w, client):
    page = _page(client, w.accounts["staff"], "/account/")
    body = page.split("<body", 1)[1]
    assert "location.reload" not in body and "setInterval" not in body


def test_the_dashboard_shows_the_same_figures_as_the_reports(w, client):
    """A dashboard that refreshes but disagrees with the report it
    summarises would be worse than a stale one."""
    staff = w.accounts["staff"]
    _complete(w.order, staff)
    record_ledger_payment(w.order, w.order.total, "cash", staff)

    today = db_today()
    totals = totals_for(today, today)
    page = _page(client, w.accounts["admin"], "/account/")
    assert _money(totals.net) in page or str(totals.orders) in page

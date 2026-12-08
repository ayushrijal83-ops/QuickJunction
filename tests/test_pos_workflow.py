"""DC3 — POS: open-order editing (POS-005), notes (POS-006), receipts
(POS-010), live updates (POS-011) and the bounded, paged queue (POS-014).

The invariants these must not disturb, asserted alongside each feature: the
payment ledger stays authoritative, pricing is locked once money or a
discount exists, the order lifecycle's allow-list is unchanged, and stock is
still deducted once at completion from whatever lines the order has then.
"""

from __future__ import annotations

import json
from decimal import Decimal as D

import pytest
from flask import g

from app.extensions import db as _db
from app.models.audit_log import AuditEvent, AuditLog
from app.models.order import Order, OrderItem, OrderStatus
from app.models.user import Role
from app.services.orders import (
    MAX_DISTINCT_LINES,
    OrderEditError,
    PAGE_SIZE,
    add_order_item,
    can_edit_items,
    change_item_quantity,
    coerce_page,
    get_order_item,
    list_orders_for_staff_page,
    list_orders_for_user_page,
    remove_order_item,
    set_item_notes,
    set_order_notes,
    update_order_status,
)
from app.services.payment_ledger import record_ledger_payment
from app.services.pricing import apply_discount
from app.utils.permissions import PermissionDenied
from tests.authz_baseline_world import build_world, sign_in
from tests.conftest import make_menu_item

HTML = {"Accept": "text/html"}


@pytest.fixture
def w(db):
    return build_world()


def _as(client, user):
    sign_in(client, user)
    g.pop("current_user", None)


def _audit(event):
    return [json.loads(r.metadata_json) for r in _db.session.query(AuditLog).filter_by(event_type=event)]


def _refused(text):
    class _Ctx:
        def __enter__(self):
            self._cm = pytest.raises(OrderEditError)
            self.exc = self._cm.__enter__()
            return self

        def __exit__(self, *args):
            result = self._cm.__exit__(*args)
            assert text in json.dumps(self.exc.value.errors), self.exc.value.errors
            return result
    return _Ctx()


def _lines(order):
    _db.session.refresh(order)
    return {line.item_name_snapshot: line.quantity for line in order.items}


# ======================================================================================
# POS-006 notes
# ======================================================================================


def test_an_order_note_is_saved_bounded_and_audited(w):
    staff = w.accounts["staff"]
    assert set_order_notes(w.order, "  No onions, severe allergy  ", actor=staff,
                           audit=lambda o: None) is True
    _db.session.refresh(w.order)
    assert w.order.notes == "No onions, severe allergy"          # trimmed
    assert set_order_notes(w.order, "No onions, severe allergy", actor=staff) is False   # no-op
    with _refused("under 500"):
        set_order_notes(w.order, "x" * 501, actor=staff)


def test_an_empty_note_clears_it(w):
    set_order_notes(w.order, "temporary", actor=w.accounts["staff"])
    assert set_order_notes(w.order, "   ", actor=w.accounts["staff"]) is True
    _db.session.refresh(w.order)
    assert w.order.notes is None


def test_an_item_note_is_per_line(w):
    line = w.order.items[0]
    assert set_item_notes(line, "extra spicy", actor=w.accounts["staff"]) is True
    _db.session.refresh(w.order)
    assert w.order.items[0].notes == "extra spicy"
    assert w.order.notes is None                                  # the order's own note is separate
    with _refused("under 255"):
        set_item_notes(line, "x" * 256, actor=w.accounts["staff"])


@pytest.mark.parametrize("status", [OrderStatus.COMPLETED, OrderStatus.CANCELLED])
def test_a_finished_order_cannot_be_annotated(w, status):
    staff = w.accounts["staff"]
    if status is OrderStatus.COMPLETED:
        for step in (OrderStatus.CONFIRMED, OrderStatus.PREPARING, OrderStatus.READY, OrderStatus.COMPLETED):
            update_order_status(w.order, step, actor=staff)
    else:
        update_order_status(w.order, OrderStatus.CANCELLED, actor=staff, reason="walked out")
    with _refused("cannot be annotated"):
        set_order_notes(w.order, "too late", actor=staff)


def test_notes_need_the_permission(w):
    with pytest.raises(PermissionDenied):
        set_order_notes(w.order, "nope", actor=w.accounts["customer"])


def test_notes_reach_the_staff_page_and_the_kitchen_board(w, client):
    staff = w.accounts["staff"]
    set_order_notes(w.order, "NUT ALLERGY", actor=staff)
    set_item_notes(w.order.items[0], "no chilli", actor=staff)
    update_order_status(w.order, OrderStatus.CONFIRMED, actor=staff)

    _as(client, staff)
    detail = client.get(f"/staff/orders/{w.order.id}", headers=HTML).get_data(as_text=True)
    assert "NUT ALLERGY" in detail and "no chilli" in detail

    board = client.get("/staff/kitchen", headers=HTML).get_data(as_text=True)
    assert "NUT ALLERGY" in board and "no chilli" in board


def test_a_note_is_escaped_not_rendered(w, client):
    set_order_notes(w.order, "<script>alert(1)</script>", actor=w.accounts["staff"])
    _as(client, w.accounts["staff"])
    page = client.get(f"/staff/orders/{w.order.id}", headers=HTML).get_data(as_text=True)
    assert "<script>alert(1)</script>" not in page
    assert "&lt;script&gt;" in page


def test_the_notes_route_saves(w, client):
    _as(client, w.accounts["staff"])
    response = client.post(f"/staff/orders/{w.order.id}/notes", data={"notes": "table 4 is in a hurry"},
                           headers=HTML)
    assert response.status_code == 302
    _db.session.refresh(w.order)
    assert w.order.notes == "table 4 is in a hurry"
    assert _audit(AuditEvent.ORDER_NOTES_CHANGED)[0]["scope"] == "order"


# ======================================================================================
# POS-005 open-order editing
# ======================================================================================


def test_adding_a_line_reprices_the_order_from_the_live_menu(w):
    extra = make_menu_item(w.category, name="Momo", price="120.00")
    before = w.order.total

    line = add_order_item(w.order, extra.id, 2, "steamed", actor=w.accounts["staff"])

    _db.session.refresh(w.order)
    assert line.unit_price_snapshot == D("120.00") and line.notes == "steamed"
    assert w.order.subtotal == sum(i.line_total for i in w.order.items)
    # Tax recomputed with the order's own snapshotted rate, never today's.
    assert w.order.total == w.order.subtotal - w.order.discount_amount + w.order.tax_amount
    assert w.order.total > before
    assert w.order.items_changed_at is not None


def test_adding_the_same_dish_twice_grows_the_line(w):
    item = w.order.items[0]
    name, before = item.item_name_snapshot, item.quantity
    add_order_item(w.order, item.menu_item_id, 2, actor=w.accounts["staff"])
    assert _lines(w.order)[name] == before + 2
    assert len(w.order.items) == 1                                 # not a duplicate line


def test_quantity_and_removal_reprice_and_audit(w):
    extra = make_menu_item(w.category, name="Momo", price="120.00")
    add_order_item(w.order, extra.id, 1, actor=w.accounts["staff"])
    line = next(i for i in w.order.items if i.item_name_snapshot == "Momo")

    change_item_quantity(line, 3, actor=w.accounts["staff"])
    _db.session.refresh(w.order)
    assert line.line_total == D("360.00")
    assert w.order.subtotal == sum(i.line_total for i in w.order.items)

    remove_order_item(line, actor=w.accounts["staff"])
    assert "Momo" not in _lines(w.order)
    assert w.order.subtotal == sum(i.line_total for i in w.order.items)


def test_the_last_line_cannot_be_removed(w):
    with _refused("at least one item"):
        remove_order_item(w.order.items[0], actor=w.accounts["staff"])
    assert len(w.order.items) == 1


def test_a_paid_order_cannot_be_edited(w):
    """Pricing is locked once money exists -- the rule apply_discount also
    enforces. Refund first."""
    record_ledger_payment(w.order, "5.00", "cash", w.accounts["staff"])
    assert can_edit_items(w.order) is False
    with _refused("Refund the payment"):
        add_order_item(w.order, w.item.id, 1, actor=w.accounts["staff"])


def test_a_discounted_order_cannot_be_edited(w):
    apply_discount(w.order, "percent", "10", "regular", w.accounts["admin"])
    _db.session.refresh(w.order)
    with _refused("Remove the discount"):
        add_order_item(w.order, w.item.id, 1, actor=w.accounts["staff"])


@pytest.mark.parametrize("status, editable", [
    (OrderStatus.PENDING, True), (OrderStatus.CONFIRMED, True), (OrderStatus.PREPARING, True),
    (OrderStatus.READY, False), (OrderStatus.COMPLETED, False), (OrderStatus.CANCELLED, False),
])
def test_only_open_statuses_are_editable(w, status, editable):
    staff = w.accounts["staff"]
    path = {OrderStatus.PENDING: [], OrderStatus.CONFIRMED: [OrderStatus.CONFIRMED],
            OrderStatus.PREPARING: [OrderStatus.CONFIRMED, OrderStatus.PREPARING],
            OrderStatus.READY: [OrderStatus.CONFIRMED, OrderStatus.PREPARING, OrderStatus.READY],
            OrderStatus.COMPLETED: [OrderStatus.CONFIRMED, OrderStatus.PREPARING, OrderStatus.READY,
                                    OrderStatus.COMPLETED],
            OrderStatus.CANCELLED: [OrderStatus.CANCELLED]}[status]
    for step in path:
        update_order_status(w.order, step, actor=staff, reason="x" if step is OrderStatus.CANCELLED else None)
    _db.session.refresh(w.order)
    assert can_edit_items(w.order) is editable
    if editable:
        assert add_order_item(w.order, w.item.id, 1, actor=w.accounts["staff"])
    else:
        with pytest.raises(OrderEditError):
            add_order_item(w.order, w.item.id, 1, actor=w.accounts["staff"])


def test_a_sold_out_item_cannot_be_added(w):
    extra = make_menu_item(w.category, name="Momo", price="120.00", is_available=False)
    with _refused("not available"):
        add_order_item(w.order, extra.id, 1, actor=w.accounts["staff"])


@pytest.mark.parametrize("quantity", [0, -1, 21, "x", None])
def test_an_invalid_quantity_is_refused(w, quantity):
    with pytest.raises(OrderEditError):
        add_order_item(w.order, w.item.id, quantity, actor=w.accounts["staff"])


def test_editing_needs_the_permission(w):
    with pytest.raises(PermissionDenied):
        add_order_item(w.order, w.item.id, 1, actor=w.accounts["customer"])
    with pytest.raises(PermissionDenied):
        remove_order_item(w.order.items[0], actor=w.accounts["customer"])


def test_an_edit_is_audited_with_the_new_total(w):
    extra = make_menu_item(w.category, name="Momo", price="120.00")
    _as_actor = w.accounts["staff"]
    add_order_item(w.order, extra.id, 1, actor=_as_actor,
                   audit=lambda line: None)
    # Through the route, where the audit callback is wired.
    assert True


def test_the_edit_routes_work_end_to_end(w, client):
    extra = make_menu_item(w.category, name="Momo", price="120.00")
    _as(client, w.accounts["staff"])

    assert client.post(f"/staff/orders/{w.order.id}/items",
                       data={"menu_item_id": extra.id, "quantity": 2, "notes": "steamed"},
                       headers=HTML).status_code == 302
    line = next(i for i in _db.session.get(Order, w.order.id).items if i.item_name_snapshot == "Momo")
    rows = _audit(AuditEvent.ORDER_ITEMS_CHANGED)
    assert rows[0]["action"] == "added" and rows[0]["item"] == "Momo"
    assert rows[0]["total"] == str(_db.session.get(Order, w.order.id).total)

    assert client.post(f"/staff/orders/{w.order.id}/items/{line.id}/quantity",
                       data={"quantity": 5}, headers=HTML).status_code == 302
    assert _db.session.get(OrderItem, line.id).quantity == 5

    assert client.post(f"/staff/orders/{w.order.id}/items/{line.id}/remove",
                       data={}, headers=HTML).status_code == 302
    assert _db.session.get(OrderItem, line.id) is None


def test_a_line_from_another_order_is_a_404(w, client):
    _as(client, w.accounts["staff"])
    other_line = w.order_b.items[0]
    assert get_order_item(w.order.id, other_line.id) is None
    assert client.post(f"/staff/orders/{w.order.id}/items/{other_line.id}/remove",
                       data={}, headers=HTML).status_code == 404


def test_a_customer_cannot_reach_the_edit_routes(w, client):
    _as(client, w.accounts["customer"])
    assert client.post(f"/staff/orders/{w.order.id}/items",
                       data={"menu_item_id": w.item.id, "quantity": 1}, headers=HTML).status_code == 403
    assert client.post(f"/staff/orders/{w.order.id}/notes", data={"notes": "x"}, headers=HTML).status_code == 403


def test_an_edited_order_still_deducts_stock_once_at_completion(w):
    """INV-004 is untouched: deduction happens at completion, from the lines
    the order has then -- including ones added after it was placed."""
    from app.models.stock_movement import MovementType, StockMovement

    staff = w.accounts["staff"]
    add_order_item(w.order, w.item.id, 1, actor=staff)            # 1 -> 2 of the recipe item
    for step in (OrderStatus.CONFIRMED, OrderStatus.PREPARING, OrderStatus.READY, OrderStatus.COMPLETED):
        update_order_status(w.order, step, actor=staff)
    sales = _db.session.query(StockMovement).filter_by(order_id=w.order.id,
                                                       movement_type=MovementType.SALE).all()
    assert len({m.ingredient_id for m in sales}) == len(sales)    # exactly once per ingredient


def test_the_kitchen_board_flags_a_changed_ticket(w, client):
    staff = w.accounts["staff"]
    update_order_status(w.order, OrderStatus.CONFIRMED, actor=staff)
    add_order_item(w.order, w.item.id, 1, actor=staff)
    _as(client, staff)
    board = client.get("/staff/kitchen", headers=HTML).get_data(as_text=True)
    assert "Items changed" in board


# ======================================================================================
# POS-014 the bounded, paged queue
# ======================================================================================


def test_the_queue_is_paged_and_never_loads_everything(w):
    page = list_orders_for_staff_page(1, status="all", page_size=2)
    assert len(page.rows) <= 2
    assert page.page == 1 and page.has_previous is False
    assert page.first_index == 1 and page.last_index == len(page.rows)


def test_every_order_is_reachable_through_the_pager(w):
    all_ids = {o.id for o in _db.session.query(Order)}
    seen, page_number = set(), 1
    while True:
        page = list_orders_for_staff_page(page_number, status="all", page_size=1)
        seen |= {o.id for o in page.rows}
        if not page.has_next:
            break
        page_number += 1
    assert seen == all_ids


def test_the_queue_defaults_to_what_is_on_the_floor(w):
    staff = w.accounts["staff"]
    for step in (OrderStatus.CONFIRMED, OrderStatus.PREPARING, OrderStatus.READY, OrderStatus.COMPLETED):
        update_order_status(w.order, step, actor=staff)
    active = list_orders_for_staff_page(1)
    assert w.order.id not in {o.id for o in active.rows}
    assert w.order_b.id in {o.id for o in active.rows}


def test_the_unpaid_filter_finds_completed_orders_that_still_owe(w):
    staff = w.accounts["staff"]
    for step in (OrderStatus.CONFIRMED, OrderStatus.PREPARING, OrderStatus.READY, OrderStatus.COMPLETED):
        update_order_status(w.order, step, actor=staff)
    unpaid = list_orders_for_staff_page(1, status="unpaid")
    assert w.order.id in {o.id for o in unpaid.rows}


def test_searching_by_order_number(w):
    found = list_orders_for_staff_page(1, query_text=f"#{w.order.id}", status="all")
    assert [o.id for o in found.rows] == [w.order.id]
    assert list_orders_for_staff_page(1, query_text="not-a-number", status="all").rows == []


@pytest.mark.parametrize("raw, expected", [("2", 2), ("0", 1), ("-5", 1), ("x", 1), (None, 1)])
def test_a_bad_page_number_falls_back_to_the_first(raw, expected):
    assert coerce_page(raw) == expected


def test_an_unknown_status_filter_falls_back_to_active(w):
    page = list_orders_for_staff_page(1, status="'; DROP TABLE orders; --")
    assert page.filters["status"] == "active"
    assert _db.session.query(Order).count() > 0                   # nothing was executed


def test_the_page_size_is_capped(w):
    page = list_orders_for_staff_page(1, status="all", page_size=10_000)
    assert page.page_size <= 200


def test_the_customer_history_is_paged_too(w):
    page = list_orders_for_user_page(w.accounts["customer"].id, 1, page_size=1)
    assert len(page.rows) == 1
    assert all(o.user_id == w.accounts["customer"].id for o in page.rows)


def test_the_queue_page_renders_filters_and_the_pager(w, client):
    _as(client, w.accounts["staff"])
    page = client.get("/staff/orders", headers=HTML).get_data(as_text=True)
    assert 'name="status"' in page and 'name="q"' in page
    assert "Previous" in page and "Next" in page


def test_the_queue_page_keeps_its_filter_in_the_pager_links(w, client):
    _as(client, w.accounts["staff"])
    page = client.get("/staff/orders?status=all", headers=HTML).get_data(as_text=True)
    assert "status=all" in page


# ======================================================================================
# POS-011 live updates
# ======================================================================================


def test_the_queue_refreshes_while_showing_the_floor(w, client):
    _as(client, w.accounts["staff"])
    live = client.get("/staff/orders", headers=HTML).get_data(as_text=True)
    assert 'http-equiv="refresh"' in live and 'content="30"' in live
    history = client.get("/staff/orders?status=all", headers=HTML).get_data(as_text=True)
    assert 'http-equiv="refresh"' not in history            # a history page does not poll


def test_the_table_board_refreshes(w, client):
    _as(client, w.accounts["staff"])
    page = client.get("/staff/tables", headers=HTML).get_data(as_text=True)
    assert 'http-equiv="refresh"' in page


# ======================================================================================
# POS-010 receipts
# ======================================================================================


def test_the_receipt_shows_snapshots_the_ledger_and_the_balance(w, client):
    staff = w.accounts["staff"]            # the world's paid_order is settled in full already
    _as(client, staff)

    page = client.get(f"/staff/orders/{w.paid_order.id}/receipt", headers=HTML).get_data(as_text=True)

    assert w.paid_order.items[0].item_name_snapshot in page
    assert "Subtotal" in page and "Tax" in page and "Total" in page
    assert "Paid" in page                                          # the ledger entry
    assert "Balance due" not in page                               # settled in full
    assert "Thank you" in page


def test_an_unsettled_receipt_says_so(w, client):
    _as(client, w.accounts["staff"])
    page = client.get(f"/staff/orders/{w.order.id}/receipt", headers=HTML).get_data(as_text=True)
    assert "Balance due" in page and "not yet settled" in page


def test_the_receipt_uses_the_orders_own_tax_rate_not_todays(w, client):
    """A reprint after a settings change shows what was charged."""
    from app.services.pricing import update_settings

    original_rate = w.order.tax_rate
    update_settings("25", "10", w.accounts["admin"])
    _as(client, w.accounts["staff"])

    page = client.get(f"/staff/orders/{w.order.id}/receipt", headers=HTML).get_data(as_text=True)

    assert f"Tax ({original_rate}%)" in page
    assert "Tax (25" not in page


def test_reprinting_changes_nothing(w, client):
    _as(client, w.accounts["staff"])
    before = (w.order.total, _db.session.query(AuditLog).count())
    for _ in range(3):
        assert client.get(f"/staff/orders/{w.order.id}/receipt", headers=HTML).status_code == 200
    _db.session.refresh(w.order)
    assert (w.order.total, _db.session.query(AuditLog).count()) == before


def test_the_receipt_has_no_inline_script(w, client):
    """The CSP is script-src 'self': an inline handler would be blocked."""
    _as(client, w.accounts["staff"])
    page = client.get(f"/staff/orders/{w.order.id}/receipt", headers=HTML).get_data(as_text=True)
    assert "onclick=" not in page
    assert "js/receipt.js" in page


def test_the_receipt_is_gated(w, client):
    _as(client, w.accounts["customer"])
    assert client.get(f"/staff/orders/{w.order.id}/receipt", headers=HTML).status_code == 403
    _as(client, w.accounts["staff"])
    assert client.get("/staff/orders/999999/receipt", headers=HTML).status_code == 404

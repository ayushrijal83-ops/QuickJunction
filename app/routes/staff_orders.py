"""Staff/admin order management.

Every route is gated by ``require_role(Role.STAFF, Role.ADMIN)`` -- the same
server-side decorator the admin menu routes use, reading the role from the
freshly-loaded ``User`` row on every request. Nothing here consults a
client-supplied role, header, hidden field, or template flag; a CUSTOMER
gets 403 and an anonymous visitor gets 401 before any view body runs.

ADMIN is not given a separate interface: it shares these routes and the
same service functions, since "admin may do what staff may do" is the whole
of the requirement.

Status changes go through ``app/services/orders.py``'s transition
allow-list. The template renders only the currently-legal buttons, but that
is a convenience -- the service re-validates the transition against the
order's real current status regardless of what was posted.
"""

from __future__ import annotations

import re

from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

from app.models.audit_log import AuditEvent
from app.models.order import OrderStatus
from app.models.user import Role
from app.models.payment import PaymentMethod
from app.routes.forms import DiscountForm, LedgerCorrectionForm, OrderItemForm, OrderItemQuantityForm, OrderNotesForm, OrderStatusForm, PaymentForm, RefundForm, StaffOrderForm
from app.services.audit import record_event
from app.services.cart import MAX_QUANTITY_PER_ITEM, MIN_QUANTITY, build_cart_view
from app.services.menu import list_public_menu_items
from app.services.payment_ledger import (
    correct_ledger_payment,
    record_ledger_adjustment,
    LedgerPaymentError,
    get_payment_entry_for_order,
    record_ledger_payment,
    refund_ledger_payment,
)
from app.services.menu import list_public_menu_items
from app.services.pricing import PricingError, apply_discount, current_settings, preview
from app.services.orders import (
    QUEUE_FILTERS,
    OrderEditError,
    add_order_item,
    change_item_quantity,
    can_edit_items,
    coerce_page,
    get_order_item,
    list_orders_for_staff_page,
    remove_order_item,
    set_item_notes,
    set_order_notes,

    STAFF_ORDER_SOURCES,
    CheckoutError,
    OrderStatusError,
    allowed_next_statuses,
    coerce_status,
    get_order_for_staff,
    list_orders_for_staff,
    place_staff_order,
    update_order_status,
)
from app.services.receipt import PAPER_ARG, layout_for, other_layout, resolve_paper_width
from app.services.restaurant import get_restaurant
from app.services.table_qr import build_bill
from app.services.tables import seatable_tables
from app.utils.authorization import get_current_user
from app.utils.permissions import Permission, permission_required
from app.utils.clock import db_now
from app.utils.request_meta import client_ip, user_agent

staff_orders_bp = Blueprint("staff_orders", __name__, url_prefix="/staff")


@staff_orders_bp.get("/orders")
@permission_required(Permission.ORDERS_VIEW)
def order_list():
    """POS-014: one page of the queue, filtered. Defaults to the orders
    still on the floor, which is what a cook opening this page wants; every
    other order is reachable through the filter and the pager, so nothing is
    stranded off the end of a list any more. Bounded by construction
    (NFR-001): the query asks for one page, never the whole table."""
    page = list_orders_for_staff_page(
        coerce_page(request.args.get("page")),
        status=request.args.get("status"),
        table_id=request.args.get("table_id", type=int),
        query_text=request.args.get("q"),
    )
    return render_template("staff/order_list.html", page=page, orders=page.rows,
                           queue_filters=list(QUEUE_FILTERS), all_statuses=list(OrderStatus))


_QTY_FIELD = re.compile(r"^qty_(\d{1,9})$")
_QTY_VALUE = re.compile(r"^\d{1,6}$")


def _posted_cart(form_data) -> tuple[dict[str, int], list[str]]:
    """``qty_<menu item id>`` fields -> the same {id: quantity} cart shape the
    customer checkout uses. Blank means "not ordered"; anything else must be
    a whole number in the existing per-item bounds. Every other posted field
    (a price, a total, ...) is simply never read."""
    cart: dict[str, int] = {}
    errors: list[str] = []
    for key, raw in form_data.items():
        match = _QTY_FIELD.match(key)
        if match is None or not raw.strip():
            continue
        raw = raw.strip()
        quantity = int(raw) if _QTY_VALUE.match(raw) else None
        if quantity is None or not MIN_QUANTITY <= quantity <= MAX_QUANTITY_PER_ITEM:
            errors.append(f"Quantities must be whole numbers from {MIN_QUANTITY} to {MAX_QUANTITY_PER_ITEM}.")
            continue
        cart[match.group(1)] = quantity
    if not cart and not errors:
        errors.append("Add at least one item.")
    return cart, errors[:1]


def _order_entry_page(form: StaffOrderForm, cart: dict[str, int], review: bool = False):
    view = build_cart_view(cart) if review else None
    return render_template(
        "staff/order_new.html",
        form=form,
        items=list_public_menu_items(),
        tables=seatable_tables(),
        sources=sorted(STAFF_ORDER_SOURCES, key=lambda s: s.value),
        cart=cart,
        max_qty=MAX_QUANTITY_PER_ITEM,
        view=view,
        pricing_preview=preview(view.subtotal) if view else None,  # display only; checkout recomputes
    )


@staff_orders_bp.route("/orders/new", methods=["GET", "POST"])
@permission_required(Permission.ORDERS_MANAGE)
def order_new():
    """Staff order entry (M3): the controlled path for dine-in, plus
    takeaway. One stateless form -- the menu with a quantity box per dish.
    "Review" re-renders it with server-computed totals and writes nothing;
    "Create order" goes through ``place_staff_order`` -> ``checkout``, which
    re-reads every price, checks availability and stock, locks and seats the
    table, and commits the ORDER_CREATED audit row in the same transaction."""
    form = StaffOrderForm()
    if request.method == "GET":
        return _order_entry_page(form, {})
    if not form.validate_on_submit():
        flash("Could not read the order. Please try again.", "error")
        return redirect(url_for("staff_orders.order_new"))

    cart, errors = _posted_cart(request.form)
    if errors:
        for message in errors:
            flash(message, "error")
        return _order_entry_page(form, cart), 400
    if request.form.get("action") != "create":
        return _order_entry_page(form, cart, review=True)

    actor = get_current_user()

    def audit(order):
        return record_event(
            AuditEvent.ORDER_CREATED,
            success=True,
            user_id=actor.id,
            ip_address=client_ip(),
            user_agent=user_agent(),
            metadata={"order_id": order.id, "total": str(order.total), "source": order.source.value,
                      "table_id": order.table_id, "actor": actor.role.value},
        )

    try:
        order = place_staff_order(actor, cart, form.source.data, form.table_id.data, audit=audit)
    except CheckoutError as exc:
        record_event(
            AuditEvent.ORDER_CREATION_FAILED,
            success=False,
            user_id=actor.id,
            ip_address=client_ip(),
            user_agent=user_agent(),
            metadata={"actor": actor.role.value},
            commit=True,  # independent: nothing was written
        )
        for messages in exc.errors.values():
            for message in messages:
                flash(message, "error")
        # `review=True` so the basket the cashier already typed comes back
        # priced, with the "Create order" key still on screen.
        #
        # Without it this branch rendered with `view=None`, and the
        # template gates the submit on `view` -- so the commonest
        # recoverable error of all (a dine-in order with no table chosen)
        # left the quantities intact but took the button away, and the
        # cashier had to press "Review totals" again before they could
        # retry. Found in the browser, mid-service, on the money path.
        #
        # This is UI state only. `checkout` guarantees "any failure ...
        # leaves no partial order behind" and rolls back before raising,
        # so there is nothing written to resume from and nothing to
        # duplicate; `build_cart_view` is a read-only projection, and it
        # is the same call the review path already makes with the same
        # cart. The response is still 409, the form fields, `source`
        # radios, `table_id` select and `action` values are untouched,
        # and `view.has_unavailable` still hides the key when an item has
        # gone off the menu.
        return _order_entry_page(form, cart, review=True), 409

    where = f" for {order.table.name}" if order.table else ""
    flash(f"Order #{order.id} created{where}. Total {order.total}.", "success")
    return redirect(url_for("staff_orders.order_detail", order_id=order.id))


@staff_orders_bp.get("/orders/<int:order_id>")
@permission_required(Permission.ORDERS_VIEW)
def order_detail(order_id: int):
    order = get_order_for_staff(order_id)
    if order is None:
        abort(404)
    return render_template(
        "staff/order_detail.html",
        order=order,
        form=OrderStatusForm(),
        next_statuses=allowed_next_statuses(order.status),
        payment_form=PaymentForm(),
        refund_form=RefundForm(),
        correction_form=LedgerCorrectionForm(),
        notes_form=OrderNotesForm(),
        item_form=OrderItemForm(),
        item_quantity_form=OrderItemQuantityForm(),
        editable=can_edit_items(order),
        available_items=list_public_menu_items() if can_edit_items(order) else [],
        payment_methods=list(PaymentMethod),
        discount_form=DiscountForm(),
        staff_max_discount=current_settings()[1],
        # A QR guest who ordered in rounds asks for one bill: show the rest of it.
        guest_bill=build_bill(order.table_session_id) if order.table_session_id else None,
    )


@staff_orders_bp.get("/orders/<int:order_id>/receipt")
@permission_required(Permission.ORDERS_VIEW)
def order_receipt(order_id: int):
    """POS-010 / UX-008: the printable bill for one order.

    Read-only, so reprinting is simply re-opening it -- there is no state to
    corrupt and nothing to audit. Every figure comes from the order's own
    price snapshots and the payment ledger, never from today's menu or tax
    settings, so a reprint shows what was charged. Gated by ``orders.view``:
    anyone who may see the order may print its bill.

    **The bill number is the order id** (D-POS-02, owner-approved
    2026-11-20): there is deliberately no separate invoice sequence, so the
    number printed on the paper is the number in the database and the two
    cannot drift apart. Nothing here allocates a number, and reprinting
    still writes nothing.

    The paper width comes from the restaurant profile, with ``?paper=58mm``
    or ``?paper=80mm`` previewing the other roll without saving anything
    (app/services/receipt.py)."""
    order = get_order_for_staff(order_id)
    if order is None:
        abort(404)
    configured = layout_for(get_restaurant().receipt_paper_width)
    layout = resolve_paper_width(request.args.get(PAPER_ARG), configured.width)
    return render_template("staff/receipt.html", order=order, printed_at=db_now(),
                           balance_due=order.total - order.amount_settled,
                           layout=layout, configured=configured, other=other_layout(layout),
                           paper_arg=PAPER_ARG)


@staff_orders_bp.post("/orders/<int:order_id>/discount")
@permission_required(Permission.DISCOUNTS_APPLY)
def discount_order(order_id: int):
    """STAFF within the configured cap, ADMIN up to 100 % -- the cap is
    enforced in app/services/pricing.py from the actor's server-side role."""
    order = get_order_for_staff(order_id)
    if order is None:
        abort(404)
    form = DiscountForm()
    if not form.validate_on_submit():
        flash("Could not apply the discount.", "error")
        return redirect(url_for("staff_orders.order_detail", order_id=order.id))
    actor = get_current_user()

    def audit(order):
        return record_event(
            AuditEvent.ORDER_DISCOUNT_APPLIED,
            success=True,
            user_id=actor.id,
            ip_address=client_ip(),
            user_agent=user_agent(),
            metadata={"order_id": order.id,
                      "type": order.discount_type.value if order.discount_type else None,
                      "value": str(order.discount_value) if order.discount_value is not None else None,
                      "amount": str(order.discount_amount), "total": str(order.total)},
        )

    try:
        order = apply_discount(order, form.discount_type.data, form.discount_value.data,
                               form.discount_reason.data, actor, audit=audit)
    except PricingError as exc:
        for messages in exc.errors.values():
            for message in messages:
                flash(message, "error")
        return redirect(url_for("staff_orders.order_detail", order_id=order_id))
    flash(f"Order #{order.id} now totals {order.total}.", "success")
    return redirect(url_for("staff_orders.order_detail", order_id=order.id))


@staff_orders_bp.post("/orders/<int:order_id>/status")
@permission_required(Permission.ORDERS_MANAGE)
def order_status_update(order_id: int):
    order = get_order_for_staff(order_id)
    if order is None:
        abort(404)

    actor = get_current_user()
    form = OrderStatusForm()
    # Where to go afterwards. An allow-list of one named page, never a URL, so
    # this cannot be turned into an open redirect.
    back = (redirect(url_for("kitchen.board")) if request.form.get("return_to") == "kitchen"
            else redirect(url_for("staff_orders.order_detail", order_id=order.id)))

    if not form.validate_on_submit():
        flash("Could not update the order status.", "error")
        return back

    previous = order.status

    def audit():
        return record_event(
            AuditEvent.ORDER_STATUS_CHANGED,
            success=True,
            user_id=actor.id,
            ip_address=client_ip(),
            user_agent=user_agent(),
            metadata={"order_id": order.id, "from": previous.value, "to": new_status.value,
                      "actor": actor.role.value},
        )

    try:
        new_status = coerce_status(form.status.data)
        update_order_status(order, new_status, actor=actor, reason=form.reason.data, audit=audit)
    except OrderStatusError as exc:
        # Rejected transitions are audited too: a repeated attempt to force
        # an order backwards is exactly the kind of thing worth seeing.
        record_event(
            AuditEvent.ORDER_STATUS_CHANGE_REJECTED,
            success=False,
            user_id=actor.id,
            ip_address=client_ip(),
            user_agent=user_agent(),
            metadata={
                "order_id": order.id,
                "from": previous.value,
                "attempted": (form.status.data or "")[:32],
            },
            commit=True,  # independent: the rejected change wrote nothing
        )
        for messages in exc.errors.values():
            for message in messages:
                flash(message, "error")
        return back

    flash(f"Order #{order.id} is now {order.status.value}.", "success")
    return back


def _flash_payment_errors(exc: LedgerPaymentError) -> None:
    for messages in exc.errors.values():
        for message in messages:
            flash(message, "error")


@staff_orders_bp.post("/orders/<int:order_id>/payment")
@permission_required(Permission.PAYMENTS_RECORD)
def record_order_payment(order_id: int):
    """M7.5.3: ledger-backed -- app/services/payment_ledger.py writes its own
    PAYMENT_RECORDED audit event; this route builds none itself. Multiple
    partial payments are now possible, so this may be called more than
    once against the same order."""
    order = get_order_for_staff(order_id)
    if order is None:
        abort(404)
    form = PaymentForm()
    if not form.validate_on_submit():
        flash("Could not record the payment.", "error")
        return redirect(url_for("staff_orders.order_detail", order_id=order.id))
    actor = get_current_user()
    try:
        entry = record_ledger_payment(order, form.amount.data, form.method.data, actor)
    except LedgerPaymentError as exc:
        _flash_payment_errors(exc)
        return redirect(url_for("staff_orders.order_detail", order_id=order.id))
    flash(f"Payment of {entry.amount} recorded for order #{order.id}.", "success")
    return redirect(url_for("staff_orders.order_detail", order_id=order.id))


@staff_orders_bp.post("/orders/<int:order_id>/payments/<int:entry_id>/refund")
@permission_required(Permission.REFUNDS_CREATE)
def refund_order_payment(order_id: int, entry_id: int):
    """ADMIN only: money leaving the business is a manager's decision.
    ``entry_id`` names the specific payment ledger entry being refunded --
    an order can now have more than one. 404s rather than guessing which
    payment was meant if the id does not belong to this order."""
    order = get_order_for_staff(order_id)
    if order is None:
        abort(404)
    payment_entry = get_payment_entry_for_order(order_id, entry_id)
    if payment_entry is None:
        abort(404)
    form = RefundForm()
    if not form.validate_on_submit():
        flash("Enter a refund amount and reason.", "error")
        return redirect(url_for("staff_orders.order_detail", order_id=order.id))
    actor = get_current_user()
    try:
        refund_ledger_payment(payment_entry, form.amount.data, form.reason.data, actor)
    except LedgerPaymentError as exc:
        _flash_payment_errors(exc)
        return redirect(url_for("staff_orders.order_detail", order_id=order.id))
    flash(f"Refund recorded on order #{order.id}.", "success")
    return redirect(url_for("staff_orders.order_detail", order_id=order.id))


@staff_orders_bp.post("/orders/<int:order_id>/adjustment")
@permission_required(Permission.PAYMENTS_RECORD)
def record_order_adjustment(order_id: int):
    """FIN-004: a standalone, signed adjustment to what this order counts as
    settled -- a counted-short drawer, a till keyed twice. Append-only: it
    is a new ledger entry with a mandatory reason and actor, never an edit,
    and the service bounds it to 0.00 - the order total."""
    order = get_order_for_staff(order_id)
    if order is None:
        abort(404)
    form = LedgerCorrectionForm()
    if not form.validate_on_submit():
        flash("Enter an adjustment amount and reason.", "error")
        return redirect(url_for("staff_orders.order_detail", order_id=order_id))
    try:
        entry = record_ledger_adjustment(order, form.amount.data, form.reason.data, get_current_user())
    except LedgerPaymentError as exc:
        _flash_payment_errors(exc)
        return redirect(url_for("staff_orders.order_detail", order_id=order_id))
    flash(f"Adjustment of {entry.amount} recorded on order #{order_id}.", "success")
    return redirect(url_for("staff_orders.order_detail", order_id=order_id))


@staff_orders_bp.post("/orders/<int:order_id>/payments/<int:entry_id>/correction")
@permission_required(Permission.PAYMENTS_RECORD)
def correct_order_payment(order_id: int, entry_id: int):
    """FIN-004: a signed correction to one specific payment entry -- a
    mis-keyed amount. Bounded by the service so it can never fall behind
    what has already been refunded against that payment."""
    order = get_order_for_staff(order_id)
    if order is None:
        abort(404)
    payment_entry = get_payment_entry_for_order(order_id, entry_id)
    if payment_entry is None:
        abort(404)
    form = LedgerCorrectionForm()
    if not form.validate_on_submit():
        flash("Enter a correction amount and reason.", "error")
        return redirect(url_for("staff_orders.order_detail", order_id=order_id))
    try:
        entry = correct_ledger_payment(payment_entry, form.amount.data, form.reason.data, get_current_user())
    except LedgerPaymentError as exc:
        _flash_payment_errors(exc)
        return redirect(url_for("staff_orders.order_detail", order_id=order_id))
    flash(f"Correction of {entry.amount} recorded on order #{order_id}.", "success")
    return redirect(url_for("staff_orders.order_detail", order_id=order_id))

# --- POS-005 / POS-006: editing an open order ------------------------------------------


def _editable_order(order_id: int):
    order = get_order_for_staff(order_id)
    if order is None:
        abort(404)
    return order


def _flash_edit_errors(exc) -> None:
    for messages in exc.errors.values():
        for message in messages:
            flash(message, "error")


@staff_orders_bp.post("/orders/<int:order_id>/notes")
@permission_required(Permission.ORDERS_MANAGE)
def set_notes(order_id: int):
    """POS-006: the whole-order note (allergies, "no onions"). Shown to
    staff and on the kitchen board."""
    order = _editable_order(order_id)
    form = OrderNotesForm()
    if not form.validate_on_submit():
        flash("Could not save the note.", "error")
        return redirect(url_for("staff_orders.order_detail", order_id=order_id))
    try:
        changed = set_order_notes(order, form.notes.data, actor=get_current_user(),
                                  audit=lambda o: _notes_audit(o, scope="order"))
    except OrderEditError as exc:
        _flash_edit_errors(exc)
    else:
        if changed:
            flash("Note saved. The kitchen sees it on the board.", "success")
    return redirect(url_for("staff_orders.order_detail", order_id=order_id))


@staff_orders_bp.post("/orders/<int:order_id>/items/<int:item_id>/notes")
@permission_required(Permission.ORDERS_MANAGE)
def set_item_note(order_id: int, item_id: int):
    """POS-006: a note on one line ("extra spicy")."""
    _editable_order(order_id)
    item = get_order_item(order_id, item_id)
    if item is None:
        abort(404)
    form = OrderNotesForm()
    if not form.validate_on_submit():
        flash("Could not save the note.", "error")
        return redirect(url_for("staff_orders.order_detail", order_id=order_id))
    try:
        set_item_notes(item, form.notes.data, actor=get_current_user(),
                       audit=lambda o: _notes_audit(o, scope="item", item_id=item_id))
    except OrderEditError as exc:
        _flash_edit_errors(exc)
    return redirect(url_for("staff_orders.order_detail", order_id=order_id))


@staff_orders_bp.post("/orders/<int:order_id>/items")
@permission_required(Permission.ORDERS_MANAGE)
def add_item(order_id: int):
    """POS-005: add a line. Priced from the live menu by the service; the
    order's total is recomputed with its own snapshotted tax rate."""
    order = _editable_order(order_id)
    form = OrderItemForm()
    if not form.validate_on_submit():
        flash("Choose an item and a quantity.", "error")
        return redirect(url_for("staff_orders.order_detail", order_id=order_id))
    try:
        line = add_order_item(order, form.menu_item_id.data, form.quantity.data, form.notes.data,
                              actor=get_current_user(),
                              audit=lambda added: _items_audit(order, "added", added.item_name_snapshot,
                                                               added.quantity))
    except OrderEditError as exc:
        _flash_edit_errors(exc)
    else:
        flash(f"Added {line.quantity} x {line.item_name_snapshot}. New total {order.total}.", "success")
    return redirect(url_for("staff_orders.order_detail", order_id=order_id))


@staff_orders_bp.post("/orders/<int:order_id>/items/<int:item_id>/quantity")
@permission_required(Permission.ORDERS_MANAGE)
def update_item_quantity(order_id: int, item_id: int):
    """POS-005: change a line's quantity (zero is not allowed -- removing is
    its own, explicitly audited action)."""
    order = _editable_order(order_id)
    item = get_order_item(order_id, item_id)
    if item is None:
        abort(404)
    form = OrderItemQuantityForm()
    if not form.validate_on_submit():
        flash("Enter a quantity between 1 and 20.", "error")
        return redirect(url_for("staff_orders.order_detail", order_id=order_id))
    name = item.item_name_snapshot
    try:
        change_item_quantity(item, form.quantity.data, actor=get_current_user(),
                             audit=lambda line: _items_audit(order, "quantity", name, line.quantity))
    except OrderEditError as exc:
        _flash_edit_errors(exc)
    else:
        flash(f"{name} updated. New total {order.total}.", "success")
    return redirect(url_for("staff_orders.order_detail", order_id=order_id))


@staff_orders_bp.post("/orders/<int:order_id>/items/<int:item_id>/remove")
@permission_required(Permission.ORDERS_MANAGE)
def remove_item(order_id: int, item_id: int):
    """POS-005: remove a line. The last line cannot go -- cancel the order
    instead, which has its own rules and audit."""
    order = _editable_order(order_id)
    item = get_order_item(order_id, item_id)
    if item is None:
        abort(404)
    name, quantity = item.item_name_snapshot, item.quantity
    try:
        remove_order_item(item, actor=get_current_user(),
                          audit=lambda removed: _items_audit(order, "removed", name, quantity))
    except OrderEditError as exc:
        _flash_edit_errors(exc)
    else:
        flash(f"Removed {name}. New total {order.total}.", "success")
    return redirect(url_for("staff_orders.order_detail", order_id=order_id))


def _notes_audit(order, *, scope: str, item_id: int | None = None):
    return record_event(AuditEvent.ORDER_NOTES_CHANGED, success=True, user_id=get_current_user().id,
                        ip_address=client_ip(), user_agent=user_agent(),
                        metadata={"order_id": order.id, "scope": scope, "order_item_id": item_id})


def _items_audit(order, action: str, name: str, quantity: int):
    """One audit row per edit, carrying what changed and the order's new
    money -- so the trail explains a total that moved after placement."""
    return record_event(AuditEvent.ORDER_ITEMS_CHANGED, success=True, user_id=get_current_user().id,
                        ip_address=client_ip(), user_agent=user_agent(),
                        metadata={"order_id": order.id, "action": action, "item": name,
                                  "quantity": quantity, "subtotal": str(order.subtotal),
                                  "total": str(order.total)})

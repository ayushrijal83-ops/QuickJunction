"""Checkout and order history.

Checkout is for CUSTOMER accounts only (``@customer_required``; M2): staff
and admin get 403 rather than placing orders as themselves. A customer may
order takeaway or online only -- never dine-in and never with a table, so
crafted form fields cannot change floor state (see
app/services/orders.py::checkout_as_customer, which re-checks both). Order
history and detail are scoped to the requesting user's own orders only --
ownership is enforced inside the database query itself
(app/services/orders.py::get_order_for_user), not checked after the fact.
That is what makes an IDOR attempt -- a logged-in customer editing another
account's order id into the URL -- return a plain 404 instead of leaking
whether the id exists or belongs to someone else.
"""

from __future__ import annotations

from flask import Blueprint, abort, flash, jsonify, redirect, render_template, request, url_for

from app.models.audit_log import AuditEvent
from app.models.order import OrderStatus
from app.routes.forms import CancelOrderForm, CheckoutForm
from app.services.audit import record_event
from app.services.cart import build_cart_view
from app.services.orders import (
    CUSTOMER_ORDER_SOURCES,
    CheckoutError,
    OrderStatusError,
    cancel_order_as_customer,
    checkout_as_customer,
    customer_can_cancel,
    get_order_for_user,
    list_orders_for_user_page,
)
from app.services.payment_ledger import payment_history_for_user
from app.services.pricing import preview
from app.utils.authorization import customer_required, get_current_user, login_required
from app.utils.cart import clear_cart, get_cart
from app.utils.paging import coerce_page
from app.utils.errors import render_rate_limited, wants_html
from app.utils.ratelimit import checkout_limiter
from app.utils.request_meta import client_ip, user_agent

orders_bp = Blueprint("orders", __name__)


@orders_bp.get("/checkout")
@customer_required
def checkout_page():
    cart_view = build_cart_view(get_cart())
    return render_template("orders/checkout.html", cart=cart_view, form=CheckoutForm(),
                           sources=sorted(CUSTOMER_ORDER_SOURCES, key=lambda s: s.value),
                           pricing_preview=preview(cart_view.subtotal))  # display only; checkout recomputes


@orders_bp.post("/checkout")
@customer_required
def checkout_submit():
    form = CheckoutForm()
    user = get_current_user()

    # Before anything that can create or change an order, deduct stock or
    # write a payment: a refused request touches nothing but this counter.
    # An availability guard only -- validation, stock locking and the
    # payment ledger below are unchanged and still decide every order.
    decision = checkout_limiter.attempt(str(user.id))
    if not decision.allowed:
        return render_rate_limited("You're placing orders too quickly. Please wait a moment and try again.",
                                   decision)

    if not form.validate_on_submit():
        flash("Could not place your order.", "error")
        return redirect(url_for("orders.checkout_page"))

    def audit_created(order):
        return record_event(AuditEvent.ORDER_CREATED, success=True, user_id=user.id, ip_address=client_ip(),
                            user_agent=user_agent(), metadata={"order_id": order.id, "total": str(order.total)})

    try:
        order = checkout_as_customer(user, get_cart(), form.source.data, form.table_id.data, audit=audit_created)
    except CheckoutError as exc:
        record_event(
            AuditEvent.ORDER_CREATION_FAILED,
            success=False,
            user_id=user.id,
            ip_address=client_ip(),
            user_agent=user_agent(),
            commit=True,  # independent: nothing was written
        )
        for messages in exc.errors.values():
            for message in messages:
                flash(message, "error")
        return redirect(url_for("orders.checkout_page"))

    clear_cart()
    flash("Order placed.", "success")
    return redirect(url_for("orders.detail", order_id=order.id))


@orders_bp.get("/orders")
@login_required
def history():
    """CUST-012 / NFR-001: paged.

    This page grows for the life of the account, so it uses
    ``list_orders_for_user_page`` rather than the unbounded
    ``list_orders_for_user`` -- which that function's own docstring reserves
    for internally-capped reads. A regular customer's history would
    otherwise render every order they have ever placed in one response.
    The ownership filter stays inside the query either way.
    """
    user = get_current_user()
    page = list_orders_for_user_page(user.id, coerce_page(request.args.get("page")))
    return render_template("orders/history.html", page=page, orders=page.rows)


@orders_bp.get("/orders/payments")
@login_required
def payments():
    """CUST-014: what this customer has paid and what was refunded, across
    their orders. Read-only; the ledger stays the only writer (FIN-001).

    Registered before ``/orders/<int:order_id>`` would match it anyway --
    the converter is ``int``, so "payments" could never be captured as an
    order id -- but the ordering is kept explicit so a later change to a
    string converter cannot silently shadow this page.
    """
    user = get_current_user()
    page = payment_history_for_user(user.id, request.args.get("page"))
    return render_template("orders/payments.html", page=page, entries=page.rows)


@orders_bp.get("/orders/<int:order_id>")
@login_required
def detail(order_id: int):
    user = get_current_user()
    order = get_order_for_user(order_id, user.id)
    if order is None:
        abort(404)
    return render_template("orders/detail.html", order=order, cancel_form=CancelOrderForm(),
                           can_cancel=customer_can_cancel(order))


@orders_bp.post("/orders/<int:order_id>/cancel")
@login_required
def cancel(order_id: int):
    """Customer self-service cancellation. The button only renders while the
    order is cancellable, but that is convenience: the service enforces the
    status rule and ownership inside the UPDATE itself."""
    user = get_current_user()
    order = get_order_for_user(order_id, user.id)
    if order is None:
        abort(404)  # nonexistent and someone else's look identical

    form = CancelOrderForm()
    if not form.validate_on_submit():
        flash("Could not cancel the order.", "error")
        return redirect(url_for("orders.detail", order_id=order.id))

    previous = order.status

    def audit_cancelled():
        return record_event(
            AuditEvent.ORDER_STATUS_CHANGED,
            success=True,
            user_id=user.id,
            ip_address=client_ip(),
            user_agent=user_agent(),
            metadata={"order_id": order.id, "from": previous.value, "to": OrderStatus.CANCELLED.value,
                      "actor": "customer"},
        )

    try:
        cancel_order_as_customer(order, user, form.reason.data, audit=audit_cancelled)
    except OrderStatusError as exc:
        record_event(
            AuditEvent.ORDER_STATUS_CHANGE_REJECTED,
            success=False,
            user_id=user.id,
            ip_address=client_ip(),
            user_agent=user_agent(),
            metadata={"order_id": order.id, "from": previous.value, "attempted": "cancelled", "actor": "customer"},
            commit=True,
        )
        message = exc.errors["status"][0]
        if not wants_html():
            return jsonify(error={"status": 409, "message": message}), 409
        flash(message, "error")
        return redirect(url_for("orders.detail", order_id=order.id))

    flash(f"Order #{order.id} has been cancelled.", "success")
    return redirect(url_for("orders.detail", order_id=order.id))

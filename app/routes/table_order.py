"""QR table ordering: the guest's pages (``/t/...``).

A guest is identified by one thing only: the ``tavora_table`` cookie holding
their session secret (app/services/table_qr.py). No page takes a table id,
order id or session id from the URL or a form as authority. The scan URL's
token only *starts* a session for that table.

These pages also work over plain HTTP on the restaurant LAN (guests' phones
lack the restaurant's CA, decision D-QR-01), where the app's Secure session
cookie -- and with it Flask-WTF's CSRF token -- cannot exist. So the
blueprint is CSRF-exempt and checks its own token instead: one derived from
the session secret (``table_qr.form_token``), on a SameSite=Lax cookie.
"""

from __future__ import annotations

import hmac
import secrets

from flask import Blueprint, Response, abort, flash, make_response, redirect, render_template, request, url_for

from app.extensions import csrf, db
from app.models.order import OrderStatus
from app.services import table_qr
from app.services.cart import build_cart_view
from app.services.errors import ValidationError
from app.services.menu import list_public_categories, list_public_menu_items
from app.services.pricing import preview
from app.services.restaurant import get_restaurant
from app.utils.errors import render_error, render_rate_limited
from app.utils.ratelimit import qr_order_limiter, qr_scan_limiter
from app.utils.request_meta import client_ip, user_agent

table_order_bp = Blueprint("table_order", __name__, url_prefix="/t")
csrf.exempt(table_order_bp)

COOKIE = "tavora_table"


def _set_cookie(response, secret: str):
    response.set_cookie(COOKIE, secret, max_age=int(table_qr.SESSION_LIFETIME.total_seconds()),
                        httponly=True, samesite="Lax", secure=request.is_secure, path="/t")
    return response


def _session():
    """This request's guest session, or ``None``."""
    # Memoised in the WSGI environ, not ``g``: tests share ``g`` across requests.
    if "tavora.table_session" not in request.environ:
        request.environ["tavora.table_session"] = table_qr.session_for(request.cookies.get(COOKIE))
    return request.environ["tavora.table_session"]


def _require_session():
    session = _session()
    if session is None:
        abort(make_response(render_template("table_order/no_session.html"), 200))
    return session


def _check_form() -> None:
    """The guest CSRF check: the form must carry this session's own token."""
    secret = request.cookies.get(COOKIE) or ""
    # Posted as "csrf_token": it is this blueprint's CSRF token (Flask-WTF is exempt here).
    if not hmac.compare_digest(request.form.get("csrf_token", ""), table_qr.form_token(secret)):
        abort(400)


def _page(template: str, session, **context):
    return render_template(template, table_session=session, table=session.table,
                           restaurant=get_restaurant(), qr_settings=table_qr.settings(),
                           form_token=table_qr.form_token(request.cookies.get(COOKIE, "")), **context)


@table_order_bp.get("/<token>")
def scan(token: str):
    """The address in the printed QR code. Starts a session for that table
    (or keeps the phone's live one for the same table) and goes to the menu.
    Every refusal -- unknown, regenerated, deactivated, ordering off -- looks
    the same, so probing tokens learns nothing."""
    decision = qr_scan_limiter.attempt(client_ip() or "unknown")
    if not decision.allowed:
        return render_rate_limited("Too many scans from this device. Please wait a moment.", decision)
    table = table_qr.resolve_table(token)
    if table is None:
        return render_template("table_order/invalid.html"), 404
    current = _session()
    if current is not None and current.table_id == table.id:
        return redirect(url_for("table_order.menu"))
    secret, _ = table_qr.start_session(table)
    return _set_cookie(redirect(url_for("table_order.menu")), secret)


@table_order_bp.get("/join/<secret>")
def join(secret: str):
    """Shared sessions only: another guest at the table opens the link a
    member showed them and becomes a member (same secret, same bill)."""
    session = table_qr.session_for(secret)
    if session is None or not table_qr.settings()["qr_shared_sessions"]:
        return render_template("table_order/invalid.html"), 404
    return _set_cookie(redirect(url_for("table_order.menu")), secret)


@table_order_bp.get("/menu")
def menu():
    session = _require_session()
    category_id = request.args.get("category_id", type=int)
    cart = build_cart_view(table_qr.get_cart(session))
    return _page("table_order/menu.html", session, categories=list_public_categories(),
                 items=list_public_menu_items(category_id=category_id), selected_category_id=category_id,
                 cart=cart, cart_quantities=table_qr.get_cart(session))


@table_order_bp.post("/cart")
def cart():
    session = _require_session()
    _check_form()
    try:
        table_qr.set_quantity(session, request.form.get("menu_item_id"), request.form.get("quantity"))
    except ValidationError as exc:
        for messages in exc.errors.values():
            for message in messages:
                flash(message, "error")
    target = "table_order.review" if request.form.get("next") == "review" else "table_order.menu"
    return redirect(url_for(target, _anchor=f"item-{request.form.get('menu_item_id', '')}"
                            if target == "table_order.menu" else None))


@table_order_bp.get("/order")
def review():
    session = _require_session()
    cart = build_cart_view(table_qr.get_cart(session))
    tax_rate, tax_amount, total = preview(cart.subtotal)  # display only; checkout recomputes
    return _page("table_order/review.html", session, cart=cart, tax_rate=tax_rate, tax_amount=tax_amount,
                 estimated_total=total, client_token=secrets.token_urlsafe(24))


@table_order_bp.post("/order")
def place():
    session = _require_session()
    _check_form()
    decision = qr_order_limiter.attempt(str(session.id))
    if not decision.allowed:
        return render_rate_limited("You're placing orders too quickly. Please wait a moment.", decision)
    try:
        order, created = table_qr.place_order(session, request.form.get("client_token", ""),
                                              request.form.get("notes"), ip_address=client_ip(),
                                              user_agent=user_agent())
    except ValidationError as exc:
        db.session.rollback()
        for messages in exc.errors.values():
            for message in messages:
                flash(message, "error")
        return redirect(url_for("table_order.review"))
    flash(f"Order #{order.id} sent to the kitchen." if created else f"Order #{order.id} was already sent.",
          "success")
    return redirect(url_for("table_order.bill"))


@table_order_bp.get("/bill")
def bill():
    session = _require_session()
    settings = table_qr.settings()
    return _page("table_order/bill.html", session, bill=table_qr.build_bill(session),
                 show_amounts=settings["qr_bill_enabled"], OrderStatus=OrderStatus,
                 join_url=url_for("table_order.join", secret=request.cookies.get(COOKIE), _external=True)
                 if settings["qr_shared_sessions"] else None)


@table_order_bp.get("/bill.pdf")
def bill_pdf():
    session = _require_session()
    settings = table_qr.settings()
    bill = table_qr.build_bill(session)
    if not (settings["qr_bill_enabled"] and settings["qr_pdf_enabled"]) or not bill.finalized:
        return render_error(404, "The bill can be downloaded once the restaurant has completed your order.")
    response = Response(table_qr.bill_pdf(session), mimetype="application/pdf")
    response.headers["Content-Disposition"] = f'attachment; filename="bill-table-{session.table.name}.pdf"'
    response.headers["Cache-Control"] = "no-store"
    return response

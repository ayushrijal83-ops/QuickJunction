"""QR table ordering and the guest's own bill.

Three things, kept apart on purpose:

1. **Table QR codes** (admin). Each table has a random ``qr_token``; its QR
   code encodes ``<QR base URL>/t/<token>``. The token only *identifies* the
   table. Regenerating replaces it (old printouts stop working); renaming the
   table does not touch it.
2. **Guest sessions** (customer). Scanning starts a ``TableSession``: a new
   random secret in the phone's cookie, only its SHA-256 in the database. All
   guest pages resolve the session from that secret alone -- never from a
   table id or order id in the URL -- so a guest reaches only their own
   session's cart, orders and bill. Sessions expire after
   ``SESSION_LIFETIME``. Once the guest's orders are completed and paid and
   staff free the table, the visit ends (``visit_ended``): the guest can still
   read and download that bill, but no longer order, and the next scan starts
   a fresh session. With shared sessions switched on, a guest may hand
   their session link to others at the table (explicit membership: whoever
   holds the secret); otherwise each phone orders and pays on its own.
3. **Orders and bills.** A guest order goes through ``orders.checkout`` -- the
   same validation, prices, stock, tax snapshot, audit row and kitchen queue
   as every other order. The bill is read from those orders and the payment
   ledger; nothing here computes or stores money of its own.
"""

from __future__ import annotations

import hashlib
import io
import json
import secrets
import socket
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

import sqlalchemy as sa
from flask import current_app
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import selectinload

from app.extensions import db
from app.models.audit_log import AuditEvent
from app.models.order import Order, OrderSource, OrderStatus
from app.models.payment_ledger import LedgerEntryType
from app.models.restaurant_profile import PROFILE_ID, RestaurantProfile
from app.models.restaurant_table import RestaurantTable, TableStatus
from app.models.table_session import TableSession
from app.models.user import User
from app.services.access import authorize
from app.services.audit import record_event
from app.services.errors import ValidationError
from app.services.orders import MAX_DISTINCT_LINES, MAX_QUANTITY_PER_ITEM, CheckoutError, checkout
from app.services.restaurant import get_restaurant
from app.services.tables import finished_visits
from app.services.tables import new_qr_token as new_token
from app.utils.clock import db_now
from app.utils.formatting import money
from app.utils.permissions import Permission

SESSION_LIFETIME = timedelta(hours=8)
QR_FLAGS = ("qr_ordering_enabled", "qr_bill_enabled", "qr_pdf_enabled", "qr_shared_sessions")


class TableQRError(ValidationError):
    pass


def _hash(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


# --- settings -----------------------------------------------------------------------------------

def settings() -> dict[str, bool]:
    profile = get_restaurant()
    return {flag: bool(getattr(profile, flag, False)) for flag in QR_FLAGS}


def update_settings(actor: User, values: dict[str, bool], *, ip_address=None) -> dict:
    """Owner/Admin (``settings.pricing.manage``: the branch's operating
    settings). Audited as a restaurant-profile change; returns what changed."""
    authorize(actor, Permission.SETTINGS_PRICING_MANAGE)
    row = db.session.get(RestaurantProfile, PROFILE_ID)
    if row is None:
        profile = get_restaurant()
        row = RestaurantProfile(id=PROFILE_ID, name=profile.name)
        db.session.add(row)
    changed = {}
    for flag in QR_FLAGS:
        new = bool(values.get(flag))
        if bool(getattr(row, flag)) != new:
            changed[flag] = {"from": bool(getattr(row, flag)), "to": new}
            setattr(row, flag, new)
    if changed:
        row.updated_by_id = actor.id
        record_event(AuditEvent.RESTAURANT_PROFILE_CHANGED, success=True, user_id=actor.id,
                     ip_address=ip_address, metadata={"changed": changed}, commit=False)
        db.session.commit()
    return changed


# --- table QR codes (admin) ---------------------------------------------------------------------

def base_url() -> str:
    """What printed QR codes point at. ``TAVORA_QR_BASE_URL`` (e.g.
    ``http://192.168.1.20`` or ``http://tavora.local``) wins; otherwise this
    PC's mDNS name, which survives a change of LAN address. Plain http by
    default: guests' phones do not have the restaurant's certificate
    authority installed (decision D-QR-01)."""
    configured = (current_app.config.get("TAVORA_QR_BASE_URL") or "").strip().rstrip("/")
    return configured or f"http://{socket.gethostname().lower()}.local"


def qr_url(table: RestaurantTable) -> str:
    return f"{base_url()}/t/{table.qr_token}"


def _audit_table(actor: User, table: RestaurantTable, change: str, ip_address=None) -> None:
    record_event(AuditEvent.TABLE_UPDATED, success=True, user_id=actor.id, ip_address=ip_address,
                 metadata={"table_id": table.id, "qr": change}, commit=False)


def ensure_token(table: RestaurantTable) -> None:
    """Give a table a token if it has none (new tables, and any table created
    before QR ordering). Caller commits."""
    if not table.qr_token:
        table.qr_token = new_token()
        table.qr_updated_at = db_now()


def generate_missing(actor: User, *, ip_address=None) -> int:
    authorize(actor, Permission.TABLES_MANAGE)
    tables = db.session.scalars(sa.select(RestaurantTable).where(RestaurantTable.qr_token.is_(None))).all()
    for table in tables:
        ensure_token(table)
        _audit_table(actor, table, "generated", ip_address)
    db.session.commit()
    return len(tables)


def regenerate(table: RestaurantTable, actor: User, *, ip_address=None) -> None:
    """New token: every QR code printed for this table stops working at once.
    Guests already seated keep their sessions (those do not use the token)."""
    authorize(actor, Permission.TABLES_MANAGE)
    table.qr_token = new_token()
    table.qr_updated_at = db_now()
    _audit_table(actor, table, "regenerated", ip_address)
    db.session.commit()


def set_active(table: RestaurantTable, active: bool, actor: User, *, ip_address=None) -> None:
    authorize(actor, Permission.TABLES_MANAGE)
    if table.qr_active != active:
        table.qr_active = active
        table.qr_updated_at = db_now()
        _audit_table(actor, table, "activated" if active else "deactivated", ip_address)
        db.session.commit()


def qr_png(table: RestaurantTable, scale: int = 10) -> bytes:
    import segno

    out = io.BytesIO()
    segno.make(qr_url(table), error="m").save(out, kind="png", scale=scale, border=4)
    return out.getvalue()


def _latin1(text: str) -> str:
    # shortcut: fpdf2's built-in fonts cover Latin-1 only; other characters print as "?". Embed a
    # Unicode TTF (e.g. Noto Sans Devanagari) if menus or the restaurant name use Nepali script.
    return (text or "").encode("latin-1", "replace").decode("latin-1")


def _pdf():
    from fpdf import FPDF

    pdf = FPDF(unit="mm", format="A4")
    pdf.set_auto_page_break(auto=True, margin=15)
    pdf.set_creator("TAVORA")
    return pdf


def _draw_qr(pdf, url: str, x: float, y: float, size: float) -> None:
    """The QR code as vector squares: sharp at any print size, no image library."""
    import segno

    matrix = segno.make(url, error="m").matrix
    border = 4
    cell = size / (len(matrix) + 2 * border)
    pdf.set_fill_color(0, 0, 0)
    for row, line in enumerate(matrix):
        for col, dark in enumerate(line):
            if dark:
                pdf.rect(x + (col + border) * cell, y + (row + border) * cell, cell, cell, style="F")


def qr_pdf(tables: list[RestaurantTable]) -> bytes:
    """One A4 card per table: restaurant name, logo, table name, a 120 mm QR
    code, and how to use it. Black on white, quiet zone kept, nothing drawn
    over the code."""
    from app.services.branding import logo_path

    restaurant = get_restaurant()
    logo = logo_path()
    pdf = _pdf()
    for table in tables:
        pdf.add_page()
        y = 20
        if logo is not None:
            try:
                pdf.image(str(logo), x=85, y=y, h=25)
                y += 30
            except Exception:  # noqa: BLE001 -- a logo the PDF library cannot read must not stop printing
                pass
        pdf.set_font("Helvetica", "B", 22)
        pdf.set_xy(15, y)
        pdf.cell(180, 12, _latin1(restaurant.name), align="C")
        pdf.set_font("Helvetica", "B", 40)
        pdf.set_xy(15, y + 16)
        pdf.cell(180, 18, _latin1(table.label), align="C")
        _draw_qr(pdf, qr_url(table), 45, y + 40, 120)
        pdf.set_font("Helvetica", "B", 20)
        pdf.set_xy(15, y + 165)
        pdf.cell(180, 10, "Scan to view the menu & order", align="C")
        pdf.set_font("Helvetica", "", 12)
        pdf.set_xy(15, y + 177)
        pdf.cell(180, 8, "Connect to the restaurant Wi-Fi first. No app needed.", align="C")
    return bytes(pdf.output())


# --- guest sessions -----------------------------------------------------------------------------

def resolve_table(token: str | None) -> RestaurantTable | None:
    """The table a scanned token names, if QR ordering is on and the code and
    table are in service. ``None`` for anything else -- the caller shows one
    message for every case, so a probe learns nothing."""
    if not token or len(token) > 64 or not settings()["qr_ordering_enabled"]:
        return None
    table = db.session.scalar(sa.select(RestaurantTable).where(RestaurantTable.qr_token == token))
    if table is None or not table.qr_active or table.status is TableStatus.OUT_OF_SERVICE:
        return None
    return table


def start_session(table: RestaurantTable) -> tuple[str, TableSession]:
    secret = secrets.token_urlsafe(32)
    session = TableSession(table_id=table.id, token_hash=_hash(secret), expires_at=db_now() + SESSION_LIFETIME)
    db.session.add(session)
    db.session.commit()
    return secret, session


def session_for(secret: str | None) -> TableSession | None:
    """The session for a cookie secret, or ``None`` (unknown or expired). The
    only way any guest page finds its session. An *ended* visit is still
    returned: its bill stays readable; ``ordering_closed`` refuses the rest."""
    if not secret or len(secret) > 128:
        return None
    session = db.session.scalar(sa.select(TableSession).where(TableSession.token_hash == _hash(secret)))
    if session is None or session.expires_at <= db_now():
        return None
    return session


def visit_ended(session: TableSession) -> bool:
    """The party has left: recorded when the table was given to the next one
    (``tables.end_finished_visits``), or plain to see now, because the table is
    free and everything this session ordered is completed and paid."""
    return session.revoked_at is not None or (
        session.table.status is TableStatus.AVAILABLE and session.id in finished_visits([session.id]))


def cart_mark(session: TableSession) -> str:
    """Names the exact cart a page shows, so an order form can say which cart
    its sender reviewed."""
    return hashlib.sha256((session.cart_json or "").encode()).hexdigest()[:16]


def ordering_closed(session: TableSession) -> str | None:
    """Why this session cannot order at all, in words for the guest, or
    ``None``. (Whether the *table* is taking orders is decided at checkout,
    under its row lock.)"""
    if visit_ended(session):
        return "This visit has ended. Scan the code on your table to start a new order."
    if not settings()["qr_ordering_enabled"]:
        return "Ordering from the table is switched off. Please ask our staff."
    return None


def form_token(secret: str) -> str:
    """The guest pages' CSRF token: tied to this session's secret, so a form
    from another session (or another site) never validates."""
    return hashlib.sha256(f"form:{secret}".encode()).hexdigest()[:32]


# --- cart -----------------------------------------------------------------------------------------

def get_cart(session: TableSession) -> dict[str, int]:
    try:
        cart = json.loads(session.cart_json or "{}")
    except ValueError:
        return {}
    return {k: v for k, v in cart.items() if isinstance(v, int)} if isinstance(cart, dict) else {}


def _swap_cart(session_id: int, seen: str | None, new: str | None) -> bool:
    """Replace the cart only if it is still exactly ``seen``, in one
    conditional UPDATE. A shared session has several phones on one cart: the
    row lock serialises them, and whoever read an older cart gets ``False``
    instead of overwriting it. No commit here."""
    unchanged = TableSession.cart_json.is_(None) if seen is None else TableSession.cart_json == seen
    return db.session.execute(
        sa.update(TableSession).where(TableSession.id == session_id, TableSession.revoked_at.is_(None), unchanged)
        .values(cart_json=new).execution_options(synchronize_session=False)
    ).rowcount == 1


def set_quantity(session: TableSession, menu_item_id, quantity, was=None) -> None:
    """Add, change or (quantity 0) remove one line. Bounds match checkout's;
    prices are never stored here -- checkout reads the live menu.

    ``was`` is the quantity the guest's page showed. If the dish has another
    quantity by now, someone sharing the bill changed it: refuse and show the
    new number instead of overwriting their choice."""
    if closed := ordering_closed(session):
        raise TableQRError({"cart": [closed]})
    try:
        item_id, quantity = int(menu_item_id), int(quantity)
        was = None if was is None else int(was)
    except (TypeError, ValueError):
        raise TableQRError({"cart": ["Choose a dish and a quantity."]})
    if item_id <= 0 or quantity < 0 or quantity > MAX_QUANTITY_PER_ITEM:
        raise TableQRError({"cart": [f"Choose between 1 and {MAX_QUANTITY_PER_ITEM}."]})
    session_id = session.id
    for _ in range(5):
        seen, cart = session.cart_json, get_cart(session)
        now = cart.get(str(item_id), 0)
        if now == quantity:
            return
        if was is not None and was != now:
            raise TableQRError({"cart": ["This dish was just changed on another phone. Please check the quantity."]})
        if quantity == 0:
            cart.pop(str(item_id), None)
        else:
            if str(item_id) not in cart and len(cart) >= MAX_DISTINCT_LINES:
                raise TableQRError({"cart": ["Your order has too many different dishes."]})
            cart[str(item_id)] = quantity
        new = json.dumps(cart) if cart else None
        # End the read transaction first, so the UPDATE is judged against what
        # others have committed; both branches leave ``session`` to be re-read.
        db.session.rollback()
        if _swap_cart(session_id, seen, new):
            db.session.commit()
            return
        db.session.rollback()
    raise TableQRError({"cart": ["Someone else is changing this order. Please try again."]})


def place_order(session: TableSession, client_token: str, notes: str | None = None, *,
                reviewed: str | None = None, ip_address=None, user_agent=None) -> tuple[Order, bool]:
    """Place the session's cart as a dine-in order at its table. Returns
    ``(order, created)``: a resubmitted form (same ``client_token``) gets the
    order it already created, never a second one.

    The cart is claimed (emptied) *inside* the order's transaction, before
    checkout: two phones sending one shared cart at the same moment get one
    order, a crash cannot leave a sent cart behind to be sent again, and a
    refused order puts the cart back untouched. ``reviewed`` is the
    ``cart_mark`` of the page Send was pressed on: a cart changed since then is
    shown again, not sent."""
    if not client_token or len(client_token) > 64:
        raise CheckoutError({"cart": ["This order form has expired. Please review your order again."]})
    session_id, table_id = session.id, session.table_id

    def already_placed():
        return db.session.scalar(sa.select(Order).where(Order.client_token == client_token,
                                                         Order.table_session_id == session_id))

    if (existing := already_placed()) is not None:
        return existing, False
    if closed := ordering_closed(session):
        raise CheckoutError({"cart": [closed]})
    seen, cart = session.cart_json, get_cart(session)
    if not cart:
        raise CheckoutError({"cart": ["Your order is empty."]})
    if reviewed is not None and reviewed != cart_mark(session):
        raise CheckoutError({"cart": ["Your order has changed since you opened this page. "
                                      "Please check it and send it again."]})

    def audit(order):
        return record_event(AuditEvent.ORDER_CREATED, success=True, user_id=None, ip_address=ip_address,
                            user_agent=user_agent, metadata={"order_id": order.id, "total": str(order.total),
                                                             "channel": "qr", "table_id": table_id})

    db.session.rollback()          # a fresh transaction: the claim must see what others committed
    try:
        claimed = _swap_cart(session_id, seen, None)
        order = checkout(None, cart, OrderSource.DINE_IN, table_id, audit=audit,
                         table_session=session, notes=notes, client_token=client_token) if claimed else None
    except ValidationError:
        db.session.rollback()      # some refusals come before checkout writes: undo the claim
        raise
    except SQLAlchemyError:        # a deadlock or lock timeout: nothing was kept, so it is safe to try again
        db.session.rollback()
        current_app.logger.exception("QR order for table %s could not be placed", table_id)
        raise CheckoutError({"cart": ["Could not place your order. Please try again."]})
    if order is None:
        db.session.rollback()
        if (existing := already_placed()) is not None:      # the other half of a double tap won
            return existing, False
        raise CheckoutError({"cart": ["This order was just sent or changed on another phone. Please check it again."]})
    return order, True


# --- the guest's bill -----------------------------------------------------------------------------

@dataclass
class Bill:
    orders: list[Order]
    subtotal: Decimal
    discount: Decimal
    tax: Decimal
    total: Decimal
    paid: Decimal
    refunded: Decimal
    balance: Decimal
    status: str          # "unpaid" / "partly paid" / "paid" / "no orders"
    finalized: bool      # every live order completed: the bill will not change again


def session_orders(session_id: int) -> list[Order]:
    return list(db.session.scalars(sa.select(Order).where(Order.table_session_id == session_id)
                                   .options(selectinload(Order.items), selectinload(Order.ledger_entries))
                                   .order_by(Order.id)))


def build_bill(session_id: int) -> Bill:
    """Totals from the orders' own snapshots and ``amount_settled`` (the
    ledger's projection) -- never from today's menu or tax rate. Cancelled
    orders are listed but charge nothing."""
    orders = session_orders(session_id)
    live = [o for o in orders if o.status is not OrderStatus.CANCELLED]
    zero = Decimal("0.00")
    subtotal = sum((o.subtotal for o in live), zero)
    discount = sum((o.discount_amount for o in live), zero)
    tax = sum((o.tax_amount for o in live), zero)
    total = sum((o.total for o in live), zero)
    paid = sum((o.amount_settled for o in live), zero)
    refunded = -sum((e.amount for o in orders for e in o.ledger_entries if e.entry_type is LedgerEntryType.REFUND),
                    zero)
    balance = total - paid
    if not live:
        status = "no orders"
    elif balance <= 0:
        status = "paid"
    elif paid > 0:
        status = "partly paid"
    else:
        status = "unpaid"
    finalized = bool(live) and all(o.status is OrderStatus.COMPLETED for o in live)
    return Bill(orders, subtotal, discount, tax, total, paid, refunded, balance, status, finalized)


def bill_pdf(session: TableSession) -> bytes:
    """The finalized bill, drawn from the saved orders. Each order keeps its
    own bill number (the order id, owner decision D-POS-02). No tax-invoice
    wording and no PAN/VAT line until D-LEGAL-02 is answered."""
    bill = build_bill(session.id)
    restaurant = get_restaurant()
    pdf = _pdf()
    pdf.add_page()
    pdf.set_font("Helvetica", "B", 16)
    pdf.cell(0, 8, _latin1(restaurant.name), new_x="LMARGIN", new_y="NEXT", align="C")
    pdf.set_font("Helvetica", "", 9)
    for line in (restaurant.address, restaurant.phone, restaurant.email):
        if line:
            pdf.cell(0, 5, _latin1(line), new_x="LMARGIN", new_y="NEXT", align="C")
    pdf.ln(3)
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 7, _latin1(f"Bill - {session.table.label}"), new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 9)
    pdf.cell(0, 5, f"Printed {db_now():%Y-%m-%d %H:%M}", new_x="LMARGIN", new_y="NEXT")

    widths = (95, 20, 35, 35)

    def row(cells, bold=False):
        pdf.set_font("Helvetica", "B" if bold else "", 10)
        for i, (text, width) in enumerate(zip(cells, widths)):
            pdf.cell(width, 6, _latin1(str(text)), border="B" if bold else 0, align="L" if i == 0 else "R")
        pdf.ln()

    for order in bill.orders:
        pdf.ln(3)
        pdf.set_font("Helvetica", "B", 10)
        state = " (cancelled)" if order.status is OrderStatus.CANCELLED else ""
        pdf.cell(0, 6, _latin1(f"Bill no. {order.id}  -  {order.created_at:%Y-%m-%d %H:%M}{state}"),
                 new_x="LMARGIN", new_y="NEXT")
        row(("Item", "Qty", "Unit price", "Amount"), bold=True)
        for item in order.items:
            row((item.item_name_snapshot, item.quantity, money(item.unit_price_snapshot), money(item.line_total)))
        if order.discount_amount:
            row(("Discount", "", "", money(-order.discount_amount)))
        row((f"Tax ({order.tax_rate}%)", "", "", money(order.tax_amount)))
        row(("Order total", "", "", money(order.total)), bold=True)
        for entry in order.ledger_entries:
            label = {LedgerEntryType.PAYMENT: f"Payment ({entry.method.value if entry.method else ''})",
                     LedgerEntryType.REFUND: "Refund",
                     LedgerEntryType.CORRECTION: "Correction"}.get(entry.entry_type, "Adjustment")
            row((f"{label}  ref. {entry.id}", "", "", money(entry.amount)))

    pdf.ln(4)
    for label, value in (("Subtotal", bill.subtotal), ("Discounts", -bill.discount), ("Tax", bill.tax),
                         ("Grand total", bill.total), ("Paid (net of refunds)", bill.paid),
                         ("Balance due", bill.balance)):
        row((label, "", "", money(value)), bold=label in ("Grand total", "Balance due"))
    pdf.ln(2)
    pdf.set_font("Helvetica", "B", 11)
    pdf.cell(0, 7, f"Status: {bill.status.upper()}", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 8)
    pdf.multi_cell(0, 4, "Thank you. This is a copy of your bill as recorded by the restaurant.")
    return bytes(pdf.output())

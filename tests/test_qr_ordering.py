"""QR table ordering and the guest's own bill, end to end through the real
routes: scanning, ordering, POS and kitchen, payments, refunds, the PDF, and
the attempts to reach someone else's session."""

from __future__ import annotations

import re
import socket
from datetime import timedelta
from decimal import Decimal as D

import pytest
from flask import g
from werkzeug.http import parse_options_header

from app.extensions import db as _db
from app.models.audit_log import AuditEvent, AuditLog
from app.models.order import Order, OrderStatus
from app.models.restaurant_profile import RestaurantProfile
from app.models.restaurant_table import RestaurantTable, TableStatus
from app.models.table_session import TableSession
from app.services import table_qr
from app.services.orders import update_order_status
from app.services.payment_ledger import record_ledger_payment, refund_ledger_payment
from app.services.pricing import apply_discount
from app.services.tables import create_table, update_table
from tests.authz_baseline_world import build_world, sign_in

HTML = {"Accept": "text/html"}


@pytest.fixture
def w(db):
    world = build_world()
    profile = _db.session.get(RestaurantProfile, 1) or RestaurantProfile(id=1, name="Himalaya Kitchen")
    profile.qr_ordering_enabled = True
    _db.session.add(profile)
    _db.session.commit()
    return world


def _guest(app):
    return app.test_client()


def _scan(client, table):
    return client.get(f"/t/{table.qr_token}")


def _token(client, page="/t/menu"):
    return re.search(r'name="csrf_token" value="([^"]+)"', client.get(page).get_data(as_text=True)).group(1)


def _order(client, item, quantity=2, notes=None):
    form = _token(client)
    client.post("/t/cart", data={"csrf_token": form, "menu_item_id": item.id, "quantity": quantity})
    review = client.get("/t/order").get_data(as_text=True)
    client_token = re.search(r'name="client_token" value="([^"]+)"', review).group(1)
    data = {"csrf_token": form, "client_token": client_token}
    if notes:
        data["notes"] = notes
    response = client.post("/t/order", data=data)
    return response, data


def _guest_orders(table):
    _db.session.expire_all()
    return _db.session.query(Order).filter(Order.table_id == table.id, Order.table_session_id.isnot(None)).all()


def _as(client, user):
    sign_in(client, user)
    g.pop("current_user", None)


# ======================================================================================
# QR management
# ======================================================================================


def test_every_new_table_gets_a_unique_random_token(w):
    tokens = {create_table(f"Q{i}", 4).qr_token for i in range(20)} | {w.table.qr_token}
    assert len(tokens) == 21 and all(len(t) >= 32 for t in tokens)
    assert not any(t.isdigit() for t in tokens)


def test_renaming_keeps_the_qr_code(w):
    before = w.table.qr_token
    update_table(w.table, "Patio 1", 4)
    assert _db.session.get(RestaurantTable, w.table.id).qr_token == before


def test_regenerating_invalidates_the_old_code(app, w):
    old = w.table.qr_token
    table_qr.regenerate(w.table, w.accounts["admin"])
    assert w.table.qr_token != old
    assert _guest(app).get(f"/t/{old}").status_code == 404
    assert _scan(_guest(app), w.table).status_code == 302


def test_a_switched_off_code_and_an_out_of_service_table_refuse_scans(app, w):
    table_qr.set_active(w.table, False, w.accounts["admin"])
    assert _scan(_guest(app), w.table).status_code == 404
    table_qr.set_active(w.table, True, w.accounts["admin"])
    assert _scan(_guest(app), w.table).status_code == 302
    w.table.status = TableStatus.OUT_OF_SERVICE        # how a table is retired: its history stays
    _db.session.commit()
    assert _scan(_guest(app), w.table).status_code == 404


def test_generate_missing_fills_only_tables_without_a_code(w):
    w.table.qr_token = None
    _db.session.commit()
    keep = w.table_b.qr_token
    assert table_qr.generate_missing(w.accounts["admin"]) == 1
    assert w.table.qr_token and w.table_b.qr_token == keep
    assert table_qr.generate_missing(w.accounts["admin"]) == 0


def test_qr_changes_are_audited_as_table_updates(w):
    table_qr.regenerate(w.table, w.accounts["admin"])
    table_qr.set_active(w.table, False, w.accounts["admin"])
    rows = _db.session.query(AuditLog).filter_by(event_type=AuditEvent.TABLE_UPDATED).all()
    assert [r.metadata_json.count('"qr"') for r in rows] == [1, 1]
    assert all(w.table.qr_token not in (r.metadata_json or "") for r in rows)


def test_qr_downloads_are_real_png_and_pdf(app, w, client):
    _as(client, w.accounts["admin"])
    png = client.get(f"/admin/tables/{w.table.id}/qr.png")
    assert png.status_code == 200 and png.data.startswith(b"\x89PNG")
    one = client.get(f"/admin/tables/{w.table.id}/qr.pdf?download=1")
    assert one.data.startswith(b"%PDF") and "attachment" in one.headers["Content-Disposition"]
    every = client.get("/admin/tables/qr.pdf")
    assert every.data.startswith(b"%PDF") and every.data.count(b"/Type /Page\n") >= 2


def test_the_qr_code_encodes_the_lan_address_not_localhost(app, w):
    with app.test_request_context():
        app.config["TAVORA_QR_BASE_URL"] = "http://192.168.1.20/"
        try:
            assert table_qr.qr_url(w.table) == f"http://192.168.1.20/t/{w.table.qr_token}"
        finally:
            app.config["TAVORA_QR_BASE_URL"] = None
        assert table_qr.qr_url(w.table).startswith("http://") and ".local/t/" in table_qr.qr_url(w.table)


def test_staff_cannot_manage_qr_codes_or_settings(app, w, client):
    _as(client, w.accounts["staff"])
    assert client.get("/admin/tables/qr", headers=HTML).status_code == 403
    assert client.post("/admin/tables/qr/settings", data={"qr_ordering_enabled": "1"}).status_code == 403


# ======================================================================================
# Scanning and ordering
# ======================================================================================


def test_scanning_opens_the_menu_for_that_table(app, w):
    guest = _guest(app)
    response = _scan(guest, w.table)
    assert response.status_code == 302 and response.headers["Location"].endswith("/t/menu")
    cookie = response.headers["Set-Cookie"]
    assert "HttpOnly" in cookie and "SameSite=Lax" in cookie and "Path=/t" in cookie
    page = guest.get("/t/menu").get_data(as_text=True)
    assert f"You're ordering from Table {w.table.name}." in page
    assert w.item.name in page


def test_probing_tokens_is_rate_limited(app, w):
    guest = _guest(app)
    for _ in range(30):
        assert guest.get("/t/" + "z" * 32).status_code == 404
    refused = guest.get(f"/t/{w.table.qr_token}")        # even a real token, once over the limit
    assert refused.status_code == 429 and "Retry-After" in refused.headers


def test_an_unknown_token_and_ordering_switched_off_look_the_same(app, w):
    unknown = _guest(app).get("/t/" + "x" * 32)
    profile = _db.session.get(RestaurantProfile, 1)
    profile.qr_ordering_enabled = False
    _db.session.commit()
    disabled = _scan(_guest(app), w.table)
    assert unknown.status_code == disabled.status_code == 404
    assert unknown.get_data(as_text=True) == disabled.get_data(as_text=True)


def test_an_order_is_a_real_dine_in_order_at_the_scanned_table(app, w):
    guest = _guest(app)
    _scan(guest, w.table)
    response, _ = _order(guest, w.item, 2, notes="No onions")
    assert response.status_code == 302 and response.headers["Location"].endswith("/t/bill")
    (order,) = _guest_orders(w.table)
    assert order.user_id is None and order.status is OrderStatus.PENDING and order.notes == "No onions"
    assert order.items[0].unit_price_snapshot == w.item.price and order.items[0].quantity == 2
    assert order.total == order.subtotal + order.tax_amount
    assert _db.session.get(RestaurantTable, w.table.id).status is TableStatus.OCCUPIED
    audit = _db.session.query(AuditLog).filter_by(event_type=AuditEvent.ORDER_CREATED).one()
    assert '"channel": "qr"' in audit.metadata_json


def test_prices_and_table_come_from_the_server_not_the_form(app, w):
    guest = _guest(app)
    _scan(guest, w.table)
    form = _token(guest)
    guest.post("/t/cart", data={"csrf_token": form, "menu_item_id": w.item.id, "quantity": 1,
                                "price": "0.01", "table_id": w.table_b.id})
    review = guest.get("/t/order").get_data(as_text=True)
    client_token = re.search(r'name="client_token" value="([^"]+)"', review).group(1)
    guest.post("/t/order", data={"csrf_token": form, "client_token": client_token, "total": "0.01",
                                 "table_id": w.table_b.id})
    (order,) = _guest_orders(w.table)
    assert order.table_id == w.table.id and order.items[0].unit_price_snapshot == w.item.price
    assert not _guest_orders(w.table_b)


def test_a_resubmitted_order_is_not_duplicated(app, w):
    guest = _guest(app)
    _scan(guest, w.table)
    _, data = _order(guest, w.item)
    again = guest.post("/t/order", data=data)          # double tap / retry after the Wi-Fi dropped
    assert again.status_code == 302
    assert len(_guest_orders(w.table)) == 1


def test_an_unavailable_dish_is_refused_at_submission(app, w):
    guest = _guest(app)
    _scan(guest, w.table)
    form = _token(guest)
    guest.post("/t/cart", data={"csrf_token": form, "menu_item_id": w.item.id, "quantity": 1})
    w.item.is_available = False
    _db.session.commit()
    guest.post("/t/order", data={"csrf_token": form, "client_token": "c" * 32})
    assert not _guest_orders(w.table)


def test_a_reserved_or_cleaning_table_is_refused(app, w):
    guest = _guest(app)
    _scan(guest, w.table)
    w.table.status = TableStatus.CLEANING
    _db.session.commit()
    _order(guest, w.item)
    assert not _guest_orders(w.table)


def test_a_form_from_another_session_is_rejected(app, w):
    one, two = _guest(app), _guest(app)
    _scan(one, w.table)
    _scan(two, w.table)
    stolen = _token(one)
    response = two.post("/t/cart", data={"csrf_token": stolen, "menu_item_id": w.item.id, "quantity": 1})
    assert response.status_code == 400


def test_an_expired_session_shows_nothing(app, w):
    guest = _guest(app)
    _scan(guest, w.table)
    _order(guest, w.item)
    session = _db.session.query(TableSession).one()
    session.expires_at = session.expires_at - timedelta(days=1)
    _db.session.commit()
    page = guest.get("/t/bill").get_data(as_text=True)
    assert "Scan the QR code on your table" in page and "Bill no." not in page
    assert b"%PDF" not in guest.get("/t/bill.pdf").data


# ======================================================================================
# Sessions and privacy
# ======================================================================================


def test_guests_at_one_table_each_see_only_their_own_bill(app, w):
    alice, bob = _guest(app), _guest(app)
    _scan(alice, w.table)
    _scan(bob, w.table)
    _order(alice, w.item, 1, notes="alice-note")
    _order(bob, w.item, 3, notes="bob-note")
    alice_bill = alice.get("/t/bill").get_data(as_text=True)
    bob_bill = bob.get("/t/bill").get_data(as_text=True)
    assert "alice-note" in alice_bill and "bob-note" not in alice_bill
    assert "bob-note" in bob_bill and "alice-note" not in bob_bill
    assert len(_guest_orders(w.table)) == 2


def test_no_guest_page_takes_an_id_from_the_url(app):
    guest_rules = [r.rule for r in app.url_map.iter_rules() if r.endpoint.startswith("table_order.")]
    assert not [r for r in guest_rules if "<int:" in r]
    assert set(guest_rules) == set(["/t/<token>", "/t/join/<secret>", "/t/menu", "/t/cart", "/t/order",
                                          "/t/bill", "/t/bill.pdf"])


def test_a_guest_reaches_no_staff_page(app, w):
    guest = _guest(app)
    _scan(guest, w.table)
    for path in ("/staff/orders", "/staff/kitchen", "/admin/tables/qr", "/staff/orders/1/receipt"):
        assert guest.get(path, headers=HTML).status_code == 302          # to the login page


def test_the_session_secret_is_stored_only_as_a_hash(app, w):
    guest = _guest(app)
    cookie = _scan(guest, w.table).headers["Set-Cookie"].split(";")[0].split("=", 1)[1]
    row = _db.session.query(TableSession).one()
    assert cookie not in row.token_hash and len(row.token_hash) == 64


def test_shared_sessions_need_the_setting_and_the_members_link(app, w):
    alice = _guest(app)
    cookie = _scan(alice, w.table).headers["Set-Cookie"].split(";")[0].split("=", 1)[1]
    friend = _guest(app)
    assert friend.get(f"/t/join/{cookie}").status_code == 404          # sharing is off by default
    profile = _db.session.get(RestaurantProfile, 1)
    profile.qr_shared_sessions = True
    _db.session.commit()
    assert "Share this bill" in alice.get("/t/bill").get_data(as_text=True)
    assert friend.get(f"/t/join/{cookie}").status_code == 302
    _order(alice, w.item, 1, notes="shared-note")
    assert "shared-note" in friend.get("/t/bill").get_data(as_text=True)
    stranger = _guest(app)
    assert stranger.get("/t/join/" + "y" * 43).status_code == 404


# ======================================================================================
# POS, kitchen and billing
# ======================================================================================


def test_a_qr_order_reaches_the_staff_queue_and_the_kitchen(app, w, client):
    guest = _guest(app)
    _scan(guest, w.table)
    _order(guest, w.item, notes="QR-NOTE")
    (order,) = _guest_orders(w.table)
    _as(client, w.accounts["staff"])
    queue = client.get("/staff/orders", headers=HTML).get_data(as_text=True)
    assert "QR order" in queue
    assert "QR-NOTE" in client.get("/staff/kitchen", headers=HTML).get_data(as_text=True)
    detail = client.get(f"/staff/orders/{order.id}", headers=HTML)
    assert detail.status_code == 200 and "QR order" in detail.get_data(as_text=True)
    assert client.post(f"/staff/orders/{order.id}/status", data={"status": "confirmed"}).status_code == 302
    _db.session.expire_all()
    assert _db.session.get(Order, order.id).status is OrderStatus.CONFIRMED


def _bill_for(guest_client):
    return guest_client.get("/t/bill").get_data(as_text=True)


def test_the_bill_follows_discounts_payments_and_refunds(app, w):
    guest = _guest(app)
    _scan(guest, w.table)
    _order(guest, w.item, 2)
    (order,) = _guest_orders(w.table)
    admin = w.accounts["admin"]
    assert "Unpaid" in _bill_for(guest)

    apply_discount(order, "fixed", "50.00", "regular guest", admin)
    _db.session.expire_all()
    order = _db.session.get(Order, order.id)
    bill = table_qr.build_bill(_db.session.query(TableSession).one().id)
    assert bill.discount == D("50.00") and bill.total == order.total

    payment = record_ledger_payment(order, "100.00", "cash", w.accounts["staff"])
    assert "Partly paid" in _bill_for(guest)
    _db.session.expire_all()
    order = _db.session.get(Order, order.id)
    record_ledger_payment(order, str(order.total - order.amount_settled), "card", w.accounts["staff"])
    page = _bill_for(guest)
    assert "Paid" in page and "Partly" not in page

    refund_ledger_payment(payment, "40.00", "dish sent back", admin)
    bill = table_qr.build_bill(_db.session.query(TableSession).one().id)
    assert bill.refunded == D("40.00") and bill.balance == D("40.00") and bill.status == "partly paid"
    assert "Refunded" in _bill_for(guest)


def test_the_pdf_exists_only_for_a_completed_bill_and_keeps_old_prices(app, w):
    guest = _guest(app)
    _scan(guest, w.table)
    _order(guest, w.item, 1)
    (order,) = _guest_orders(w.table)
    assert guest.get("/t/bill.pdf").status_code == 404                 # not finalized yet
    staff = w.accounts["staff"]
    record_ledger_payment(order, str(order.total), "cash", staff)
    for step in (OrderStatus.CONFIRMED, OrderStatus.PREPARING, OrderStatus.READY, OrderStatus.COMPLETED):
        update_order_status(_db.session.get(Order, order.id), step, actor=staff)
    old_price = w.item.price
    w.item.price = old_price * 10                                       # a later menu price change
    _db.session.commit()

    pdf = guest.get("/t/bill.pdf")
    assert pdf.status_code == 200 and pdf.data.startswith(b"%PDF")
    assert pdf.headers["Cache-Control"] == "no-store"
    text = _pdf_text(pdf.data)
    assert f"Bill no. {order.id}" in text and f"{old_price:,.2f}" in text and f"{old_price * 10:,.2f}" not in text
    assert "PAID" in text

    profile = _db.session.get(RestaurantProfile, 1)
    profile.qr_pdf_enabled = False
    _db.session.commit()
    assert guest.get("/t/bill.pdf").status_code == 404


def _pdf_text(data: bytes) -> str:
    """The text fpdf2 wrote (uncompressed when compression is off is not
    guaranteed), via its own content streams."""
    import zlib

    chunks = []
    for stream in re.findall(rb"stream\r?\n(.*?)\r?\nendstream", data, re.S):
        try:
            chunks.append(zlib.decompress(stream))
        except zlib.error:
            chunks.append(stream)
    return b" ".join(re.findall(rb"\((.*?)\)\s*Tj", b"\n".join(chunks))).decode("latin-1")


def test_another_session_cannot_download_a_completed_bill(app, w):
    owner, other = _guest(app), _guest(app)
    _scan(owner, w.table)
    _scan(other, w.table)
    _order(owner, w.item, 1, notes="private")
    (order,) = _guest_orders(w.table)
    record_ledger_payment(order, str(order.total), "cash", w.accounts["staff"])
    for step in (OrderStatus.CONFIRMED, OrderStatus.PREPARING, OrderStatus.READY, OrderStatus.COMPLETED):
        update_order_status(_db.session.get(Order, order.id), step, actor=w.accounts["staff"])
    assert owner.get("/t/bill.pdf").status_code == 200
    assert other.get("/t/bill.pdf").status_code == 404
    assert "private" not in other.get("/t/bill").get_data(as_text=True)


def test_hiding_amounts_keeps_the_order_list(app, w):
    guest = _guest(app)
    _scan(guest, w.table)
    _order(guest, w.item, 1)
    profile = _db.session.get(RestaurantProfile, 1)
    profile.qr_bill_enabled = False
    _db.session.commit()
    page = _bill_for(guest)
    assert "Bill no." in page and "Grand total" not in page


# ======================================================================================
# Offline: the restaurant's internet is down
# ======================================================================================


@pytest.fixture
def internet_down(monkeypatch):
    real_connect, real_lookup = socket.create_connection, socket.getaddrinfo
    local = {"127.0.0.1", "localhost", "::1"}

    def connect(address, *a, **k):
        if address[0] not in local:
            raise OSError(101, "Network is unreachable")
        return real_connect(address, *a, **k)

    def lookup(host, *a, **k):
        if host not in local:
            raise socket.gaierror(11001, "getaddrinfo failed")
        return real_lookup(host, *a, **k)

    monkeypatch.setattr(socket, "create_connection", connect)
    monkeypatch.setattr(socket, "getaddrinfo", lookup)


def test_scan_order_bill_and_pdf_work_with_no_internet(app, w, internet_down):
    app.config.update(HQ_URL="https://hq.example.com", HQ_TOKEN="t")
    try:
        guest = _guest(app)
        assert _scan(guest, w.table).status_code == 302
        _order(guest, w.item, 1)
        (order,) = _guest_orders(w.table)
        record_ledger_payment(order, str(order.total), "cash", w.accounts["staff"])
        for step in (OrderStatus.CONFIRMED, OrderStatus.PREPARING, OrderStatus.READY, OrderStatus.COMPLETED):
            update_order_status(_db.session.get(Order, order.id), step, actor=w.accounts["staff"])
        assert "Paid" in _bill_for(guest)
        assert guest.get("/t/bill.pdf").data.startswith(b"%PDF")
    finally:
        app.config.update(HQ_URL=None, HQ_TOKEN=None)


def test_the_guest_flash_cookie_drops_secure_only_on_plain_http_guest_pages(app, w):
    app.config["SESSION_COOKIE_SECURE"] = True
    try:
        guest = _guest(app)
        _scan(guest, w.table)
        form = _token(guest)
        response = guest.post("/t/cart", data={"csrf_token": form, "menu_item_id": 1, "quantity": 99})
        flash_cookie = response.headers.get("Set-Cookie", "")
        assert "qj_session=" in flash_cookie and "Secure" not in flash_cookie
        login = app.test_client().get("/login")
        assert "Secure" in login.headers.get("Set-Cookie", "")
        secure = guest.post("/t/cart", base_url="https://localhost",
                            data={"csrf_token": form, "menu_item_id": 1, "quantity": 99})
        assert "Secure" in secure.headers.get("Set-Cookie", "")
    finally:
        app.config["SESSION_COOKIE_SECURE"] = False


# ======================================================================================
# Shared carts, ended visits and hostile names (2026-12-23)
# ======================================================================================


def _add(client, item, quantity):
    return client.post("/t/cart", data={"csrf_token": _token(client), "menu_item_id": item.id, "quantity": quantity})


def _finish(order, staff):
    for step in (OrderStatus.CONFIRMED, OrderStatus.PREPARING, OrderStatus.READY, OrderStatus.COMPLETED):
        update_order_status(_db.session.get(Order, order.id), step, actor=staff)


def _clear_table(table, staff):
    from app.services.tables import change_table_status

    _db.session.expire_all()
    assert table.status is TableStatus.CLEANING
    change_table_status(table, "available", actor=staff)


def _someone_else_commits(monkeypatch, name, change):
    """Run ``change`` (another phone's committed request) once, between this
    request's read of the cart and its write."""
    real, done = getattr(table_qr, name), []

    def wrapper(*args, **kwargs):
        result = real(*args, **kwargs)
        if not done:
            done.append(1)
            change()
        return result

    monkeypatch.setattr(table_qr, name, wrapper)


def test_two_members_sending_one_cart_create_one_order(app, w, monkeypatch):
    guest = _guest(app)
    _scan(guest, w.table)
    _add(guest, w.item, 2)
    session = _db.session.query(TableSession).one()
    _someone_else_commits(monkeypatch, "get_cart", lambda: table_qr.place_order(session, "phone-a"))
    with pytest.raises(table_qr.CheckoutError):
        table_qr.place_order(session, "phone-b")
    assert [o.client_token for o in _guest_orders(w.table)] == ["phone-a"]


def test_a_simultaneous_double_tap_returns_the_first_order(app, w, monkeypatch):
    guest = _guest(app)
    _scan(guest, w.table)
    _add(guest, w.item, 2)
    session = _db.session.query(TableSession).one()
    _someone_else_commits(monkeypatch, "get_cart", lambda: table_qr.place_order(session, "same"))
    order, created = table_qr.place_order(session, "same")
    assert not created and [o.id for o in _guest_orders(w.table)] == [order.id]


def test_an_edit_racing_a_sent_order_does_not_bring_its_dishes_back(app, w, monkeypatch):
    guest = _guest(app)
    _scan(guest, w.table)
    _add(guest, w.item, 2)
    session = _db.session.query(TableSession).one()
    _someone_else_commits(monkeypatch, "get_cart", lambda: table_qr.place_order(session, "sent"))
    table_qr.set_quantity(session, w.item.id + 1000, 1)
    _db.session.expire_all()
    assert table_qr.get_cart(session) == {str(w.item.id + 1000): 1}


def test_a_refused_order_keeps_the_cart_and_the_note(app, w):
    guest = _guest(app)
    _scan(guest, w.table)
    form = _token(guest)
    _add(guest, w.item, 2)
    w.table.status = TableStatus.CLEANING
    _db.session.commit()
    refused = guest.post("/t/order", data={"csrf_token": form, "client_token": "n" * 32,
                                           "notes": "peanut <allergy>"})
    page = refused.get_data(as_text=True)
    assert refused.status_code == 400 and "peanut &lt;allergy&gt;" in page and "not taking orders" in page
    _db.session.expire_all()
    assert table_qr.get_cart(_db.session.query(TableSession).one()) == {str(w.item.id): 2}


def test_clearing_the_table_ends_the_visit_but_keeps_its_bill(app, w):
    guest, staff = _guest(app), w.accounts["staff"]
    _scan(guest, w.table)
    form = _token(guest)
    _order(guest, w.item, 1)
    (order,) = _guest_orders(w.table)
    _finish(order, staff)
    _pay(order, staff)
    guest.get(f"/t/{w.table.qr_token}")                      # still at the table: the same visit
    assert f"Bill no. {order.id}" in _bill_for(guest)
    _clear_table(w.table, staff)

    assert f"Bill no. {order.id}" in _bill_for(guest)        # they can still keep their bill
    assert guest.get("/t/bill.pdf").status_code == 200
    assert "visit has ended" in guest.get("/t/menu").get_data(as_text=True)
    guest.post("/t/cart", data={"csrf_token": form, "menu_item_id": w.item.id, "quantity": 1})
    guest.post("/t/order", data={"csrf_token": form, "client_token": "z" * 32})
    assert len(_guest_orders(w.table)) == 1                  # but no longer order to it

    _scan(guest, w.table)                                    # back for dinner: a new, empty bill
    assert "Bill no." not in _bill_for(guest)
    _order(guest, w.item, 1)
    assert len(_guest_orders(w.table)) == 2


def test_freeing_a_table_does_not_end_a_visit_still_in_progress(app, w):
    from app.services.tables import change_table_status

    ordering, browsing = _guest(app), _guest(app)
    _scan(ordering, w.table)
    _scan(browsing, w.table)
    _order(ordering, w.item, 1)
    _db.session.expire_all()
    change_table_status(w.table, "available", actor=w.accounts["staff"])       # by hand, food still coming
    assert _db.session.query(TableSession).filter(TableSession.revoked_at.isnot(None)).count() == 0


@pytest.mark.parametrize("name", ["टेबल १", 'Bar "A"; x=1'])
def test_downloads_work_for_any_table_name(app, w, client, name):
    update_table(w.table, name, 4)
    guest = _guest(app)
    _scan(guest, w.table)
    _order(guest, w.item, 1)
    _finish(_guest_orders(w.table)[0], w.accounts["staff"])
    bill = guest.get("/t/bill.pdf")
    _as(client, w.accounts["admin"])
    card = client.get(f"/admin/tables/{w.table.id}/qr.png?download=1")
    for response in (bill, card):
        header = response.headers["Content-Disposition"]
        assert response.status_code == 200 and header.isascii()
        kind, options = parse_options_header(header)
        assert kind == "attachment" and set(options) == {"filename"} and name in options["filename"]


def test_guest_pages_are_never_cached(app, w):
    guest = _guest(app)
    _scan(guest, w.table)
    for page in ("/t/menu", "/t/order", "/t/bill"):
        assert guest.get(page).headers["Cache-Control"] == "no-store"


def test_a_guest_can_read_the_menu_in_nepali(app, w):
    from app.models.enums import Locale
    from app.models.menu_item import MenuItemTranslation

    _db.session.add(MenuItemTranslation(menu_item_id=w.item.id, locale=Locale.NE, name="मोमो"))
    _db.session.commit()
    guest = _guest(app)
    _scan(guest, w.table)
    assert 'href="/t/menu?lang=ne"' in guest.get("/t/menu").get_data(as_text=True)
    g.pop("locale", None)                                    # tests share one ``g`` across requests
    assert "मोमो" in guest.get("/t/menu?lang=ne").get_data(as_text=True)
    assert "मोमो" in guest.get("/t/menu").get_data(as_text=True)                # remembered


def test_staff_see_the_guests_other_orders_and_what_they_owe(app, w, client):
    guest, other = _guest(app), _guest(app)
    _scan(guest, w.table)
    _scan(other, w.table)
    _order(guest, w.item, 1)
    _order(guest, w.item, 2)
    _order(other, w.item, 5)
    first, second, stranger = _guest_orders(w.table)
    _as(client, w.accounts["staff"])
    page = client.get(f"/staff/orders/{first.id}", headers=HTML).get_data(as_text=True)
    assert "This guest&#39;s bill" in page or "This guest's bill" in page
    assert f"/staff/orders/{second.id}\"" in page and f"/staff/orders/{stranger.id}\"" not in page
    assert f"{first.total + second.total:,.2f}" in page


# ======================================================================================
# When a visit ends, and what a shared or stale page may do (review, 2026-12-23)
# ======================================================================================


def _pay(order, staff):
    _db.session.expire_all()
    order = _db.session.get(Order, order.id)
    return record_ledger_payment(order, str(order.total - order.amount_settled), "cash", staff)


def test_a_seated_guest_can_order_again_and_keeps_one_bill_until_it_is_paid(app, w, client):
    """Completed means the food is out, not that the party has gone."""
    guest, staff = _guest(app), w.accounts["staff"]
    _scan(guest, w.table)
    _order(guest, w.item, 1)
    (first,) = _guest_orders(w.table)
    _finish(first, staff)
    _db.session.expire_all()
    assert w.table.status is TableStatus.CLEANING                    # by itself: nobody left
    assert "taking orders just now" not in guest.get("/t/menu").get_data(as_text=True)
    assert _order(guest, w.item, 2)[0].status_code == 302            # dessert
    first, second = _guest_orders(w.table)
    assert w.table.status is TableStatus.OCCUPIED

    _finish(second, staff)
    _clear_table(w.table, staff)                                     # freed too early, still unpaid
    _scan(guest, w.table)
    page = _bill_for(guest)
    assert f"Bill no. {first.id}" in page and f"Bill no. {second.id}" in page
    assert _order(guest, w.item, 1)[0].status_code == 302
    third = _guest_orders(w.table)[-1]
    _as(client, staff)
    detail = client.get(f"/staff/orders/{third.id}", headers=HTML).get_data(as_text=True)
    assert f"/staff/orders/{first.id}\"" in detail                   # staff still see what is owed


def test_a_table_being_cleaned_still_refuses_a_guest_who_never_ordered(app, w):
    seated, newcomer = _guest(app), _guest(app)
    _scan(seated, w.table)
    _scan(newcomer, w.table)
    _order(seated, w.item, 1)
    _finish(_guest_orders(w.table)[0], w.accounts["staff"])
    assert "taking orders just now" in newcomer.get("/t/menu").get_data(as_text=True)
    assert _order(newcomer, w.item, 1)[0].status_code == 400


def test_a_guest_whose_only_order_was_cancelled_can_order_something_else(app, w):
    guest, staff = _guest(app), w.accounts["staff"]
    _scan(guest, w.table)
    _order(guest, w.item, 1)
    update_order_status(_guest_orders(w.table)[0], OrderStatus.CANCELLED, actor=staff)
    assert _order(guest, w.item, 2)[0].status_code == 302
    update_order_status(_guest_orders(w.table)[-1], OrderStatus.CANCELLED, actor=staff)
    _clear_table(w.table, staff)
    assert "visit has ended" not in guest.get("/t/menu").get_data(as_text=True)


@pytest.mark.parametrize("last_step", ["complete", "pay"])
def test_a_table_freed_before_the_last_step_still_ends_the_visit(app, w, last_step):
    from app.services.tables import change_table_status

    guest, staff = _guest(app), w.accounts["staff"]
    _scan(guest, w.table)
    _order(guest, w.item, 1)
    (order,) = _guest_orders(w.table)
    steps = [lambda: _pay(order, staff), lambda: _finish(order, staff)]
    if last_step == "pay":
        steps.reverse()
    steps[0]()
    _db.session.expire_all()
    change_table_status(w.table, "available", actor=staff)
    assert "visit has ended" not in guest.get("/t/menu").get_data(as_text=True)
    steps[1]()
    _db.session.expire_all()
    assert "visit has ended" in guest.get("/t/menu").get_data(as_text=True)


@pytest.mark.parametrize("next_party", ["guest", "staff", "board"])
def test_the_next_party_shuts_the_last_ones_phone_out_for_good(app, w, next_party):
    from app.services.orders import place_staff_order
    from app.services.tables import change_table_status

    gone, staff = _guest(app), w.accounts["staff"]
    _scan(gone, w.table)
    _order(gone, w.item, 1)
    (order,) = _guest_orders(w.table)
    payment = _pay(order, staff)
    _finish(order, staff)
    refund_ledger_payment(payment, "10.00", "cold soup", w.accounts["admin"])  # settled all the same
    _clear_table(w.table, staff)
    if next_party == "guest":
        newcomer = _guest(app)
        _scan(newcomer, w.table)
        _order(newcomer, w.item, 1)
    elif next_party == "staff":
        place_staff_order(staff, {str(w.item.id): 1}, "dine_in", w.table.id)
    else:
        change_table_status(w.table, "occupied", actor=staff)
    _db.session.expire_all()
    assert w.table.status is TableStatus.OCCUPIED                    # no longer free: must be remembered
    assert "visit has ended" in gone.get("/t/menu").get_data(as_text=True)
    ended = _db.session.query(TableSession).filter(TableSession.revoked_at.isnot(None)).all()
    assert [s.id for s in ended] == [order.table_session_id]


def test_a_stale_page_does_not_overwrite_the_other_phones_quantity(app, w):
    guest = _guest(app)
    _scan(guest, w.table)
    form = _token(guest)
    _add(guest, w.item, 3)                                           # the other phone
    tap = {"csrf_token": form, "menu_item_id": w.item.id, "quantity": 1, "was": 0}   # still showing "Add"
    page = guest.post("/t/cart", data=tap, follow_redirects=True).get_data(as_text=True)
    assert "changed on another phone" in page and 'name="was" value="3"' in page
    session = _db.session.query(TableSession).one()
    assert table_qr.get_cart(session) == {str(w.item.id): 3}
    guest.post("/t/cart", data={**tap, "quantity": 4, "was": 3})
    _db.session.expire_all()
    assert table_qr.get_cart(session) == {str(w.item.id): 4}


def test_only_the_cart_the_guest_reviewed_is_sent(app, w):
    guest = _guest(app)
    _scan(guest, w.table)
    form = _token(guest)
    _add(guest, w.item, 1)
    mark = re.search(r'name="cart_mark" value="([^"]+)"', guest.get("/t/order").get_data(as_text=True)).group(1)
    _add(guest, w.item, 9)                                           # someone else at the table
    send = {"csrf_token": form, "client_token": "r" * 32, "cart_mark": mark, "notes": "no nuts"}
    refused = guest.post("/t/order", data=send)
    page = refused.get_data(as_text=True)
    assert refused.status_code == 400 and "has changed since" in page and "no nuts" in page
    assert not _guest_orders(w.table)
    fresh = re.search(r'name="cart_mark" value="([^"]+)"', page).group(1)
    assert guest.post("/t/order", data={**send, "cart_mark": fresh}).status_code == 302
    assert _guest_orders(w.table)[0].items[0].quantity == 9


def test_a_database_deadlock_keeps_the_cart_and_the_note(app, w, monkeypatch):
    from sqlalchemy.exc import OperationalError

    guest = _guest(app)
    _scan(guest, w.table)
    form = _token(guest)
    _add(guest, w.item, 2)

    def deadlock(*args, **kwargs):
        raise OperationalError("UPDATE", {}, Exception(1213, "Deadlock found"))

    send = {"csrf_token": form, "client_token": "d" * 32, "notes": "no nuts"}
    with monkeypatch.context() as patch:
        patch.setattr("app.services.orders._lock_table_for_guest", deadlock)
        refused = guest.post("/t/order", data=send)
    assert refused.status_code == 400 and "no nuts" in refused.get_data(as_text=True)
    assert guest.post("/t/order", data=send).status_code == 302
    assert _guest_orders(w.table)[0].items[0].quantity == 2


def test_the_order_limit_keeps_the_note(app, w):
    guest = _guest(app)
    _scan(guest, w.table)
    form = _token(guest)
    for _ in range(8):
        guest.post("/t/order", data={"csrf_token": form, "client_token": "x"})
    _add(guest, w.item, 1)
    limited = guest.post("/t/order", data={"csrf_token": form, "client_token": "y", "notes": "no nuts"})
    assert limited.status_code == 429 and "Retry-After" in limited.headers
    assert "no nuts" in limited.get_data(as_text=True) and not _guest_orders(w.table)

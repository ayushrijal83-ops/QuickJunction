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
    bill = table_qr.build_bill(_db.session.query(TableSession).one())
    assert bill.discount == D("50.00") and bill.total == order.total

    payment = record_ledger_payment(order, "100.00", "cash", w.accounts["staff"])
    assert "Partly paid" in _bill_for(guest)
    _db.session.expire_all()
    order = _db.session.get(Order, order.id)
    record_ledger_payment(order, str(order.total - order.amount_settled), "card", w.accounts["staff"])
    page = _bill_for(guest)
    assert "Paid" in page and "Partly" not in page

    refund_ledger_payment(payment, "40.00", "dish sent back", admin)
    bill = table_qr.build_bill(_db.session.query(TableSession).one())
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

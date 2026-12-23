"""The QR guest pages in a real browser: ``static/js/table_order.js`` and what
it promises (no tap lost, Send waits for the taps before it, an order is never
sent twice, a dead Wi-Fi says so), plus the page working without the script.

Needs ``requirements-browser.txt`` and Google Chrome; skips without them. The
CI job ``test-browser`` has both and fails if anything here is skipped."""

from __future__ import annotations

import re
import threading
import time

import pytest

playwright_api = pytest.importorskip("playwright.sync_api", reason="needs requirements-browser.txt")

from werkzeug.serving import make_server

from app import create_app
from app.extensions import db as _db
from app.models.menu_item import MenuItem
from app.models.order import Order
from app.models.restaurant_profile import RestaurantProfile
from app.models.restaurant_table import RestaurantTable, TableStatus
from app.models.table_session import TableSession
from app.services import table_qr
from config import TestingConfig
from tests.authz_baseline_world import build_world

expect = playwright_api.expect


@pytest.fixture(scope="module")
def chrome():
    with playwright_api.sync_playwright() as p:
        try:
            browser = p.chromium.launch(channel="chrome")
        except playwright_api.Error as exc:
            pytest.skip(f"Google Chrome is not installed: {exc.message.splitlines()[0]}")
        yield browser
        browser.close()


class Site:
    """The app on a real port, on its own SQLite file: the server's threads
    and the test cannot share the suite's in-memory connection."""

    def __init__(self, app, url, token, table_id):
        self.app, self.url, self.token, self.table_id = app, url, token, table_id

    def cart(self):
        with self.app.app_context():
            names = {str(i.id): i.name for i in _db.session.query(MenuItem)}
            session = _db.session.query(TableSession).order_by(TableSession.id.desc()).first()
            return {names[k]: v for k, v in table_qr.get_cart(session).items()}

    def orders(self):
        with self.app.app_context():
            return [{i.item_name_snapshot: i.quantity for i in o.items}
                    for o in _db.session.query(Order).filter(Order.table_session_id.isnot(None))]

    def set_table(self, status):
        with self.app.app_context():
            _db.session.get(RestaurantTable, self.table_id).status = status
            _db.session.commit()


@pytest.fixture
def site(tmp_path, monkeypatch):
    monkeypatch.setattr(TestingConfig, "SQLALCHEMY_DATABASE_URI", f"sqlite:///{(tmp_path / 'browser.db').as_posix()}")
    app = create_app("testing")
    with app.app_context():
        _db.create_all()
        world = build_world()
        profile = _db.session.get(RestaurantProfile, 1) or RestaurantProfile(id=1)
        profile.name = "Himalaya Kitchen and Family Restaurant"        # long on purpose
        profile.qr_ordering_enabled = True
        _db.session.add(profile)
        world.item.name = "Momo"
        columns = {c.key: getattr(world.item, c.key) for c in MenuItem.__table__.columns
                   if c.key not in ("id", "name", "created_at", "updated_at")}
        _db.session.add(MenuItem(name="Thukpa", **columns))
        _db.session.commit()
        token, table_id = world.table.qr_token, world.table.id
    server = make_server("127.0.0.1", 0, app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield Site(app, f"http://127.0.0.1:{server.server_port}", token, table_id)
    server.shutdown()
    server.server_close()
    with app.app_context():
        _db.session.remove()
        _db.engine.dispose()


@pytest.fixture
def phone(chrome, site):
    context = chrome.new_context(base_url=site.url, viewport={"width": 320, "height": 640}, is_mobile=True,
                                 has_touch=True)
    context.set_default_timeout(10_000)
    page = context.new_page()
    page.goto(f"/t/{site.token}")
    yield page
    context.close()


def _more(page, dish):
    return page.locator(".qj-guest-dish", has_text=dish).locator('[data-step="more"]')


def _slow_cart(page, seconds=0.5):
    def handle(route):
        time.sleep(seconds)
        route.continue_()
    page.route("**/t/cart", handle)


def _tap_all(page, *selectors):
    """Real taps wait for each other; a guest's thumbs do not."""
    page.evaluate("selectors => selectors.forEach(s => document.querySelector(s).click())", list(selectors))


def _step(page, dish):
    item = _more(page, dish).locator("xpath=ancestor::form").locator('[name="menu_item_id"]').get_attribute("value")
    return f'form:has([name="menu_item_id"][value="{item}"]) [data-step="more"]'


def test_quick_taps_on_two_dishes_both_count(site, phone):
    phone.goto("/t/menu")
    _slow_cart(phone)
    momo, thukpa = _step(phone, "Momo"), _step(phone, "Thukpa")
    _tap_all(phone, momo, thukpa, momo)
    expect(phone.locator("#guest-order-tab .qj-count")).to_have_text(re.compile("3"))
    assert site.cart() == {"Momo": 2, "Thukpa": 1}


def test_send_waits_for_the_tap_before_it(site, phone):
    phone.goto("/t/menu")
    _more(phone, "Momo").click()
    expect(phone.locator("#guest-order-tab .qj-count")).to_have_text(re.compile("1"))
    phone.goto("/t/order")
    _slow_cart(phone)
    _tap_all(phone, "#guest-lines [data-step=more]", "#guest-send button")
    phone.wait_for_url("**/t/bill")
    assert site.orders() == [{"Momo": 2}]


def test_an_error_after_a_refused_order_does_not_send_it_again(site, phone):
    phone.goto("/t/menu")
    _more(phone, "Momo").click()
    expect(phone.locator("#guest-order-tab .qj-count")).to_have_text(re.compile("1"))
    phone.goto("/t/order")
    site.set_table(TableStatus.CLEANING)
    phone.locator("#guest-send button").click()
    expect(phone.locator("body")).to_contain_text("not taking orders right now")
    site.set_table(TableStatus.OCCUPIED)                  # from here a repeat would succeed
    sent = []
    phone.on("request", lambda r: sent.append((r.method, r.url.replace(site.url, ""))))
    phone.route("**/t/cart", lambda route: route.fulfill(status=500, body="broken"))
    with phone.expect_navigation():
        phone.locator("#guest-lines [data-step=more]").click()
    assert ("GET", "/t/order") in sent and ("POST", "/t/order") not in sent
    assert site.orders() == [] and site.cart() == {"Momo": 1}


def test_a_lost_connection_is_said_and_the_next_tap_works(site, phone):
    phone.goto("/t/menu")
    phone.route("**/t/cart", lambda route: route.abort())
    _more(phone, "Momo").click()
    expect(phone.locator("#guest-offline")).to_be_visible()
    phone.unroute("**/t/cart")
    _more(phone, "Momo").click()
    expect(phone.locator("#guest-order-tab .qj-count")).to_have_text(re.compile("1"))
    expect(phone.locator("#guest-offline")).to_have_count(0)
    assert site.cart() == {"Momo": 1}


def test_a_message_added_by_the_script_goes_away(site, phone):
    phone.goto("/t/menu")
    phone.evaluate("s => { const b = document.querySelector(s); b.value = '99'; b.click(); }", _step(phone, "Momo"))
    expect(phone.locator(".qj-toast")).to_have_count(1)
    expect(phone.locator(".qj-toast")).to_have_count(0, timeout=15_000)
    assert site.cart() == {}


@pytest.mark.parametrize("language", ["en", "ne"])
def test_a_long_restaurant_name_fits_a_small_phone(phone, language):
    for path in ("/t/menu", "/t/order", "/t/bill"):
        phone.goto(f"{path}?lang={language}")
        assert phone.evaluate("document.documentElement.scrollWidth") <= 320, path


def test_ordering_works_without_the_script(chrome, site):
    context = chrome.new_context(base_url=site.url, java_script_enabled=False)
    page = context.new_page()
    page.goto(f"/t/{site.token}")
    page.goto("/t/menu")
    _more(page, "Momo").click()
    page.goto("/t/order")
    page.locator("#guest-send button").click()
    page.wait_for_url("**/t/bill")
    assert site.orders() == [{"Momo": 1}]
    context.close()

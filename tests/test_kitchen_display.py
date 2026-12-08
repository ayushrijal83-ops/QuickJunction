"""DC4 — the kitchen display: automatic refresh (KITCHEN-003), the new-order
alert (KITCHEN-004), notes on a ticket (KITCHEN-005) and a layout a wall
screen can be read from (KITCHEN-007).

KITCHEN-001/002 (the queue itself, the timestamps and the stats) are
verified complete and are not re-tested here; what this module adds is the
behaviour DC4 introduced, plus the two items that existed with no test.
"""

from __future__ import annotations

import re

import pytest
from flask import g

from app.extensions import db as _db
from app.models.order import OrderStatus
from app.services.orders import set_item_notes, set_order_notes, update_order_status
from tests.authz_baseline_world import build_world, sign_in

HTML = {"Accept": "text/html"}


@pytest.fixture
def w(db):
    return build_world()


def _board(client, user):
    sign_in(client, user)
    g.pop("current_user", None)
    response = client.get("/staff/kitchen", headers=HTML)
    assert response.status_code == 200
    return response.get_data(as_text=True)


# --- KITCHEN-003: automatic refresh ----------------------------------------------------


def test_the_board_refreshes_itself(w, client):
    """Previously implemented with no test at all."""
    page = _board(client, w.accounts["staff"])
    assert '<meta http-equiv="refresh" content="30">' in page


def test_the_refresh_needs_no_javascript(w, client):
    """A meta refresh, not a script: a kitchen display with scripting off,
    or a failed asset fetch, still follows the floor. (The head does carry
    the theme script, which is unrelated and equally optional.)"""
    page = _board(client, w.accounts["staff"])
    head = page.split("</head>", 1)[0]
    assert '<meta http-equiv="refresh" content="30">' in head
    body = page.split("<body", 1)[1]
    assert "location.reload" not in body and "setTimeout" not in body   # nothing scripts the reload


# --- KITCHEN-004: the new-order alert --------------------------------------------------


def test_a_new_order_is_announced_not_merely_listed(w, client):
    page = _board(client, w.accounts["staff"])
    assert "qj-kitchen-alert" in page
    assert re.search(r"<strong>\d+ new orders?</strong>", page)
    assert "waiting to be confirmed" in page


def test_the_alert_counts_only_unconfirmed_orders(w, client):
    import re as _re

    staff = w.accounts["staff"]
    before = _board(client, staff)
    waiting = int(_re.search(r"<strong>(\d+) new orders?</strong>", before).group(1))
    assert waiting >= 2                              # the world places several pending orders

    update_order_status(w.order, OrderStatus.CONFIRMED, actor=staff)

    after = _board(client, staff)
    assert f"<strong>{waiting - 1} new order" in after
    assert f"<strong>{waiting} new order" not in after


def test_the_alert_disappears_when_everything_is_confirmed(w, client):
    staff = w.accounts["staff"]
    for order in (w.order, w.order_b, w.paid_order):
        update_order_status(order, OrderStatus.CONFIRMED, actor=staff)
    page = _board(client, staff)
    assert "qj-kitchen-alert" not in page
    assert "new order" not in page


def test_the_alert_says_how_long_the_oldest_has_waited(w, client):
    page = _board(client, w.accounts["staff"])
    assert "oldest" in page and "min" in page


def test_the_count_is_in_the_page_title_too(w, client):
    """So the alert is visible when the board is not the foreground window."""
    page = _board(client, w.accounts["staff"])
    assert re.search(r"<title>\(\d+\) Kitchen", page)


def test_the_title_has_no_count_when_nothing_is_waiting(w, client):
    staff = w.accounts["staff"]
    for order in (w.order, w.order_b, w.paid_order):
        update_order_status(order, OrderStatus.CONFIRMED, actor=staff)
    page = _board(client, staff)
    assert "<title>Kitchen" in page


def test_the_alert_carries_its_count_for_the_flash_enhancement(w, client):
    page = _board(client, w.accounts["staff"])
    assert re.search(r'data-new-count="\d+"', page)
    assert "js/kitchen.js" in page


def test_the_board_has_no_inline_script(w, client):
    """The CSP is script-src 'self' (app/utils/headers.py): an inline
    handler would be silently blocked."""
    page = _board(client, w.accounts["staff"])
    assert "onclick=" not in page and "onload=" not in page


def test_the_alert_is_gated_like_the_board(w, client):
    sign_in(client, w.accounts["customer"])
    g.pop("current_user", None)
    assert client.get("/staff/kitchen", headers=HTML).status_code == 403


# --- KITCHEN-005: notes on a ticket ----------------------------------------------------


def test_an_order_note_is_prominent_on_the_ticket(w, client):
    staff = w.accounts["staff"]
    set_order_notes(w.order, "SEVERE NUT ALLERGY", actor=staff)
    page = _board(client, staff)
    assert "SEVERE NUT ALLERGY" in page
    assert "qj-kot__note" in page


def test_an_item_note_sits_with_its_dish(w, client):
    staff = w.accounts["staff"]
    set_item_notes(w.order.items[0], "no chilli", actor=staff)
    page = _board(client, staff)
    assert "no chilli" in page and "qj-kot__item-note" in page


def test_a_note_is_escaped_on_the_board(w, client):
    set_order_notes(w.order, "<img src=x onerror=alert(1)>", actor=w.accounts["staff"])
    page = _board(client, w.accounts["staff"])
    assert "<img src=x" not in page
    assert "&lt;img" in page


def test_a_ticket_edited_after_it_was_placed_is_flagged(w, client):
    """POS-005 + KITCHEN-005: the cook may already have started it."""
    from app.services.orders import add_order_item

    staff = w.accounts["staff"]
    update_order_status(w.order, OrderStatus.CONFIRMED, actor=staff)
    add_order_item(w.order, w.item.id, 1, actor=staff)
    page = _board(client, staff)
    assert "Items changed" in page
    assert "qj-kot__note--changed" in page


def test_an_untouched_ticket_is_not_flagged(w, client):
    page = _board(client, w.accounts["staff"])
    assert "Items changed" not in page


# --- KITCHEN-007: readable on a wall screen --------------------------------------------


def test_the_board_still_shows_no_customer_data(w, client):
    """The layout changes must not have leaked anything: a kitchen screen is
    visible to everyone in the room."""
    page = _board(client, w.accounts["staff"])
    assert w.accounts["customer"].email not in page
    assert w.accounts["customer"].username not in page


def test_the_wall_display_styles_are_present(w, client):
    """The ticket, alert and note classes the wall-screen stylesheet sizes.
    A layout check at a real display size is a device test and is recorded
    as such -- this pins that the markup the stylesheet targets is there."""
    from pathlib import Path

    page = _board(client, w.accounts["staff"])
    for marker in ("qj-kot", "qj-kitchen-head", "qj-kitchen-alert"):
        assert marker in page, marker
    css = Path(__file__).resolve().parents[1].joinpath("app/static/css/app.css").read_text(encoding="utf-8")
    for marker in (".qj-kot", ".qj-kitchen-alert"):
        assert marker in css, marker


def test_the_board_renders_its_columns_oldest_first(w, client):
    """KITCHEN-001's guarantee, re-checked after the DC4 markup changes."""
    page = _board(client, w.accounts["staff"])
    first, second = page.index(f"#{w.order.id}"), page.index(f"#{w.order_b.id}")
    assert first < second

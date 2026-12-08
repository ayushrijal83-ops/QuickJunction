"""DC7 — inventory: the paged movement history (INV-003), the usage report
(INV-006), and the Manager/adjustment authorization fix.

The authorization fix is the part worth reading first: the detail page used
to decide who may record an ADJUSTMENT with ``role == Role.ADMIN``, a
legacy global-role test from before membership authorization. Owner, Admin
**and Manager** all hold ``INVENTORY_ADJUST``, and ``record_movement`` has
always enforced that permission — so a Manager was offered no adjustment
option although the service would have accepted one from them. The service
was right; only the page was wrong.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal as D

import pytest
from flask import g

from app.extensions import db as _db
from app.models.ingredient import Ingredient
from app.models.order import OrderStatus
from app.models.user import Role
from app.models.stock_movement import MovementType, StockMovement
from app.services.inventory import (
    build_inventory_report,
    coerce_movement_type,
    history_page,
    record_movement,
)
from app.services.orders import update_order_status
from app.services.sales import db_today
from app.utils.permissions import Permission, PermissionDenied
from tests.authz_baseline_world import build_world, sign_in

HTML = {"Accept": "text/html"}


@pytest.fixture
def w(db):
    return build_world()


def _as(client, user):
    sign_in(client, user)
    g.pop("current_user", None)


def _page(client, user, path):
    _as(client, user)
    response = client.get(path, headers=HTML)
    assert response.status_code == 200, (path, response.status_code)
    return response.get_data(as_text=True)


@pytest.fixture
def manager(w):
    """The baseline world has no Manager, so make one the way the product
    does -- through the workforce process (AUTH-016), with the Admin as the
    actor, rather than by writing a membership row by hand."""
    from app.services.workforce import change_role

    change_role(w.target_staff, Role.MANAGER.value, actor=w.accounts["admin"])
    _db.session.refresh(w.target_staff)
    return w.target_staff


@pytest.fixture
def with_recipe(w):
    """Link the ingredient to the dish, so completing an order actually
    consumes stock (INV-004). The baseline world has no recipe, so without
    this an order completes and moves nothing."""
    from app.services.inventory import add_to_recipe

    add_to_recipe(w.item, w.ingredient, "0.500", actor=w.accounts["admin"])
    _db.session.commit()
    return w


def _movements(w, count, movement_type=MovementType.PURCHASE):
    admin = w.accounts["admin"]
    for n in range(count):
        record_movement(w.ingredient, movement_type.value, "1.000", f"batch {n}", admin)
    return count


# ======================================================================================
# The authorization fix: a Manager holds INVENTORY_ADJUST
# ======================================================================================


def test_a_manager_holds_the_adjust_permission(w, manager):
    """The premise of the fix, stated as a fact about the policy."""
    from app.services.access import holds

    assert holds(manager, Permission.INVENTORY_ADJUST) is True
    assert holds(w.accounts["admin"], Permission.INVENTORY_ADJUST) is True
    assert holds(w.accounts["staff"], Permission.INVENTORY_ADJUST) is False


def test_the_service_accepts_an_adjustment_from_a_manager(w, manager):
    """It always did -- this pins it so the page and the service cannot
    drift apart again."""
    before = w.ingredient.current_quantity
    record_movement(w.ingredient, "adjustment", "-2.000", "stocktake correction", manager)
    _db.session.refresh(w.ingredient)
    assert w.ingredient.current_quantity == before - D("2.000")


def _recordable_types(page):
    """The movement types the record form offers, as distinct from the ones
    the history filter lists -- the filter necessarily names every type
    that can appear in history, including ones this person may not record."""
    form = page.split("/movement\"", 1)[1].split("</form>", 1)[0]
    return [value for value in ("purchase", "restock", "waste", "adjustment")
            if f'value="{value}"' in form]


def test_a_manager_is_now_offered_the_adjustment_option(w, client, manager):
    """The regression this fix closes: a Manager saw no adjustment option
    although the service would have accepted one."""
    page = _page(client, manager, f"/staff/inventory/{w.ingredient.id}")
    assert "adjustment" in _recordable_types(page)


def test_staff_are_still_not_offered_it(w, client):
    page = _page(client, w.accounts["staff"], f"/staff/inventory/{w.ingredient.id}")
    offered = _recordable_types(page)
    assert "adjustment" not in offered
    assert "purchase" in offered                 # but the ordinary movements remain


def test_the_service_still_refuses_an_adjustment_from_staff(w):
    """The page is a convenience; the service is the gate."""
    with pytest.raises(PermissionDenied):
        record_movement(w.ingredient, "adjustment", "-1.000", "nope", w.accounts["staff"])


def test_staff_may_still_record_an_ordinary_movement(w):
    before = w.ingredient.current_quantity
    record_movement(w.ingredient, "waste", "1.000", "dropped a tray", w.accounts["staff"])
    _db.session.refresh(w.ingredient)
    assert w.ingredient.current_quantity == before - D("1.000")


# ======================================================================================
# INV-003 — the movement history
# ======================================================================================


def test_the_history_is_paged(w):
    _movements(w, 5)
    page = history_page(w.ingredient, 1, page_size=2)
    assert len(page.rows) == 2 and page.has_next is True
    assert page.first_index == 1 and page.last_index == 2


def test_every_movement_is_reachable_through_the_pager(w):
    """The point of INV-003: stock history is what you go back to when
    something has gone wrong, and the old 200-row cap hid the rest."""
    _movements(w, 7)
    all_ids = {m.id for m in _db.session.query(StockMovement).filter_by(ingredient_id=w.ingredient.id)}
    seen, number = set(), 1
    while True:
        page = history_page(w.ingredient, number, page_size=2)
        seen |= {m.id for m in page.rows}
        if not page.has_next:
            break
        number += 1
    assert seen == all_ids


def test_the_history_is_newest_first(w):
    _movements(w, 3)
    rows = history_page(w.ingredient, 1).rows
    assert [r.id for r in rows] == sorted((r.id for r in rows), reverse=True)


def test_the_history_shows_only_that_ingredient(w):
    _movements(w, 2)
    other = Ingredient(name="Unrelated", unit=w.ingredient.unit, current_quantity=D("0"),
                       minimum_quantity=D("0"))
    _db.session.add(other)
    _db.session.commit()
    record_movement(other, "purchase", "5.000", "x", w.accounts["admin"])

    rows = history_page(w.ingredient, 1).rows
    assert all(m.ingredient_id == w.ingredient.id for m in rows)


def test_the_history_can_be_filtered_by_type(w):
    _movements(w, 2, MovementType.PURCHASE)
    _movements(w, 1, MovementType.WASTE)
    wasted = history_page(w.ingredient, 1, movement_type=MovementType.WASTE)
    assert [m.movement_type for m in wasted.rows] == [MovementType.WASTE]


@pytest.mark.parametrize("raw, expected", [
    ("purchase", MovementType.PURCHASE), ("waste", MovementType.WASTE),
    ("", None), (None, None), ("nonsense", None), ("'; DROP TABLE stock_movements; --", None),
])
def test_a_movement_type_from_a_query_string_is_allow_listed(raw, expected):
    assert coerce_movement_type(raw) == expected


def test_the_detail_page_renders_the_filter_and_the_pager_controls(w, client):
    _movements(w, 3)
    page = _page(client, w.accounts["admin"], f"/staff/inventory/{w.ingredient.id}")
    assert 'name="type"' in page
    assert "Movement history" in page


def test_the_detail_page_honours_the_type_filter(w, client):
    _movements(w, 2, MovementType.PURCHASE)
    record_movement(w.ingredient, "waste", "1.000", "spoiled in the heat", w.accounts["admin"])

    page = _page(client, w.accounts["admin"], f"/staff/inventory/{w.ingredient.id}?type=waste")

    assert "spoiled in the heat" in page
    assert "batch 0" not in page                 # the purchases are filtered out


def test_the_detail_page_survives_a_bad_page_number(w, client):
    page = _page(client, w.accounts["admin"], f"/staff/inventory/{w.ingredient.id}?page=nonsense")
    assert "Movement history" in page


def test_a_note_on_a_movement_is_escaped(w, client):
    record_movement(w.ingredient, "waste", "1.000", "<script>alert(1)</script>", w.accounts["admin"])
    page = _page(client, w.accounts["admin"], f"/staff/inventory/{w.ingredient.id}")
    assert "<script>alert(1)</script>" not in page
    assert "&lt;script&gt;" in page


def test_the_history_stays_behind_the_inventory_permission(w, client):
    _as(client, w.accounts["customer"])
    assert client.get(f"/staff/inventory/{w.ingredient.id}", headers=HTML).status_code == 403


# ======================================================================================
# INV-006 — the inventory and usage report
# ======================================================================================


def test_consumption_comes_from_completed_orders(w, with_recipe):
    """INV-004 deducts at completion; the report reads those same rows."""
    staff = w.accounts["staff"]
    for step in (OrderStatus.CONFIRMED, OrderStatus.PREPARING, OrderStatus.READY, OrderStatus.COMPLETED):
        update_order_status(w.order, step, actor=staff)

    today = db_today()
    report = build_inventory_report(today, today, "Today")
    row = next(r for r in report.rows if r.ingredient.id == w.ingredient.id)
    assert row.consumed > 0
    assert row.movements >= 1


def test_wastage_purchases_and_corrections_are_reported_separately(w):
    admin = w.accounts["admin"]
    record_movement(w.ingredient, "purchase", "10.000", "delivery", admin)
    record_movement(w.ingredient, "waste", "2.000", "spoiled", admin)
    record_movement(w.ingredient, "adjustment", "-1.000", "stocktake", admin)

    today = db_today()
    row = next(r for r in build_inventory_report(today, today, "Today").rows
               if r.ingredient.id == w.ingredient.id)

    assert row.purchased == D("10.000")
    assert row.wasted == D("2.000")              # reported positive, stored negative
    assert row.adjusted == D("-1.000")           # a correction keeps its sign


def test_the_waste_share_is_relative_to_what_left_the_shelf(w, with_recipe):
    """2 kg wasted means nothing until you know whether 3 kg or 300 kg went
    out, so the report gives the proportion."""
    admin = w.accounts["admin"]
    record_movement(w.ingredient, "purchase", "100.000", "delivery", admin)
    record_movement(w.ingredient, "waste", "25.000", "freezer failure", admin)

    today = db_today()
    row = next(r for r in build_inventory_report(today, today, "Today").rows
               if r.ingredient.id == w.ingredient.id)

    assert row.wasted == D("25.000") and row.consumed == D("0")
    assert row.wastage_share == D("100.0")       # nothing was consumed, so all of it

    staff = w.accounts["staff"]
    for step in (OrderStatus.CONFIRMED, OrderStatus.PREPARING, OrderStatus.READY, OrderStatus.COMPLETED):
        update_order_status(w.order, step, actor=staff)
    row = next(r for r in build_inventory_report(today, today, "Today").rows
               if r.ingredient.id == w.ingredient.id)
    assert row.wastage_share < D("100.0")        # consumption dilutes it


def test_an_ingredient_with_no_movements_still_appears_with_zeros(w):
    """An owner comparing ingredients needs the quiet ones in the list, not
    missing from it."""
    quiet = Ingredient(name="Saffron", unit=w.ingredient.unit, current_quantity=D("1"),
                       minimum_quantity=D("0"))
    _db.session.add(quiet)
    _db.session.commit()

    today = db_today()
    row = next(r for r in build_inventory_report(today, today, "Today").rows
               if r.ingredient.id == quiet.id)
    assert row.consumed == D("0") and row.wasted == D("0") and row.movements == 0
    assert row.wastage_share == D("0.0")         # never a division by zero


def test_the_busiest_ingredient_comes_first(w):
    admin = w.accounts["admin"]
    # "Basmati rice", not "Rice": the world's own ingredient is named "rice",
    # and ``ingredients.name`` is unique. On SQLite "Rice" and "rice" are two
    # different names (byte comparison), but on MySQL they are the *same*
    # name under its default case-insensitive collation, so this test used to
    # fail with a duplicate-key error the first time it ran there. The
    # assertion is about ordering by activity, not about letter case, so the
    # second ingredient is given a genuinely different name. The underlying
    # engine divergence is recorded as a known issue -- it is a product
    # question (is "Rice" the same ingredient as "rice"?), not a test detail.
    busy = Ingredient(name="Basmati rice", unit=w.ingredient.unit, current_quantity=D("50"),
                      minimum_quantity=D("0"))
    _db.session.add(busy)
    _db.session.commit()
    record_movement(busy, "waste", "40.000", "flood", admin)
    record_movement(w.ingredient, "waste", "1.000", "minor", admin)

    today = db_today()
    rows = build_inventory_report(today, today, "Today").rows
    assert rows[0].ingredient.id == busy.id


def test_a_period_with_nothing_in_it_reports_zeros(w):
    report = build_inventory_report(date(2001, 1, 1), date(2001, 1, 2), "Long ago")
    assert all(r.consumed == 0 and r.wasted == 0 and r.movements == 0 for r in report.rows)


def test_movements_outside_the_range_are_excluded(w):
    admin = w.accounts["admin"]
    record_movement(w.ingredient, "waste", "3.000", "today", admin)
    yesterday = db_today() - timedelta(days=1)

    report = build_inventory_report(yesterday, yesterday, "Yesterday")
    row = next(r for r in report.rows if r.ingredient.id == w.ingredient.id)
    assert row.wasted == D("0")


def test_low_stock_uses_the_models_own_rule(w):
    """The report must not re-state the low-stock threshold in a second
    place, or the two will disagree."""
    w.ingredient.minimum_quantity = w.ingredient.current_quantity + D("1")
    _db.session.commit()

    today = db_today()
    report = build_inventory_report(today, today, "Today")
    assert w.ingredient.is_low is True
    assert w.ingredient.id in {i.id for i in report.below_minimum}


def test_the_report_names_no_money(w, client):
    """Valuing stock needs a costing method (D-INV-01, undecided) and
    per-purchase prices the application does not record (#36). A report
    that invented a value would be worse than one that declines to."""
    admin = w.accounts["admin"]
    record_movement(w.ingredient, "purchase", "10.000", "delivery", admin)

    page = _page(client, admin, "/admin/reports/inventory")

    assert "Ingredient usage" in page
    assert "stock is not valued" in page
    for token in ("Rs.", "NPR", "Value", "Cost"):
        assert token not in page.split("Ingredient usage")[1], token


def test_the_report_page_shows_usage_and_the_low_stock_warning(w, client):
    admin = w.accounts["admin"]
    record_movement(w.ingredient, "waste", "2.000", "spoiled", admin)
    w.ingredient.minimum_quantity = w.ingredient.current_quantity + D("1")
    _db.session.commit()

    page = _page(client, admin, "/admin/reports/inventory")

    assert "Waste share" in page and "Consumed" in page
    assert "at or below the minimum" in page
    assert w.ingredient.name in page


def test_the_report_keeps_its_range_and_links_to_the_others(w, client):
    page = _page(client, w.accounts["admin"], "/admin/reports/inventory?range=today")
    assert 'aria-current="page"' in page
    assert "range=today" in page


def test_a_bad_range_falls_back_rather_than_failing(w, client):
    page = _page(client, w.accounts["admin"], "/admin/reports/inventory?range=custom&start=x&end=x")
    assert "Ingredient usage" in page


def test_the_report_is_gated(w, client):
    for actor in ("staff", "customer"):
        _as(client, w.accounts[actor])
        assert client.get("/admin/reports/inventory", headers=HTML).status_code == 403


def test_the_report_writes_nothing(w, client):
    before = _db.session.query(StockMovement).count()
    for _ in range(3):
        _page(client, w.accounts["admin"], "/admin/reports/inventory")
    assert _db.session.query(StockMovement).count() == before

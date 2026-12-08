"""D-POS-02 (owner decision, 2026-11-20): receipt numbering and paper width.

Three things the owner decided, and one they deliberately did not:

* **the order id is the bill number** -- no second invoice series, so these
  tests pin that no separate number appears on the bill and that nothing in
  the schema allocates one;
* **both thermal roll sizes are supported**, 58 mm and 80 mm, chosen per
  installation on the restaurant profile;
* **nothing is written when a bill is printed** -- the width override is a
  preview, so it must not change what the next bill prints on;
* the **legally required fields are unresolved**, so no test here asserts
  that any statutory field is present or that the bill is compliant. The
  only claim made is the one the code can support: the same information is
  printed on both widths.

What these tests **cannot** establish: that a physical printer renders
either layout correctly. No hardware has been tested. They verify the page
geometry the browser is given -- the page box, the printable width, and the
rules that stop a long value being pushed out of the ink area -- which is
the part the application controls.
"""

from __future__ import annotations

import pytest
import sqlalchemy as sa
from flask import g

from app.extensions import db as _db
from app.models.enums import Locale, ReceiptPaperWidth
from app.models.restaurant_profile import PROFILE_ID, RestaurantProfile
from app.services.receipt import (
    DEFAULT_WIDTH,
    LAYOUTS,
    PAPER_ARG,
    layout_for,
    other_layout,
    resolve_paper_width,
)
from app.services.restaurant import RestaurantError, RestaurantInput, get_restaurant, update_restaurant
from app.utils.formatting import money
from tests.authz_baseline_world import build_world, sign_in
from tests.conftest import rejected_by_check_constraint

HTML = {"Accept": "text/html"}

NARROW = LAYOUTS[ReceiptPaperWidth.MM58]
WIDE = LAYOUTS[ReceiptPaperWidth.MM80]


@pytest.fixture
def w(db):
    return build_world()


def _as(client, user):
    sign_in(client, user)
    g.pop("current_user", None)


def _set_width(width: ReceiptPaperWidth) -> None:
    """Configure the till's roll. The suite builds its schema with
    ``create_all()``, so the profile row may not exist yet -- which is itself
    the "never configured" case the default covers."""
    row = _db.session.get(RestaurantProfile, PROFILE_ID)
    if row is None:
        row = RestaurantProfile(id=PROFILE_ID, name="Thakali Ghar", default_locale=Locale.EN,
                                receipt_paper_width=width)
        _db.session.add(row)
    else:
        row.receipt_paper_width = width
    _db.session.commit()
    g.pop("restaurant", None)


def _receipt(client, order, **params) -> str:
    response = client.get(f"/staff/orders/{order.id}/receipt", query_string=params, headers=HTML)
    assert response.status_code == 200, response.status_code
    return response.get_data(as_text=True)


# ======================================================================================
# The layout itself: geometry, before any rendering
# ======================================================================================


@pytest.mark.parametrize("layout", [NARROW, WIDE], ids=["58mm", "80mm"])
def test_the_printable_width_leaves_a_margin_the_print_head_cannot_reach(layout):
    """A thermal head cannot print to the edge of the roll. If the page box
    were the full roll width, the right-hand column -- which is every money
    value on the bill -- would be laid out where no ink lands."""
    assert layout.margin_mm > 0
    assert 0 < layout.content_mm < layout.paper_mm
    assert layout.content_mm == layout.paper_mm - 2 * layout.margin_mm


def test_the_two_layouts_are_the_two_roll_sizes():
    assert {layout.paper_mm for layout in LAYOUTS.values()} == {58.0, 80.0}
    assert NARROW.label == "58 mm" and WIDE.label == "80 mm"


def test_the_narrow_roll_uses_smaller_type_but_stays_above_a_legibility_floor():
    """Shrinking by the width ratio alone (58/80 = 0.725) would put the line
    notes below what a 203-dpi thermal head resolves, so the body drops one
    step and the totals drop least."""
    assert NARROW.base_px < WIDE.base_px
    assert NARROW.small_px < WIDE.small_px
    assert NARROW.total_px < WIDE.total_px
    for layout in (NARROW, WIDE):
        assert layout.small_px >= 9.0, "below this a thermal printer stops resolving the glyphs"
        assert layout.total_px > layout.base_px, "the financial total is never the smallest thing on the bill"


def test_the_logo_is_bounded_more_tightly_on_the_narrow_roll():
    """UX-002's logo is already bounded; 22 mm of a 48 mm printable width
    would crowd out the bill itself."""
    assert NARROW.logo_max_mm < WIDE.logo_max_mm
    assert NARROW.logo_max_mm < NARROW.content_mm / 2


def test_eighty_millimetres_is_the_default_because_it_is_what_the_bill_already_was():
    assert DEFAULT_WIDTH is ReceiptPaperWidth.MM80
    assert layout_for(None) is WIDE
    assert RestaurantProfile.__table__.c.receipt_paper_width.server_default.arg == "80mm"


def test_the_preview_link_offers_the_other_roll_and_is_its_own_inverse():
    assert other_layout(WIDE) is NARROW
    assert other_layout(NARROW) is WIDE
    assert other_layout(other_layout(WIDE)) is WIDE


# ======================================================================================
# Resolving the width: the profile, with a preview override
# ======================================================================================


def test_an_explicit_width_wins_over_the_configured_one():
    assert resolve_paper_width("58mm", ReceiptPaperWidth.MM80) is NARROW
    assert resolve_paper_width("80mm", ReceiptPaperWidth.MM58) is WIDE


@pytest.mark.parametrize("requested", ["", "   ", "junk", "58", "100mm", "58MM", "58mm'", "x" * 500, None])
def test_an_unrecognised_width_falls_back_instead_of_failing(requested):
    """Same reasoning as app/utils/paging.py::coerce_page: a query parameter
    anyone can type must not be able to fail a page, and there is nothing a
    400 would achieve when a correct bill is available."""
    assert resolve_paper_width(requested, ReceiptPaperWidth.MM58) is NARROW
    assert resolve_paper_width(requested, ReceiptPaperWidth.MM80) is WIDE


def test_a_missing_configured_width_still_resolves():
    """``get_restaurant()`` returns an unsaved default profile when the row
    is absent or unreadable. A bill on the wrong paper beats no bill."""
    assert resolve_paper_width(None, None) is WIDE
    assert layout_for(None) is WIDE


# ======================================================================================
# The rendered bill
# ======================================================================================


def test_the_page_box_is_sized_to_the_configured_roll(w, client):
    _as(client, w.accounts["staff"])
    _set_width(ReceiptPaperWidth.MM58)

    page = _receipt(client, w.order)

    assert "size: 58mm auto" in page
    assert "margin: 5mm" in page
    assert "--content: 48mm" in page
    assert "Printing on 58 mm paper" in page
    assert "size: 80mm" not in page


def test_an_unconfigured_installation_prints_the_eighty_millimetre_layout(w, client):
    """No profile row at all: exactly what every installation looked like
    before this decision, which must print exactly as it did before."""
    _as(client, w.accounts["staff"])
    assert _db.session.get(RestaurantProfile, PROFILE_ID) is None

    page = _receipt(client, w.order)

    assert "size: 80mm auto" in page
    assert "--content: 72mm" in page


def test_the_override_previews_the_other_roll_and_says_it_is_a_preview(w, client):
    _as(client, w.accounts["staff"])
    _set_width(ReceiptPaperWidth.MM80)

    page = _receipt(client, w.order, **{PAPER_ARG: "58mm"})

    assert "size: 58mm auto" in page
    assert "Preview only" in page and "this till is set to 80 mm" in page


def test_printing_on_the_configured_roll_is_not_called_a_preview(w, client):
    _as(client, w.accounts["staff"])
    _set_width(ReceiptPaperWidth.MM58)

    page = _receipt(client, w.order, **{PAPER_ARG: "58mm"})

    assert "Printing on 58 mm paper" in page
    assert "Preview only" not in page


def test_the_preview_link_points_at_the_other_roll(w, client):
    _as(client, w.accounts["staff"])
    _set_width(ReceiptPaperWidth.MM80)

    page = _receipt(client, w.order)
    assert f"{PAPER_ARG}=58mm" in page and "Preview at 58 mm" in page

    narrow = _receipt(client, w.order, **{PAPER_ARG: "58mm"})
    assert f"{PAPER_ARG}=80mm" in narrow and "Preview at 80 mm" in narrow


@pytest.mark.parametrize("requested", ["", "junk", "58", "100mm", "x" * 2000, "58mm%00"])
def test_a_nonsense_width_serves_the_configured_bill_rather_than_an_error(w, client, requested):
    _as(client, w.accounts["staff"])
    _set_width(ReceiptPaperWidth.MM58)

    page = _receipt(client, w.order, **{PAPER_ARG: requested})

    assert "size: 58mm auto" in page


def test_previewing_the_other_roll_writes_nothing(w, client):
    """A preview must not change what the next bill prints on, and printing
    a bill still writes nothing at all (POS-010)."""
    from app.models.audit_log import AuditLog

    _as(client, w.accounts["staff"])
    _set_width(ReceiptPaperWidth.MM80)
    audit_before = _db.session.query(AuditLog).count()

    _receipt(client, w.order, **{PAPER_ARG: "58mm"})
    _receipt(client, w.order, **{PAPER_ARG: "58mm"})

    g.pop("restaurant", None)
    assert _db.session.get(RestaurantProfile, PROFILE_ID).receipt_paper_width is ReceiptPaperWidth.MM80
    assert _db.session.query(AuditLog).count() == audit_before


# ======================================================================================
# "Both layouts preserve all existing receipt information" (the owner's wording)
# ======================================================================================


def _expected_facts(order) -> list[str]:
    """Every piece of information the bill carries, as it is printed."""
    facts = [
        f"#{order.id}",                                   # D-POS-02: the bill number
        "Placed", "Printed", "Bill / order",
        "Subtotal", money(order.subtotal),
        f"Tax ({order.tax_rate}%)", money(order.tax_amount),
        "Total", money(order.total),
    ]
    for item in order.items:
        facts += [item.item_name_snapshot, money(item.unit_price_snapshot),
                  str(item.quantity), money(item.line_total)]
        if item.notes:
            facts.append(item.notes)
    if order.discount_amount > 0:
        facts += ["Discount", money(order.discount_amount)]
        if order.discount_reason:
            facts.append(order.discount_reason)
    if order.ledger_entries:
        facts += ["Settled", money(order.amount_settled)]
        for entry in order.ledger_entries:
            facts.append(money(entry.amount))
    if order.notes:
        facts.append(order.notes)
    return facts


@pytest.mark.parametrize("order_attr", ["order", "paid_order"], ids=["unsettled", "settled"])
def test_both_widths_print_exactly_the_same_information(w, client, order_attr):
    """The narrow roll is a smaller layout, never a shorter bill: no figure,
    no line, no note and no ledger entry is dropped to make it fit."""
    order = getattr(w, order_attr)
    _as(client, w.accounts["staff"])

    _set_width(ReceiptPaperWidth.MM80)
    wide = _receipt(client, order)
    _set_width(ReceiptPaperWidth.MM58)
    narrow = _receipt(client, order)

    facts = _expected_facts(order)
    assert len(facts) > 12, "the fact list itself must not be empty, or this test proves nothing"

    missing = [fact for fact in facts if fact not in wide]
    assert not missing, f"the 80 mm bill is missing {missing}"
    missing = [fact for fact in facts if fact not in narrow]
    assert not missing, f"the 58 mm bill is missing {missing}"


def test_an_item_note_and_a_discount_reason_survive_the_narrow_roll(w, client):
    """The two longest free-text fields on a bill, on the narrow paper."""
    from app.services.orders import set_item_notes
    from app.services.pricing import apply_discount

    staff = w.accounts["staff"]
    set_item_notes(w.order.items[0], "No chilli at all, the guest is allergic", actor=staff)
    apply_discount(w.order, "percent", "10", "Regular guest, manager approved", w.accounts["admin"])
    _db.session.commit()

    _as(client, staff)
    _set_width(ReceiptPaperWidth.MM58)
    page = _receipt(client, w.order)

    assert "No chilli at all, the guest is allergic" in page
    assert "Regular guest, manager approved" in page
    assert money(w.order.discount_amount) in page


def test_the_narrow_layout_keeps_long_values_inside_the_printable_area(w, client):
    """The structural guards against clipping and overlap, which is as far as
    a test without a printer can honestly go: the money columns never wrap
    mid-value, the item name is the column that gives way, and a name with no
    spaces in it cannot push the amount off the roll."""
    _as(client, w.accounts["staff"])
    _set_width(ReceiptPaperWidth.MM58)

    page = _receipt(client, w.order)

    assert ".qty, .amount { text-align: right; white-space: nowrap;" in page
    assert ".num { text-align: right; white-space: nowrap; }" in page
    assert "overflow-wrap: anywhere" in page
    # In print the @page box is the paper, so the preview's own inset must go
    # or the bill is inset twice and loses printable millimetres.
    assert ".receipt { max-width: none; box-shadow: none; padding: 0; }" in page


def test_an_unbreakable_item_name_cannot_widen_the_bill(w, client):
    """A pasted or coded dish name with no spaces is the realistic way a
    receipt column overflows. The name wraps; the amount keeps its place."""
    w.order.items[0].item_name_snapshot = "A" * 120
    _db.session.commit()
    _as(client, w.accounts["staff"])
    _set_width(ReceiptPaperWidth.MM58)

    page = _receipt(client, w.order)

    assert "A" * 120 in page
    assert money(w.order.items[0].line_total) in page
    assert "overflow-wrap: anywhere" in page


def test_the_chrome_is_not_printed(w, client):
    """The buttons, the preview link and the paper note are screen-only: a
    printed bill must not carry a URL or an instruction to the operator."""
    _as(client, w.accounts["staff"])
    page = _receipt(client, w.order)
    assert ".actions, .paper-note { display: none; }" in page


# ======================================================================================
# Numbering: the order id is the bill number, and nothing else is
# ======================================================================================


def test_the_bill_number_is_the_order_id(w, client):
    _as(client, w.accounts["staff"])
    page = _receipt(client, w.order)
    assert f"#{w.order.id}" in page
    assert "Bill / order" in page


def test_no_second_invoice_number_is_printed(w, client):
    """Owner decision: one number, the order id. An "Invoice no." on the
    paper would be a second series to reconcile, which is exactly what was
    declined."""
    _as(client, w.accounts["staff"])
    page = _receipt(client, w.order).lower()
    for phrase in ("invoice no", "invoice number", "invoice #", "bill no.", "serial no"):
        assert phrase not in page, phrase


def test_the_schema_allocates_no_invoice_number(db):
    """A gapless series would need a sequence table and allocation under a
    lock (D-POS-02, option 3). It was declined, so nothing may have crept in:
    no table, no column and no sequence anywhere in the mapped schema."""
    metadata = _db.metadata
    assert not [name for name in metadata.tables if "invoice" in name.lower()]
    offenders = [f"{table}.{column.name}"
                 for table, obj in metadata.tables.items()
                 for column in obj.columns
                 if "invoice" in column.name.lower()]
    assert not offenders, offenders


def test_reprinting_the_same_order_prints_the_same_number(w, client):
    """The order id is immutable, so the number cannot change between
    prints -- the property a separate series would have had to be engineered
    to guarantee."""
    _as(client, w.accounts["staff"])
    first = _receipt(client, w.order)
    second = _receipt(client, w.order, **{PAPER_ARG: "58mm"})
    assert f"#{w.order.id}" in first and f"#{w.order.id}" in second


# ======================================================================================
# Configuring the width: the administrator's form and the service
# ======================================================================================


def test_an_administrator_can_change_the_roll(w, client):
    admin = w.accounts["admin"]
    _set_width(ReceiptPaperWidth.MM80)

    changed = update_restaurant(
        admin,
        RestaurantInput(name="Thakali Ghar", tagline=None, address=None, phone=None, email=None,
                        default_locale="en", receipt_paper_width="58mm"))
    _db.session.commit()

    assert changed["receipt_paper_width"] == {"from": "80mm", "to": "58mm"}
    g.pop("restaurant", None)
    assert get_restaurant().receipt_paper_width is ReceiptPaperWidth.MM58


def test_changing_the_roll_through_the_form_is_audited_and_reaches_the_bill(w, client):
    """End to end: the setting an administrator actually touches, the audit
    row it leaves, and the paper the next bill is printed on."""
    import json

    from app.models.audit_log import AuditEvent, AuditLog

    _set_width(ReceiptPaperWidth.MM80)
    _as(client, w.accounts["admin"])

    response = client.post("/admin/settings/restaurant", data={
        "name": "Thakali Ghar", "tagline": "", "address": "", "phone": "", "email": "",
        "default_locale": "en", "receipt_paper_width": "58mm"}, headers=HTML)
    assert response.status_code == 302, response.status_code

    g.pop("restaurant", None)
    assert get_restaurant().receipt_paper_width is ReceiptPaperWidth.MM58

    rows = [json.loads(r.metadata_json) for r in _db.session.query(AuditLog)
            .filter_by(event_type=AuditEvent.RESTAURANT_PROFILE_CHANGED.value)]
    assert any(row["changed"].get("receipt_paper_width") == {"from": "80mm", "to": "58mm"}
               for row in rows), rows

    assert "size: 58mm auto" in _receipt(client, w.order)


def test_the_service_refuses_a_width_the_stylesheet_has_no_layout_for(w, db):
    """Validated in the service, not only the form (AUTH-009): a caller that
    bypasses the form cannot store a width the receipt cannot render."""
    with pytest.raises(RestaurantError) as exc:
        update_restaurant(
            w.accounts["admin"],
            RestaurantInput(name="Thakali Ghar", tagline=None, address=None, phone=None, email=None,
                            default_locale="en", receipt_paper_width="100mm"))
    assert "receipt_paper_width" in exc.value.errors


@pytest.mark.parametrize("width", ["100mm", "58", "", "58MM", "58mm ", "80MM"])
def test_the_database_refuses_a_width_the_enum_does_not_know(w, db, width):
    """The CHECK constraint, not just the Python enum -- and **byte-exact**.

    ``58MM`` and ``58mm `` matter specifically: MySQL's default collation is
    case- and accent-insensitive, so a plain ``IN`` list would accept them,
    and SQLAlchemy would then fail to map the stored value back to a
    ``ReceiptPaperWidth`` when the profile is next read -- breaking every page
    that names the restaurant, over a value the database had accepted. The
    CHECK casts to binary first, as the membership-role columns do.

    ``rejected_by_check_constraint`` is used because a CHECK violation
    surfaces as ``IntegrityError`` on SQLite but as ``OperationalError``
    (errno 3819) through PyMySQL.
    """
    _set_width(ReceiptPaperWidth.MM80)
    with rejected_by_check_constraint():
        _db.session.execute(sa.text(
            "UPDATE restaurant_profile SET receipt_paper_width = :w WHERE id = :i"),
            {"w": width, "i": PROFILE_ID})
        _db.session.commit()
    _db.session.rollback()


def test_the_settings_form_offers_both_rolls_and_nothing_else(w, client):
    _as(client, w.accounts["admin"])
    page = client.get("/admin/settings/restaurant", headers=HTML).get_data(as_text=True)
    assert 'value="58mm"' in page and 'value="80mm"' in page
    assert "58 mm roll" in page and "80 mm roll" in page
    assert 'value="100mm"' not in page


def test_the_settings_form_shows_the_width_already_configured(w, client):
    """A form that always showed 80 mm would quietly offer to reset a till
    configured for the narrow roll the next time anything else was saved."""
    _set_width(ReceiptPaperWidth.MM58)
    _as(client, w.accounts["admin"])

    page = client.get("/admin/settings/restaurant", headers=HTML).get_data(as_text=True)

    assert '<option selected value="58mm">' in page
    assert '<option selected value="80mm">' not in page


def test_the_width_is_not_something_a_staff_member_can_change(w, client):
    """Unchanged gate: the roll lives on the restaurant profile, which is
    branch.profile.manage -- a shift decision it is not."""
    _as(client, w.accounts["staff"])
    assert client.get("/admin/settings/restaurant", headers=HTML).status_code == 403

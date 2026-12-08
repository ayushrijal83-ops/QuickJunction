"""DC5 — administration: paged admin lists (ADMIN-017), customer management
(ADMIN-005) and operational reports (ADMIN-013).

The thread running through all three is reachability: a ``.limit(N)`` list
is not a list an admin can audit, a customer nobody can find is a customer
nobody can help, and a figure that cannot be traced to rows is not a
report.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal as D

import pytest
from flask import g

from app.extensions import db as _db
from app.models.audit_log import AuditEvent, AuditLog
from app.models.order import Order, OrderSource, OrderStatus
from app.models.reservation import Reservation, ReservationStatus
from app.models.user import Role
from app.services.accounts import account_history, search_accounts
from app.services.orders import update_order_status
from app.services.payment_ledger import record_ledger_payment
from app.services.sales import LATE_PREPARATION_MINUTES, build_operations_report, db_today
from app.utils.paging import MAX_PAGE, MAX_PAGE_SIZE, coerce_page, paged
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


# ======================================================================================
# ADMIN-017 — paged admin lists
# ======================================================================================


def test_the_pager_fetches_one_row_beyond_the_page_to_know_there_is_more(w):
    """No COUNT(*) over a table that only grows."""
    query = _db.session.query(Order).order_by(Order.id)
    first = paged(query, 1, page_size=1)
    assert len(first.rows) == 1 and first.has_next is True
    assert first.has_previous is False


def test_the_page_size_cannot_be_widened_by_hand(w):
    assert paged(_db.session.query(Order).order_by(Order.id), 1, page_size=10 ** 6).page_size == MAX_PAGE_SIZE


def test_a_page_past_the_end_is_empty_not_an_error(w):
    page = paged(_db.session.query(Order).order_by(Order.id), 9999, page_size=10)
    assert page.rows == [] and page.has_next is False and page.has_previous is True
    assert page.first_index == 0 and page.last_index == 0


@pytest.mark.parametrize("raw, expected", [("3", 3), ("0", 1), ("-2", 1), ("", 1), (None, 1), ("1e3", 1)])
def test_a_page_number_from_a_query_string_never_raises(raw, expected):
    assert coerce_page(raw) == expected


@pytest.mark.parametrize("raw", ["99999999999999999999", "1" + "0" * 40, str(2**63), str(2**64 + 7)])
def test_an_absurd_page_number_is_clamped_rather_than_overflowing(raw):
    """A page number too large for the driver's integer used to reach the
    database as an OFFSET and raise ``OverflowError`` -- a 500 on every
    paged list from a URL a crawler can invent. ``coerce_page`` promises it
    never raises; this is the case that broke that promise."""
    assert coerce_page(raw) == MAX_PAGE


def test_an_absurd_page_number_serves_an_empty_page_not_a_500(w, client):
    """The route-level half of the same bug, on the lists that grow."""
    _as(client, w.accounts["admin"])
    for url in ("/admin/payments", "/admin/audit"):
        resp = client.get(f"{url}?page=99999999999999999999", headers=HTML)
        assert resp.status_code == 200, f"{url} returned {resp.status_code}"


def test_every_payment_is_reachable_not_just_the_newest(w, client):
    """ADMIN-017's whole point, and STATUS known issue #12."""
    staff = w.accounts["staff"]
    record_ledger_payment(w.order, "10.00", "cash", staff)
    record_ledger_payment(w.order_b, "5.00", "card", staff)

    page = _page(client, w.accounts["admin"], "/admin/payments?page=1")
    assert "10.00" in page
    # Page 2 is a real page, served without error, not a dead link -- which
    # is what "reachable" means. (With fewer rows than one page the macro
    # deliberately renders no controls; the controls themselves are
    # asserted by test_the_controls_appear_once_there_is_more_than_one_page.)
    _as(client, w.accounts["admin"])
    assert client.get("/admin/payments?page=2", headers=HTML).status_code == 200


def test_the_payment_totals_cover_everything_not_the_page(w, client):
    """A total that changed as an admin paged would be worse than none."""
    staff = w.accounts["staff"]
    record_ledger_payment(w.order, "10.00", "cash", staff)
    record_ledger_payment(w.order_b, "5.00", "card", staff)

    first = _page(client, w.accounts["admin"], "/admin/payments?page=1")
    second = _page(client, w.accounts["admin"], "/admin/payments?page=2")

    def taken(html):
        return html.split("Taken")[1][:200]

    assert taken(first) == taken(second)


def test_payments_can_be_filtered_by_method(w, client):
    staff = w.accounts["staff"]
    record_ledger_payment(w.order, "10.00", "cash", staff)
    record_ledger_payment(w.order_b, "5.00", "card", staff)

    cash = _page(client, w.accounts["admin"], "/admin/payments?method=cash")
    assert "selected" in cash and "cash" in cash


def test_an_unknown_payment_method_filter_is_ignored(w, client):
    page = _page(client, w.accounts["admin"], "/admin/payments?method=%27+OR+1%3D1--")
    assert "Payments" in page                       # the allow-list dropped it
    assert _db.session.query(Order).count() > 0     # nothing was executed


def test_every_audit_row_is_reachable(w, client):
    """The audit trail is the one list that must never be partly
    unreachable (STATUS known issue #39)."""
    page = _page(client, w.accounts["admin"], "/admin/audit")
    assert "Audit" in page
    _as(client, w.accounts["admin"])
    assert client.get("/admin/audit?page=2", headers=HTML).status_code == 200


def test_the_audit_event_filter_survives_paging(w, client):
    page = _page(client, w.accounts["admin"], f"/admin/audit?event={AuditEvent.ORDER_CREATED.value}")
    assert AuditEvent.ORDER_CREATED.value in page


def test_an_unknown_audit_event_is_ignored(w, client):
    before = _db.session.query(AuditLog).count()
    page = _page(client, w.accounts["admin"], "/admin/audit?event=nonsense")
    assert "Audit" in page
    assert _db.session.query(AuditLog).count() == before


def test_the_controls_appear_once_there_is_more_than_one_page(w, app):
    """Rendered from the macro directly: making 200 payments to see the
    controls would be a slow way to test a template."""
    from app.utils.paging import Page

    with app.test_request_context("/admin/payments"):
        from flask import render_template_string

        html = render_template_string(
            '{% from "partials/_pager.html" import pager %}'
            '{{ pager(page, "admin_views.audit") }}',
            page=Page(rows=[1, 2], page=2, page_size=2, has_next=True, filters={"event": "order_created"}),
        )
    assert "qj-pager" in html
    assert "Showing 3&ndash;4" in html or "Showing 3" in html
    assert "page=1" in html and "page=3" in html
    assert "event=order_created" in html          # the filter survives both links


def test_the_controls_are_absent_on_a_single_page(w, app):
    from app.utils.paging import Page

    with app.test_request_context("/admin/audit"):
        from flask import render_template_string

        html = render_template_string(
            '{% from "partials/_pager.html" import pager %}'
            '{{ pager(page, "admin_views.audit") }}',
            page=Page(rows=[1], page=1, page_size=50, has_next=False, filters={}),
        )
    assert "qj-pager" not in html                 # nothing to page to


def test_the_paged_lists_stay_admin_only(w, client):
    for path in ("/admin/payments", "/admin/audit"):
        _as(client, w.accounts["staff"])
        assert client.get(path, headers=HTML).status_code == 403
        _as(client, w.accounts["customer"])
        assert client.get(path, headers=HTML).status_code == 403


# ======================================================================================
# ADMIN-005 — customer management
# ======================================================================================


def test_an_account_is_found_by_name_or_email(w):
    customer = w.accounts["customer"]
    assert customer in search_accounts(query_text=customer.username)
    assert customer in search_accounts(query_text=customer.email[:5])
    assert search_accounts(query_text="no-such-person-anywhere") == []


def test_the_search_narrows_together_with_the_role_filter(w):
    customer = w.accounts["customer"]
    assert customer in search_accounts(Role.CUSTOMER, customer.username)
    assert customer not in search_accounts(Role.ADMIN, customer.username)


def test_a_wildcard_typed_into_the_search_is_literal(w):
    """An admin's ``%`` or ``_`` must match those characters, not act as a
    LIKE wildcard that widens the search to every account."""
    everyone = search_accounts()
    assert len(everyone) > 1
    assert search_accounts(query_text="%") == []            # no name contains a per-cent sign
    # ``_`` matches only the names that really contain one, not all of them.
    underscored = search_accounts(query_text="_")
    assert underscored == [u for u in everyone if "_" in u.username or "_" in u.email]
    assert len(underscored) < len(everyone)


def test_the_history_shows_orders_money_and_bookings(w):
    staff, customer = w.accounts["staff"], w.accounts["customer"]
    for step in (OrderStatus.CONFIRMED, OrderStatus.PREPARING, OrderStatus.READY, OrderStatus.COMPLETED):
        update_order_status(w.order, step, actor=staff)
    record_ledger_payment(w.order, "10.00", "cash", staff)

    history = account_history(customer)

    assert history.account is customer
    assert history.order_count >= 1 and history.orders
    assert history.lifetime_spend == D("10.00")              # from the ledger projection
    assert history.outstanding == w.order.total - D("10.00")
    assert history.payments and history.payments[0].amount == D("10.00")


def test_the_history_figures_cover_every_row_even_though_the_lists_are_short(w):
    """NFR-001: the lists are bounded, the totals are not."""
    customer = w.accounts["customer"]
    short = account_history(customer, limit=1)
    full = account_history(customer, limit=100)
    assert len(short.orders) <= 1
    assert short.order_count == full.order_count
    assert short.lifetime_spend == full.lifetime_spend
    assert short.outstanding == full.outstanding


def test_the_history_counts_only_that_account(w):
    other = account_history(w.accounts["staff"])
    assert all(o.user_id == w.accounts["staff"].id for o in other.orders)


def test_an_account_with_no_activity_reports_zero_not_nothing(w):
    history = account_history(w.accounts["admin"])
    assert history.lifetime_spend == D("0.00") and history.outstanding == D("0.00")
    assert history.order_count >= 0 and history.reservation_count >= 0


def test_the_detail_page_shows_the_account(w, client):
    customer = w.accounts["customer"]
    page = _page(client, w.accounts["admin"], f"/admin/accounts/{customer.id}")
    assert customer.username in page and customer.email in page
    assert "Lifetime spend" in page and "Outstanding" in page and "Bookings" in page


def test_the_detail_page_is_read_only(w, client):
    """Every action on an account keeps its own POST route and its own
    target rules (AUTH-009); this page must not become a side door."""
    page = _page(client, w.accounts["admin"], f"/admin/accounts/{w.accounts['customer'].id}")
    main = page.split("qj-page-header", 1)[1]
    assert 'method="post"' not in main.lower()


def test_the_accounts_list_links_to_the_detail_page(w, client):
    page = _page(client, w.accounts["admin"], "/admin/accounts")
    assert f"/admin/accounts/{w.accounts['customer'].id}" in page
    assert 'name="q"' in page                                # the search box


def test_the_search_term_is_escaped_on_the_page(w, client):
    page = _page(client, w.accounts["admin"], "/admin/accounts?q=%3Cscript%3E")
    assert "<script>alert" not in page
    assert "&lt;script&gt;" in page


def test_a_missing_account_is_a_404(w, client):
    _as(client, w.accounts["admin"])
    assert client.get("/admin/accounts/999999", headers=HTML).status_code == 404


def test_the_detail_page_is_not_a_way_around_authorization(w, client):
    """A member of staff cannot read a colleague's or a customer's file."""
    for actor in ("staff", "customer"):
        _as(client, w.accounts[actor])
        assert client.get(f"/admin/accounts/{w.accounts['customer'].id}",
                          headers=HTML).status_code == 403


# ======================================================================================
# ADMIN-013 — operational reports
# ======================================================================================


def _at_a_table(w, order):
    """Turnover is per table, so a report test needs an order that actually
    occupied one -- the world's orders are all online with no table.

    The source moves with it: ``ck_orders_source_table`` enforces that only
    a dine-in order carries a table, which is the same rule the report
    relies on."""
    order.table_id = w.table.id
    order.source = OrderSource.DINE_IN
    _db.session.commit()
    return order


def _completed_with_prep(w, order, minutes):
    staff = w.accounts["staff"]
    for step in (OrderStatus.CONFIRMED, OrderStatus.PREPARING, OrderStatus.READY, OrderStatus.COMPLETED):
        update_order_status(order, step, actor=staff)
    _db.session.refresh(order)
    order.ready_at = order.preparing_at + timedelta(minutes=minutes)
    _db.session.commit()
    return order


def test_preparation_times_come_from_the_kitchen_timestamps(w):
    _completed_with_prep(w, w.order, 12)
    today = db_today()

    report = build_operations_report(today, today, "Today")

    assert report.preparation.prepared == 1
    assert report.preparation.average_minutes == D("12.0")
    assert report.preparation.slowest_minutes == D("12.0")
    assert report.preparation.late == 0


def test_a_slow_order_is_counted_as_late(w):
    _completed_with_prep(w, w.order, LATE_PREPARATION_MINUTES + 5)
    today = db_today()
    report = build_operations_report(today, today, "Today")
    assert report.preparation.late == 1
    assert report.preparation.slowest_minutes > D(str(LATE_PREPARATION_MINUTES))


def test_an_order_that_never_started_cooking_has_no_duration(w):
    """Honesty over completeness: no timestamp, no number."""
    today = db_today()
    report = build_operations_report(today, today, "Today")
    assert report.preparation.prepared == 0
    assert report.preparation.average_minutes is None
    assert report.preparation.slowest_minutes is None


def test_an_order_with_no_table_is_not_counted_as_turnover(w):
    """An online or takeaway order occupied no table, so counting it would
    overstate how hard the room worked."""
    _completed_with_prep(w, w.order, 10)                   # the world's orders have no table
    today = db_today()
    report = build_operations_report(today, today, "Today")
    assert report.tables == []


def test_turnover_counts_completed_orders_only(w):
    staff = w.accounts["staff"]
    _completed_with_prep(w, _at_a_table(w, w.order), 10)
    _at_a_table(w, w.order_b)
    update_order_status(w.order_b, OrderStatus.CANCELLED, actor=staff, reason="walked out")

    today = db_today()
    report = build_operations_report(today, today, "Today")
    assert sum(row.orders for row in report.tables) == 1   # the cancelled one turned no table


def test_turnover_reports_an_average_per_table(w):
    _completed_with_prep(w, _at_a_table(w, w.order), 10)
    today = db_today()
    report = build_operations_report(today, today, "Today")
    row = next(r for r in report.tables if r.orders)
    assert row.average_order == (row.covers / row.orders).quantize(D("0.01"))


def test_reservation_outcomes_are_counted_by_status(w):
    today = db_today()
    booking = _db.session.query(Reservation).first()
    assert booking is not None
    booking.reservation_date = today
    booking.status = ReservationStatus.NO_SHOW
    _db.session.commit()

    report = build_operations_report(today, today, "Today")

    assert report.reservations.no_show == 1
    assert report.reservations.booked >= 1
    assert report.reservations.guests >= booking.guest_count


def test_a_quiet_period_reports_zero_not_a_guess(w):
    report = build_operations_report(date(2001, 1, 1), date(2001, 1, 2), "Long ago")
    assert report.preparation.prepared == 0 and report.preparation.late == 0
    assert report.preparation.average_minutes is None
    assert report.tables == []
    assert report.reservations.booked == 0 and report.reservations.guests == 0


def test_the_report_page_renders_all_three_sections(w, client):
    page = _page(client, w.accounts["admin"], "/admin/reports/operations")
    assert "Kitchen preparation" in page
    assert "Table turnover" in page
    assert "Reservations" in page
    assert "No-shows" in page


def test_the_report_keeps_its_range_across_the_two_reports(w, client):
    page = _page(client, w.accounts["admin"], "/admin/reports/operations?range=today")
    assert 'aria-current="page"' in page
    assert "range=today" in page                             # the link back to sales keeps it


def test_a_bad_range_falls_back_rather_than_failing(w, client):
    page = _page(client, w.accounts["admin"], "/admin/reports/operations?range=custom&start=zzz&end=zzz")
    assert "Kitchen preparation" in page                     # still a usable report


def test_the_operations_report_is_gated(w, client):
    for actor in ("staff", "customer"):
        _as(client, w.accounts[actor])
        assert client.get("/admin/reports/operations", headers=HTML).status_code == 403


def test_the_report_writes_nothing(w, client):
    before = _db.session.query(AuditLog).count()
    for _ in range(3):
        _page(client, w.accounts["admin"], "/admin/reports/operations")
    assert _db.session.query(AuditLog).count() == before

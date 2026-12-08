"""DC10 / UX-006 — configurable reservation slots and booking horizon.

Three properties carry most of the weight here, because each is something
a configurable schedule could plausibly break:

1. **Existing bookings are unaffected.** Narrowing the hours must not
   cancel, move or hide a reservation already taken.
2. **The double-booking guarantee survives.** The unique constraint behind
   it holds because slots do not overlap; an administrator must not be able
   to configure a schedule where they do.
3. **An installation that configures nothing behaves exactly as before.**
   The defaults reproduce the constants this replaced.
"""

from __future__ import annotations

from datetime import time, timedelta

import pytest
from flask import g

from app.extensions import db as _db
from app.models.audit_log import AuditEvent, AuditLog
from app.models.reservation import Reservation, ReservationStatus
from app.models.reservation_settings import (
    DEFAULT_FIRST_SLOT_HOUR,
    DEFAULT_LAST_SLOT_HOUR,
    DEFAULT_MAX_DAYS_AHEAD,
    DEFAULT_SLOT_LENGTH_HOURS,
    ReservationSettings,
)
from app.models.user import Role
from app.services.errors import ValidationError
from app.services.reservations import (
    MAX_DAYS_AHEAD,
    SLOT_STARTS,
    cancel_reservation_as_customer,
    create_reservation,
    max_days_ahead,
    reservation_settings,
    slot_starts,
    upcoming_outside_the_slots,
    update_reservation_settings,
)
from app.utils.clock import db_now
from app.utils.permissions import PermissionDenied
from tests.authz_baseline_world import build_world, sign_in

HTML = {"Accept": "text/html"}
PATH = "/admin/settings/reservations"


@pytest.fixture
def w(db):
    return build_world()


@pytest.fixture
def manager(w):
    from app.services.workforce import change_role

    change_role(w.target_staff, Role.MANAGER.value, actor=w.accounts["admin"])
    _db.session.refresh(w.target_staff)
    return w.target_staff


def _as(client, user):
    sign_in(client, user)
    g.pop("current_user", None)


def _save(w, first=11, last=21, length=2, days=60, actor=None):
    return update_reservation_settings(first, last, length, days,
                                       actor or w.accounts["admin"])


def _book(w, when, slot, guests=2, table=None):
    """A booking made the way the product makes one."""
    customer = w.accounts["customer"]
    return create_reservation(customer, (table or w.table).id, when, slot, guests)


def _refused(field=None):
    class _Ctx:
        def __enter__(self):
            self._cm = pytest.raises(ValidationError)
            self.exc = self._cm.__enter__()
            return self

        def __exit__(self, *args):
            result = self._cm.__exit__(*args)
            if field:
                assert field in self.exc.value.errors, self.exc.value.errors
            return result
    return _Ctx()


# --- defaults: configuring nothing changes nothing -------------------------------------


def test_an_unconfigured_restaurant_keeps_the_previous_behaviour(w):
    """The constants this replaced, reproduced exactly."""
    assert _db.session.query(ReservationSettings).count() == 0
    assert slot_starts() == SLOT_STARTS
    assert max_days_ahead() == MAX_DAYS_AHEAD
    assert slot_starts() == (time(11), time(13), time(15), time(17), time(19), time(21))


def test_reading_the_settings_writes_nothing(w):
    """Otherwise the first person to open the booking page becomes the
    author of a configuration they never made."""
    for _ in range(3):
        reservation_settings()
        slot_starts()
    assert _db.session.query(ReservationSettings).count() == 0


def test_the_defaults_are_the_ones_the_model_declares(w):
    settings = reservation_settings()
    assert settings.first_slot_hour == DEFAULT_FIRST_SLOT_HOUR
    assert settings.last_slot_hour == DEFAULT_LAST_SLOT_HOUR
    assert settings.slot_length_hours == DEFAULT_SLOT_LENGTH_HOURS
    assert settings.max_days_ahead == DEFAULT_MAX_DAYS_AHEAD


# --- saving ----------------------------------------------------------------------------


def test_saving_changes_what_customers_are_offered(w):
    _save(w, first=9, last=15, length=3, days=14)
    assert slot_starts() == (time(9), time(12), time(15))
    assert max_days_ahead() == 14


def test_one_sitting_a_day_is_allowed(w):
    """A restaurant that seats one service is a real restaurant."""
    _save(w, first=19, last=19, length=2)
    assert slot_starts() == (time(19),)


def test_the_change_is_returned_and_audited(w, client):
    _as(client, w.accounts["admin"])
    response = client.post(PATH, data={"first_slot_hour": 10, "last_slot_hour": 20,
                                       "slot_length_hours": 5, "max_days_ahead": 30},
                           headers=HTML)
    assert response.status_code == 302

    rows = _db.session.query(AuditLog).filter_by(
        event_type=AuditEvent.RESERVATION_SETTINGS_CHANGED).all()
    assert len(rows) == 1
    import json
    recorded = json.loads(rows[0].metadata_json)
    assert recorded["from"] == [11, 21, 2, 60]
    assert recorded["to"] == [10, 20, 5, 30]
    assert recorded["slots"] == ["10:00", "15:00", "20:00"]


def test_saving_twice_updates_the_one_row(w):
    _save(w, first=9, last=15)
    _save(w, first=12, last=18)
    assert _db.session.query(ReservationSettings).count() == 1
    assert slot_starts()[0] == time(12)


def test_the_actor_is_recorded(w):
    _save(w, actor=w.accounts["admin"])
    assert reservation_settings().updated_by_id == w.accounts["admin"].id


# --- validation ------------------------------------------------------------------------


@pytest.mark.parametrize("field, kwargs", [
    ("first_slot_hour", {"first": -1}),
    ("first_slot_hour", {"first": 24}),
    ("last_slot_hour", {"last": 24}),
    ("last_slot_hour", {"first": 15, "last": 9}),      # last before first
    ("slot_length_hours", {"length": 0}),
    ("slot_length_hours", {"length": 13}),
    ("max_days_ahead", {"days": 0}),
    ("max_days_ahead", {"days": 366}),
])
def test_out_of_range_values_are_refused(w, field, kwargs):
    with _refused(field):
        _save(w, **kwargs)
    assert _db.session.query(ReservationSettings).count() == 0    # nothing was written


@pytest.mark.parametrize("raw", ["", "eleven", None, "11.5", "1e3"])
def test_a_non_numeric_value_is_refused(w, raw):
    with _refused("first_slot_hour"):
        _save(w, first=raw)


def test_a_refused_save_leaves_the_previous_configuration(w):
    _save(w, first=9, last=15, length=3)
    with _refused():
        _save(w, first=9, last=15, length=99)
    assert slot_starts() == (time(9), time(12), time(15))


# --- the guarantees this must not weaken -----------------------------------------------


def test_slots_can_never_overlap_however_it_is_configured(w):
    """The double-booking guarantee rests on non-overlapping slot starts.
    Deriving them from a first sitting, a last sitting and a length makes
    that true by construction -- there is no configuration that breaks it."""
    for first in range(0, 24, 3):
        for last in range(first, 24, 4):
            for length in (1, 2, 3, 7, 12):
                settings = ReservationSettings(
                    id=1, first_slot_hour=first, last_slot_hour=last,
                    slot_length_hours=length, max_days_ahead=30)
                starts = settings.slot_starts
                assert len(starts) == len(set(starts)), (first, last, length)
                assert list(starts) == sorted(starts), (first, last, length)
                gaps = [(b.hour - a.hour) for a, b in zip(starts, starts[1:])]
                assert all(gap >= length for gap in gaps), (first, last, length, gaps)


def test_a_booking_already_taken_survives_the_sitting_being_withdrawn(w):
    """The property an administrator most needs to be able to rely on."""
    customer = w.accounts["customer"]
    # Five days out: the baseline world already books the tables tomorrow,
    # and a collision there would be testing the unique constraint rather
    # than the settings.
    soon = db_now().date() + timedelta(days=5)
    booking = _book(w, soon, time(19), 2)
    booking_id = booking.id

    _save(w, first=11, last=13, length=2)                 # 19:00 no longer offered
    assert time(19) not in slot_starts()

    kept = _db.session.get(Reservation, booking_id)
    assert kept is not None
    assert kept.reservation_time == time(19)
    assert kept.status is ReservationStatus.CONFIRMED


def test_such_a_booking_still_appears_to_staff(w, client):
    customer = w.accounts["customer"]
    # Five days out: the baseline world already books the tables tomorrow,
    # and a collision there would be testing the unique constraint rather
    # than the settings.
    soon = db_now().date() + timedelta(days=5)
    _book(w, soon, time(19), 2)
    _save(w, first=11, last=13, length=2)

    _as(client, w.accounts["staff"])
    page = client.get("/staff/reservations", headers=HTML).get_data(as_text=True)
    assert "19:00" in page


def test_such_a_booking_can_still_be_cancelled(w):
    customer = w.accounts["customer"]
    # Five days out: the baseline world already books the tables tomorrow,
    # and a collision there would be testing the unique constraint rather
    # than the settings.
    soon = db_now().date() + timedelta(days=5)
    booking = _book(w, soon, time(19), 2)
    _save(w, first=11, last=13, length=2)

    cancel_reservation_as_customer(booking, customer)
    _db.session.refresh(booking)
    assert booking.status is ReservationStatus.CANCELLED


def test_the_withdrawn_sitting_is_surfaced_to_the_administrator(w):
    """Narrowing the hours has a consequence; it must be visible rather
    than discovered when a guest arrives."""
    customer = w.accounts["customer"]
    # Five days out: the baseline world already books the tables tomorrow,
    # and a collision there would be testing the unique constraint rather
    # than the settings.
    soon = db_now().date() + timedelta(days=5)
    booking = _book(w, soon, time(19), 2)

    assert upcoming_outside_the_slots() == []            # 19:00 is offered by default
    _save(w, first=11, last=13, length=2)

    # The baseline world books its own tables too, and those bookings are
    # equally stranded by a narrowed schedule -- correctly so. What matters
    # is that *this* one is reported, and that everything reported really
    # does fall outside the configured sittings.
    stranded = upcoming_outside_the_slots()
    assert booking.id in {b.id for b in stranded}
    assert all(b.reservation_time not in slot_starts() for b in stranded)


def test_a_cancelled_booking_is_not_surfaced(w):
    customer = w.accounts["customer"]
    # Five days out: the baseline world already books the tables tomorrow,
    # and a collision there would be testing the unique constraint rather
    # than the settings.
    soon = db_now().date() + timedelta(days=5)
    booking = _book(w, soon, time(19), 2)
    cancel_reservation_as_customer(booking, customer)
    _save(w, first=11, last=13, length=2)
    assert booking.id not in {b.id for b in upcoming_outside_the_slots()}


def test_a_past_booking_is_not_surfaced(w):
    """Nobody needs telephoning about last week."""
    customer = w.accounts["customer"]
    # Five days out: the baseline world already books the tables tomorrow,
    # and a collision there would be testing the unique constraint rather
    # than the settings.
    soon = db_now().date() + timedelta(days=5)
    booking = _book(w, soon, time(19), 2)
    booking.reservation_date = db_now().date() - timedelta(days=5)
    _db.session.commit()
    _save(w, first=11, last=13, length=2)
    assert booking.id not in {b.id for b in upcoming_outside_the_slots()}


# --- the new rules apply to new bookings -----------------------------------------------


def test_a_withdrawn_sitting_cannot_be_booked_again(w):
    customer = w.accounts["customer"]
    # Five days out: the baseline world already books the tables tomorrow,
    # and a collision there would be testing the unique constraint rather
    # than the settings.
    soon = db_now().date() + timedelta(days=5)
    _save(w, first=11, last=13, length=2)

    with pytest.raises(ValidationError) as caught:
        _book(w, soon, time(19), 2)
    assert "reservation_time" in caught.value.errors


def test_a_newly_offered_sitting_can_be_booked(w):
    customer = w.accounts["customer"]
    # Five days out: the baseline world already books the tables tomorrow,
    # and a collision there would be testing the unique constraint rather
    # than the settings.
    soon = db_now().date() + timedelta(days=5)
    _save(w, first=8, last=20, length=1)                 # 08:00 is new

    booking = _book(w, soon, time(8), 2)
    assert booking.reservation_time == time(8)


def test_the_horizon_is_enforced_from_the_settings(w):
    _save(w, days=3)
    outside = db_now().date() + timedelta(days=10)

    with pytest.raises(ValidationError) as caught:
        _book(w, outside, time(19), 2)
    assert "3 days ahead" in str(caught.value.errors)


def test_a_date_inside_the_horizon_is_accepted(w):
    _save(w, days=3)
    inside = db_now().date() + timedelta(days=2)
    assert _book(w, inside, time(19), 2).reservation_date == inside


def test_the_booking_page_offers_the_configured_sittings(w, client):
    _save(w, first=9, last=15, length=3)
    _as(client, w.accounts["customer"])
    page = client.get("/reservations/new", headers=HTML).get_data(as_text=True)
    assert "09:00" in page and "12:00" in page
    assert "19:00" not in page


# --- authorization ---------------------------------------------------------------------


def test_only_an_owner_or_admin_may_change_the_times(w, manager):
    """Gated on settings.pricing.manage: a Manager is denied that, and when
    the restaurant seats people is an owner's decision too."""
    for actor in (manager, w.accounts["staff"], w.accounts["customer"]):
        with pytest.raises(PermissionDenied):
            _save(w, first=9, actor=actor)
    assert _db.session.query(ReservationSettings).count() == 0


@pytest.mark.parametrize("actor", ["staff", "customer"])
def test_the_page_is_gated(w, client, actor):
    _as(client, w.accounts[actor])
    assert client.get(PATH, headers=HTML).status_code == 403
    assert client.post(PATH, data={"first_slot_hour": 9, "last_slot_hour": 15,
                                   "slot_length_hours": 3, "max_days_ahead": 30},
                       headers=HTML).status_code == 403


def test_a_manager_cannot_reach_the_page(w, client, manager):
    _as(client, manager)
    assert client.get(PATH, headers=HTML).status_code == 403


# --- the page --------------------------------------------------------------------------


def test_the_page_shows_the_current_sittings(w, client):
    _save(w, first=9, last=15, length=3)
    _as(client, w.accounts["admin"])
    page = client.get(PATH, headers=HTML).get_data(as_text=True)
    assert "09:00" in page and "12:00" in page and "15:00" in page
    assert "3 sittings a day" in page


def test_the_page_says_existing_bookings_are_unaffected(w, client):
    _as(client, w.accounts["admin"])
    page = client.get(PATH, headers=HTML).get_data(as_text=True)
    assert "never alters a booking that has already been taken" in page


def test_the_page_lists_a_stranded_booking(w, client):
    customer = w.accounts["customer"]
    # Five days out: the baseline world already books the tables tomorrow,
    # and a collision there would be testing the unique constraint rather
    # than the settings.
    soon = db_now().date() + timedelta(days=5)
    _book(w, soon, time(19), 2)
    _save(w, first=11, last=13, length=2)

    _as(client, w.accounts["admin"])
    page = client.get(PATH, headers=HTML).get_data(as_text=True)
    assert "no longer offer" in page
    assert "nothing has been cancelled" in page.lower()
    assert "19:00" in page


def test_an_invalid_submission_reports_against_the_field(w, client):
    _as(client, w.accounts["admin"])
    page = client.post(PATH, data={"first_slot_hour": 15, "last_slot_hour": 9,
                                   "slot_length_hours": 2, "max_days_ahead": 30},
                       headers=HTML).get_data(as_text=True)
    assert "cannot be earlier than the first" in page
    assert _db.session.query(ReservationSettings).count() == 0


def test_the_settings_page_links_to_it(w, client):
    _as(client, w.accounts["admin"])
    page = client.get("/admin/settings", headers=HTML).get_data(as_text=True)
    assert PATH in page

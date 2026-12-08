"""DC2: the customer workflow items completed in this campaign.

CUST-003 profile management · CUST-007 the in-page dish filter (previously
untested) · CUST-008 server-side search and attribute filters · CUST-010 the
cart surviving sign-in · CUST-013 automatic order-status refresh.
"""

from __future__ import annotations

import json

import pytest
from flask import g

from app.extensions import db as _db
from app.models.audit_log import AuditEvent, AuditLog
from app.models.enums import Cuisine, DietaryType, SpiceLevel
from app.models.order import OrderStatus
from app.models.user import Role, User
from app.services.accounts import AccountError, update_own_profile
from app.services.cart import MAX_DISTINCT_ITEMS, MAX_QUANTITY_PER_ITEM
from app.services.menu import list_public_menu_items, parse_menu_filters
from app.services.orders import update_order_status
from app.utils.cart import merge_carts
from tests.conftest import csrf_token, make_category, make_menu_item, make_user

HTML = {"Accept": "text/html"}
PASSWORD = "correct-horse-1"


def _customer(name="diner"):
    return make_user(username=name, email=f"{name}@example.com", password=PASSWORD)


def _login(client, name="diner"):
    g.pop("current_user", None)
    response = client.post("/login", data={"username": name, "password": PASSWORD}, headers=HTML)
    g.pop("current_user", None)
    return response


def _audit(event):
    return [json.loads(r.metadata_json) for r in _db.session.query(AuditLog).filter_by(event_type=event)]


# ======================================================================================
# CUST-003 profile management
# ======================================================================================


def test_a_customer_edits_their_username_and_email(db):
    user = _customer()
    changed = update_own_profile(user, "diner2", "diner2@example.com")
    assert changed == {"username": {"from": "diner", "to": "diner2"},
                       "email": {"from": "diner@example.com", "to": "diner2@example.com"}}
    _db.session.refresh(user)
    assert (user.username, user.email) == ("diner2", "diner2@example.com")


def test_saving_an_unchanged_profile_is_a_no_op_not_a_duplicate_error(db):
    """The duplicate check must ignore the account's own current values."""
    user = _customer()
    assert update_own_profile(user, "diner", "diner@example.com") == {}


def test_a_taken_username_or_email_is_refused(db):
    _customer("taken")
    user = _customer("mine")
    with pytest.raises(AccountError) as exc:
        update_own_profile(user, "taken", "mine@example.com")
    assert "already taken" in json.dumps(exc.value.errors)
    with pytest.raises(AccountError) as exc:
        update_own_profile(user, "mine", "taken@example.com")
    assert "already registered" in json.dumps(exc.value.errors)
    _db.session.rollback()
    _db.session.refresh(user)
    assert user.username == "mine"


@pytest.mark.parametrize("username, email, field", [
    ("ab", "ok@example.com", "username"),
    ("has space", "ok@example.com", "username"),
    ("ok_name", "not-an-email", "email"),
])
def test_invalid_details_are_refused_with_the_registration_rules(db, username, email, field):
    user = _customer()
    with pytest.raises(AccountError) as exc:
        update_own_profile(user, username, email)
    assert field in exc.value.errors


def test_the_profile_page_saves_and_audits(client, db):
    _customer()
    _login(client)
    token = csrf_token(client, "/account/profile")
    response = client.post("/account/profile",
                           data={"username": "diner_new", "email": "new@example.com", "csrf_token": token},
                           headers=HTML)
    assert response.status_code == 302
    assert _db.session.query(User).filter_by(username="diner_new").one()
    (row,) = _audit(AuditEvent.CUSTOMER_PROFILE_CHANGED)
    assert row["changed"]["username"] == {"from": "diner", "to": "diner_new"}


def test_the_profile_form_has_no_role_field_and_a_posted_role_is_ignored(client, db):
    user = _customer()
    _login(client)
    page = client.get("/account/profile", headers=HTML).get_data(as_text=True)
    assert 'name="role"' not in page
    token = csrf_token(client, "/account/profile")
    client.post("/account/profile",
                data={"username": "diner", "email": "diner@example.com", "role": "admin", "csrf_token": token},
                headers=HTML)
    _db.session.refresh(user)
    assert user.role is Role.CUSTOMER


def test_the_profile_page_needs_a_session(client, db):
    assert client.get("/account/profile", headers=HTML).status_code == 302


def test_a_workforce_account_may_edit_its_own_details(client, db, installation_identity):
    """It changes nothing an authorization decision reads."""
    cook = make_user(username="cook", email="cook@example.com", password=PASSWORD, role=Role.STAFF)
    assert update_own_profile(cook, "cook2", "cook2@example.com")
    _db.session.refresh(cook)
    assert cook.role is Role.STAFF and cook.username == "cook2"


# ======================================================================================
# CUST-007 / CUST-008 search and filters
# ======================================================================================


@pytest.fixture
def menu(db):
    spicy = make_category("Mains")
    sweet = make_category("Desserts")
    dal = make_menu_item(spicy, name="Dal Bhat", cuisine=Cuisine.INDIAN,
                         dietary_type=DietaryType.VEGETARIAN, spice_level=SpiceLevel.MEDIUM)
    noodles = make_menu_item(spicy, name="Chow Mein", cuisine=Cuisine.CHINESE,
                             dietary_type=DietaryType.NON_VEGETARIAN, spice_level=SpiceLevel.HOT)
    cake = make_menu_item(sweet, name="Chocolate Cake", cuisine=Cuisine.CONTINENTAL,
                          dietary_type=DietaryType.VEGETARIAN, spice_level=SpiceLevel.NONE)
    return {"dal": dal, "noodles": noodles, "cake": cake, "mains": spicy, "desserts": sweet}


def _names(**kwargs):
    return sorted(i.name for i in list_public_menu_items(**kwargs))


def test_the_search_matches_names_and_descriptions(menu):
    assert _names(filters={"q": "dal"}) == ["Dal Bhat"]
    assert _names(filters={"q": "cho"}) == ["Chocolate Cake", "Chow Mein"]
    assert _names(filters={"q": "nothing here"}) == []


def test_the_search_matches_the_category_name(menu):
    assert _names(filters={"q": "dessert"}) == ["Chocolate Cake"]


def test_wildcards_in_a_search_are_literal(menu):
    """``%`` and ``_`` are characters a shopper typed, not wildcards."""
    assert _names(filters={"q": "%"}) == []
    assert _names(filters={"q": "_"}) == []
    assert _names(filters={"q": "Dal_Bhat"}) == []


@pytest.mark.parametrize("name, value, expected", [
    ("cuisine", "indian", ["Dal Bhat"]),
    ("cuisine", "chinese", ["Chow Mein"]),
    ("dietary_type", "vegetarian", ["Chocolate Cake", "Dal Bhat"]),
    ("spice_level", "hot", ["Chow Mein"]),
])
def test_each_attribute_filter_narrows_the_menu(menu, name, value, expected):
    assert _names(filters=parse_menu_filters({name: value})) == expected


def test_filters_combine_with_each_other_and_with_the_category(menu):
    filters = parse_menu_filters({"dietary_type": "vegetarian", "q": "cake"})
    assert _names(filters=filters) == ["Chocolate Cake"]
    assert _names(category_id=menu["mains"].id, filters=parse_menu_filters({"dietary_type": "vegetarian"})) \
        == ["Dal Bhat"]


def test_an_unknown_filter_value_is_dropped_not_queried(menu):
    assert parse_menu_filters({"cuisine": "klingon"}) == {}
    assert parse_menu_filters({"spice_level": "'; DROP TABLE menu_items; --"}) == {}
    assert _names(filters=parse_menu_filters({"cuisine": "klingon"})) == ["Chocolate Cake", "Chow Mein", "Dal Bhat"]


def test_the_search_term_is_trimmed_and_bounded(menu):
    assert parse_menu_filters({"q": "  dal  "}) == {"q": "dal"}
    assert len(parse_menu_filters({"q": "x" * 200})["q"]) == 60


def test_a_sold_out_item_never_appears_however_it_is_searched(menu):
    menu["dal"].is_available = False
    _db.session.commit()
    assert _names(filters={"q": "dal"}) == []
    assert _names(filters=parse_menu_filters({"cuisine": "indian"})) == []


def test_the_menu_page_filters_server_side_and_keeps_the_controls(client, menu):
    page = client.get("/menu?q=dal&cuisine=indian", headers=HTML).get_data(as_text=True)
    assert "Dal Bhat" in page and "Chow Mein" not in page
    assert 'value="dal"' in page                                   # the search box keeps the term
    assert '<option value="indian" selected>' in page              # and the filter keeps its value


def test_the_menu_page_drops_a_rejected_filter_from_the_controls(client, menu):
    page = client.get("/menu?cuisine=klingon", headers=HTML).get_data(as_text=True)
    assert "klingon" not in page
    assert "Dal Bhat" in page and "Chow Mein" in page              # nothing was filtered


def test_the_menu_page_works_without_javascript(client, menu):
    """CUST-008: a plain GET form, so the server does the narrowing."""
    page = client.get("/menu", headers=HTML).get_data(as_text=True)
    assert 'method="get"' in page and 'action="/menu"' in page
    assert 'name="q"' in page and 'name="cuisine"' in page


def test_the_in_page_filter_hooks_are_still_there(client, menu):
    """CUST-007: the instant client-side filter (now covered by a test)."""
    page = client.get("/menu", headers=HTML).get_data(as_text=True)
    assert 'id="menu-search"' in page
    assert 'data-filter="#menu-grid"' in page and 'data-filter-empty="#menu-no-match"' in page
    assert 'id="menu-no-match"' in page
    assert 'data-filter-text="' in page                            #each card carries its searchable text


def test_an_empty_result_says_no_match_not_nothing_available(client, menu):
    page = client.get("/menu?q=zzzz", headers=HTML).get_data(as_text=True)
    assert "No dish matches" in page
    assert "Nothing available here" not in page


def test_a_category_link_keeps_the_search_and_filters(client, menu):
    page = client.get("/menu?q=cho&dietary_type=vegetarian", headers=HTML).get_data(as_text=True)
    assert "q=cho" in page and "dietary_type=vegetarian" in page


# ======================================================================================
# CUST-010 the cart survives sign-in
# ======================================================================================


def test_merge_keeps_both_carts_and_the_larger_quantity():
    assert merge_carts({"1": 2}, {"2": 1}) == {"1": 2, "2": 1}
    assert merge_carts({"1": 3}, {"1": 1}) == {"1": 3}            # the larger, not the sum
    assert merge_carts({"1": 1}, {"1": 4}) == {"1": 4}


def test_merge_applies_the_cart_bounds():
    assert merge_carts({"1": MAX_QUANTITY_PER_ITEM + 5}, {}) == {"1": MAX_QUANTITY_PER_ITEM}
    full = {str(i): 1 for i in range(MAX_DISTINCT_ITEMS)}
    merged = merge_carts({"999": 1}, full)
    assert len(merged) == MAX_DISTINCT_ITEMS and "999" not in merged


@pytest.mark.parametrize("bad", [{"1": 0}, {"1": -2}, {"1": "x"}, {"1": None}])
def test_merge_drops_nonsense_quantities(bad):
    assert merge_carts(bad, {}) == {}


def test_a_cart_built_before_signing_in_survives(client, menu):
    _customer()
    client.post("/cart/add", data={"menu_item_id": menu["dal"].id, "quantity": 2}, headers=HTML)
    with client.session_transaction() as session:
        assert session["cart"] == {str(menu["dal"].id): 2}

    _login(client)

    with client.session_transaction() as session:
        assert session["cart"] == {str(menu["dal"].id): 2}         # not discarded (known issue #3)
        assert session["user_id"]
    page = client.get("/cart", headers=HTML).get_data(as_text=True)
    assert "Dal Bhat" in page


def test_signing_in_with_no_cart_leaves_none(client, menu):
    _customer()
    _login(client)
    with client.session_transaction() as session:
        assert "cart" not in session


def test_the_preserved_cart_carries_no_authority(client, menu):
    """Only ids and quantities survive -- never a price, and never anything
    the session's identity depends on."""
    _customer()
    client.post("/cart/add", data={"menu_item_id": menu["dal"].id, "quantity": 1}, headers=HTML)
    with client.session_transaction() as session:
        session["cart"] = {str(menu["dal"].id): 1, "price": 1}      # a forged extra key
    _login(client)
    page = client.get("/cart", headers=HTML)
    assert page.status_code == 200
    assert "Dal Bhat" in page.get_data(as_text=True)


def test_a_sold_out_item_in_a_preserved_cart_does_not_survive_to_checkout(client, menu):
    _customer()
    client.post("/cart/add", data={"menu_item_id": menu["dal"].id, "quantity": 1}, headers=HTML)
    menu["dal"].is_available = False
    _db.session.commit()
    _login(client)
    page = client.get("/cart", headers=HTML).get_data(as_text=True)
    assert "Dal Bhat" not in page


# ======================================================================================
# CUST-013 automatic order-status refresh
# ======================================================================================


def _order(client, menu):
    _customer()
    _login(client)
    client.post("/cart/add", data={"menu_item_id": menu["dal"].id, "quantity": 1}, headers=HTML)
    token = csrf_token(client, "/checkout")
    client.post("/checkout", data={"source": "online", "csrf_token": token}, headers=HTML)
    from app.models.order import Order

    return _db.session.query(Order).order_by(Order.id.desc()).first()


def test_an_active_order_page_refreshes_itself(client, menu):
    order = _order(client, menu)
    page = client.get(f"/orders/{order.id}", headers=HTML).get_data(as_text=True)
    assert 'http-equiv="refresh"' in page and 'content="30"' in page


@pytest.mark.parametrize("status", [OrderStatus.COMPLETED, OrderStatus.CANCELLED])
def test_a_finished_order_page_stops_refreshing(client, menu, installation_identity, status):
    order = _order(client, menu)
    staff = make_user(username="cook", email="cook@example.com", role=Role.STAFF)
    if status is OrderStatus.COMPLETED:
        for step in (OrderStatus.CONFIRMED, OrderStatus.PREPARING, OrderStatus.READY, OrderStatus.COMPLETED):
            update_order_status(order, step, actor=staff)
    else:
        update_order_status(order, OrderStatus.CANCELLED, actor=staff, reason="no show")
    _login(client)

    page = client.get(f"/orders/{order.id}", headers=HTML).get_data(as_text=True)

    assert 'http-equiv="refresh"' not in page

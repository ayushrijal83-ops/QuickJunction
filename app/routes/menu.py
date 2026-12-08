"""Public menu browsing. No login required, no write operations.

Every query here goes through app.services.menu's public functions, which
filter to active category + available item unconditionally -- there is no
code path in this module that can read a price, an id, or anything else
from the request and use it to bypass that filter or override a price.
"""

from __future__ import annotations

from flask import Blueprint, abort, render_template, request

from app.routes.forms import AddToCartForm
from app.services.menu import (
    MENU_FILTERS,
    get_public_menu_item,
    list_public_categories,
    list_public_menu_items,
    parse_menu_filters,
)

menu_bp = Blueprint("menu", __name__, url_prefix="/menu")


@menu_bp.get("")
def index():
    """CUST-008: the menu, narrowed by category, by a server-side search and
    by the dietary/spice/cuisine filters. Works without JavaScript (a plain
    GET form) and in both languages; ``parse_menu_filters`` allow-lists
    every value, so the page re-renders only filters that were actually
    applied."""
    category_id = request.args.get("category_id", type=int)
    filters = parse_menu_filters(request.args)
    items = list_public_menu_items(category_id=category_id, filters=filters)
    categories = list_public_categories()
    return render_template(
        "menu/index.html",
        items=items,
        categories=categories,
        selected_category_id=category_id,
        filters=filters,
        filter_options={name: list(enum_cls) for name, enum_cls in MENU_FILTERS.items()},
        search=filters.get("q", ""),
        # The applied search and filters as plain query values, so a
        # category link keeps them (enum members never go into a URL).
        query_filters={name: (value if name == "q" else value.value) for name, value in filters.items()},
        add_form=AddToCartForm(),
    )


@menu_bp.get("/<int:item_id>")
def detail(item_id: int):
    item = get_public_menu_item(item_id)
    if item is None:
        abort(404)
    return render_template("menu/detail.html", item=item, add_form=AddToCartForm())

"""Session-backed cart storage.

The cart is a plain ``{"<menu_item_id>": quantity}`` dict inside Flask's
signed session cookie -- never a separate table. Only a menu item id and a
quantity are ever stored, never a price, a name, or a total. Flask signs
the session with ``SECRET_KEY`` (itsdangerous), so a client can inspect but
cannot alter its contents without invalidating the signature; a tampered
cookie is rejected by Flask before a request ever reaches a view. That is
what makes a session cart "a secure mechanism" for this milestone without a
new database table or an extra dependency.

Nothing here treats a stored id or quantity as final: app/services/cart.py
re-resolves every line against the current MenuItem table on every read,
and checkout re-validates everything again inside its own transaction
(app/services/orders.py).
"""

from __future__ import annotations

from flask import session

_SESSION_KEY = "cart"


def get_cart() -> dict[str, int]:
    return dict(session.get(_SESSION_KEY) or {})


def save_cart(cart: dict[str, int]) -> None:
    if cart:
        session[_SESSION_KEY] = cart
    else:
        session.pop(_SESSION_KEY, None)
    session.modified = True


def clear_cart() -> None:
    session.pop(_SESSION_KEY, None)
    session.modified = True


def merge_carts(anonymous: dict[str, int], existing: dict[str, int]) -> dict[str, int]:
    """CUST-010: one cart from the cart built before signing in and the one
    the session already held.

    The rule: **keep both, and keep the larger quantity per item** -- the
    anonymous cart is the shopper's most recent intent, and silently
    discarding it (what sign-in used to do, STATUS known issue #3) loses
    work; silently *adding* the quantities would be worse, because a shopper
    who re-added the same dish after signing in would get double. Bounds are
    the cart's own (``MAX_QUANTITY_PER_ITEM``, ``MAX_DISTINCT_ITEMS``), and
    every id and quantity is still re-resolved against the live menu on
    every read (``app/services/cart.py``), so a stale or sold-out line in
    either cart cannot survive into checkout.
    """
    from app.services.cart import MAX_DISTINCT_ITEMS, MAX_QUANTITY_PER_ITEM

    merged = dict(existing)
    for key, quantity in anonymous.items():
        try:
            quantity = int(quantity)
        except (TypeError, ValueError):
            continue
        if quantity <= 0:
            continue
        if key not in merged and len(merged) >= MAX_DISTINCT_ITEMS:
            continue                       # the cart is full; keep what is there
        merged[key] = min(max(merged.get(key, 0), quantity), MAX_QUANTITY_PER_ITEM)
    return merged

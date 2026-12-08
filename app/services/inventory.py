"""Inventory (M13): ingredients as stock, recipes, and the movement ledger.

The rule this module exists to keep: **an ingredient's quantity never
changes without a StockMovement row**, written in the same transaction by
``_move``, which updates the quantity with one atomic ``UPDATE … SET
current_quantity = current_quantity + :delta`` (safe under concurrency) and
records the resulting level.

Sales: ``deduct_for_order`` is called by the order service inside the
``→ COMPLETED`` transition's transaction, so the completion and its stock
deduction commit together. It is idempotent -- ``uq_stock_movements_order_
ingredient`` rejects a second SALE row for the same order and ingredient,
and the function skips work already done. Cancelled orders never reach it,
and a completed order can never be cancelled.

Who may do what (routes enforce it with ``require_role``; the service checks
again for ADJUSTMENT): STAFF and ADMIN view inventory and record PURCHASE /
RESTOCK / WASTE; only ADMIN records ADJUSTMENT, edits ingredients and
recipes.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import selectinload

from app.extensions import db
from app.utils.paging import PAGE_SIZE, Page, coerce_page, paged
from app.models.ingredient import Ingredient, StockUnit
from app.models.menu_item import MenuItem
from app.models.menu_item_ingredient import MenuItemIngredient
from app.models.order import Order
from app.models.stock_movement import MovementType, StockMovement
from app.models.user import Role, User
from app.services.audit import commit_with
from app.services.errors import ValidationError
from app.services.access import authorize, authorize_actor
from app.utils.permissions import Permission

_QTY = Decimal("0.001")
MAX_QUANTITY = Decimal("1000000")
MANUAL_TYPES = (MovementType.PURCHASE, MovementType.RESTOCK, MovementType.WASTE, MovementType.ADJUSTMENT)


class InventoryError(ValidationError):
    pass


def _fail(field: str, message: str):
    raise InventoryError({field: [message]})


def _quantity(raw, field: str, *, allow_negative=False, allow_zero=False) -> Decimal:
    try:
        value = Decimal(str(raw).strip()).quantize(_QTY)
    except (InvalidOperation, ValueError):
        _fail(field, "Enter a number.")
    if not value.is_finite() or abs(value) > MAX_QUANTITY:
        _fail(field, "Enter a sensible quantity.")
    if (value < 0 and not allow_negative) or (value == 0 and not allow_zero):
        _fail(field, "Enter a quantity greater than zero." if not allow_negative else "Enter a non-zero quantity.")
    return value


# --- the one writer ------------------------------------------------------------------


def _move(ingredient_id: int, delta: Decimal, movement_type: MovementType, *, actor_id: int | None,
          order_id: int | None = None, note: str | None = None) -> StockMovement:
    """Apply ``delta`` and record it -- no commit (callers own the transaction)."""
    db.session.execute(
        sa.update(Ingredient).where(Ingredient.id == ingredient_id)
        .values(current_quantity=Ingredient.current_quantity + delta)
        .execution_options(synchronize_session=False)
    )
    after = db.session.execute(
        sa.select(Ingredient.current_quantity).where(Ingredient.id == ingredient_id)
    ).scalar_one()
    movement = StockMovement(ingredient_id=ingredient_id, movement_type=movement_type, quantity_change=delta,
                             quantity_after=after, order_id=order_id, actor_id=actor_id,
                             note=(note or "").strip()[:255] or None)
    db.session.add(movement)
    return movement


# --- ingredients ---------------------------------------------------------------------


def save_ingredient(ingredient: Ingredient | None, name, unit, minimum, is_active: bool, *, actor: User | None = None,
                    audit=None) -> Ingredient:
    """Create or edit an ingredient's definition. Never touches its quantity
    -- opening stock is a PURCHASE movement, so it is on the ledger too."""
    # AUTH-009: the service authorizes its actor itself (route bypass resistance).
    authorize_actor(actor, Permission.INVENTORY_MANAGE)
    name = (name or "").strip().lower()
    if not name or len(name) > 80:
        _fail("name", "Name is required (max 80 characters).")
    try:
        unit = StockUnit(unit)
    except ValueError:
        _fail("unit", "Choose a unit.")
    minimum = _quantity(minimum, "minimum_quantity", allow_zero=True)
    ingredient = ingredient or Ingredient()
    ingredient.name, ingredient.unit, ingredient.minimum_quantity, ingredient.is_active = name, unit, minimum, is_active
    db.session.add(ingredient)
    try:
        commit_with(audit, ingredient)
    except IntegrityError:
        db.session.rollback()
        _fail("name", f"An ingredient called {name!r} already exists.")
    return ingredient


def record_movement(ingredient: Ingredient, raw_type, raw_quantity, note: str | None, actor: User, *,
                    audit=None) -> StockMovement:
    """A manual movement. PURCHASE/RESTOCK add, WASTE removes (the quantity
    is entered as a positive amount), ADJUSTMENT is a signed correction and
    is ADMIN only."""
    try:
        movement_type = MovementType(raw_type)
    except ValueError:
        _fail("movement_type", "Choose a movement type.")
    if movement_type not in MANUAL_TYPES:
        _fail("movement_type", "Sales are recorded automatically when an order completes.")
    # AUTH-009: purchases, restocks and waste need inventory.record (the O3.1
    # gap: any actor could record them); an adjustment needs inventory.adjust
    # (Owner, Admin and -- by the approved policy -- Branch Manager).
    authorize(actor, Permission.INVENTORY_ADJUST if movement_type == MovementType.ADJUSTMENT
              else Permission.INVENTORY_RECORD)
    if movement_type in (MovementType.WASTE, MovementType.ADJUSTMENT) and not (note or "").strip():
        _fail("note", "Say why stock is being written off or corrected.")
    signed = movement_type == MovementType.ADJUSTMENT
    quantity = _quantity(raw_quantity, "quantity", allow_negative=signed)
    delta = -quantity if movement_type == MovementType.WASTE else quantity
    movement = _move(ingredient.id, delta, movement_type, actor_id=actor.id, note=note)
    commit_with(audit, movement)
    db.session.refresh(ingredient)
    return movement


# --- recipes ---------------------------------------------------------------------------


def set_recipe(item: MenuItem, quantities: dict[int, str], *, actor: User | None = None, audit=None) -> None:
    """Set per-portion quantities for ingredients already linked to ``item``
    (links come from the menu form). 0 = listed but not stock-tracked."""
    # AUTH-009: the service authorizes its actor itself (route bypass resistance).
    authorize_actor(actor, Permission.MENU_MANAGE)
    links = {link.ingredient_id: link for link in
             db.session.query(MenuItemIngredient).filter_by(menu_item_id=item.id)}
    for ingredient_id, raw in quantities.items():
        link = links.get(ingredient_id)
        if link is None:
            _fail("recipe", "That ingredient is not on this menu item.")
        link.quantity = _quantity(raw, "recipe", allow_zero=True)
    commit_with(audit)


def add_to_recipe(item: MenuItem, ingredient: Ingredient, raw_quantity, *, actor: User | None = None, audit=None) -> None:
    # AUTH-009: the service authorizes its actor itself (route bypass resistance).
    authorize_actor(actor, Permission.MENU_MANAGE)
    quantity = _quantity(raw_quantity, "recipe")
    link = db.session.get(MenuItemIngredient, (item.id, ingredient.id))
    if link is None:
        db.session.add(MenuItemIngredient(menu_item_id=item.id, ingredient_id=ingredient.id, quantity=quantity))
    else:
        link.quantity = quantity
    commit_with(audit)


def recipe_requirements(lines: dict[int, int]) -> dict[int, Decimal]:
    """{ingredient_id: total quantity} needed for {menu_item_id: portions},
    counting only stock-tracked (active, quantity > 0) recipe lines."""
    if not lines:
        return {}
    rows = db.session.execute(
        sa.select(MenuItemIngredient.menu_item_id, MenuItemIngredient.ingredient_id, MenuItemIngredient.quantity)
        .join(Ingredient, Ingredient.id == MenuItemIngredient.ingredient_id)
        .where(MenuItemIngredient.menu_item_id.in_(lines), MenuItemIngredient.quantity > 0, Ingredient.is_active)
    ).all()
    need: dict[int, Decimal] = defaultdict(Decimal)
    for menu_item_id, ingredient_id, per_portion in rows:
        need[ingredient_id] += per_portion * lines[menu_item_id]
    return dict(need)


def shortages(lines: dict[int, int]) -> list[str]:
    """Names of ingredients a cart would need more of than is in stock --
    checked at checkout so customers cannot order what cannot be made.
    Not a reservation: two carts can both pass this check for the same
    scarce stock. That is fine -- the authoritative, concurrency-safe gate
    is at order completion (``deduct_for_order``), which is where a
    shortage is actually refused (M7.4). This check exists only to give an
    honest answer up front, before the customer commits to an order that
    may turn out to be unservable."""
    need = recipe_requirements(lines)
    if not need:
        return []
    stock = db.session.query(Ingredient).filter(Ingredient.id.in_(need)).all()
    return sorted(i.name for i in stock if need[i.id] > i.current_quantity)


# --- sales -----------------------------------------------------------------------------


def deduct_for_order(order_id: int, actor_id: int | None) -> int:
    """SALE movements for a completed order, inside the caller's transaction.
    Returns the number of ingredients deducted; 0 if already done.

    M7.4: this is the authoritative, concurrency-safe stock gate -- the
    checkout-time ``shortages()`` check is advisory only (see its own
    docstring) and two carts can both pass it for the same scarce stock.
    Here, every ingredient the order needs is locked (``SELECT ... FOR
    UPDATE``, in ascending id order so two orders needing overlapping
    ingredients can never deadlock each other) before anything is read or
    changed, so two orders completing for the same ingredient at the same
    instant are serialised by MySQL's row lock, not by application code.
    If locking reveals that any ingredient does not have enough stock left,
    this raises InventoryError and deducts nothing at all for this order --
    the caller (``_apply_transition``) rolls back the whole COMPLETED
    transition on that, so the order's status does not change either. A
    completed order is therefore a guarantee that the stock existed, not
    just a record that someone clicked a button."""
    already = set(db.session.scalars(
        sa.select(StockMovement.ingredient_id).where(StockMovement.order_id == order_id)
    ))
    portions: dict[int, int] = defaultdict(int)
    order = db.session.get(Order, order_id)
    for line in order.items:
        portions[line.menu_item_id] += line.quantity
    needed = {
        ingredient_id: quantity
        for ingredient_id, quantity in recipe_requirements(portions).items()
        if ingredient_id not in already
    }
    if not needed:
        return 0

    locked_quantity = dict(db.session.execute(
        sa.select(Ingredient.id, Ingredient.current_quantity)
        .where(Ingredient.id.in_(needed))
        .order_by(Ingredient.id)
        .with_for_update()
    ).all())
    short = sorted(
        ingredient_id for ingredient_id, required in needed.items()
        if locked_quantity.get(ingredient_id, Decimal(0)) < required
    )
    if short:
        names = sorted(db.session.scalars(sa.select(Ingredient.name).where(Ingredient.id.in_(short))))
        _fail("stock", f"Not enough stock to complete this order: {', '.join(names)}.")

    count = 0
    for ingredient_id, quantity in sorted(needed.items()):
        _move(ingredient_id, -quantity, MovementType.SALE, actor_id=actor_id, order_id=order_id,
              note=f"Order #{order_id}")
        count += 1
    return count


# --- reading -------------------------------------------------------------------------


def list_ingredients() -> list[Ingredient]:
    return db.session.query(Ingredient).order_by(Ingredient.is_active.desc(), Ingredient.name).all()


def movement_totals(since: date) -> dict[int, dict[MovementType, Decimal]]:
    """{ingredient_id: {type: Σ |change|}} since ``since`` -- usage (SALE),
    wastage, purchases/restocks and adjustments per ingredient."""
    rows = db.session.execute(
        sa.select(StockMovement.ingredient_id, StockMovement.movement_type,
                  sa.func.sum(StockMovement.quantity_change))
        .where(StockMovement.created_at >= datetime.combine(since, datetime.min.time()))
        .group_by(StockMovement.ingredient_id, StockMovement.movement_type)
    ).all()
    totals: dict[int, dict[MovementType, Decimal]] = defaultdict(dict)
    for ingredient_id, movement_type, total in rows:
        totals[ingredient_id][movement_type] = Decimal(total)
    return totals


def history(ingredient: Ingredient, limit: int = 200) -> list[StockMovement]:
    return (
        db.session.query(StockMovement).options(selectinload(StockMovement.actor))
        .filter_by(ingredient_id=ingredient.id)
        .order_by(StockMovement.created_at.desc(), StockMovement.id.desc())
        .limit(limit).all()
    )


def recipe_lines(item: MenuItem) -> list[MenuItemIngredient]:
    return (
        db.session.query(MenuItemIngredient).options(selectinload(MenuItemIngredient.ingredient))
        .filter_by(menu_item_id=item.id).all()
    )


def since_days(days: int, today: date) -> date:
    return today - timedelta(days=days - 1)

# --- INV-003: a movement history that is actually reachable ----------------------------


def history_page(ingredient: Ingredient, page: int = 1, *, movement_type=None,
                 page_size: int = PAGE_SIZE) -> Page:
    """One page of an ingredient's movements, newest first.

    ``history()`` above caps at 200 rows with no offset, which means a busy
    ingredient's older movements simply cannot be read -- and stock history
    is the record you go back to precisely when something has gone wrong.
    The optional type filter is applied as an enum, never as text, so an
    unknown value narrows to nothing rather than reaching SQL."""
    query = (
        db.session.query(StockMovement).options(selectinload(StockMovement.actor))
        .filter_by(ingredient_id=ingredient.id)
    )
    if movement_type is not None:
        query = query.filter(StockMovement.movement_type == movement_type)
    return paged(query.order_by(StockMovement.created_at.desc(), StockMovement.id.desc()),
                 page, page_size, {"type": movement_type.value if movement_type else ""})


def coerce_movement_type(raw) -> MovementType | None:
    """A movement type from a query string, or None for "all"."""
    return MovementType(raw) if raw in {t.value for t in MovementType} else None


# --- INV-006: inventory and ingredient-usage reporting ---------------------------------
#
# What the restaurant can honestly be told from the rows it already has:
# how much of each ingredient was consumed, wasted, bought and corrected
# over a period, and where each ingredient stands now against its minimum.
#
# **No money.** Valuing stock needs a costing method (D-INV-01, undecided)
# and per-purchase prices the application does not record; ingredient costs
# are a known gap (#36) and remain excluded scope. A report that invented a
# value would be worse than one that declines to.


@dataclass
class IngredientUsage:
    ingredient: Ingredient
    consumed: Decimal          # used by completed orders (SALE)
    wasted: Decimal
    purchased: Decimal         # PURCHASE + RESTOCK
    adjusted: Decimal          # signed corrections
    movements: int

    @property
    def wastage_share(self) -> Decimal:
        """Wasted as a share of everything that left the shelf. The number a
        kitchen actually acts on -- 2 kg wasted means nothing until you know
        whether 3 kg or 300 kg went out."""
        out = self.consumed + self.wasted
        if out <= 0:
            return Decimal("0.0")
        return (self.wasted * 100 / out).quantize(Decimal("0.1"))


@dataclass
class InventoryReport:
    start: date
    end: date
    label: str
    rows: list
    below_minimum: list


def build_inventory_report(start: date, end: date, label: str) -> InventoryReport:
    lo = datetime.combine(start, datetime.min.time())
    hi = datetime.combine(end + timedelta(days=1), datetime.min.time())

    grouped = db.session.execute(
        sa.select(StockMovement.ingredient_id, StockMovement.movement_type,
                  sa.func.sum(StockMovement.quantity_change), sa.func.count())
        .where(StockMovement.created_at >= lo, StockMovement.created_at < hi)
        .group_by(StockMovement.ingredient_id, StockMovement.movement_type)
    ).all()

    by_ingredient: dict[int, dict] = {}
    for ingredient_id, movement_type, total, count in grouped:
        bucket = by_ingredient.setdefault(ingredient_id, {"counts": 0})
        bucket[movement_type] = Decimal(str(total or 0))
        bucket["counts"] += count

    rows = []
    for ingredient in list_ingredients():
        bucket = by_ingredient.get(ingredient.id, {})
        # SALE and WASTE are stored as negative changes; report them as the
        # positive amounts a human would say out loud.
        rows.append(IngredientUsage(
            ingredient=ingredient,
            consumed=abs(bucket.get(MovementType.SALE, Decimal("0"))),
            wasted=abs(bucket.get(MovementType.WASTE, Decimal("0"))),
            purchased=(bucket.get(MovementType.PURCHASE, Decimal("0"))
                       + bucket.get(MovementType.RESTOCK, Decimal("0"))),
            adjusted=bucket.get(MovementType.ADJUSTMENT, Decimal("0")),
            movements=bucket.get("counts", 0),
        ))
    # Busiest first: an ingredient nothing happened to is not what an owner
    # opened this page for.
    rows.sort(key=lambda r: (-(r.consumed + r.wasted), r.ingredient.name))
    return InventoryReport(
        start=start, end=end, label=label, rows=rows,
        # is_low is the model's own rule (Ingredient.is_low); the report
        # must not re-state the low-stock threshold in a second place.
        below_minimum=[i for i in list_ingredients() if i.is_low],
    )

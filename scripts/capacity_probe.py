"""NFR-001 — a capacity probe: seed a realistic installation and measure it.

What this is for
----------------
NFR-001's approved requirement is **at least 1,000 registered customer
accounts with realistic order history**. Its *acceptance thresholds* —
response-time SLOs, concurrency, throughput, resource limits — depend on
**D-NFR-01, which is undecided**, so nothing here claims the requirement is
met. What it does is produce the measurement that any such claim would have
to rest on, and that the DC3/DC5 pagination work (POS-014, ADMIN-017) was
done to make possible at all: before it, the staff queue and the admin
lists loaded every row, so "measure at 1,000 accounts" had a predictable
and uninteresting answer.

What it does
------------
Seeds a **disposable** database — never a developer or production one; it
refuses to run against anything but a throwaway file or an explicitly named
test database — with N customers, orders spread over a realistic period,
payments, and reservations. Then it times the queries behind the pages that
grow with the data, and reports each one.

How to read the output
----------------------
The timings are from one machine, single-threaded, with no HTTP, no
template rendering and no concurrency. They are useful for exactly one
thing: showing whether a query's cost grows with the size of the
restaurant's history or stays flat. A page whose query is flat at 10,000
orders will stay flat; one that grows will not survive a year of trading.
Nothing here is a statement about a real server under load, or about what
a customer experiences.

**Which engine.** Until DC15 this probe accepted a SQLite file and nothing
else, so every figure it had ever produced was a SQLite figure while the
product runs on MySQL -- a poor position from which to answer D-NFR-01. It
now also accepts a MySQL database whose name ends in ``_test``, and the
output names the engine it measured. The two sets of figures are not
comparable with each other and neither is a capacity claim; what transfers
between them is the *shape* -- flat or growing.

Usage::

    python scripts/capacity_probe.py --customers 1000 --orders-per-customer 10

    python scripts/capacity_probe.py --customers 1000 --orders-per-customer 10         --database-url "mysql+pymysql://USER:PASSWORD@127.0.0.1:3306/quick_junction_test"

"""

from __future__ import annotations

import argparse
import os
import random
import statistics
import sys
import tempfile
import time
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))


def _database_name(url: str) -> str:
    """The database a URL names, without its query string."""
    tail = url.rsplit("/", 1)[-1]
    return tail.split("?", 1)[0]


def _redacted(url: str) -> str:
    """A URL safe to print.

    The probe's whole output exists to be pasted into a report, and a MySQL
    URL carries the application account's password in it. Found in DC15, on
    the very first MySQL run, in the script's own first line of output.

    Split rather than matched: a password may itself contain ``@`` or ``:``,
    and the first regex written for this leaked the tail of one that did.
    The credentials are everything before the **last** ``@`` of the
    authority, which is the only reading that is always right.
    """
    scheme, sep, rest = url.partition("://")
    if not sep or "@" not in rest:
        return url
    authority, slash, tail = rest.partition("/")
    if "@" not in authority:
        return url
    credentials, _, host = authority.rpartition("@")
    user = credentials.split(":", 1)[0]
    return f"{scheme}://{user}:***@{host}{slash}{tail}"


def _refuse_non_disposable(url: str) -> None:
    """Never touch a database somebody cares about.

    The probe writes tens of thousands of rows and then throws them away;
    pointing it at a developer database would be destructive, so the check
    is an allow-list rather than a blocklist.

    Two shapes are allowed, and nothing else:

    * **A throwaway SQLite file** whose name contains ``capacity_probe``,
      which is what the probe makes for itself when given no target.
    * **A MySQL database whose name ends in** ``_test`` — the same rule
      ``tests/conftest.py`` and ``scripts/verify_mysql.py`` enforce — and
      which is **not** the database ``DATABASE_URL`` points at. MySQL was
      added in DC15: until then the probe could only measure SQLite, so the
      production engine had no capacity figures at all, which is a poor
      position from which to answer D-NFR-01.
    """
    if url.startswith("sqlite:///") and (
        "capacity_probe" in url or url.startswith("sqlite:///:memory:")
    ):
        return

    if url.startswith(("mysql://", "mysql+pymysql://")):
        name = _database_name(url)
        if not name:
            raise SystemExit("capacity_probe: the URL names no database.")
        if not name.endswith("_test"):
            raise SystemExit(
                f"capacity_probe refuses to run against {name!r}.\n"
                "A MySQL target's name must end in '_test' -- the same rule\n"
                "tests/conftest.py and scripts/verify_mysql.py enforce. The probe\n"
                "drops and recreates every table, so this is the only thing\n"
                "standing between it and a database somebody depends on."
            )
        configured = os.environ.get("DATABASE_URL", "")
        if configured and _database_name(configured) == name:
            raise SystemExit(
                f"capacity_probe refuses to run against {name!r}: it is the database\n"
                "DATABASE_URL points at. Create a separate throwaway database."
            )
        return

    raise SystemExit(
        "capacity_probe refuses to run against this database.\n"
        f"  url: {url}\n"
        "It seeds and discards tens of thousands of rows, so it accepts only a\n"
        "throwaway SQLite file whose name contains 'capacity_probe', or a MySQL\n"
        "database whose name ends in '_test'.\n"
        "Run it with no --database-url and it will make its own SQLite file."
    )


def seed(app, customers: int, orders_per_customer: int, days: int) -> dict:
    """Build a plausible trading history. Returns what was created."""
    from app.extensions import db
    from app.models.category import Category
    from app.models.ingredient import Ingredient, StockUnit
    from app.models.menu_item import Cuisine, DietaryType, MenuItem, SpiceLevel
    from app.models.order import Order, OrderItem, OrderSource, OrderStatus
    from app.models.payment_ledger import LedgerEntryType, PaymentLedgerEntry
    from app.models.restaurant_table import RestaurantTable
    from app.models.user import Role, User
    from app.utils.security import hash_password

    rng = random.Random(20261120)                     # reproducible
    now = datetime.utcnow()

    with app.app_context():
        # On MySQL the target is a shared *_test database that may still hold
        # tables from an earlier run, and create_all() does not update an
        # existing table -- the trap that produced known issue #47. Start from
        # nothing, so a run measures this seed and not its predecessor's
        # leftovers. On SQLite the file is new, so this is a no-op.
        db.drop_all()
        db.create_all()

        staff = User(username="probe_staff", email="probe_staff@example.invalid",
                     password_hash=hash_password("probe-password-1"),
                     role=Role.STAFF, is_active=True, staff_approved=True)
        db.session.add(staff)

        category = Category(name="Mains", description=None, is_active=True)
        db.session.add(category)
        db.session.flush()

        items = []
        for n in range(24):
            item = MenuItem(category_id=category.id, name=f"Dish {n:02d}", description=None,
                            price=Decimal(f"{150 + n * 10}.00"), cuisine=Cuisine.INDIAN,
                            spice_level=SpiceLevel.MEDIUM, dietary_type=DietaryType.VEGETARIAN,
                            is_available=True)
            items.append(item)
        tables = [RestaurantTable(name=f"T{n:02d}", capacity=4) for n in range(20)]
        db.session.add_all(items + tables)
        db.session.add(Ingredient(name="rice", unit=StockUnit.KILOGRAM,
                                  current_quantity=Decimal("5000")))
        db.session.flush()

        people = []
        for n in range(customers):
            people.append(User(username=f"probe_customer_{n:05d}",
                               email=f"probe_customer_{n:05d}@example.invalid",
                               password_hash="x" * 60, role=Role.CUSTOMER, is_active=True))
            if len(people) % 500 == 0:
                db.session.add_all(people[-500:])
                db.session.flush()
        db.session.add_all(people[-(len(people) % 500 or 500):])
        db.session.flush()

        orders = payments = 0
        batch = []
        for person in people:
            for _ in range(orders_per_customer):
                placed = now - timedelta(days=rng.random() * days,
                                         minutes=rng.randrange(0, 1440))
                chosen = rng.sample(items, rng.randint(1, 3))
                subtotal = sum(i.price * 2 for i in chosen)
                tax = (subtotal * Decimal("0.13")).quantize(Decimal("0.01"))
                total = subtotal + tax
                status = rng.choices(
                    [OrderStatus.COMPLETED, OrderStatus.CANCELLED, OrderStatus.PENDING],
                    weights=[88, 7, 5])[0]
                order = Order(
                    user_id=person.id, status=status, source=OrderSource.ONLINE,
                    subtotal=subtotal, tax_rate=Decimal("13.00"), tax_amount=tax,
                    discount_amount=Decimal("0.00"), total=total,
                    amount_settled=Decimal("0.00"), created_at=placed, updated_at=placed,
                )
                db.session.add(order)
                db.session.flush()
                for item in chosen:
                    db.session.add(OrderItem(
                        order_id=order.id, menu_item_id=item.id,
                        item_name_snapshot=item.name, unit_price_snapshot=item.price,
                        quantity=2, line_total=item.price * 2))
                if status is OrderStatus.COMPLETED and rng.random() < 0.93:
                    db.session.add(PaymentLedgerEntry(
                        order_id=order.id, entry_type=LedgerEntryType.PAYMENT,
                        amount=total, refunded_amount=Decimal("0.00"),
                        corrected_amount=Decimal("0.00"), method="cash",
                        recorded_by_id=staff.id, created_at=placed))
                    order.amount_settled = total
                    payments += 1
                orders += 1
            batch.append(person)
            if len(batch) % 100 == 0:
                db.session.commit()
        db.session.commit()

        return {"customers": customers, "orders": orders, "payments": payments,
                "items": len(items), "tables": len(tables)}


def measure(app, repeats: int) -> list[tuple[str, float, str]]:
    """Time each query behind a page that grows with the data."""
    from app.extensions import db
    from app.models.user import Role, User
    from app.services.accounts import account_history, search_accounts
    from app.services.inventory import build_inventory_report
    from app.services.orders import list_orders_for_staff_page, list_orders_for_user_page
    from app.services.sales import (
        build_operations_report,
        build_report,
        db_today,
        top_items,
        totals_for,
    )

    results = []

    with app.app_context():
        customer = db.session.query(User).filter_by(role=Role.CUSTOMER).first()
        today = db_today()
        month_start = today.replace(day=1)
        year_start = today - timedelta(days=365)

        probes = [
            ("staff queue, active (page 1)",
             lambda: list_orders_for_staff_page(1), "bounded"),
            ("staff queue, all orders (page 1)",
             lambda: list_orders_for_staff_page(1, status="all"), "bounded"),
            ("staff queue, all orders (page 50)",
             lambda: list_orders_for_staff_page(50, status="all"), "bounded"),
            ("staff queue, unpaid filter",
             lambda: list_orders_for_staff_page(1, status="unpaid"), "bounded"),
            ("staff queue, order-number search",
             lambda: list_orders_for_staff_page(1, query_text="#1", status="all"), "bounded"),
            ("customer's own history (page 1)",
             lambda: list_orders_for_user_page(customer.id, 1), "bounded"),
            ("account search by name",
             lambda: search_accounts(Role.CUSTOMER, "probe_customer_004"), "bounded"),
            ("one account's full history",
             lambda: account_history(customer), "bounded"),
            ("sales report, this month",
             lambda: build_report(month_start, today, "m"), "grows with range"),
            ("sales totals, this month",
             lambda: totals_for(month_start, today), "grows with range"),
            ("sales report, twelve months",
             lambda: build_report(year_start, today, "y"), "grows with range"),
            ("menu performance, twelve months",
             lambda: top_items(year_start, today), "grows with range"),
            ("operations report, this month",
             lambda: build_operations_report(month_start, today, "m"), "grows with range"),
            ("inventory report, this month",
             lambda: build_inventory_report(month_start, today, "m"), "grows with range"),
        ]

        for label, call, kind in probes:
            timings = []
            for _ in range(repeats):
                db.session.expire_all()
                started = time.perf_counter()
                call()
                timings.append((time.perf_counter() - started) * 1000)
            results.append((label, statistics.median(timings), kind))

    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--customers", type=int, default=1000)
    parser.add_argument("--orders-per-customer", type=int, default=10)
    parser.add_argument("--days", type=int, default=365)
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--database-url", default=None,
                        help="A throwaway SQLite file, or a MySQL database whose "
                             "name ends in _test. A SQLite file is created if omitted.")
    args = parser.parse_args()

    temp_dir = None
    url = args.database_url
    if url is None:
        temp_dir = tempfile.mkdtemp(prefix="qj_capacity_probe_")
        url = "sqlite:///" + os.path.join(temp_dir, "capacity_probe.db").replace("\\", "/")
    _refuse_non_disposable(url)

    os.environ["DATABASE_URL"] = url
    os.environ["SECRET_KEY"] = "capacity-probe-not-a-real-secret"

    from app import create_app

    app = create_app("testing")
    app.config.update(SQLALCHEMY_DATABASE_URI=url, TESTING=True, WTF_CSRF_ENABLED=False)

    print(f"database: {_redacted(url)}")
    print(f"seeding {args.customers} customers x {args.orders_per_customer} orders "
          f"over {args.days} days ...", flush=True)
    started = time.perf_counter()
    created = seed(app, args.customers, args.orders_per_customer, args.days)
    print(f"seeded in {time.perf_counter() - started:.1f}s: "
          + ", ".join(f"{v} {k}" for k, v in created.items()))
    print()

    engine = "MySQL" if url.startswith(("mysql://", "mysql+pymysql://")) else "SQLite"
    print(f"timings are the median of {args.repeats} runs, local {engine}, no HTTP, "
          "no rendering, no concurrency")
    print(f"{'query':<42}{'median ms':>12}   shape")
    print("-" * 78)
    for label, median, kind in measure(app, args.repeats):
        print(f"{label:<42}{median:>12.2f}   {kind}")
    print()
    print("No capacity claim is made. D-NFR-01 (response-time, concurrency and")
    print("throughput targets) is undecided, so there is nothing to compare these")
    print("figures against. What they show is which queries stay flat as the")
    print("restaurant's history grows.")

    if temp_dir:
        print(f"\n(discard: {temp_dir})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

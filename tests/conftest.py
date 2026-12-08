"""Shared pytest fixtures.

The testing configuration points at an in-memory SQLite database, so the
suite runs with no MySQL server and touches no real data.
"""

from __future__ import annotations

import contextlib
import os
import re

import pytest
import sqlalchemy as sa
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError, OperationalError
from flask import Flask
from flask.testing import FlaskClient

from decimal import Decimal

from app import create_app
from app.extensions import db as _db
from app.models.category import Category
from app.models.enums import Cuisine, DietaryType, SpiceLevel
from app.models.menu_item import MenuItem
from app.models.user import Role, User
from app.utils.ratelimit import reset_local_counters
from app.utils.security import hash_password

_CSRF_TAG_RE = re.compile(r'<input[^>]*name="csrf_token"[^>]*>')
_VALUE_RE = re.compile(r'value="([^"]+)"')


def assert_disposable_test_database(uri: str) -> None:
    """Every test drop_all()s its database. An opt-in MySQL run
    (TEST_DATABASE_URL) must therefore target a dedicated ``*_test`` database
    and never the application's own DATABASE_URL."""
    url = make_url(uri)
    if url.get_backend_name() == "sqlite":
        return
    app_db = make_url(os.environ["DATABASE_URL"]).database if os.environ.get("DATABASE_URL") else None
    assert url.database and url.database.endswith("_test") and url.database != app_db, (
        f"refusing to run tests against database {url.database!r}")


def rejected_by_check_constraint():
    """A CHECK violation surfaces as IntegrityError on SQLite but as
    OperationalError (errno 3819) through PyMySQL. The message match keeps a
    genuine operational failure (e.g. a lost connection) from passing."""
    return pytest.raises((IntegrityError, OperationalError), match=r"(?i)check constraint")


def wipe_mysql_schema(uri: str) -> None:
    """Drops every table the database at ``uri`` currently has. No-op for
    anything that is not a MySQL URL (SQLite tests never need this -- each
    gets a fresh in-memory database for free).

    Shared by two different callers that both need "leave this shared
    MySQL *_test database exactly as empty as a fresh one, regardless of
    what the last thing to touch it did": _fresh_schema_for_mysql_migration_tests
    below (runs this *before* every "migration"-named test, since an opt-in
    MySQL run shares one database across the whole suite and one test's
    leftovers would otherwise break the next), and
    tests/test_payment_ledger_migration.py's own
    ``_cleanup_shared_mysql_schema`` fixture (runs this *after* the two
    tests that write directly into that shared database via their own
    ``_mysql_app()``, bypassing the standard ``app``/``db`` fixture
    entirely -- including after a test whose entire point is proving a
    downgrade is correctly *refused*, which by design leaves the upgraded
    schema, and whatever it seeded, still standing when the test body
    itself ends)."""
    if not uri.startswith("mysql"):
        return
    assert_disposable_test_database(uri)
    engine = sa.create_engine(uri)
    with engine.begin() as conn:
        conn.execute(sa.text("SET FOREIGN_KEY_CHECKS = 0"))
        for table in sa.inspect(conn).get_table_names():
            conn.execute(sa.text(f"DROP TABLE `{table}`"))  # names come from the server, not input
        conn.execute(sa.text("SET FOREIGN_KEY_CHECKS = 1"))
    engine.dispose()


@pytest.fixture(autouse=True)
def _fresh_schema_for_mysql_migration_tests(request):
    """Migration tests assume an empty database. On SQLite each gets a fresh
    in-memory one for free; an opt-in MySQL run shares one ``*_test``
    database, so wipe it first or one test's leftovers break the next.

    Wiped **after** as well as before, which matters for every test that is
    not a migration test. A migration test legitimately leaves the schema at
    whatever revision it was exercising -- part-way through a downgrade, say,
    or deliberately at a pre-O2 revision. The ``app`` fixture calls
    ``create_all()``, and that only creates tables which are *missing*: it
    will not bring an existing ``audit_logs`` up to the current definition.
    So a module running after a migration module inherited that older schema
    and failed on the narrower CHECK ('membership_created' is not in the
    pre-O2 allow-list), as errors with no obvious owner, far from the cause.
    Leaving the shared database empty makes the next module's
    ``create_all()`` build the current schema from the models, which is what
    it is entitled to assume.
    """
    on_mysql = os.environ.get("TEST_DATABASE_URL", "")
    is_migration_module = "migration" in request.module.__name__
    if is_migration_module:
        wipe_mysql_schema(on_mysql)
    yield
    if is_migration_module:
        wipe_mysql_schema(on_mysql)


def _register_test_probes(application: Flask) -> None:
    """Identity/role probes for the auth-boundary tests. They used to be real
    routes (``/account/me|staff|admin``); M2 removed those from the product,
    so they exist only on the test app and are never registered by
    ``create_app``."""
    from flask import Blueprint, jsonify

    from app.utils.authorization import get_current_user, login_required, require_role

    probes = Blueprint("test_probes", __name__, url_prefix="/_test")

    @probes.get("/me")
    @login_required
    def me():
        user = get_current_user()
        return jsonify(username=user.username, role=user.role.value)

    @probes.get("/staff")
    @require_role(Role.STAFF, Role.ADMIN)
    def staff_only():
        return jsonify(message="staff access confirmed")

    @probes.get("/admin")
    @require_role(Role.ADMIN)
    def admin_only():
        return jsonify(message="admin access confirmed")

    application.register_blueprint(probes)


@pytest.fixture(autouse=True)
def _fresh_rate_limit_counters():
    """Every rate-limit policy's in-memory counters start empty in each test,
    so one test's requests (all from 127.0.0.1) never throttle the next."""
    reset_local_counters()
    yield
    reset_local_counters()


@pytest.fixture
def app() -> Flask:
    application = create_app("testing")
    _register_test_probes(application)
    assert_disposable_test_database(application.config["SQLALCHEMY_DATABASE_URI"])
    with application.app_context():
        _db.create_all()
        yield application
        _db.session.remove()
        _db.drop_all()


@pytest.fixture(autouse=True)
def _clear_ledger_self_references(request):
    """SQLite enforces ON DELETE RESTRICT even while dropping the whole
    self-referencing payment_ledger_entries table (a real sqlite3
    limitation -- 'FOREIGN KEY constraint failed' straight out of DROP
    TABLE; InnoDB has no such issue dropping a table regardless of its own
    FK content). Break the self-reference (a refund's reversed_entry_id)
    before the ``app`` fixture's drop_all() runs; this changes nothing
    about the RESTRICT the schema itself enforces at runtime. Global
    (M7.5.3): any test that records a ledger refund needs this, not only
    the payment-ledger model/service test files.

    M7.5.3.7 correction: this used to depend on ``app`` directly, which
    forced pytest to activate the shared app/db fixture -- and so the
    shared TEST_DATABASE_URL database under CI -- for *every* test in the
    suite, including ones that build their own, independent application
    (tests/test_payment_ledger_migration.py's ``_app()`` helper, now
    correctly isolated to its own SQLite engine). Those tests never
    request ``app``/``db`` as pytest fixtures at all, so under MySQL CI
    this surfaced as a teardown error ('payment_ledger_entries doesn't
    exist') against the shared database they were never touching on
    purpose. ``request.fixturenames`` lists ``app`` whenever a test
    requests it directly or via ``db`` (which depends on it); checking
    that first and fetching ``app`` lazily only when it is already needed
    preserves the exact same cleanup, in the exact same order relative to
    ``app``'s own ``drop_all()`` (``getfixturevalue()`` registers that
    dependency too), without ever activating ``app`` for a test that
    never asked for it.

    The fetch happens *before* ``yield``, not after: ``getfixturevalue()``
    only registers a correct teardown-ordering dependency when called
    during setup. Called after ``yield`` instead, ``app`` -- having no
    declared relationship to this fixture -- can and did finalize first,
    making this fixture's own teardown run against an already-torn-down
    fixture ('fixture value for "app" is not available')."""
    needs_cleanup = "app" in request.fixturenames
    if needs_cleanup:
        request.getfixturevalue("app")
    yield
    if not needs_cleanup:
        return
    _db.session.execute(sa.text("DELETE FROM payment_ledger_entries WHERE reversed_entry_id IS NOT NULL"))
    _db.session.execute(sa.text("DELETE FROM payment_ledger_entries"))
    _db.session.commit()


def ensure_installation_identity():
    """The one Organization, Branch and Installation row that migration
    4c7e2a9f1b38 gives every real database, created if absent and reused if
    present. Returns (organization, branch)."""
    from app.models.installation import Branch, Installation, Organization

    installation = _db.session.get(Installation, 1)
    if installation is not None:
        branch = installation.branch
        return branch.organization, branch
    organization = Organization(name="TAVORA")
    branch = Branch(organization=organization, name="TAVORA")
    _db.session.add_all([organization, branch, Installation(id=1, branch=branch)])
    _db.session.commit()
    return organization, branch


@pytest.fixture
def installation_identity(db):
    """Opt-in (O2): the installation identity every real database has.
    ``create_all()`` builds none, and since O2 the account-creation paths
    (``create_admin``, ``invite_staff``) refuse to run without them.

    Deliberately not autouse: O1's own tests assert behaviour with no
    identity at all. Idempotent with ``make_user``'s workforce enrollment,
    which creates the same identity on first need. Returns (organization,
    branch)."""
    return ensure_installation_identity()


@pytest.fixture
def client(app: Flask) -> FlaskClient:
    return app.test_client()


@pytest.fixture
def db(app: Flask):
    return _db


WORKFORCE_ROLES = (Role.OWNER, Role.ADMIN, Role.MANAGER, Role.STAFF)


def _schema_has_memberships() -> bool:
    """True on the current schema. Migration tests seed *historical* schemas
    (before O1/O2) through the same helpers; an account on those had no
    membership in production either, so none is created."""
    inspector = sa.inspect(_db.session.connection())
    return all(inspector.has_table(t) for t in ("installation", "organization_memberships", "branch_assignments"))


def make_user(username: str = "alice", email: str = "alice@example.com", password: str = "correct-horse-1",
              role: Role = Role.CUSTOMER, is_active: bool = True,
              staff_approved: bool | None = None, enroll: bool = True) -> User:
    """Insert a user directly, bypassing HTTP -- for tests that need an
    account to already exist (login, authorization checks).

    A directly inserted STAFF account stands for one an operator provisioned,
    so it is approved unless the test asks for a pending one.

    **A workforce account is enrolled exactly as production creates one**
    (DC1, AUTH-008): every real database carries the installation identity
    (migration 4c7e2a9f1b38) and every workforce account an active
    membership and branch assignment (``create-admin``, ``invite_staff``,
    the O2 backfill). Since route authorization resolves that context, an
    un-enrolled account is a broken one and is refused -- so the helper builds
    the real shape by default. ``enroll=False`` keeps the bare row, for the
    tests that construct membership state themselves or assert on its
    absence."""
    user = User(
        username=username,
        email=email,
        password_hash=hash_password(password),
        role=role,
        is_active=is_active,
        staff_approved=(role == Role.STAFF) if staff_approved is None else staff_approved,
    )
    _db.session.add(user)
    if enroll and role in WORKFORCE_ROLES and _schema_has_memberships():
        from app.services.organization import enroll_new_account

        _db.session.flush()
        organization, branch = ensure_installation_identity()
        enroll_new_account(user, organization, branch)
    _db.session.commit()
    return user


@contextlib.contextmanager
def seeding_a_historical_schema():
    """For migration tests only, around the *seeding* of a schema older than
    O2 (before ``organization_memberships`` existed).

    Those tests populate an old revision through today's services, so the
    data looks like what a trading restaurant really had. Two things make
    that impossible to do *directly* at an old revision, and this helper
    deals with both:

    1. **Authorization.** Today's services authorize their actor from a
       membership (DC1, AUTH-009) -- a table that does not exist at those
       revisions, and a layer that did not exist then either. Inside this
       block those calls are no-ops. Nothing is asserted while it is
       active, and every authorization test runs without it.

    2. **Columns added since.** The ORM always maps *today's* model, so any
       query of ``Order`` selects every column the model has -- including
       ones a later migration added (DC3's ``orders.notes``,
       ``order_items.notes``, ``orders.items_changed_at``). At an older
       schema those columns do not exist and the read fails. So the seeding
       runs at **head**, where the model and the schema agree, and the
       database is then migrated back down to exactly the revision the
       caller was at. The data stays; only the schema moves. Each
       downgrade in that chain is one these same test modules exercise
       directly, so this is not a path that only exists for the fixture.

    The caller's revision is read from ``alembic_version`` on entry and
    restored on exit, so call sites need no change. The round trip is taken
    **only** when the live schema is actually missing a mapped column --
    this helper is used widely, and most callers are at a revision where
    the model already fits, so they pay one inspector pass and nothing
    more."""
    import importlib
    import pkgutil
    from unittest import mock

    import sqlalchemy as _sa
    from flask_migrate import downgrade, upgrade

    import app.services as services_pkg

    def _version():
        with _db.engine.connect() as conn:
            if not _sa.inspect(conn).has_table("alembic_version"):
                return None
            return conn.execute(_sa.text("SELECT version_num FROM alembic_version")).scalar()

    def _schema_is_behind_the_model():
        """True when the live schema lacks a column today's ORM maps.

        This is the only case that needs the migration round trip, and most
        callers are not in it -- so the check keeps the common path as cheap
        as it was before the round trip existed. One inspector pass is
        nothing beside twenty-odd migrations."""
        with _db.engine.connect() as conn:
            inspector = _sa.inspect(conn)
            present = set(inspector.get_table_names())
            for mapper in _db.Model.registry.mappers:
                table = mapper.local_table
                if table is None or table.name not in present:
                    continue          # a table this revision does not have yet is fine:
                                      # the seed simply does not touch it
                live = {c["name"] for c in inspector.get_columns(table.name)}
                if {c.name for c in table.columns} - live:
                    return True
        return False

    started_at = _version()
    migrate_back = started_at is not None and _schema_is_behind_the_model()
    if migrate_back:
        _db.session.commit()
        _db.session.remove()
        upgrade()                      # seed where the model and the schema agree

    patches = []
    for info in pkgutil.iter_modules(services_pkg.__path__):
        module = importlib.import_module(f"app.services.{info.name}")
        for name in ("authorize", "authorize_actor", "authorize_target"):
            if module.__name__ != "app.services.access" and hasattr(module, name):
                patches.append(mock.patch.object(module, name, lambda *args, **kwargs: None))
    for patch in patches:
        patch.start()
    try:
        yield
    finally:
        for patch in patches:
            patch.stop()
        if migrate_back and _version() != started_at:
            _db.session.commit()
            _db.session.remove()
            downgrade(revision=started_at)


def admin_actor(username: str = "ledger_admin") -> User:
    """An enrolled Organization Admin, created on first use and reused after.

    For service calls that need a permission only Owners and Admins hold --
    refunds above all (``refunds.create``). Before DC1 several tests passed a
    STAFF account there because the service never checked; since AUTH-009
    it does, so the actor is now one the approved policy allows."""
    existing = _db.session.query(User).filter_by(username=username).one_or_none()
    if existing is not None:
        return existing
    return make_user(username=username, email=f"{username}@example.com", role=Role.ADMIN)


def make_category(name: str = "Starters", is_active: bool = True) -> Category:
    category = Category(name=name, description=None, is_active=is_active)
    _db.session.add(category)
    _db.session.commit()
    return category


def make_menu_item(
    category: Category | None = None,
    name: str = "Paneer Tikka",
    price: str = "199.00",
    cuisine: Cuisine = Cuisine.INDIAN,
    spice_level: SpiceLevel = SpiceLevel.MEDIUM,
    dietary_type: DietaryType = DietaryType.VEGETARIAN,
    is_available: bool = True,
) -> MenuItem:
    """Insert a menu item directly, bypassing HTTP/the service layer -- for
    tests that need one to already exist."""
    if category is None:
        category = make_category()
    item = MenuItem(
        category_id=category.id,
        name=name,
        description=None,
        price=Decimal(price),
        cuisine=cuisine,
        spice_level=spice_level,
        dietary_type=dietary_type,
        is_available=is_available,
    )
    _db.session.add(item)
    _db.session.commit()
    return item


def make_legacy_payment(order, actor, *, method: str = "cash", amount: str | None = None):
    """Insert a legacy ``payments`` row directly, bypassing
    app/services/payments.py (retired M7.5.4.7) -- for tests that need the
    pre-cutover 'payments row, no ledger entry' shape
    scripts/reconcile_payment_ledger.py exists to repair. Mirrors the
    retired ``record_payment``'s own defaults: the full order total, method
    ``cash`` unless given otherwise."""
    from app.models.payment import Payment, PaymentMethod

    payment = Payment(
        order_id=order.id,
        method=PaymentMethod(method),
        amount=Decimal(amount) if amount is not None else order.total,
        recorded_by_id=actor.id,
    )
    _db.session.add(payment)
    _db.session.commit()
    return payment


def refund_legacy_payment(payment, amount, reason: str | None = None):
    """Apply a refund directly to a legacy ``payments`` row, bypassing the
    retired ``refund_payment``. Not a re-implementation of its validation --
    callers needing to exercise refund-bound checking use
    ``refund_ledger_payment`` instead; this is a fixture-construction
    convenience only."""
    from datetime import datetime

    payment.refunded_amount = Decimal(str(amount))
    payment.refunded_at = datetime.utcnow()
    payment.refund_reason = reason
    _db.session.commit()
    return payment


def csrf_token(client: FlaskClient, get_url: str) -> str:
    """Fetch a form page and pull its CSRF token, the way a browser would
    submit it back."""
    response = client.get(get_url)
    tag_match = _CSRF_TAG_RE.search(response.get_data(as_text=True))
    assert tag_match, f"no CSRF field found on {get_url}"
    value_match = _VALUE_RE.search(tag_match.group(0))
    assert value_match, f"CSRF field on {get_url} has no value"
    return value_match.group(1)

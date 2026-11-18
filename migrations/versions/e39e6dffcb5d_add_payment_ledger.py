"""add payment ledger

Revision ID: e39e6dffcb5d
Revises: c2d5f8a1b3e6
Create Date: 2026-11-04 21:00:00.000000

Milestone 7.5.1 (payment ledger foundation).

``payment_ledger_entries`` is the new append-only financial ledger: one row
per payment, refund, adjustment or correction. This revision only creates
the schema and backfills history from the existing ``payments`` table -- no
application code writes to it yet (a later milestone wires the payment/
refund services to it). ``payments`` / ``Payment`` stay authoritative and
are neither touched nor removed here.

Backfill, for every existing ``payments`` row:
  - one 'payment' ledger entry, preserving order_id, amount, method,
    recorded_by_id and captured_at (-> created_at). refunded_amount is
    carried over as the final historical total (not replayed event by
    event); corrected_amount starts at 0 -- nothing in the legacy schema
    ever recorded a correction.
  - if refunded_amount > 0, one 'refund' ledger entry (amount =
    -refunded_amount, reversed_entry_id = the payment entry above, reason =
    refund_reason, created_at = refunded_at, falling back to captured_at in
    the data-theoretic case of a positive refunded_amount with no
    refunded_at). recorded_by_id is NULL: the legacy schema does not
    reliably preserve who issued a refund -- the only entry_type this
    schema permits that for (ck_payment_ledger_entries_recorded_by_presence);
    payment/adjustment/correction always require it.
  - orders.amount_settled is set to amount - refunded_amount for every
    order with a payment; it keeps its default (0) for orders with none.
    Nothing is invented for orders that were never paid.

The backfill is guarded by NOT EXISTS, so it is safe to run again (e.g.
after a retry) without duplicating ledger rows.

Downgrade safety is mandatory and, once anything beyond this migration's own
historical backfill exists, destructive-refusing by design:

  _preflight_downgrade (read-only) refuses if:
    - an order has more than one 'payment' ledger entry,
    - any 'adjustment' or 'correction' entry exists,
    - a payment has more than one linked 'refund' entry,
    - a payment's refunded_amount projection does not match the sum of its
      linked refund entries,
    - a legacy payments row has no corresponding ledger payment entry.
  None of these can arise from this migration's own backfill or from any
  route today (nothing else writes to this table yet); they only become
  possible once a later milestone starts writing here.

  _reconstruct_payments_from_ledger then upserts ``payments`` from the
  ledger's current state (keyed on payments.order_id, already UNIQUE), so
  the legacy table is rebuilt from the ledger rather than assumed to still
  be correct. _verify_reconstruction then checks every ledger payment entry
  maps to exactly one payments row before anything is dropped.

  **SQLite foreign keys.** The DDL below drops ``orders`` (Alembic batch
  mode, because SQLite cannot drop a CHECK or a column in place) and drops
  ``payment_ledger_entries``. SQLite's ``DROP TABLE`` runs an implicit
  ``DELETE FROM`` while foreign keys are enforced, which fires the parent's
  ON DELETE actions: ``orders`` has three RESTRICT children (``payments``,
  ``stock_movements``, ``payment_ledger_entries``) that make the drop fail
  outright and one CASCADE child (``order_items``) whose rows would be
  deleted without a word, and ``payment_ledger_entries`` references itself
  through ``reversed_entry_id`` with RESTRICT, so its own refund rows block
  its drop. ``_sqlite_foreign_keys_disabled`` therefore holds enforcement off
  across the write phase: it refuses before any DDL if the pragma cannot be
  changed (SQLite ignores the change inside a transaction and reports no
  error, so every write is read back), runs ``PRAGMA foreign_key_check``
  before the one commit and rolls the whole downgrade back on a violation,
  and restores enforcement -- verified -- on the success and failure paths
  alike, so the connection cannot go back to the pool unenforced. MySQL is
  untouched by all of this: it alters in place and enforces throughout.

  **The write phase is atomic; the write phase plus Alembic's version stamp
  is not.** Restoring the pragma means ending the transaction, so the write
  phase commits inside this function -- before Alembic updates
  ``alembic_version``. Everything up to that commit is one unit: a preflight
  refusal, a failed reconstruction, a failed verification, a failed DDL
  statement or a ``PRAGMA foreign_key_check`` violation rolls back the
  reconstruction and the DDL together and leaves the revision exactly where
  it was. What is *not* covered is the gap after that commit:

    the downgrade's schema and data changes are complete and committed, the
    process then dies before Alembic stamps the previous revision, and
    ``alembic_version`` still reads ``e39e6dffcb5d`` over a database whose
    schema is already downgraded -- ``payment_ledger_entries`` dropped and
    ``orders.amount_settled`` gone.

  A plain retry cannot recover this. ``downgrade`` would run again and
  ``_preflight_downgrade`` would fail reading a ``payment_ledger_entries``
  that is no longer there (``no such table``), which is a driver error, not
  one of this module's refusals. Recovery is an operator step: with the
  application stopped, confirm against a backup that the downgrade did in
  fact complete -- ``payment_ledger_entries`` absent, ``orders`` present
  without ``amount_settled``, every order, order item and payment row still
  there, ``PRAGMA foreign_key_check`` empty, and ``payments`` carrying the
  reconstruction the ledger implied -- and only then stamp the previous
  revision by hand (``flask db stamp c2d5f8a1b3e6``). Stamping without that
  verification would hide a half-applied schema behind a version number that
  claims otherwise. If the check does not hold, restore the backup instead.

  MySQL has always had a wider version of this gap (its DDL commits
  statement by statement) and the paragraph below says so; what is new on
  SQLite is only that the boundary now falls between the write phase and the
  stamp rather than after both.

  Until this was added the downgrade could only run on a connection that was
  not enforcing foreign keys, which on SQLite is what migration c2d5f8a1b3e6
  leaves behind by accident. The upgrade path above rebuilds ``orders`` the
  same way and has the same exposure; it is left as it is here, since
  c2d5f8a1b3e6 runs immediately before it and an installation's chained
  upgrade therefore meets it with enforcement already off.

  **MySQL DDL implicitly commits.** The preflight, reconstruction and
  verification above run as ordinary DML before any DDL statement in this
  function, so on both SQLite and MySQL they succeed or fail together inside
  the migration's transaction with nothing yet written to disk at the schema
  level. The DDL that follows (dropping the amount_settled column and
  dropping payment_ledger_entries) is **not** part of that same atomic unit
  on MySQL: a failure partway through the DDL (e.g. the process killed
  between the two drops) can leave the schema downgraded further than the
  data, even though every row of financial history itself is intact. Run
  downgrade only in a maintenance window with every application financial
  write (recording a payment, issuing a refund) stopped for its entire
  duration, from before preflight starts until after the DDL completes.

Written by hand, following the conventions in 2d9f3b20045f (hand-written
migrations) and c3a9d7e21f58 / e5b8c1d4f7a2 (conditional-presence CHECK
constraints, FK-backed ledger tables).
"""
import contextlib
import logging

from alembic import op
import sqlalchemy as sa

logger = logging.getLogger('alembic.runtime.migration')


# revision identifiers, used by Alembic.
revision = 'e39e6dffcb5d'
down_revision = 'c2d5f8a1b3e6'
branch_labels = None
depends_on = None


class LedgerDowngradeRefused(RuntimeError):
    """Raised by _preflight_downgrade or _verify_reconstruction when the
    ledger holds (or, after reconstruction, would lose) something the legacy
    payments schema cannot represent. Every check that raises this is
    read-only up to the point it raises -- see the module docstring.

    Also raised by _sqlite_foreign_keys_disabled, before any destructive DDL,
    when SQLite foreign-key enforcement cannot be turned off safely, and after
    the rebuild when PRAGMA foreign_key_check reports a violation (in which
    case the whole downgrade is rolled back first)."""


class LedgerDowngradeForeignKeysNotRestored(RuntimeError):
    """SQLite foreign-key enforcement could not be turned back on after the
    downgrade. The downgrade itself is in place; this connection must not be
    reused."""


# --- SQLite: foreign-key enforcement around the downgrade's rebuild ----------------------
#
# The downgrade's DDL drops `orders` (Alembic batch mode: copy, DROP, rename --
# SQLite cannot drop a CHECK or a column in place) and drops
# `payment_ledger_entries`. SQLite's DROP TABLE performs an implicit DELETE FROM
# when enforcement is on, which fires the parent's ON DELETE actions:
# `orders` has three RESTRICT children (payments, stock_movements,
# payment_ledger_entries) that make the drop fail, and one CASCADE child
# (order_items) whose rows would be silently deleted; `payment_ledger_entries`
# references itself through reversed_entry_id with RESTRICT, so dropping it
# trips on its own refund rows. Enforcement is therefore held off across the
# downgrade's write phase. These helpers are deliberately local to this
# revision -- a revision file is a historical record, not a place to import a
# shared framework from.


def _raw(bind):
    """The DBAPI connection behind ``bind``. SQLite's pragma state and its real
    transaction state live there; SQLAlchemy's own ``in_transaction()`` reports
    its logical transaction, which pysqlite does not share."""
    return bind.connection.dbapi_connection


def _pragma(bind, statement):
    """One PRAGMA, on the DBAPI connection, returning its first value (None for
    a write). Not routed through SQLAlchemy, so nothing on the way can open a
    transaction -- inside one, SQLite ignores a foreign_keys write silently."""
    cursor = _raw(bind).cursor()
    try:
        cursor.execute(statement)
        row = cursor.fetchone()
    finally:
        cursor.close()
    return None if row is None else row[0]


def _foreign_keys_on(bind):
    return bool(_pragma(bind, 'PRAGMA foreign_keys'))


def _end_transaction(bind, rollback):
    """End pysqlite's implicit transaction, if it opened one. ``bind.commit()``
    is not used: Alembic owns the SQLAlchemy-level transaction."""
    raw = _raw(bind)
    if raw.in_transaction:
        if rollback:
            raw.rollback()
        else:
            raw.commit()


def _set_foreign_keys(bind, enabled):
    """Write the pragma and read it back; the read-back is the only proof it
    took. Returns whether the state is now the one asked for."""
    _pragma(bind, 'PRAGMA foreign_keys=' + ('ON' if enabled else 'OFF'))
    return _foreign_keys_on(bind) is enabled


def _foreign_key_violations(bind):
    cursor = _raw(bind).cursor()
    try:
        cursor.execute('PRAGMA foreign_key_check')
        return cursor.fetchall()
    finally:
        cursor.close()


@contextlib.contextmanager
def _sqlite_foreign_keys_disabled(bind):
    """Hold SQLite foreign-key enforcement off for the downgrade's write phase,
    proving at each step that the pragma did what it was told, and put
    enforcement back before the connection can return to the pool. No-op on
    MySQL, which alters in place and enforces its own constraints throughout."""
    if bind.dialect.name != 'sqlite':
        yield
        return

    _end_transaction(bind, rollback=False)
    if _raw(bind).in_transaction:
        raise LedgerDowngradeRefused(
            'a transaction is still open on the migration connection, and SQLite silently '
            'ignores a PRAGMA foreign_keys change inside one; refusing before any DDL. '
            'Nothing was changed.')
    if not _set_foreign_keys(bind, False):
        raise LedgerDowngradeRefused(
            'SQLite foreign-key enforcement could not be turned off, so rebuilding orders '
            'would delete order_items rows through ON DELETE CASCADE and fail on the '
            'RESTRICT children; refusing before any DDL. Nothing was changed.')

    failed = False
    try:
        yield
        violations = _foreign_key_violations(bind)
        if violations:
            failed = True
            _end_transaction(bind, rollback=True)
            raise LedgerDowngradeRefused(
                f'the downgrade left {len(violations)} referential violation(s), the first '
                f'being {violations[0]}; it was rolled back in full and foreign-key '
                f'enforcement restored.')
    except BaseException:
        failed = True
        raise
    finally:
        try:
            _end_transaction(bind, rollback=failed)
            if not _set_foreign_keys(bind, True):
                raise LedgerDowngradeForeignKeysNotRestored(
                    'SQLite foreign-key enforcement could not be restored after the payment '
                    'ledger downgrade. Restart the application before using this database.')
        except BaseException as restore_error:
            if not failed:
                raise
            # An error is already on its way out and it is the one the operator
            # needs; report this one rather than replacing it.
            logger.critical(
                'payment ledger downgrade: the downgrade failed AND SQLite foreign-key '
                'enforcement could not be restored (%s). This connection is not enforcing '
                'foreign keys; stop the application before using this database.', restore_error)


_BACKFILL_PAYMENT_ENTRIES_SQL = """
    INSERT INTO payment_ledger_entries
        (order_id, entry_type, amount, method, refunded_amount, corrected_amount,
         reversed_entry_id, reason, recorded_by_id, created_at)
    SELECT p.order_id, 'payment', p.amount, p.method, p.refunded_amount, 0,
           NULL, NULL, p.recorded_by_id, p.captured_at
    FROM payments p
    WHERE NOT EXISTS (
        SELECT 1 FROM payment_ledger_entries l
        WHERE l.order_id = p.order_id AND l.entry_type = 'payment'
    )
"""

_BACKFILL_REFUND_ENTRIES_SQL = """
    INSERT INTO payment_ledger_entries
        (order_id, entry_type, amount, method, refunded_amount, corrected_amount,
         reversed_entry_id, reason, recorded_by_id, created_at)
    SELECT p.order_id, 'refund', -p.refunded_amount, NULL, NULL, NULL,
           l.id, p.refund_reason, NULL, COALESCE(p.refunded_at, p.captured_at)
    FROM payments p
    JOIN payment_ledger_entries l ON l.order_id = p.order_id AND l.entry_type = 'payment'
    WHERE p.refunded_amount > 0
      AND NOT EXISTS (
          SELECT 1 FROM payment_ledger_entries r
          WHERE r.entry_type = 'refund' AND r.reversed_entry_id = l.id
      )
"""

_BACKFILL_SETTLEMENT_SQL = """
    UPDATE orders
    SET amount_settled = (
        SELECT p.amount - p.refunded_amount FROM payments p WHERE p.order_id = orders.id
    )
    WHERE EXISTS (SELECT 1 FROM payments p WHERE p.order_id = orders.id)
"""

_RECONSTRUCT_PAYMENTS_SQLITE_SQL = """
    INSERT INTO payments
        (order_id, method, amount, refunded_amount, captured_at, recorded_by_id, refunded_at, refund_reason, updated_at)
    SELECT l.order_id, l.method, l.amount, COALESCE(l.refunded_amount, 0), l.created_at, l.recorded_by_id,
           r.created_at, r.reason, CURRENT_TIMESTAMP
    FROM payment_ledger_entries l
    LEFT JOIN payment_ledger_entries r ON r.entry_type = 'refund' AND r.reversed_entry_id = l.id
    WHERE l.entry_type = 'payment'
    ON CONFLICT(order_id) DO UPDATE SET
        method = excluded.method,
        amount = excluded.amount,
        refunded_amount = excluded.refunded_amount,
        captured_at = excluded.captured_at,
        recorded_by_id = excluded.recorded_by_id,
        refunded_at = excluded.refunded_at,
        refund_reason = excluded.refund_reason,
        updated_at = excluded.updated_at
"""

_RECONSTRUCT_PAYMENTS_MYSQL_SQL = """
    INSERT INTO payments
        (order_id, method, amount, refunded_amount, captured_at, recorded_by_id, refunded_at, refund_reason, updated_at)
    SELECT l.order_id, l.method, l.amount, COALESCE(l.refunded_amount, 0), l.created_at, l.recorded_by_id,
           r.created_at, r.reason, NOW()
    FROM payment_ledger_entries l
    LEFT JOIN payment_ledger_entries r ON r.entry_type = 'refund' AND r.reversed_entry_id = l.id
    WHERE l.entry_type = 'payment'
    ON DUPLICATE KEY UPDATE
        method = VALUES(method),
        amount = VALUES(amount),
        refunded_amount = VALUES(refunded_amount),
        captured_at = VALUES(captured_at),
        recorded_by_id = VALUES(recorded_by_id),
        refunded_at = VALUES(refunded_at),
        refund_reason = VALUES(refund_reason),
        updated_at = VALUES(updated_at)
"""


def upgrade():
    op.create_table(
        'payment_ledger_entries',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('order_id', sa.Integer(), nullable=False),
        sa.Column('entry_type', sa.String(length=16), nullable=False),
        sa.Column('amount', sa.Numeric(precision=10, scale=2), nullable=False),
        sa.Column('method', sa.String(length=16), nullable=True),
        sa.Column('refunded_amount', sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column('corrected_amount', sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column('reversed_entry_id', sa.Integer(), nullable=True),
        sa.Column('reason', sa.String(length=255), nullable=True),
        sa.Column('recorded_by_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(), server_default=sa.text('(CURRENT_TIMESTAMP)'), nullable=False),
        sa.CheckConstraint(
            "entry_type IN ('payment', 'refund', 'adjustment', 'correction')",
            name='ck_payment_ledger_entries_entry_type',
        ),
        sa.CheckConstraint(
            "(entry_type = 'payment' AND amount > 0) OR "
            "(entry_type = 'refund' AND amount < 0) OR "
            "(entry_type IN ('adjustment', 'correction') AND amount <> 0)",
            name='ck_payment_ledger_entries_amount_sign',
        ),
        sa.CheckConstraint(
            "method IN ('cash', 'card', 'wallet')",
            name='ck_payment_ledger_entries_method',
        ),
        sa.CheckConstraint(
            "(entry_type = 'payment' AND method IS NOT NULL) OR "
            "(entry_type <> 'payment' AND method IS NULL)",
            name='ck_payment_ledger_entries_method_presence',
        ),
        sa.CheckConstraint(
            "(entry_type IN ('refund', 'correction') AND reversed_entry_id IS NOT NULL) OR "
            "(entry_type NOT IN ('refund', 'correction') AND reversed_entry_id IS NULL)",
            name='ck_payment_ledger_entries_reversed_entry_presence',
        ),
        sa.CheckConstraint(
            "(entry_type = 'payment' AND refunded_amount IS NOT NULL AND refunded_amount >= 0 "
            "AND corrected_amount IS NOT NULL) OR "
            "(entry_type <> 'payment' AND refunded_amount IS NULL AND corrected_amount IS NULL)",
            name='ck_payment_ledger_entries_projection_fields',
        ),
        sa.CheckConstraint(
            "entry_type <> 'payment' OR (amount - refunded_amount + corrected_amount) >= 0",
            name='ck_payment_ledger_entries_effective_nonnegative',
        ),
        sa.CheckConstraint(
            "entry_type = 'refund' OR recorded_by_id IS NOT NULL",
            name='ck_payment_ledger_entries_recorded_by_presence',
        ),
        sa.ForeignKeyConstraint(['order_id'], ['orders.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['recorded_by_id'], ['users.id'], ondelete='RESTRICT'),
        sa.ForeignKeyConstraint(['reversed_entry_id'], ['payment_ledger_entries.id'], ondelete='RESTRICT'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('payment_ledger_entries', schema=None) as batch_op:
        batch_op.create_index('ix_payment_ledger_entries_order_id', ['order_id'], unique=False)
        batch_op.create_index('ix_payment_ledger_entries_reversed_entry_id', ['reversed_entry_id'], unique=False)
        batch_op.create_index('ix_payment_ledger_entries_order_created', ['order_id', 'created_at'], unique=False)

    with op.batch_alter_table('orders', schema=None) as batch_op:
        batch_op.add_column(
            sa.Column('amount_settled', sa.Numeric(precision=10, scale=2), server_default='0', nullable=False)
        )
        batch_op.create_check_constraint('ck_orders_amount_settled_nonnegative', 'amount_settled >= 0')
        batch_op.create_check_constraint('ck_orders_amount_settled_within_total', 'amount_settled <= total')

    op.execute(_BACKFILL_PAYMENT_ENTRIES_SQL)
    op.execute(_BACKFILL_REFUND_ENTRIES_SQL)
    op.execute(_BACKFILL_SETTLEMENT_SQL)


def _preflight_downgrade(bind):
    multi_payment = bind.execute(sa.text(
        "SELECT order_id, COUNT(*) AS c FROM payment_ledger_entries WHERE entry_type = 'payment' "
        "GROUP BY order_id HAVING COUNT(*) > 1"
    )).fetchall()
    if multi_payment:
        raise LedgerDowngradeRefused(
            f"{len(multi_payment)} order(s) have more than one payment ledger entry; the legacy "
            "payments table allows exactly one per order."
        )

    non_backfillable = bind.execute(sa.text(
        "SELECT COUNT(*) FROM payment_ledger_entries WHERE entry_type IN ('adjustment', 'correction')"
    )).scalar()
    if non_backfillable:
        raise LedgerDowngradeRefused(
            f"{non_backfillable} adjustment/correction ledger entries exist; the legacy payments "
            "table has no column to represent them."
        )

    multi_refund = bind.execute(sa.text(
        "SELECT reversed_entry_id, COUNT(*) AS c FROM payment_ledger_entries WHERE entry_type = 'refund' "
        "GROUP BY reversed_entry_id HAVING COUNT(*) > 1"
    )).fetchall()
    if multi_refund:
        raise LedgerDowngradeRefused(
            f"{len(multi_refund)} payment(s) have more than one linked refund entry; the legacy "
            "payments table has only one refunded_amount per payment."
        )

    mismatched = bind.execute(sa.text("""
        SELECT l.id FROM payment_ledger_entries l
        WHERE l.entry_type = 'payment'
          AND COALESCE(l.refunded_amount, 0) <> COALESCE((
              SELECT SUM(-r.amount) FROM payment_ledger_entries r
              WHERE r.entry_type = 'refund' AND r.reversed_entry_id = l.id
          ), 0)
    """)).fetchall()
    if mismatched:
        raise LedgerDowngradeRefused(
            f"{len(mismatched)} payment entry/entries have a refunded_amount that does not match "
            "the sum of their linked refund entries."
        )

    orphan_legacy = bind.execute(sa.text("""
        SELECT p.id FROM payments p
        WHERE NOT EXISTS (
            SELECT 1 FROM payment_ledger_entries l
            WHERE l.entry_type = 'payment' AND l.order_id = p.order_id
        )
    """)).fetchall()
    if orphan_legacy:
        raise LedgerDowngradeRefused(
            f"{len(orphan_legacy)} legacy payments row(s) have no corresponding ledger payment "
            "entry; reconstruction would lose them."
        )


def _reconstruct_payments_from_ledger(bind):
    """Transactional DML only (see module docstring). Preflight above has
    already guaranteed at most one refund per payment entry, so the LEFT
    JOIN below matches at most one 'refund' row."""
    sql = _RECONSTRUCT_PAYMENTS_SQLITE_SQL if bind.dialect.name == 'sqlite' else _RECONSTRUCT_PAYMENTS_MYSQL_SQL
    bind.execute(sa.text(sql))


def _verify_reconstruction(bind):
    mismatch = bind.execute(sa.text("""
        SELECT l.id FROM payment_ledger_entries l
        WHERE l.entry_type = 'payment'
          AND (SELECT COUNT(*) FROM payments p WHERE p.order_id = l.order_id) <> 1
    """)).fetchall()
    if mismatch:
        raise LedgerDowngradeRefused(
            f"{len(mismatch)} ledger payment entries do not map to exactly one legacy payments row "
            "after reconstruction; refusing to drop the ledger table."
        )


def downgrade():
    bind = op.get_bind()

    # Read-only, then transactional DML -- both ahead of any DDL below, so a
    # refusal or a reconstruction failure leaves nothing written. See the
    # module docstring for why the DDL that follows is not part of this same
    # atomic unit on MySQL.
    _preflight_downgrade(bind)

    # On SQLite the write phase runs with foreign-key enforcement held off and
    # a single PRAGMA foreign_key_check before it commits, so the DML and the
    # DDL below stand or fall together -- a refusal, a verification failure or
    # a violation rolls back everything in here. That commit happens inside
    # this function, though, because the pragma cannot be restored inside a
    # transaction: it precedes Alembic's own version stamp, and a crash in
    # between leaves a downgraded schema still labelled e39e6dffcb5d, which
    # only an operator can resolve. See the module docstring ("The write phase
    # is atomic; the write phase plus Alembic's version stamp is not") and
    # _sqlite_foreign_keys_disabled for why the DDL cannot run with enforcement
    # on at all. No-op on MySQL: its path through here is unchanged.
    with _sqlite_foreign_keys_disabled(bind):
        _reconstruct_payments_from_ledger(bind)
        _verify_reconstruction(bind)

        with op.batch_alter_table('orders', schema=None) as batch_op:
            batch_op.drop_constraint('ck_orders_amount_settled_within_total', type_='check')
            batch_op.drop_constraint('ck_orders_amount_settled_nonnegative', type_='check')
            batch_op.drop_column('amount_settled')

        op.drop_table('payment_ledger_entries')

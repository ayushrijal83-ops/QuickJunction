"""DC8: the local AI usage record (AI-007).

Revision ID: 9b7c3e5d8f21
Revises: 8e4f2a6b1d37
Create Date: 2026-11-19 00:00:00.000000

One new table, ``ai_usage_events``, and nothing else: no existing table is
touched, no existing row changes, and no constraint on any existing column
is altered. An installation that never switches cloud AI on simply has an
empty table.

Why the shape is what it is
---------------------------
* **One row per attempt, succeeded or not.** An owner paying for a metered
  service needs to see failures and refusals, not only successes -- a month
  of timeouts should look different from a quiet month.
* **Token counts are nullable.** They come from the provider's own
  response; a request that never reached the provider has none. They are
  never estimated (approved plan §2.4: no fabricated usage or cost data), so
  the column has to be able to say "unknown".
* **No prompt or answer text.** A question an owner asks may name a
  supplier, a member of staff or a commercial problem. Storing it would
  create a second, unguarded copy of that; the audit log records *that* the
  assistant was used, and this records what it cost.
* **An index on ``created_at``.** The monthly allowance is counted from
  this table on every AI request, and that count must never become a table
  scan.
* **``actor_id`` RESTRICT**, like every other actor reference in this
  schema: a usage record that cannot say who made the request is not a
  usage record, so the user row cannot be deleted out from under it.

Enum columns follow the project's convention (``app/models/enums.py``):
VARCHAR plus a named CHECK, not a native database ENUM, so adding a
provider or an outcome later is an ordinary constraint migration rather
than a type change.

Each step completes only what is missing, so a rerun after a partial
failure finishes without manual repair. Downgrade drops the table; it
refuses nothing, because the table holds only this installation's own usage
history -- but it warns in the log when rows are present, so an operator
doing it on a live database sees what is about to go.
"""
from __future__ import annotations

import logging

import sqlalchemy as sa
from alembic import op

logger = logging.getLogger("alembic.runtime.migration")

revision = "9b7c3e5d8f21"
down_revision = "8e4f2a6b1d37"
branch_labels = None
depends_on = None

TABLE = "ai_usage_events"
INDEX_CREATED_AT = "ix_ai_usage_events_created_at"
INDEX_ACTOR = "ix_ai_usage_events_actor_id"

PROVIDERS = ("gemini",)
REQUEST_KINDS = ("insight",)
OUTCOMES = ("succeeded", "failed", "refused")

_SUPPORTED_DIALECTS = ("sqlite", "mysql")


class AIUsageMigrationRefused(RuntimeError):
    """The schema is not one this migration may change; nothing was changed."""


def _require_dialect(conn) -> None:
    if conn.dialect.name not in _SUPPORTED_DIALECTS:
        raise AIUsageMigrationRefused(f"unsupported database dialect {conn.dialect.name!r}")


def _tables(conn) -> set[str]:
    return set(sa.inspect(conn).get_table_names())


def _indexes(conn, table: str) -> set[str]:
    return {i["name"] for i in sa.inspect(conn).get_indexes(table)}


#: The VARCHAR width these enum columns are declared with. Pinned, not
#: derived from the longest current value: ``app/models/enums.py`` declares
#: them at a fixed 16, and a migration that sized itself to today's values
#: would drift from the model the moment a longer one is added.
ENUM_LENGTH = 16


def _enum(values, name):
    """The project's constrained-string convention: VARCHAR + named CHECK.

    ``create_constraint=True`` is **not** SQLAlchemy 2.0's default; without
    it ``native_enum=False`` produces a bare VARCHAR with no enforcement at
    all. ``values_callable`` stores the member *value*, not its name. The
    constraint name is given explicitly because MySQL requires CHECK names
    to be unique per schema, not merely per table.
    """
    return sa.Enum(*values, name=name, native_enum=False, create_constraint=True,
                   length=ENUM_LENGTH, values_callable=lambda enum_cls: list(values))


def upgrade() -> None:
    conn = op.get_bind()
    _require_dialect(conn)

    if TABLE in _tables(conn):
        logger.info("ai usage: %s already exists; nothing to create", TABLE)
    else:
        op.create_table(
            TABLE,
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("provider", _enum(PROVIDERS, "ck_ai_usage_events_provider"), nullable=False),
            # The provider's own model string, not an enum: those names are
            # theirs to change, and an old row must keep saying which model
            # answered it.
            sa.Column("model", sa.String(length=100), nullable=False),
            sa.Column("request_kind", _enum(REQUEST_KINDS, "ck_ai_usage_events_request_kind"),
                      nullable=False),
            sa.Column("outcome", _enum(OUTCOMES, "ck_ai_usage_events_outcome"), nullable=False),
            # A short machine tag ("no_key", "unreachable", "over_allowance"),
            # never prose and never the provider's own message, which could
            # echo the API key.
            sa.Column("reason", sa.String(length=40), nullable=True),
            sa.Column("actor_id", sa.Integer(), nullable=False),
            sa.Column("prompt_tokens", sa.Integer(), nullable=True),
            sa.Column("completion_tokens", sa.Integer(), nullable=True),
            sa.Column("total_tokens", sa.Integer(), nullable=True),
            sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
            sa.ForeignKeyConstraint(["actor_id"], ["users.id"], ondelete="RESTRICT",
                                    name="fk_ai_usage_events_actor_id_users"),
            sa.PrimaryKeyConstraint("id"),
            sa.CheckConstraint("prompt_tokens IS NULL OR prompt_tokens >= 0",
                               name="ck_ai_usage_prompt_tokens_nonnegative"),
            sa.CheckConstraint("completion_tokens IS NULL OR completion_tokens >= 0",
                               name="ck_ai_usage_completion_tokens_nonnegative"),
            sa.CheckConstraint("total_tokens IS NULL OR total_tokens >= 0",
                               name="ck_ai_usage_total_tokens_nonnegative"),
        )
        logger.info("ai usage: created %s", TABLE)

    existing = _indexes(conn, TABLE)
    if INDEX_CREATED_AT not in existing:
        # The monthly allowance counts this table on every AI request.
        op.create_index(INDEX_CREATED_AT, TABLE, ["created_at"])
    if INDEX_ACTOR not in existing:
        op.create_index(INDEX_ACTOR, TABLE, ["actor_id"])


def downgrade() -> None:
    conn = op.get_bind()
    _require_dialect(conn)

    if TABLE not in _tables(conn):
        logger.info("ai usage: %s is already absent", TABLE)
        return

    rows = conn.execute(sa.text(f"SELECT COUNT(*) FROM {TABLE}")).scalar() or 0
    if rows:
        # Not a refusal: this table is this installation's own usage
        # history, and nothing else depends on it. But an operator running
        # this against a live database should see what is being discarded.
        logger.warning("ai usage: dropping %s discards %d usage record(s)", TABLE, rows)

    # The indexes are deliberately **not** dropped first. Dropping the table
    # takes its indexes and its foreign key with it on both engines, whereas
    # dropping ``ix_ai_usage_events_actor_id`` on its own is refused by MySQL
    # with error 1553 ("needed in a foreign key constraint") because that
    # index is what backs the ``actor_id`` FK. SQLite has no such rule, so the
    # earlier explicit drops passed locally for as long as this revision was
    # only ever run on SQLite, and failed the first time it reached MySQL 8.
    op.drop_table(TABLE)
    logger.info("ai usage: dropped %s", TABLE)

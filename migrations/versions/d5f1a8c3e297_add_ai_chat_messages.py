"""AI assistant conversation history: ai_chat_messages.

Revision ID: d5f1a8c3e297
Revises: c3a9e5d17f64
Create Date: 2026-12-08 00:00:00.000000

One new table; nothing existing is touched. One thread per account, so a
follow-up question carries its earlier context. Rows cascade with the
account. Idempotent: an existing table is left alone.
"""
from __future__ import annotations

import logging

import sqlalchemy as sa
from alembic import op

logger = logging.getLogger("alembic.runtime.migration")

revision = "d5f1a8c3e297"
down_revision = "c3a9e5d17f64"
branch_labels = None
depends_on = None

TABLE = "ai_chat_messages"


def upgrade() -> None:
    if TABLE in sa.inspect(op.get_bind()).get_table_names():
        logger.info("ai chat: %s already exists; nothing to create", TABLE)
        return
    op.create_table(
        TABLE,
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(length=8), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("role IN ('user', 'model')", name="ck_ai_chat_messages_role"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name="fk_ai_chat_messages_user_id",
                                ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name="pk_ai_chat_messages"),
    )
    op.create_index("ix_ai_chat_messages_user_id_id", TABLE, ["user_id", "id"])


def downgrade() -> None:
    if TABLE not in sa.inspect(op.get_bind()).get_table_names():
        return
    # Drop the table alone: MySQL refuses to drop ix_ai_chat_messages_user_id_id
    # first because it backs fk_ai_chat_messages_user_id (error 1553).
    op.drop_table(TABLE)

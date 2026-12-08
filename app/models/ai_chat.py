"""The assistant's saved conversation: one thread per account.

Stored locally only, visible only to its own account, capped at
``MAX_MESSAGES`` per account, and deleted by "New chat". The usage record
(``ai_usage_events``) still holds no text; this table is the conversation
itself, kept so follow-up questions have their context.
"""

from __future__ import annotations

from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.extensions import db

MAX_MESSAGES = 40  # per account; older ones are deleted as new ones arrive
ROLES = ("user", "model")


class AIChatMessage(db.Model):
    __tablename__ = "ai_chat_messages"
    __table_args__ = (
        sa.CheckConstraint("role IN ('user', 'model')", name="ck_ai_chat_messages_role"),
        sa.Index("ix_ai_chat_messages_user_id_id", "user_id", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    role: Mapped[str] = mapped_column(sa.String(8), nullable=False)
    content: Mapped[str] = mapped_column(sa.Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(sa.DateTime, server_default=sa.func.now(), nullable=False)

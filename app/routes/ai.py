"""DC8 — the AI assistant page (AI-004, AI-006, AI-007, AI-009).

One page, two things on it: ask a question, and see what the assistant has
cost this month.

This blueprint is deliberately thin. Every decision — may this person ask,
is cloud AI configured, is there allowance left, what context goes with the
question, what gets recorded — belongs to `app/services/ai_assistant.py`,
which authorizes its own actor (AUTH-009) so the route is not the only
thing between a Manager and the provider.

Nothing here is on a core-operations path: no order, payment, kitchen or
table request touches this module.
"""

from __future__ import annotations

from flask import Blueprint, flash, render_template, request
from flask_wtf import FlaskForm
from wtforms import TextAreaField
from wtforms.validators import DataRequired, Length

from app.services.ai_assistant import (
    AI_PERMISSION,
    allowance,
    answer,
    recent_usage,
    usage_summary,
)
from app.services.ai_provider import MAX_PROMPT_CHARS, AIUnavailable, enabled, is_configured, model_name
from app.utils.authorization import get_current_user
from app.utils.permissions import permission_required

ai_bp = Blueprint("ai", __name__, url_prefix="/admin/assistant")


class AskForm(FlaskForm):
    question = TextAreaField("Question", validators=[
        DataRequired(message="Ask a question first."),
        Length(max=MAX_PROMPT_CHARS,
               message=f"Keep the question under {MAX_PROMPT_CHARS} characters."),
    ])


def _page(form, *, reply=None):
    """Everything the page shows. Built the same way on every path, so an
    unavailable provider renders exactly the same page as a successful
    answer, minus the answer."""
    return render_template(
        "ai/assistant.html",
        form=form,
        reply=reply,
        configured=is_configured(),
        # Distinguishing these two matters: "switched off" is a choice
        # someone made, "no key" is an installation that is not finished.
        switched_on=enabled(),
        model=model_name(),
        allowance=allowance(),
        summary=usage_summary(),
        usage=recent_usage(20),
    )


@ai_bp.route("", methods=["GET", "POST"])
@permission_required(AI_PERMISSION)
def assistant():
    form = AskForm()
    if request.method == "POST" and form.validate_on_submit():
        try:
            # The service re-authorizes this actor itself (AUTH-009), so
            # the decorator above is a convenience, not the only gate.
            reply = answer(form.question.data, actor=get_current_user())
        except AIUnavailable as exc:
            # AI-009: every failure -- off, unkeyed, offline, over
            # allowance, refused by the provider -- arrives here as a short
            # reason. The page always renders.
            flash(exc.reason, "error")
            return _page(form)
        return _page(form, reply=reply.text)
    return _page(form)

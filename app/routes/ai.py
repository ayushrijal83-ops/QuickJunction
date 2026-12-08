"""DC8 — the AI assistant page (AI-004, AI-006, AI-007, AI-009).

A chat with the business assistant, and what it has cost this month.

This blueprint is deliberately thin. Every decision — may this person ask,
is cloud AI configured, is there allowance left, what context goes with the
question, what gets recorded — belongs to `app/services/ai_assistant.py`,
which authorizes its own actor (AUTH-009) so the route is not the only
thing between Branch Staff and the provider.

Nothing here is on a core-operations path: no order, payment, kitchen or
table request touches this module.
"""

from __future__ import annotations

from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_wtf import FlaskForm
from wtforms import SelectField, TextAreaField
from wtforms.validators import DataRequired, Length

from app.services.ai_assistant import (
    AI_PERMISSION,
    DEFAULT_PERIOD,
    PERIODS,
    SUGGESTED_QUESTIONS,
    allowance,
    answer,
    clear_conversation,
    conversation,
    recent_usage,
    usage_summary,
)
from app.services.ai_provider import (
    MAX_PROMPT_CHARS,
    AIUnavailable,
    enabled,
    is_configured,
    model_name,
    via_hq,
)
from app.utils.authorization import get_current_user
from app.utils.permissions import permission_required

ai_bp = Blueprint("ai", __name__, url_prefix="/admin/assistant")


class AskForm(FlaskForm):
    question = TextAreaField("Question", validators=[
        DataRequired(message="Ask a question first."),
        Length(max=MAX_PROMPT_CHARS,
               message=f"Keep the question under {MAX_PROMPT_CHARS} characters."),
    ])
    period = SelectField("Figures for", choices=list(PERIODS.items()), default=DEFAULT_PERIOD)


class NewChatForm(FlaskForm):
    pass


def _page(form):
    """Everything the page shows. Built the same way on every path, so an
    unavailable provider renders exactly the same page as a successful
    answer."""
    return render_template(
        "ai/assistant.html",
        form=form,
        new_chat_form=NewChatForm(),
        messages=conversation(get_current_user()),
        suggestions=SUGGESTED_QUESTIONS,
        configured=is_configured(),
        # Distinguishing these two matters: "switched off" is a choice
        # someone made, "no key" is an installation that is not finished.
        switched_on=enabled(),
        through_hq=via_hq(),
        model=model_name(),
        allowance=allowance(),
        summary=usage_summary(),
        usage=recent_usage(20),
    )


@ai_bp.route("", methods=["GET", "POST"])
@permission_required(AI_PERMISSION)
def assistant():
    form = AskForm()
    if request.method == "GET" and request.args.get("period") in PERIODS:
        form.period.data = request.args["period"]
    if request.method == "POST" and form.validate_on_submit():
        try:
            # The service re-authorizes this actor itself (AUTH-009), so
            # the decorator above is a convenience, not the only gate.
            answer(form.question.data, actor=get_current_user(), period=form.period.data)
        except AIUnavailable as exc:
            # AI-009: every failure arrives here as a short reason. The page
            # always renders, with the question kept so it can be retried.
            flash(exc.reason, "error")
            return _page(form)
        # Redirect, so a browser refresh cannot resend a paid request.
        return redirect(url_for("ai.assistant", period=form.period.data, _anchor="latest"))
    return _page(form)


@ai_bp.route("/new", methods=["POST"])
@permission_required(AI_PERMISSION)
def new_chat():
    if NewChatForm().validate_on_submit():
        clear_conversation(get_current_user())
        flash("Started a new chat. The previous conversation was deleted.", "success")
    return redirect(url_for("ai.assistant"))

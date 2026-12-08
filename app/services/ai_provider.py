"""AI-002 / AI-009 — the Google Gemini client, and nothing else.

This module is the **only** place that talks to an external AI service. It
is deliberately small and deliberately pessimistic, because an outbound
network call is the one thing in this application that can hang, fail
slowly, or cost money.

Rules it keeps, all of which are asserted in `tests/test_ai_provider.py`:

* **Never on a core-operations path.** Nothing here is called while taking
  an order, recording a payment, or rendering the kitchen board. It is
  reached only from the AI assistant page, by an Owner or Admin who asked a
  question.
* **Always bounded.** Every call carries a connect and read timeout. A
  provider that stops answering must not hold a worker.
* **Never fatal.** Every failure — no key, no network, a refusal, a
  timeout, a malformed answer — comes back as `AIUnavailable` with a short,
  human reason. Callers show that reason; no page breaks because Gemini is
  down.
* **The key never leaves this module.** It is read from configuration, sent
  in a header, and never logged, never flashed, never rendered, never put
  in an exception message. `redacted()` exists so that a traceback cannot
  carry it either.
* **No fabricated usage.** Token counts come from the provider's own
  response. When the provider does not report them, they are `None` — never
  estimated, never guessed (see AI-007, and §2.4 of the approved plan: no
  provider usage or cost data may be invented).

Transport is `urllib` from the standard library: one fewer dependency to
audit, and the call shape here is a single POST.
"""

from __future__ import annotations

import json
import socket
import urllib.error
import urllib.request
from dataclasses import dataclass

from flask import current_app

# The REST surface. Pinned to a stable version rather than "latest", so a
# provider-side change cannot silently alter what this sends.
_ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

#: Longest a question may be. A bound here is a cost control as much as a
#: validation rule.
MAX_PROMPT_CHARS = 4000


class AIUnavailable(RuntimeError):
    """The assistant cannot answer right now, with a reason safe to show.

    ``kind`` is a short machine-readable tag for metering (AI-007), so the
    usage record says *why* a request failed without storing prose.
    """

    def __init__(self, reason: str, kind: str = "error") -> None:
        super().__init__(reason)
        self.reason = reason
        self.kind = kind


@dataclass(frozen=True)
class AIAnswer:
    """What the provider said, and what it reported about the cost of
    saying it. Token counts are ``None`` when the provider did not report
    them -- they are never filled in with an estimate."""

    text: str
    model: str
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None


def is_configured() -> bool:
    """True when this installation has both switched cloud AI on and been
    given a key. Either missing means the feature is simply absent, which
    is the default (AI-003)."""
    return bool(enabled() and api_key())


def enabled() -> bool:
    """AI-003: opt-in only. No app context means off."""
    try:
        return bool(current_app.config.get("AI_ENABLED", False))
    except RuntimeError:
        return False


def api_key() -> str | None:
    try:
        key = current_app.config.get("GEMINI_API_KEY") or None
    except RuntimeError:
        return None
    return key.strip() or None if isinstance(key, str) else None


def model_name() -> str:
    try:
        return str(current_app.config.get("GEMINI_MODEL") or "gemini-2.0-flash")
    except RuntimeError:
        return "gemini-2.0-flash"


def redacted(text: str) -> str:
    """Remove the API key from any string before it is logged or shown.

    A key reaching a log file is a credential leak that no amount of later
    care undoes, so this is applied to provider error text rather than
    trusted not to be needed."""
    key = api_key()
    if key and key in text:
        return text.replace(key, "[redacted]")
    return text


def _timeout() -> float:
    try:
        return float(current_app.config.get("AI_REQUEST_TIMEOUT", 20.0))
    except RuntimeError:
        return 20.0


def _max_output_tokens() -> int:
    try:
        return int(current_app.config.get("AI_MAX_OUTPUT_TOKENS", 800))
    except RuntimeError:
        return 800


def _extract_text(payload: dict) -> str:
    """Pull the answer out of Gemini's response shape, tolerantly.

    A provider may legitimately return no candidate -- for instance when its
    own safety filter blocked the reply. That is an unavailability, not a
    crash, and the reason is reported rather than guessed at."""
    candidates = payload.get("candidates") or []
    if not candidates:
        blocked = (payload.get("promptFeedback") or {}).get("blockReason")
        if blocked:
            raise AIUnavailable("The AI provider declined to answer that question.", "blocked")
        raise AIUnavailable("The AI provider returned no answer.", "empty")
    first = candidates[0]
    parts = (first.get("content") or {}).get("parts") or []
    text = "".join(part.get("text", "") for part in parts).strip()
    if not text:
        if first.get("finishReason") in {"SAFETY", "BLOCKLIST", "PROHIBITED_CONTENT"}:
            raise AIUnavailable("The AI provider declined to answer that question.", "blocked")
        raise AIUnavailable("The AI provider returned an empty answer.", "empty")
    return text


def _usage(payload: dict) -> tuple[int | None, int | None, int | None]:
    """Token counts **as the provider reported them**. Absent means absent."""
    usage = payload.get("usageMetadata") or {}

    def count(key):
        value = usage.get(key)
        return int(value) if isinstance(value, (int, float)) else None

    return count("promptTokenCount"), count("candidatesTokenCount"), count("totalTokenCount")


def ask(prompt: str, *, system_instruction: str) -> AIAnswer:
    """Put one question to Gemini and return its answer.

    Raises ``AIUnavailable`` for every failure mode, including
    misconfiguration -- so a caller needs one ``except`` and a page can
    always render.
    """
    if not enabled():
        raise AIUnavailable("Cloud AI is switched off for this restaurant.", "disabled")
    key = api_key()
    if not key:
        raise AIUnavailable("No AI provider key is configured.", "no_key")

    question = (prompt or "").strip()
    if not question:
        raise AIUnavailable("Ask a question first.", "empty_prompt")
    if len(question) > MAX_PROMPT_CHARS:
        raise AIUnavailable(f"Keep the question under {MAX_PROMPT_CHARS} characters.", "too_long")

    model = model_name()
    body = json.dumps({
        # AI-005: the instructions ride on every request, as a separate
        # field rather than prepended to the question, so a question cannot
        # displace them by being long.
        "systemInstruction": {"parts": [{"text": system_instruction}]},
        "contents": [{"role": "user", "parts": [{"text": question}]}],
        "generationConfig": {
            "maxOutputTokens": _max_output_tokens(),
            # Low, not zero: this is business analysis, where an invented
            # figure is the worst failure mode.
            "temperature": 0.2,
        },
    }).encode("utf-8")

    request = urllib.request.Request(
        _ENDPOINT.format(model=model),
        data=body,
        method="POST",
        headers={
            "Content-Type": "application/json",
            # In a header, never the query string: a URL is the part most
            # likely to end up in a proxy log.
            "x-goog-api-key": key,
            "User-Agent": "TAVORA/1.0",
        },
    )

    try:
        with urllib.request.urlopen(request, timeout=_timeout()) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:                      # the provider answered, with a refusal
        status = exc.code
        if status in (401, 403):
            raise AIUnavailable("The AI provider rejected this installation's key.", "auth") from None
        if status == 429:
            raise AIUnavailable("The AI provider is rate-limiting this key. Try again shortly.",
                                "rate_limited") from None
        if 500 <= status < 600:
            raise AIUnavailable("The AI provider is having trouble. Try again shortly.",
                                "provider_error") from None
        raise AIUnavailable(f"The AI provider refused the request ({status}).", "refused") from None
    except (urllib.error.URLError, socket.timeout, TimeoutError):
        # No internet, DNS failure, or it simply did not answer in time.
        raise AIUnavailable("Could not reach the AI provider. Check the internet connection.",
                            "unreachable") from None
    except json.JSONDecodeError:
        raise AIUnavailable("The AI provider sent a response this version cannot read.",
                            "bad_response") from None

    if not isinstance(payload, dict):
        raise AIUnavailable("The AI provider sent a response this version cannot read.",
                            "bad_response")

    text = _extract_text(payload)
    prompt_tokens, completion_tokens, total_tokens = _usage(payload)
    return AIAnswer(text=text, model=model, prompt_tokens=prompt_tokens,
                    completion_tokens=completion_tokens, total_tokens=total_tokens)

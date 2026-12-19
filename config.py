"""Configuration objects for TAVORA.

Every secret and every credential is read from the process environment.
Nothing in this file may ever contain a real key, password, host or DSN --
only names of environment variables and non-sensitive defaults.

Environments
------------
development : local work, verbose logging, debug enabled
testing     : pytest, isolated throwaway database, debug disabled
production  : deployed, debug forbidden, secrets mandatory
"""

from __future__ import annotations

import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent

# Loads BASE_DIR/.env when present. The file is git-ignored and is never
# created by the repository -- see .env.example for the required names.
load_dotenv(BASE_DIR / ".env")


class ConfigError(RuntimeError):
    """Raised when the environment cannot produce a usable configuration."""


def _env_bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class BaseConfig:
    """Settings shared by every environment."""

    ENV_NAME: str = "base"

    DEBUG: bool = False
    TESTING: bool = False

    SECRET_KEY: str | None = os.environ.get("SECRET_KEY")

    # --- database -------------------------------------------------------
    # MySQL DSN, e.g. mysql+pymysql://user:password@host:3306/quick_junction
    SQLALCHEMY_DATABASE_URI: str | None = os.environ.get("DATABASE_URL")
    SQLALCHEMY_TRACK_MODIFICATIONS: bool = False
    # MySQL drops idle connections; recycle below the server's wait_timeout.
    SQLALCHEMY_ENGINE_OPTIONS: dict = {"pool_pre_ping": True, "pool_recycle": 280}

    # --- session / cookie hardening -------------------------------------
    SESSION_COOKIE_NAME: str = "qj_session"
    SESSION_COOKIE_HTTPONLY: bool = True
    SESSION_COOKIE_SAMESITE: str = "Lax"
    SESSION_COOKIE_SECURE: bool = True  # relaxed only in development
    PERMANENT_SESSION_LIFETIME: timedelta = timedelta(hours=8)

    # --- reverse proxy (M2) ------------------------------------------------
    # How many reverse proxies in front of the app may set X-Forwarded-For,
    # -Proto and -Host. 0 (the default) trusts none of them: every forwarded
    # header is ignored and request.remote_addr / scheme / host come from the
    # socket and the Host header, so a client cannot spoof its IP (which keys
    # the login limiter and the audit log) by sending the header itself. Set
    # it to exactly the number of proxies that each *overwrite or append* those
    # headers -- 1 for a single Nginx. Too high lets a client pick its own
    # IP; too low makes every client look like the proxy. See docs/SECURITY.md.
    TRUSTED_PROXY_COUNT: int = int(os.environ.get("TRUSTED_PROXY_COUNT", "0"))

    # --- reservations (M2) -------------------------------------------------
    # Most CONFIRMED reservations a customer may hold for a slot that has not
    # started yet. Enforced under a row lock in
    # app/services/reservations.py::create_reservation.
    RESERVATION_ACTIVE_LIMIT: int = int(os.environ.get("RESERVATION_ACTIVE_LIMIT", "2"))

    # --- rate limiting (S1) --------------------------------------------------
    # Shared store for rate-limit counters, so every worker enforces the same
    # limits: redis://, rediss:// (TLS) or unix:// (local socket). Unset, the
    # limiter counts in each process's own memory -- fine for one development
    # process, refused by ProductionConfig. May carry a password, so it is
    # never logged. See docs/SECURITY.md section 22.
    REDIS_URL: str | None = os.environ.get("REDIS_URL") or None

    # --- HQ link -----------------------------------------------------------
    # Both set: tavora_server.py sends an outbound heartbeat to HQ every
    # minute (app/services/hq_heartbeat.py). Either unset: no HQ contact at
    # all. The token is a secret issued by HQ's `flask add-branch`.
    HQ_URL: str | None = os.environ.get("HQ_URL") or None
    HQ_TOKEN: str | None = os.environ.get("HQ_TOKEN") or None

    # --- QR table ordering -------------------------------------------------
    # What printed table QR codes point at, e.g. http://192.168.1.20 (with a
    # DHCP reservation) or http://tavora.local. Unset: this PC's mDNS name
    # (http://<pc-name>.local). Changing it means reprinting the QR codes.
    TAVORA_QR_BASE_URL: str | None = os.environ.get("TAVORA_QR_BASE_URL") or None
    # Connect and read timeout for that store. Short on purpose: when Redis
    # does not answer in time the limiter falls back to in-memory counting
    # rather than hold up a login.
    REDIS_SOCKET_TIMEOUT_MS: int = int(os.environ.get("REDIS_SOCKET_TIMEOUT_MS", "200"))
    RATELIMIT_KEY_PREFIX: str = "qj:rl"
    # Every rate-limit policy, as policy name -> (limit, window in seconds).
    # The single place these numbers live: app/utils/ratelimit.py builds its
    # limiters from this table and init_rate_limiting re-applies the app's
    # copy. Deliberately not read from the environment -- a typo in a deploy
    # file must not silently loosen a security limit. What each one keys on
    # is in docs/SECURITY.md section 22.
    RATE_LIMITS: dict = {
        "login": (5, 15 * 60),             # failed logins per (IP, normalized username)
        "password_change": (5, 15 * 60),   # wrong current passwords per account
        "registration": (10, 60 * 60),     # sign-up submissions per IP
        "account_setup": (10, 15 * 60),    # one-time-code submissions per IP
        "checkout": (8, 5 * 60),           # checkout submissions per customer
        "reservation": (10, 5 * 60),       # booking submissions per customer
        "ai_explanation": (4, 60),         # explanation page loads per customer
        "qr_scan": (30, 5 * 60),           # table QR scans per IP (token probing)
        "qr_order": (8, 5 * 60),           # QR order submissions per guest session
    }

    # --- account codes (M4) ------------------------------------------------
    # Lifetime of the one-time codes in app/services/accounts.py. An unused
    # invitation or reset code stops working after this many hours.
    STAFF_INVITE_TTL_HOURS: int = int(os.environ.get("STAFF_INVITE_TTL_HOURS", "72"))
    PASSWORD_RESET_TTL_HOURS: int = int(os.environ.get("PASSWORD_RESET_TTL_HOURS", "24"))

    # --- readiness probe (PRODUCTION_READINESS D7) ------------------------
    # The shared token /readyz requires. The readiness payload names the
    # migration head and says whether Redis is configured, which is enough
    # reconnaissance to describe the deployment, so D7 requires it not be
    # public.
    #
    # **Unset means the endpoint is absent, not open**: with no token
    # configured /readyz answers 404 exactly as an unknown path would, so a
    # misconfiguration fails closed rather than quietly publishing the
    # schema version.
    READINESS_TOKEN: str | None = os.environ.get("READINESS_TOKEN") or None

    # --- uploads (UX-002) ------------------------------------------------
    # Where an uploaded logo is stored. Outside the application package on
    # purpose: a redeploy replaces app/, and uploaded bytes should not live
    # inside the deployed code tree where the static handler would serve
    # whatever is present. Unset means the Flask instance folder, which is
    # already outside the package and already git-ignored.
    #
    # The filename inside this directory is generated by the application
    # (app/services/branding.py), never taken from the upload, and the
    # serving route takes no path from the caller -- so traversal is not
    # defended against here, it is impossible.
    LOGO_UPLOAD_DIR: str | None = os.environ.get("LOGO_UPLOAD_DIR") or None

    # --- request limits --------------------------------------------------
    MAX_CONTENT_LENGTH: int = 2 * 1024 * 1024  # 2 MiB

    # --- CSRF ------------------------------------------------------------
    # Honoured by Flask-WTF, which is added in the milestone that introduces
    # the first HTML form. Kept here so the switch already has a home.
    WTF_CSRF_ENABLED: bool = True
    WTF_CSRF_TIME_LIMIT: int | None = None

    # --- local LLM (M07) --------------------------------------------------
    # Explanation-only; the deterministic recommendation engine stays
    # authoritative (docs/AI.md). Paths are configuration, never request
    # input -- nothing in app/services/local_llm.py accepts a path from a
    # caller. Inference is local and offline; there is no API key here
    # because there is no external service.
    #
    # Off unless LLM_ENABLED=true is set (M2): the model is an optional
    # feature, not a production dependency. Disabled means it is never
    # loaded and never run; explanations show as unavailable.
    LLM_ENABLED: bool = _env_bool("LLM_ENABLED", False)
    LLM_MODEL_PATH: str = os.environ.get("LLM_MODEL_PATH", str(BASE_DIR / "models" / "Qwen3-0.6B-Base"))
    # LoRA adapter produced by training/train_lora.py.
    #
    # Defaults to the M07.5 (v4) adapter, promoted in M07.7 after it scored
    # 25/25 on the held-out production evaluation with every failure class at
    # zero -- against v2's 19/25, which still carried 3 hallucinations, 3
    # overclaims and a dietary-compatibility error under the same conditions
    # (see docs/AI.md §18).
    #
    # Promotion depended on the deterministic preference-safety guard in
    # app/services/local_llm.py: v4 alone scored 23/25 and still credited the
    # customer with preferences they had not set. The guard closes that class
    # outright, so it is not optional for this adapter.
    #
    # The v1, v2 and v3 adapters are retained on disk and can be selected by
    # setting this variable. If the configured directory is absent, local_llm
    # falls back to the base model rather than failing.
    LLM_ADAPTER_PATH: str | None = os.environ.get(
        "LLM_ADAPTER_PATH", str(BASE_DIR / "models" / "qwen3-0.6b-quickjunction-lora-v4")
    )
    LLM_MAX_NEW_TOKENS: int = int(os.environ.get("LLM_MAX_NEW_TOKENS", "48"))

    # Load the model on a background thread at startup instead of lazily on
    # the first explanation request. Measured: 18.3 s for the first request
    # cold, ~3.7 s warm -- so this moves a very visible wait off the user.
    #
    # Off by default here and switched on for development below, because each
    # worker process warms its own copy: N gunicorn workers means N resident
    # 1.2 GB models. That is an operator's decision, not a safe default, so
    # production must opt in explicitly after checking the memory budget.
    LLM_WARMUP: bool = _env_bool("LLM_WARMUP", False)

    # --- cloud AI: Google Gemini (DC8) ------------------------------------
    # Separate from the local Qwen settings above in every respect. That
    # model is offline and has no key; this one leaves the premises and
    # costs money per request, so the defaults are the cautious ones.
    #
    # AI-003: **off unless switched on.** An installation that never sets
    # AI_ENABLED has no cloud AI at all -- the feature is hidden, no key is
    # read, and nothing is ever sent anywhere.
    AI_ENABLED: bool = _env_bool("AI_ENABLED", False)

    # D-AI-02 (how the key is stored) is an open product decision. Until it
    # is made, the key is read from the environment only: never from the
    # database, and never editable through the admin UI, so it cannot be
    # read back out of a page, an export or a backup. app/services/
    # ai_provider.py is the only module that reads it, sends it in a header
    # rather than a URL, and redacts it from any text that could be logged.
    GEMINI_API_KEY: str | None = os.environ.get("GEMINI_API_KEY") or None

    # D-AI-04 (which model) is open; this is a default, not a decision.
    GEMINI_MODEL: str = os.environ.get("GEMINI_MODEL", "gemini-3.6-flash")

    # A **hard** monthly request allowance (approved plan §2.4): at 100% the
    # assistant pauses rather than warning and continuing. Zero means no
    # allowance has been granted, so nothing may be spent -- the safe
    # reading of an unset budget on a metered service.
    #
    # Subscription and payment verification is manual and deliberately
    # outside this application: nothing here contacts a billing API, and no
    # cost figure is ever computed from a rate this code invented.
    AI_MONTHLY_REQUEST_ALLOWANCE: int = int(os.environ.get("AI_MONTHLY_REQUEST_ALLOWANCE", "0"))

    # Bounds on a single call. A provider that stops answering must not hold
    # a worker, and an unbounded answer is an unbounded bill.
    AI_REQUEST_TIMEOUT: float = float(os.environ.get("AI_REQUEST_TIMEOUT", "20"))
    AI_MAX_OUTPUT_TOKENS: int = int(os.environ.get("AI_MAX_OUTPUT_TOKENS", "800"))

    # --- errors / logging -------------------------------------------------
    # Never re-raise handled exceptions to the client.
    PROPAGATE_EXCEPTIONS: bool = False
    LOG_LEVEL: str = os.environ.get("LOG_LEVEL", "INFO")
    LOG_DIR: Path = BASE_DIR / "logs"
    LOG_TO_FILE: bool = True

    @classmethod
    def validate(cls) -> None:
        """Fail fast on a configuration that cannot be used safely."""
        missing = [
            name
            for name in ("SECRET_KEY", "SQLALCHEMY_DATABASE_URI")
            if not getattr(cls, name)
        ]
        if cls.TRUSTED_PROXY_COUNT < 0:
            raise ConfigError("TRUSTED_PROXY_COUNT must be 0 or a positive number of proxies.")
        if not (1 <= cls.STAFF_INVITE_TTL_HOURS <= 720 and 1 <= cls.PASSWORD_RESET_TTL_HOURS <= 720):
            raise ConfigError("STAFF_INVITE_TTL_HOURS and PASSWORD_RESET_TTL_HOURS must be 1-720.")
        if cls.RESERVATION_ACTIVE_LIMIT < 1:
            raise ConfigError("RESERVATION_ACTIVE_LIMIT must be at least 1.")
        if cls.REDIS_URL and not redis_url_is_supported(cls.REDIS_URL):
            raise ConfigError(
                f"{cls.__name__}: REDIS_URL must be a redis://, rediss:// or unix:// URL (value not shown)."
            )
        if cls.HQ_URL and not hq_url_is_safe(cls.HQ_URL):
            raise ConfigError("HQ_URL must be https:// (plain http only to localhost), so the token is never sent in the clear.")
        if not 50 <= cls.REDIS_SOCKET_TIMEOUT_MS <= 2000:
            raise ConfigError("REDIS_SOCKET_TIMEOUT_MS must be 50-2000.")
        if set(cls.RATE_LIMITS) != set(BaseConfig.RATE_LIMITS):
            raise ConfigError("RATE_LIMITS must define exactly these policies: "
                              + ", ".join(sorted(BaseConfig.RATE_LIMITS)) + ".")
        for name, policy in cls.RATE_LIMITS.items():
            if (not isinstance(policy, tuple) or len(policy) != 2
                    or not all(isinstance(v, int) and not isinstance(v, bool) and v >= 1 for v in policy)):
                raise ConfigError(f"RATE_LIMITS[{name!r}] must be (limit, window_seconds), both positive integers.")
        if missing:
            env_names = {"SQLALCHEMY_DATABASE_URI": "DATABASE_URL"}
            required = ", ".join(env_names.get(n, n) for n in missing)
            raise ConfigError(
                f"{cls.__name__}: missing required environment variable(s): "
                f"{required}. Copy .env.example to .env and fill it in."
            )
        # SQLAlchemy's own parse error repeats the whole URL, password included.
        if _parse_database_url(cls.SQLALCHEMY_DATABASE_URI) is None:
            raise ConfigError(f"{cls.__name__}: DATABASE_URL is not a valid database URL (value not shown).")


class DevelopmentConfig(BaseConfig):
    ENV_NAME = "development"
    DEBUG = True
    # Plain HTTP on localhost, so the Secure flag would drop the cookie.
    SESSION_COOKIE_SECURE = False
    LOG_LEVEL = os.environ.get("LOG_LEVEL", "DEBUG")
    # One process, one model: warming up here is free and removes the 18 s
    # first-request wait that a demonstration would otherwise hit.
    LLM_WARMUP: bool = _env_bool("LLM_WARMUP", True)

    @classmethod
    def validate(cls) -> None:
        super().validate()
        # An in-memory database is empty on every start, so the server would
        # answer every page with "no such table". The usual cause is a
        # DATABASE_URL set in the shell: it overrides .env, because
        # load_dotenv never replaces a variable that is already set.
        if database_is_in_memory(cls.SQLALCHEMY_DATABASE_URI):
            raise ConfigError(
                "DevelopmentConfig: DATABASE_URL points at an in-memory SQLite database, which is "
                "empty on every start. A DATABASE_URL set in this shell overrides .env -- check with "
                "'Get-ChildItem Env:DATABASE_URL' and remove it with 'Remove-Item Env:DATABASE_URL'."
            )


class TestingConfig(BaseConfig):
    ENV_NAME = "testing"
    TESTING = True
    DEBUG = False
    # Tests must never touch a real database or need a running MySQL server.
    SQLALCHEMY_DATABASE_URI = os.environ.get("TEST_DATABASE_URL", "sqlite://")
    SQLALCHEMY_ENGINE_OPTIONS: dict = {}
    SECRET_KEY = os.environ.get("TEST_SECRET_KEY", "testing-only-not-a-secret")
    SESSION_COOKIE_SECURE = False
    WTF_CSRF_ENABLED = False
    LOG_TO_FILE = False
    LOG_LEVEL = "WARNING"
    # The 1.2 GB model must never be loaded by the ordinary test suite --
    # tests that exercise inference opt in explicitly by flipping this.
    LLM_ENABLED = False
    # DC8: cloud AI is off and unkeyed under test, so no test can reach the
    # provider or spend an allowance by accident. The tests that exercise
    # the AI paths set these explicitly and stub the transport.
    AI_ENABLED = False
    GEMINI_API_KEY = None
    AI_MONTHLY_REQUEST_ALLOWANCE = 0
    # Never taken from the environment: the suite's limiter state must be
    # per-test and in memory. The Redis tests opt in through TEST_REDIS_URL.
    REDIS_URL = None


class ProductionConfig(BaseConfig):
    ENV_NAME = "production"
    DEBUG = False
    TESTING = False

    @classmethod
    def validate(cls) -> None:
        super().validate()
        if cls.DEBUG or cls.TESTING:
            raise ConfigError("Debug/testing mode is forbidden in production.")
        if cls.SECRET_KEY in _WEAK_SECRETS or len(cls.SECRET_KEY or "") < 32:
            raise ConfigError(
                "SECRET_KEY is weak or a placeholder. Generate one with: "
                "python -c \"import secrets; print(secrets.token_urlsafe(64))\""
            )
        uri = cls.SQLALCHEMY_DATABASE_URI or ""
        if uri.startswith("sqlite"):
            raise ConfigError("Production requires the MySQL DATABASE_URL.")
        if database_uses_root(uri):
            raise ConfigError(
                "DATABASE_URL connects as the MySQL root account. Use the dedicated "
                "application account instead -- see docs/MYSQL_SETUP_HANDOFF.md section 5."
            )
        # tavora_server.py sets TAVORA_SINGLE_PROCESS: one waitress process,
        # so in-memory counters already are the shared store.
        if not cls.REDIS_URL and os.environ.get("TAVORA_SINGLE_PROCESS") != "1":
            raise ConfigError(
                "Production requires REDIS_URL: without a shared store each worker would "
                "enforce rate limits on its own. See docs/SECURITY.md section 22."
            )


def redis_url_is_supported(url: str | None) -> bool:
    """True for a redis://, rediss:// or unix:// URL that names a host (or,
    for unix://, a socket path). Never returns or logs any part of it."""
    from urllib.parse import urlsplit

    try:
        parts = urlsplit(url or "")
        if parts.scheme in ("redis", "rediss"):
            parts.port  # a non-numeric port raises ValueError here
            return bool(parts.hostname)
    except ValueError:
        return False
    return parts.scheme == "unix" and bool(parts.path)


def hq_url_is_safe(url: str) -> bool:
    from urllib.parse import urlsplit

    parts = urlsplit(url)
    if parts.scheme == "https":
        return bool(parts.hostname)
    return parts.scheme == "http" and parts.hostname in ("localhost", "127.0.0.1")


def _parse_database_url(uri: str | None):
    """The parsed SQLAlchemy URL, or None if ``uri`` cannot be parsed.
    ValueError too: a non-numeric port (e.g. a password typed after the
    host) raises it with the offending text in its message."""
    from sqlalchemy.engine import make_url
    from sqlalchemy.exc import ArgumentError

    try:
        return make_url(uri)
    except (ArgumentError, ValueError):
        return None


def database_uses_root(uri: str | None) -> bool:
    """True when the DSN's user is MySQL ``root``. Parses the URL rather than
    pattern-matching it, and never returns or logs any part of it."""
    url = _parse_database_url(uri) if uri else None
    return url is not None and (url.username or "").lower() == "root"


def database_is_in_memory(uri: str | None) -> bool:
    """True for an in-memory SQLite URL (``sqlite://``, ``sqlite:///:memory:``,
    ``file::memory:`` or ``mode=memory``). Never returns any part of it."""
    url = _parse_database_url(uri) if uri else None
    if url is None or not url.drivername.startswith("sqlite"):
        return False
    database = url.database or ""
    return database in ("", ":memory:") or database.startswith("file::memory:") or url.query.get("mode") == "memory"


_WEAK_SECRETS = {
    None,
    "",
    "change-me",
    "changeme",
    "secret",
    "dev",
    "development",
    "testing-only-not-a-secret",
    "replace-with-a-64-char-random-string",
}

CONFIGS: dict[str, type[BaseConfig]] = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}

DEFAULT_CONFIG = "development"


def get_config(name: str | None = None) -> type[BaseConfig]:
    """Resolve a config class by name, falling back to ``APP_ENV``."""
    key = (name or os.environ.get("APP_ENV") or DEFAULT_CONFIG).strip().lower()
    try:
        return CONFIGS[key]
    except KeyError:
        raise ConfigError(
            f"Unknown configuration {key!r}. Expected one of: "
            f"{', '.join(sorted(CONFIGS))}."
        ) from None

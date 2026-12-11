"""Application configuration loaded from environment variables.

Secrets are never hard-coded: every sensitive value comes from the environment
(see ``.env.example`` at the repository root).
"""
from __future__ import annotations

import os
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR.parent / ".env")
load_dotenv(BASE_DIR / ".env")


def _bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


def _database_url() -> str:
    url = os.getenv("DATABASE_URL", "postgresql+psycopg://mailbox:mailbox@localhost:5432/mailbox_hub")
    # Hosted Postgres (Neon etc.) hands out bare URLs; select the psycopg 3 driver.
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix):]
    return url


# Serverless hosting (Vercel): no Redis, no Celery, no long-lived sockets.
SERVERLESS = _bool("SERVERLESS", False)


class Config:
    ENV_NAME = "base"
    SERVERLESS = SERVERLESS
    TESTING = False
    DEBUG = False

    SECRET_KEY = os.getenv("SECRET_KEY", "")
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "")

    # --- Database -----------------------------------------------------------
    SQLALCHEMY_DATABASE_URI = _database_url()
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS: dict = {"pool_pre_ping": True}
    if SERVERLESS:
        # Few connections per instance; no server-side prepares behind a pooler.
        SQLALCHEMY_ENGINE_OPTIONS.update(pool_size=2, max_overflow=3, pool_recycle=240)
        if SQLALCHEMY_DATABASE_URI.startswith("postgresql+psycopg"):
            SQLALCHEMY_ENGINE_OPTIONS["connect_args"] = {"prepare_threshold": None}

    # --- Redis / Celery -------------------------------------------------------
    REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")
    CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", REDIS_URL)
    CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", REDIS_URL)
    CELERY_TASK_ALWAYS_EAGER = _bool("CELERY_TASK_ALWAYS_EAGER", False)
    PURGE_INTERVAL_SECONDS = _int("PURGE_INTERVAL_SECONDS", 30)

    # --- Socket.IO --------------------------------------------------------------
    # Redis message queue lets Celery workers and multiple web processes emit events.
    SOCKETIO_MESSAGE_QUEUE = os.getenv("SOCKETIO_MESSAGE_QUEUE", REDIS_URL)

    # --- Auth / JWT (httpOnly cookies + double-submit CSRF) -------------------
    JWT_TOKEN_LOCATION = ["cookies"]
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(minutes=_int("JWT_ACCESS_MINUTES", 60 * 12))
    JWT_COOKIE_SECURE = _bool("JWT_COOKIE_SECURE", True)
    JWT_COOKIE_SAMESITE = os.getenv("JWT_COOKIE_SAMESITE", "Strict")
    JWT_COOKIE_CSRF_PROTECT = True
    JWT_CSRF_IN_COOKIES = True
    JWT_ACCESS_COOKIE_PATH = "/"
    JWT_SESSION_COOKIE = False

    # One-time token required to create the single owner account via the API.
    SETUP_TOKEN = os.getenv("SETUP_TOKEN", "")

    # --- CORS ------------------------------------------------------------------
    CORS_ORIGINS = _list("CORS_ORIGINS", "http://localhost:5173")

    # --- Rate limiting -----------------------------------------------------------
    RATELIMIT_STORAGE_URI = os.getenv("RATELIMIT_STORAGE_URI", REDIS_URL)
    RATELIMIT_DEFAULT = os.getenv("RATELIMIT_DEFAULT", "300 per minute")
    RATELIMIT_HEADERS_ENABLED = True
    RATELIMIT_LOGIN = os.getenv("RATELIMIT_LOGIN", "10 per minute;50 per hour")
    RATELIMIT_WEBHOOK = os.getenv("RATELIMIT_WEBHOOK", "600 per minute")

    # --- Email / inbound provider -------------------------------------------------
    INBOUND_PROVIDER = os.getenv("INBOUND_PROVIDER", "mailgun")  # mailgun | cloudflare
    MAILGUN_WEBHOOK_SIGNING_KEY = os.getenv("MAILGUN_WEBHOOK_SIGNING_KEY", "")
    CLOUDFLARE_WEBHOOK_SECRET = os.getenv("CLOUDFLARE_WEBHOOK_SECRET", "")
    WEBHOOK_TIMESTAMP_TOLERANCE = _int("WEBHOOK_TIMESTAMP_TOLERANCE", 300)
    MAX_INBOUND_BYTES = _int("MAX_INBOUND_BYTES", 25 * 1024 * 1024)
    MAX_CONTENT_LENGTH = MAX_INBOUND_BYTES + 1024 * 1024

    # MX hosts a domain must point to (per provider) before it is considered verified.
    # Mailgun EU accounts use mxa.eu.mailgun.org,mxb.eu.mailgun.org.
    MAILGUN_MX_HOSTS = _list("MAILGUN_MX_HOSTS", "mxa.mailgun.org,mxb.mailgun.org")
    CLOUDFLARE_MX_HOSTS = _list(
        "CLOUDFLARE_MX_HOSTS",
        "route1.mx.cloudflare.net,route2.mx.cloudflare.net,route3.mx.cloudflare.net",
    )
    # Development escape hatch. Never enable in production.
    ALLOW_UNVERIFIED_DOMAINS = _bool("ALLOW_UNVERIFIED_DOMAINS", False)

    # --- Web Push notifications (leave empty to disable) ------------------------------
    VAPID_PUBLIC_KEY = os.getenv("VAPID_PUBLIC_KEY", "")
    VAPID_PRIVATE_KEY = os.getenv("VAPID_PRIVATE_KEY", "")
    VAPID_SUBJECT = os.getenv("VAPID_SUBJECT", "https://localhost")  # site URL or mailto:

    # --- Retention / limits --------------------------------------------------------
    MESSAGE_RETENTION_MINUTES = _int("MESSAGE_RETENTION_MINUTES", 10)
    MAX_MAILBOXES = _int("MAX_MAILBOXES", 1000)
    MAX_BULK_GENERATE = _int("MAX_BULK_GENERATE", 1000)

    # Number of reverse proxies in front of the app (Nginx = 1). Enables real client IPs
    # for rate limiting and audit logs. Leave 0 when the app is exposed directly.
    TRUSTED_PROXY_COUNT = _int("TRUSTED_PROXY_COUNT", 0)

    # --- Operations ------------------------------------------------------------------
    BACKUP_DIR = os.getenv("BACKUP_DIR", "/backups")
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")


class DevelopmentConfig(Config):  
    ENV_NAME = "development"
    DEBUG = True
    JWT_COOKIE_SECURE = _bool("JWT_COOKIE_SECURE", False)
    JWT_COOKIE_SAMESITE = os.getenv("JWT_COOKIE_SAMESITE", "Lax")
    SECRET_KEY = Config.SECRET_KEY or "dev-only-secret-key-change-me"
    JWT_SECRET_KEY = Config.JWT_SECRET_KEY or "dev-only-jwt-secret-key-change-me-please"


class TestingConfig(Config):
    ENV_NAME = "testing"
    TESTING = True
    SECRET_KEY = "test-secret-key"
    JWT_SECRET_KEY = "test-jwt-secret-key-that-is-long-enough"
    SQLALCHEMY_DATABASE_URI = os.getenv("TEST_DATABASE_URL", "sqlite://")
    SQLALCHEMY_ENGINE_OPTIONS: dict = {}
    JWT_COOKIE_SECURE = False
    JWT_COOKIE_SAMESITE = "Lax"
    CELERY_TASK_ALWAYS_EAGER = True
    CELERY_BROKER_URL = "memory://"
    CELERY_RESULT_BACKEND = "cache+memory://"
    SOCKETIO_MESSAGE_QUEUE = None
    RATELIMIT_STORAGE_URI = "memory://"
    RATELIMIT_ENABLED = True
    SETUP_TOKEN = "test-setup-token"
    MAILGUN_WEBHOOK_SIGNING_KEY = "test-mailgun-signing-key"
    CLOUDFLARE_WEBHOOK_SECRET = "test-cloudflare-secret"
    INBOUND_PROVIDER = "mailgun"
    BACKUP_DIR = ""
    CORS_ORIGINS = ["http://localhost:5173"]


class ProductionConfig(Config):
    ENV_NAME = "production"


CONFIGS = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}


def get_config(name: str | None = None) -> type[Config]:
    return CONFIGS.get(name or os.getenv("APP_ENV", "development"), DevelopmentConfig)
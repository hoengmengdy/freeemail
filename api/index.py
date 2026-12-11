"""Vercel serverless entry point: exposes the Flask app for every /api/* request."""
import os
import sys
from pathlib import Path

os.environ.setdefault("APP_ENV", "production")
os.environ.setdefault("SERVERLESS", "true")
# No Redis on Vercel: in-process defaults (override with environment variables).
os.environ.setdefault("SOCKETIO_MESSAGE_QUEUE", "")
os.environ.setdefault("RATELIMIT_STORAGE_URI", "memory://")
os.environ.setdefault("CELERY_BROKER_URL", "memory://")
os.environ.setdefault("CELERY_RESULT_BACKEND", "cache+memory://")
os.environ.setdefault("TRUSTED_PROXY_COUNT", "1")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app import create_app  # noqa: E402

app = create_app()

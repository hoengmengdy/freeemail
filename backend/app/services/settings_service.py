"""Runtime settings stored in the database, with defaults from config.

Only non-secret values live here. Provider keys and webhook secrets stay in
environment variables and are never returned by the API.
"""
from __future__ import annotations

from flask import current_app

from ..extensions import db
from ..models import Setting

DEFAULT_OTP_KEYWORDS = [
    "otp",
    "one-time",
    "one time",
    "verification",
    "verify",
    "code",
    "passcode",
    "pin",
    "security code",
    "login",
    "sign in",
    "sign-in",
    "2fa",
    "two-factor",
    "authentication",
    "confirm",
    "confirmation",
    "mã xác nhận",
    "mã xác minh",
    "mã otp",
]


def _defaults() -> dict:
    return {
        "message_retention_minutes": current_app.config["MESSAGE_RETENTION_MINUTES"],
        "otp_enabled": True,
        "otp_min_length": 4,
        "otp_max_length": 8,
        "otp_keywords": list(DEFAULT_OTP_KEYWORDS),
        "otp_trusted_senders": [],
        "otp_ignored_senders": [],
        "block_remote_images": True,
    }


LIMITS = {
    "message_retention_minutes": (1, 1440),
    "otp_min_length": (4, 8),
    "otp_max_length": (4, 8),
}


def get_settings() -> dict:
    values = _defaults()
    for row in db.session.scalars(db.select(Setting)).all():
        if row.key in values:
            values[row.key] = row.value
    return values


def get_setting(key: str):
    return get_settings()[key]


def update_settings(changes: dict) -> dict:
    allowed = _defaults().keys()
    for key, value in changes.items():
        if key not in allowed:
            continue
        row = db.session.get(Setting, key)
        if row is None:
            db.session.add(Setting(key=key, value=value))
        else:
            row.value = value
    db.session.flush()
    return get_settings()

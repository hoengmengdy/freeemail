"""Helpers for the authenticated owner."""
import uuid

from flask_jwt_extended import get_jwt_identity

from ..extensions import db
from ..models import User
from .errors import APIError


def current_user_id() -> uuid.UUID:
    try:
        return uuid.UUID(get_jwt_identity())
    except (TypeError, ValueError):
        raise APIError("Invalid session.", 401, "unauthorized")


def current_user() -> User:
    user = db.session.get(User, current_user_id())
    if user is None:
        raise APIError("Account no longer exists.", 401, "unauthorized")
    return user


def parse_uuid(value: str) -> uuid.UUID:
    try:
        return uuid.UUID(str(value))
    except ValueError:
        raise APIError("Resource not found.", 404, "not_found")

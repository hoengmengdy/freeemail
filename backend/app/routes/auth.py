"""Authentication: single-owner setup, login, logout, session, password change."""
from __future__ import annotations

import hmac
from datetime import datetime, timezone

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import (
    create_access_token,
    get_jwt,
    jwt_required,
    set_access_cookies,
    unset_jwt_cookies,
)
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select

from ..extensions import db, limiter
from ..models import RevokedToken, User
from ..utils.audit import audit
from ..utils.auth import current_user, current_user_id
from ..utils.errors import APIError
from ..utils.security import (
    hash_password,
    needs_rehash,
    validate_password_strength,
    verify_password,
)
from ..utils.time import utcnow

bp = Blueprint("auth", __name__, url_prefix="/api/auth")


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)


class SetupIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=256)
    setup_token: str = Field(min_length=1, max_length=256)


class ChangePasswordIn(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=1, max_length=256)


def _owner_exists() -> bool:
    return (db.session.scalar(select(func.count(User.id))) or 0) > 0


def _revoke(claims: dict) -> None:
    db.session.merge(RevokedToken(
        jti=claims["jti"], expires_at=datetime.fromtimestamp(claims["exp"], tz=timezone.utc)))


def _session_response(user: User, status: int = 200):
    token = create_access_token(identity=str(user.id))
    resp = jsonify({"user": user.to_dict()})
    set_access_cookies(resp, token)
    return resp, status


@bp.get("/setup-status")
def setup_status():
    return jsonify({
        "setup_required": not _owner_exists(),
        "setup_enabled": bool(current_app.config["SETUP_TOKEN"]),
    })


@bp.post("/setup")
@limiter.limit("5 per hour")
def setup():
    """Create the single owner account. Requires SETUP_TOKEN; only works once."""
    data = SetupIn.model_validate(request.get_json(silent=True) or {})
    expected = current_app.config["SETUP_TOKEN"]
    if _owner_exists():
        raise APIError("Owner account already exists.", 409, "setup_complete")
    if not expected or not hmac.compare_digest(expected, data.setup_token):
        audit("auth.setup_denied", commit=True)
        raise APIError("Invalid setup token.", 403, "forbidden")
    if err := validate_password_strength(data.password):
        raise APIError(err, 422, "weak_password")

    user = User(email=data.email.lower(), password_hash=hash_password(data.password),
                password_changed_at=utcnow(), last_login_at=utcnow())
    db.session.add(user)
    db.session.flush()
    audit("auth.setup", user_id=user.id, details={"email": user.email})
    db.session.commit()
    return _session_response(user, 201)


@bp.post("/login")
@limiter.limit(lambda: current_app.config["RATELIMIT_LOGIN"])
def login():
    data = LoginIn.model_validate(request.get_json(silent=True) or {})
    user = db.session.scalar(select(User).where(User.email == data.email.lower()))
    if not verify_password(user.password_hash if user else None, data.password):
        audit("auth.login_failed", details={"email": data.email.lower()}, commit=True)
        raise APIError("Invalid email or password.", 401, "invalid_credentials")
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(data.password)
    user.last_login_at = utcnow()
    audit("auth.login", user_id=user.id)
    db.session.commit()
    return _session_response(user)


@bp.post("/logout")
@jwt_required()
def logout():
    claims = get_jwt()
    _revoke(claims)
    audit("auth.logout", user_id=current_user_id())
    db.session.commit()
    resp = jsonify({"ok": True})
    unset_jwt_cookies(resp)
    return resp


@bp.get("/me")
@jwt_required()
def me():
    return jsonify({"user": current_user().to_dict()})


@bp.post("/change-password")
@jwt_required()
@limiter.limit("5 per hour")
def change_password():
    data = ChangePasswordIn.model_validate(request.get_json(silent=True) or {})
    user = current_user()
    if not verify_password(user.password_hash, data.current_password):
        raise APIError("Current password is incorrect.", 400, "invalid_credentials")
    if err := validate_password_strength(data.new_password):
        raise APIError(err, 422, "weak_password")
    user.password_hash = hash_password(data.new_password)
    user.password_changed_at = utcnow()
    # Revoke the current token; the client receives a fresh one.
    claims = get_jwt()
    _revoke(claims)
    audit("auth.password_changed", user_id=user.id)
    db.session.commit()
    return _session_response(user)

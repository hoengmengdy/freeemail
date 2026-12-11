"""Web Push subscription management for the signed-in owner."""
from __future__ import annotations

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import jwt_required
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select

from ..extensions import db, limiter
from ..models import PushSubscription
from ..services import push_service
from ..utils.auth import current_user
from ..utils.errors import APIError

bp = Blueprint("push", __name__, url_prefix="/api/push")


class KeysIn(BaseModel):
    p256dh: str = Field(min_length=20, max_length=255, pattern=r"^[A-Za-z0-9_=-]+$")
    auth: str = Field(min_length=8, max_length=255, pattern=r"^[A-Za-z0-9_=-]+$")


class SubscriptionIn(BaseModel):
    endpoint: str = Field(min_length=10, max_length=1024)
    keys: KeysIn


class EndpointIn(BaseModel):
    endpoint: str = Field(min_length=10, max_length=1024)


@bp.get("/config")
@jwt_required()
def config():
    return jsonify({"enabled": push_service.is_enabled(),
                    "public_key": current_app.config["VAPID_PUBLIC_KEY"] or None})


@bp.post("/subscribe")
@jwt_required()
@limiter.limit("30 per minute")
def subscribe():
    data = SubscriptionIn.model_validate(request.get_json(silent=True) or {})
    if not push_service.is_enabled():
        raise APIError("Notifications are not configured.", 503, "push_disabled")
    if not push_service.is_allowed_endpoint(data.endpoint):
        raise APIError("Unsupported push service.", 422, "invalid_endpoint")
    user = current_user()
    sub = db.session.scalar(
        select(PushSubscription).where(PushSubscription.endpoint == data.endpoint))
    if sub is None:
        count = db.session.scalar(select(func.count(PushSubscription.id)).where(
            PushSubscription.user_id == user.id)) or 0
        if count >= push_service.MAX_SUBSCRIPTIONS:
            oldest = db.session.scalar(select(PushSubscription).where(
                PushSubscription.user_id == user.id).order_by(PushSubscription.created_at).limit(1))
            db.session.delete(oldest)
        sub = PushSubscription(endpoint=data.endpoint)
        db.session.add(sub)
    sub.user_id, sub.p256dh, sub.auth = user.id, data.keys.p256dh, data.keys.auth
    db.session.commit()
    return jsonify({"ok": True})


@bp.post("/unsubscribe")
@jwt_required()
def unsubscribe():
    data = EndpointIn.model_validate(request.get_json(silent=True) or {})
    db.session.execute(delete(PushSubscription).where(
        PushSubscription.user_id == current_user().id,
        PushSubscription.endpoint == data.endpoint))
    db.session.commit()
    return jsonify({"ok": True})


@bp.post("/test")
@jwt_required()
@limiter.limit("10 per minute")
def test():
    sent = push_service.send_to_user(current_user().id, {
        "title": "MailBox Hub", "body": "Notifications are working.",
        "url": "/inbox", "tag": "test"})
    return jsonify({"sent": sent})

"""Health, statistics, activity and settings."""
from __future__ import annotations

import os
from datetime import datetime, timezone

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import jwt_required
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select, text

from ..extensions import db
from ..models import AuditLog
from ..services import settings_service, stats_service
from ..services.domain_service import expected_mx_hosts
from ..utils.audit import audit
from ..utils.auth import current_user_id
from ..utils.errors import APIError
from ..utils.pagination import paginate
from ..utils.time import iso

bp = Blueprint("system", __name__, url_prefix="/api")


def _check_db() -> dict:
    try:
        db.session.execute(text("SELECT 1"))
        return {"ok": True, "dialect": db.engine.dialect.name}
    except Exception as exc:  # pragma: no cover - depends on infra
        return {"ok": False, "error": exc.__class__.__name__}


def _check_redis() -> dict:
    if current_app.config["SERVERLESS"]:
        return {"ok": True, "mode": "not used"}
    if current_app.config.get("TESTING"):
        return {"ok": True, "skipped": "testing"}
    try:
        import redis

        client = redis.Redis.from_url(current_app.config["REDIS_URL"], socket_timeout=2)
        client.ping()
        return {"ok": True}
    except Exception as exc:  # pragma: no cover - depends on infra
        return {"ok": False, "error": exc.__class__.__name__}


def _check_workers() -> dict:
    if current_app.config["SERVERLESS"]:
        return {"ok": True, "mode": "on request"}
    if current_app.config.get("CELERY_TASK_ALWAYS_EAGER"):
        return {"ok": True, "mode": "eager"}
    try:  # pragma: no cover - depends on infra
        replies = current_app.extensions["celery"].control.ping(timeout=1.0) or []
        return {"ok": bool(replies), "workers": len(replies)}
    except Exception as exc:  # pragma: no cover
        return {"ok": False, "error": exc.__class__.__name__}


def _backup_status() -> dict:
    path = current_app.config.get("BACKUP_DIR")
    if not path or not os.path.isdir(path):
        return {"configured": False}
    files = [os.path.join(path, f) for f in os.listdir(path) if f.endswith((".sql.gz", ".dump"))]
    if not files:
        return {"configured": True, "count": 0, "last_backup_at": None}
    latest = max(files, key=os.path.getmtime)
    return {
        "configured": True,
        "count": len(files),
        "last_backup_at": iso(datetime.fromtimestamp(os.path.getmtime(latest), tz=timezone.utc)),
        "last_backup_size": os.path.getsize(latest),
    }


@bp.get("/health")
def health():
    """Public liveness probe; reveals no configuration."""
    database = _check_db()
    status = 200 if database["ok"] else 503
    return jsonify({"status": "ok" if database["ok"] else "degraded"}), status


@bp.get("/system/health")
@jwt_required()
def system_health():
    from ..webhooks.providers import PROVIDERS

    cfg = current_app.config
    provider_name = cfg["INBOUND_PROVIDER"]
    provider = PROVIDERS.get(provider_name)
    return jsonify({
        "database": _check_db(),
        "redis": _check_redis(),
        "workers": _check_workers(),
        "backup": _backup_status(),
        "email_provider": {
            "name": provider_name,
            # Only whether a secret is set - never the secret itself.
            "webhook_secret_configured": bool(provider and provider().configured),
            "webhook_path": "/api/webhooks/inbound",
            "expected_mx": expected_mx_hosts().get(provider_name, []),
        },
        "security": {
            "secure_cookies": cfg["JWT_COOKIE_SECURE"],
            "csrf_protection": cfg["JWT_COOKIE_CSRF_PROTECT"],
            "allow_unverified_domains": cfg["ALLOW_UNVERIFIED_DOMAINS"],
            "cors_origins": cfg["CORS_ORIGINS"],
            "rate_limit_default": cfg["RATELIMIT_DEFAULT"],
        },
        "limits": {"max_mailboxes": cfg["MAX_MAILBOXES"],
                   "max_bulk_generate": cfg["MAX_BULK_GENERATE"]},
        "environment": cfg["ENV_NAME"],
    })


@bp.get("/stats")
@jwt_required()
def stats():
    return jsonify(stats_service.dashboard_stats(current_user_id()))


@bp.get("/activity")
@jwt_required()
def activity():
    stmt = select(AuditLog).where(AuditLog.user_id == current_user_id())
    if request.args.get("action"):
        stmt = stmt.where(AuditLog.action.startswith(request.args["action"], autoescape=True))
    return jsonify(paginate(stmt.order_by(AuditLog.created_at.desc()), lambda a: a.to_dict(),
                            default_per_page=20))


class SettingsPatch(BaseModel):
    message_retention_minutes: int | None = Field(default=None, ge=1, le=1440)
    otp_enabled: bool | None = None
    otp_min_length: int | None = Field(default=None, ge=4, le=8)
    otp_max_length: int | None = Field(default=None, ge=4, le=8)
    otp_keywords: list[str] | None = Field(default=None, max_length=100)
    otp_trusted_senders: list[str] | None = Field(default=None, max_length=200)
    otp_ignored_senders: list[str] | None = Field(default=None, max_length=200)
    block_remote_images: bool | None = None

    @field_validator("otp_keywords", "otp_trusted_senders", "otp_ignored_senders")
    @classmethod
    def _clean_list(cls, v):
        if v is None:
            return v
        out = []
        for item in v:
            item = str(item).strip().lower()[:100]
            if item and item not in out:
                out.append(item)
        return out


@bp.get("/settings")
@jwt_required()
def get_settings():
    return jsonify({"settings": settings_service.get_settings()})


@bp.patch("/settings")
@jwt_required()
def patch_settings():
    data = SettingsPatch.model_validate(request.get_json(silent=True) or {})
    changes = data.model_dump(exclude_none=True)
    current = settings_service.get_settings()
    lo = changes.get("otp_min_length", current["otp_min_length"])
    hi = changes.get("otp_max_length", current["otp_max_length"])
    if lo > hi:
        raise APIError("Minimum OTP length cannot exceed maximum.", 422, "validation_error")
    if "otp_keywords" in changes and not changes["otp_keywords"]:
        raise APIError("At least one OTP keyword is required.", 422, "validation_error")
    result = settings_service.update_settings(changes)
    audit("settings.updated", user_id=current_user_id(), details={"keys": sorted(changes)})
    db.session.commit()
    return jsonify({"settings": result})

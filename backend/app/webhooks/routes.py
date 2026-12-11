"""POST /api/webhooks/inbound - signed inbound email delivery.

Response codes are chosen for provider retry semantics:

* 200 - stored (or an already-processed duplicate/replay): do not retry.
* 401 - signature invalid: logged and rejected.
* 400 - malformed payload: logged.
* 406 - no recipient matches an active mailbox. Mailgun does not retry 406.
* 5xx - unexpected failure: the provider retries; storage is idempotent.
"""
from __future__ import annotations

import logging

from flask import Blueprint, current_app, jsonify, request
from sqlalchemy.exc import IntegrityError

from ..extensions import db, limiter
from ..models import WebhookReplay
from ..services.inbound_service import MalformedEmail, process_inbound
from ..utils.audit import audit
from .providers import SignatureError, get_provider

log = logging.getLogger("mailbox_hub.webhooks")
bp = Blueprint("webhooks", __name__, url_prefix="/api/webhooks")


def _reject(reason: str, status: int, provider: str):
    log.warning("Inbound webhook rejected (%s): %s", provider, reason)
    try:
        audit("webhook.rejected", details={"provider": provider, "reason": reason,
                                           "status": status}, commit=True)
    except Exception:  # pragma: no cover
        db.session.rollback()
    return jsonify({"status": "rejected", "reason": reason}), status


@bp.post("/inbound")
@bp.post("/inbound/<provider_name>")
@limiter.limit(lambda: current_app.config["RATELIMIT_WEBHOOK"])
def inbound(provider_name: str | None = None):
    try:
        provider = get_provider(provider_name)
    except KeyError:
        return jsonify({"status": "rejected", "reason": "Unknown provider."}), 404

    if request.content_length and request.content_length > current_app.config["MAX_CONTENT_LENGTH"]:
        return _reject("Payload too large.", 413, provider.name)

    try:
        verified = provider.verify(request)
    except SignatureError as exc:
        return _reject(str(exc), 401, provider.name)

    if db.session.get(WebhookReplay, verified.replay_token[:128]):
        return jsonify({"status": "duplicate"}), 200

    try:
        parsed = provider.parse(request)
        result = process_inbound(parsed)
    except MalformedEmail as exc:
        db.session.rollback()
        return _reject(f"Malformed message: {exc}", 400, provider.name)
    except Exception:
        db.session.rollback()
        log.exception("Inbound processing failed; provider will retry.")
        try:
            audit("webhook.failed", details={"provider": provider.name}, commit=True)
        except Exception:  # pragma: no cover
            db.session.rollback()
        return jsonify({"status": "error"}), 500

    # Remember the token only after successful processing, so a retry of a
    # failed delivery is still accepted.
    try:
        db.session.add(WebhookReplay(token=verified.replay_token[:128]))
        db.session.commit()
    except IntegrityError:
        db.session.rollback()

    body = {
        "status": "ok",
        "stored": len(result.stored),
        "duplicates": len(result.duplicates),
        "rejected": len(result.rejected),
    }
    if not result.stored and not result.duplicates:
        return _reject("No matching active mailbox.", 406, provider.name)
    return jsonify(body), 200

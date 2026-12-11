"""Web Push: phone/desktop notifications for new mail.

Payloads are end-to-end encrypted to the browser (RFC 8291). Delivery problems
must never break message ingestion, so every failure is logged and swallowed.
"""
from __future__ import annotations

import json
import logging
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit

from flask import current_app
from sqlalchemy import delete, select

from ..extensions import db
from ..models import PushSubscription

log = logging.getLogger("mailbox_hub.push")

MAX_SUBSCRIPTIONS = 10
# The server POSTs to these URLs, so only real browser push services are accepted.
ALLOWED_HOSTS = ("fcm.googleapis.com", "updates.push.services.mozilla.com", "web.push.apple.com")
ALLOWED_SUFFIXES = (".push.apple.com", ".notify.windows.com", ".push.services.mozilla.com")


def is_enabled() -> bool:
    cfg = current_app.config
    return bool(cfg["VAPID_PUBLIC_KEY"] and cfg["VAPID_PRIVATE_KEY"])


def is_allowed_endpoint(url: str) -> bool:
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return False
    host = (parts.hostname or "").lower()
    return (parts.scheme == "https" and port in (None, 443) and not parts.username
            and (host in ALLOWED_HOSTS or host.endswith(ALLOWED_SUFFIXES)))


def _send_one(sub: tuple, data: str, private_key: str, subject: str):
    """Return (subscription id, ok, gone). Runs in a thread: no DB access here."""
    from pywebpush import WebPushException, webpush

    sub_id, endpoint, p256dh, auth = sub
    try:
        webpush(
            subscription_info={"endpoint": endpoint, "keys": {"p256dh": p256dh, "auth": auth}},
            data=data,
            vapid_private_key=private_key,
            vapid_claims={"sub": subject},
            ttl=600,
            headers={"Urgency": "high"},
            timeout=6,
        )
        return sub_id, True, False
    except WebPushException as exc:
        status = exc.response.status_code if exc.response is not None else None
        log.warning("Push rejected with status %s", status)
        return sub_id, False, status in (404, 410)
    except Exception as exc:
        log.warning("Push failed: %s", exc.__class__.__name__)
        return sub_id, False, False


def send_to_user(user_id, payload: dict) -> int:
    """Send to all of the user's devices; return how many accepted it."""
    if not is_enabled():
        return 0
    try:
        subs = [tuple(r) for r in db.session.execute(
            select(PushSubscription.id, PushSubscription.endpoint, PushSubscription.p256dh,
                   PushSubscription.auth).where(PushSubscription.user_id == user_id))]
        if not subs:
            return 0
        data = json.dumps(payload, ensure_ascii=False)
        key = current_app.config["VAPID_PRIVATE_KEY"]
        subject = current_app.config["VAPID_SUBJECT"]
        with ThreadPoolExecutor(max_workers=min(5, len(subs))) as pool:
            results = list(pool.map(lambda s: _send_one(s, data, key, subject), subs))
        gone = [r[0] for r in results if r[2]]
        if gone:
            db.session.execute(delete(PushSubscription).where(PushSubscription.id.in_(gone)))
            db.session.commit()
        return sum(1 for r in results if r[1])
    except Exception:
        db.session.rollback()
        log.exception("Push delivery failed")
        return 0


def notify_new_message(user_id, message: dict) -> int:
    sender = message["sender_name"] or message["sender"] or "Unknown sender"
    if message["otp"]:
        title, body = f"Code: {message['otp']}", f"{sender} → {message['recipient']}"
    else:
        title, body = sender, message["subject"]
    return send_to_user(user_id, {
        "title": title[:120], "body": body[:240],
        "url": f"/inbox/{message['id']}", "tag": message["id"],
    })

"""Background maintenance: message expiry, mailbox expiry, security table cleanup.

Message retention and mailbox expiry are separate policies: purging messages
never deletes a mailbox, and an expired mailbox is only marked ``expired``.
"""
from __future__ import annotations

import logging
from collections import Counter
from datetime import timedelta

from celery import shared_task
from flask import current_app
from sqlalchemy import delete, select, update

from ..extensions import db
from ..models import Attachment, Mailbox, Message, OTPCode, RevokedToken, WebhookReplay
from ..services import realtime, stats_service
from ..utils.time import utcnow

log = logging.getLogger("mailbox_hub.tasks")
BATCH = 500


def purge_expired_messages_impl() -> int:
    """Delete expired messages with their OTP codes and attachment metadata."""
    now = utcnow()
    total = 0
    while True:
        rows = db.session.execute(
            select(Message.id, Mailbox.user_id)
            .join(Mailbox, Message.mailbox_id == Mailbox.id)
            .where(Message.expires_at <= now)
            .limit(BATCH)
        ).all()
        if not rows:
            break
        ids = [r[0] for r in rows]
        per_user = Counter(r[1] for r in rows)
        expired_by_user: dict = {}
        for mid, uid in rows:
            expired_by_user.setdefault(uid, []).append(str(mid))

        # Explicit child deletes: correct even where FK cascades are disabled.
        db.session.execute(delete(OTPCode).where(OTPCode.message_id.in_(ids)))
        db.session.execute(delete(Attachment).where(Attachment.message_id.in_(ids)))
        db.session.execute(delete(Message).where(Message.id.in_(ids)))
        for uid, count in per_user.items():
            stats_service.bump(uid, expired=count)
        db.session.commit()
        db.session.expire_all()

        for uid, message_ids in expired_by_user.items():
            realtime.emit_to_user(uid, "messages:expired", {"ids": message_ids})
        total += len(ids)
        if len(ids) < BATCH:
            break
    if total:
        log.info("Purged %d expired messages", total)
    return total


def expire_mailboxes_impl() -> int:
    result = db.session.execute(
        update(Mailbox)
        .where(Mailbox.status == "active", Mailbox.expires_at.is_not(None),
               Mailbox.expires_at <= utcnow())
        .values(status="expired")
        .execution_options(synchronize_session=False)
    )
    db.session.commit()
    return result.rowcount or 0


def cleanup_security_tables_impl() -> None:
    now = utcnow()
    db.session.execute(delete(RevokedToken).where(RevokedToken.expires_at <= now))
    tolerance = current_app.config["WEBHOOK_TIMESTAMP_TOLERANCE"]
    db.session.execute(delete(WebhookReplay).where(
        WebhookReplay.seen_at <= now - timedelta(seconds=tolerance * 4)))
    db.session.commit()


@shared_task(name="mailbox_hub.purge_expired_messages")
def purge_expired_messages() -> int:
    return purge_expired_messages_impl()


@shared_task(name="mailbox_hub.expire_mailboxes")
def expire_mailboxes() -> int:
    return expire_mailboxes_impl()


@shared_task(name="mailbox_hub.cleanup_security_tables")
def cleanup_security_tables() -> None:
    cleanup_security_tables_impl()

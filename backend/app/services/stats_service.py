"""Hourly usage counters and dashboard statistics."""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from ..extensions import db
from ..models import Mailbox, Message, OTPCode, UsageStat
from ..utils.time import ensure_utc, iso, utcnow


def _bucket(now=None):
    now = now or utcnow()
    return now.replace(minute=0, second=0, microsecond=0)


def bump(user_id, received: int = 0, otp: int = 0, expired: int = 0) -> None:
    bucket = _bucket()
    for _ in range(2):
        row = db.session.scalar(
            select(UsageStat).where(UsageStat.user_id == user_id, UsageStat.bucket == bucket)
        )
        if row is None:
            try:
                with db.session.begin_nested():
                    row = UsageStat(user_id=user_id, bucket=bucket, received=0, otp_detected=0,
                                    expired=0)
                    db.session.add(row)
            except IntegrityError:
                continue  # created concurrently; re-read
        row.received += received
        row.otp_detected += otp
        row.expired += expired
        return


def dashboard_stats(user_id) -> dict:
    now = utcnow()
    totals = db.session.execute(
        select(
            func.coalesce(func.sum(UsageStat.received), 0),
            func.coalesce(func.sum(UsageStat.otp_detected), 0),
            func.coalesce(func.sum(UsageStat.expired), 0),
        ).where(UsageStat.user_id == user_id)
    ).one()
    total_mailboxes = db.session.scalar(
        select(func.count(Mailbox.id)).where(Mailbox.user_id == user_id)) or 0
    active_mailboxes = db.session.scalar(
        select(func.count(Mailbox.id)).where(Mailbox.user_id == user_id,
                                             Mailbox.status == "active")) or 0
    live_messages = db.session.scalar(
        select(func.count(Message.id)).join(Mailbox).where(
            Mailbox.user_id == user_id, Message.expires_at > now)) or 0
    unread = db.session.scalar(
        select(func.count(Message.id)).join(Mailbox).where(
            Mailbox.user_id == user_id, Message.expires_at > now,
            Message.is_read.is_(False))) or 0
    live_otp = db.session.scalar(
        select(func.count(OTPCode.id)).join(Message).join(Mailbox).where(
            Mailbox.user_id == user_id, Message.expires_at > now)) or 0

    # 24 hourly buckets for the usage chart.
    start = _bucket(now) - timedelta(hours=23)
    rows = db.session.scalars(
        select(UsageStat).where(UsageStat.user_id == user_id, UsageStat.bucket >= start)
    ).all()
    by_bucket = {ensure_utc(r.bucket): r for r in rows}
    chart = []
    for i in range(24):
        b = start + timedelta(hours=i)
        r = by_bucket.get(b)
        chart.append({
            "bucket": iso(b),
            "received": r.received if r else 0,
            "otp": r.otp_detected if r else 0,
            "expired": r.expired if r else 0,
        })

    return {
        "total_mailboxes": total_mailboxes,
        "active_mailboxes": active_mailboxes,
        "received_messages": int(totals[0]),
        "detected_otp": int(totals[1]),
        "expired_messages": int(totals[2]),
        "live_messages": live_messages,
        "unread_messages": unread,
        "live_otp": live_otp,
        "usage_chart": chart,
    }

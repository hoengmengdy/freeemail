"""SQLAlchemy models. UUID primary keys, UTC timestamps, explicit indexes."""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from ..extensions import db
from ..utils.time import iso, utcnow

UUID_PK = lambda: mapped_column(Uuid, primary_key=True, default=uuid.uuid4)  # noqa: E731


def _ts(nullable: bool = False, **kw):
    return mapped_column(DateTime(timezone=True), nullable=nullable, **kw)


class User(db.Model):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = UUID_PK()
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = _ts(default=utcnow)
    password_changed_at: Mapped[datetime | None] = _ts(nullable=True)
    last_login_at: Mapped[datetime | None] = _ts(nullable=True)

    domains = relationship("Domain", back_populates="user", cascade="all, delete-orphan")
    mailboxes = relationship("Mailbox", back_populates="user", cascade="all, delete-orphan")

    def to_dict(self) -> dict:
        return {
            "id": str(self.id),
            "email": self.email,
            "created_at": iso(self.created_at),
            "last_login_at": iso(self.last_login_at),
        }


class Domain(db.Model):
    __tablename__ = "domains"
    __table_args__ = (
        CheckConstraint("status IN ('pending','verified','failed','disabled')", name="status"),
    )

    id: Mapped[uuid.UUID] = UUID_PK()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    domain_name: Mapped[str] = mapped_column(String(253), unique=True, nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="mailgun")
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    # Public value the owner publishes in a TXT record to prove control of the domain.
    verification_token: Mapped[str] = mapped_column(String(64), nullable=False)
    last_check_details: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    verified_at: Mapped[datetime | None] = _ts(nullable=True)
    created_at: Mapped[datetime] = _ts(default=utcnow)

    user = relationship("User", back_populates="domains")
    mailboxes = relationship("Mailbox", back_populates="domain", cascade="all, delete-orphan")

    @property
    def txt_record(self) -> str:
        return f"mailbox-hub-verify={self.verification_token}"

    def to_dict(self, mailbox_count: int | None = None) -> dict:
        data = {
            "id": str(self.id),
            "domain_name": self.domain_name,
            "provider": self.provider,
            "status": self.status,
            "verification_txt_record": self.txt_record,
            "last_check": self.last_check_details,
            "verified_at": iso(self.verified_at),
            "created_at": iso(self.created_at),
        }
        if mailbox_count is not None:
            data["mailbox_count"] = mailbox_count
        return data


class Mailbox(db.Model):
    __tablename__ = "mailboxes"
    __table_args__ = (
        CheckConstraint("status IN ('active','disabled','expired')", name="status"),
        Index("ix_mailboxes_user_status_created", "user_id", "status", "created_at"),
    )

    id: Mapped[uuid.UUID] = UUID_PK()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    domain_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("domains.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Stored lower-case; unique across the whole platform.
    email_address: Mapped[str] = mapped_column(String(320), unique=True, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    label: Mapped[str | None] = mapped_column(String(120), nullable=True)
    # Lifetime counter; survives message expiry.
    received_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_received_at: Mapped[datetime | None] = _ts(nullable=True)
    created_at: Mapped[datetime] = _ts(default=utcnow)
    # Mailbox expiry is independent of message retention. NULL = never expires.
    expires_at: Mapped[datetime | None] = _ts(nullable=True, index=True)

    user = relationship("User", back_populates="mailboxes")
    domain = relationship("Domain", back_populates="mailboxes")
    messages = relationship(
        "Message", back_populates="mailbox", cascade="all, delete-orphan", passive_deletes=True
    )

    def to_dict(self, active_messages: int | None = None) -> dict:
        data = {
            "id": str(self.id),
            "email_address": self.email_address,
            "domain_id": str(self.domain_id),
            "status": self.status,
            "label": self.label,
            "received_count": self.received_count,
            "last_received_at": iso(self.last_received_at),
            "created_at": iso(self.created_at),
            "expires_at": iso(self.expires_at),
        }
        if active_messages is not None:
            data["message_count"] = active_messages
        return data


class Message(db.Model):
    __tablename__ = "messages"
    __table_args__ = (
        # Idempotency: a provider retry of the same message is stored once.
        UniqueConstraint("mailbox_id", "provider_message_id", name="uq_messages_mailbox_provider_id"),
        Index("ix_messages_mailbox_received", "mailbox_id", "received_at"),
    )

    id: Mapped[uuid.UUID] = UUID_PK()
    mailbox_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("mailboxes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider_message_id: Mapped[str] = mapped_column(String(512), nullable=False)
    sender: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    sender_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    recipient: Mapped[str] = mapped_column(String(320), nullable=False)
    subject: Mapped[str] = mapped_column(String(998), nullable=False, default="")
    body_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    sanitized_body_html: Mapped[str | None] = mapped_column(Text, nullable=True)
    blocked_remote_images: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    received_at: Mapped[datetime] = _ts(default=utcnow, index=True)
    expires_at: Mapped[datetime] = _ts(index=True)
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    mailbox = relationship("Mailbox", back_populates="messages")
    otp_codes = relationship(
        "OTPCode", back_populates="message", cascade="all, delete-orphan", passive_deletes=True
    )
    attachments = relationship(
        "Attachment", back_populates="message", cascade="all, delete-orphan", passive_deletes=True
    )

    def preview(self, length: int = 140) -> str:
        text = " ".join((self.body_text or "").split())
        return text[:length]

    def to_summary(self) -> dict:
        return {
            "id": str(self.id),
            "mailbox_id": str(self.mailbox_id),
            "sender": self.sender,
            "sender_name": self.sender_name,
            "recipient": self.recipient,
            "subject": self.subject,
            "preview": self.preview(),
            "received_at": iso(self.received_at),
            "expires_at": iso(self.expires_at),
            "is_read": self.is_read,
            "has_html": bool(self.sanitized_body_html),
            "attachment_count": len(self.attachments),
            "otp": self.otp_codes[0].code if self.otp_codes else None,
        }

    def to_detail(self) -> dict:
        data = self.to_summary()
        data.update(
            {
                "body_text": self.body_text,
                "sanitized_body_html": self.sanitized_body_html,
                "blocked_remote_images": self.blocked_remote_images,
                "attachments": [a.to_dict() for a in self.attachments],
                "otp_codes": [o.to_dict(include_message=False) for o in self.otp_codes],
            }
        )
        return data


class Attachment(db.Model):
    """Attachment *metadata* only. File contents are never stored."""

    __tablename__ = "attachments"

    id: Mapped[uuid.UUID] = UUID_PK()
    message_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), nullable=False, index=True
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(255), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_unsafe: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    message = relationship("Message", back_populates="attachments")

    def to_dict(self) -> dict:
        return {
            "id": str(self.id),
            "filename": self.filename,
            "content_type": self.content_type,
            "size_bytes": self.size_bytes,
            "is_unsafe": self.is_unsafe,
        }


class OTPCode(db.Model):
    __tablename__ = "otp_codes"

    id: Mapped[uuid.UUID] = UUID_PK()
    message_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), nullable=False, index=True
    )
    code: Mapped[str] = mapped_column(String(16), nullable=False)
    confidence: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    detected_at: Mapped[datetime] = _ts(default=utcnow, index=True)

    message = relationship("Message", back_populates="otp_codes")

    def to_dict(self, include_message: bool = True) -> dict:
        data = {
            "id": str(self.id),
            "message_id": str(self.message_id),
            "code": self.code,
            "confidence": self.confidence,
            "detected_at": iso(self.detected_at),
        }
        if include_message and self.message is not None:
            data.update(
                {
                    "sender": self.message.sender,
                    "sender_name": self.message.sender_name,
                    "subject": self.message.subject,
                    "recipient": self.message.recipient,
                    "mailbox_id": str(self.message.mailbox_id),
                    "expires_at": iso(self.message.expires_at),
                }
            )
        return data


class AuditLog(db.Model):
    __tablename__ = "audit_logs"

    id: Mapped[uuid.UUID] = UUID_PK()
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    action: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    details: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = _ts(default=utcnow, index=True)

    def to_dict(self) -> dict:
        return {
            "id": str(self.id),
            "action": self.action,
            "details": self.details or {},
            "created_at": iso(self.created_at),
        }


class Setting(db.Model):
    """Owner-editable runtime settings (non-secret). Secrets stay in env vars."""

    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[dict | list | str | int | None] = mapped_column(JSON, nullable=True)
    updated_at: Mapped[datetime] = _ts(default=utcnow, onupdate=utcnow)


class UsageStat(db.Model):
    """Hourly counters so dashboard history survives the 10-minute message purge."""

    __tablename__ = "usage_stats"
    __table_args__ = (UniqueConstraint("user_id", "bucket", name="uq_usage_stats_user_bucket"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    bucket: Mapped[datetime] = _ts(index=True)
    received: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    otp_detected: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    expired: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class RevokedToken(db.Model):
    """JWT blocklist so logout invalidates the token server-side."""

    __tablename__ = "revoked_tokens"

    jti: Mapped[str] = mapped_column(String(64), primary_key=True)
    expires_at: Mapped[datetime] = _ts(index=True)


class WebhookReplay(db.Model):
    """Signature tokens already seen, preventing replay of captured webhooks."""

    __tablename__ = "webhook_replays"

    token: Mapped[str] = mapped_column(String(128), primary_key=True)
    seen_at: Mapped[datetime] = _ts(default=utcnow, index=True)


class PushSubscription(db.Model):
    """A browser/phone that receives Web Push notifications."""

    __tablename__ = "push_subscriptions"

    id: Mapped[uuid.UUID] = UUID_PK()
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    endpoint: Mapped[str] = mapped_column(String(1024), unique=True, nullable=False)
    p256dh: Mapped[str] = mapped_column(String(255), nullable=False)
    auth: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = _ts(default=utcnow)


__all__ = [
    "PushSubscription",
    "User",
    "Domain",
    "Mailbox",
    "Message",
    "Attachment",
    "OTPCode",
    "AuditLog",
    "Setting",
    "UsageStat",
    "RevokedToken",
    "WebhookReplay",
]

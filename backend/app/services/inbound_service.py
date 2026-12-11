"""Provider-agnostic processing of a verified inbound email.

Providers (``app/webhooks``) authenticate the request and convert it into a
:class:`ParsedEmail`. This module validates recipients, stores the message
idempotently, runs OTP detection and pushes a realtime event.
"""
from __future__ import annotations

import hashlib
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from email import policy
from email.parser import BytesParser
from email.utils import getaddresses, parseaddr, parsedate_to_datetime

from flask import current_app
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from ..extensions import db
from ..models import Attachment, Domain, Mailbox, Message, OTPCode
from ..utils.time import ensure_utc, utcnow
from . import push_service, realtime, settings_service, stats_service
from .mailbox_service import domain_is_usable
from .otp_detector import detect_otp
from .sanitizer import html_to_text, sanitize_html

log = logging.getLogger("mailbox_hub.inbound")

UNSAFE_EXTENSIONS = {
    ".exe", ".scr", ".bat", ".cmd", ".com", ".pif", ".js", ".jse", ".vbs", ".vbe", ".wsf",
    ".wsh", ".ps1", ".psm1", ".msi", ".msp", ".dll", ".jar", ".hta", ".cpl", ".lnk", ".reg",
    ".iso", ".img", ".vhd", ".docm", ".xlsm", ".pptm", ".apk", ".sh", ".app", ".html", ".htm",
    ".svg",
}


class MalformedEmail(ValueError):
    pass


@dataclass
class AttachmentMeta:
    filename: str
    content_type: str
    size_bytes: int


@dataclass
class ParsedEmail:
    recipients: list[str]
    sender: str
    sender_name: str | None = None
    subject: str = ""
    body_text: str = ""
    body_html: str | None = None
    provider_message_id: str | None = None
    attachments: list[AttachmentMeta] = field(default_factory=list)
    date: datetime | None = None


@dataclass
class ProcessResult:
    stored: list[str] = field(default_factory=list)
    duplicates: list[str] = field(default_factory=list)
    rejected: list[str] = field(default_factory=list)


def normalize_address(value: str) -> str | None:
    _, addr = parseaddr(value or "")
    addr = addr.strip().lower()
    if addr.count("@") != 1 or len(addr) > 320:
        return None
    local, domain = addr.split("@")
    if not local or not domain:
        return None
    # Strip sub-addressing (user+tag@domain) so it routes to the base mailbox.
    local = local.split("+", 1)[0]
    return f"{local}@{domain}"


def parse_recipients(*values: str) -> list[str]:
    out: list[str] = []
    for _, addr in getaddresses([v for v in values if v]):
        norm = normalize_address(addr)
        if norm and norm not in out:
            out.append(norm)
    return out


def _decode(part) -> str:
    try:
        return part.get_content()
    except Exception:
        payload = part.get_payload(decode=True) or b""
        return payload.decode(part.get_content_charset() or "utf-8", "replace")


def parse_mime(raw: bytes, envelope_recipients: list[str] | None = None,
               envelope_sender: str | None = None) -> ParsedEmail:
    """Parse a raw RFC 5322 message into a :class:`ParsedEmail`."""
    if not raw or len(raw) > current_app.config["MAX_INBOUND_BYTES"]:
        raise MalformedEmail("Empty or oversized message.")
    try:
        msg = BytesParser(policy=policy.default).parsebytes(raw)
    except Exception as exc:  # pragma: no cover - parser is lenient
        raise MalformedEmail(str(exc)) from exc

    name, from_addr = parseaddr(str(msg.get("From", "")))
    sender = (envelope_sender or from_addr or "").strip().lower()
    recipients = envelope_recipients or parse_recipients(
        str(msg.get("To", "")), str(msg.get("Cc", "")), str(msg.get("Delivered-To", ""))
    )
    if not recipients:
        raise MalformedEmail("No recipient.")

    text_part = msg.get_body(preferencelist=("plain",))
    html_part = msg.get_body(preferencelist=("html",))
    attachments = []
    for part in msg.iter_attachments():
        payload = part.get_payload(decode=True) or b""
        attachments.append(AttachmentMeta(
            filename=(part.get_filename() or "attachment")[:255],
            content_type=part.get_content_type()[:255],
            size_bytes=len(payload),
        ))

    date = None
    if msg.get("Date"):
        try:
            date = parsedate_to_datetime(str(msg["Date"]))
        except (TypeError, ValueError):
            date = None

    return ParsedEmail(
        recipients=recipients,
        sender=sender,
        sender_name=name or None,
        subject=str(msg.get("Subject", ""))[:998],
        body_text=_decode(text_part) if text_part else "",
        body_html=_decode(html_part) if html_part else None,
        provider_message_id=(str(msg.get("Message-ID", "")).strip() or None),
        attachments=attachments,
        date=date,
    )


def _fallback_message_id(email: ParsedEmail) -> str:
    digest = hashlib.sha256(
        "\x1f".join([
            email.sender, email.subject, email.body_text[:5000],
            email.date.isoformat() if email.date else "",
        ]).encode("utf-8", "replace")
    ).hexdigest()
    return f"<sha256-{digest}@mailbox-hub>"


def _find_mailbox(address: str) -> Mailbox | None:
    mailbox = db.session.scalar(
        select(Mailbox).join(Domain).where(Mailbox.email_address == address)
    )
    if mailbox is None or mailbox.status != "active":
        return None
    if mailbox.expires_at is not None:
        if ensure_utc(mailbox.expires_at) <= utcnow():
            return None
    if not domain_is_usable(mailbox.domain):
        return None
    return mailbox


def process_inbound(email: ParsedEmail) -> ProcessResult:
    result = ProcessResult()
    if not email.recipients:
        raise MalformedEmail("No recipient.")

    cfg = settings_service.get_settings()
    retention = timedelta(minutes=int(cfg["message_retention_minutes"]))
    provider_id = (email.provider_message_id or _fallback_message_id(email))[:512]
    sanitized = sanitize_html(email.body_html, block_remote_images=cfg["block_remote_images"])
    body_text = (email.body_text or "").strip() or html_to_text(email.body_html)
    body_text = body_text[:500_000]

    otp = None
    if cfg["otp_enabled"]:
        otp = detect_otp(
            email.subject, body_text, email.sender,
            keywords=cfg["otp_keywords"],
            min_length=int(cfg["otp_min_length"]),
            max_length=int(cfg["otp_max_length"]),
            trusted_senders=cfg["otp_trusted_senders"],
            ignored_senders=cfg["otp_ignored_senders"],
        )

    for address in email.recipients[:50]:
        mailbox = _find_mailbox(address)
        if mailbox is None:
            result.rejected.append(address)
            log.warning("Rejected inbound mail for unknown/inactive recipient %s", address)
            continue

        duplicate = db.session.scalar(select(Message.id).where(
            Message.mailbox_id == mailbox.id, Message.provider_message_id == provider_id))
        if duplicate:
            result.duplicates.append(address)
            continue

        now = utcnow()
        message = Message(
            mailbox_id=mailbox.id,
            provider_message_id=provider_id,
            sender=(email.sender or "")[:512],
            sender_name=email.sender_name[:255] if email.sender_name else None,
            recipient=address,
            subject=(email.subject or "(no subject)")[:998],
            body_text=body_text,
            sanitized_body_html=sanitized.html,
            blocked_remote_images=sanitized.blocked_remote_images,
            received_at=now,
            expires_at=now + retention,
            is_read=False,
        )
        for meta in email.attachments[:100]:
            ext = os.path.splitext(meta.filename.lower())[1]
            message.attachments.append(Attachment(
                filename=meta.filename[:255] or "attachment",
                content_type=meta.content_type[:255] or "application/octet-stream",
                size_bytes=max(0, int(meta.size_bytes)),
                is_unsafe=ext in UNSAFE_EXTENSIONS,
            ))
        if otp:
            message.otp_codes.append(OTPCode(code=otp.code, confidence=otp.confidence,
                                             detected_at=now))
        mailbox.received_count = (mailbox.received_count or 0) + 1
        mailbox.last_received_at = now

        try:
            with db.session.begin_nested():
                db.session.add(message)
            stats_service.bump(mailbox.user_id, received=1, otp=1 if otp else 0)
            db.session.commit()
        except IntegrityError:
            db.session.rollback()  # concurrent retry stored it first
            result.duplicates.append(address)
            continue

        result.stored.append(address)
        summary = message.to_summary()
        push_service.notify_new_message(mailbox.user_id, summary)
        realtime.emit_to_user(mailbox.user_id, "message:new", {
            "message": summary,
            "otp": message.otp_codes[0].to_dict() if message.otp_codes else None,
        })
    return result

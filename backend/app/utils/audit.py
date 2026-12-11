"""Audit logging helper."""
import logging

from flask import has_request_context, request

from ..extensions import db
from ..models import AuditLog

log = logging.getLogger("mailbox_hub.audit")

# Keys that must never land in the audit log.
_REDACT = {"password", "token", "signature", "secret", "api_key", "authorization"}


def _clean(details: dict | None) -> dict | None:
    if not details:
        return details
    return {k: ("[redacted]" if k.lower() in _REDACT else v) for k, v in details.items()}


def audit(action: str, user_id=None, details: dict | None = None, commit: bool = False) -> None:
    ip = None
    if has_request_context():
        ip = request.headers.get("X-Real-IP") or request.remote_addr
    entry = AuditLog(user_id=user_id, action=action, details=_clean(details), ip_address=ip)
    db.session.add(entry)
    log.info("audit action=%s user=%s details=%s", action, user_id, _clean(details))
    if commit:
        db.session.commit()

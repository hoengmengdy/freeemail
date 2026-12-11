"""Mailbox generation and management."""
from __future__ import annotations

import csv
import io
from typing import Literal

from flask import Blueprint, Response, jsonify, request
from flask_jwt_extended import jwt_required
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select

from ..extensions import db, limiter
from ..models import Domain, Mailbox, Message
from ..services.mailbox_service import create_mailboxes
from ..utils.audit import audit
from ..utils.auth import current_user_id, parse_uuid
from ..utils.errors import APIError
from ..utils.pagination import paginate
from ..utils.time import iso, utcnow

bp = Blueprint("mailboxes", __name__, url_prefix="/api/mailboxes")


class MailboxIn(BaseModel):
    domain_id: str
    username: str | None = Field(default=None, max_length=64)
    style: Literal["readable", "random"] = "readable"
    ttl_hours: int | None = Field(default=None, ge=1, le=24 * 365)
    label: str | None = Field(default=None, max_length=120)


class BulkIn(BaseModel):
    domain_id: str
    count: int = Field(ge=1, le=1000)
    style: Literal["readable", "random"] = "readable"
    ttl_hours: int | None = Field(default=None, ge=1, le=24 * 365)
    label: str | None = Field(default=None, max_length=120)


class BulkDeleteIn(BaseModel):
    ids: list[str] = Field(min_length=1, max_length=1000)


class MailboxPatch(BaseModel):
    status: Literal["active", "disabled"] | None = None
    label: str | None = Field(default=None, max_length=120)


def _owned_domain(domain_id: str) -> Domain:
    domain = db.session.get(Domain, parse_uuid(domain_id))
    if domain is None or domain.user_id != current_user_id():
        raise APIError("Domain not found.", 404, "not_found")
    return domain


def _owned_mailbox(mailbox_id: str) -> Mailbox:
    mailbox = db.session.get(Mailbox, parse_uuid(mailbox_id))
    if mailbox is None or mailbox.user_id != current_user_id():
        raise APIError("Mailbox not found.", 404, "not_found")
    return mailbox


def _live_counts(ids) -> dict:
    if not ids:
        return {}
    rows = db.session.execute(
        select(Message.mailbox_id, func.count(Message.id))
        .where(Message.mailbox_id.in_(ids), Message.expires_at > utcnow())
        .group_by(Message.mailbox_id)
    ).all()
    return {m: c for m, c in rows}


def _filtered_query():
    uid = current_user_id()
    stmt = select(Mailbox).where(Mailbox.user_id == uid)
    q = (request.args.get("q") or "").strip().lower()
    if q:
        stmt = stmt.where(or_(Mailbox.email_address.contains(q, autoescape=True),
                              func.lower(Mailbox.label).contains(q, autoescape=True)))
    status = request.args.get("status")
    if status in {"active", "disabled", "expired"}:
        stmt = stmt.where(Mailbox.status == status)
    if request.args.get("domain_id"):
        stmt = stmt.where(Mailbox.domain_id == parse_uuid(request.args["domain_id"]))
    if request.args.get("has_messages") == "true":
        stmt = stmt.where(Mailbox.received_count > 0)
    sort = request.args.get("sort", "newest")
    order = {
        "newest": Mailbox.created_at.desc(),
        "oldest": Mailbox.created_at.asc(),
        "address": Mailbox.email_address.asc(),
        "activity": Mailbox.last_received_at.desc().nulls_last(),
        "received": Mailbox.received_count.desc(),
    }.get(sort, Mailbox.created_at.desc())
    return stmt.order_by(order, Mailbox.id)


@bp.get("")
@jwt_required()
def list_mailboxes():
    result = paginate(_filtered_query(), lambda m: m, default_per_page=25)
    counts = _live_counts([m.id for m in result["items"]])
    result["items"] = [m.to_dict(counts.get(m.id, 0)) for m in result["items"]]
    return jsonify(result)


@bp.post("")
@jwt_required()
@limiter.limit("120 per minute")
def create_mailbox():
    data = MailboxIn.model_validate(request.get_json(silent=True) or {})
    uid = current_user_id()
    [mailbox] = create_mailboxes(uid, _owned_domain(data.domain_id), 1, username=data.username,
                                 style=data.style, ttl_hours=data.ttl_hours, label=data.label)
    audit("mailbox.created", user_id=uid, details={"address": mailbox.email_address})
    db.session.commit()
    return jsonify({"mailbox": mailbox.to_dict(0)}), 201


@bp.post("/bulk")
@jwt_required()
@limiter.limit("20 per minute")
def bulk_create():
    data = BulkIn.model_validate(request.get_json(silent=True) or {})
    uid = current_user_id()
    domain = _owned_domain(data.domain_id)
    mailboxes = create_mailboxes(uid, domain, data.count, style=data.style,
                                 ttl_hours=data.ttl_hours, label=data.label)
    audit("mailbox.bulk_created", user_id=uid,
          details={"count": len(mailboxes), "domain": domain.domain_name})
    db.session.commit()
    return jsonify({"created": len(mailboxes), "items": [m.to_dict(0) for m in mailboxes]}), 201


@bp.post("/bulk-delete")
@jwt_required()
def bulk_delete():
    data = BulkDeleteIn.model_validate(request.get_json(silent=True) or {})
    uid = current_user_id()
    ids = list({parse_uuid(i) for i in data.ids})
    owned = db.session.scalars(
        select(Mailbox.id).where(Mailbox.user_id == uid, Mailbox.id.in_(ids))).all()
    if owned:
        # ORM cascade, so messages/OTP/attachments go too (works without DB-level FKs).
        for mailbox in db.session.scalars(select(Mailbox).where(Mailbox.id.in_(owned))):
            db.session.delete(mailbox)
    audit("mailbox.bulk_deleted", user_id=uid, details={"count": len(owned)})
    db.session.commit()
    return jsonify({"deleted": len(owned)})


@bp.get("/export")
@jwt_required()
def export_csv():
    stmt = _filtered_query()
    rows = db.session.scalars(stmt).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["email_address", "status", "label", "received_count", "created_at",
                     "expires_at", "last_received_at"])
    for m in rows:
        label = m.label or ""
        if label[:1] in ("=", "+", "-", "@"):  # CSV formula injection guard
            label = "'" + label
        writer.writerow([m.email_address, m.status, label, m.received_count,
                         iso(m.created_at), iso(m.expires_at) or "", iso(m.last_received_at) or ""])
    audit("mailbox.exported", user_id=current_user_id(), details={"count": len(rows)},
          commit=True)
    return Response(
        buf.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=mailboxes.csv"},
    )


@bp.get("/<mailbox_id>")
@jwt_required()
def get_mailbox(mailbox_id):
    mailbox = _owned_mailbox(mailbox_id)
    return jsonify({"mailbox": mailbox.to_dict(_live_counts([mailbox.id]).get(mailbox.id, 0))})


@bp.patch("/<mailbox_id>")
@jwt_required()
def update_mailbox(mailbox_id):
    data = MailboxPatch.model_validate(request.get_json(silent=True) or {})
    mailbox = _owned_mailbox(mailbox_id)
    if data.status:
        mailbox.status = data.status
    if data.label is not None:
        mailbox.label = data.label.strip() or None
    audit("mailbox.updated", user_id=mailbox.user_id,
          details={"address": mailbox.email_address, "status": mailbox.status})
    db.session.commit()
    return jsonify({"mailbox": mailbox.to_dict()})


@bp.delete("/<mailbox_id>")
@jwt_required()
def delete_mailbox(mailbox_id):
    mailbox = _owned_mailbox(mailbox_id)
    audit("mailbox.deleted", user_id=mailbox.user_id, details={"address": mailbox.email_address})
    db.session.delete(mailbox)
    db.session.commit()
    return jsonify({"ok": True})


@bp.delete("/<mailbox_id>/messages")
@jwt_required()
def clear_messages(mailbox_id):
    mailbox = _owned_mailbox(mailbox_id)
    msgs = db.session.scalars(select(Message).where(Message.mailbox_id == mailbox.id)).all()
    for m in msgs:
        db.session.delete(m)
    db.session.commit()
    return jsonify({"deleted": len(msgs)})


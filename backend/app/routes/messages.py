"""Unified inbox. Expired messages are never returned, even before the purge runs."""
from __future__ import annotations

from flask import Blueprint, jsonify, request
from flask_jwt_extended import jwt_required
from pydantic import BaseModel
from sqlalchemy import or_, select, update
from sqlalchemy.orm import selectinload

from ..extensions import db
from ..models import Mailbox, Message, OTPCode
from ..utils.auth import current_user_id, parse_uuid
from ..utils.errors import APIError
from ..utils.pagination import paginate
from ..utils.time import utcnow

bp = Blueprint("messages", __name__, url_prefix="/api/messages")


class ReadIn(BaseModel):
    is_read: bool = True


def _base_query():
    return (
        select(Message)
        .join(Mailbox, Message.mailbox_id == Mailbox.id)
        .where(Mailbox.user_id == current_user_id(), Message.expires_at > utcnow())
    )


def _owned_message(message_id: str) -> Message:
    message = db.session.scalar(
        _base_query().where(Message.id == parse_uuid(message_id))
        .options(selectinload(Message.attachments), selectinload(Message.otp_codes))
    )
    if message is None:
        raise APIError("Message not found or expired.", 404, "not_found")
    return message


@bp.get("")
@jwt_required()
def list_messages():
    stmt = _base_query().options(selectinload(Message.attachments),
                                 selectinload(Message.otp_codes))
    q = (request.args.get("q") or "").strip()
    if q:
        stmt = stmt.where(or_(
            Message.subject.icontains(q, autoescape=True),
            Message.sender.icontains(q, autoescape=True),
            Message.sender_name.icontains(q, autoescape=True),
            Message.recipient.icontains(q, autoescape=True),
        ))
    if request.args.get("mailbox_id"):
        stmt = stmt.where(Message.mailbox_id == parse_uuid(request.args["mailbox_id"]))
    status = request.args.get("status")
    if status == "unread":
        stmt = stmt.where(Message.is_read.is_(False))
    elif status == "read":
        stmt = stmt.where(Message.is_read.is_(True))
    if request.args.get("has_otp") == "true":
        stmt = stmt.where(Message.otp_codes.any())
    order = Message.received_at.asc() if request.args.get("sort") == "oldest" \
        else Message.received_at.desc()
    return jsonify(paginate(stmt.order_by(order, Message.id), lambda m: m.to_summary(),
                            default_per_page=30))


@bp.post("/mark-all-read")
@jwt_required()
def mark_all_read():
    ids = select(Message.id).join(Mailbox).where(
        Mailbox.user_id == current_user_id(), Message.is_read.is_(False))
    result = db.session.execute(
        update(Message).where(Message.id.in_(ids)).values(is_read=True)
        .execution_options(synchronize_session=False))
    db.session.commit()
    return jsonify({"updated": result.rowcount})


@bp.get("/<message_id>")
@jwt_required()
def get_message(message_id):
    return jsonify({"message": _owned_message(message_id).to_detail()})


@bp.patch("/<message_id>/read")
@jwt_required()
def set_read(message_id):
    data = ReadIn.model_validate(request.get_json(silent=True) or {})
    message = _owned_message(message_id)
    message.is_read = data.is_read
    db.session.commit()
    return jsonify({"message": message.to_summary()})


@bp.delete("/<message_id>")
@jwt_required()
def delete_message(message_id):
    message = _owned_message(message_id)
    db.session.delete(message)
    db.session.commit()
    return jsonify({"ok": True})


# --- OTP Center ---------------------------------------------------------------------
otp_bp = Blueprint("otp", __name__, url_prefix="/api/otp")


def _otp_query():
    return (
        select(OTPCode)
        .join(Message, OTPCode.message_id == Message.id)
        .join(Mailbox, Message.mailbox_id == Mailbox.id)
        .where(Mailbox.user_id == current_user_id(), Message.expires_at > utcnow())
        .options(selectinload(OTPCode.message))
    )


@otp_bp.get("")
@jwt_required()
def list_otp():
    stmt = _otp_query()
    q = (request.args.get("q") or "").strip()
    if q:
        stmt = stmt.where(or_(Message.subject.icontains(q, autoescape=True),
                              Message.sender.icontains(q, autoescape=True),
                              Message.recipient.icontains(q, autoescape=True),
                              OTPCode.code.contains(q, autoescape=True)))
    return jsonify(paginate(stmt.order_by(OTPCode.detected_at.desc(), OTPCode.id),
                            lambda o: o.to_dict(), default_per_page=30))


@otp_bp.get("/<otp_id>")
@jwt_required()
def get_otp(otp_id):
    otp = db.session.scalar(_otp_query().where(OTPCode.id == parse_uuid(otp_id)))
    if otp is None:
        raise APIError("OTP not found or expired.", 404, "not_found")
    return jsonify({"otp": otp.to_dict()})

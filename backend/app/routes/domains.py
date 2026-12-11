"""Custom domain management and DNS verification."""
from __future__ import annotations

import secrets

from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import jwt_required
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from ..extensions import db, limiter
from ..models import Domain, Mailbox
from ..services import domain_service
from ..utils.audit import audit
from ..utils.auth import current_user_id, parse_uuid
from ..utils.errors import APIError
from ..utils.time import utcnow

bp = Blueprint("domains", __name__, url_prefix="/api/domains")


class DomainIn(BaseModel):
    domain_name: str = Field(min_length=3, max_length=253)
    provider: str = Field(default="", max_length=32)


def _get_owned(domain_id: str) -> Domain:
    domain = db.session.get(Domain, parse_uuid(domain_id))
    if domain is None or domain.user_id != current_user_id():
        raise APIError("Domain not found.", 404, "not_found")
    return domain


def _counts(user_id) -> dict:
    rows = db.session.execute(
        select(Mailbox.domain_id, func.count(Mailbox.id))
        .where(Mailbox.user_id == user_id).group_by(Mailbox.domain_id)
    ).all()
    return {d: c for d, c in rows}


@bp.get("")
@jwt_required()
def list_domains():
    uid = current_user_id()
    counts = _counts(uid)
    domains = db.session.scalars(
        select(Domain).where(Domain.user_id == uid).order_by(Domain.created_at)).all()
    return jsonify({
        "items": [d.to_dict(counts.get(d.id, 0)) for d in domains],
        "allow_unverified": current_app.config["ALLOW_UNVERIFIED_DOMAINS"],
        "expected_mx": domain_service.expected_mx_hosts(),
    })


@bp.post("")
@jwt_required()
def create_domain():
    data = DomainIn.model_validate(request.get_json(silent=True) or {})
    name = domain_service.normalize_domain(data.domain_name)
    if db.session.scalar(select(Domain.id).where(Domain.domain_name == name)):
        raise APIError("Domain already added.", 409, "duplicate_domain")
    provider = (data.provider or current_app.config["INBOUND_PROVIDER"]).lower()
    if provider not in {"mailgun", "cloudflare"}:
        raise APIError("Unsupported provider.", 422, "invalid_provider")
    domain = Domain(
        user_id=current_user_id(),
        domain_name=name,
        provider=provider,
        status="pending",
        verification_token=secrets.token_hex(16),
    )
    db.session.add(domain)
    db.session.flush()
    audit("domain.created", user_id=domain.user_id, details={"domain": name})
    db.session.commit()
    return jsonify({"domain": domain.to_dict(0)}), 201


@bp.get("/<domain_id>")
@jwt_required()
def get_domain(domain_id):
    domain = _get_owned(domain_id)
    return jsonify({"domain": domain.to_dict(_counts(domain.user_id).get(domain.id, 0))})


@bp.post("/<domain_id>/verify")
@jwt_required()
@limiter.limit("20 per minute")
def verify_domain(domain_id):
    domain = _get_owned(domain_id)
    details = domain_service.check_domain(domain.domain_name, domain.verification_token,
                                         domain.provider)
    domain.last_check_details = details
    if details["txt_ok"] and details["mx_ok"]:
        if domain.status != "verified":
            domain.verified_at = utcnow()
        domain.status = "verified"
    elif domain.status != "disabled":
        domain.status = "failed" if domain.status == "verified" or details["txt_found"] else "pending"
    audit("domain.verify", user_id=domain.user_id,
          details={"domain": domain.domain_name, "status": domain.status})
    db.session.commit()
    return jsonify({"domain": domain.to_dict(), "check": details})


@bp.delete("/<domain_id>")
@jwt_required()
def delete_domain(domain_id):
    domain = _get_owned(domain_id)
    count = _counts(domain.user_id).get(domain.id, 0)
    if count and request.args.get("force") != "true":
        raise APIError(
            f"Domain has {count} mailbox(es). Delete them first or pass force=true.",
            409, "domain_in_use")
    audit("domain.deleted", user_id=domain.user_id,
          details={"domain": domain.domain_name, "mailboxes_deleted": count})
    db.session.delete(domain)
    db.session.commit()
    return jsonify({"ok": True})

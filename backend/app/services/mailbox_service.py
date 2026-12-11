"""Mailbox address generation and validation."""
from __future__ import annotations

import re
import secrets
import string
from datetime import timedelta

from flask import current_app
from sqlalchemy import func, select

from ..extensions import db
from ..models import Domain, Mailbox
from ..utils.errors import APIError
from ..utils.time import utcnow

LOCAL_PART_RE = re.compile(r"^[a-z0-9](?:[a-z0-9._-]{0,62}[a-z0-9])?$")
RESERVED = {
    "abuse", "admin", "administrator", "hostmaster", "mailer-daemon", "noc", "postmaster",
    "root", "security", "webmaster", "no-reply", "noreply", "info", "support",
}

_ADJECTIVES = [
    "amber", "bold", "brisk", "calm", "clever", "cosmic", "crisp", "daring", "eager", "fancy",
    "gentle", "golden", "happy", "humble", "jolly", "keen", "lively", "lucky", "mellow", "misty",
    "noble", "quick", "quiet", "rapid", "rustic", "shiny", "silent", "snowy", "solar", "steady",
    "sunny", "swift", "tidy", "urban", "vivid", "wild", "witty", "young", "zesty", "azure",
]
_NOUNS = [
    "badger", "beacon", "breeze", "canyon", "cedar", "comet", "coral", "delta", "ember", "falcon",
    "fjord", "forest", "galaxy", "harbor", "heron", "island", "jaguar", "lagoon", "lantern", "maple",
    "meadow", "nebula", "otter", "panda", "pebble", "pine", "quartz", "raven", "river", "sparrow",
    "summit", "thunder", "tiger", "tulip", "valley", "willow", "wolf", "yak", "zephyr", "orbit",
]
_ALNUM = string.ascii_lowercase + string.digits


def validate_local_part(local: str) -> str:
    local = (local or "").strip().lower()
    if not LOCAL_PART_RE.match(local) or ".." in local:
        raise APIError(
            "Username may contain lowercase letters, digits, '.', '_' and '-', "
            "must start and end with a letter or digit, and be at most 64 characters.",
            422,
            "invalid_username",
        )
    if local in RESERVED:
        raise APIError(f"'{local}' is a reserved address.", 422, "reserved_username")
    return local


def random_local_part(style: str = "readable") -> str:
    if style == "random":
        first = secrets.choice(string.ascii_lowercase)
        return first + "".join(secrets.choice(_ALNUM) for _ in range(11))
    return (
        f"{secrets.choice(_ADJECTIVES)}.{secrets.choice(_NOUNS)}"
        f"{secrets.randbelow(9000) + 1000}"
    )


def domain_is_usable(domain: Domain) -> bool:
    if domain.status == "disabled":
        return False
    return domain.status == "verified" or current_app.config["ALLOW_UNVERIFIED_DOMAINS"]


def _remaining_capacity(user_id) -> int:
    total = db.session.scalar(select(func.count(Mailbox.id)).where(Mailbox.user_id == user_id)) or 0
    return current_app.config["MAX_MAILBOXES"] - total


def create_mailboxes(
    user_id,
    domain: Domain,
    count: int = 1,
    username: str | None = None,
    style: str = "readable",
    ttl_hours: int | None = None,
    label: str | None = None,
) -> list[Mailbox]:
    """Create ``count`` unique mailboxes on an owned, verified domain."""
    if domain.user_id != user_id:
        raise APIError("Domain not found.", 404, "not_found")
    if not domain_is_usable(domain):
        raise APIError(
            "Domain is not verified. Publish the TXT and MX records, then run verification.",
            409,
            "domain_unverified",
        )
    max_bulk = current_app.config["MAX_BULK_GENERATE"]
    if count < 1 or count > max_bulk:
        raise APIError(f"Count must be between 1 and {max_bulk}.", 422, "invalid_count")
    if username and count != 1:
        raise APIError("A custom username can only create one address.", 422, "invalid_count")

    remaining = _remaining_capacity(user_id)
    if count > remaining:
        raise APIError(
            f"Mailbox limit reached: {max(0, remaining)} of "
            f"{current_app.config['MAX_MAILBOXES']} addresses remaining.",
            409,
            "mailbox_limit",
        )

    suffix = "@" + domain.domain_name
    if username:
        address = validate_local_part(username) + suffix
        exists = db.session.scalar(select(Mailbox.id).where(Mailbox.email_address == address))
        if exists:
            raise APIError(f"{address} already exists.", 409, "duplicate_address")
        candidates = [address]
    else:
        candidates = []
        seen: set[str] = set()
        attempts = 0
        while len(candidates) < count and attempts < 20:
            attempts += 1
            needed = count - len(candidates)
            batch = {random_local_part(style) + suffix for _ in range(needed * 2)} - seen
            seen |= batch
            existing = set(
                db.session.scalars(select(Mailbox.email_address).where(
                    Mailbox.email_address.in_(batch))).all()
            ) if batch else set()
            candidates.extend(sorted(batch - existing)[:needed])
        if len(candidates) < count:
            raise APIError("Could not generate enough unique addresses.", 500, "generation_failed")

    expires_at = utcnow() + timedelta(hours=ttl_hours) if ttl_hours else None
    mailboxes = [
        Mailbox(
            user_id=user_id,
            domain_id=domain.id,
            email_address=address,
            status="active",
            label=label,
            expires_at=expires_at,
        )
        for address in candidates
    ]
    db.session.add_all(mailboxes)
    db.session.flush()
    return mailboxes

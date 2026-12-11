"""Custom domain validation and DNS ownership verification.

A domain becomes ``verified`` only when both are true:

1. A TXT record ``mailbox-hub-verify=<token>`` exists on the apex (ownership).
2. The MX records point to the configured inbound provider (routing).
"""
from __future__ import annotations

import re

import dns.exception
import dns.resolver
from flask import current_app

from ..utils.errors import APIError
from ..utils.time import iso, utcnow

DOMAIN_RE = re.compile(r"^(?=.{4,253}$)(?!-)([a-z0-9-]{1,63}(?<!-)\.)+[a-z]{2,63}$")
BLOCKED_DOMAINS = {
    "gmail.com", "googlemail.com", "outlook.com", "hotmail.com", "live.com", "yahoo.com",
    "icloud.com", "me.com", "aol.com", "proton.me", "protonmail.com", "gmx.com", "mail.com",
    "yandex.com", "zoho.com", "example.com", "example.org", "example.net", "localhost",
}


def normalize_domain(value: str) -> str:
    domain = (value or "").strip().lower().rstrip(".")
    domain = re.sub(r"^https?://", "", domain).split("/")[0]
    try:
        domain = domain.encode("idna").decode("ascii")
    except UnicodeError:
        raise APIError("Invalid domain name.", 422, "invalid_domain")
    if not DOMAIN_RE.match(domain):
        raise APIError("Invalid domain name.", 422, "invalid_domain")
    if domain in BLOCKED_DOMAINS or any(domain.endswith("." + d) for d in BLOCKED_DOMAINS):
        raise APIError(
            "Public mailbox providers cannot be added. Use a domain you own.",
            422,
            "domain_not_owned",
        )
    return domain


def _resolve(name: str, rtype: str) -> list[str]:
    resolver = dns.resolver.Resolver()
    resolver.lifetime = 5.0
    try:
        answers = resolver.resolve(name, rtype)
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer, dns.resolver.NoNameservers):
        return []
    except dns.exception.Timeout:
        raise APIError("DNS lookup timed out. Try again shortly.", 503, "dns_timeout")
    if rtype == "MX":
        return [str(r.exchange).rstrip(".").lower() for r in answers]
    return [b"".join(r.strings).decode("utf-8", "replace") for r in answers]


# Indirection so tests can replace DNS lookups.
resolver_fn = _resolve


def expected_mx_hosts() -> dict[str, list[str]]:
    cfg = current_app.config
    return {
        "mailgun": [h.lower() for h in cfg["MAILGUN_MX_HOSTS"]],
        "cloudflare": [h.lower() for h in cfg["CLOUDFLARE_MX_HOSTS"]],
    }


def check_domain(domain_name: str, token: str, provider: str = "mailgun") -> dict:
    expected_txt = f"mailbox-hub-verify={token}"
    expected_mx = expected_mx_hosts().get(provider, [])

    txt_records = resolver_fn(domain_name, "TXT")
    mx_records = resolver_fn(domain_name, "MX")
    txt_ok = expected_txt in txt_records
    # Every MX must belong to the provider; otherwise some mail would bypass it.
    mx_ok = bool(mx_records) and bool(expected_mx) and all(mx in expected_mx for mx in mx_records)
    return {
        "checked_at": iso(utcnow()),
        "txt_ok": txt_ok,
        "mx_ok": mx_ok,
        "found_mx": mx_records,
        "expected_mx": expected_mx,
        "expected_txt": expected_txt,
        "txt_found": any(t.startswith("mailbox-hub-verify=") for t in txt_records),
    }

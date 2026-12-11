"""Inbound email provider adapters.

Each provider authenticates the webhook (HMAC signature + timestamp window)
and converts the request into a :class:`ParsedEmail`.

* ``mailgun``    - Mailgun Inbound Routes, action ``forward("https://host/api/webhooks/inbound")``.
* ``cloudflare`` - Cloudflare Email Routing catch-all -> Email Worker that POSTs the raw
  MIME message (see ``docs/cloudflare-email-worker.js``).
"""
from __future__ import annotations

import hashlib
import hmac
import json
import time
from dataclasses import dataclass

from flask import Request, current_app

from ..services.inbound_service import (
    AttachmentMeta,
    MalformedEmail,
    ParsedEmail,
    parse_mime,
    parse_recipients,
)


class SignatureError(Exception):
    pass


@dataclass
class VerifiedRequest:
    replay_token: str


def _check_timestamp(timestamp: str) -> None:
    try:
        ts = int(float(timestamp))
    except (TypeError, ValueError):
        raise SignatureError("Missing or invalid timestamp.")
    if abs(time.time() - ts) > current_app.config["WEBHOOK_TIMESTAMP_TOLERANCE"]:
        raise SignatureError("Timestamp outside the allowed window.")


class InboundProvider:
    name = "base"

    def verify(self, request: Request) -> VerifiedRequest:  # pragma: no cover - interface
        raise NotImplementedError

    def parse(self, request: Request) -> ParsedEmail:  # pragma: no cover - interface
        raise NotImplementedError

    @property
    def configured(self) -> bool:  # pragma: no cover - interface
        raise NotImplementedError


class MailgunProvider(InboundProvider):
    """https://documentation.mailgun.com/docs/mailgun/user-manual/receive-forward-store/"""

    name = "mailgun"

    @property
    def signing_key(self) -> str:
        return current_app.config["MAILGUN_WEBHOOK_SIGNING_KEY"]

    @property
    def configured(self) -> bool:
        return bool(self.signing_key)

    @staticmethod
    def compute_signature(signing_key: str, timestamp: str, token: str) -> str:
        return hmac.new(signing_key.encode(), f"{timestamp}{token}".encode(),
                        hashlib.sha256).hexdigest()

    def verify(self, request: Request) -> VerifiedRequest:
        if not self.configured:
            raise SignatureError("Mailgun signing key is not configured.")
        form = request.form
        timestamp, token, signature = form.get("timestamp"), form.get("token"), form.get("signature")
        if not (timestamp and token and signature):
            raise SignatureError("Missing signature fields.")
        _check_timestamp(timestamp)
        expected = self.compute_signature(self.signing_key, timestamp, token)
        if not hmac.compare_digest(expected, signature):
            raise SignatureError("Invalid signature.")
        return VerifiedRequest(replay_token=f"mailgun:{token}")

    def parse(self, request: Request) -> ParsedEmail:
        form = request.form
        recipients = parse_recipients(form.get("recipient", ""))

        # forward() to a URL ending in /mime delivers the full message.
        if form.get("body-mime"):
            return parse_mime(form["body-mime"].encode("utf-8", "replace"),
                              envelope_recipients=recipients or None,
                              envelope_sender=form.get("sender"))
        if not recipients:
            raise MalformedEmail("Missing recipient.")

        from email.utils import parseaddr
        name, from_addr = parseaddr(form.get("from", ""))
        message_id = form.get("Message-Id") or form.get("message-id")
        if not message_id and form.get("message-headers"):
            try:
                headers = json.loads(form["message-headers"])
                message_id = next((v for k, v in headers if k.lower() == "message-id"), None)
            except (ValueError, TypeError):
                pass

        attachments = []
        for key, storage in request.files.items(multi=True):
            if not key.startswith("attachment"):
                continue
            storage.stream.seek(0, 2)
            size = storage.stream.tell()
            attachments.append(AttachmentMeta(
                filename=storage.filename or "attachment",
                content_type=storage.mimetype or "application/octet-stream",
                size_bytes=size,
            ))

        return ParsedEmail(
            recipients=recipients,
            sender=(form.get("sender") or from_addr or "").lower(),
            sender_name=name or None,
            subject=form.get("subject", ""),
            body_text=form.get("body-plain", ""),
            body_html=form.get("body-html") or None,
            provider_message_id=message_id,
            attachments=attachments,
        )


class CloudflareWorkerProvider(InboundProvider):
    """Raw MIME POSTed by a Cloudflare Email Worker.

    Headers:
      X-MailboxHub-Timestamp  unix seconds
      X-MailboxHub-Signature  hex(HMAC_SHA256(secret, f"{timestamp}." + sha256_hex(body)))
      X-MailboxHub-Recipient  envelope recipient (message.to)
      X-MailboxHub-Sender     envelope sender (message.from)
    """

    name = "cloudflare"

    @property
    def secret(self) -> str:
        return current_app.config["CLOUDFLARE_WEBHOOK_SECRET"]

    @property
    def configured(self) -> bool:
        return bool(self.secret)

    @staticmethod
    def compute_signature(secret: str, timestamp: str, body: bytes) -> str:
        body_hash = hashlib.sha256(body).hexdigest()
        return hmac.new(secret.encode(), f"{timestamp}.{body_hash}".encode(),
                        hashlib.sha256).hexdigest()

    def verify(self, request: Request) -> VerifiedRequest:
        if not self.configured:
            raise SignatureError("Cloudflare webhook secret is not configured.")
        timestamp = request.headers.get("X-MailboxHub-Timestamp", "")
        signature = request.headers.get("X-MailboxHub-Signature", "")
        if not signature:
            raise SignatureError("Missing signature.")
        _check_timestamp(timestamp)
        expected = self.compute_signature(self.secret, timestamp, request.get_data(cache=True))
        if not hmac.compare_digest(expected, signature):
            raise SignatureError("Invalid signature.")
        return VerifiedRequest(replay_token=f"cloudflare:{signature}")

    def parse(self, request: Request) -> ParsedEmail:
        recipients = parse_recipients(request.headers.get("X-MailboxHub-Recipient", ""))
        return parse_mime(
            request.get_data(cache=True),
            envelope_recipients=recipients or None,
            envelope_sender=request.headers.get("X-MailboxHub-Sender") or None,
        )


PROVIDERS: dict[str, type[InboundProvider]] = {
    MailgunProvider.name: MailgunProvider,
    CloudflareWorkerProvider.name: CloudflareWorkerProvider,
}


def get_provider(name: str | None = None) -> InboundProvider:
    key = (name or current_app.config["INBOUND_PROVIDER"]).lower()
    if key not in PROVIDERS:
        raise KeyError(key)
    return PROVIDERS[key]()

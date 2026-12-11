import hashlib
import hmac
import io
import time
from email.message import EmailMessage

from conftest import TEST_DOMAIN, mailgun_payload, post_mailgun

from app.extensions import db
from app.models import Attachment, AuditLog, Mailbox, Message, OTPCode

ADDR = f"alice@{TEST_DOMAIN}"


def test_valid_mailgun_webhook_stores_message(auth_client, mailbox):
    resp = post_mailgun(auth_client, mailgun_payload(ADDR, subject="Welcome", body="Hello Alice"))
    assert resp.status_code == 200, resp.get_json()
    assert resp.get_json()["stored"] == 1
    msg = db.session.query(Message).one()
    assert msg.recipient == ADDR and msg.subject == "Welcome" and msg.sender == "bob@sender.io"
    assert msg.sender_name == "Bob Sender"
    mb = db.session.get(Mailbox, msg.mailbox_id)
    assert mb.received_count == 1

    listed = auth_client.get("/api/messages").get_json()
    assert listed["items"][0]["subject"] == "Welcome"


def test_invalid_signature_rejected_and_logged(auth_client, mailbox):
    resp = post_mailgun(auth_client, mailgun_payload(ADDR, key="attacker-key"))
    assert resp.status_code == 401
    assert db.session.query(Message).count() == 0
    assert db.session.query(AuditLog).filter_by(action="webhook.rejected").count() == 1


def test_missing_signature_rejected(auth_client, mailbox):
    data = mailgun_payload(ADDR)
    del data["signature"]
    assert post_mailgun(auth_client, data).status_code == 401


def test_stale_timestamp_rejected(auth_client, mailbox):
    resp = post_mailgun(auth_client, mailgun_payload(ADDR, timestamp=time.time() - 3600))
    assert resp.status_code == 401


def test_replayed_webhook_is_not_processed_twice(auth_client, mailbox):
    data = mailgun_payload(ADDR)
    assert post_mailgun(auth_client, data).get_json()["stored"] == 1
    again = post_mailgun(auth_client, data)
    assert again.status_code == 200 and again.get_json()["status"] == "duplicate"
    assert db.session.query(Message).count() == 1


def test_provider_retry_with_same_message_id_is_idempotent(auth_client, mailbox):
    first = mailgun_payload(ADDR, message_id="<same@sender.io>")
    retry = mailgun_payload(ADDR, message_id="<same@sender.io>")  # new token, same message
    assert post_mailgun(auth_client, first).get_json()["stored"] == 1
    resp = post_mailgun(auth_client, retry)
    assert resp.status_code == 200
    assert resp.get_json()["duplicates"] == 1
    assert db.session.query(Message).count() == 1


def test_unknown_recipient_returns_406(auth_client, mailbox):
    resp = post_mailgun(auth_client, mailgun_payload(f"nobody@{TEST_DOMAIN}"))
    assert resp.status_code == 406
    resp = post_mailgun(auth_client, mailgun_payload("alice@not-our-domain.com"))
    assert resp.status_code == 406
    assert db.session.query(Message).count() == 0


def test_disabled_mailbox_rejects_mail(auth_client, mailbox):
    auth_client.patch(f"/api/mailboxes/{mailbox['id']}", json={"status": "disabled"})
    assert post_mailgun(auth_client, mailgun_payload(ADDR)).status_code == 406


def test_plus_addressing_routes_to_base_mailbox(auth_client, mailbox):
    resp = post_mailgun(auth_client, mailgun_payload(f"Alice+news@{TEST_DOMAIN.upper()}"))
    assert resp.status_code == 200
    assert db.session.query(Message).one().recipient == ADDR


def test_malformed_payload_rejected(auth_client, mailbox):
    data = mailgun_payload("")
    assert post_mailgun(auth_client, data).status_code == 400


def test_html_is_sanitized(auth_client, mailbox):
    html = (
        '<div onclick="steal()">Hi <b>there</b><script>alert(1)</script>'
        '<img src="https://tracker.example/pixel.gif" width="1" height="1">'
        '<a href="javascript:alert(1)">bad</a><a href="https://ok.example">good</a>'
        '<iframe src="https://evil"></iframe><style>body{}</style></div>'
    )
    post_mailgun(auth_client, mailgun_payload(ADDR, html=html, body=""))
    msg = db.session.query(Message).one()
    clean = msg.sanitized_body_html
    for bad in ("script", "onclick", "javascript:", "iframe", "tracker.example", "<style"):
        assert bad not in clean, bad
    assert "<b>there</b>" in clean
    assert 'href="https://ok.example"' in clean and "noopener" in clean
    assert msg.blocked_remote_images == 1
    assert "Hi" in msg.body_text  # plain-text fallback generated from HTML


def test_attachment_metadata_and_unsafe_flag(auth_client, mailbox):
    data = mailgun_payload(ADDR)
    data["attachment-count"] = "2"
    data["attachment-1"] = (io.BytesIO(b"%PDF-1.4 hello"), "invoice.pdf", "application/pdf")
    data["attachment-2"] = (io.BytesIO(b"MZ..."), "setup.exe", "application/octet-stream")
    assert post_mailgun(auth_client, data).status_code == 200
    atts = {a.filename: a for a in db.session.query(Attachment).all()}
    assert atts["invoice.pdf"].size_bytes == 14 and not atts["invoice.pdf"].is_unsafe
    assert atts["setup.exe"].is_unsafe
    detail = auth_client.get(f"/api/messages/{db.session.query(Message).one().id}").get_json()
    assert len(detail["message"]["attachments"]) == 2


def test_otp_detected_from_webhook(auth_client, mailbox):
    post_mailgun(auth_client, mailgun_payload(
        ADDR, subject="Your verification code", body="Your verification code is 482913."))
    otp = db.session.query(OTPCode).one()
    assert otp.code == "482913"
    listed = auth_client.get("/api/otp").get_json()["items"]
    assert listed[0]["code"] == "482913"
    assert listed[0]["subject"] == "Your verification code"
    assert auth_client.get(f"/api/otp/{otp.id}").status_code == 200


def _cloudflare_post(client, raw: bytes, recipient: str, secret="test-cloudflare-secret", ts=None):
    ts = str(int(ts or time.time()))
    sig = hmac.new(secret.encode(), f"{ts}.{hashlib.sha256(raw).hexdigest()}".encode(),
                   hashlib.sha256).hexdigest()
    return client.client.post("/api/webhooks/inbound/cloudflare", data=raw, headers={
        "Content-Type": "message/rfc822",
        "X-MailboxHub-Timestamp": ts,
        "X-MailboxHub-Signature": sig,
        "X-MailboxHub-Recipient": recipient,
        "X-MailboxHub-Sender": "noreply@service.io",
    })


def _mime(subject="Login code", text="Use code 7731 to sign in.", html=None):
    msg = EmailMessage()
    msg["From"] = "Service <noreply@service.io>"
    msg["To"] = ADDR
    msg["Subject"] = subject
    msg["Message-ID"] = "<cf-1@service.io>"
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")
    msg.add_attachment(b"col1,col2", maintype="text", subtype="csv", filename="data.csv")
    return msg.as_bytes()


def test_cloudflare_raw_mime_webhook(auth_client, mailbox):
    raw = _mime(html="<p>Use code <b>7731</b></p>")
    resp = _cloudflare_post(auth_client, raw, ADDR)
    assert resp.status_code == 200, resp.get_json()
    msg = db.session.query(Message).one()
    assert msg.subject == "Login code" and msg.sender == "noreply@service.io"
    assert "7731" in msg.body_text and "<b>7731</b>" in msg.sanitized_body_html
    assert db.session.query(OTPCode).one().code == "7731"
    assert db.session.query(Attachment).one().filename == "data.csv"


def test_cloudflare_bad_signature(auth_client, mailbox):
    resp = _cloudflare_post(auth_client, _mime(), ADDR, secret="wrong")
    assert resp.status_code == 401


def test_unknown_provider_404(auth_client):
    assert auth_client.client.post("/api/webhooks/inbound/smtp-direct").status_code == 404

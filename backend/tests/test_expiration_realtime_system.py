from datetime import timedelta

from conftest import OWNER_EMAIL, TEST_DOMAIN, mailgun_payload, post_mailgun

from app.extensions import db, socketio
from app.models import Attachment, Mailbox, Message, OTPCode
from app.tasks.maintenance import (
    cleanup_security_tables,
    expire_mailboxes,
    purge_expired_messages,
)
from app.utils.time import ensure_utc, utcnow

ADDR = f"alice@{TEST_DOMAIN}"


def _receive(client, **kw):
    resp = post_mailgun(client, mailgun_payload(ADDR, **kw))
    assert resp.status_code == 200, resp.get_json()


def _age_all_messages(minutes=11):
    for m in db.session.query(Message).all():
        m.expires_at = utcnow() - timedelta(minutes=minutes - 10)
        m.received_at = utcnow() - timedelta(minutes=minutes)
    db.session.commit()


# --- Expiration --------------------------------------------------------------------

def test_default_retention_is_ten_minutes(auth_client, mailbox):
    _receive(auth_client)
    msg = db.session.query(Message).one()
    delta = ensure_utc(msg.expires_at) - ensure_utc(msg.received_at)
    assert delta == timedelta(minutes=10)


def test_retention_is_configurable(auth_client, mailbox):
    auth_client.patch("/api/settings", json={"message_retention_minutes": 30})
    _receive(auth_client)
    msg = db.session.query(Message).one()
    assert ensure_utc(msg.expires_at) - ensure_utc(msg.received_at) == timedelta(minutes=30)


def test_expired_messages_hidden_before_purge(auth_client, mailbox):
    _receive(auth_client, subject="Your code", body="Your code is 482913")
    mid = db.session.query(Message).one().id
    _age_all_messages()
    assert auth_client.get("/api/messages").get_json()["items"] == []
    assert auth_client.get("/api/otp").get_json()["items"] == []
    assert auth_client.get(f"/api/messages/{mid}").status_code == 404


def test_purge_deletes_messages_otp_attachments_but_keeps_mailbox(auth_client, mailbox):
    import io

    data = mailgun_payload(ADDR, subject="Your code", body="Your code is 482913")
    data["attachment-1"] = (io.BytesIO(b"x"), "a.txt", "text/plain")
    post_mailgun(auth_client, data)
    _receive(auth_client, subject="fresh")
    # Age only the first message.
    first = db.session.query(Message).filter_by(subject="Your code").one()
    first.expires_at = utcnow() - timedelta(seconds=1)
    db.session.commit()

    assert purge_expired_messages.delay().get() == 1
    assert db.session.query(Message).count() == 1
    assert db.session.query(OTPCode).count() == 0
    assert db.session.query(Attachment).count() == 0
    mb = db.session.query(Mailbox).one()
    assert mb.status == "active" and mb.received_count == 2

    stats = auth_client.get("/api/stats").get_json()
    assert stats["expired_messages"] == 1
    assert stats["received_messages"] == 2
    assert stats["detected_otp"] == 1
    assert stats["live_messages"] == 1


def test_mailbox_expiry_is_separate_policy(auth_client, verified_domain):
    mb = auth_client.post("/api/mailboxes", json={"domain_id": verified_domain["id"],
                                                  "username": "alice", "ttl_hours": 1}).get_json()
    assert mb["mailbox"]["expires_at"]
    row = db.session.query(Mailbox).one()
    row.expires_at = utcnow() - timedelta(minutes=1)
    db.session.commit()
    # Expired mailbox stops receiving even before the task runs.
    assert post_mailgun(auth_client, mailgun_payload(ADDR)).status_code == 406
    assert expire_mailboxes.delay().get() == 1
    assert db.session.query(Mailbox).one().status == "expired"
    assert db.session.query(Mailbox).count() == 1  # not deleted


def test_cleanup_task_runs(auth_client):
    cleanup_security_tables.delay().get()


# --- Realtime ----------------------------------------------------------------------

def test_socket_requires_auth(app, client):
    sio = socketio.test_client(app, flask_test_client=client.client)
    assert not sio.is_connected()


def test_realtime_new_message_event(app, auth_client, mailbox):
    sio = socketio.test_client(app, flask_test_client=auth_client.client)
    assert sio.is_connected()
    _receive(auth_client, subject="Your code", body="Your code is 246810")
    events = [e for e in sio.get_received() if e["name"] == "message:new"]
    assert len(events) == 1
    payload = events[0]["args"][0]
    assert payload["message"]["subject"] == "Your code"
    assert payload["otp"]["code"] == "246810"

    _age_all_messages()
    purge_expired_messages.delay().get()
    expired = [e for e in sio.get_received() if e["name"] == "messages:expired"]
    assert len(expired) == 1 and len(expired[0]["args"][0]["ids"]) == 1
    sio.disconnect()


# --- Inbox actions -----------------------------------------------------------------

def test_read_unread_filter_and_delete(auth_client, mailbox):
    _receive(auth_client, subject="one")
    _receive(auth_client, subject="two")
    items = auth_client.get("/api/messages?status=unread").get_json()["items"]
    assert len(items) == 2
    mid = items[0]["id"]
    assert auth_client.patch(f"/api/messages/{mid}/read", json={"is_read": True}).status_code == 200
    assert len(auth_client.get("/api/messages?status=unread").get_json()["items"]) == 1
    assert auth_client.get("/api/messages?q=two").get_json()["items"][0]["subject"] == "two"
    assert auth_client.delete(f"/api/messages/{mid}").status_code == 200
    assert auth_client.get("/api/stats").get_json()["live_messages"] == 1
    assert auth_client.post("/api/messages/mark-all-read").get_json()["updated"] == 1


def test_cascade_delete_mailbox_removes_messages(auth_client, mailbox):
    _receive(auth_client, subject="Your code", body="Your code is 482913")
    auth_client.delete(f"/api/mailboxes/{mailbox['id']}")
    assert db.session.query(Message).count() == 0
    assert db.session.query(OTPCode).count() == 0


# --- System ------------------------------------------------------------------------

def test_public_health(client):
    resp = client.get("/api/health")
    assert resp.status_code == 200 and resp.get_json() == {"status": "ok"}


def test_system_health_never_exposes_secrets(app, auth_client):
    body = auth_client.get("/api/system/health").get_data(as_text=True)
    for secret in (app.config["MAILGUN_WEBHOOK_SIGNING_KEY"], app.config["JWT_SECRET_KEY"],
                   app.config["SECRET_KEY"], app.config["SETUP_TOKEN"],
                   app.config["CLOUDFLARE_WEBHOOK_SECRET"]):
        assert secret not in body
    data = auth_client.get("/api/system/health").get_json()
    assert data["email_provider"]["webhook_secret_configured"] is True
    assert data["database"]["ok"] is True


def test_settings_validation(auth_client):
    assert auth_client.patch("/api/settings", json={"message_retention_minutes": 0}).status_code == 422
    assert auth_client.patch("/api/settings", json={"otp_min_length": 8,
                                                    "otp_max_length": 4}).status_code == 422
    resp = auth_client.patch("/api/settings", json={"otp_trusted_senders": [" Google.com ", "google.com"]})
    assert resp.get_json()["settings"]["otp_trusted_senders"] == ["google.com"]


def test_activity_log_records_actions(auth_client, mailbox):
    actions = [a["action"] for a in auth_client.get("/api/activity").get_json()["items"]]
    assert "auth.setup" in actions and "mailbox.created" in actions
    me = auth_client.get("/api/auth/me").get_json()["user"]
    assert me["email"] == OWNER_EMAIL


def test_security_headers(client):
    resp = client.get("/api/health")
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Frame-Options"] == "DENY"

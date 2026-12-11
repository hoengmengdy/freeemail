import hashlib
import hmac
import os
import sys
import time
import uuid

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("APP_ENV", "testing")

from app import create_app  # noqa: E402
from app.extensions import db, limiter  # noqa: E402
from app.services import domain_service  # noqa: E402

OWNER_EMAIL = "owner@mailhub.dev"
OWNER_PASSWORD = "Sup3r-Secret-Passw0rd!"
TEST_DOMAIN = "inbox-owned.dev"


@pytest.fixture()
def app():
    app = create_app("testing")
    limiter.enabled = False
    with app.app_context():
        db.create_all()
        yield app
        db.session.remove()
        db.drop_all()
    limiter.enabled = True


class APIClient:
    """Test client wrapper that sends the CSRF double-submit header automatically."""

    def __init__(self, client):
        self.client = client

    def _csrf(self):
        cookie = self.client.get_cookie("csrf_access_token")
        return {"X-CSRF-TOKEN": cookie.value} if cookie else {}

    def get(self, url, **kw):
        return self.client.get(url, **kw)

    def post(self, url, json=None, **kw):
        return self.client.post(url, json=json, headers={**self._csrf(), **kw.pop("headers", {})},
                                **kw)

    def patch(self, url, json=None, **kw):
        return self.client.patch(url, json=json, headers={**self._csrf(), **kw.pop("headers", {})},
                                 **kw)

    def delete(self, url, **kw):
        return self.client.delete(url, headers={**self._csrf(), **kw.pop("headers", {})}, **kw)


@pytest.fixture()
def client(app):
    return APIClient(app.test_client())


@pytest.fixture()
def auth_client(client):
    resp = client.post("/api/auth/setup", json={
        "email": OWNER_EMAIL, "password": OWNER_PASSWORD, "setup_token": "test-setup-token"})
    assert resp.status_code == 201, resp.get_json()
    return client


@pytest.fixture()
def fake_dns(monkeypatch):
    """Replace DNS lookups with an in-memory zone."""
    zone: dict[tuple[str, str], list[str]] = {}

    def resolver(name, rtype):
        return zone.get((name, rtype), [])

    monkeypatch.setattr(domain_service, "resolver_fn", resolver)
    return zone


@pytest.fixture()
def verified_domain(auth_client, fake_dns):
    resp = auth_client.post("/api/domains", json={"domain_name": TEST_DOMAIN})
    assert resp.status_code == 201
    domain = resp.get_json()["domain"]
    fake_dns[(TEST_DOMAIN, "TXT")] = [domain["verification_txt_record"]]
    fake_dns[(TEST_DOMAIN, "MX")] = ["mxa.mailgun.org", "mxb.mailgun.org"]
    resp = auth_client.post(f"/api/domains/{domain['id']}/verify")
    assert resp.get_json()["domain"]["status"] == "verified"
    return resp.get_json()["domain"]


@pytest.fixture()
def mailbox(auth_client, verified_domain):
    resp = auth_client.post("/api/mailboxes",
                            json={"domain_id": verified_domain["id"], "username": "alice"})
    assert resp.status_code == 201
    return resp.get_json()["mailbox"]


def mailgun_payload(recipient, subject="Hello", body="Hi there", *, key="test-mailgun-signing-key",
                    timestamp=None, token=None, message_id=None, html=None, sender="bob@sender.io",
                    extra=None):
    timestamp = str(int(timestamp if timestamp is not None else time.time()))
    token = token or uuid.uuid4().hex
    signature = hmac.new(key.encode(), f"{timestamp}{token}".encode(), hashlib.sha256).hexdigest()
    data = {
        "recipient": recipient,
        "sender": sender,
        "from": f"Bob Sender <{sender}>",
        "subject": subject,
        "body-plain": body,
        "Message-Id": message_id or f"<{uuid.uuid4().hex}@sender.io>",
        "timestamp": timestamp,
        "token": token,
        "signature": signature,
    }
    if html is not None:
        data["body-html"] = html
    if extra:
        data.update(extra)
    return data


def post_mailgun(client, data, **kw):
    return client.client.post("/api/webhooks/inbound", data=data,
                              content_type="multipart/form-data", **kw)

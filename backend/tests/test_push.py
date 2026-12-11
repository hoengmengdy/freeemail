import pytest

from app.extensions import db
from app.models import PushSubscription, User
from app.services import push_service

SUB = {"endpoint": "https://fcm.googleapis.com/fcm/send/abc",
       "keys": {"p256dh": "B" * 87, "auth": "a" * 22}}
MESSAGE = {"id": "m1", "sender": "a@b.dev", "sender_name": "Shop", "recipient": "me@x.dev",
           "subject": "Hello", "otp": "482913"}


@pytest.fixture()
def vapid(app):
    app.config.update(VAPID_PUBLIC_KEY="pub", VAPID_PRIVATE_KEY="priv")


def test_requires_login(client):
    assert client.get("/api/push/config").status_code == 401
    assert client.post("/api/push/subscribe", json=SUB).status_code == 401


def test_disabled_without_keys(auth_client):
    assert auth_client.get("/api/push/config").get_json()["enabled"] is False
    assert auth_client.post("/api/push/subscribe", json=SUB).status_code == 503


@pytest.mark.parametrize("url", [
    "http://fcm.googleapis.com/x", "https://169.254.169.254/latest", "https://evil.dev/x",
    "https://fcm.googleapis.com.evil.dev/x", "https://u@fcm.googleapis.com/x",
    "https://fcm.googleapis.com:8443/x", "https://evilpush.apple.com/x"])
def test_rejects_other_endpoints(auth_client, vapid, url):
    assert auth_client.post("/api/push/subscribe", json={**SUB, "endpoint": url}).status_code == 422


def test_subscribe_is_idempotent_and_removable(auth_client, vapid):
    for _ in range(2):
        assert auth_client.post("/api/push/subscribe", json=SUB).status_code == 200
    assert db.session.query(PushSubscription).count() == 1
    auth_client.post("/api/push/unsubscribe", json={"endpoint": SUB["endpoint"]})
    assert db.session.query(PushSubscription).count() == 0


def test_notify_contains_code_and_drops_gone_devices(auth_client, vapid, monkeypatch):
    auth_client.post("/api/push/subscribe", json=SUB)
    uid = db.session.query(User).one().id
    seen = []
    monkeypatch.setattr(push_service, "_send_one",
                        lambda s, d, k, x: seen.append(d) or (s[0], True, False))
    assert push_service.notify_new_message(uid, MESSAGE) == 1
    assert "Code: 482913" in seen[0] and "/inbox/m1" in seen[0]
    monkeypatch.setattr(push_service, "_send_one", lambda s, d, k, x: (s[0], False, True))
    assert push_service.notify_new_message(uid, MESSAGE) == 0
    assert db.session.query(PushSubscription).count() == 0

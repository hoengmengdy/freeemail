from conftest import OWNER_EMAIL, OWNER_PASSWORD

from app.extensions import db, limiter
from app.models import User


def test_setup_status_before_and_after(client, auth_client):
    data = client.get("/api/auth/setup-status").get_json()
    assert data == {"setup_required": False, "setup_enabled": True}


def test_setup_requires_valid_token(client):
    assert client.get("/api/auth/setup-status").get_json()["setup_required"] is True
    resp = client.post("/api/auth/setup", json={
        "email": OWNER_EMAIL, "password": OWNER_PASSWORD, "setup_token": "wrong"})
    assert resp.status_code == 403


def test_setup_rejects_weak_password(client):
    resp = client.post("/api/auth/setup", json={
        "email": OWNER_EMAIL, "password": "short", "setup_token": "test-setup-token"})
    assert resp.status_code == 422
    assert resp.get_json()["error"]["code"] == "weak_password"


def test_setup_only_once(auth_client):
    resp = auth_client.post("/api/auth/setup", json={
        "email": "second@mailhub.dev", "password": OWNER_PASSWORD,
        "setup_token": "test-setup-token"})
    assert resp.status_code == 409
    assert db.session.query(User).count() == 1


def test_password_is_hashed_with_argon2(auth_client):
    user = db.session.query(User).one()
    assert user.password_hash.startswith("$argon2id$")
    assert OWNER_PASSWORD not in user.password_hash


def test_login_success_and_me(app, auth_client):
    fresh = app.test_client()
    resp = fresh.post("/api/auth/login", json={"email": OWNER_EMAIL, "password": OWNER_PASSWORD})
    assert resp.status_code == 200
    assert fresh.get_cookie("access_token_cookie").http_only
    me = fresh.get("/api/auth/me")
    assert me.status_code == 200
    assert me.get_json()["user"]["email"] == OWNER_EMAIL
    assert "password_hash" not in me.get_json()["user"]


def test_login_wrong_password(app, auth_client):
    resp = app.test_client().post("/api/auth/login",
                                  json={"email": OWNER_EMAIL, "password": "nope-nope-nope"})
    assert resp.status_code == 401
    assert resp.get_json()["error"]["code"] == "invalid_credentials"


def test_login_unknown_user_same_error(app, auth_client):
    resp = app.test_client().post("/api/auth/login",
                                  json={"email": "x@y.dev", "password": OWNER_PASSWORD})
    assert resp.status_code == 401


def test_protected_routes_require_auth(client):
    for url in ["/api/auth/me", "/api/domains", "/api/mailboxes", "/api/messages", "/api/otp",
                "/api/stats", "/api/settings", "/api/system/health", "/api/activity"]:
        assert client.get(url).status_code == 401, url


def test_mutation_requires_csrf_header(app, auth_client):
    raw = auth_client.client
    resp = raw.post("/api/domains", json={"domain_name": "csrf-test.dev"})
    assert resp.status_code == 401
    resp = auth_client.post("/api/domains", json={"domain_name": "csrf-test.dev"})
    assert resp.status_code == 201


def test_logout_revokes_token(app, auth_client):
    token = auth_client.client.get_cookie("access_token_cookie").value
    assert auth_client.post("/api/auth/logout").status_code == 200
    # Replaying the old token must fail even if a client kept it.
    other = app.test_client()
    other.set_cookie("access_token_cookie", token)
    assert other.get("/api/auth/me").status_code == 401


def test_change_password(app, auth_client):
    resp = auth_client.post("/api/auth/change-password", json={
        "current_password": OWNER_PASSWORD, "new_password": "An0ther-Str0ng-Pass!"})
    assert resp.status_code == 200
    fresh = app.test_client()
    assert fresh.post("/api/auth/login", json={
        "email": OWNER_EMAIL, "password": OWNER_PASSWORD}).status_code == 401
    assert fresh.post("/api/auth/login", json={
        "email": OWNER_EMAIL, "password": "An0ther-Str0ng-Pass!"}).status_code == 200


def test_login_rate_limited(app, auth_client):
    limiter.enabled = True
    limiter.reset()
    fresh = app.test_client()
    codes = [fresh.post("/api/auth/login", json={"email": OWNER_EMAIL, "password": "bad"}).status_code
             for _ in range(12)]
    assert 429 in codes
    limiter.enabled = False

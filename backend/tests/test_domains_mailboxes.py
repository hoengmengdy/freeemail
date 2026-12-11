import csv
import io
import uuid

import pytest
from conftest import TEST_DOMAIN

from app.extensions import db
from app.models import Domain, Mailbox, User
from app.utils.security import hash_password


@pytest.mark.parametrize("name", ["not a domain", "-bad.dev", "a", "localhost", "foo..dev"])
def test_invalid_domains_rejected(auth_client, name):
    assert auth_client.post("/api/domains", json={"domain_name": name}).status_code == 422


@pytest.mark.parametrize("name", ["gmail.com", "outlook.com", "mail.yahoo.com", "example.com"])
def test_public_providers_rejected(auth_client, name):
    resp = auth_client.post("/api/domains", json={"domain_name": name})
    assert resp.status_code == 422


def test_domain_normalized_and_duplicate(auth_client):
    resp = auth_client.post("/api/domains", json={"domain_name": "https://MyDomain.Dev/"})
    assert resp.status_code == 201
    assert resp.get_json()["domain"]["domain_name"] == "mydomain.dev"
    assert resp.get_json()["domain"]["status"] == "pending"
    assert auth_client.post("/api/domains", json={"domain_name": "mydomain.dev"}).status_code == 409


def test_domain_verification_requires_txt_and_mx(auth_client, fake_dns):
    domain = auth_client.post("/api/domains", json={"domain_name": "owned.dev"}).get_json()["domain"]
    resp = auth_client.post(f"/api/domains/{domain['id']}/verify").get_json()
    assert resp["domain"]["status"] == "pending"
    assert resp["check"]["txt_ok"] is False

    fake_dns[("owned.dev", "TXT")] = [domain["verification_txt_record"]]
    fake_dns[("owned.dev", "MX")] = ["mx.someone-else.com"]
    resp = auth_client.post(f"/api/domains/{domain['id']}/verify").get_json()
    assert resp["check"]["txt_ok"] is True and resp["check"]["mx_ok"] is False
    assert resp["domain"]["status"] == "failed"

    fake_dns[("owned.dev", "MX")] = ["mxa.mailgun.org", "mxb.mailgun.org"]
    resp = auth_client.post(f"/api/domains/{domain['id']}/verify").get_json()
    assert resp["domain"]["status"] == "verified"
    assert resp["domain"]["verified_at"]


def test_cannot_generate_on_unverified_domain(auth_client):
    domain = auth_client.post("/api/domains", json={"domain_name": "pending.dev"}).get_json()["domain"]
    resp = auth_client.post("/api/mailboxes", json={"domain_id": domain["id"]})
    assert resp.status_code == 409
    assert resp.get_json()["error"]["code"] == "domain_unverified"


def test_create_random_and_custom_mailbox(auth_client, verified_domain):
    resp = auth_client.post("/api/mailboxes", json={"domain_id": verified_domain["id"]})
    assert resp.status_code == 201
    assert resp.get_json()["mailbox"]["email_address"].endswith("@" + TEST_DOMAIN)

    resp = auth_client.post("/api/mailboxes", json={"domain_id": verified_domain["id"],
                                                    "username": "Custom.Name"})
    assert resp.get_json()["mailbox"]["email_address"] == f"custom.name@{TEST_DOMAIN}"


def test_duplicate_address_prevented(auth_client, verified_domain):
    body = {"domain_id": verified_domain["id"], "username": "dupe"}
    assert auth_client.post("/api/mailboxes", json=body).status_code == 201
    resp = auth_client.post("/api/mailboxes", json=body)
    assert resp.status_code == 409
    assert resp.get_json()["error"]["code"] == "duplicate_address"


@pytest.mark.parametrize("username", ["postmaster", "abuse", "bad name", ".dot", "a..b", "x" * 65])
def test_invalid_or_reserved_usernames(auth_client, verified_domain, username):
    resp = auth_client.post("/api/mailboxes", json={"domain_id": verified_domain["id"],
                                                    "username": username})
    assert resp.status_code == 422


def test_bulk_generate_1000_unique(auth_client, verified_domain):
    resp = auth_client.post("/api/mailboxes/bulk", json={"domain_id": verified_domain["id"],
                                                         "count": 1000, "style": "random"})
    assert resp.status_code == 201, resp.get_json()
    data = resp.get_json()
    assert data["created"] == 1000
    addresses = [m["email_address"] for m in data["items"]]
    assert len(set(addresses)) == 1000
    assert db.session.query(Mailbox).count() == 1000

    # Hard cap: no capacity left.
    resp = auth_client.post("/api/mailboxes", json={"domain_id": verified_domain["id"]})
    assert resp.status_code == 409
    assert resp.get_json()["error"]["code"] == "mailbox_limit"


def test_bulk_count_validation(auth_client, verified_domain):
    for count in (0, 1001):
        resp = auth_client.post("/api/mailboxes/bulk",
                                json={"domain_id": verified_domain["id"], "count": count})
        assert resp.status_code == 422


def test_list_search_filter_paginate(auth_client, verified_domain):
    auth_client.post("/api/mailboxes/bulk", json={"domain_id": verified_domain["id"], "count": 30})
    auth_client.post("/api/mailboxes", json={"domain_id": verified_domain["id"],
                                             "username": "findme"})
    page = auth_client.get("/api/mailboxes?per_page=10&page=2").get_json()
    assert page["pagination"] == {"page": 2, "per_page": 10, "total": 31, "pages": 4}
    assert len(page["items"]) == 10

    found = auth_client.get("/api/mailboxes?q=findme").get_json()
    assert [m["email_address"] for m in found["items"]] == [f"findme@{TEST_DOMAIN}"]

    mid = found["items"][0]["id"]
    auth_client.patch(f"/api/mailboxes/{mid}", json={"status": "disabled"})
    disabled = auth_client.get("/api/mailboxes?status=disabled").get_json()
    assert disabled["pagination"]["total"] == 1


def test_bulk_delete_and_single_delete(auth_client, verified_domain):
    items = auth_client.post("/api/mailboxes/bulk", json={"domain_id": verified_domain["id"],
                                                          "count": 5}).get_json()["items"]
    resp = auth_client.post("/api/mailboxes/bulk-delete", json={"ids": [i["id"] for i in items[:3]]})
    assert resp.get_json()["deleted"] == 3
    assert auth_client.delete(f"/api/mailboxes/{items[3]['id']}").status_code == 200
    assert auth_client.get(f"/api/mailboxes/{items[3]['id']}").status_code == 404
    assert db.session.query(Mailbox).count() == 1


def test_export_csv(auth_client, verified_domain):
    auth_client.post("/api/mailboxes/bulk", json={"domain_id": verified_domain["id"], "count": 3,
                                                  "label": "=HYPERLINK(evil)"})
    resp = auth_client.get("/api/mailboxes/export")
    assert resp.status_code == 200
    assert resp.mimetype == "text/csv"
    rows = list(csv.reader(io.StringIO(resp.get_data(as_text=True))))
    assert rows[0][0] == "email_address"
    assert len(rows) == 4
    assert rows[1][2].startswith("'=")  # formula injection neutralised


def test_other_users_resources_are_hidden(auth_client, verified_domain):
    intruder = User(email="intruder@evil.dev", password_hash=hash_password("Intrud3r-Passw0rd!"))
    db.session.add(intruder)
    db.session.flush()
    foreign_domain = Domain(user_id=intruder.id, domain_name="evil.dev", status="verified",
                            verification_token="x")
    db.session.add(foreign_domain)
    db.session.flush()
    foreign_mb = Mailbox(user_id=intruder.id, domain_id=foreign_domain.id,
                         email_address="secret@evil.dev")
    db.session.add(foreign_mb)
    db.session.commit()

    assert auth_client.get(f"/api/mailboxes/{foreign_mb.id}").status_code == 404
    assert auth_client.delete(f"/api/mailboxes/{foreign_mb.id}").status_code == 404
    assert auth_client.get(f"/api/domains/{foreign_domain.id}").status_code == 404
    resp = auth_client.post("/api/mailboxes", json={"domain_id": str(foreign_domain.id)})
    assert resp.status_code == 404
    listed = auth_client.get("/api/mailboxes").get_json()["items"]
    assert all(m["email_address"] != "secret@evil.dev" for m in listed)
    assert auth_client.get(f"/api/mailboxes/{uuid.uuid4()}").status_code == 404
    assert auth_client.get("/api/mailboxes/not-a-uuid").status_code == 404


def test_delete_domain_in_use_requires_force(auth_client, verified_domain, mailbox):
    assert auth_client.delete(f"/api/domains/{verified_domain['id']}").status_code == 409
    assert auth_client.delete(f"/api/domains/{verified_domain['id']}?force=true").status_code == 200
    assert db.session.query(Mailbox).count() == 0

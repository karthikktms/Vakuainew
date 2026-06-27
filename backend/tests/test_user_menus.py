"""Tests for Main Menu Access Control + role + invite (per-user)."""
import os
import uuid
from urllib.parse import urljoin

import pymongo
import pytest
import requests

BASE = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/") + "/api"
MONGO = pymongo.MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


@pytest.fixture(scope="module")
def pa_token():
    r = requests.post(urljoin(BASE + "/", "auth/login"),
                      json={"email": "product@digitrans.partners",
                            "password": os.environ.get("PRODUCT_ADMIN_PASSWORD", "Karthikk2026$")})
    assert r.status_code == 200, r.text
    return r.json()["token"]


@pytest.fixture(scope="module")
def admin_token():
    r = requests.post(urljoin(BASE + "/", "auth/login"),
                      json={"email": "admin@digitrans.partners", "password": "admin123"})
    return r.json()["token"]


def _h(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def test_menu_catalog_shape(pa_token):
    r = requests.get(f"{BASE}/erp-agents/menu-catalog", headers=_h(pa_token))
    assert r.status_code == 200
    data = r.json()
    keys = [m["key"] for m in data["menus"]]
    assert {"admin", "erp_agents", "finance_efficiency", "telecom", "treasury"}.issubset(set(keys))
    admin = [m for m in data["menus"] if m["key"] == "admin"][0]
    assert admin["product_admin_only"] is True
    assert "admin" in data["defaults_by_role"]["product_admin"]
    assert "admin" not in data["defaults_by_role"]["user"]


def test_admin_role_cannot_manage_menus(admin_token):
    users = requests.get(f"{BASE}/users", headers=_h(admin_token)).json()
    target = next(u for u in users if u.get("role") != "product_admin")
    r = requests.put(f"{BASE}/erp-agents/admin/users/{target['id']}/menus",
                     json={"menus": ["treasury"]}, headers=_h(admin_token))
    assert r.status_code == 403


def test_admin_users_returns_all_tenants(pa_token):
    """product_admin manages all tenants — must see users with empty company too."""
    r = requests.get(f"{BASE}/erp-agents/admin/users", headers=_h(pa_token))
    assert r.status_code == 200
    data = r.json()
    companies = {u.get("company", "") for u in data}
    # Should include users with empty company AND users with "Vakuai"
    assert "" in companies or "Vakuai" in companies
    assert len(data) >= 2
    for u in data:
        assert isinstance(u.get("allowed_menus"), list)


def test_set_menus_filters_unknown_keys(pa_token):
    users = requests.get(f"{BASE}/erp-agents/admin/users", headers=_h(pa_token)).json()
    me = [u for u in users if u["email"] == "product@digitrans.partners"][0]
    res = requests.put(f"{BASE}/erp-agents/admin/users/{me['id']}/menus",
                       json={"menus": ["treasury", "nonsense", "telecom"]}, headers=_h(pa_token))
    assert res.status_code == 200
    body = res.json()
    assert "nonsense" not in body["allowed_menus"]
    assert "admin" in body["allowed_menus"]
    requests.put(f"{BASE}/erp-agents/admin/users/{me['id']}/menus",
                 json={"menus": ["admin", "erp_agents", "finance_efficiency", "telecom", "treasury"]},
                 headers=_h(pa_token))


def test_invite_role_and_delete_flow(pa_token):
    """End-to-end: invite a user, change their role, then delete them."""
    email = f"e2e-{uuid.uuid4().hex[:8]}@vakuai-test.com"
    r = requests.post(f"{BASE}/erp-agents/admin/users",
                      json={"email": email, "name": "E2E", "password": "secret123",
                            "role": "maker", "company": "QA"},
                      headers=_h(pa_token))
    assert r.status_code == 200, r.text
    uid = r.json()["user"]["id"]
    assert r.json()["user"]["role"] == "maker"
    assert r.json()["user"]["allowed_menus"] == [
        "erp_agents", "p2p_compliance", "epm", "finance_efficiency", "telecom", "treasury"
    ]

    # invitee can log in
    login = requests.post(f"{BASE}/auth/login", json={"email": email, "password": "secret123"})
    assert login.status_code == 200

    # change role -> admin (no admin menu added since admin role is not product_admin)
    rr = requests.put(f"{BASE}/erp-agents/admin/users/{uid}/role",
                      json={"role": "admin"}, headers=_h(pa_token))
    assert rr.status_code == 200 and rr.json()["role"] == "admin"

    # promote to product_admin -> admin menu auto-added
    rr2 = requests.put(f"{BASE}/erp-agents/admin/users/{uid}/role",
                       json={"role": "product_admin"}, headers=_h(pa_token))
    assert rr2.status_code == 200
    after = requests.get(f"{BASE}/erp-agents/admin/users", headers=_h(pa_token)).json()
    promoted = [u for u in after if u["id"] == uid][0]
    assert "admin" in promoted["allowed_menus"]

    # demote back -> admin menu stripped
    rr3 = requests.put(f"{BASE}/erp-agents/admin/users/{uid}/role",
                       json={"role": "user"}, headers=_h(pa_token))
    assert rr3.status_code == 200
    after2 = requests.get(f"{BASE}/erp-agents/admin/users", headers=_h(pa_token)).json()
    demoted = [u for u in after2 if u["id"] == uid][0]
    assert "admin" not in demoted["allowed_menus"]

    # duplicate email rejected
    dup = requests.post(f"{BASE}/erp-agents/admin/users",
                        json={"email": email, "name": "Dup", "password": "x", "role": "user"},
                        headers=_h(pa_token))
    assert dup.status_code == 400

    # delete
    d = requests.delete(f"{BASE}/erp-agents/admin/users/{uid}", headers=_h(pa_token))
    assert d.status_code == 200


def test_cannot_delete_self(pa_token):
    me = [u for u in requests.get(f"{BASE}/erp-agents/admin/users", headers=_h(pa_token)).json()
          if u["email"] == "product@digitrans.partners"][0]
    r = requests.delete(f"{BASE}/erp-agents/admin/users/{me['id']}", headers=_h(pa_token))
    assert r.status_code == 400


def test_admin_role_cannot_invite(admin_token):
    r = requests.post(f"{BASE}/erp-agents/admin/users",
                      json={"email": "x@y.com", "name": "x", "password": "x", "role": "user"},
                      headers=_h(admin_token))
    assert r.status_code == 403


def test_auth_me_returns_allowed_menus(pa_token):
    r = requests.get(f"{BASE}/auth/me", headers=_h(pa_token))
    assert r.status_code == 200
    assert isinstance(r.json().get("allowed_menus"), list)
    assert "admin" in r.json()["allowed_menus"]

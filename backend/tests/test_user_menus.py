"""Tests for Main Menu Access Control (per-user)."""
import os
from urllib.parse import urljoin

import pymongo
import pytest
import requests

BASE = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/") + "/api"
MONGO = pymongo.MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


@pytest.fixture(scope="module")
def pa_token():
    r = requests.post(urljoin(BASE + "/", "auth/login"),
                      json={"email": "product@digitrans.partners", "password": "product123"})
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
    # admin menu is product_admin-only
    admin = [m for m in data["menus"] if m["key"] == "admin"][0]
    assert admin["product_admin_only"] is True
    # defaults exposed
    assert "admin" in data["defaults_by_role"]["product_admin"]
    assert "admin" not in data["defaults_by_role"]["user"]


def test_admin_role_cannot_manage_menus(admin_token):
    """Only product_admin can set per-user menus."""
    users = requests.get(f"{BASE}/users", headers=_h(admin_token)).json()
    target = next(u for u in users if u.get("role") != "product_admin")
    r = requests.put(f"{BASE}/erp-agents/admin/users/{target['id']}/menus",
                     json={"menus": ["treasury"]}, headers=_h(admin_token))
    assert r.status_code == 403


def test_admin_users_endpoint_includes_allowed_menus(pa_token):
    r = requests.get(f"{BASE}/erp-agents/admin/users", headers=_h(pa_token))
    assert r.status_code == 200
    for u in r.json():
        assert isinstance(u.get("allowed_menus"), list)


def test_set_menus_filters_unknown_keys(pa_token):
    r = requests.get(f"{BASE}/erp-agents/admin/users", headers=_h(pa_token))
    me = [u for u in r.json() if u["email"] == "product@digitrans.partners"][0]
    res = requests.put(f"{BASE}/erp-agents/admin/users/{me['id']}/menus",
                       json={"menus": ["treasury", "nonsense", "telecom"]}, headers=_h(pa_token))
    assert res.status_code == 200
    body = res.json()
    assert "nonsense" not in body["allowed_menus"]
    # product_admin always retains admin even if omitted
    assert "admin" in body["allowed_menus"]
    # Restore
    requests.put(f"{BASE}/erp-agents/admin/users/{me['id']}/menus",
                 json={"menus": ["admin", "erp_agents", "finance_efficiency", "telecom", "treasury"]},
                 headers=_h(pa_token))


def test_set_menus_persists_for_non_pa_user(pa_token):
    users = requests.get(f"{BASE}/erp-agents/admin/users", headers=_h(pa_token)).json()
    target = next(u for u in users if u["role"] != "product_admin")
    res = requests.put(f"{BASE}/erp-agents/admin/users/{target['id']}/menus",
                       json={"menus": ["treasury", "telecom"]}, headers=_h(pa_token))
    assert res.status_code == 200
    assert sorted(res.json()["allowed_menus"]) == ["telecom", "treasury"]
    # admin should NOT be auto-added for non-product_admin users
    assert "admin" not in res.json()["allowed_menus"]
    # Restore defaults
    requests.put(f"{BASE}/erp-agents/admin/users/{target['id']}/menus",
                 json={"menus": ["erp_agents", "finance_efficiency", "telecom", "treasury"]},
                 headers=_h(pa_token))


def test_auth_me_returns_allowed_menus(pa_token):
    r = requests.get(f"{BASE}/auth/me", headers=_h(pa_token))
    assert r.status_code == 200
    assert isinstance(r.json().get("allowed_menus"), list)
    assert "admin" in r.json()["allowed_menus"]

"""Tests for tenant agent config + per-user overrides (product_admin role)."""
import os
from urllib.parse import urljoin

import pymongo
import pytest
import requests

BASE = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/") + "/api"
MONGO = pymongo.MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


@pytest.fixture(scope="module")
def product_admin_token():
    r = requests.post(urljoin(BASE + "/", "auth/login"),
                      json={"email": "product@digitrans.partners",
                            "password": os.environ.get("PRODUCT_ADMIN_PASSWORD", "Karthikk2026$")})
    assert r.status_code == 200, r.text
    return r.json()["token"]


@pytest.fixture(scope="module")
def admin_token():
    r = requests.post(urljoin(BASE + "/", "auth/login"),
                      json={"email": "admin@digitrans.partners", "password": "admin123"})
    assert r.status_code == 200, r.text
    return r.json()["token"]


@pytest.fixture(autouse=True)
def cleanup():
    MONGO.tenant_agent_config.delete_many({"agent_key": {"$in": ["invoice-create", "custom-test-x"]}})
    MONGO.user_agent_overrides.delete_many({"agent_key": "supplier-create"})
    yield
    MONGO.tenant_agent_config.delete_many({"agent_key": {"$in": ["invoice-create", "custom-test-x"]}})
    MONGO.user_agent_overrides.delete_many({"agent_key": "supplier-create"})


def _h(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def test_tenant_config_requires_product_admin(admin_token):
    """Plain admin (not product_admin) is forbidden."""
    r = requests.get(f"{BASE}/erp-agents/tenant-config", headers=_h(admin_token))
    assert r.status_code == 403


def test_tenant_config_lists_all_baked_agents(product_admin_token):
    r = requests.get(f"{BASE}/erp-agents/tenant-config", headers=_h(product_admin_token))
    assert r.status_code == 200
    rows = r.json()
    # 23 baked-in agents currently (17 core + 6 finance_efficiency)
    assert len(rows) >= 20
    sample = next(r for r in rows if r["agent_key"] == "invoice-create")
    assert sample["effective"]["enabled"] is True
    assert sample["effective"]["is_custom"] is False
    assert sample["override"] is None
    assert sample["baked_in_default"]["method"] == "POST"


def test_disable_baked_agent_hides_it_from_non_admin_catalog(product_admin_token, admin_token):
    # product_admin disables invoice-create for the tenant
    r = requests.put(f"{BASE}/erp-agents/tenant-config/invoice-create",
                     json={"enabled": False, "display_name": "Custom Invoice Name"},
                     headers=_h(product_admin_token))
    assert r.status_code == 200
    assert r.json()["effective"]["enabled"] is False
    assert r.json()["effective"]["name"] == "Custom Invoice Name"

    # Plain admin (non-product-admin) should no longer see it in catalog
    cat = requests.get(f"{BASE}/erp-agents/catalog", headers=_h(admin_token)).json()
    core_keys = [a["key"] for a in cat.get("core", [])]
    assert "invoice-create" not in core_keys

    # product_admin still sees it
    cat2 = requests.get(f"{BASE}/erp-agents/catalog", headers=_h(product_admin_token)).json()
    pa_keys = [a["key"] for a in cat2.get("core", [])]
    assert "invoice-create" in pa_keys


def test_disabled_agent_run_is_forbidden_for_non_admin(product_admin_token, admin_token):
    requests.put(f"{BASE}/erp-agents/tenant-config/invoice-create",
                 json={"enabled": False}, headers=_h(product_admin_token))
    r = requests.post(f"{BASE}/erp-agents/invoice-create/run",
                      json={"prompt": "make an invoice"}, headers=_h(admin_token))
    assert r.status_code == 403


def test_create_custom_agent(product_admin_token, admin_token):
    body = {
        "agent_key": "custom-test-x", "method": "GET",
        "oracle_path": "/fscmRestApi/resources/11.13.18.05/items",
        "display_name": "Custom Test X",
        "required_hint": "Build a q for items",
        "category": "core", "hint": "e.g. list items", "enabled": True,
    }
    r = requests.post(f"{BASE}/erp-agents/tenant-config",
                      json=body, headers=_h(product_admin_token))
    assert r.status_code == 200, r.text
    assert r.json()["effective"]["is_custom"] is True

    # It now appears in the regular admin's catalog (because enabled=True)
    cat = requests.get(f"{BASE}/erp-agents/catalog", headers=_h(admin_token)).json()
    assert any(a["key"] == "custom-test-x" for a in cat.get("core", []))


def test_custom_agent_key_collision_rejected(product_admin_token):
    body = {
        "agent_key": "invoice-create", "method": "POST",
        "oracle_path": "/foo", "display_name": "X",
    }
    r = requests.post(f"{BASE}/erp-agents/tenant-config",
                      json=body, headers=_h(product_admin_token))
    assert r.status_code == 409


def test_custom_agent_key_format_validated(product_admin_token):
    r = requests.post(f"{BASE}/erp-agents/tenant-config",
                      json={"agent_key": "Bad Key!", "method": "GET",
                            "oracle_path": "/x", "display_name": "X"},
                      headers=_h(product_admin_token))
    assert r.status_code == 400


def test_delete_tenant_config_reverts_baked_to_default(product_admin_token):
    # Override + delete should revert to baked-in defaults
    requests.put(f"{BASE}/erp-agents/tenant-config/invoice-create",
                 json={"enabled": False, "display_name": "X"},
                 headers=_h(product_admin_token))
    r = requests.delete(f"{BASE}/erp-agents/tenant-config/invoice-create",
                        headers=_h(product_admin_token))
    assert r.status_code == 200
    # Now effective name should be the baked-in one again
    rows = requests.get(f"{BASE}/erp-agents/tenant-config",
                        headers=_h(product_admin_token)).json()
    row = next(r for r in rows if r["agent_key"] == "invoice-create")
    assert row["effective"]["name"] == "Invoice Creation"
    assert row["override"] is None


def test_list_tenant_users(product_admin_token):
    r = requests.get(f"{BASE}/erp-agents/admin/users", headers=_h(product_admin_token))
    assert r.status_code == 200
    users = r.json()
    emails = [u["email"] for u in users]
    assert "admin@digitrans.partners" in emails
    assert "product@digitrans.partners" in emails


def test_user_agent_override_disables_for_that_user(product_admin_token, admin_token):
    # Find admin user id
    users = requests.get(f"{BASE}/erp-agents/admin/users",
                        headers=_h(product_admin_token)).json()
    admin_user = next(u for u in users if u["email"] == "admin@digitrans.partners")
    # product_admin disables supplier-create for the admin user only
    r = requests.put(
        f"{BASE}/erp-agents/admin/users/{admin_user['id']}/agent-overrides/supplier-create",
        json={"enabled": False}, headers=_h(product_admin_token),
    )
    assert r.status_code == 200
    # admin's catalog should no longer include supplier-create
    cat = requests.get(f"{BASE}/erp-agents/catalog", headers=_h(admin_token)).json()
    assert not any(a["key"] == "supplier-create" for a in cat.get("core", []))
    # Run is blocked too
    rr = requests.post(f"{BASE}/erp-agents/supplier-create/run",
                       json={"prompt": "create a supplier"}, headers=_h(admin_token))
    assert rr.status_code == 403


def test_unknown_baked_key_returns_404_on_put(product_admin_token):
    r = requests.put(f"{BASE}/erp-agents/tenant-config/not-a-real-key",
                     json={"enabled": False}, headers=_h(product_admin_token))
    assert r.status_code == 404

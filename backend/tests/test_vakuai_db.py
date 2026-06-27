"""Tests for the Vakuai Database Explorer endpoints."""
import os
from urllib.parse import urljoin

import pytest
import requests

BASE = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/") + "/api"


@pytest.fixture(scope="module")
def pa_token():
    r = requests.post(urljoin(BASE + "/", "auth/login"),
                      json={"email": "product@digitrans.partners",
                            "password": os.environ.get("PRODUCT_ADMIN_PASSWORD", "Karthikk2026$")})
    return r.json()["token"]


@pytest.fixture(scope="module")
def admin_token():
    r = requests.post(urljoin(BASE + "/", "auth/login"),
                      json={"email": "admin@digitrans.partners", "password": "admin123"})
    return r.json()["token"]


def _h(t):
    return {"Authorization": f"Bearer {t}"}


def test_list_collections_groups_and_counts(pa_token):
    r = requests.get(f"{BASE}/vakuai-db/collections", headers=_h(pa_token))
    assert r.status_code == 200
    data = r.json()
    assert data["is_product_admin"] is True
    assert isinstance(data["collections"], list)
    assert len(data["collections"]) >= 20
    names = {c["name"] for c in data["collections"]}
    # Hidden collections must not leak
    assert "erp_attachments" not in names
    assert "lookup_cache" not in names
    # Common collections grouped correctly
    erp = [c for c in data["collections"] if c["name"] == "erp_records"][0]
    assert erp["group"] == "ERP Agents"
    assert erp["total_rows"] >= 0


def test_tenants_list_pa_only(pa_token, admin_token):
    r = requests.get(f"{BASE}/vakuai-db/tenants", headers=_h(pa_token))
    assert r.status_code == 200
    assert "co:vakuai" in r.json()["tenants"]
    r2 = requests.get(f"{BASE}/vakuai-db/tenants", headers=_h(admin_token))
    assert r2.status_code == 403


def test_rows_endpoint_tenant_scoped(pa_token):
    # erp_records is tenant_id-tagged; default scope is product_admin's own tenant
    r = requests.get(f"{BASE}/vakuai-db/collections/erp_records/rows?limit=5",
                     headers=_h(pa_token))
    assert r.status_code == 200
    body = r.json()
    assert body["tenant_id"] == "co:vakuai"
    for row in body["rows"]:
        # Every returned row must belong to the asked tenant
        assert row.get("tenant_id") == "co:vakuai"


def test_rows_unknown_collection_404(pa_token):
    r = requests.get(f"{BASE}/vakuai-db/collections/doesnt_exist/rows",
                     headers=_h(pa_token))
    assert r.status_code == 404


def test_schema_endpoint(pa_token):
    r = requests.get(f"{BASE}/vakuai-db/collections/erp_records/schema",
                     headers=_h(pa_token))
    assert r.status_code == 200
    fields = r.json()["fields"]
    assert "agent_key" in fields
    assert "tenant_id" in fields


def test_non_pa_cannot_override_tenant(admin_token):
    """Non-product_admin callers must NOT be able to view other tenants by
    passing ?tenant_id=. The filter is forced to their own tenant."""
    r = requests.get(f"{BASE}/vakuai-db/collections/erp_records/rows?tenant_id=co:somecorp",
                     headers=_h(admin_token))
    assert r.status_code == 200
    body = r.json()
    # admin's tenant is co:vakuai — filter must have been forced back
    for row in body["rows"]:
        assert row.get("tenant_id") == "co:vakuai"

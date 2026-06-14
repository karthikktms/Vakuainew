"""Tests for the per-agent wizard: agent-fields schema, lookups, recent-values,
and the ``needs_input`` flow on /run."""
import os
from urllib.parse import urljoin

import pymongo
import pytest
import requests

BASE = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/") + "/api"
MONGO = pymongo.MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


@pytest.fixture(scope="module")
def admin_token():
    r = requests.post(urljoin(BASE + "/", "auth/login"),
                      json={"email": "admin@digitrans.partners", "password": "admin123"})
    assert r.status_code == 200, r.text
    return r.json()["token"]


@pytest.fixture(scope="module")
def admin_id(admin_token):
    r = requests.get(urljoin(BASE + "/", "auth/me"),
                     headers={"Authorization": f"Bearer {admin_token}"})
    return r.json()["id"]


@pytest.fixture(autouse=True)
def reset_recents(admin_id):
    MONGO.user_recent_values.delete_many({"user_id": admin_id, "field_name": {"$in": ["business_unit", "currency"]}})
    yield
    MONGO.user_recent_values.delete_many({"user_id": admin_id, "field_name": {"$in": ["business_unit", "currency"]}})


def _h(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def test_agent_fields_invoice_create_returns_schema(admin_token):
    r = requests.get(f"{BASE}/erp-agents/agent-fields/invoice-create", headers=_h(admin_token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["agent_name"] == "Invoice Creation"
    names = [f["name"] for f in body["fields"]]
    for required in ["supplier", "business_unit", "currency", "invoice_amount",
                     "invoice_number", "invoice_date"]:
        assert required in names, f"Missing: {required}"
    supplier = next(f for f in body["fields"] if f["name"] == "supplier")
    assert supplier["lookup"] == "suppliers"
    assert supplier["required"] is True
    # Lookup specs include the create_agent link for suppliers
    assert body["lookup_specs"]["suppliers"]["create_agent"] == "supplier-create"


def test_agent_fields_all_23_agents_present(admin_token):
    """Every baked-in agent should have a wizard schema (or at minimum an empty one)."""
    cat = requests.get(f"{BASE}/erp-agents/catalog", headers=_h(admin_token)).json()
    agent_keys = [a["key"] for a in (cat.get("core", []) + cat.get("finance_efficiency", []))]
    for k in agent_keys:
        r = requests.get(f"{BASE}/erp-agents/agent-fields/{k}", headers=_h(admin_token))
        assert r.status_code == 200, f"{k}: {r.text}"


def test_run_with_no_fields_returns_needs_input(admin_token):
    r = requests.post(f"{BASE}/erp-agents/invoice-create/run",
                      json={"prompt": "make an invoice"}, headers=_h(admin_token))
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "needs_input"
    assert isinstance(body["missing_fields"], list)
    assert "supplier" in body["missing_fields"]
    assert "invoice_amount" in body["missing_fields"]


def test_run_with_partial_fields_returns_remaining_missing(admin_token):
    r = requests.post(f"{BASE}/erp-agents/invoice-create/run",
                      json={"prompt": "x", "field_values": {
                          "supplier": "ABC Corp", "business_unit": "Vision Operations",
                          "currency": "USD",
                      }}, headers=_h(admin_token))
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "needs_input"
    assert "supplier" not in body["missing_fields"]
    assert "invoice_amount" in body["missing_fields"]


def test_run_with_all_fields_persists_recent_values(admin_token, admin_id):
    r = requests.post(f"{BASE}/erp-agents/invoice-create/run",
                      json={"prompt": "create", "field_values": {
                          "supplier": "ABC Corp", "business_unit": "Vision Operations",
                          "currency": "USD", "invoice_amount": "5000",
                          "invoice_number": "INV-001",
                          "invoice_date": "2026-04-15",
                      }}, headers=_h(admin_token))
    assert r.status_code == 200
    body = r.json()
    # Either Oracle accepts and we get ok/oracle_error, OR LLM fails — but not needs_input.
    assert body["status"] != "needs_input", body
    # business_unit + currency must now be in user's recent values
    rec_bu = requests.get(f"{BASE}/erp-agents/recent-values/business_unit", headers=_h(admin_token)).json()
    assert any(i["value"] == "Vision Operations" for i in rec_bu["items"])
    rec_cur = requests.get(f"{BASE}/erp-agents/recent-values/currency", headers=_h(admin_token)).json()
    assert any(i["value"] == "USD" for i in rec_cur["items"])


def test_lookup_unknown_key_returns_404(admin_token):
    r = requests.get(f"{BASE}/erp-agents/lookups/not-a-real-lookup", headers=_h(admin_token))
    assert r.status_code == 404


def test_lookup_currencies_returns_rows_or_unconfigured(admin_token):
    """Currencies LOV is a long-cached lookup. Either Oracle returns rows OR we get
    unconfigured/auth_error — never a 5xx."""
    r = requests.get(f"{BASE}/erp-agents/lookups/currencies?q=USD&limit=5",
                     headers=_h(admin_token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert "rows" in body
    assert "status" in body


def test_recent_values_endpoint(admin_token, admin_id):
    """Direct PUT into the DB → endpoint surfaces it."""
    MONGO.user_recent_values.replace_one(
        {"user_id": admin_id, "field_name": "business_unit"},
        {"user_id": admin_id, "field_name": "business_unit",
         "items": [{"value": "Vision Operations", "label": "Vision Operations", "used_at": "2026-04-15"}]},
        upsert=True,
    )
    r = requests.get(f"{BASE}/erp-agents/recent-values/business_unit", headers=_h(admin_token))
    assert r.status_code == 200
    items = r.json()["items"]
    assert len(items) == 1
    assert items[0]["value"] == "Vision Operations"


def test_force_run_bypasses_needs_input(admin_token):
    """force_run=true lets the LLM-only flow run even when wizard fields are blank
    (back-compat for older saved queries / power users)."""
    r = requests.post(f"{BASE}/erp-agents/invoice-create/run",
                      json={"prompt": "make an invoice for ABC, $5k, NET30",
                            "force_run": True}, headers=_h(admin_token))
    assert r.status_code == 200
    body = r.json()
    assert body["status"] != "needs_input", body


def test_field_values_with_unknown_agent_404(admin_token):
    r = requests.get(f"{BASE}/erp-agents/agent-fields/not-a-real-agent",
                     headers=_h(admin_token))
    assert r.status_code == 404

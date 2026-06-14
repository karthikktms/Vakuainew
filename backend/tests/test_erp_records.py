"""Tests for tenant-scoped ERP agent records (sub-tenancy + RAG store)."""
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
    """Tenant id used for sub-tenancy. Mirrors the server-side `_tenant_id` rule:
    company-level when present, else user.id."""
    r = requests.get(urljoin(BASE + "/", "auth/me"),
                     headers={"Authorization": f"Bearer {admin_token}"})
    u = r.json()
    company = (u.get("company") or "").strip().lower()
    return ("co:" + company) if company else u["id"]


@pytest.fixture(autouse=True)
def cleanup_records(admin_id):
    """Wipe tenant records before and after each test."""
    MONGO.erp_records.delete_many({"tenant_id": {"$in": [admin_id, "OTHER-TENANT"]}})
    yield
    MONGO.erp_records.delete_many({"tenant_id": {"$in": [admin_id, "OTHER-TENANT"]}})


def _h(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def test_records_requires_auth():
    r = requests.get(f"{BASE}/erp-agents/records")
    assert r.status_code == 401


def test_records_empty_initially(admin_token):
    r = requests.get(f"{BASE}/erp-agents/records", headers=_h(admin_token))
    assert r.status_code == 200
    assert r.json() == []


def test_invalid_agent_key_rejected(admin_token):
    r = requests.get(f"{BASE}/erp-agents/records?agent_key=nope", headers=_h(admin_token))
    assert r.status_code == 400


def test_tenant_isolation(admin_token, admin_id):
    MONGO.erp_records.insert_many([
        {"id": "rec-mine", "tenant_id": admin_id, "agent_key": "invoice-create",
         "summary": "[Invoice Creation] InvoiceNumber=INV-001", "oracle_status": 201,
         "created_at": "2026-02-01T10:00:00+00:00", "prompt": "", "parsed_payload": {}},
        {"id": "rec-other", "tenant_id": "OTHER-TENANT", "agent_key": "invoice-create",
         "summary": "[Invoice Creation] InvoiceNumber=XYZ-999", "oracle_status": 201,
         "created_at": "2026-02-01T10:00:00+00:00", "prompt": "", "parsed_payload": {}},
    ])
    rows = requests.get(f"{BASE}/erp-agents/records", headers=_h(admin_token)).json()
    ids = [r["id"] for r in rows]
    assert "rec-mine" in ids
    assert "rec-other" not in ids


def test_cross_tenant_delete_blocked(admin_token):
    MONGO.erp_records.insert_one({
        "id": "rec-other", "tenant_id": "OTHER-TENANT", "agent_key": "invoice-create",
        "summary": "x", "oracle_status": 201, "created_at": "2026-02-01T10:00:00+00:00",
        "prompt": "", "parsed_payload": {},
    })
    r = requests.delete(f"{BASE}/erp-agents/records/rec-other", headers=_h(admin_token))
    assert r.status_code == 404
    # Confirm the record is still there
    assert MONGO.erp_records.find_one({"id": "rec-other"}) is not None


def test_delete_own_record(admin_token, admin_id):
    MONGO.erp_records.insert_one({
        "id": "rec-mine", "tenant_id": admin_id, "agent_key": "invoice-create",
        "summary": "x", "oracle_status": 201, "created_at": "2026-02-01T10:00:00+00:00",
        "prompt": "", "parsed_payload": {},
    })
    r = requests.delete(f"{BASE}/erp-agents/records/rec-mine", headers=_h(admin_token))
    assert r.status_code == 200
    assert MONGO.erp_records.find_one({"id": "rec-mine"}) is None


def test_agent_key_filter(admin_token, admin_id):
    MONGO.erp_records.insert_many([
        {"id": "r1", "tenant_id": admin_id, "agent_key": "invoice-create",
         "summary": "x", "oracle_status": 201, "created_at": "2026-02-01T10:00:00+00:00",
         "prompt": "", "parsed_payload": {}},
        {"id": "r2", "tenant_id": admin_id, "agent_key": "supplier-create",
         "summary": "y", "oracle_status": 201, "created_at": "2026-02-01T10:00:00+00:00",
         "prompt": "", "parsed_payload": {}},
    ])
    rows = requests.get(f"{BASE}/erp-agents/records?agent_key=invoice-create",
                        headers=_h(admin_token)).json()
    assert len(rows) == 1
    assert rows[0]["id"] == "r1"

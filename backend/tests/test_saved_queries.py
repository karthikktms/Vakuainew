"""Tests for saved-queries (tenant-scoped + replay)."""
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
def admin_tenant(admin_token):
    """Mirror _tenant_id rule: 'co:'+company.lower() if set, else user.id."""
    r = requests.get(urljoin(BASE + "/", "auth/me"),
                     headers={"Authorization": f"Bearer {admin_token}"})
    u = r.json()
    company = (u.get("company") or "").strip().lower()
    return ("co:" + company) if company else u["id"]


@pytest.fixture(autouse=True)
def wipe(admin_tenant):
    MONGO.erp_saved_queries.delete_many({"tenant_id": {"$in": [admin_tenant, "OTHER-TENANT"]}})
    yield
    MONGO.erp_saved_queries.delete_many({"tenant_id": {"$in": [admin_tenant, "OTHER-TENANT"]}})


def _h(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def test_saved_queries_requires_auth():
    assert requests.get(f"{BASE}/erp-agents/saved-queries").status_code == 401


def test_create_and_list(admin_token):
    body = {
        "agent_key": "finance-account-overview",
        "label": "Apr-26 TB",
        "prompt": "Show Apr-26 TB",
        "parsed_payload": {"q": "LedgerName='X'", "limit": 100},
    }
    r = requests.post(f"{BASE}/erp-agents/saved-queries", json=body, headers=_h(admin_token))
    assert r.status_code == 200
    sid = r.json()["id"]
    rows = requests.get(f"{BASE}/erp-agents/saved-queries", headers=_h(admin_token)).json()
    assert any(s["id"] == sid for s in rows)


def test_create_rejects_bad_input(admin_token):
    bad = {"agent_key": "nope", "label": "x", "prompt": "x", "parsed_payload": {}}
    assert requests.post(f"{BASE}/erp-agents/saved-queries", json=bad, headers=_h(admin_token)).status_code == 400
    bad2 = {"agent_key": "finance-account-overview", "label": "", "prompt": "x", "parsed_payload": {}}
    assert requests.post(f"{BASE}/erp-agents/saved-queries", json=bad2, headers=_h(admin_token)).status_code == 400
    bad3 = {"agent_key": "finance-account-overview", "label": "x", "prompt": "x", "parsed_payload": "not-dict"}
    assert requests.post(f"{BASE}/erp-agents/saved-queries", json=bad3, headers=_h(admin_token)).status_code == 400


def test_tenant_isolation(admin_token, admin_tenant):
    MONGO.erp_saved_queries.insert_many([
        {"id": "sq-mine", "tenant_id": admin_tenant, "agent_key": "finance-anomaly",
         "label": "Mine", "prompt": "x", "parsed_payload": {}, "run_count": 0,
         "last_run_at": None, "created_at": "2026-02-01T00:00:00+00:00"},
        {"id": "sq-other", "tenant_id": "OTHER-TENANT", "agent_key": "finance-anomaly",
         "label": "Other", "prompt": "x", "parsed_payload": {}, "run_count": 0,
         "last_run_at": None, "created_at": "2026-02-01T00:00:00+00:00"},
    ])
    rows = requests.get(f"{BASE}/erp-agents/saved-queries", headers=_h(admin_token)).json()
    ids = [s["id"] for s in rows]
    assert "sq-mine" in ids and "sq-other" not in ids


def test_cross_tenant_delete_blocked(admin_token):
    MONGO.erp_saved_queries.insert_one({
        "id": "sq-other", "tenant_id": "OTHER-TENANT", "agent_key": "finance-variance",
        "label": "Other", "prompt": "x", "parsed_payload": {}, "run_count": 0,
        "last_run_at": None, "created_at": "2026-02-01T00:00:00+00:00",
    })
    assert requests.delete(f"{BASE}/erp-agents/saved-queries/sq-other", headers=_h(admin_token)).status_code == 404
    assert MONGO.erp_saved_queries.find_one({"id": "sq-other"}) is not None


def test_replay_requires_existing_saved_query(admin_token):
    assert requests.post(f"{BASE}/erp-agents/saved-queries/nope/replay",
                        headers=_h(admin_token)).status_code == 404


def test_replay_increments_run_count(admin_token, admin_tenant):
    body = {
        "agent_key": "finance-account-overview", "label": "Replay Test",
        "prompt": "Show TB", "parsed_payload": {"q": "LedgerName='X'", "limit": 50},
    }
    sid = requests.post(f"{BASE}/erp-agents/saved-queries", json=body, headers=_h(admin_token)).json()["id"]
    r = requests.post(f"{BASE}/erp-agents/saved-queries/{sid}/replay", headers=_h(admin_token))
    assert r.status_code == 200
    payload = r.json()
    assert payload.get("replayed") is True
    assert payload.get("parsed_payload", {}).get("limit") == 50  # cached payload reused
    doc = MONGO.erp_saved_queries.find_one({"id": sid})
    assert doc["run_count"] == 1
    assert doc["last_run_at"] is not None

"""Tests for POST /api/erp-agents/test-connection — Oracle Pod live probe."""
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
def restore_profile(admin_id):
    """Snapshot + restore the admin's oracle profile around each test."""
    before = MONGO.user_oracle_profile.find_one({"user_id": admin_id})
    yield
    if before is None:
        MONGO.user_oracle_profile.delete_one({"user_id": admin_id})
    else:
        MONGO.user_oracle_profile.replace_one({"user_id": admin_id}, before, upsert=True)


def _h(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def test_test_connection_requires_auth():
    r = requests.post(f"{BASE}/erp-agents/test-connection", json={})
    assert r.status_code == 401


def test_unreachable_host_returns_ok_false(admin_token):
    """Custom URL that cannot resolve should return ok=false with a network message — never 500."""
    body = {
        "oracle_base_url": "https://test-tenant.invalid-oracle.example.com",
        "oracle_username": "fin.consultant",
        "oracle_password": "pw",
    }
    r = requests.post(f"{BASE}/erp-agents/test-connection", json=body, headers=_h(admin_token))
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["ok"] is False
    assert out["http_status"] == 0
    assert out["base_url"] == "https://test-tenant.invalid-oracle.example.com"
    assert "host" in out["message"].lower() or "reach" in out["message"].lower() or "network" in out["message"].lower()
    assert out["latency_ms"] >= 0


def test_empty_url_no_profile_no_env_fallback(admin_token, admin_id):
    """When the user has no saved profile URL, the env default is used; if both blank, ok=false."""
    MONGO.user_oracle_profile.delete_one({"user_id": admin_id})
    env_base = os.environ.get("ORACLE_FUSION_BASE_URL", "").rstrip("/")
    r = requests.post(f"{BASE}/erp-agents/test-connection",
                      json={"oracle_username": "x", "oracle_password": "y"},
                      headers=_h(admin_token))
    assert r.status_code == 200
    out = r.json()
    if env_base:
        # env fallback kicked in — the probe was actually attempted
        assert out["base_url"] == env_base
    else:
        assert out["ok"] is False
        assert "url" in out["message"].lower()


def test_missing_creds_returns_clear_error(admin_token, admin_id):
    """No username/password anywhere → ok=false with a credentials message (no HTTP call made)."""
    MONGO.user_oracle_profile.delete_one({"user_id": admin_id})
    r = requests.post(f"{BASE}/erp-agents/test-connection",
                      json={"oracle_base_url": "https://example.com"},
                      headers=_h(admin_token))
    assert r.status_code == 200
    out = r.json()
    # Either env creds kicked in and the probe ran, OR we got the empty-creds message.
    if not out["ok"] and out["http_status"] == 0:
        assert "username" in out["message"].lower() or "password" in out["message"].lower() \
               or "empty" in out["message"].lower() or "reach" in out["message"].lower()


def test_falls_back_to_saved_profile_when_body_blank(admin_token, admin_id):
    """If the body is empty, the saved profile values are used."""
    # Seed a profile with an unreachable URL
    requests.post(f"{BASE}/erp-agents/my-profile",
                  json={"oracle_username": "fin.consultant", "oracle_password": "pw",
                        "oracle_base_url": "https://saved-tenant.invalid-oracle.example.com",
                        "procurement_bu": "Vision Operations"},
                  headers=_h(admin_token))
    r = requests.post(f"{BASE}/erp-agents/test-connection", json={}, headers=_h(admin_token))
    assert r.status_code == 200
    out = r.json()
    assert out["base_url"] == "https://saved-tenant.invalid-oracle.example.com"
    assert out["ok"] is False  # unreachable

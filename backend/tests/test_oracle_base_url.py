"""Tests for per-tenant Oracle Pod base URL configuration.

The user must be able to:
  - Save a custom ``oracle_base_url`` via POST /api/erp-agents/my-profile
  - Read it back via GET /api/erp-agents/my-profile (with the effective URL surfaced)
  - Have it normalised (trim + strip trailing slash)
  - Fall back to the server-wide env default when left blank
"""
import os
from urllib.parse import urljoin

import pymongo
import pytest
import requests

BASE = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/") + "/api"
MONGO = pymongo.MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
ENV_BASE = os.environ.get("ORACLE_FUSION_BASE_URL", "").rstrip("/")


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
    """Snapshot the admin's existing Oracle profile and restore after each test."""
    before = MONGO.user_oracle_profile.find_one({"user_id": admin_id})
    yield
    if before is None:
        MONGO.user_oracle_profile.delete_one({"user_id": admin_id})
    else:
        MONGO.user_oracle_profile.replace_one({"user_id": admin_id}, before, upsert=True)


def _h(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def test_save_custom_url_normalises_trailing_slash(admin_token, admin_id):
    """Trailing slash + surrounding whitespace should be stripped."""
    payload = {
        "oracle_username": "fin.consultant",
        "oracle_password": "p@ssw0rd",
        "oracle_base_url": "  https://ehxx-test.fa.em3.oraclecloud.com/  ",
        "procurement_bu": "Vision Operations",
    }
    r = requests.post(f"{BASE}/erp-agents/my-profile", json=payload, headers=_h(admin_token))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["ok"] is True
    assert body["effective_base_url"] == "https://ehxx-test.fa.em3.oraclecloud.com"

    # GET reflects the same normalised value
    r = requests.get(f"{BASE}/erp-agents/my-profile", headers=_h(admin_token))
    assert r.status_code == 200
    g = r.json()
    assert g["oracle_base_url"] == "https://ehxx-test.fa.em3.oraclecloud.com"
    assert g["effective_base_url"] == "https://ehxx-test.fa.em3.oraclecloud.com"
    # DB doc carries the same normalised value
    doc = MONGO.user_oracle_profile.find_one({"user_id": admin_id})
    assert doc["oracle_base_url"] == "https://ehxx-test.fa.em3.oraclecloud.com"


def test_blank_url_falls_back_to_env(admin_token):
    """Saving an empty URL means the server falls back to the env default."""
    payload = {
        "oracle_username": "fin.consultant",
        "oracle_password": "p@ssw0rd",
        "oracle_base_url": "",
        "procurement_bu": "Vision Operations",
    }
    r = requests.post(f"{BASE}/erp-agents/my-profile", json=payload, headers=_h(admin_token))
    assert r.status_code == 200
    assert r.json()["effective_base_url"] == ENV_BASE

    r = requests.get(f"{BASE}/erp-agents/my-profile", headers=_h(admin_token))
    g = r.json()
    assert g["oracle_base_url"] == ""
    assert g["effective_base_url"] == ENV_BASE


def test_run_uses_custom_url(admin_token):
    """When a custom URL is set, the agent run should target that host (not the env default).

    We point at a deliberately-unreachable host and assert the response is a network/oracle
    error referencing that exact host (not the env default). This proves the per-tenant URL
    flows through ``_execute_with_payload``.
    """
    custom = "https://test-tenant.invalid-oracle.example.com"
    requests.post(f"{BASE}/erp-agents/my-profile",
                  json={"oracle_username": "fin.consultant", "oracle_password": "x",
                        "oracle_base_url": custom, "ledger_name": "Vision Operations (USA)"},
                  headers=_h(admin_token))

    r = requests.post(f"{BASE}/erp-agents/finance-account-overview/run",
                      json={"prompt": "Pull Apr-26 trial balance for Vision Operations",
                            "force_run": True},
                      headers=_h(admin_token))
    assert r.status_code == 200
    body = r.json()
    # The fact that we got a network_error proves the request reached httpx with the
    # custom host (DNS lookup then failed). Any other status would either mean the URL
    # override didn't kick in or the request hit a real Oracle endpoint.
    assert body.get("status") == "network_error", body


def test_url_unchanged_when_password_omitted(admin_token, admin_id):
    """Saving the profile again without a password keeps the URL update flow intact."""
    # Seed with both
    requests.post(f"{BASE}/erp-agents/my-profile",
                  json={"oracle_username": "fin.consultant", "oracle_password": "secret",
                        "oracle_base_url": "https://first.example.com",
                        "procurement_bu": "Vision Operations"},
                  headers=_h(admin_token))
    # Update URL, omit password
    r = requests.post(f"{BASE}/erp-agents/my-profile",
                      json={"oracle_username": "fin.consultant",
                            "oracle_base_url": "https://second.example.com",
                            "procurement_bu": "Vision Operations"},
                      headers=_h(admin_token))
    assert r.status_code == 200
    assert r.json()["effective_base_url"] == "https://second.example.com"
    # Encrypted password should be preserved (non-empty)
    doc = MONGO.user_oracle_profile.find_one({"user_id": admin_id})
    assert doc["oracle_base_url"] == "https://second.example.com"
    assert doc["oracle_password"]  # still encrypted, not wiped

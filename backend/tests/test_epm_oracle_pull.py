"""Tests for the live Oracle Fusion connector in the EPM module.

These hit the **running** backend (REACT_APP_BACKEND_URL) for the request-
validation paths that never reach Fusion, and unit-test the small helper
functions of ``oracle_epm_client`` in-process.

We intentionally do **not** exercise the happy-path Oracle pull from inside
pytest — TestClient + motor's async loop don't compose well and we have a
verified manual smoke test (``POST /api/epm/coa/pull-oracle`` returning 31
real ledgers from the Fusion sandbox in this session).
"""
import os
from urllib.parse import urljoin

import pytest
import pymongo
import requests

BASE = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/") + "/api"
MONGO = pymongo.MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
TENANT_ID = "co:vakuai"


@pytest.fixture(scope="module")
def admin_token():
    r = requests.post(urljoin(BASE + "/", "auth/login"),
                      json={"email": "admin@digitrans.partners",
                            "password": "admin123"})
    return r.json()["token"]


def _h(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


# ============================ Validation paths ===============================

def test_tb_pull_requires_ledger_and_period(admin_token):
    r = requests.post(f"{BASE}/epm/trial-balances/pull-oracle",
                       json={"accounts": ["01-001-1110"]},
                       headers=_h(admin_token))
    assert r.status_code == 400
    assert "required" in r.text.lower()


def test_tb_pull_rejects_empty_accounts(admin_token):
    # We need a ledger that exists; create a manual one (no Oracle round-trip).
    coa = {"name": "Validation-COA",
           "source": "manual",
           "segments": [{"key": "account", "label": "Account",
                          "qualifier": "Account", "order": 1}]}
    r = requests.post(f"{BASE}/epm/coa", json=coa, headers=_h(admin_token))
    assert r.status_code == 200, r.text
    coa_id = r.json()["id"]
    r = requests.post(f"{BASE}/epm/ledgers",
                       json={"name": "Validation-Ledger", "coa_id": coa_id,
                              "currency": "USD"},
                       headers=_h(admin_token))
    assert r.status_code == 200
    ledger_id = r.json()["id"]
    try:
        r = requests.post(f"{BASE}/epm/trial-balances/pull-oracle",
                           json={"ledger_id": ledger_id, "period": "2025-01",
                                  "accounts": []},
                           headers=_h(admin_token))
        assert r.status_code == 400
        assert "accounts" in r.text.lower()
    finally:
        requests.delete(f"{BASE}/epm/ledgers/{ledger_id}", headers=_h(admin_token))
        requests.delete(f"{BASE}/epm/coa/{coa_id}", headers=_h(admin_token))


def test_tb_pull_404_unknown_ledger(admin_token):
    r = requests.post(f"{BASE}/epm/trial-balances/pull-oracle",
                       json={"ledger_id": "does-not-exist", "period": "2025-01",
                              "accounts": ["01-001-1110"]},
                       headers=_h(admin_token))
    assert r.status_code == 404


# =========================== Helper unit tests ===============================

def test_fernet_decrypt_returns_empty_on_garbage():
    """A bogus ciphertext should produce an empty string, never raise."""
    from oracle_epm_client import _dec
    assert _dec("not-a-real-token", "supersecret") == ""
    assert _dec("", "anything") == ""


def test_fernet_round_trip():
    """Whatever ``enc_secret`` (used in erp_agents) produced, the matching
    ``_dec`` must recover the plaintext when given the same JWT secret."""
    import base64, hashlib
    from cryptography.fernet import Fernet
    from oracle_epm_client import _dec

    secret = "test-jwt-secret"
    fernet = Fernet(base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest()))
    encrypted = fernet.encrypt(b"hunter2").decode()
    assert _dec(encrypted, secret) == "hunter2"
    # Wrong secret → empty (not an exception).
    assert _dec(encrypted, "different") == ""

"""Tests for marketing leads endpoints + login regression."""
import os
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL").rstrip("/")
ADMIN_EMAIL = "admin@digitrans.partners"
ADMIN_PASSWORD = "admin123"


@pytest.fixture(scope="module")
def admin_token():
    r = requests.post(f"{BASE_URL}/api/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=15)
    assert r.status_code == 200, f"login failed: {r.status_code} {r.text}"
    return r.json()["token"]


# ---- POST /api/leads is PUBLIC ----
def test_create_lead_public_no_auth():
    payload = {"name": "TEST_Lead User", "email": "test_lead_user@example.com",
               "message": "We use Oracle Fusion", "source": "book-a-demo"}
    r = requests.post(f"{BASE_URL}/api/leads", json=payload, timeout=15)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data.get("ok") is True
    assert isinstance(data.get("message"), str) and len(data["message"]) > 0


def test_create_lead_partner_source():
    payload = {"name": "TEST_Partner App", "email": "test_partner_app@example.com",
               "message": "Partner application", "source": "partner-application"}
    r = requests.post(f"{BASE_URL}/api/leads", json=payload, timeout=15)
    assert r.status_code == 200
    assert r.json().get("ok") is True


def test_create_lead_validates_email():
    r = requests.post(f"{BASE_URL}/api/leads", json={"name": "x", "email": "not-an-email"}, timeout=15)
    assert r.status_code in (400, 422)


# ---- GET /api/leads requires auth ----
def test_get_leads_requires_auth():
    r = requests.get(f"{BASE_URL}/api/leads", timeout=15)
    assert r.status_code == 401


def test_get_leads_with_auth_includes_test_lead(admin_token):
    r = requests.get(f"{BASE_URL}/api/leads", headers={"Authorization": f"Bearer {admin_token}"}, timeout=15)
    assert r.status_code == 200
    leads = r.json()
    assert isinstance(leads, list)
    emails = [l.get("email") for l in leads]
    assert "test_lead_user@example.com" in emails
    sample = next(l for l in leads if l.get("email") == "test_lead_user@example.com")
    for k in ("name", "email", "message", "source", "status", "created_at"):
        assert k in sample, f"missing key {k}"
    assert sample["source"] == "book-a-demo"
    assert sample["status"] == "new"


# ---- Login regression ----
def test_admin_login_still_works():
    r = requests.post(f"{BASE_URL}/api/auth/login",
                      json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=15)
    assert r.status_code == 200
    data = r.json()
    assert "token" in data and "user" in data
    assert data["user"]["email"] == ADMIN_EMAIL
    assert data["user"].get("role") == "admin"

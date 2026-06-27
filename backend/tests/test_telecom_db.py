"""Tests for the DB-backed Telecom endpoints."""
import os
import sys
import requests

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

BASE = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/") + "/api"


def _login(email="product@digitrans.partners",
           password=os.environ.get("PRODUCT_ADMIN_PASSWORD", "Karthikk2026$")):
    r = requests.post(f"{BASE}/auth/login", json={"email": email, "password": password}, timeout=10)
    return r.json()["token"]


def _auth(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


def test_finance_bss_seeds_on_first_read():
    """First GET must return data even for a tenant with no rows yet."""
    token = _login()
    r = requests.get(f"{BASE}/telecom/finance-bss/kpis", headers=_auth(token), timeout=10)
    assert r.status_code == 200
    body = r.json()
    assert body["kpis"] and len(body["kpis"]) >= 1
    assert body["source"] in ("seeded", "live")
    assert "as_of" in body


def test_put_replaces_tenant_data_and_marks_live():
    """PUT lets an admin replace the tenant's payload, future GETs see source=live."""
    token = _login()
    payload = {
        "kpis": [{"label": "ARPU TEST", "value": "AED 1", "delta": "+1%"}],
        "join_breakdown": [],
        "sources_connected": ["Pytest"],
    }
    r = requests.put(f"{BASE}/telecom/finance_bss", headers=_auth(token), json=payload, timeout=10)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["source"] == "live"
    # Round-trip
    r2 = requests.get(f"{BASE}/telecom/finance-bss/kpis", headers=_auth(token), timeout=10)
    assert r2.status_code == 200
    body2 = r2.json()
    assert body2["source"] == "live"
    assert body2["kpis"][0]["label"] == "ARPU TEST"


def test_put_unknown_dataset_returns_404():
    token = _login()
    r = requests.put(f"{BASE}/telecom/notreal", headers=_auth(token), json={"kpis": []}, timeout=10)
    assert r.status_code == 404
    assert "unknown dataset" in r.json()["detail"].lower()


def test_put_empty_payload_returns_400():
    token = _login()
    r = requests.put(f"{BASE}/telecom/spectrum", headers=_auth(token), json={"junk": 1}, timeout=10)
    assert r.status_code == 400
    assert "must include" in r.json()["detail"].lower()


def test_get_all_four_endpoints():
    token = _login()
    for path in ("finance-bss/kpis", "revenue-assurance/alerts",
                 "spectrum/licences", "slicing/billing"):
        r = requests.get(f"{BASE}/telecom/{path}", headers=_auth(token), timeout=10)
        assert r.status_code == 200, f"{path}: {r.text}"
        body = r.json()
        assert "source" in body and "as_of" in body

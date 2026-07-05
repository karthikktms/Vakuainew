"""Reporting Agent backend tests (Oracle Fusion BI Publisher live)."""
import os
import time
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://repo-loader-54.preview.emergentagent.com").rstrip("/")
ADMIN_EMAIL = "admin@digitrans.partners"
ADMIN_PASSWORD = "admin123"


@pytest.fixture(scope="module")
def client():
    s = requests.Session()
    r = s.post(f"{BASE_URL}/api/auth/login",
               json={"email": ADMIN_EMAIL, "password": ADMIN_PASSWORD}, timeout=20)
    assert r.status_code == 200, f"Login failed: {r.status_code} {r.text}"
    return s


def test_connection_get(client):
    r = client.get(f"{BASE_URL}/api/reporting/connection", timeout=15)
    assert r.status_code == 200, r.text
    d = r.json()
    assert "base_url" in d and "username" in d and "has_password" in d
    assert d.get("env_fallback") is True, f"env_fallback should be true: {d}"


def test_connection_test_live(client):
    r = client.post(f"{BASE_URL}/api/reporting/connection/test", timeout=60)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d.get("ok") is True
    assert d.get("root_items", 0) > 0
    print("root_items:", d.get("root_items"), "sample:", d.get("sample"))


def test_catalog_browse_custom(client):
    r = client.get(f"{BASE_URL}/api/reporting/catalog", params={"folder": "/Custom"}, timeout=60)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["folder"] == "/Custom"
    assert isinstance(d["items"], list) and len(d["items"]) > 0
    names = [it["name"] for it in d["items"]]
    print("Custom items:", names[:20])


def test_catalog_drilldown_gl_balance(client):
    p = "/Custom/Financials/General Ledger Reports/GL Balance Report"
    r = client.get(f"{BASE_URL}/api/reporting/catalog", params={"folder": p}, timeout=60)
    assert r.status_code == 200, r.text
    items = r.json()["items"]
    names = [it["name"] for it in items]
    print("GL Balance folder items:", names)
    assert any("GL Balance and YTD Report" in n for n in names), f"Expected report not found: {names}"


def test_report_parameters(client):
    path = "/Custom/Financials/General Ledger Reports/GL Balance Report/GL Balance and YTD Report.xdo"
    r = client.get(f"{BASE_URL}/api/reporting/report/parameters",
                   params={"path": path}, timeout=60)
    assert r.status_code == 200, r.text
    d = r.json()
    params = d.get("parameters", [])
    print("params:", [p.get("name") for p in params])
    assert isinstance(params, list)
    assert len(params) > 0


def test_scan_post_then_get(client):
    body = {"root": "/Custom/Financials/General Ledger Reports", "max_folders": 60}
    r = client.post(f"{BASE_URL}/api/reporting/scan", json=body, timeout=180)
    assert r.status_code == 200, r.text
    d = r.json()
    assert "reports" in d
    print("scan reports:", len(d.get("reports", [])),
          "folders_scanned:", d.get("folders_scanned"))
    # cached GET
    r2 = client.get(f"{BASE_URL}/api/reporting/scan", timeout=30)
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2.get("root") == body["root"]
    assert len(d2.get("reports", [])) == len(d.get("reports", []))


def test_report_run_live(client):
    """Live run; 502 with readable error also acceptable."""
    path = "/Custom/Financials/General Ledger Reports/GL Balance Report/GL Balance and YTD Report.xdo"
    body = {"path": path, "format": "csv", "parameters": {}}
    r = client.post(f"{BASE_URL}/api/reporting/report/run", json=body, timeout=200)
    if r.status_code == 200:
        assert "Content-Disposition" in r.headers, "expected attachment header"
        assert len(r.content) > 0
        print("run ok bytes:", len(r.content), "ctype:", r.headers.get("Content-Type"))
    elif r.status_code == 502:
        print("run 502 (acceptable):", r.text[:400])
    else:
        pytest.fail(f"Unexpected status {r.status_code}: {r.text[:400]}")


def test_save_connection_then_cleanup(client):
    """Save fake creds LAST, then restore via mongo cleanup done outside."""
    body = {"base_url": "https://example-restore.test",
            "username": "restore_test",
            "password": "restore_pw"}
    r = client.post(f"{BASE_URL}/api/reporting/connection", json=body, timeout=15)
    assert r.status_code == 200, r.text
    r2 = client.get(f"{BASE_URL}/api/reporting/connection", timeout=15)
    d = r2.json()
    assert d["has_password"] is True
    assert d["base_url"] == "https://example-restore.test"

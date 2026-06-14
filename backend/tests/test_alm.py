"""
Asset Lifecycle Management (ALM) backend tests.
Covers: products, sites, locations, procurement plans + generate-pr,
receipts (auto asset creation), assets enrichment, movements,
capitalizations, maintenance (open/complete), retirements (gain/loss),
summary endpoint, and auth requirement.
"""
import os
import time
import uuid
import requests
import pytest

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "").rstrip("/")
if not BASE_URL:
    # Fallback to frontend .env when running locally
    try:
        with open("/app/frontend/.env") as f:
            for line in f:
                if line.startswith("REACT_APP_BACKEND_URL="):
                    BASE_URL = line.split("=", 1)[1].strip().rstrip("/")
    except Exception:
        pass

assert BASE_URL, "REACT_APP_BACKEND_URL not set"
API = f"{BASE_URL}/api"

ADMIN_EMAIL = "admin@digitrans.partners"
ADMIN_PASS = "admin123"

# A unique suffix per pytest invocation so reruns don't collide on unique fields
SUFFIX = uuid.uuid4().hex[:8].upper()


@pytest.fixture(scope="session")
def token():
    r = requests.post(f"{API}/auth/login", json={"email": ADMIN_EMAIL, "password": ADMIN_PASS}, timeout=15)
    assert r.status_code == 200, f"Login failed: {r.status_code} {r.text}"
    tok = r.json().get("access_token") or r.json().get("token")
    assert tok, f"No token in login response: {r.json()}"
    return tok


@pytest.fixture(scope="session")
def client(token):
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    return s


# ---------- shared resources (created once, reused) ----------
@pytest.fixture(scope="session")
def product_id(client):
    code = f"TEST-SW-{SUFFIX}"
    r = client.post(f"{API}/alm/products", json={"code": code, "name": "TEST 24-port switch"}, timeout=15)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["code"] == code
    assert data["name"] == "TEST 24-port switch"
    assert "id" in data
    return data["id"]


@pytest.fixture(scope="session")
def site_id(client):
    sn = f"TST-SITE-{SUFFIX}"
    r = client.post(f"{API}/alm/sites", json={"site_number": sn, "name": "TEST Site"}, timeout=15)
    assert r.status_code == 200, r.text
    return r.json()["id"]


@pytest.fixture(scope="session")
def location_id(client, site_id):
    code = f"TLOC-{SUFFIX}"
    r = client.post(
        f"{API}/alm/locations",
        json={"code": code, "name": "TEST Warehouse", "location_type": "warehouse", "mapped_site_id": site_id},
        timeout=15,
    )
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["location_type"] == "warehouse"
    assert data["mapped_site_id"] == site_id
    return data["id"]


@pytest.fixture(scope="session")
def location_id_2(client):
    code = f"TLOC2-{SUFFIX}"
    r = client.post(
        f"{API}/alm/locations",
        json={"code": code, "name": "TEST Project Site", "location_type": "project_site"},
        timeout=15,
    )
    assert r.status_code == 200, r.text
    return r.json()["id"]


# ============ AUTH ============
class TestAuth:
    def test_alm_products_requires_auth(self):
        r = requests.get(f"{API}/alm/products", timeout=15)
        assert r.status_code in (401, 403), r.text

    def test_alm_summary_requires_auth(self):
        r = requests.get(f"{API}/alm/summary", timeout=15)
        assert r.status_code in (401, 403), r.text


# ============ PRODUCT MASTER ============
class TestProducts:
    def test_list_products_returns_list(self, client):
        r = client.get(f"{API}/alm/products", timeout=15)
        assert r.status_code == 200
        assert isinstance(r.json(), list)

    def test_create_product(self, client, product_id):
        # product_id fixture already created. Verify it's in the list.
        r = client.get(f"{API}/alm/products", timeout=15)
        assert r.status_code == 200
        ids = [p["id"] for p in r.json()]
        assert product_id in ids

    def test_duplicate_code_rejected(self, client, product_id):
        # find product
        r = client.get(f"{API}/alm/products", timeout=15)
        product = next(p for p in r.json() if p["id"] == product_id)
        r2 = client.post(f"{API}/alm/products", json={"code": product["code"], "name": "dup"}, timeout=15)
        assert r2.status_code == 400, r2.text

    def test_product_delete(self, client):
        code = f"DEL-PROD-{SUFFIX}"
        r = client.post(f"{API}/alm/products", json={"code": code, "name": "to delete"}, timeout=15)
        assert r.status_code == 200
        pid = r.json()["id"]
        d = client.delete(f"{API}/alm/products/{pid}", timeout=15)
        assert d.status_code == 200
        # Verify removed
        ls = client.get(f"{API}/alm/products", timeout=15).json()
        assert pid not in [p["id"] for p in ls]


# ============ SITE MASTER ============
class TestSites:
    def test_create_and_list(self, client, site_id):
        r = client.get(f"{API}/alm/sites", timeout=15)
        assert r.status_code == 200
        assert site_id in [s["id"] for s in r.json()]

    def test_duplicate_site_number_rejected(self, client, site_id):
        r = client.get(f"{API}/alm/sites", timeout=15)
        site = next(s for s in r.json() if s["id"] == site_id)
        r2 = client.post(f"{API}/alm/sites", json={"site_number": site["site_number"], "name": "dup"}, timeout=15)
        assert r2.status_code == 400

    def test_site_delete(self, client):
        sn = f"DEL-SITE-{SUFFIX}"
        r = client.post(f"{API}/alm/sites", json={"site_number": sn, "name": "to delete"}, timeout=15)
        sid = r.json()["id"]
        d = client.delete(f"{API}/alm/sites/{sid}", timeout=15)
        assert d.status_code == 200


# ============ LOCATION MASTER ============
class TestLocations:
    def test_create_location_with_site(self, client, location_id, site_id):
        r = client.get(f"{API}/alm/locations", timeout=15)
        assert r.status_code == 200
        loc = next((l for l in r.json() if l["id"] == location_id), None)
        assert loc is not None
        assert loc["mapped_site_id"] == site_id
        assert loc["location_type"] == "warehouse"

    def test_create_location_no_site(self, client, location_id_2):
        r = client.get(f"{API}/alm/locations", timeout=15)
        loc = next((l for l in r.json() if l["id"] == location_id_2), None)
        assert loc is not None
        assert loc.get("mapped_site_id") in (None, "")


# ============ PROCUREMENT PLAN ============
class TestProcurementPlan:
    def test_create_plan_planned_status(self, client, product_id):
        r = client.post(
            f"{API}/alm/procurement-plans",
            json={"product_id": product_id, "qty": 5, "plan_date": "2026-01-15"},
            timeout=15,
        )
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["status"] == "planned"
        assert d["product_id"] == product_id
        # store on class for later
        TestProcurementPlan.plan_id = d["id"]

    def test_generate_pr(self, client):
        pid = TestProcurementPlan.plan_id
        r = client.post(f"{API}/alm/procurement-plans/{pid}/generate-pr", timeout=15)
        assert r.status_code == 200, r.text
        body = r.json()
        assert body.get("pr_number"), body
        # Verify status changed
        ls = client.get(f"{API}/alm/procurement-plans", timeout=15).json()
        plan = next(p for p in ls if p["id"] == pid)
        assert plan["status"] == "pr_generated"
        assert plan.get("pr_number") == body["pr_number"]

    def test_create_plan_invalid_product(self, client):
        r = client.post(
            f"{API}/alm/procurement-plans",
            json={"product_id": "does-not-exist", "qty": 1, "plan_date": "2026-01-15"},
            timeout=15,
        )
        assert r.status_code == 400


# ============ RECEIPTS + AUTO ASSET CREATION ============
class TestReceipts:
    def test_receipt_with_serials_creates_assets(self, client, product_id, location_id):
        serials = [f"SN-{SUFFIX}-A", f"SN-{SUFFIX}-B", f"SN-{SUFFIX}-C"]
        r = client.post(
            f"{API}/alm/receipts",
            json={
                "po_number": f"PO-{SUFFIX}-1",
                "product_id": product_id,
                "qty_received": 3,
                "serials": serials,
                "receiving_location_id": location_id,
                "received_date": "2026-01-10",
            },
            timeout=20,
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert "assets_created" in body
        assert len(body["assets_created"]) == 3
        # tag format AST-<code>-NNNNNN
        for tag in body["assets_created"]:
            assert tag.startswith("AST-TEST-SW-"), tag
            assert len(tag.split("-")[-1]) == 6

        # Verify assets present in /alm/assets with enrichment
        assets = client.get(f"{API}/alm/assets", timeout=15).json()
        my = [a for a in assets if a.get("serial_number", "").startswith(f"SN-{SUFFIX}-")]
        assert len(my) >= 3
        for a in my[:3]:
            assert a["status"] == "in_stock"
            assert a["current_location_id"] == location_id
            assert a["product_code"]  # enriched
            assert a["product_name"]
            assert a["current_location_name"]
        TestReceipts.serial_assets = my

    def test_receipt_no_serials_creates_qty_assets(self, client, product_id, location_id):
        r = client.post(
            f"{API}/alm/receipts",
            json={
                "po_number": f"PO-{SUFFIX}-2",
                "product_id": product_id,
                "qty_received": 3,
                "serials": [],
                "receiving_location_id": location_id,
                "received_date": "2026-01-11",
            },
            timeout=20,
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert len(body["assets_created"]) == 3


# ============ MOVEMENTS ============
class TestMovements:
    def test_move_asset(self, client, location_id, location_id_2):
        # find an asset from receipts test
        assets = client.get(f"{API}/alm/assets", timeout=15).json()
        candidate = next(
            a for a in assets if a.get("serial_number", "").startswith(f"SN-{SUFFIX}-")
        )
        aid = candidate["id"]
        original_loc = candidate["current_location_id"]
        assert original_loc == location_id

        r = client.post(
            f"{API}/alm/movements",
            json={
                "asset_id": aid,
                "to_location_id": location_id_2,
                "movement_date": "2026-01-12",
                "reason": "test relocate",
            },
            timeout=15,
        )
        assert r.status_code == 200, r.text
        mv = r.json()
        # from_location_id should be auto-populated
        assert mv["from_location_id"] == original_loc
        assert mv["to_location_id"] == location_id_2

        # Verify asset's current_location_id updated
        assets2 = client.get(f"{API}/alm/assets", timeout=15).json()
        updated = next(a for a in assets2 if a["id"] == aid)
        assert updated["current_location_id"] == location_id_2
        TestMovements.moved_asset_id = aid


# ============ CAPITALIZATION ============
class TestCapitalization:
    def test_capitalize_asset(self, client):
        # Use a different asset
        assets = client.get(f"{API}/alm/assets", timeout=15).json()
        candidate = next(
            a for a in assets
            if a.get("serial_number", "").startswith(f"SN-{SUFFIX}-")
            and a.get("status") == "in_stock"
        )
        aid = candidate["id"]
        r = client.post(
            f"{API}/alm/capitalizations",
            json={
                "asset_id": aid,
                "cap_date": "2026-01-13",
                "cost": 1234.56,
                "useful_life_years": 5,
            },
            timeout=15,
        )
        assert r.status_code == 200, r.text
        assets2 = client.get(f"{API}/alm/assets", timeout=15).json()
        updated = next(a for a in assets2 if a["id"] == aid)
        assert updated["status"] == "in_service"
        assert updated["cost"] == 1234.56
        TestCapitalization.cap_asset_id = aid


# ============ MAINTENANCE ============
class TestMaintenance:
    def test_open_wo_sets_under_maintenance(self, client):
        aid = TestCapitalization.cap_asset_id
        r = client.post(
            f"{API}/alm/maintenance",
            json={
                "asset_id": aid,
                "work_order_no": f"WO-{SUFFIX}-1",
                "maintenance_type": "corrective",
                "status": "open",
                "description": "TEST",
            },
            timeout=15,
        )
        assert r.status_code == 200, r.text
        wo_id = r.json()["id"]
        assets = client.get(f"{API}/alm/assets", timeout=15).json()
        assert next(a for a in assets if a["id"] == aid)["status"] == "under_maintenance"
        TestMaintenance.wo_id = wo_id
        TestMaintenance.aid = aid

    def test_complete_wo_restores_in_service(self, client):
        r = client.post(f"{API}/alm/maintenance/{TestMaintenance.wo_id}/complete", timeout=15)
        assert r.status_code == 200
        rows = client.get(f"{API}/alm/maintenance", timeout=15).json()
        wo = next(w for w in rows if w["id"] == TestMaintenance.wo_id)
        assert wo["status"] == "completed"
        assets = client.get(f"{API}/alm/assets", timeout=15).json()
        assert next(a for a in assets if a["id"] == TestMaintenance.aid)["status"] == "in_service"


# ============ RETIREMENT ============
class TestRetirement:
    def test_retire_asset_gain_loss(self, client):
        aid = TestCapitalization.cap_asset_id
        # cost=1234.56, salvage=300 -> gain_loss = 300 - 1234.56 = -934.56
        r = client.post(
            f"{API}/alm/retirements",
            json={
                "asset_id": aid,
                "retire_date": "2026-01-20",
                "reason": "EOL",
                "salvage_value": 300,
                "disposal_method": "scrapped",
            },
            timeout=15,
        )
        assert r.status_code == 200, r.text
        body = r.json()
        assert abs(body["gain_loss"] - (300 - 1234.56)) < 0.01
        assets = client.get(f"{API}/alm/assets", timeout=15).json()
        assert next(a for a in assets if a["id"] == aid)["status"] == "retired"


# ============ SUMMARY ============
class TestSummary:
    def test_summary_keys(self, client):
        r = client.get(f"{API}/alm/summary", timeout=15)
        assert r.status_code == 200
        data = r.json()
        for k in [
            "products", "sites", "locations", "procurement_plans", "receipts",
            "assets_total", "assets_in_service", "assets_in_stock",
            "assets_retired", "open_work_orders",
        ]:
            assert k in data, f"missing key {k}"
            assert isinstance(data[k], int)
        # We created at least 1 product/site/location/plan/receipt/asset
        assert data["products"] >= 1
        assert data["sites"] >= 1
        assert data["locations"] >= 2
        assert data["procurement_plans"] >= 1
        assert data["receipts"] >= 2
        assert data["assets_total"] >= 6


# ============ REGRESSION smoke ============
class TestRegression:
    def test_existing_endpoint_smoke(self, client):
        # Quick smoke that legacy treasury endpoints are still up
        for path in ["/dashboard/summary", "/fds", "/loans", "/lcs"]:
            r = client.get(f"{API}{path}", timeout=15)
            assert r.status_code in (200, 404), f"{path} -> {r.status_code} {r.text[:200]}"

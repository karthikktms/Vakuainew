"""Tests for admin oracle-profile endpoints + lookups + my-profile no-wipe regression."""
import os
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://repo-loader-54.preview.emergentagent.com").rstrip("/")

PRODUCT_ADMIN = {"email": "product@digitrans.partners", "password": "Karthikk2026$"}
ADMIN = {"email": "admin@digitrans.partners", "password": "admin123"}


def _login(creds):
    r = requests.post(f"{BASE_URL}/api/auth/login", json=creds, timeout=20)
    assert r.status_code == 200, f"Login failed for {creds['email']}: {r.status_code} {r.text}"
    return r.json()["token"]


@pytest.fixture(scope="module")
def product_token():
    return _login(PRODUCT_ADMIN)


@pytest.fixture(scope="module")
def admin_token():
    return _login(ADMIN)


@pytest.fixture(scope="module")
def product_session(product_token):
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {product_token}", "Content-Type": "application/json"})
    return s


@pytest.fixture(scope="module")
def admin_session(admin_token):
    s = requests.Session()
    s.headers.update({"Authorization": f"Bearer {admin_token}", "Content-Type": "application/json"})
    return s


@pytest.fixture(scope="module")
def target_user_id(product_session):
    """Use the admin@digitrans.partners user (id from context note)."""
    r = product_session.get(f"{BASE_URL}/api/erp-agents/admin/users")
    assert r.status_code == 200, r.text
    users = r.json() if isinstance(r.json(), list) else r.json().get("users", [])
    # Prefer admin@digitrans.partners
    for u in users:
        if u.get("email") == "admin@digitrans.partners":
            return u["id"]
    # Fallback: first non-product_admin user
    for u in users:
        if u.get("role") != "product_admin":
            return u["id"]
    pytest.skip("No target user found")


# ---------- admin GET oracle-profile ----------
class TestAdminGetOracleProfile:
    def test_product_admin_can_get(self, product_session, target_user_id):
        r = product_session.get(f"{BASE_URL}/api/erp-agents/admin/users/{target_user_id}/oracle-profile")
        assert r.status_code == 200, r.text
        data = r.json()
        assert "data_access" in data
        assert isinstance(data["data_access"], list)
        assert "has_password" in data
        assert "oracle_username" in data
        assert "effective_base_url" in data

    def test_regular_admin_forbidden(self, admin_session, target_user_id):
        r = admin_session.get(f"{BASE_URL}/api/erp-agents/admin/users/{target_user_id}/oracle-profile")
        assert r.status_code == 403, f"Expected 403 for role=admin, got {r.status_code}: {r.text}"

    def test_unknown_user_404(self, product_session):
        r = product_session.get(f"{BASE_URL}/api/erp-agents/admin/users/nonexistent-user-id-xyz/oracle-profile")
        assert r.status_code == 404


# ---------- admin POST oracle-profile ----------
class TestAdminSaveOracleProfile:
    def test_save_multi_row_and_persistence(self, product_session, target_user_id):
        payload = {
            "oracle_username": "TEST_oracle_user",
            "oracle_base_url": "https://erse-dev3.fa.em8.oraclecloud.com",
            "procurement_bu": "Barari Natural Resources LLC",
            "business_unit": "Barari Natural Resources LLC",
            "legal_employer": "Barari Natural Resources LLC",
            "ledger_name": "BNR Ledger",
            "default_currency": "AED",
            "default_country": "AE",
            "oracle_password": "TEST_secret_pw_123",
            "data_access": [
                {"business_unit": "Barari Natural Resources LLC", "ledger": "BNR Ledger",
                 "inventory_org": "BNR01", "subinventory": "MAIN", "asset_book": "BNR CORP BOOK"},
                {"business_unit": "Vaku Gulf FZ-LLC", "ledger": "Gulf Ledger",
                 "inventory_org": "", "subinventory": "", "asset_book": ""},
                {"business_unit": "", "ledger": "", "inventory_org": "", "subinventory": "", "asset_book": ""},  # empty → dropped
            ],
        }
        r = product_session.post(
            f"{BASE_URL}/api/erp-agents/admin/users/{target_user_id}/oracle-profile", json=payload)
        assert r.status_code == 200, r.text
        assert r.json().get("ok") is True

        # GET to verify persistence & empty-row filtering
        g = product_session.get(f"{BASE_URL}/api/erp-agents/admin/users/{target_user_id}/oracle-profile")
        assert g.status_code == 200
        data = g.json()
        assert data["oracle_username"] == "TEST_oracle_user"
        assert data["procurement_bu"] == "Barari Natural Resources LLC"
        assert data["ledger_name"] == "BNR Ledger"
        assert data["has_password"] is True
        rows = data["data_access"]
        assert len(rows) == 2, f"Expected empty row dropped → 2 rows, got {len(rows)}: {rows}"
        assert rows[0]["inventory_org"] == "BNR01"
        assert rows[0]["subinventory"] == "MAIN"
        assert rows[1]["business_unit"] == "Vaku Gulf FZ-LLC"

    def test_blank_password_keeps_stored(self, product_session, target_user_id):
        # Save with blank password → has_password should stay true (previous test set one)
        payload = {
            "oracle_username": "TEST_oracle_user",
            "oracle_base_url": "https://erse-dev3.fa.em8.oraclecloud.com",
            "oracle_password": "",  # blank → keep
            "procurement_bu": "Barari Natural Resources LLC",
            "ledger_name": "BNR Ledger",
            "data_access": [
                {"business_unit": "Barari Natural Resources LLC", "ledger": "BNR Ledger",
                 "inventory_org": "BNR01", "subinventory": "MAIN", "asset_book": "BNR CORP BOOK"},
            ],
        }
        r = product_session.post(
            f"{BASE_URL}/api/erp-agents/admin/users/{target_user_id}/oracle-profile", json=payload)
        assert r.status_code == 200, r.text

        g = product_session.get(f"{BASE_URL}/api/erp-agents/admin/users/{target_user_id}/oracle-profile")
        assert g.status_code == 200
        assert g.json()["has_password"] is True, "Blank password should preserve stored encrypted password"

    def test_regular_admin_cannot_save(self, admin_session, target_user_id):
        r = admin_session.post(
            f"{BASE_URL}/api/erp-agents/admin/users/{target_user_id}/oracle-profile",
            json={"oracle_username": "x"})
        assert r.status_code == 403


# ---------- my-profile no-wipe regression ----------
class TestMyProfileNoWipe:
    def test_save_my_profile_without_data_access_key_preserves_rows(self, product_session):
        # First set data_access on product-admin's own profile
        r = product_session.post(f"{BASE_URL}/api/erp-agents/my-profile", json={
            "oracle_username": "TEST_prod_user",
            "oracle_base_url": "https://erse-dev3.fa.em8.oraclecloud.com",
            "procurement_bu": "TEST_BU",
            "ledger_name": "TEST_Ledger",
            "data_access": [
                {"business_unit": "TEST_BU", "ledger": "TEST_Ledger",
                 "inventory_org": "TEST_INV", "subinventory": "TEST_SUB", "asset_book": "TEST_BOOK"},
            ],
        })
        assert r.status_code == 200, r.text

        # Now save again WITHOUT data_access — should NOT wipe
        r2 = product_session.post(f"{BASE_URL}/api/erp-agents/my-profile", json={
            "oracle_username": "TEST_prod_user",
            "oracle_base_url": "https://erse-dev3.fa.em8.oraclecloud.com",
            "procurement_bu": "TEST_BU_v2",
            "ledger_name": "TEST_Ledger",
        })
        assert r2.status_code == 200, r2.text

        g = product_session.get(f"{BASE_URL}/api/erp-agents/my-profile")
        assert g.status_code == 200
        data = g.json()
        assert data["procurement_bu"] == "TEST_BU_v2", "Non-data_access field should update"
        rows = data["data_access"]
        assert len(rows) >= 1, f"data_access should be preserved when key omitted, got: {rows}"
        assert rows[0]["inventory_org"] == "TEST_INV"


# ---------- lookups (structured response, no 500) ----------
class TestLookups:
    ACCEPTED_STATUS = {"ok", "auth_error", "oracle_error", "network_error", "unconfigured", "not_found"}

    @pytest.mark.parametrize("key", ["inventory_orgs", "subinventories", "business_units", "ledgers", "asset_books"])
    def test_lookup_returns_structured_response(self, product_session, key):
        r = product_session.get(f"{BASE_URL}/api/erp-agents/lookups/{key}?q=&limit=5", timeout=60)
        assert r.status_code == 200, f"lookup {key} status {r.status_code}: {r.text}"
        data = r.json()
        assert "rows" in data, f"Missing 'rows' in response: {data}"
        assert isinstance(data["rows"], list)
        assert "status" in data, f"Missing 'status' field: {data}"
        assert data["status"] in self.ACCEPTED_STATUS, f"Unexpected status: {data['status']}"

    def test_unknown_lookup_key_404(self, product_session):
        r = product_session.get(f"{BASE_URL}/api/erp-agents/lookups/bogus_key_xyz")
        assert r.status_code == 404

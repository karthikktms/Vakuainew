"""EPBCS module backend tests — Phase 1 endpoints."""
import os
import pytest
import requests

BASE_URL = os.environ.get("REACT_APP_BACKEND_URL", "https://repo-loader-54.preview.emergentagent.com").rstrip("/")
API = f"{BASE_URL}/api"

PRODUCT_EMAIL = "product@digitrans.partners"
PRODUCT_PASS = "Karthikk2026$"


@pytest.fixture(scope="module")
def token():
    r = requests.post(f"{API}/auth/login", json={"email": PRODUCT_EMAIL, "password": PRODUCT_PASS})
    assert r.status_code == 200, f"login failed: {r.status_code} {r.text}"
    return r.json()["token"]


@pytest.fixture(scope="module")
def h(token):
    return {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}


# ---- Forms catalog ----
def test_forms_catalog(h):
    r = requests.get(f"{API}/epbcs/forms", headers=h)
    assert r.status_code == 200
    data = r.json()
    assert len(data["forms"]) == 24
    assert data["roles"] == ["admin", "preparer", "alt_preparer", "reviewer", "viewer"]
    assert set(data["permissions"]) == {"none", "view", "input", "approve", "full"}


# ---- Seed demo (idempotent) ----
def test_seed_demo_idempotent(h):
    r1 = requests.post(f"{API}/epbcs/seed-demo", headers=h)
    assert r1.status_code == 200
    r2 = requests.post(f"{API}/epbcs/seed-demo", headers=h)
    assert r2.status_code == 200
    # already seeded once at least
    assert r2.json()["created"] == 0
    assert r2.json()["total"] > 0


def test_list_entities_seeded(h):
    r = requests.get(f"{API}/epbcs/dimensions?dim_type=entity", headers=h)
    assert r.status_code == 200
    codes = {d["code"] for d in r.json()}
    assert "E100" in codes and "E200" in codes


# ---- Dimension CRUD ----
def test_dimension_create_and_delete(h):
    payload = {"dim_type": "cost_centre", "code": "CC999", "name": "Test CC"}
    r = requests.post(f"{API}/epbcs/dimensions", headers=h, json=payload)
    assert r.status_code == 200
    doc = r.json()
    assert doc["code"] == "CC999" and doc["name"] == "Test CC"
    dim_id = doc["id"]

    # verify in list
    r2 = requests.get(f"{API}/epbcs/dimensions?dim_type=cost_centre", headers=h)
    assert r2.status_code == 200
    assert any(d["code"] == "CC999" for d in r2.json())

    # delete
    r3 = requests.delete(f"{API}/epbcs/dimensions/{dim_id}", headers=h)
    assert r3.status_code == 200

    # verify gone
    r4 = requests.get(f"{API}/epbcs/dimensions?dim_type=cost_centre", headers=h)
    assert not any(d["code"] == "CC999" for d in r4.json())


def test_dimension_invalid_type(h):
    r = requests.post(f"{API}/epbcs/dimensions", headers=h,
                      json={"dim_type": "bogus", "code": "X1", "name": "X"})
    assert r.status_code == 400


# ---- Settings ----
def test_settings_get_and_save(h):
    r = requests.get(f"{API}/epbcs/settings", headers=h)
    assert r.status_code == 200

    save = requests.post(f"{API}/epbcs/settings", headers=h,
                        json={"budget_year": "FY28", "current_year": "FY26",
                              "budget_start": "2028-01", "budget_end": "2029-12",
                              "actuals_through": "2026-07", "base_currency": "USD"})
    assert save.status_code == 200
    assert save.json()["budget_year"] == "FY28"

    r2 = requests.get(f"{API}/epbcs/settings", headers=h)
    assert r2.json()["budget_year"] == "FY28"


# ---- Role Matrix ----
def test_role_matrix_flow(h):
    r = requests.get(f"{API}/epbcs/role-matrix", headers=h)
    assert r.status_code == 200
    m = r.json()["matrix"]
    assert "admin" in m and "viewer" in m

    # modify one cell
    m["viewer"]["fin_income_statement"] = "approve"
    s = requests.post(f"{API}/epbcs/role-matrix", headers=h, json={"matrix": m})
    assert s.status_code == 200

    r2 = requests.get(f"{API}/epbcs/role-matrix", headers=h)
    assert r2.json()["matrix"]["viewer"]["fin_income_statement"] == "approve"

    # invalid
    bad = requests.post(f"{API}/epbcs/role-matrix", headers=h,
                        json={"matrix": {"admin": {"setup_masters": "bogus"}}})
    assert bad.status_code == 400

    bad2 = requests.post(f"{API}/epbcs/role-matrix", headers=h,
                         json={"matrix": {"bogus_role": {"setup_masters": "view"}}})
    assert bad2.status_code == 400

    # reset
    rst = requests.post(f"{API}/epbcs/role-matrix/reset", headers=h)
    assert rst.status_code == 200
    assert rst.json()["is_default"] is True


# ---- Users ----
def test_list_users_and_assign(h):
    r = requests.get(f"{API}/epbcs/users", headers=h)
    assert r.status_code == 200
    users = r.json()
    assert isinstance(users, list) and len(users) > 0
    # platform admins should show admin
    for u in users:
        if u.get("is_platform_admin"):
            assert u["epbcs_role"] == "admin"

    # assign a role
    target_email = "admin@digitrans.partners"
    a = requests.post(f"{API}/epbcs/user-roles", headers=h,
                      json={"email": target_email, "epbcs_role": "preparer"})
    assert a.status_code == 200

    # invalid role
    bad = requests.post(f"{API}/epbcs/user-roles", headers=h,
                       json={"email": "x@x.com", "epbcs_role": "bogus"})
    assert bad.status_code == 400


def test_my_access(h):
    r = requests.get(f"{API}/epbcs/my-access", headers=h)
    assert r.status_code == 200
    d = r.json()
    assert d["role"] == "admin"
    assert isinstance(d["permissions"], dict)
    assert len(d["permissions"]) == 24
